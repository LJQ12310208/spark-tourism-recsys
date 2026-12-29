"""接口通用的响应、参数校验和身份检查。"""
import math
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import jwt
from flask import abort, current_app, jsonify, request
from sqlalchemy import select

from spark_jobs.recommender import TAGS

from .database import users
from .history import normalize_tags, split_tags


def ok(data):
    return jsonify(code=200, msg="success", data=data)


def record(row):
    return {k: float(v) if isinstance(v, Decimal) else
            v.strftime("%Y-%m-%d %H:%M:%S") if isinstance(v, datetime) else v
            for k, v in row.items()}


def body():
    if not request.is_json:
        abort(400, "请提交 JSON 对象")
    obj = request.get_json(silent=True)
    if not isinstance(obj, dict):
        abort(400, "请提交 JSON 对象")
    return obj


def check_keys(obj, allowed):
    if set(obj) - set(allowed):
        abort(400, "请求包含不支持的字段")


def number(name, default, maximum, integer=True):
    if name not in request.args:
        return default
    raw = request.args[name]
    try:
        value = int(raw) if integer else float(raw)
        if "_" not in raw and (1 if integer else 0) <= value <= maximum and math.isfinite(value):
            return value
    except (ValueError, OverflowError):
        pass
    abort(400, f"{name} 超出范围或格式不正确")


def profile_values(obj):
    tags = obj.get("prefer_tags")
    if isinstance(tags, list):
        tags = normalize_tags(tags)
    if (not isinstance(tags, list) or not 2 <= len(tags) <= 3 or
            any(t not in TAGS for t in tags) or len(set(tags)) != len(tags)):
        abort(400, "请选择 2～3 个不同的标准兴趣标签")
    values = {"prefer_tags": ",".join(tags)}
    for name, allowed in (("budget_level", ("low", "mid", "high")),
                          ("prefer_season", ("春", "夏", "秋", "冬", "不限"))):
        if name in obj:
            if obj[name] is not None and obj[name] not in allowed:
                abort(400, f"{name} 不合法")
            values[name] = obj[name]
    return values


def trip_admin(user):
    if current_app.config["MODE"] == "mock":
        return user["user_id"] == 900001 and user["username"] == "demo_admin"
    return user["user_id"] in current_app.config["TRIP_ADMIN_IDS"]


def spot_admin(user):
    return trip_admin(user) or (current_app.config["MODE"] == "mock"
                           and user["user_id"] == 899999 and user["username"] == "demo_review")


def auth_response(user):
    now = datetime.now(timezone.utc)
    token = jwt.encode({"sub": str(user["user_id"]), "iat": now, "exp": now + timedelta(hours=24)},
                       current_app.config["JWT_SECRET"], algorithm="HS256")
    return ok({"user_id": user["user_id"], "username": user["username"],
               "prefer_tags": split_tags(user["prefer_tags"]), "token": token, "spot_admin": spot_admin(user), "trip_admin": trip_admin(user)})


def current_user(db, *, optional=False, lock=False):
    header = request.headers.get("Authorization")
    if optional and not header:
        return None
    parts = (header or "").split()
    if len(parts) != 2 or parts[0].lower() != "bearer":
        abort(401, "请先登录")
    try:
        payload = jwt.decode(parts[1], current_app.config["JWT_SECRET"], algorithms=["HS256"],
                             options={"require": ["exp", "sub"]})
        uid = int(payload["sub"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        abort(401, "登录凭证无效或已过期")
    query = select(users).where(users.c.user_id == uid)
    if lock:
        query = query.with_for_update()
    user = db.execute(query).mappings().first()
    if not user:
        abort(401, "用户不存在")
    return user


def require_owner(user, uid):
    if type(uid) is not int or not 1 <= uid <= 2147483647:
        abort(400, "用户编号无效")
    if user["user_id"] != uid:
        abort(403, "只能操作本人数据")
