"""固定课堂入口。只保存近期在线的演示地址，不中转业务请求或保存访问码。"""
import hashlib
import os
from pathlib import Path
import re
import secrets
from threading import Lock
import time

from flask import Flask, abort, jsonify, redirect, request
from waitress import serve

app = Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"] = 1024
device_file = Path(__file__).with_name("device.sha256")
fingerprint = device_file.read_text().strip() if device_file.is_file() else ""

ADDRESS = re.compile(r"https://[a-z0-9-]{3,63}\.(?:run\.pinggy-free\.link|free\.pinggy\.net)/")
lock = Lock()
current = ""
expiry = 0.0


@app.after_request
def headers(response):
    response.headers.update({"Cache-Control": "no-store, max-age=0", "Referrer-Policy": "no-referrer",
                             "X-Robots-Tag": "noindex, nofollow", "X-Content-Type-Options": "nosniff"})
    return response


@app.post("/_device/publish")
def publish():
    global current, expiry
    digest = hashlib.sha256(request.headers.get("X-Device", "").encode()).hexdigest()
    if not fingerprint or not secrets.compare_digest(digest, fingerprint):
        abort(403)
    body = request.get_json()
    target = body.get("url") if isinstance(body, dict) else None
    if not isinstance(target, str) or not ADDRESS.fullmatch(target):
        abort(400)
    with lock:
        if body.get("offline") is True:
            if current == target:
                current, expiry = "", 0.0
        else:
            current, expiry = target, time.monotonic() + 90
    return jsonify(ok=True, version=2)


def online():
    with lock:
        return current if time.monotonic() < expiry else ""


@app.get("/_status")
def status():
    return jsonify(service="zhiyou", connected=bool(online()), version=2)


@app.get("/")
@app.get("/teacher")
def entry():
    target = online()
    if target:
        return redirect(target + ("teacher" if request.path == "/teacher" else ""), 302)
    return """<!doctype html><html lang="zh-CN"><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta http-equiv="refresh" content="15"><title>智游中国 · 课堂入口</title>
    <style>body{margin:12vh auto;max-width:32em;padding:24px;font:17px/1.8 system-ui;
    background:#f0f8f5;color:#154539}a{color:#156853}</style>
    <main>智游中国　/　课堂演示<h1>正在等待演示电脑连接</h1>
    <p>入口会每 15 秒自动刷新。若长时间未连接，请联系演示同学检查分享窗口。</p>
    <a href="">立即刷新</a></main></html>"""


if __name__ == "__main__":
    if not re.fullmatch("[a-f0-9]{64}", fingerprint):
        raise ValueError("缺少配对指纹，请先按《课堂分享说明.md》完成配对")
    serve(app, host="0.0.0.0", port=int(os.getenv("PORT", "8080")), threads=12)
