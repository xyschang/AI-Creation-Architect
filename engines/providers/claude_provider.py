import os
import anthropic
from dotenv import load_dotenv

load_dotenv()

_client = None


def _get_client(api_key=None):
    """Lazy init：import 時不建 client，無金鑰也能載入模組（Demo 降級）。

    使用者自備金鑰（header）每次建立獨立 client、用完即丟，不快取；
    環境變數金鑰才用模組層快取。
    """
    if api_key:
        return anthropic.Anthropic(api_key=api_key)
    global _client
    if _client is None:
        _client = anthropic.Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
    return _client


def ask_model(prompt: str, api_key: str = None) -> str:
    """
    傳入 prompt 字串，回傳 Claude 的回答文字。
    """
    try:
        message = _get_client(api_key).messages.create(
            model="claude-sonnet-4-6",
            max_tokens=2048,
            messages=[
                {"role": "user", "content": prompt}
            ]
        )
        return message.content[0].text

    except anthropic.AuthenticationError:
        return "❌ Anthropic API Key 無效，請檢查設定面板輸入的金鑰（或伺服器 .env 的 ANTHROPIC_API_KEY）"

    except anthropic.RateLimitError:
        return "❌ 超過使用限制，請稍後再試"

    except Exception as e:
        from engines.byok import scrub_secrets
        return f"❌ Claude API 錯誤：{scrub_secrets(str(e), [api_key, os.getenv('ANTHROPIC_API_KEY')])}"
