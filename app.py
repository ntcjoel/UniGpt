import json
import os
import sqlite3
import urllib.request
import urllib.error
from datetime import datetime, timezone, timedelta
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse, parse_qs

DEEPSEEK_URL = "https://api.deepseek.com/chat/completions"
DEEPSEEK_KEY = os.environ["DS_KEY"]
MODEL = "deepseek-v4-pro"
TIMEOUT = 60
DB = os.environ.get("DB_PATH", "/data/logs.db")
TZ = timezone(timedelta(hours=8))
PAGE_SIZE = 20
MAX_ROWS = 10_000

def init_db():
    db = sqlite3.connect(DB)
    db.execute("""CREATE TABLE IF NOT EXISTS logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        time TEXT,
        ip TEXT,
        ua TEXT,
        device TEXT,
        question TEXT,
        answer TEXT,
        prompt_tokens INTEGER,
        completion_tokens INTEGER,
        total_tokens INTEGER
    )""")
    db.commit()
    return db

def detect_device(ua):
    ua = (ua or "").lower()
    if "iphone" in ua: return "iPhone"
    if "ipad" in ua: return "iPad"
    if "android" in ua: return "Android"
    if "mac" in ua or "macintosh" in ua: return "Mac"
    if "windows" in ua: return "Windows"
    if "linux" in ua: return "Linux"
    if "curl" in ua: return "curl"
    if "shortcuts" in ua: return "Shortcuts"
    if "python" in ua: return "Python"
    return "Other"

def insert_log(db, ip, ua, device, question, answer, usage):
    db.execute(
        "INSERT INTO logs (time, ip, ua, device, question, answer, prompt_tokens, completion_tokens, total_tokens) VALUES (?,?,?,?,?,?,?,?,?)",
        (
            datetime.now(TZ).strftime("%Y-%m-%d %H:%M:%S"),
            ip, ua, device, question, answer,
            usage.get("prompt_tokens", 0),
            usage.get("completion_tokens", 0),
            usage.get("total_tokens", 0)
        )
    )
    db.commit()
    # 超过上限删最旧
    count = db.execute("SELECT COUNT(*) FROM logs").fetchone()[0]
    if count > MAX_ROWS:
        db.execute(f"DELETE FROM logs WHERE id <= (SELECT id FROM logs ORDER BY id DESC LIMIT 1 OFFSET {MAX_ROWS})")
        db.commit()

PAGE_CSS = """
<style>
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:-apple-system,BlinkMacSystemFont,sans-serif;background:#0f172a;color:#e2e8f0;padding:20px;max-width:1200px;margin:0 auto}
h1{font-size:20px;margin-bottom:16px;color:#f8fafc}
table{width:100%;border-collapse:collapse;font-size:13px}
th{background:#1e293b;padding:10px 12px;text-align:left;font-weight:600;color:#94a3b8;border-bottom:2px solid #334155;position:sticky;top:0}
td{padding:8px 12px;border-bottom:1px solid #1e293b;vertical-align:top;max-width:400px;word-break:break-word}
tr:hover{background:#1e293b}
.q{color:#93c5fd}
.a{color:#bbf7d0}
.badge{display:inline-block;padding:2px 8px;border-radius:10px;font-size:11px;background:#334155;color:#cbd5e1}
.badge.ip{background:#1e40af}
.badge.tokens{background:#166534}
.badge.device{background:#4a044e}
.summary{display:flex;gap:16px;margin-bottom:20px;flex-wrap:wrap}
.card{background:#1e293b;padding:14px 18px;border-radius:10px;min-width:120px}
.card label{font-size:11px;color:#64748b;display:block;margin-bottom:4px}
.card span{font-size:22px;font-weight:700;color:#f8fafc}
.time{color:#94a3b8;font-size:12px;white-space:nowrap}
.pager{display:flex;gap:8px;align-items:center;justify-content:center;margin:20px 0;flex-wrap:wrap}
.pager a,.pager span{padding:8px 14px;border-radius:8px;text-decoration:none;font-size:13px}
.pager a{background:#1e293b;color:#93c5fd}
.pager a:hover{background:#334155}
.pager span.cur{background:#2563eb;color:#fff;font-weight:700}
.info{color:#64748b;font-size:13px;margin-bottom:10px}
</style>
"""

def render_pager(page, total_rows):
    total_pages = max(1, (total_rows + PAGE_SIZE - 1) // PAGE_SIZE)
    if total_pages <= 1:
        return ""
    parts = [f'<span class="info">Page {page}/{total_pages}, {total_rows} rows</span>']
    if page > 1:
        parts.append('<a href="?p=1">First</a>')
        parts.append(f'<a href="?p={page-1}">Prev</a>')
    for p in range(max(1, page-3), min(total_pages, page+3)+1):
        if p == page:
            parts.append(f'<span class="cur">{p}</span>')
        else:
            parts.append(f'<a href="?p={p}">{p}</a>')
    if page < total_pages:
        parts.append(f'<a href="?p={page+1}">Next</a>')
        parts.append(f'<a href="?p={total_pages}">Last</a>')
    return '<div class="pager">' + "".join(parts) + '</div>'

def render_page(db, page):
    total = db.execute("SELECT COUNT(*), COALESCE(SUM(total_tokens),0), COALESCE(SUM(prompt_tokens),0), COALESCE(SUM(completion_tokens),0) FROM logs").fetchone()
    total_rows = total[0]
    total_pages = max(1, (total_rows + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(1, min(page, total_pages))
    offset = (page - 1) * PAGE_SIZE

    rows = db.execute("SELECT * FROM logs ORDER BY id DESC LIMIT ? OFFSET ?", (PAGE_SIZE, offset)).fetchall()

    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Ask Log</title>{PAGE_CSS}</head><body>
<h1>Ask Log</h1>
<div class="summary">
<div class="card"><label>Total Requests</label><span>{total[0]}</span></div>
<div class="card"><label>Total Tokens</label><span>{total[1]:,}</span></div>
<div class="card"><label>Prompt Tokens</label><span>{total[2]:,}</span></div>
<div class="card"><label>Completion Tokens</label><span>{total[3]:,}</span></div>
</div>
{render_pager(page, total_rows)}
<table><tr><th>#</th><th>Time</th><th>Device</th><th>IP</th><th>Question</th><th>Answer</th><th>Tokens</th></tr>"""

    for r in rows:
        id, t, ip, ua, device, q, a, pt, ct, tt = r
        q_short = (q or "")[:150]
        a_short = (a or "")[:300]
        html += f"""<tr>
<td class="time">#{id}</td>
<td class="time">{t}</td>
<td><span class="badge device">{device}</span></td>
<td><span class="badge ip">{ip}</span></td>
<td class="q">{q_short}</td>
<td class="a">{a_short}</td>
<td><span class="badge tokens">p:{pt} c:{ct} t:{tt}</span></td>
</tr>"""

    html += f"</table>{render_pager(page, total_rows)}</body></html>"
    return html.encode("utf-8")

class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/ask":
            self.send_error(404)
            return

        length = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(length).decode("utf-8")

        data = json.dumps({
            "model": MODEL, "stream": False, "temperature": 0.7,
            "messages": [{"role": "user", "content": body}]
        }, ensure_ascii=False).encode("utf-8")

        req = urllib.request.Request(
            DEEPSEEK_URL, data=data,
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {DEEPSEEK_KEY}"}
        )

        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT) as resp:
                result = json.loads(resp.read())
                answer = result["choices"][0]["message"]["content"]
                usage = result.get("usage", {})

                ip = self.client_address[0]
                ua = self.headers.get("User-Agent", "")
                device = detect_device(ua)
                db = sqlite3.connect(DB)
                insert_log(db, ip, ua, device, body, answer, usage)
                db.close()

                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.end_headers()
                self.wfile.write(answer.encode("utf-8"))
        except urllib.error.HTTPError as e:
            self.send_error(e.code, e.read().decode("utf-8", errors="replace")[:500])
        except Exception as e:
            self.send_error(500, str(e))

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/asklog":
            params = parse_qs(parsed.query)
            page = int(params.get("p", ["1"])[0])
            db = sqlite3.connect(DB)
            html = render_page(db, page)
            db.close()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(html)
        else:
            self.send_error(404)

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    init_db()
    HTTPServer(("0.0.0.0", 1928), Handler).serve_forever()
