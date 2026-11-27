"""CRUD sederhana (Catatan) memakai Python standar: http.server + sqlite3."""
import json
import mimetypes
import os
import sqlite3
import traceback
from contextlib import closing
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

BASE = Path(__file__).parent.resolve()
STATIC = BASE / "static"
MAX_TITLE = 200
MAX_CONTENT = 10000
MAX_BODY = 64 * 1024

mimetypes.add_type("text/javascript", ".js")


def db_path():
    return os.environ.get("NOTES_DB", "notes.db")


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def connect():
    """Buka koneksi baru; pemanggil wajib menutupnya (pakai closing)."""
    con = sqlite3.connect(db_path())
    con.row_factory = sqlite3.Row
    con.execute("CREATE TABLE IF NOT EXISTS notes ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT,"
                "title TEXT NOT NULL, content TEXT DEFAULT '',"
                "created_at TEXT, updated_at TEXT)")
    # migrasi aman untuk DB lama (tanpa kolom waktu)
    cols = {r["name"] for r in con.execute("PRAGMA table_info(notes)")}
    for col in ("created_at", "updated_at"):
        if col not in cols:
            con.execute(f"ALTER TABLE notes ADD COLUMN {col} TEXT")
    ts = now()
    con.execute("UPDATE notes SET created_at=? WHERE created_at IS NULL", (ts,))
    con.execute("UPDATE notes SET updated_at=COALESCE(updated_at, created_at) WHERE updated_at IS NULL")
    con.commit()
    return con


class ApiError(Exception):
    def __init__(self, code, msg):
        super().__init__(msg)
        self.code, self.msg = code, msg


def validate(d):
    if not isinstance(d, dict):
        raise ApiError(400, "body harus berupa objek JSON")
    title, content = d.get("title"), d.get("content", "")
    if content is None:
        content = ""
    if not isinstance(title, str):
        raise ApiError(400, "title wajib diisi dan harus berupa string")
    if not isinstance(content, str):
        raise ApiError(400, "content harus berupa string")
    title = title.strip()
    if not title:
        raise ApiError(400, "title wajib diisi")
    if len(title) > MAX_TITLE:
        raise ApiError(400, f"title maksimal {MAX_TITLE} karakter")
    if len(content) > MAX_CONTENT:
        raise ApiError(400, f"content maksimal {MAX_CONTENT} karakter")
    return title, content


class Handler(BaseHTTPRequestHandler):
    server_version = "Notes/1.0"

    def send(self, code, body=b"", ctype="application/json", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def js(self, code, data, extra=None):
        self.send(code, json.dumps(data).encode(), "application/json; charset=utf-8", extra)

    def route(self):
        """Kembalikan (path, note_id|None) atau raise ApiError."""
        path = urlsplit(self.path).path
        if path == "/api/notes":
            return path, None
        parts = path.strip("/").split("/")
        if len(parts) == 3 and parts[:2] == ["api", "notes"]:
            if not parts[2].isdigit():
                raise ApiError(404, "not found")
            return path, int(parts[2])
        return path, None

    def read_json(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ApiError(400, "Content-Length tidak valid")
        if n < 0:
            raise ApiError(400, "Content-Length tidak valid")
        if n > MAX_BODY:
            raise ApiError(413, "body terlalu besar")
        raw = self.rfile.read(n) if n else b""
        try:
            return json.loads(raw.decode("utf-8") or "{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ApiError(400, "JSON tidak valid")

    def handle_any(self, fn):
        try:
            fn()
        except ApiError as e:
            self.js(e.code, {"error": e.msg})
        except Exception:  # noqa: BLE001
            traceback.print_exc()
            try:
                self.js(500, {"error": "kesalahan internal server"})
            except Exception:  # noqa: BLE001
                pass

    # --- GET/HEAD ---
    def do_GET(self):
        self.handle_any(self._get)

    do_HEAD = do_GET

    def _get(self):
        path, nid = self.route()
        if path == "/":
            return self.send(200, (BASE / "index.html").read_bytes(), "text/html; charset=utf-8")
        if path.startswith("/static/"):
            return self.static(path)
        if path == "/api/notes" and nid is None:
            with closing(connect()) as c:
                rows = c.execute("SELECT * FROM notes ORDER BY id DESC").fetchall()
            return self.js(200, [dict(r) for r in rows])
        if nid is not None:
            with closing(connect()) as c:
                r = c.execute("SELECT * FROM notes WHERE id=?", (nid,)).fetchone()
            if not r:
                raise ApiError(404, "catatan tidak ditemukan")
            return self.js(200, dict(r))
        raise ApiError(404, "not found")

    def static(self, path):
        rel = unquote(path[len("/static/"):])
        try:
            f = (STATIC / rel).resolve()
        except (OSError, ValueError):
            raise ApiError(404, "not found")
        if "\x00" in rel or STATIC not in f.parents or not f.is_file():
            raise ApiError(404, "not found")
        ct = mimetypes.guess_type(f.name)[0] or "application/octet-stream"
        if ct.startswith("text/") or ct == "application/json":
            ct += "; charset=utf-8"
        self.send(200, f.read_bytes(), ct)

    # --- POST ---
    def do_POST(self):
        self.handle_any(self._post)

    def _post(self):
        path, nid = self.route()
        if path != "/api/notes" or nid is not None:
            raise ApiError(404 if not path.startswith("/api/notes") else 405, "not found" if not path.startswith("/api/notes") else "method tidak diizinkan")
        title, content = validate(self.read_json())
        ts = now()
        with closing(connect()) as c:
            with c:
                cur = c.execute("INSERT INTO notes (title, content, created_at, updated_at) VALUES (?,?,?,?)",
                                (title, content, ts, ts))
            r = c.execute("SELECT * FROM notes WHERE id=?", (cur.lastrowid,)).fetchone()
        self.js(201, dict(r))

    # --- PUT ---
    def do_PUT(self):
        self.handle_any(self._put)

    def _put(self):
        path, nid = self.route()
        if nid is None:
            raise ApiError(405 if path == "/api/notes" else 404,
                           "method tidak diizinkan" if path == "/api/notes" else "not found")
        title, content = validate(self.read_json())
        with closing(connect()) as c:
            with c:
                cur = c.execute("UPDATE notes SET title=?, content=?, updated_at=? WHERE id=?",
                                (title, content, now(), nid))
            if not cur.rowcount:
                raise ApiError(404, "catatan tidak ditemukan")
            r = c.execute("SELECT * FROM notes WHERE id=?", (nid,)).fetchone()
        self.js(200, dict(r))

    # --- DELETE ---
    def do_DELETE(self):
        self.handle_any(self._delete)

    def _delete(self):
        path, nid = self.route()
        if nid is None:
            raise ApiError(405 if path == "/api/notes" else 404,
                           "method tidak diizinkan" if path == "/api/notes" else "not found")
        with closing(connect()) as c:
            with c:
                cur = c.execute("DELETE FROM notes WHERE id=?", (nid,))
        if not cur.rowcount:
            return self.js(404, {"error": "catatan tidak ditemukan", "deleted": False})
        self.js(200, {"deleted": True})

    def do_PATCH(self):
        self.handle_any(lambda: (_ for _ in ()).throw(ApiError(405, "method tidak diizinkan")))

    def do_OPTIONS(self):
        self.handle_any(lambda: (_ for _ in ()).throw(ApiError(405, "method tidak diizinkan")))


def make_server(port=None, host="0.0.0.0"):
    if port is None:
        port = int(os.environ.get("PORT", "8000"))
    return ThreadingHTTPServer((host, port), Handler)


if __name__ == "__main__":
    srv = make_server()
    print(f"Berjalan di http://localhost:{srv.server_address[1]}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
