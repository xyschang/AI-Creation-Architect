import os
from dotenv import load_dotenv

load_dotenv()


def get_ai_provider(api_key: str = None):
    """回傳 ask_model(prompt) 函式。

    優先序：
    1. AI_PROVIDER=ollama → 本機 Ollama 為主；連不上且有 Anthropic
       金鑰（BYOK 或環境變數）時自動備援 Claude。
    2. 有 Anthropic 金鑰（BYOK header 優先，其次環境變數）→ Claude。
    3. AI_PROVIDER=claude 但無金鑰 → Claude（會回友善錯誤）。
    4. 都沒有 → Ollama（本機預設位址，連不上誠實回報；
       無金鑰展示動線由 Demo 模式在上層攔截）。
    """
    provider = os.getenv("AI_PROVIDER", "").lower()

    if provider == "ollama":
        from engines.providers.ollama_provider import ask_model as ollama_ask

        def ask_with_fallback(prompt: str) -> str:
            result = ollama_ask(prompt)
            if result.startswith("❌") and api_key:
                from engines.providers.claude_provider import ask_model as claude_ask
                return claude_ask(prompt, api_key=api_key)
            return result

        return ask_with_fallback

    if api_key:
        from engines.providers.claude_provider import ask_model
        return lambda prompt: ask_model(prompt, api_key=api_key)

    if provider == "claude" or os.getenv("ANTHROPIC_API_KEY"):
        from engines.providers.claude_provider import ask_model
        return ask_model

    from engines.providers.ollama_provider import ask_model
    return ask_model
