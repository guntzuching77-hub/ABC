"""CRUD sederhana (Catatan) memakai Python standar: http.server + sqlite3."""
import json
import sqlite3
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

DB = "notes.db"
HTML = (Path(__file__).parent / "index.html").read_bytes()


def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.execute("CREATE TABLE IF NOT EXISTS notes ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                "title TEXT NOT NULL, content TEXT DEFAULT '')")
    return con


class Handler(BaseHTTPRequestHandler):
    def send(self, code, body=b"", ctype="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def js(self, code, data):
        self.send(code, json.dumps(data).encode())

    def note_id(self):
        parts = self.path.strip("/").split("/")
        if len(parts) == 3 and parts[:2] == ["api", "notes"] and parts[2].isdigit():
            return int(parts[2])

    def payload(self):
        n = int(self.headers.get("Content-Length", 0))
        try:
            d = json.loads(self.rfile.read(n) or b"{}")
        except json.JSONDecodeError:
            return None
        title = str(d.get("title", "")).strip()
        return (title, str(d.get("content", ""))) if title else None

    def do_GET(self):
        if self.path == "/":
            return self.send(200, HTML, "text/html; charset=utf-8")
        if self.path.startswith("/static/"):
            f = (Path(__file__).parent / self.path.split("?")[0].lstrip("/")).resolve()
            root = (Path(__file__).parent / "static").resolve()
            if root in f.parents and f.is_file():
                ct = {".css": "text/css", ".js": "text/javascript"}.get(f.suffix, "application/octet-stream")
                return self.send(200, f.read_bytes(), ct + "; charset=utf-8")
            return self.js(404, {"error": "not found"})
        if self.path == "/api/notes":
            with db() as c:
                rows = c.execute("SELECT * FROM notes ORDER BY id DESC").fetchall()
            return self.js(200, [dict(r) for r in rows])
        nid = self.note_id()
        if nid:
            with db() as c:
                r = c.execute("SELECT * FROM notes WHERE id=?", (nid,)).fetchone()
            return self.js(200, dict(r)) if r else self.js(404, {"error": "not found"})
        self.js(404, {"error": "not found"})

    def do_POST(self):
        p = self.payload()
        if self.path != "/api/notes" or not p:
            return self.js(400, {"error": "title wajib diisi"})
        with db() as c:
            cur = c.execute("INSERT INTO notes (title, content) VALUES (?, ?)", p)
        self.js(201, {"id": cur.lastrowid, "title": p[0], "content": p[1]})

    def do_PUT(self):
        nid, p = self.note_id(), self.payload()
        if not nid or not p:
            return self.js(400, {"error": "request tidak valid"})
        with db() as c:
            cur = c.execute("UPDATE notes SET title=?, content=? WHERE id=?", (*p, nid))
        if not cur.rowcount:
            return self.js(404, {"error": "not found"})
        self.js(200, {"id": nid, "title": p[0], "content": p[1]})

    def do_DELETE(self):
        nid = self.note_id()
        if not nid:
            return self.js(400, {"error": "id tidak valid"})
        with db() as c:
            cur = c.execute("DELETE FROM notes WHERE id=?", (nid,))
        self.js(200 if cur.rowcount else 404, {"deleted": bool(cur.rowcount)})


if __name__ == "__main__":
    print("Berjalan di http://localhost:8000")
    HTTPServer(("0.0.0.0", 8000), Handler).serve_forever()
