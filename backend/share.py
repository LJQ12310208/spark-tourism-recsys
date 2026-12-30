"""Windows 课堂分享启动器。数据库连接和两个访问码仅在本进程持有。"""
import os
from pathlib import Path
import secrets
import threading
import tkinter as tk
from tkinter import messagebox, ttk


from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError
from waitress import create_server

from .app import create_app
from .classroom import protect, TABLES
from .fixed_entry import HOST, KEY, STUDENT, TEACHER, Registration


HOME = Path(__file__).resolve().parent / "instance" / "classroom"
HOME.mkdir(parents=True, exist_ok=True)
STATUS = HOME / "status.txt"


def code(size):
    return "".join(secrets.choice("ABCDEFGHJKLMNPQRSTUVWXYZ23456789") for _ in range(size))


def live(user, password, student, teacher):
    os.environ.update(MYSQL_HOST="127.0.0.1", MYSQL_PORT="3306", MYSQL_DB="tourism_recsys",
                      MYSQL_USER=user, MYSQL_PASSWORD=password)
    try:
        app = create_app(dict(MODE="mysql", JWT_SECRET=secrets.token_hex(48),
                              TRIP_ADMIN_IDS=set(), FRONTEND_ORIGIN=[]))
    finally:
        os.environ.pop("MYSQL_PASSWORD", None)
    engine = app.extensions["db"]
    try:
        if set(TABLES) - set(inspect(engine).get_table_names()):
            raise ValueError("项目表不完整，请先用原版智游启动并检查线路功能。")
        with engine.connect() as conn:
            n = conn.scalar(text("SELECT COUNT(*) FROM dim_scenic_spot"))
        # 实时分享只接入已有库，不执行建表、插入默认线路等启动步骤。
        app.extensions.update(trips_ready=True, spot_studio_ready=True)
        protect(app, student, teacher)
        with app.test_client() as client:
            client.post("/enter", data={"code": teacher})
            for key in TABLES:
                if client.get("/teacher?table=" + key).status_code != 200:
                    raise ValueError("无法读取项目表 " + key)
            for path in ("/api/health", "/api/trips/cities", "/api/explore"):
                if client.get(path).status_code != 200:
                    raise ValueError("接口检查未通过 " + path)
            client.post("/leave")
        return app, n
    except Exception:
        engine.dispose()
        raise


class Window:
    def __init__(self):
        self.root = root = tk.Tk()
        root.title("智游中国 · 课堂分享")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.attributes("-topmost", True)
        root.after(1600, lambda: root.attributes("-topmost", False))
        frame = self.frame = ttk.Frame(root, padding=24)
        frame.pack()
        ttk.Label(frame, text="智游中国  /  课堂分享", font=("Microsoft YaHei", 16, "bold")).pack(anchor="w")
        ttk.Label(frame, text="实时 MySQL    127.0.0.1:3306    tourism_recsys").pack(anchor="w", pady=8)
        self.fields = ttk.Frame(frame)
        self.fields.pack(fill="x")
        self.user = self.field("MySQL 用户名", "root")
        self.pwd = self.field("MySQL 密码（仅本次连接，勿发到聊天）", "", True)
        self.pwd.focus_set()
        self.pwd.bind("<Return>", self.start)
        self.status = ttk.Label(frame, wraplength=465, foreground="#126650")
        self.status.pack(anchor="w", pady=12)
        self.button = ttk.Button(frame, text="连接并开启课堂分享", command=self.start)
        self.button.pack(fill="x")
        self.app = self.server = self.process = self.registration = None
        self.stopping = False
        self.failures = 0
        self.student, self.teacher = code(10), code(18)
        self.show("等待输入本机密码。访问码分开显示，关闭窗口即停止分享。")

    def field(self, label, value, hidden=False):
        ttk.Label(self.fields, text=label).pack(anchor="w", pady=(8, 3))
        entry = ttk.Entry(self.fields, width=60, show="*" if hidden else "")
        entry.insert(0, value)
        entry.pack(fill="x")
        return entry

    def show(self, msg):
        STATUS.write_text(msg, encoding="utf8")
        self.status.config(text=msg)

    def start(self, event=None):
        if self.button.instate(["disabled"]):
            return
        self.button.state(["disabled"])
        if not self.app:
            if not self.pwd.get() or not self.user.get().strip():
                self.failure("请填写用户名和密码。")
                return
            self.show("正在核对实时库、教师权限和推荐接口…")
            args = self.user.get().strip(), self.pwd.get()
            self.pwd.delete(0, "end")
            threading.Thread(target=self.connect, args=args, daemon=True).start()
        else:
            self.launch()

    def connect(self, user, password):
        try:
            self.app, self.count = live(user, password, self.student, self.teacher)
        except SQLAlchemyError as exc:
            err = getattr(getattr(exc, "orig", None), "args", ["连接失败"])[0]
            self.root.after(0, self.failure, f"MySQL 连接未通过（{err}），请核对账号、密码和服务状态。")
        except ValueError as exc:
            self.root.after(0, self.failure, str(exc))
        except Exception as exc:
            self.root.after(0, self.failure, "检查失败 " + type(exc).__name__)
        else:
            self.root.after(0, self.serve)

    def serve(self):
        for widget in self.fields.winfo_children():
            widget.destroy()
        self.server = create_server(self.app, host="127.0.0.1", port=0, threads=16,
                                    url_scheme="https", max_request_body_size=22*1024**2)
        threading.Thread(target=self.server.run, daemon=True).start()
        self.button.configure(text="停止分享并退出", command=self.close)
        self.button.state(["!disabled"])
        self.launch()

    def launch(self):
        if self.stopping:
            return
        self.show(f"实时库已连接，{self.count:,} 个景点。正在建立 HTTPS 隧道…")
        threading.Thread(target=self.tunnel, daemon=True).start()

    def tunnel(self):
        try:
            from . import tunnel
            tunnel.open_tunnel(self)
        except Exception as exc:
            if self.process is not None:
                self.process.terminate()
            self.root.after(0, self.disconnected, "隧道未连接 " + type(exc).__name__)


    def ready(self, url):
        if self.stopping:
            return
        self.failures = 0
        self.app.extensions["release_seats"]()
        for widget in self.fields.winfo_children():
            widget.destroy()
        for label, value in (("固定班级入口", STUDENT), ("班级码", self.student),
                             ("固定教师入口", TEACHER), ("教师码（请单独发送）", self.teacher),
                             ("备用直达地址（临时）", url)):
            self.field(label, value).configure(state="readonly")
        self.show("已建立加密隧道，正在同步固定入口…")
        self.registration = Registration(url, lambda addr, ok: self.root.after(0, self.synced, addr, ok))

    def synced(self, url, ok):
        if not self.stopping and self.registration and self.registration.url == url:
            state = "固定入口已同步" if ok else "固定入口同步失败，正在重试。可先用备用地址。"
            self.show(f"{state} · {self.count:,} 个景点 · 上限 50 个会话\n"
                      f"{url}\n请保持联网。遇到掉线，请重新打开原固定链接。")

    def disconnected(self, reason):
        if self.stopping:
            return
        if self.registration:
            self.registration.stop.set()
            self.registration = None
        for widget in self.fields.winfo_children():
            widget.destroy()
        self.failures += 1
        delay = min(30, 3 * self.failures)
        self.show(f"{reason}。{delay} 秒后自动重连，无需更换固定入口。")
        self.root.after(1000 * delay, self.launch)

    def failure(self, msg):
        self.show(msg)
        self.button.configure(text="重新连接", command=self.start)
        self.button.state(["!disabled"])

    def close(self):
        self.stopping = True
        if self.registration:
            self.registration.stop.set()
        if self.process is not None:
            self.process.terminate()
        STATUS.write_text("分享已停止", encoding="utf8")
        self.root.destroy()


if __name__ == "__main__":
    if not HOST or not KEY.is_file():
        messagebox.showerror("智游中国 · 配置未完成", "请按《课堂分享说明.md》配置本机 WorkBuddy 配对密钥和固定入口地址。")
        raise SystemExit(1)
    window = Window()
    window.root.mainloop()
    if window.registration:
        window.registration.thread.join(timeout=5)
