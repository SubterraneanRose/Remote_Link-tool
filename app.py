"""
链接小工具：短链（SQLite）+ 二维码（PNG）
适用于云主机 (如Ubuntu），监听 0.0.0.0 便于远程访问。

部署示例：
  pip install -r requirements.txt
  python app.py

生产环境（可选）：
  pip install gunicorn
  gunicorn -w 2 -b 0.0.0.0:5000 app:app
"""

from __future__ import annotations

import base64
import os
import re
import sqlite3
import string
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse

import qrcode
from flask import Flask, abort, redirect, render_template, request, send_file, url_for

# -----------------------------------------------------------------------------
# 配置
# -----------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "links.db"

# 短码：长度与字符集（易读、无易混淆字符可改为更短）
CODE_ALPHABET = string.ascii_letters + string.digits
CODE_LENGTH = 7
MAX_URL_LEN = 2048
MAX_QR_TEXT_LEN = 2000

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("FLASK_SECRET_KEY", "dev-change-me-in-production")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _is_safe_http_url(url: str) -> bool:
    u = url.strip()
    if len(u) > MAX_URL_LEN:
        return False
    p = urlparse(u)
    return p.scheme in ("http", "https") and bool(p.netloc)


def _get_db() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _get_db() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS links (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                url TEXT NOT NULL,
                created_at TEXT NOT NULL,
                clicks INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.commit()


def _random_code() -> str:
    import secrets

    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def create_short_link(long_url: str) -> str:
    """插入短链记录，返回短码。"""
    for _ in range(12):
        code = _random_code()
        try:
            with _get_db() as conn:
                conn.execute(
                    "INSERT INTO links (code, url, created_at) VALUES (?, ?, ?)",
                    (code, long_url, _utc_now_iso()),
                )
                conn.commit()
            return code
        except sqlite3.IntegrityError:
            continue
    raise RuntimeError("无法生成唯一短码，请重试")


def get_url_by_code(code: str) -> str | None:
    if not re.fullmatch(r"[A-Za-z0-9]+", code or ""):
        return None
    with _get_db() as conn:
        row = conn.execute(
            "SELECT url FROM links WHERE code = ?", (code,)
        ).fetchone()
        if row:
            conn.execute(
                "UPDATE links SET clicks = clicks + 1 WHERE code = ?", (code,)
            )
            conn.commit()
            return row["url"]
    return None


@app.route("/")
def index():
    return render_template("index.html")


@app.post("/shorten")
def shorten():
    long_url = (request.form.get("long_url") or "").strip()
    short_url = None
    error_short = None

    if not _is_safe_http_url(long_url):
        error_short = "请输入以 http:// 或 https:// 开头的有效链接。"
    else:
        try:
            code = create_short_link(long_url)
            short_url = request.url_root.rstrip("/") + url_for("redirect_short", code=code)
        except Exception as e:  # noqa: BLE001
            error_short = f"生成失败：{e}"

    return render_template(
        "index.html",
        short_url=short_url,
        error_short=error_short,
        qr_error=None,
        qr_image_b64=None,
    )


@app.get("/s/<code>")
def redirect_short(code: str):
    target = get_url_by_code(code)
    if not target:
        abort(404)
    return redirect(target, code=302)


@app.post("/qr")
def qr_page():
    text = (request.form.get("qr_text") or "").strip()
    qr_error = None
    qr_image_b64 = None

    if not text:
        qr_error = "请输入要生成二维码的内容。"
    elif len(text) > MAX_QR_TEXT_LEN:
        qr_error = f"内容过长（最多 {MAX_QR_TEXT_LEN} 字符）。"
    else:
        try:
            img = qrcode.make(text)
            buf = BytesIO()
            img.save(buf, format="PNG")
            qr_image_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        except Exception as e:  # noqa: BLE001
            qr_error = f"生成失败：{e}"

    return render_template(
        "index.html",
        short_url=None,
        error_short=None,
        qr_error=qr_error,
        qr_image_b64=qr_image_b64,
    )


@app.get("/qr.png")
def qr_png():
    """可选：GET 方式返回 PNG，便于调试或外链。"""
    text = (request.args.get("text") or "").strip()
    if not text or len(text) > MAX_QR_TEXT_LEN:
        abort(400)
    img = qrcode.make(text)
    buf = BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return send_file(buf, mimetype="image/png")


# 兼容：首次导入即建库
init_db()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    # debug 仅本地开发；云上部署建议 False 并用 gunicorn
    debug = os.environ.get("FLASK_DEBUG", "").lower() in ("1", "true", "yes")
    app.run(host="0.0.0.0", port=port, debug=debug)
