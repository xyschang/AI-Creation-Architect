from flask import Flask, render_template, request, jsonify, Response, stream_with_context
from engines.ai_engine import run_ai_round
from engines.intent_engine import detect_intent
from engines.vision_engine import analyze_image
from engines.image_gen_engine import generate_image, comfy_base_url, image_provider
from engines.style_engine import analyze_style, build_style_prompt
from managers.project_manager import (
    list_projects, load_project, save_project, delete_project
)
from db import init_db, save_style, get_styles, delete_style, save_generated_image, get_generated_images, get_generated_image_by_id
import db as db_module
from engines.byok import scrub_secrets
from engines.demo_engine import (
    is_demo_mode, detect_demo_intent, demo_round, demo_prompt,
    demo_n8n_json, demo_vision_analysis, demo_style,
)
import os
# 本機預設：Ollama 對話 + ComfyUI 生圖、埠5002（避開 char-gen 5000/clean 5001），不走 Demo 假模式
os.environ.setdefault("AI_PROVIDER", "ollama")
os.environ.setdefault("IMAGE_PROVIDER", "comfy")
from werkzeug.utils import secure_filename

app = Flask(__name__)

UPLOAD_FOLDER = "static/uploads"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)
app.config["UPLOAD_FOLDER"] = UPLOAD_FOLDER

init_db()

# 無金鑰時自動降級為預錄範例回覆，讓展示者不用任何金鑰就能走完
# 模式切換 → 藍圖 → 專案儲存動線。使用者也可在頁面設定面板輸入自己的
# Anthropic / Replicate 金鑰（BYOK）：金鑰只存瀏覽器 localStorage，
# 透過 header 傳給後端當次使用，後端不儲存、不寫 log、不回傳值。
SERVER_DEMO_MODE = is_demo_mode()
print(f"伺服器預設模式：{'Demo（預錄範例）' if SERVER_DEMO_MODE else '真實模型'}／資料庫：{db_module.DB_BACKEND}")

DEMO_IMAGE_ERROR = ("目前未連接生圖服務，無法生圖（不會生成假圖片）。"
                    "生圖預設走本機 ComfyUI：請確認 ComfyUI 已啟動，"
                    "或設定 COMFYUI_BASE_URL 指向可達的 ComfyUI；"
                    "雲端部署連不到家裡電腦時需通道位址。"
                    "藍圖與提示詞功能不受影響。")


def _header_key(name):
    return request.headers.get(name, "").strip()


def _anthropic_key():
    """使用者自備金鑰（header）優先，其次伺服器環境變數。"""
    return _header_key("X-Anthropic-Api-Key") or os.getenv("ANTHROPIC_API_KEY", "")


def _replicate_token():
    return _header_key("X-Replicate-Api-Token") or os.getenv("REPLICATE_API_TOKEN", "")


def _is_demo():
    return is_demo_mode(api_key=_header_key("X-Anthropic-Api-Key") or None)


def _scrub(text):
    return scrub_secrets(text, [_anthropic_key(), _replicate_token()])

conversation_history = ""
image_blueprint = ""
workflow_blueprint = ""
startup_blueprint = ""
uploaded_images = []
current_project = ""


def get_current_blueprint(blueprint_type):
    if blueprint_type == "image": return image_blueprint
    elif blueprint_type == "workflow": return workflow_blueprint
    elif blueprint_type == "startup": return startup_blueprint
    return ""


def update_blueprint(blueprint_type, new_blueprint):
    global image_blueprint, workflow_blueprint, startup_blueprint
    if blueprint_type == "image": image_blueprint = new_blueprint
    elif blueprint_type == "workflow": workflow_blueprint = new_blueprint
    elif blueprint_type == "startup": startup_blueprint = new_blueprint


@app.route("/")
def index():
    return render_template(
        "index.html",
        demo_mode=SERVER_DEMO_MODE,
        db_backend=db_module.DB_BACKEND,
        server_image_connected=False,  # 真實狀態由 /api/status 實際探測，前端不預先宣稱已連接
    )


def _probe(url, timeout=2.0):
    """實際探測服務是否可達；只回 True/False，不假裝已連接。"""
    import urllib.request
    try:
        with urllib.request.urlopen(url, timeout=timeout) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False


@app.route("/api/status")
def api_status():
    """真實狀態：實際探測 Ollama / ComfyUI 連線，不以設定存在冒充已連接。"""
    from engines.providers.ollama_provider import ollama_base_url, ollama_model
    demo = _is_demo()
    ai_provider = os.getenv("AI_PROVIDER", "").lower() or (
        "claude" if _anthropic_key() else "ollama")
    ollama_reachable = _probe(f"{ollama_base_url()}/api/tags")
    comfy_reachable = _probe(f"{comfy_base_url()}/system_stats")
    return jsonify({
        "demo_mode": demo,
        "ai_provider": ai_provider,
        "ollama": {"reachable": ollama_reachable, "model": ollama_model()},
        "anthropic_key_present": bool(_anthropic_key()),
        "image_provider": image_provider(),
        "comfyui": {"reachable": comfy_reachable},
        "image_gen_connected": comfy_reachable if image_provider() != "replicate"
                               else bool(_replicate_token()),
        "db_backend": db_module.DB_BACKEND,
        "byok_anthropic_provided": bool(_header_key("X-Anthropic-Api-Key")),
        "byok_replicate_provided": bool(_header_key("X-Replicate-Api-Token")),
    })


@app.route("/api/settings/verify", methods=["POST"])
def api_settings_verify():
    """測試使用者自備金鑰是否可用。只回成功／友善錯誤，不回傳金鑰值。"""
    anthropic_key = _header_key("X-Anthropic-Api-Key")
    replicate_token = _header_key("X-Replicate-Api-Token")
    if not anthropic_key and not replicate_token:
        return jsonify({"error": "請先輸入 Anthropic API Key 或 Replicate API Token 再測試連線。"}), 400

    result = {}
    if anthropic_key:
        try:
            import anthropic
            client = anthropic.Anthropic(api_key=anthropic_key, timeout=15.0)
            client.models.list(limit=1)
            result["anthropic"] = {"ok": True, "message": "Anthropic 連線成功"}
        except Exception as e:
            name = type(e).__name__
            if "Authentication" in name or "401" in str(e):
                msg = "Anthropic API Key 無效，請確認金鑰是否正確、是否已啟用。"
            else:
                msg = f"Anthropic 連線失敗：{_scrub(str(e))}"
            result["anthropic"] = {"ok": False, "message": msg}
    if replicate_token:
        try:
            import replicate
            client = replicate.Client(api_token=replicate_token, timeout=15.0)
            client.accounts.current()
            result["replicate"] = {"ok": True, "message": "Replicate 連線成功"}
        except Exception as e:
            text = str(e)
            if "401" in text or "403" in text or "unauthorized" in text.lower():
                msg = "Replicate API Token 無效，請確認 Token 是否正確。"
            else:
                msg = f"Replicate 連線失敗：{_scrub(text)}"
            result["replicate"] = {"ok": False, "message": msg}
    return jsonify(result)


@app.route("/chat", methods=["POST"])
def chat_api():
    global conversation_history
    data = request.get_json()
    mode = data.get("mode", "auto")
    user_message = data.get("message", "").strip()
    if not user_message:
        return jsonify({"reply": "請先輸入你的需求。"})

    blueprint_type = "general"

    if mode == "auto" and _is_demo():
        intent = detect_demo_intent(user_message)
        mode = intent["mode"]
        blueprint_type = intent["blueprint"]
    elif mode == "auto":
        # 安全處理 detect_intent 可能回傳 None
        try:
            intent = detect_intent(user_message, api_key=_anthropic_key())
            if intent and isinstance(intent, dict):
                mode = intent.get("mode", "clarify")
                blueprint_type = intent.get("blueprint", "general")
            else:
                mode = "clarify"
                blueprint_type = "general"
        except Exception:
            mode = "clarify"
            blueprint_type = "general"
    else:
        if mode == "image": blueprint_type = "image"
        elif mode == "consultant": blueprint_type = "workflow"
        elif mode == "clarify": blueprint_type = "general"

    current_blueprint = get_current_blueprint(blueprint_type)
    conversation_history += f"\n使用者：{user_message}"

    if _is_demo():
        reply, updated_blueprint = demo_round(mode, user_message, blueprint_type)
        if not updated_blueprint:
            updated_blueprint = current_blueprint
    else:
        try:
            reply, updated_blueprint = run_ai_round(
                mode, user_message, conversation_history, current_blueprint,
                api_key=_anthropic_key()
            )
        except Exception as e:
            print(f"模型呼叫失敗：{_scrub(str(e))}")
            reply = f"模型呼叫失敗（真實原因）：{type(e).__name__}: {_scrub(str(e))}。你的輸入已保留，可直接重新送出。"
            updated_blueprint = current_blueprint

    if blueprint_type in ["image", "workflow", "startup"]:
        update_blueprint(blueprint_type, updated_blueprint)

    conversation_history += f"\nAI顧問：{reply}"

    return jsonify({
        "reply": reply,
        "blueprint": updated_blueprint,
        "blueprint_type": blueprint_type,
        "detected_mode": mode
    })



@app.route("/chat_stream", methods=["POST"])
def chat_stream_api():
    global conversation_history
    data = request.get_json()
    mode = data.get("mode", "auto")
    user_message = data.get("message", "").strip()

    if not user_message:
        return jsonify({"reply": "請先輸入你的需求。"})

    blueprint_type = "general"

    if mode == "auto" and _is_demo():
        intent = detect_demo_intent(user_message)
        mode = intent["mode"]
        blueprint_type = intent["blueprint"]
    elif mode == "auto":
        try:
            intent = detect_intent(user_message, api_key=_anthropic_key())
            if intent and isinstance(intent, dict):
                mode = intent.get("mode", "clarify")
                blueprint_type = intent.get("blueprint", "general")
            else:
                mode = "clarify"
                blueprint_type = "general"
        except Exception:
            mode = "clarify"
            blueprint_type = "general"
    else:
        if mode == "image": blueprint_type = "image"
        elif mode == "consultant": blueprint_type = "workflow"
        elif mode == "clarify": blueprint_type = "general"

    current_blueprint = get_current_blueprint(blueprint_type)
    conversation_history += f"\n使用者：{user_message}"

    if _is_demo():
        import json as json_mod

        def demo_generate():
            global conversation_history
            reply, updated_blueprint = demo_round(mode, user_message, blueprint_type)
            if not updated_blueprint:
                updated_blueprint = current_blueprint
            # 逐行串流，維持與真實模型相同的 SSE 格式
            for line in reply.split("\n"):
                yield f"data: {json_mod.dumps({'text': line + chr(10)})}\n\n"
            if blueprint_type in ["image", "workflow", "startup"]:
                update_blueprint(blueprint_type, updated_blueprint)
            conversation_history += f"\nAI顧問：{reply}"
            yield f"data: {json_mod.dumps({'done': True, 'blueprint': updated_blueprint, 'blueprint_type': blueprint_type, 'full_reply': reply})}\n\n"

        return Response(stream_with_context(demo_generate()), mimetype="text/event-stream")

    import json as json_mod

    # Ollama 本機模式：串流接口也要走 Ollama，不能寫死 Anthropic
    # （先前根因：狀態顯示 Ollama 已連接，但 /chat_stream 只呼叫 Claude，
    #  無金鑰就回「模型未連線」假象）
    if os.getenv("AI_PROVIDER", "").lower() == "ollama" or not _anthropic_key():
        from engines.providers.ollama_provider import ollama_base_url, ollama_model
        import urllib.request, urllib.error
        base, model = ollama_base_url(), ollama_model()
        def ollama_generate():
            payload = json_mod.dumps({"model": model, "stream": True, "messages": [
                {"role": "system", "content": "你是 AI Creation Architect。用繁體中文，語氣像助理，直接回答不要廢話。"},
                {"role": "user", "content": f"歷史對話：{conversation_history}\n\n使用者最新訊息：{user_message}"}]}).encode()
            req = urllib.request.Request(f"{base}/api/chat", data=payload,
                headers={"Content-Type": "application/json"}, method="POST")
            full = ""
            try:
                with urllib.request.urlopen(req, timeout=float(os.getenv("OLLAMA_TIMEOUT", "300"))) as resp:
                    for line in resp:
                        if not line.strip(): continue
                        d = json_mod.loads(line.decode("utf-8", "ignore"))
                        if d.get("error"):
                            yield f"data: {json_mod.dumps({'error': 'Ollama 錯誤：' + str(d['error'])})}\n\n"; return
                        t = (d.get("message") or {}).get("content", "")
                        if t:
                            full += t
                            yield f"data: {json_mod.dumps({'text': t})}\n\n"
            except urllib.error.HTTPError as e:
                detail = e.read().decode("utf-8", "ignore")[:300]
                msg = (f"Ollama 找不到模型「{model}」（HTTP 404）：{detail}。請執行 ollama pull {model}，或設 OLLAMA_MODEL。"
                       if e.code == 404 else f"Ollama 回應錯誤 HTTP {e.code}：{detail}")
                yield f"data: {json_mod.dumps({'error': msg})}\n\n"; return
            except Exception as e:
                yield f"data: {json_mod.dumps({'error': f'連不上 Ollama（{base}，模型 {model}）：{type(e).__name__}: {e}'})}\n\n"; return
            if not full.strip():
                yield f"data: {json_mod.dumps({'error': f'Ollama 模型「{model}」回傳空內容，請換模型再試。'})}\n\n"; return
            from engines.ai_engine import extract_blueprint
            nb = extract_blueprint(full)
            ub = nb if nb else current_blueprint
            if blueprint_type in ["image", "workflow", "startup"]:
                update_blueprint(blueprint_type, ub)
            yield f"data: {json_mod.dumps({'done': True, 'blueprint': ub, 'blueprint_type': blueprint_type, 'full_reply': full})}\n\n"
        def _run_ollama():
            global conversation_history
            full = ""
            for chunk in ollama_generate():
                if "full_reply" in chunk:
                    try: full = json_mod.loads(chunk.replace("data: ", "").strip()).get("full_reply", "")
                    except Exception: pass
                yield chunk
            if full: conversation_history += f"\nAI顧問：{full}"
        return Response(stream_with_context(_run_ollama()), mimetype="text/event-stream")

    import anthropic
    anthropic_key = _anthropic_key()
    try:
        client = anthropic.Anthropic(api_key=anthropic_key)
    except Exception as e:
        print(f"串流模型連線失敗：{_scrub(str(e))}")
        return jsonify({"error": "模型目前未連線或呼叫失敗，請確認 Ollama 是否啟動、或設定面板的 Anthropic API Key 與網路後再試。"}), 502

    from engines.ai_roles import consultant_roles, clarify_roles, image_prompt_roles, startup_roles

    role_map = {
        "consultant": ("AI 顧問模式", consultant_roles),
        "clarify": ("需求澄清模式", clarify_roles),
        "image": ("圖片提示詞模式", image_prompt_roles),
        "startup": ("創業藍圖模式", startup_roles),
    }
    mode_display_name, _ = role_map.get(mode, ("需求澄清模式", clarify_roles))

    system_prompt = f"""你是 AI Creation Architect。
目前模式：{mode_display_name}
目前藍圖：{current_blueprint}
回答規則：用繁體中文，語氣像助理，直接回答不要廢話。"""

    def generate():
        full_reply = ""
        try:
            with client.messages.stream(
                model="claude-sonnet-4-6",
                max_tokens=1500,
                system=system_prompt,
                messages=[
                    {"role": "user", "content": f"歷史對話：{conversation_history}\n\n使用者最新訊息：{user_message}"}
                ]
            ) as stream:
                for text in stream.text_stream:
                    full_reply += text
                    yield f"data: {json_mod.dumps({'text': text})}\n\n"

        except Exception as e:
            print(f"串流模型呼叫失敗：{_scrub(str(e))}")
            yield f"data: {json_mod.dumps({'error': '模型目前未連線或呼叫失敗，請確認 Ollama 是否啟動、或設定面板的 Anthropic API Key 與網路後再試。'})}\n\n"
            return

        # 完成後送出 blueprint 資訊
        from engines.ai_engine import extract_blueprint
        new_blueprint = extract_blueprint(full_reply)
        updated_blueprint = new_blueprint if new_blueprint else current_blueprint

        if blueprint_type in ["image", "workflow", "startup"]:
            update_blueprint(blueprint_type, updated_blueprint)

        yield f"data: {json_mod.dumps({'done': True, 'blueprint': updated_blueprint, 'blueprint_type': blueprint_type, 'full_reply': full_reply})}\n\n"

    def _run_stream():
        global conversation_history
        full = ""
        for chunk in generate():
            if b"full_reply" in chunk.encode() if isinstance(chunk, str) else b"full_reply" in chunk:
                try:
                    import json as _j
                    d = _j.loads(chunk.replace("data: ", "").strip())
                    if "full_reply" in d:
                        full = d["full_reply"]
                except: pass
            yield chunk
        conversation_history += f"\nAI顧問：{full}"

    return Response(stream_with_context(_run_stream()), mimetype="text/event-stream")

@app.route("/upload_images", methods=["POST"])
def upload_images():
    global uploaded_images
    files = request.files.getlist("images")
    if not files:
        return jsonify({"error": "沒有收到圖片"})
    for file in files:
        if file.filename == "": continue
        filename = secure_filename(file.filename)
        save_path = os.path.join(app.config["UPLOAD_FOLDER"], filename)
        file.save(save_path)
        image_url = f"/static/uploads/{filename}"
        if image_url not in uploaded_images:
            uploaded_images.append(image_url)
    return jsonify({"message": "圖片上傳成功", "images": uploaded_images})


@app.route("/analyze_image", methods=["POST"])
def analyze_image_api():
    global conversation_history, image_blueprint
    data = request.get_json()
    image_url = data.get("image_url", "")
    if not image_url:
        return jsonify({"error": "沒有收到圖片路徑"})
    image_path = image_url.lstrip("/")
    result = demo_vision_analysis() if _is_demo() else analyze_image(image_path, api_key=_anthropic_key())
    image_blueprint = result
    conversation_history += f"\nVision分析：{result}"
    return jsonify({"analysis": result, "blueprint": image_blueprint, "blueprint_type": "image"})


@app.route("/analyze_style", methods=["POST"])
def analyze_style_api():
    data = request.get_json()
    image_url = data.get("image_url", "")
    project_name = data.get("project_name", current_project).strip()
    if not image_url: return jsonify({"error": "沒有收到圖片路徑"})
    if not project_name: return jsonify({"error": "請先設定專案名稱"})

    image_path = image_url.lstrip("/")
    result = demo_style() if _is_demo() else analyze_style(image_path, api_key=_anthropic_key())
    if "error" in result: return jsonify({"error": result["error"]})

    save_style(project_name, image_url, result.get("raw", ""), result)
    return jsonify({"message": "風格已儲存", "style": result})


@app.route("/get_styles", methods=["POST"])
def get_styles_api():
    data = request.get_json()
    project_name = data.get("project_name", "").strip()
    if not project_name: return jsonify({"error": "請提供專案名稱"})
    styles = get_styles(project_name)
    return jsonify({"styles": styles})


@app.route("/delete_style", methods=["POST"])
def delete_style_api():
    data = request.get_json()
    style_id = data.get("id")
    if not style_id: return jsonify({"error": "請提供風格 ID"})
    delete_style(style_id)
    return jsonify({"message": "已刪除"})


@app.route("/generate_with_style", methods=["POST"])
def generate_with_style_api():
    global image_blueprint, conversation_history
    if _is_demo():
        return jsonify({"error": DEMO_IMAGE_ERROR})
    data = request.get_json()
    project_name = data.get("project_name", "").strip()
    if not project_name: return jsonify({"error": "請提供專案名稱"})

    styles = get_styles(project_name)
    if not styles: return jsonify({"error": "此專案尚無風格資料，請先上傳並分析圖片"})

    style_summary = build_style_prompt(styles)

    from engines.providers.provider_factory import get_ai_provider
    ask_model = get_ai_provider(_anthropic_key())

    prompt = f"""
你是 AI Creation Architect。
請根據以下風格資料與創作藍圖，生成 ComfyUI 英文提示詞。

【風格資料庫】
{style_summary}

【創作藍圖】
{image_blueprint if image_blueprint else "無，請完全依照風格生成"}

規則：只輸出英文提示詞，不要中文，不要 Negative Prompt，150字以內，必須融合風格關鍵字。
"""

    en_prompt = ask_model(prompt)
    if en_prompt.startswith("❌"):
        return jsonify({"error": en_prompt})
    image_url = generate_image(en_prompt, api_token=_replicate_token())
    if image_url.startswith("ERROR:"):
        return jsonify({"error": image_url.replace("ERROR:", "").strip()})

    save_generated_image(project_name, en_prompt, image_url)
    conversation_history += f"\nAI依風格生成圖片：{en_prompt}"
    return jsonify({"image_url": image_url, "prompt_used": en_prompt, "style_count": len(styles)})


@app.route("/get_generated_images", methods=["POST"])
def get_generated_images_api():
    data = request.get_json()
    project_name = data.get("project_name", "").strip()
    if not project_name: return jsonify({"error": "請提供專案名稱"})
    images = get_generated_images(project_name)
    return jsonify({"images": images})


@app.route("/generate_prompt", methods=["POST"])
def generate_prompt_api():
    global image_blueprint, conversation_history
    if not image_blueprint:
        return jsonify({"error": "目前沒有生成藍圖，請先輸入需求或分析圖片。"})

    if _is_demo():
        result = demo_prompt(image_blueprint)
        conversation_history += f"\nAI生成完整提示詞：{result}"
        return jsonify({"prompt": result})

    from engines.providers.provider_factory import get_ai_provider
    ask_model = get_ai_provider(_anthropic_key())

    prompt = f"""
你是 AI Creation Architect，把圖片創作藍圖轉成 AI 圖像生成提示詞。

目前生成藍圖：
{image_blueprint}

格式：
1. 英文正向提示詞
2. Negative Prompt
3. 繁體中文說明重點
"""
    result = ask_model(prompt)
    conversation_history += f"\nAI生成完整提示詞：{result}"
    return jsonify({"prompt": result})


@app.route("/generate_image", methods=["POST"])
def generate_image_api():
    global image_blueprint, conversation_history
    if _is_demo():
        return jsonify({"error": DEMO_IMAGE_ERROR})
    if not image_blueprint:
        return jsonify({"error": "目前沒有生成藍圖，請先輸入需求或分析圖片。"})

    from engines.providers.provider_factory import get_ai_provider
    ask_model = get_ai_provider(_anthropic_key())

    prompt = f"把以下藍圖轉成 ComfyUI 英文提示詞，只輸出提示詞，150字以內：\n{image_blueprint}"
    en_prompt = ask_model(prompt)
    if en_prompt.startswith("❌"):
        return jsonify({"error": en_prompt})
    image_url = generate_image(en_prompt, api_token=_replicate_token())
    if image_url.startswith("ERROR:"):
        return jsonify({"error": image_url.replace("ERROR:", "").strip()})

    conversation_history += f"\nAI生成圖片：{en_prompt}"
    return jsonify({"image_url": image_url, "prompt_used": en_prompt})



@app.route("/generate_multiple", methods=["POST"])
def generate_multiple_api():
    global image_blueprint, conversation_history
    if _is_demo():
        return jsonify({"error": DEMO_IMAGE_ERROR})
    if not image_blueprint:
        return jsonify({"error": "目前沒有生成藍圖，請先輸入需求或分析圖片。"})

    from engines.providers.provider_factory import get_ai_provider
    import concurrent.futures

    ask_model = get_ai_provider(_anthropic_key())

    prompt = f"""把以下藍圖轉成 ComfyUI 英文提示詞，只輸出提示詞，150字以內：

{image_blueprint}"""

    en_prompt = ask_model(prompt)
    if en_prompt.startswith("❌"):
        return jsonify({"error": en_prompt})

    # 並行生成 4 張（先捕捉 token，子執行緒沒有 request context）
    replicate_token = _replicate_token()

    def gen_one(_):
        return generate_image(en_prompt, api_token=replicate_token)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(gen_one, range(4)))

    image_urls = [r for r in results if r and not r.startswith("ERROR:")]

    if not image_urls:
        return jsonify({"error": "所有圖片生成失敗，請稍後再試"})

    return jsonify({"image_urls": image_urls, "prompt_used": en_prompt})

@app.route("/projects", methods=["GET"])
def get_projects():
    return jsonify({"projects": list_projects()})


@app.route("/save_project", methods=["POST"])
def save_project_api():
    global conversation_history, image_blueprint, workflow_blueprint, startup_blueprint, uploaded_images, current_project
    data = request.get_json()
    project_name = data.get("project_name", "").strip()
    if not project_name: return jsonify({"error": "請輸入專案名稱"})

    current_project = project_name
    valid_images = [u for u in uploaded_images if os.path.exists(u.lstrip("/"))]
    uploaded_images = valid_images
    save_project(project_name, conversation_history, image_blueprint, workflow_blueprint, startup_blueprint, uploaded_images)
    return jsonify({"message": "專案已儲存", "project_name": project_name})


@app.route("/load_project", methods=["POST"])
def load_project_api():
    global conversation_history, image_blueprint, workflow_blueprint, startup_blueprint, uploaded_images, current_project
    data = request.get_json()
    project_name = data.get("project_name", "")
    project = load_project(project_name)
    if not project: return jsonify({"error": "找不到專案"})

    current_project = project_name
    conversation_history = project.get("conversation_history", "")
    image_blueprint = project.get("image_blueprint", project.get("character_profile", ""))
    workflow_blueprint = project.get("workflow_blueprint", "")
    startup_blueprint = project.get("startup_blueprint", "")
    uploaded_images = project.get("uploaded_images", [])

    return jsonify({
        "project_name": project_name,
        "conversation_history": conversation_history,
        "image_blueprint": image_blueprint,
        "workflow_blueprint": workflow_blueprint,
        "startup_blueprint": startup_blueprint,
        "uploaded_images": uploaded_images
    })


@app.route("/delete_project", methods=["POST"])
def delete_project_api():
    data = request.get_json()
    project_name = data.get("project_name", "").strip()
    if not project_name: return jsonify({"error": "請提供專案名稱"})
    success = delete_project(project_name)
    if not success: return jsonify({"error": "找不到專案"})
    return jsonify({"message": "專案已刪除", "project_name": project_name})


@app.route("/reset", methods=["POST"])
def reset_chat():
    global conversation_history, image_blueprint, workflow_blueprint, startup_blueprint, uploaded_images
    conversation_history = ""
    image_blueprint = ""
    workflow_blueprint = ""
    startup_blueprint = ""
    uploaded_images = []
    return jsonify({"message": "對話已重置"})



# ── 歷史生成圖片 ─────────────────────────────────────
@app.route("/history", methods=["POST"])
def history_api():
    data = request.get_json()
    project_name = data.get("project_name", "").strip()
    if not project_name:
        return jsonify({"error": "請提供專案名稱"})
    images = get_generated_images(project_name)
    return jsonify({"images": images})


# ── 提示詞優化迭代 ───────────────────────────────────
@app.route("/refine_image", methods=["POST"])
def refine_image_api():
    global image_blueprint, conversation_history
    if _is_demo():
        return jsonify({"error": DEMO_IMAGE_ERROR})
    data = request.get_json()
    instruction = data.get("instruction", "").strip()
    last_prompt = data.get("last_prompt", "").strip()

    if not instruction:
        return jsonify({"error": "請輸入修改指示"})
    if not last_prompt:
        return jsonify({"error": "沒有上一張圖的提示詞"})

    from engines.providers.provider_factory import get_ai_provider
    ask_model = get_ai_provider(_anthropic_key())

    prompt = f"""
你是圖片提示詞優化師。

上一張圖的英文提示詞：
{last_prompt}

使用者想修改的地方：
{instruction}

請根據修改指示調整提示詞，只輸出新的英文提示詞，不要中文，150字以內。
"""
    new_prompt = ask_model(prompt)
    image_url = generate_image(new_prompt, api_token=_replicate_token())

    if image_url.startswith("ERROR:"):
        return jsonify({"error": image_url.replace("ERROR:", "").strip()})

    project_name = current_project
    if project_name:
        save_generated_image(project_name, new_prompt, image_url)

    conversation_history += f"\n優化提示詞：{instruction} → {new_prompt}"

    return jsonify({"image_url": image_url, "prompt_used": new_prompt})


# ── n8n JSON 下載 ────────────────────────────────────
@app.route("/export_n8n", methods=["POST"])
def export_n8n_api():
    global workflow_blueprint
    if not workflow_blueprint:
        return jsonify({"error": "目前沒有流程藍圖，請先輸入自動化需求"})

    if _is_demo():
        return jsonify({"n8n_json": demo_n8n_json()})

    from engines.providers.provider_factory import get_ai_provider
    ask_model = get_ai_provider(_anthropic_key())

    prompt = f"""
你是 n8n 自動化工程師。

請根據以下流程藍圖，生成一份完整可用的 n8n workflow JSON。

流程藍圖：
{workflow_blueprint}

規則：
1. 只輸出 JSON，不要任何說明
2. 使用真實的 n8n node types
3. 包含 nodes 和 connections
4. 觸發節點用 webhook 或 schedule
"""
    result = ask_model(prompt)

    import re
    json_match = re.search(r'```json\s*([\s\S]*?)\s*```', result)
    if json_match:
        json_str = json_match.group(1)
    else:
        json_str = result.strip()

    return jsonify({"n8n_json": json_str})


# ── 風格混合 ─────────────────────────────────────────
@app.route("/blend_styles", methods=["POST"])
def blend_styles_api():
    global image_blueprint, conversation_history
    if _is_demo():
        return jsonify({"error": DEMO_IMAGE_ERROR})
    data = request.get_json()
    project_name = data.get("project_name", "").strip()
    style_ids = data.get("style_ids", [])

    if not project_name:
        return jsonify({"error": "請提供專案名稱"})
    if len(style_ids) < 2:
        return jsonify({"error": "請至少選擇 2 個風格"})

    all_styles = get_styles(project_name)
    selected = [s for s in all_styles if s["id"] in style_ids]

    if len(selected) < 2:
        return jsonify({"error": "找不到選擇的風格"})

    from engines.style_engine import build_style_prompt
    from engines.providers.provider_factory import get_ai_provider
    ask_model = get_ai_provider(_anthropic_key())

    style_summary = build_style_prompt(selected)

    prompt = f"""
你是風格融合專家。

請把以下 {len(selected)} 種風格融合成一種新風格，生成 ComfyUI 英文提示詞。

風格資料：
{style_summary}

規則：
1. 只輸出英文提示詞
2. 融合所有風格的特色
3. 150字以內
4. 不要 Negative Prompt
"""
    en_prompt = ask_model(prompt)
    if en_prompt.startswith("❌"):
        return jsonify({"error": en_prompt})
    image_url = generate_image(en_prompt, api_token=_replicate_token())

    if image_url.startswith("ERROR:"):
        return jsonify({"error": image_url.replace("ERROR:", "").strip()})

    save_generated_image(project_name, en_prompt, image_url)
    return jsonify({"image_url": image_url, "prompt_used": en_prompt})


# ── 生成圖片分享連結 ──────────────────────────────────
@app.route("/share/<path:image_id>", methods=["GET"])
def share_image(image_id):
    from flask import redirect
    try:
        row = get_generated_image_by_id(image_id)
    except Exception:
        row = None
    if not row:
        return "找不到圖片", 404
    return redirect(row["image_url"])


# ── 兩張圖片合成（主體+背景）────────────────────────────
@app.route("/composite_images", methods=["POST"])
def composite_images_api():
    global conversation_history
    if _is_demo():
        return jsonify({"error": DEMO_IMAGE_ERROR})
    data = request.get_json()
    subject_url = data.get("subject_url", "")
    background_url = data.get("background_url", "")

    if not subject_url or not background_url:
        return jsonify({"error": "請提供主體圖和背景圖"})

    import base64, anthropic
    try:
        client = anthropic.Anthropic(api_key=_anthropic_key())
    except Exception as e:
        return jsonify({"error": f"模型連線失敗：{_scrub(str(e))}"})

    def load_image(url):
        path = url.lstrip("/")
        ext = os.path.splitext(path)[1].lower()
        media_map = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
        media_type = media_map.get(ext, "image/jpeg")
        with open(path, "rb") as f:
            data = base64.standard_b64encode(f.read()).decode("utf-8")
        return data, media_type

    try:
        subject_data, subject_media = load_image(subject_url)
        bg_data, bg_media = load_image(background_url)
    except Exception as e:
        return jsonify({"error": f"讀取圖片失敗：{_scrub(str(e))}"})

    try:
        message = client.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=500,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": "這是主體圖（第一張）和背景圖（第二張）。"},
                    {"type": "image", "source": {"type": "base64", "media_type": subject_media, "data": subject_data}},
                    {"type": "image", "source": {"type": "base64", "media_type": bg_media, "data": bg_data}},
                    {"type": "text", "text": """請分析這兩張圖，生成一段 ComfyUI 英文提示詞，把第一張圖的主體放進第二張圖的背景場景中。
    只輸出英文提示詞，150字以內，不要說明。"""}
                ]
            }]
        )

    except Exception as e:
        return jsonify({"error": f"模型呼叫失敗：{_scrub(str(e))}"})

    en_prompt = message.content[0].text.strip()
    image_url = generate_image(en_prompt, api_token=_replicate_token())

    if image_url.startswith("ERROR:"):
        return jsonify({"error": image_url.replace("ERROR:", "").strip()})

    if current_project:
        save_generated_image(current_project, en_prompt, image_url)

    conversation_history += f"\n合成圖片：{en_prompt}"

    return jsonify({"image_url": image_url, "prompt_used": en_prompt})

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5002)),
        debug=os.environ.get("FLASK_DEBUG", "").lower() in ("1", "true", "yes"),
    )
