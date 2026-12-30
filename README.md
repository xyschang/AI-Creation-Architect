# AI Creation Architect

把模糊想法整理成清楚需求、生成藍圖（Generation Blueprint）與完整提示詞的 AI 輔助系統。
支援三種模式（需求澄清／AI 顧問／圖片提示詞）、Vision 圖片分析、風格資料庫、
ComfyUI 本機圖片生成、n8n 流程匯出與專案儲存。AI 對話可接本機 Ollama，
或以 Anthropic API Key（BYOK）備援。

> **無金鑰也能展示**：沒有設定任何 API 金鑰時，系統自動進入 Demo 模式
> （預錄範例回覆＋範例藍圖，資料庫降級本地 SQLite），
> 「模式切換 → 藍圖 → 專案儲存」動線可完整操作，畫面上會明確標示 Demo。
>
> **使用者自備金鑰（BYOK）**：本專案**沒有內建任何 API Key**。使用者可在頁面
> 「自備金鑰設定」輸入自己的 Anthropic API Key 與 Replicate API Token 啟用真實模型；
> 金鑰只存使用者自己的瀏覽器（localStorage），透過 header 傳給後端當次使用，
> **伺服器不儲存**、不寫入資料庫或 log。清除瀏覽器資料金鑰即消失，共用電腦請勿儲存。

## 首頁畫面

![首頁](docs/images/homepage.png)

## 需求澄清模式

![需求澄清](docs/images/clarify-mode.png)

## AI 顧問模式

![AI顧問](docs/images/consultant-mode.png)

## 圖片提示詞模式

![圖片模式](docs/images/image-mode.png)

## Vision AI 分析

![Vision](docs/images/vision-analysis.png)

## 專案管理

![Project](docs/images/project-management.png)

## 主要功能

- **三種模式**：需求澄清／AI 顧問／圖片提示詞，另有自動判斷模式與一鍵範例
- **生成藍圖**：主體／風格／場景藍圖＋固定規則，右側面板即時呈現
- **完整提示詞**：英文正向提示詞＋Negative Prompt＋中文說明
- **ComfyUI 本機生圖**：一鍵生成、4 張變體、提示詞優化迭代（預設連 `127.0.0.1:8188`，模型與參數可由環境變數設定）
- **Ollama 本機對話**：`AI_PROVIDER=ollama` 時 AI 對話走本機 Ollama，連不上且有 Anthropic 金鑰時自動備援
- **Vision 圖片分析**：上傳參考圖分析成藍圖、風格資料庫儲存與混合（需 Anthropic 金鑰）
- **專案管理**：儲存／載入／刪除專案，聊天紀錄與藍圖一併保存
- **n8n 匯出**：流程藍圖匯出 n8n workflow JSON
- **真實連線狀態**：頁面狀態條實際探測 Ollama／ComfyUI 連線，連不上就顯示未連接，不顯示假狀態、不生成假圖片
- **無金鑰 Demo**：未連接模型時明確標示預錄範例，不冒充真實 AI 輸出

## 功能特色

- 三模式入口卡＋範例輸入一鍵帶入（需求澄清／AI 顧問／圖片提示詞），另有自動判斷模式
- 多角色 AI 內部分析後整合回答（`engines/ai_roles.py` 定義各模式專家角色）
- 串流回覆（SSE，`/chat_stream`）
- Generation Blueprint：主體藍圖／風格藍圖／場景藍圖／固定規則，右側面板即時呈現
- Vision AI 圖片分析，整理成藍圖
- 風格資料庫：上傳圖片分析風格並儲存，可照風格生成、混合風格
- 完整提示詞生成（英文正向＋Negative Prompt＋中文說明）
- ComfyUI 一鍵生成圖片、4 張變體、提示詞優化迭代、主體＋背景合成（Replicate FLUX 為可選備援，`IMAGE_PROVIDER=replicate`）
- 流程藍圖匯出 n8n workflow JSON
- 專案儲存／載入／刪除（JSON 檔），聊天紀錄與藍圖一併保存
- 無金鑰 Demo 降級模式；PostgreSQL 不可用時自動降級本地 SQLite 並誠實標示
- 使用者自備金鑰（BYOK）設定面板：Anthropic／Replicate 金鑰只存瀏覽器 localStorage、header 當次使用，含測試連線與清除；生圖狀態由 `/api/status` 實際探測 ComfyUI 連線，連不上標記「生圖未連接」，不生成假圖片
- 手機版抽屜 UI（側欄／藍圖面板滑入）

## 技術棧

| 層 | 技術 | 用途 |
|---|---|---|
| 後端 | Python + Flask | 路由、SSE 串流、檔案上傳 |
| AI 對話 | Anthropic Claude API（`claude-sonnet-4-6`） | 多角色分析、藍圖生成、Vision、風格分析 |
| AI Provider 抽象 | `engines/providers/`（factory 切換） | Claude／Ollama 切換（Ollama 目前為 stub，未實作） |
| 圖片生成 | Replicate（FLUX Schnell） | 一鍵生圖、變體、合成 |
| 資料庫 | PostgreSQL（psycopg2）；降級 SQLite | 風格資料庫、生成圖片紀錄 |
| 專案儲存 | JSON 檔（`projects/`） | 對話、藍圖、上傳圖片清單 |
| 前端 | HTML + CSS + 原生 JavaScript | 三欄版面、串流渲染、手機抽屜 |
| 部署 | Gunicorn（`Procfile`） | Render 等平台 |

## 系統流程

```text
使用者輸入文字 / 上傳圖片
        ↓
模式判斷（自動判斷或手動選擇）
        ↓
需求澄清 / AI 顧問 / 圖片提示詞
        ↓
多角色 AI 內部分析（engines/ai_roles.py）
        ↓
Generation Blueprint Engine
        ↓
主體藍圖 / 風格藍圖 / 場景藍圖 / 固定規則
        ↓
完整提示詞生成 / FLUX 生圖 / n8n JSON 匯出
        ↓
專案儲存 / 載入 / 刪除
        ↓
持續對話與需求更新
```

## 主要模式

### 需求澄清模式

適合只有初步想法、需要 AI 協助整理目標與完成標準的使用者。

### AI 顧問模式

適合自動化流程、系統規劃、工作流程整理，產出流程藍圖並可匯出 n8n JSON。

### 圖片提示詞模式

適合 AI 圖片創作者，建立生成藍圖並產生完整提示詞，進而一鍵生成圖片。

## Generation Blueprint

Generation Blueprint 是本專案的核心概念，分成：

- 主體藍圖
- 風格藍圖
- 場景藍圖
- 固定規則

這讓 AI 不只是生成文字，而是把模糊需求整理成可持續修改與保存的創作規格。

## 本機執行

### 1. 建立虛擬環境並安裝套件

Windows PowerShell（已下載並在專案資料夾內時，跳過前兩行 clone / cd）：
```powershell
git clone https://github.com/xyschang/AI-Creation-Architect.git
cd AI-Creation-Architect
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

macOS / Linux：
```bash
git clone https://github.com/xyschang/AI-Creation-Architect.git
cd AI-Creation-Architect
python3 -m venv .venv
./.venv/bin/python -m pip install -r requirements.txt
```

### 2.（選用）設定金鑰：BYOK 或環境變數

不設定任何金鑰即可用 Demo 模式啟動。要連接真實模型有兩種方式：

1. **使用者自備金鑰（BYOK，推薦公開部署）**：開啟首頁後在「自備金鑰設定」面板
   輸入自己的 Anthropic API Key 與 Replicate API Token，按「儲存金鑰」即切換真實模式，
   可先按「測試連線」確認。金鑰只存在你自己的瀏覽器（localStorage），
   每次請求透過 header（`X-Anthropic-Api-Key`／`X-Replicate-Api-Token`）傳給後端當次使用，
   **伺服器不儲存**、不寫入資料庫或 log，也不回傳金鑰值。
   清除瀏覽器資料金鑰就消失；共用電腦請勿儲存，用完按「清除金鑰」。
2. **伺服器環境變數（本機自用）**：在專案根目錄建立 `.env`（參考 `.env.example`，
   不要提交到 Git），填入下方「環境變數」清單中的名稱。header 金鑰優先於環境變數。

### 3. 啟動

Windows PowerShell：
```powershell
.\.venv\Scripts\python.exe app.py
# 開瀏覽器 http://127.0.0.1:5000
# 指定埠號：$env:PORT=5102; .\.venv\Scripts\python.exe app.py
```

macOS / Linux：
```bash
./.venv/bin/python app.py
# 開瀏覽器 http://127.0.0.1:5000
# 指定埠號：PORT=5102 ./.venv/bin/python app.py
```

正式部署（Gunicorn，`Procfile` 已設定）：

```bash
gunicorn app:app
```

### 4. 確認模式

開啟首頁：狀態條會實際探測 Ollama／ComfyUI 連線並誠實顯示已連接或未連接；
未連接模型時明確標示 Demo 預錄範例。
也可呼叫 `GET /api/status` 查看 `ai_provider`、`ollama.reachable`、`comfyui.reachable`
（只回狀態，不回金鑰值），或 `POST /api/settings/verify`（帶金鑰 header）測試連線。

本機 Ollama＋ComfyUI 啟動範例（Windows PowerShell）：

```powershell
$env:AI_PROVIDER="ollama"; $env:OLLAMA_MODEL="arei:0.1"
.\.venv\Scripts\python.exe app.py
```

> 注意：部署在 Render 等雲端時，雲端主機連不到你家電腦的
> `127.0.0.1:11434`（Ollama）與 `127.0.0.1:8188`（ComfyUI）。
> 雲端要連本機服務，需把 `OLLAMA_BASE_URL`／`COMFYUI_BASE_URL`
> 設成可達的通道位址（Tailscale／tunnel），否則頁面會誠實顯示未連接。

### Render 部署

`Procfile` 已設定 `web: gunicorn app:app`，Render 連接 GitHub repo 後自動部署。
公開展示時**伺服器環境變數不要放任何金鑰**：訪客用 BYOK 自備金鑰啟用真實模型，
未填金鑰者自動 Demo。免費方案檔案系統為暫存，SQLite 與專案 JSON 重啟可能重置，
需要持久化請設定 `DATABASE_URL`（PostgreSQL）。

## 環境變數

只列名稱，值請自行在 `.env` 或部署平台設定，不要寫進程式或提交到 Git。

| 名稱 | 必填 | 用途 |
|---|---|---|
| `ANTHROPIC_API_KEY` | 否 | Claude 對話／Vision／風格分析；未設定且使用者未自備金鑰時自動 Demo |
| `REPLICATE_API_TOKEN` | 否 | 備援生圖（`IMAGE_PROVIDER=replicate` 時）；未設定時生圖回傳友善錯誤、不假造圖片 |
| `DATABASE_URL` | 否 | PostgreSQL 連線字串；未設定或連不上時降級本地 SQLite |
| `AI_PROVIDER` | 否 | AI provider 切換（`claude`／`ollama`）；`ollama` 時對話走本機 Ollama、Anthropic 金鑰備援 |
| `OLLAMA_BASE_URL` | 否 | Ollama 位址（預設 `http://127.0.0.1:11434`） |
| `OLLAMA_MODEL` | 否 | Ollama 模型（預設 `arei:0.1`，需先 `ollama pull`） |
| `IMAGE_PROVIDER` | 否 | 生圖 provider（`comfy` 預設／`replicate` 備援） |
| `COMFYUI_BASE_URL` | 否 | ComfyUI 位址（預設 `http://127.0.0.1:8188`） |
| `COMFY_CHECKPOINT` | 否 | ComfyUI 底模檔名（預設 `WAI-Nsfw-Illustrious-17.safetensors`） |
| `COMFY_WIDTH`／`COMFY_HEIGHT` | 否 | 生圖尺寸（預設 832x1216） |
| `DEMO_MODE` | 否 | 設為 `1` 伺服器預設 Demo（使用者自備金鑰仍可切真實模式） |
| `SQLITE_PATH` | 否 | 降級 SQLite 檔案路徑（預設 `local_data.db`） |
| `PORT` | 否 | 伺服器埠號（預設 5000） |
| `FLASK_DEBUG` | 否 | 設為 `1` 開啟 Flask debug（預設關閉） |

## 專案架構

```text
ai-creation-architect
├── app.py                  # Flask 主程式：路由、前後端溝通、Demo 降級判斷
├── db.py                   # 資料庫層：PostgreSQL 優先，降級本地 SQLite
├── Procfile                # web: gunicorn app:app
├── requirements.txt
├── README.md
├── engines/
│   ├── ai_engine.py        # AI 對話核心：多角色分析與藍圖整合
│   ├── ai_roles.py         # 各模式 AI 專家角色定義
│   ├── intent_engine.py    # 自動模式意圖判斷
│   ├── blueprint_engine.py # Generation Blueprint 整理
│   ├── vision_engine.py    # Vision 圖片分析（Claude Vision）
│   ├── style_engine.py     # 風格分析與風格提示詞組裝
│   ├── image_gen_engine.py # Replicate FLUX 圖片生成
│   ├── demo_engine.py      # 無金鑰 Demo：預錄回覆與範例藍圖
│   ├── byok.py             # 使用者自備金鑰：錯誤訊息金鑰抹除
│   └── providers/
│       ├── provider_factory.py  # 依 AI_PROVIDER 切換 provider
│       ├── claude_provider.py   # Claude API（lazy init client）
│       └── ollama_provider.py   # Ollama（目前為 stub，未實作）
├── managers/
│   └── project_manager.py  # 專案 JSON 儲存／載入／刪除
├── templates/
│   └── index.html          # 三欄介面、模式卡、串流渲染、手機抽屜
├── static/
│   ├── style.css
│   ├── logo.png
│   └── uploads/            # 使用者上傳圖片（gitignore）
├── projects/               # 儲存的專案 JSON（gitignore）
└── docs/images/            # README 截圖
```

### 核心模組說明

#### app.py

Flask 主程式，負責路由、前後端溝通、串流回覆與系統整合；
無金鑰時在此判斷進入 Demo 模式，各端點回傳預錄範例或友善錯誤，不冒充真實生成。

#### engines/ai_engine.py

AI 對話核心：依模式載入多個專家角色逐一分析，再整合為最終回答與藍圖。

#### engines/ai_roles.py

定義需求澄清／AI 顧問／圖片提示詞／創業藍圖各模式下的 AI 專家角色與工作內容。

#### engines/vision_engine.py

Vision 圖片分析模組，使用 Claude Vision 分析圖片並整理成 Generation Blueprint。
Client 為 lazy init，import 時不建連線，無金鑰也能載入。

#### engines/style_engine.py

分析圖片視覺風格（色調／風格／光線／構圖／氛圍），
並把多筆風格資料組裝成生成提示詞用的風格描述。

#### engines/demo_engine.py

無金鑰 Demo 模式的預錄回覆、範例藍圖與關鍵字意圖判斷，
讓展示者不用任何金鑰就能走完完整動線；所有範例都明確標示為 Demo。

#### managers/project_manager.py

專案儲存、讀取、刪除與管理（JSON 檔）。

#### db.py

風格資料庫與生成圖片紀錄的資料庫層。
有 `DATABASE_URL` 用 PostgreSQL；未設定或連不上時自動降級本地 SQLite，
實際後端由 `/api/status` 與首頁橫幅誠實標示。

## 專案狀態

目前完成：

- Flask 網頁介面（三欄＋手機抽屜）
- 三模式入口卡、範例一鍵帶入、自動判斷模式
- 多角色 AI 對話與串流回覆
- Vision AI 圖片分析、風格資料庫
- Generation Blueprint 與完整提示詞生成
- FLUX 生圖、變體、優化迭代、圖片合成
- n8n JSON 匯出
- 專案管理（儲存／載入／刪除）
- 無金鑰 Demo 降級模式、SQLite 資料庫降級
- 使用者自備金鑰（BYOK）：設定面板、測試連線、圖片合成金鑰標記

未來規劃：

- Ollama 本機模型 provider 實作
- 圖片資料夾批次分析、風格 DNA 整理
- Composition Blueprint 構圖藍圖
- ComfyUI / Stable Diffusion 本機生成整合
- 多模型協作
