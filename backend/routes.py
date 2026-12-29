from datetime import datetime

from flask import Blueprint, abort, current_app, request
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from werkzeug.security import check_password_hash, generate_password_hash

from spark_jobs.recommender import recommend

from .database import events, spots, users
from .history import snapshot, split_tags, spot_state
from .photos import enrich_photo
from .http_utils import (
    auth_response, body, check_keys, current_user, number, ok, profile_values, record, require_owner, spot_admin, trip_admin,
)

api = Blueprint("api", __name__, url_prefix="/api")


def engine():
    return current_app.extensions["db"]


@api.get("/health")
def health():
    with engine().connect() as db:
        db.execute(text("SELECT 1"))
    return ok({"status": "up", "db": "connected", "mode": current_app.config["MODE"],
               "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")})


def credentials(obj):
    name, password = obj.get("username"), obj.get("password")
    if not isinstance(name, str) or not 3 <= len(name.strip()) <= 32:
        abort(400, "用户名长度应为 3～32 个字符")
    if not isinstance(password, str) or not 6 <= len(password) <= 256:
        abort(400, "密码长度应为 6～256 个字符")
    return name.strip(), password


@api.post("/auth/register")
def register():
    obj = body()
    check_keys(obj, ("username", "password", "prefer_tags", "budget_level", "prefer_season"))
    name, password = credentials(obj)
    values = profile_values(obj)
    values.update(username=name, password_hash=generate_password_hash(password))
    try:
        with engine().begin() as db:
            uid = db.execute(users.insert().values(**values)).inserted_primary_key[0]
    except IntegrityError:
        abort(400, "用户名已存在")
    return auth_response({**values, "user_id": uid})


@api.post("/auth/login")
def login():
    obj = body()
    name, password = credentials(obj)
    with engine().connect() as db:
        user = db.execute(select(users).where(users.c.username == name)).mappings().first()
    if not user or not check_password_hash(user["password_hash"], password):
        abort(401, "用户名或密码错误")
    return auth_response(user)


def preferences(user):
    tags = split_tags(user["prefer_tags"])
    # 旧账号可能仍使用 v1 的非标准标签，允许登录后先更新画像。
    profile_values({"prefer_tags": tags})
    return tags


@api.route("/user/profile", methods=["GET", "PUT"])
def profile():
    editing = request.method == "PUT"
    with engine().begin() as db:
        user = dict(current_user(db, lock=editing))
        uid = user["user_id"]
        if "user_id" in request.args:
            require_owner(user, number("user_id", None, 2147483647))
        if editing:
            obj = body()
            require_owner(user, obj.get("user_id", uid))
            check_keys(obj, ("user_id", "prefer_tags", "budget_level", "prefer_season"))
            values = profile_values(obj)
            db.execute(users.update().where(users.c.user_id == uid).values(**values))
            user.update(values)
        tags = preferences(user)
        data = {k: user[k] for k in ("user_id", "username", "budget_level", "prefer_season")}
        data["prefer_tags"] = tags
        data["spot_admin"] = spot_admin(user)
        data["trip_admin"] = trip_admin(user)
        if editing:
            data["updated"] = True
        return ok(data)


def location_filters():
    filters = []
    for key in ("province", "city"):
        value = request.args.get(key, "").strip()
        if value:
            filters.append(spots.c[key] == value)
    cap = number("max_price", None, 99999999.99, integer=False)
    if cap is not None:
        filters.append(spots.c.price <= cap)
    return filters


def as_spot(row):
    data = record(row)
    enrich_photo(data)
    data["tags"] = split_tags(data.get("tags"))
    rating = data.get("rating")
    if rating is not None and not 0 <= rating <= 5:
        data["rating"] = None
    return data


def prefer_photos():
    value = request.args.get("prefer_photos", "1")
    if value not in ("0", "1"):
        abort(400, "prefer_photos 应为 0 或 1")
    return value == "1"


@api.get("/spots")
def search():
    page, size = number("page", 1, 1000000), number("size", 20, 100)
    filters = location_filters()
    s = spots.c
    if request.args.get("level"):
        filters.append(s.level == request.args["level"])
    if request.args.get("season"):
        filters.append(s.suggested_season.contains(request.args["season"], autoescape=True))
    keyword = request.args.get("keyword", "").strip()
    if keyword:
        filters.append(or_(s.spot_name.contains(keyword, autoescape=True),
                           s.tags.contains(keyword, autoescape=True)))
    minimum = number("min_rating", None, 5, integer=False)
    if minimum is not None:
        filters.append(s.rating >= minimum)
    with engine().connect() as db:
        total = db.scalar(select(func.count()).select_from(spots).where(*filters))
        query = (select(text("*")).select_from(spots).where(*filters)
                 .order_by(s.spot_id).limit(size).offset((page - 1) * size))
        items = [as_spot(r) for r in db.execute(query).mappings()]
    return ok({"items": items, "page": page, "size": size, "total": total})


def validate_id(value):
    if type(value) is not int or not 1 <= value <= 2147483647:
        abort(400, "景点编号无效")


@api.get("/spots/<int:spot_id>")
def detail(spot_id):
    validate_id(spot_id)
    with engine().connect() as db:
        user = current_user(db, optional=True)
        row = db.execute(select(text("*")).select_from(spots)
                         .where(spots.c.spot_id == spot_id)).mappings().first()
        if not row:
            abort(404, "景点不存在")
        data = as_spot(row)
        if user:
            data.update(spot_state(db, user["user_id"], spot_id))
        return ok(data)


@api.get("/spots/<invalid>")
@api.get("/recommend/<invalid>")
@api.get("/dashboard/user-radar/<invalid>")
def invalid_id(invalid):
    abort(400, "编号必须为正整数")


@api.post("/behavior")
def behavior():
    with engine().begin() as db:
        user = current_user(db, lock=True)
        uid = user["user_id"]
        obj = body()
        require_owner(user, obj.get("user_id", uid))
        check_keys(obj, ("user_id", "spot_id", "behavior_type", "rating"))
        sid, action, rating = obj.get("spot_id"), obj.get("behavior_type"), obj.get("rating")
        validate_id(sid)
        if action not in ("view", "fav", "unfav", "rate"):
            abort(400, "行为类型无效")
        if action == "rate":
            if type(rating) is not int or not 1 <= rating <= 5:
                abort(400, "个人评分必须为 1～5 的整数")
        elif rating is not None:
            abort(400, "仅评分行为可以提交 rating")
        if db.scalar(select(spots.c.spot_id).where(spots.c.spot_id == sid)) is None:
            abort(404, "景点不存在")
        now = datetime.now().replace(microsecond=0)
        result = db.execute(events.insert().values(
            user_id=uid, spot_id=sid, behavior_type=action, rating=rating, created_at=now))
        return ok({"record_id": result.inserted_primary_key[0], "behavior_type": action,
                   "created_at": now.strftime("%Y-%m-%d %H:%M:%S"), "spot_id": sid,
                   **spot_state(db, uid, sid)})


def public_ranking(result):
    """仅返回展示字段，内部打分明细留给离线算法测试。"""
    fields = ("spot_id", "spot_name", "province", "city", "tags", "price", "rating",
              "img_url", "img_credit", "img_backup", "pred_score", "rank_no")
    return {"items": [{k: item[k] for k in fields if k in item} for item in result["items"]]}


@api.get("/recommend/<int:user_id>")
def recommendations(user_id):
    with engine().connect() as db:
        user = current_user(db)
        require_owner(user, user_id)
        check_keys(request.args, ("province", "city", "max_price", "limit", "size", "season", "prefer_photos"))
        if "size" in request.args and "limit" in request.args:
            abort(400, "请只使用 size 或 limit 指定推荐条数")
        limit = number("size", 10, 20) if "size" in request.args else number("limit", 10, 50)
        tags = preferences(user)
        filters = location_filters()
        season = request.args.get("season", "").strip()
        if season and season != "不限":
            filters.append(spots.c.suggested_season.contains(season, autoescape=True))
        views, feedback = snapshot(db, user_id)
        s = spots.c
        # 维表以 spot_id 为主键。筛选不影响历史，也不在打分前截断候选。
        query = select(s.spot_id, s.spot_name, s.province, s.city, s.tags, s.price, s.rating, s.img_url)
        rows = db.execute(query.where(*filters)).mappings()
        data = recommend(tags, views, (as_spot(r) for r in rows), limit=limit,
                         feedback=feedback, prefer_photos=prefer_photos())
        for item in data["items"]:
            if not item["img_url"]:
                del item["img_url"]  # 兼容七列联调样例
    return ok(public_ranking(data))
