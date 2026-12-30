"""無金鑰 Demo 模式：預錄回覆與範例藍圖。

沒有 ANTHROPIC_API_KEY（或 DEMO_MODE=1）時啟用，讓展示者不用
Ollama / Anthropic / Replicate 就能走完「模式切換 → 藍圖 → 專案儲存」動線。
所有回覆都明確標示為 Demo 範例，不冒充真實模型輸出。
"""
import os


def is_demo_mode(api_key: str = None) -> bool:
    # 使用者自備金鑰（BYOK header）即切真實模式；
    # 伺服器環境變數金鑰同理。都沒有才降級 Demo。
    # DEMO_MODE=1 表示伺服器預設 Demo，但使用者自備金鑰仍可啟用真實模型。
    if api_key:
        return False
    if os.getenv("DEMO_MODE", "").strip().lower() in ("1", "true", "yes"):
        return True
    # AI_PROVIDER=ollama 或有設 OLLAMA_BASE_URL 時用本機 Ollama，
    # 不降級 Demo（連不上時由 provider 誠實回報）。
    if os.getenv("AI_PROVIDER", "").lower() == "ollama" or os.getenv("OLLAMA_BASE_URL"):
        return False
    return not os.getenv("ANTHROPIC_API_KEY")


DEMO_NOTICE = "（Demo 模式：以下為預錄範例回覆，未連接真實模型。輸入你自己的 Anthropic API Key，或在本機以 AI_PROVIDER=ollama 連 Ollama 後即切換為真實 AI。）"

_IMAGE_BLUEPRINT = """【主體藍圖】
- 主體名稱：未來感黑色電動機車（範例）
- 主體外觀：低趴流線車身、無外露排氣管、LED 環形頭燈
- 重要特徵：霧面黑烤漆、碳纖維側殼、單座尾殼
- 不要改變的部分：車身比例、頭燈形狀、霧面黑主色

【風格藍圖】
- 視覺風格：寫實產品攝影、電影感打光
- 色調：深灰黑為主，霓虹藍紫點綴
- 光線：夜間側逆光，地面濕潤反光
- 質感：金屬與碳纖維高光細節
- 整體氛圍：冷冽、速度感、未來城市

【場景藍圖】
- 場景位置：雨後夜晚的城市街道
- 背景元素：霓虹招牌倒影、遠處車流光軌
- 時間感：深夜

【固定規則】
- 後續生成必須保持：同一台車的外觀與配色
- 後續生成可以變化：場景、角度、光線強弱
- 避免出現：多餘人物、變形車輪、浮水印"""

_WORKFLOW_BLUEPRINT = """【流程藍圖】
- 目前流程：每週手動匯出 CSV → Excel 整理 → 寄給團隊（範例）
- 主要痛點：人工複製貼上易出錯、耗時約 2 小時
- 重複性工作：欄位清理、樞紐彙總、寄信
- 資料來源：系統匯出的 CSV
- 輸出結果：彙總報表 + Email 通知

【自動化藍圖】
- 可自動化步驟：定時抓檔、清理欄位、彙總、寄送
- 推薦工具：Python（pandas）或 n8n
- 技術方向：排程觸發 → 資料清理 → 產生報表 → 通知
- 第一版 MVP：先自動化「清理 + 彙總」，寄信維持人工確認

【建議下一步】
1. 確認 CSV 欄位是否每週固定
2. 先寫一支清理腳本驗證輸出
3. 再接排程與通知"""

_STARTUP_BLUEPRINT = """【需求藍圖】
- 目標客群：有重複整理報表需求的小團隊（範例）
- 核心痛點：手動整理耗時且易錯
- 現有解決方案的缺點：試算表範本維護成本高

【產品藍圖】
- 核心功能：上傳 CSV → 自動清理彙總 → 一鍵寄送
- MVP 範圍（第一版只做什麼）：單一格式 CSV 的清理與彙總
- 使用者旅程：上傳 → 預覽 → 確認 → 匯出

【商業藍圖】
- 獲利模式：訂閱制
- 定價策略：依每月處理筆數分級
- 成長路徑：先服務單一產業，再擴充格式支援

【建議下一步】
1. 訪談 3 位目標使用者確認痛點
2. 做出可上傳的最小原型"""

_CLARIFY_REPLY = """我先幫你把想法整理一下（範例）：

【我理解你的需求是】
你有一個初步想法，想先弄清楚目標、對象與完成標準，再決定下一步。

【目前最需要釐清的是】
這個成果主要是給誰看／用？完成時你希望它長什麼樣子？

【你可以這樣告訴我】
1. 「我想做一個給___用的___，主要是解決___」
2. 「我希望最後能產出___，時間大概___」
3. 「我已經有___，還缺___」"""


def detect_demo_intent(message: str) -> dict:
    """關鍵字版意圖判斷（Demo 用，不呼叫模型）。"""
    text = message.lower()
    if any(k in text for k in ("圖片", "生成圖", "畫", "角色", "機車", "產品圖", "image")):
        return {"mode": "image", "blueprint": "image"}
    if any(k in text for k in ("自動化", "流程", "excel", "報表", "n8n", "email", "串接")):
        return {"mode": "consultant", "blueprint": "workflow"}
    if any(k in text for k in ("創業", "app", "saas", "產品想法", "商業模式")):
        return {"mode": "consultant", "blueprint": "startup"}
    return {"mode": "clarify", "blueprint": "general"}


def demo_round(mode: str, user_message: str, blueprint_type: str):
    """回傳 (reply, blueprint)，格式與真實 run_ai_round 一致。"""
    if blueprint_type == "image" or mode == "image":
        blueprint = _IMAGE_BLUEPRINT
        reply = (
            f"收到你的圖片需求：「{user_message}」\n\n"
            "我已整理成 Generation Blueprint（右側面板）：主體、風格、場景與固定規則都先定好，"
            "之後生成圖片時就能保持同一主體不跑掉。\n\n"
            f"{blueprint}\n\n"
            "【建議補充】\n1. 想要白天還是夜晚場景？\n2. 畫面比例要直式還是橫式？\n\n"
            + DEMO_NOTICE
        )
        return reply, blueprint
    if blueprint_type == "workflow":
        blueprint = _WORKFLOW_BLUEPRINT
        reply = (
            f"收到你的自動化需求：「{user_message}」\n\n"
            "我先拆成目前流程、痛點與可自動化步驟，整理成流程藍圖（右側面板）。\n\n"
            f"{blueprint}\n\n" + DEMO_NOTICE
        )
        return reply, blueprint
    if blueprint_type == "startup":
        blueprint = _STARTUP_BLUEPRINT
        reply = (
            f"收到你的產品想法：「{user_message}」\n\n"
            "我先整理成需求、產品與商業三層藍圖（右側面板）。\n\n"
            f"{blueprint}\n\n" + DEMO_NOTICE
        )
        return reply, blueprint
    return f"{_CLARIFY_REPLY}\n\n{DEMO_NOTICE}", ""


def demo_prompt(blueprint: str) -> str:
    return (
        "1. English prompt（Demo 範例）:\n"
        "A futuristic matte-black electric motorcycle with a circular LED headlight, "
        "carbon-fiber side panels, parked on a rain-wet city street at night, "
        "neon blue and purple reflections, cinematic rim lighting, photorealistic product photography\n\n"
        "2. Negative Prompt:\n"
        "deformed wheels, extra people, watermark, blurry, low quality\n\n"
        "3. 繁體中文說明重點：\n"
        "依右側藍圖的主體／風格／場景／固定規則組裝；真實模式會由模型依你的藍圖即時生成。\n\n"
        + DEMO_NOTICE
    )


def demo_n8n_json() -> str:
    return (
        '{\n'
        '  "_demo": "Demo 模式範例，未連接真實模型",\n'
        '  "nodes": [\n'
        '    {"name": "每週排程", "type": "n8n-nodes-base.scheduleTrigger", "parameters": {}},\n'
        '    {"name": "讀取 CSV", "type": "n8n-nodes-base.readBinaryFile", "parameters": {}},\n'
        '    {"name": "寄送報表", "type": "n8n-nodes-base.emailSend", "parameters": {}}\n'
        '  ],\n'
        '  "connections": {}\n'
        '}'
    )


def demo_vision_analysis() -> str:
    return (
        "（Demo 模式：未連接 Vision 模型，以下為範例藍圖，"
        "不是對這張圖片的真實分析。）\n\n" + _IMAGE_BLUEPRINT
    )


def demo_style() -> dict:
    return {
        "raw": "demo",
        "color_tone": "深色調、霓虹點綴（Demo 範例）",
        "visual_style": "寫實攝影（Demo 範例）",
        "lighting": "側逆光（Demo 範例）",
        "composition": "中心構圖（Demo 範例）",
        "atmosphere": "冷冽未來感（Demo 範例）",
        "style_keywords": "cinematic, neon, photorealistic, dark, futuristic",
    }
