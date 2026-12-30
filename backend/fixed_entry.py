"""向指定的课堂应用报送当前地址。只连接固定主机，不跟随跨域跳转。"""
from http.client import HTTPSConnection
import json
from pathlib import Path
import re
import threading

KEY = Path(__file__).resolve().parent / "instance" / "classroom" / "workbuddy.key"
URL_FILE = KEY.with_suffix(".url")
STUDENT = URL_FILE.read_text(encoding="utf8").strip() if URL_FILE.exists() else ""
ENTRY = re.fullmatch(r"https://([a-z0-9-]+\.app\.workbuddy\.(?:host|link))/(\?sharecode=[a-zA-Z0-9_-]+)?", STUDENT)
HOST, SHARE = ENTRY.groups("") if ENTRY else ("", "")
TEACHER = "https://" + HOST + "/teacher" + SHARE if HOST else ""
TARGET = re.compile(r"https://[a-z0-9-]{3,63}\.(?:run\.pinggy-free\.link|free\.pinggy\.net)/")


def register(url, offline=False):
    if not HOST or not TARGET.fullmatch(url):
        raise ValueError("地址格式不正确")
    conn = HTTPSConnection(HOST, timeout=12 if not offline else 4)
    try:
        conn.request("POST", "/_device/publish" + SHARE,
                     json.dumps(dict(url=url, offline=offline)).encode(),
                     {"X-Device": KEY.read_text("ascii").strip(), "Content-Type": "application/json"})
        res = conn.getresponse()
        if res.status != 200 or json.loads(res.read(1024)) != {"ok": True, "version": 2}:
            raise ConnectionError(f"WorkBuddy HTTP {res.status}")
    finally:
        conn.close()


class Registration:
    def __init__(self, url, report):
        self.url = url
        self.report = report
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        while not self.stop.is_set():
            try:
                register(self.url)
                ok = True
            except Exception:
                ok = False
            if not self.stop.is_set():
                self.report(self.url, ok)
            self.stop.wait(25 if ok else 6)
        try:
            register(self.url, offline=True)
        except Exception:
            pass  # 未收到心跳时，云端自动移除旧地址。
