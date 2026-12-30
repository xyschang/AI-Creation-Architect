"""生圖引擎：預設 ComfyUI（本機），Replicate 為可選備援。

設定（環境變數）：
- IMAGE_PROVIDER：comfy（預設）或 replicate。
- COMFYUI_BASE_URL：預設 http://127.0.0.1:8188（作者電腦 ComfyUI 埠）。
  本機執行本站時直接連自己電腦的 ComfyUI；部署在 Render 等雲端時
  雲端連不到家裡電腦，需把 COMFYUI_BASE_URL 設成可達的通道位址，
  否則誠實回報連不上、不生成假圖。
- COMFY_CHECKPOINT：預設 WAI-Nsfw-Illustrious-17.safetensors（作者底模）。
- COMFY_WIDTH / COMFY_HEIGHT：預設 832x1216。
- COMFY_STEPS / COMFY_CFG / COMFY_SAMPLER / COMFY_SCHEDULER：
  預設 30 / 7 / euler_ancestral / normal（作者常用參數）。
- COMFY_TIMEOUT：等待生成秒數，預設 300。

生成完成後把圖片下載回本站 static/uploads/ 再回傳本站路徑，
瀏覽器不需直連 ComfyUI 位址。
"""
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

from dotenv import load_dotenv

from engines.byok import scrub_secrets

load_dotenv()

UPLOAD_DIR = os.path.join("static", "uploads")


def comfy_base_url() -> str:
    return os.getenv("COMFYUI_BASE_URL", "http://127.0.0.1:8188").rstrip("/")


def image_provider() -> str:
    return os.getenv("IMAGE_PROVIDER", "comfy").strip().lower()


def _workflow(prompt: str, negative_prompt: str) -> dict:
    checkpoint = os.getenv("COMFY_CHECKPOINT", "WAI-Nsfw-Illustrious-17.safetensors")
    width = int(os.getenv("COMFY_WIDTH", "832"))
    height = int(os.getenv("COMFY_HEIGHT", "1216"))
    steps = int(os.getenv("COMFY_STEPS", "30"))
    cfg = float(os.getenv("COMFY_CFG", "7"))
    sampler = os.getenv("COMFY_SAMPLER", "euler_ancestral")
    scheduler = os.getenv("COMFY_SCHEDULER", "normal")
    seed = int(uuid.uuid4().int % (2**31))
    return {
        "1": {"class_type": "CheckpointLoaderSimple",
              "inputs": {"ckpt_name": checkpoint}},
        "2": {"class_type": "CLIPTextEncode",
              "inputs": {"text": prompt, "clip": ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode",
              "inputs": {"text": negative_prompt or "lowres, bad anatomy, worst quality",
                         "clip": ["1", 1]}},
        "4": {"class_type": "EmptyLatentImage",
              "inputs": {"width": width, "height": height, "batch_size": 1}},
        "5": {"class_type": "KSampler",
              "inputs": {"seed": seed, "steps": steps, "cfg": cfg,
                         "sampler_name": sampler, "scheduler": scheduler,
                         "denoise": 1.0, "model": ["1", 0],
                         "positive": ["2", 0], "negative": ["3", 0],
                         "latent_image": ["4", 0]}},
        "6": {"class_type": "VAEDecode",
              "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveImage",
              "inputs": {"filename_prefix": "AICA_Comfy", "images": ["6", 0]}},
    }


def _post_json(url: str, payload: dict, timeout: float) -> dict:
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _get_json(url: str, timeout: float) -> dict:
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _generate_comfy(prompt: str, negative_prompt: str = "") -> str:
    base = comfy_base_url()
    timeout = float(os.getenv("COMFY_TIMEOUT", "300"))
    try:
        queued = _post_json(f"{base}/prompt",
                            {"prompt": _workflow(prompt, negative_prompt),
                             "client_id": str(uuid.uuid4())},
                            timeout=30)
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "ignore")[:300]
        except Exception:
            pass
        return (f"ERROR:ComfyUI 拒絕工作流（HTTP {e.code}）：{detail}。"
                "常見原因是 COMFY_CHECKPOINT 模型檔不在 ComfyUI 的 models/checkpoints，"
                "請確認模型名稱。")
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return (f"ERROR:連不上 ComfyUI（{base}）：{e}。"
                "請確認 ComfyUI 已啟動（預設埠 8188）；若本站部署在雲端（Render），"
                "雲端連不到你家電腦的 127.0.0.1，需把 COMFYUI_BASE_URL 設成可達的"
                "通道位址，或把 IMAGE_PROVIDER 改為 replicate 並自備 Token。"
                "藍圖與提示詞功能不受影響，不會生成假圖片。")

    prompt_id = queued.get("prompt_id")
    if not prompt_id:
        return f"ERROR:ComfyUI 未回傳 prompt_id：{str(queued)[:200]}"

    deadline = time.time() + timeout
    image_info = None
    while time.time() < deadline:
        try:
            history = _get_json(f"{base}/history/{prompt_id}", timeout=30)
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            return f"ERROR:查詢 ComfyUI 生成進度失敗：{e}"
        entry = history.get(prompt_id)
        if entry:
            status = entry.get("status", {})
            if status.get("status_str") == "error":
                return "ERROR:ComfyUI 生成失敗，請看 ComfyUI 主控台錯誤訊息（模型或節點問題）。"
            for node_output in (entry.get("outputs") or {}).values():
                images = node_output.get("images") or []
                if images:
                    image_info = images[0]
                    break
            if image_info:
                break
        time.sleep(2)

    if not image_info:
        return f"ERROR:ComfyUI 生成逾時（{int(timeout)} 秒），圖片可能還在佇列中，請稍後到 ComfyUI 查看。"

    query = urllib.parse.urlencode({
        "filename": image_info.get("filename", ""),
        "subfolder": image_info.get("subfolder", ""),
        "type": image_info.get("type", "output"),
    })
    try:
        with urllib.request.urlopen(f"{base}/view?{query}", timeout=60) as resp:
            data = resp.read()
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return f"ERROR:ComfyUI 已生成但下載圖片失敗：{e}"

    os.makedirs(UPLOAD_DIR, exist_ok=True)
    filename = f"comfy-{uuid.uuid4().hex[:12]}.png"
    with open(os.path.join(UPLOAD_DIR, filename), "wb") as f:
        f.write(data)
    return f"/static/uploads/{filename}"


def _generate_replicate(prompt: str, negative_prompt: str = "",
                        api_token: str = None) -> str:
    """Replicate FLUX 備援（IMAGE_PROVIDER=replicate 時使用）。"""
    import replicate

    token = api_token or os.getenv("REPLICATE_API_TOKEN", "")
    if not token:
        return ("ERROR:尚未設定 Replicate API Token，圖片生成未連線。"
                "請在頁面設定面板輸入你自己的 Token（只存你的瀏覽器），"
                "或由伺服器設定 REPLICATE_API_TOKEN。藍圖與提示詞功能不受影響。")
    try:
        client = replicate.Client(api_token=token)
        output = client.run(
            "black-forest-labs/flux-schnell",
            input={
                "prompt": prompt,
                "negative_prompt": negative_prompt,
                "num_outputs": 1,
                "aspect_ratio": "1:1",
                "output_format": "webp",
                "output_quality": 90,
            },
        )
        if output and len(output) > 0:
            return str(output[0])
        return ""
    except Exception as e:
        return f"ERROR:{scrub_secrets(str(e), [token])}"


def generate_image(prompt: str, negative_prompt: str = "",
                   api_token: str = None) -> str:
    """傳入英文提示詞生成圖片，回傳圖片 URL／本站路徑，失敗回 ERROR:...。

    預設走本機 ComfyUI；IMAGE_PROVIDER=replicate 時走 Replicate，
    使用者自備 Token（header）優先，其次環境變數，token 不儲存。
    """
    if image_provider() == "replicate":
        return _generate_replicate(prompt, negative_prompt, api_token=api_token)
    return _generate_comfy(prompt, negative_prompt)
