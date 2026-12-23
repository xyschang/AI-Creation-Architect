"""使用者自備金鑰（BYOK）共用工具。

金鑰只由瀏覽器 localStorage 保存，透過 header 傳給後端當次使用；
後端不寫入 DB／檔案／log，也不把金鑰值回傳給前端。
"""

REDACTED = "[已隱藏金鑰]"


def scrub_secrets(text, secrets) -> str:
    """把文字中出現的金鑰字串抹除，避免錯誤訊息或 log 洩漏。"""
    if text is None:
        return ""
    result = str(text)
    for secret in secrets or []:
        if secret:
            result = result.replace(str(secret), REDACTED)
    return result
