"""景点投稿与审核。只有审核通过后才写入公开景点表。"""
import base64
import json
import re
from datetime import datetime
from threading import Lock

from flask import Blueprint, Response, abort, current_app, request
from sqlalchemy import Column, DateTime, Integer, LargeBinary, MetaData, String, Table, Text, select
from sqlalchemy.dialects.mysql import MEDIUMBLOB
from sqlalchemy.exc import IntegrityError

from spark_jobs.recommender import TAGS
from .database import spots, users
from .http_utils import body, check_keys, current_user, number, ok, record, spot_admin
from .routes import engine
from .studio import encode_image, text_field

spot_studio = Blueprint("spot_studio", __name__, url_prefix="/api/spot-submissions")
submissions = Table(
    "spot_submission", MetaData(),
    Column("id", Integer, primary_key=True),
    Column("author_id", Integer, nullable=False, index=True),
    Column("status", String(16), nullable=False, index=True),
    Column("created", DateTime, nullable=False),
    Column("content", Text, nullable=False),
    Column("image", LargeBinary().with_variant(MEDIUMBLOB(), "mysql")),
    Column("reviewer", Integer), Column("reviewed", DateTime),
    Column("remark", String(300)), Column("spot_id", Integer, unique=True),
    Column("active_key", String(196), unique=True),
)
lock = Lock()
PROVINCES = "北京 天津 河北 山西 内蒙古 辽宁 吉林 黑龙江 上海 江苏 浙江 安徽 福建 江西 山东 河南 湖北 湖南 广东 广西 海南 重庆 四川 贵州 云南 西藏 陕西 甘肃 青海 宁夏 新疆 台湾 香港 澳门".split()
FULL = {p: p + ("市" if p in ("北京", "天津", "上海", "重庆") else "省") for p in PROVINCES}
FULL.update(内蒙古="内蒙古自治区", 广西="广西壮族自治区", 西藏="西藏自治区", 宁夏="宁夏回族自治区",
            新疆="新疆维吾尔自治区", 香港="香港特别行政区", 澳门="澳门特别行政区")


def initialize():
    with lock:
        if not current_app.extensions.get("spot_studio_ready"):
            submissions.create(engine(), checkfirst=True)
            current_app.extensions["spot_studio_ready"] = True


@spot_studio.get("/options")
def options():
    return ok(dict(tags=TAGS, provinces=FULL))


def validate(data):
    if not isinstance(data, dict):
        abort(400, "请提交景点资料")
    check_keys(data, ("spot_name", "province", "city", "address", "intro", "tags", "price"))
    obj = {k: text_field(data.get(k), limit, 1) for k, limit in
           (("spot_name", 128), ("province", 32), ("city", 32), ("address", 255), ("intro", 1000))}
    province = obj["province"]
    province = next((p for p in PROVINCES if province in (p, FULL[p])), None)
    if not province or not re.fullmatch(r"[\u3400-\u9fff·]{2,32}", obj["city"]):
        abort(400, "请核对省份和城市名称")
    # 演示地图按简称查询，正式数据使用完整行政区名称。
    mock = current_app.config["MODE"] == "mock"
    obj["province"] = province if mock else FULL[province]
    if mock and len(obj["city"]) > 2:
        obj["city"] = obj["city"].removesuffix("市")
    tags = data.get("tags")
    if (not isinstance(tags, list) or not 1 <= len(tags) <= 2 or
            any(t not in TAGS for t in tags) or len(tags) != len(set(tags))):
        abort(400, "请选择 1～2 个不同的景点标签")
    price = data.get("price")
    if price is not None and not re.fullmatch(r"\d{1,8}(\.\d{1,2})?", str(price), re.ASCII):
        abort(400, "票价应为非负金额，最多两位小数")
    return dict(**obj, tags=tags, price=None if price is None else float(price))


def check_duplicate(db, obj):
    s = spots.c
    city = obj["city"].removesuffix("市")
    if db.scalar(select(s.spot_id).where(s.province == obj["province"], s.city.in_([city, city+"市"]),
                                         s.spot_name == obj["spot_name"]).limit(1)) is not None:
        abort(409, "该城市已有同名景点")


@spot_studio.post("")
def submit():
    with engine().connect() as db:
        user = current_user(db)
        if spot_admin(user):
            abort(403, "管理员仅负责审核，不能提交景点")
        uid = user["user_id"]
    initialize()
    request.max_content_length = 6 * 1024 * 1024
    if request.is_json:
        obj, image = validate(body()), None
    else:
        check_keys(request.form, ("spot",))
        check_keys(request.files, ("photo",))
        try:
            obj = validate(json.loads(request.form.get("spot", "")))
        except ValueError:
            abort(400, "景点格式错误")
        files = request.files.getlist("photo")
        if len(files) > 1:
            abort(400, "只能上传一张封面图")
        image = encode_image(files[0]) if files else None
    key = "|".join([obj["province"], obj["city"].removesuffix("市"), obj["spot_name"].casefold()])
    try:
        with engine().begin() as db:
            check_duplicate(db, obj)
            sid = db.execute(submissions.insert().values(
                author_id=uid, created=datetime.now(), status="pending", active_key=key,
                content=json.dumps(obj, ensure_ascii=False), image=image)).inserted_primary_key[0]
    except IntegrityError:
        abort(409, "该城市已有同名景点在审核或已上架")
    return ok(dict(id=sid, status="pending"))


@spot_studio.get("")
def inbox():
    check_keys(request.args, ("scope", "page"))
    scope = request.args.get("scope", "mine")
    page = number("page", 1, 1000000)
    if scope not in ("mine", "pending", "approved", "rejected"):
        abort(400, "未知投稿状态")
    initialize()
    with engine().connect() as db:
        user = current_user(db)
        can_review = spot_admin(user)
        if scope != "mine" and not can_review:
            abort(403, "仅管理员可查看审核列表")
        c = submissions.c
        query = select(c.id, c.author_id, users.c.username, c.content, c.status, c.created,
                       c.reviewed, c.remark, c.spot_id, c.image.is_not(None).label("has_photo")
                       ).join(users, users.c.user_id == c.author_id)
        query = query.where(c.author_id == user["user_id"] if scope == "mine" else c.status == scope)
        rows = db.execute(query.order_by(c.id.desc()).offset((page-1)*20).limit(21)).mappings().all()
        items = []
        for row in rows[:20]:
            item = record(row)
            item.update(json.loads(item.pop("content")))
            item["mine"] = item.pop("author_id") == user["user_id"]
            items.append(item)
        return ok(dict(admin=can_review, items=items, more=len(rows) > 20))


@spot_studio.get("/<int:sid>/photo")
@spot_studio.get("/<int:sid>/preview")
def photo(sid):
    initialize()
    c = submissions.c
    with engine().connect() as db:
        row = db.execute(select(c.image, c.author_id, c.status).where(c.id == sid)).first()
        if not row or not row.image:
            abort(404, "未找到照片")
        if request.path.endswith("/preview"):
            user = current_user(db)
            if user["user_id"] != row.author_id and not spot_admin(user):
                abort(403, "无权预览")
            return ok(base64.b64encode(row.image).decode("ascii"))
        if row.status != "approved":
            abort(404, "未找到照片")
        return Response(row.image, mimetype="image/jpeg", headers={"X-Content-Type-Options": "nosniff"})


@spot_studio.post("/<int:sid>/review")
def review(sid):
    obj = body()
    check_keys(obj, ("decision", "remark"))
    decision = obj.get("decision")
    if decision not in ("approve", "reject"):
        abort(400, "请选择通过或退回")
    remark = text_field(obj.get("remark", ""), 300, 1 if decision == "reject" else 0)
    initialize()
    c = submissions.c
    with engine().begin() as db:
        user = current_user(db)
        if not spot_admin(user):
            abort(403, "仅管理员可审核景点")
        row = db.execute(select(c.author_id, c.content, c.image.is_not(None).label("has_photo"))
                         .where(c.id == sid)).first()
        if not row:
            abort(404, "投稿不存在")
        if row.author_id == user["user_id"]:
            abort(403, "自己的投稿需由另一位管理员审核")
        approved = decision == "approve"
        status = "approved" if approved else "rejected"
        # 条件更新只允许一位审核人成功，公开景点写入失败时一起回滚。
        updated = db.execute(submissions.update().where(c.id == sid, c.status == "pending").values(
            status=status, reviewer=user["user_id"], reviewed=datetime.now(), remark=remark,
            active_key=c.active_key if approved else None))
        if not updated.rowcount:
            abort(409, "投稿已处理，请刷新列表")
        if not approved:
            return ok(dict(status=status))
        content = json.loads(row.content)
        check_duplicate(db, content)
        content["tags"] = ",".join(content["tags"])
        if row.has_photo:
            content["img_url"] = f"/api/spot-submissions/{sid}/photo"
        # 原始数据使用不连续的整数主键，避开已经导入的编号。
        spot_id = 2147483648 - sid
        while spot_id > 0 and db.scalar(select(spots.c.spot_id).where(spots.c.spot_id == spot_id)) is not None:
            spot_id -= 1
        if spot_id <= 0:
            abort(409, "没有可用景点编号")
        try:
            db.execute(spots.insert().values(spot_id=spot_id, **content))
        except IntegrityError:
            abort(409, "景点编号发生冲突，请刷新后重试")
        db.execute(submissions.update().where(c.id == sid).values(spot_id=spot_id))
    current_app.extensions["spot_catalog"].invalidate()
    return ok(dict(status=status, spot_id=spot_id))
