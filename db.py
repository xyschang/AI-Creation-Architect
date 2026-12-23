"""資料庫層：PostgreSQL 優先，無 DATABASE_URL 或連不上時降級本地 SQLite。

降級時不 crash，讓無金鑰展示也能走完風格庫／歷史圖片／專案儲存動線；
實際使用的後端由 DB_BACKEND 標示（"postgresql" 或 "sqlite"），
前端與 /api/status 會誠實顯示。
"""
import os
import sqlite3

from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")
SQLITE_PATH = os.getenv("SQLITE_PATH", "local_data.db")

DB_BACKEND = "sqlite"  # init_db() 後更新為實際後端


def _pg_conn():
    import psycopg2
    from psycopg2.extras import RealDictCursor

    return psycopg2.connect(DATABASE_URL, cursor_factory=RealDictCursor, connect_timeout=5)


def _sqlite_conn():
    conn = sqlite3.connect(SQLITE_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _use_postgres() -> bool:
    return bool(DATABASE_URL) and DB_BACKEND == "postgresql"


def init_db():
    """建立資料表；PostgreSQL 不可用時降級 SQLite，回傳實際後端名稱。"""
    global DB_BACKEND
    if DATABASE_URL:
        try:
            conn = _pg_conn()
            cur = conn.cursor()
            cur.execute("""
                CREATE TABLE IF NOT EXISTS project_styles (
                    id SERIAL PRIMARY KEY,
                    project_name TEXT NOT NULL,
                    image_url TEXT NOT NULL,
                    style_analysis TEXT,
                    color_tone TEXT,
                    visual_style TEXT,
                    lighting TEXT,
                    composition TEXT,
                    atmosphere TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            cur.execute("""
                CREATE TABLE IF NOT EXISTS generated_images (
                    id SERIAL PRIMARY KEY,
                    project_name TEXT NOT NULL,
                    prompt_used TEXT,
                    image_url TEXT,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
            conn.commit()
            cur.close()
            conn.close()
            DB_BACKEND = "postgresql"
            print("✅ 資料庫初始化完成（PostgreSQL）")
            return DB_BACKEND
        except Exception as e:
            print(f"⚠️ PostgreSQL 連線失敗，降級本地 SQLite：{e}")

    conn = _sqlite_conn()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS project_styles (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_name TEXT NOT NULL,
            image_url TEXT NOT NULL,
            style_analysis TEXT,
            color_tone TEXT,
            visual_style TEXT,
            lighting TEXT,
            composition TEXT,
            atmosphere TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS generated_images (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_name TEXT NOT NULL,
            prompt_used TEXT,
            image_url TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)
    conn.commit()
    conn.close()
    DB_BACKEND = "sqlite"
    print(f"✅ 資料庫初始化完成（本地 SQLite：{SQLITE_PATH}，Demo 降級）")
    return DB_BACKEND


def _execute(sql_pg, sql_sqlite, params=(), fetch=None):
    """fetch: None（寫入）/ 'all' / 'one'。回傳 dict 或 dict list。"""
    if _use_postgres():
        conn = _pg_conn()
        try:
            cur = conn.cursor()
            cur.execute(sql_pg, params)
            result = None
            if fetch == "all":
                result = [dict(r) for r in cur.fetchall()]
            elif fetch == "one":
                row = cur.fetchone()
                result = dict(row) if row else None
            conn.commit()
            cur.close()
            return result
        finally:
            conn.close()
    conn = _sqlite_conn()
    try:
        cur = conn.execute(sql_sqlite, params)
        result = None
        if fetch == "all":
            result = [dict(r) for r in cur.fetchall()]
        elif fetch == "one":
            row = cur.fetchone()
            result = dict(row) if row else None
        conn.commit()
        return result
    finally:
        conn.close()


def save_style(project_name, image_url, analysis_text, parsed):
    """儲存風格分析結果"""
    params = (
        project_name,
        image_url,
        analysis_text,
        parsed.get("color_tone", ""),
        parsed.get("visual_style", ""),
        parsed.get("lighting", ""),
        parsed.get("composition", ""),
        parsed.get("atmosphere", ""),
    )
    cols = "(project_name, image_url, style_analysis, color_tone, visual_style, lighting, composition, atmosphere)"
    _execute(
        f"INSERT INTO project_styles {cols} VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
        f"INSERT INTO project_styles {cols} VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        params,
    )


def get_styles(project_name):
    """取得某專案所有風格資料"""
    return _execute(
        "SELECT * FROM project_styles WHERE project_name = %s ORDER BY created_at DESC, id DESC",
        "SELECT * FROM project_styles WHERE project_name = ? ORDER BY created_at DESC, id DESC",
        (project_name,),
        fetch="all",
    )


def delete_style(style_id):
    """刪除單筆風格"""
    _execute(
        "DELETE FROM project_styles WHERE id = %s",
        "DELETE FROM project_styles WHERE id = ?",
        (style_id,),
    )


def save_generated_image(project_name, prompt_used, image_url):
    """儲存生成圖片紀錄"""
    _execute(
        "INSERT INTO generated_images (project_name, prompt_used, image_url) VALUES (%s, %s, %s)",
        "INSERT INTO generated_images (project_name, prompt_used, image_url) VALUES (?, ?, ?)",
        (project_name, prompt_used, image_url),
    )


def get_generated_images(project_name):
    """取得某專案所有生成圖片"""
    return _execute(
        "SELECT * FROM generated_images WHERE project_name = %s ORDER BY created_at DESC, id DESC",
        "SELECT * FROM generated_images WHERE project_name = ? ORDER BY created_at DESC, id DESC",
        (project_name,),
        fetch="all",
    )


def get_generated_image_by_id(image_id):
    """依 id 取得單筆生成圖片（分享連結用）"""
    return _execute(
        "SELECT image_url FROM generated_images WHERE id = %s",
        "SELECT image_url FROM generated_images WHERE id = ?",
        (image_id,),
        fetch="one",
    )
