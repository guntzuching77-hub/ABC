import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app  # noqa: E402


class ApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.db = os.path.join(cls.tmp.name, "t.db")
        os.environ["NOTES_DB"] = cls.db
        cls.srv = app.make_server(0, "127.0.0.1")
        cls.base = f"http://127.0.0.1:{cls.srv.server_address[1]}"
        cls.t = threading.Thread(target=cls.srv.serve_forever, daemon=True)
        cls.t.start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()
        os.environ.pop("NOTES_DB", None)
        cls.tmp.cleanup()

    def req(self, method, path, body=None, raw=None, headers=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        r = urllib.request.Request(self.base + path, data=data, method=method, headers=headers or {})
        try:
            with urllib.request.urlopen(r) as resp:
                return resp.status, resp.read(), resp.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def jreq(self, *a, **k):
        code, body, h = self.req(*a, **k)
        return code, json.loads(body)

    def test_crud(self):
        code, n = self.jreq("POST", "/api/notes", {"title": " Halo ", "content": "isi"})
        self.assertEqual(code, 201)
        self.assertEqual((n["title"], n["content"]), ("Halo", "isi"))
        self.assertTrue(n["created_at"] and n["updated_at"])
        nid = n["id"]
        code, g = self.jreq("GET", f"/api/notes/{nid}")
        self.assertEqual((code, g["id"]), (200, nid))
        code, lst = self.jreq("GET", "/api/notes")
        self.assertEqual(code, 200)
        self.assertIn(nid, [x["id"] for x in lst])
        code, u = self.jreq("PUT", f"/api/notes/{nid}", {"title": "Baru", "content": "x"})
        self.assertEqual((code, u["title"]), (200, "Baru"))
        code, d = self.jreq("DELETE", f"/api/notes/{nid}")
        self.assertEqual((code, d), (200, {"deleted": True}))
        self.assertEqual(self.jreq("GET", f"/api/notes/{nid}")[0], 404)
        code, d = self.jreq("DELETE", f"/api/notes/{nid}")
        self.assertEqual(code, 404)
        self.assertFalse(d["deleted"])

    def test_validation(self):
        bad = [{}, {"title": ""}, {"title": "   "}, {"title": 5}, {"title": None},
               {"title": "a" * (app.MAX_TITLE + 1)},
               {"title": "a", "content": "b" * (app.MAX_CONTENT + 1)},
               {"title": "a", "content": 3}, [1, 2], "str"]
        for b in bad:
            code, r = self.jreq("POST", "/api/notes", b)
            self.assertEqual(code, 400, b)
            self.assertIn("error", r)
        code, r = self.jreq("PUT", "/api/notes/1", {"title": ""})
        self.assertEqual(code, 400)

    def test_bad_json(self):
        code, r = self.jreq("POST", "/api/notes", raw=b"{rusak", headers={"Content-Type": "application/json"})
        self.assertEqual(code, 400)
        self.assertIn("error", r)
        code, r = self.jreq("POST", "/api/notes", raw=b"\xff\xfe")
        self.assertEqual(code, 400)

    def test_not_found_and_methods(self):
        self.assertEqual(self.jreq("GET", "/api/nope")[0], 404)
        self.assertEqual(self.jreq("GET", "/api/notes/abc")[0], 404)
        self.assertEqual(self.jreq("GET", "/api/notes/99999")[0], 404)
        self.assertEqual(self.jreq("PUT", "/api/notes/99999", {"title": "x"})[0], 404)
        self.assertEqual(self.jreq("DELETE", "/api/notes/99999")[0], 404)
        self.assertEqual(self.jreq("PUT", "/api/notes", {"title": "x"})[0], 405)
        self.assertEqual(self.jreq("DELETE", "/api/notes")[0], 405)
        self.assertEqual(self.jreq("PATCH", "/api/notes/1", {"title": "x"})[0], 405)
        self.assertEqual(self.jreq("POST", "/lain", {"title": "x"})[0], 404)

    def test_index_static_and_security(self):
        code, body, h = self.req("GET", "/")
        self.assertEqual(code, 200)
        self.assertIn("text/html", h["Content-Type"])
        self.assertEqual(h["X-Content-Type-Options"], "nosniff")
        self.assertEqual(h["X-Frame-Options"], "DENY")
        for f in Path(app.STATIC).iterdir():
            code, _, h = self.req("GET", "/static/" + f.name)
            self.assertEqual(code, 200)
        code, body, h = self.req("GET", "/static/app.js")
        if code == 200:
            self.assertIn("javascript", h["Content-Type"])
        self.assertEqual(self.req("GET", "/static/tidakada.css")[0], 404)

    def test_path_traversal(self):
        for p in ("/static/../app.py", "/static/%2e%2e/app.py", "/static/..%2fapp.py",
                  "/static/%2e%2e%2f%2e%2e%2fetc/passwd", "/static/", "/static/%00"):
            code, body, _ = self.req("GET", p)
            self.assertEqual(code, 404, p)
            self.assertNotIn(b"make_server", body)

    def test_internal_error_json(self):
        orig = app.connect
        app.connect = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
        try:
            code, r = self.jreq("GET", "/api/notes")
        finally:
            app.connect = orig
        self.assertEqual(code, 500)
        self.assertIn("error", r)


class MigrationTest(unittest.TestCase):
    def test_old_db_migrated(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "old.db")
            con = sqlite3.connect(p)
            con.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, content TEXT DEFAULT '')")
            con.execute("INSERT INTO notes (title) VALUES ('lama')")
            con.commit()
            con.close()
            old = os.environ.get("NOTES_DB")
            os.environ["NOTES_DB"] = p
            try:
                for _ in range(2):  # idempoten
                    c = app.connect()
                    row = c.execute("SELECT * FROM notes").fetchone()
                    c.close()
                self.assertEqual(row["title"], "lama")
                self.assertTrue(row["created_at"] and row["updated_at"])
            finally:
                if old is None:
                    os.environ.pop("NOTES_DB")
                else:
                    os.environ["NOTES_DB"] = old


if __name__ == "__main__":
    unittest.main()
