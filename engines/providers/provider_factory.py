import os
from dotenv import load_dotenv

load_dotenv()


def get_ai_provider(api_key: str = None):
    """回傳 ask_model(prompt) 函式。

    使用者自備 Anthropic 金鑰（header）優先；其次環境變數
    ANTHROPIC_API_KEY 或 AI_PROVIDER=claude；都沒有才用 Ollama stub。
    """
    if api_key:
        from engines.providers.claude_provider import ask_model
        return lambda prompt: ask_model(prompt, api_key=api_key)

    provider = os.getenv("AI_PROVIDER", "").lower()
    if provider == "claude" or (provider != "ollama" and os.getenv("ANTHROPIC_API_KEY")):
        from engines.providers.claude_provider import ask_model
        return ask_model

    from engines.providers.ollama_provider import ask_model
    return ask_model
