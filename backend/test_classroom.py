"""分享入口的权限、会话上限和匿名缓存回归测试。"""
import gzip
import tempfile
from unittest.mock import patch
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .app import create_app
from .classroom import protect, TABLES
from .trips import initialize


class ClassroomTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        url = "sqlite:///" + Path(cls.folder.name, "test.db").as_posix()
        cls.app = create_app(dict(MODE="mock", TESTING=True, DEMO_URL=url))
        with cls.app.app_context():
            initialize()
        protect(cls.app, "student", "teacher")

    @classmethod
    def tearDownClass(cls):
        cls.app.extensions["db"].dispose()
        cls.folder.cleanup()

    def test_browser_form_origin(self):
        c = self.app.test_client()
        origin = "https://classroom.example"
        headers = {"Origin": origin, "Sec-Fetch-Site": "same-origin"}
        for role, target in (("student", "/"), ("teacher", "/teacher")):
            path = "/enter?db=1" if role == "teacher" else "/enter"
            form = c.get(path, base_url=origin)
            self.assertEqual(form.headers["Referrer-Policy"], "same-origin")
            for bad in ({"Origin": "null"}, {"Sec-Fetch-Site": "cross-site"}):
                denied = c.post(path, base_url=origin, headers={**headers, **bad}, data={"code": role})
                self.assertEqual(denied.status_code, 403)
            result = c.post(path, base_url=origin, headers=headers, data={"code": role})
            self.assertEqual((result.status_code, result.location), (303, target))
            with c.get(target, base_url=origin) as page:
                self.assertEqual(page.status_code, 200)
            self.assertEqual(c.post("/leave", base_url=origin, headers=headers).status_code, 303)

    def test_roles(self):
        c = self.app.test_client()
        self.assertEqual(c.get("/api/health").status_code, 403)
        self.assertEqual(c.get("/teacher").location, "/enter?db=1")
        self.assertEqual(c.post("/enter?db=1", data={"code":"student"}).status_code, 403)
        self.assertEqual(c.post("/enter", data={"code":"teacher"}, headers={
            "Origin":"https://other.example"}).status_code, 403)
        response = c.post("/enter", data={"code":"student"})
        self.assertEqual(response.status_code, 303)
        for attr in ("Secure", "HttpOnly", "SameSite=Lax"):
            self.assertIn(attr, response.headers["Set-Cookie"])
        self.assertEqual(c.get("/teacher").status_code, 403)
        self.assertEqual(c.get("/api/explore").status_code, 200)
        self.assertEqual(c.get("/api/explore", headers={"Authorization":"Bearer invalid"}).status_code, 401)
        c.post("/enter", data={"code":"teacher"})
        for key in TABLES:
            r = c.get("/teacher?table=" + key)
            self.assertEqual(r.status_code, 200)
            self.assertNotIn(b"password_hash", r.data)
            self.assertNotIn(b"demo_admin", r.data)
        self.assertEqual(c.get("/teacher?table=mysql.user").status_code, 404)
        self.assertEqual(c.post("/teacher").status_code, 405)
        c.post("/leave")
        self.assertEqual(c.get("/api/health").status_code, 403)

    def test_switch_and_compression(self):
        c = self.app.test_client()
        c.post("/enter", data={"code":"student"})
        response = c.get("/", headers={"Accept-Encoding": "gzip"})
        self.assertEqual(response.headers.get("Content-Encoding"), "gzip")
        self.assertIn(b"auth.js", gzip.decompress(response.data))
        response.close()
        response = c.get("/", headers={"Accept-Encoding": "gzip;q=0"})
        self.assertNotIn("Content-Encoding", response.headers)
        response.close()
        self.app.extensions["release_seats"]()
        self.assertEqual(c.get("/api/health").status_code, 403)
        c.post("/enter", data={"code":"teacher"})
        with patch("backend.classroom.time.monotonic", return_value=10**12):
            self.assertEqual(c.get("/teacher").location, "/enter?db=1")

    def test_fixed_link(self):
        import hashlib
        from deploy.workbuddy import server
        c = server.app.test_client()
        old = "https://first.run.pinggy-free.link/"
        new = "https://second.free.pinggy.net/"
        def update(target, offline=False):
            return c.post("/_device/publish", headers={"X-Device": "test-device"},
                          json={"url":target, "offline":offline})
        with patch.object(server, "fingerprint", hashlib.sha256(b"test-device").hexdigest()):
            self.assertEqual(c.post("/_device/publish", json={"url":old}).status_code, 403)
            self.assertEqual(update("https://example.org/").status_code, 400)
            self.assertEqual(update(old).status_code, 200)
            self.assertEqual(c.get("/").location, old)
            self.assertEqual(update(new).status_code, 200)
            update(old, True)
            self.assertEqual(c.get("/").location, new)
            self.assertEqual(c.get("/teacher").location, new+"teacher")
            self.assertIn("no-store", c.get("/").headers["Cache-Control"])
            with patch.object(server,"expiry",0):
                self.assertFalse(c.get("/_status").json["connected"])
                self.assertEqual(c.get("/").status_code, 200)
            update(new, True)
            self.assertFalse(c.get("/_status").json["connected"])

    def test_capacity(self):
        def login(_):
            c = self.app.test_client()
            self.assertEqual(c.post("/enter", data={"code":"student"}).status_code, 303)
            self.assertEqual(c.get("/api/health").status_code, 200)
            self.assertEqual(c.get("/api/explore").status_code, 200)
            return c
        with ThreadPoolExecutor(50) as pool:
            clients = list(pool.map(login, range(50)))
        extra = self.app.test_client()
        self.assertEqual(extra.post("/enter", data={"code":"teacher"}).status_code, 429)
        clients.pop().post("/leave")
        self.assertEqual(extra.post("/enter", data={"code":"teacher"}).status_code, 303)
        for c in [*clients, extra]:
            c.post("/leave")


if __name__ == "__main__":
    unittest.main()
