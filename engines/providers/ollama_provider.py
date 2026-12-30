"""Ollama provider：本機 Ollama HTTP API（/api/chat）。

設定（環境變數）：
- OLLAMA_BASE_URL：預設 http://127.0.0.1:11434
  本機執行時指向自己電腦的 Ollama；部署在 Render 等雲端時，
  127.0.0.1 是雲端主機自己、連不到家裡電腦，需改填可達的
  通道位址（例如 Tailscale / tunnel），否則會誠實回報連不上。
- OLLAMA_MODEL：預設 arei:0.1（作者本機模型），可改任何已 pull 的模型。
- OLLAMA_TIMEOUT：秒，預設 120。
"""
import json
import os
import urllib.error
import urllib.request


def ollama_base_url() -> str:
    return os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")


def ollama_model() -> str:
    return os.getenv("OLLAMA_MODEL", "arei:0.1")


def ask_model(prompt: str) -> str:
    base = ollama_base_url()
    model = ollama_model()
    payload = json.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "stream": False,
    }).encode("utf-8")
    req = urllib.request.Request(
        f"{base}/api/chat",
        data=payload,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    timeout = float(os.getenv("OLLAMA_TIMEOUT", "120"))
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        detail = ""
        try:
            detail = e.read().decode("utf-8", "ignore")[:200]
        except Exception:
            pass
        if e.code == 404:
            return (f"❌ Ollama 找不到模型「{model}」，請先在 Ollama 電腦執行 "
                    f"`ollama pull {model}`，或用 OLLAMA_MODEL 改成已有的模型。")
        return f"❌ Ollama 回應錯誤（HTTP {e.code}）：{detail}"
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return (f"❌ 連不上 Ollama（{base}）：{e}。"
                "請確認 Ollama 已啟動；若本站部署在雲端（Render），"
                "雲端連不到你家電腦的 127.0.0.1，需把 OLLAMA_BASE_URL "
                "設成可達的通道位址，或改用 Anthropic BYOK。")
    text = (data.get("message") or {}).get("content", "").strip()
    if not text:
        return "❌ Ollama 回傳空內容，請換模型或稍後再試。"
    return text
