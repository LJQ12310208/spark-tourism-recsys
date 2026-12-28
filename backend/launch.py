"""在 Windows 上双击启动，优先使用已有的本地 MySQL 服务。"""
import argparse
import getpass
import json
import os
import secrets
import socket
import webbrowser
from urllib.request import build_opener, ProxyHandler

from sqlalchemy import inspect
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.serving import make_server

from .app import create_app


def reuse_running_site(url, mode):
    """仅复用能同时提供智游地图、登录组件和同一数据源的实例。"""
    http = build_opener(ProxyHandler({}))
    try:
        with http.open(url + "api/health", timeout=3) as response:
            info = json.load(response)["data"]
        if info.get("mode", "mysql") != mode or info["db"] != "connected":
            return False
        with http.open(url, timeout=3) as response:
            html = response.read().decode("utf-8")
        return 'trips/cities' in html and 'id="dbStatus"' in html and "Auth.restore()" in html and (
            "./auth.js" in html or "regConfirmPassword" in html
        )
    except (OSError, KeyError, ValueError):
        return False


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", nargs="?", choices=["mysql", "mock"], default="mysql")
    args = parser.parse_args()
    host, port = "127.0.0.1", 5010 if args.mode == "mysql" else 5012
    url = f"http://{host}:{port}/"
    if reuse_running_site(url, args.mode):
        print("已运行", url)
        webbrowser.open(url + "?showLogin=1")
        return
    with socket.socket() as probe:
        if probe.connect_ex((host, port)) == 0:
            raise SystemExit(f"{port} 已被其他服务占用，请先关闭占用该端口的旧服务。")
    if args.mode == "mysql":
        if os.getenv("MYSQL_PASSWORD", "") in ("", "change_me"):
            print("连接 MySQL", os.getenv("MYSQL_HOST", "127.0.0.1"),
                  os.getenv("MYSQL_PORT", "3306"), os.getenv("MYSQL_DB", "tourism_recsys"))
            user = os.getenv("MYSQL_USER", "root")
            os.environ["MYSQL_USER"] = input(f"MySQL 用户名（回车使用 {user}）：").strip() or user
            os.environ["MYSQL_PASSWORD"] = getpass.getpass("MySQL 密码（不回显）：")
        key = os.getenv("JWT_SECRET", "")
        if len(key.encode()) < 32 or key.startswith("change_me"):
            os.environ["JWT_SECRET"] = secrets.token_hex(48)
    app = create_app({"MODE": args.mode, "FRONTEND_ORIGIN": url.rstrip("/")})
    os.environ.pop("MYSQL_PASSWORD", None)
    try:
        tables = set(inspect(app.extensions["db"]).get_table_names())
    except SQLAlchemyError:
        raise SystemExit("无法连接 MySQL，请检查服务、库名及账号权限。")
    missing = {"dim_scenic_spot", "sys_user", "fact_user_behavior"} - tables
    if missing:
        raise SystemExit("请先初始化缺失的表：" + ", ".join(sorted(missing)))
    server = make_server(host, port, app, threaded=True)
    print("智游已启动", url, "按 Ctrl+C 停止")
    webbrowser.open(url + "?showLogin=1")
    server.serve_forever()


if __name__ == "__main__":
    main()
