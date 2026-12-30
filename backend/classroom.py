"""仅用于临时课堂分享。入口会话与原应用的 JWT 分离。"""
import gzip
import secrets
import threading
import time
from collections import defaultdict, deque

from flask import abort, redirect, render_template, request
from sqlalchemy import func, select

from .database import events, spots, users
from .trips import cities, publication, events as trip_events
from .studio import photos, versions
from .spot_studio import submissions
from .cross_trips import records

# 只能从固定的 SQLAlchemy 表和列读取。省略账号、口令、图片和未公开的投稿正文。
TABLES = {
    table.name: (title, table, [table.c[key] for key in fields.split()])
    for title, table, fields in (
        ("景点", spots, "spot_id spot_name province city level rating price sales tags address lng lat"),
        ("景点行为", events, "id user_id spot_id behavior_type rating created_at"),
        ("用户偏好", users, "user_id prefer_tags budget_level prefer_season"),
        ("开放城市", cities, "city enabled"),
        ("已发布线路", publication, "trip_id city author_id status"),
        ("线路行为", trip_events, "id user_id trip_id action stars created_at"),
        ("线路投稿", versions, "id trip_id author_id status created reviewed"),
        ("线路图片索引", photos, "id version"),
        ("跨市行程", records, "id author_id status created reviewed"),
        ("景点投稿", submissions, "id author_id status created reviewed spot_id"),
    )
}

COOKIE = "__Host-zhiyou"
IDLE = 30 * 60
LIMIT = 50


def protect(app, student, teacher):
    sessions = {}
    attempts = defaultdict(deque)
    lock = threading.Lock()
    cache_lock = threading.Lock()
    cache = {}
    explore = app.view_functions["explore.map_recommendations"]

    # 只合并同一时段无参数、未登录的地图首屏请求，不缓存任何个人结果。
    def shared_map():
        if request.query_string or "Authorization" in request.headers or request.method != "GET":
            return explore()
        with cache_lock:
            if time.monotonic() >= cache.get("until", 0):
                response = app.make_response(explore())
                if response.status_code != 200:
                    return response
                cache.update(data=response.get_data(), until=time.monotonic() + 20)
            return app.response_class(cache["data"], mimetype="application/json")

    app.view_functions["explore.map_recommendations"] = shared_map

    def release_seats():
        # 域名变更后旧浏览器 Cookie 不会带到新域名，避免 50 个旧会话一直占座。
        with lock:
            sessions.clear()
            attempts.clear()

    app.extensions["release_seats"] = release_seats

    def check_rate(key, limit):
        now = time.monotonic()
        with lock:
            queue = attempts[key]
            while queue and queue[0] <= now - 60:
                queue.popleft()
            if len(queue) >= limit:
                abort(429, "操作过于频繁，请稍后再试")
            queue.append(now)

    def role():
        token = request.cookies.get(COOKIE)
        now = time.monotonic()
        with lock:
            for key, (_, last) in list(sessions.items()):
                if now - last >= IDLE:
                    del sessions[key]
                    attempts.pop(key, None)
            if token in sessions:
                kind = sessions[token][0]
                sessions[token] = kind, now
                return kind

    @app.before_request
    def gate():
        if request.method not in ("GET", "HEAD"):
            if request.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
                abort(403)
            origin = request.headers.get("Origin")
            if origin and origin != "https://" + request.host:
                abort(403)
        kind = role()
        if request.endpoint == "enter":
            return
        if not kind:
            if request.path.startswith("/api/"):
                abort(403, "课堂访问已过期，请刷新首页重新输入访问码")
            return redirect("/enter?db=1" if request.path == "/teacher" else "/enter")
        if request.endpoint == "teacher_view" and kind != "teacher":
            abort(403, "仅限教师，请使用教师码重新进入")
        if request.path.startswith("/api/auth/"):
            check_rate(request.cookies[COOKIE], 10)

    # 在原应用的蓝图访问检查前执行。
    @app.after_request
    def headers(response):
        response.headers.update({
            "Cache-Control": "private, no-store",
            # 保留同源表单的 Origin，避免浏览器将其改为 null 后被 gate 拒绝。
            "Referrer-Policy": "same-origin",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "X-Robots-Tag": "noindex, nofollow",
            "Content-Security-Policy": "frame-ancestors 'none'; base-uri 'self'; object-src 'none'",
        })
        if request.endpoint in ("enter", "teacher_view"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
                "base-uri 'none'; frame-ancestors 'none'")
        if (request.method == "GET" and response.status_code == 200
                and request.endpoint not in ("teacher_view", "enter")
                and response.mimetype in ("text/html", "text/css", "text/javascript",
                                          "application/javascript", "application/json")
                and not response.headers.get("Content-Encoding")):
            response.vary.add("Accept-Encoding")
            if request.accept_encodings["gzip"] > 0:
                response.direct_passthrough = False
                data = response.get_data()
                if len(data) > 400:
                    response.set_data(gzip.compress(data, compresslevel=5))
                    response.headers["Content-Encoding"] = "gzip"
                    response.headers.pop("ETag", None)
        return response

    @app.route("/enter", methods=["GET", "POST"])
    def enter():
        db = request.args.get("db") == "1"
        if request.method == "GET":
            return render_template("classroom.html", db=db)
        check_rate("entry", 180)
        code = request.form.get("code", "").strip().encode()
        is_teacher = secrets.compare_digest(code, teacher.encode())
        if not is_teacher and (db or not secrets.compare_digest(code, student.encode())):
            return render_template("classroom.html", db=db, error="访问码有误，请核对后重试。"), 403
        token = secrets.token_urlsafe(32)
        with lock:
            old = request.cookies.get(COOKIE)
            if old not in sessions and len(sessions) >= LIMIT:
                return render_template("classroom.html", db=db, error="当前 50 个名额已满，请稍后再试。"), 429
            sessions.pop(old, None)
            attempts.pop(old, None)
            sessions[token] = ("teacher" if is_teacher else "student", time.monotonic())
        response = redirect("/teacher" if is_teacher else "/", 303)
        response.set_cookie(COOKIE, token, secure=True, httponly=True, samesite="Lax")
        return response

    @app.post("/leave")
    def leave():
        with lock:
            token = request.cookies.get(COOKIE)
            sessions.pop(token, None)
            attempts.pop(token, None)
        response = redirect("/enter", 303)
        response.delete_cookie(COOKIE, secure=True)
        response.headers["Clear-Site-Data"] = '"storage"'
        return response

    @app.get("/teacher")
    def teacher_view():
        key = request.args.get("table", spots.name)
        if key not in TABLES:
            abort(404)
        title, table, columns = TABLES[key]
        page = min(100000, max(1, request.args.get("page", 1, type=int)))
        keyword = request.args.get("q", "").strip()[:64] if table is spots else ""
        query = select(*columns)
        count = select(func.count()).select_from(table)
        if keyword:
            cond = spots.c.spot_name.contains(keyword, autoescape=True)
            query, count = query.where(cond), count.where(cond)
        with app.extensions["db"].connect() as conn:
            if conn.dialect.name == "mysql":
                conn.exec_driver_sql("START TRANSACTION READ ONLY")
            total = conn.scalar(count)
            pages = max(1, (total + 24) // 25)
            page = min(page, pages)
            rows = conn.execute(query.order_by(columns[0].desc()).limit(25).offset((page-1)*25)).all()
        return render_template("teacher.html", tables=TABLES, key=key, title=title, rows=rows,
                               total=total, page=page, pages=pages, columns=columns, keyword=keyword)
