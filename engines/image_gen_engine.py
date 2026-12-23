import os
import replicate
from dotenv import load_dotenv

from engines.byok import scrub_secrets

load_dotenv()


def generate_image(prompt: str, negative_prompt: str = "", api_token: str = None) -> str:
    """傳入英文提示詞，用 FLUX.1 生成圖片，回傳圖片 URL。

    使用者自備 Replicate Token（header）優先，其次環境變數
    REPLICATE_API_TOKEN；token 只用於當次呼叫，不寫入環境或檔案。
    """
    token = api_token or os.getenv("REPLICATE_API_TOKEN")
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
                "output_quality": 90
            }
        )
        if output and len(output) > 0:
            return str(output[0])
        return ""
    except Exception as e:
        return f"ERROR:{scrub_secrets(str(e), [token])}"
