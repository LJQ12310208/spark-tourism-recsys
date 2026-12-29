"""城市线路投稿、图片与审核。公开记录与每次投稿版本分别保存。"""
import base64
import io
import json
import re
from datetime import datetime

from flask import Blueprint, Response, abort, request
from PIL import Image, ImageOps
from sqlalchemy import Column, DateTime, Integer, LargeBinary, String, Table, Text, select
from sqlalchemy.dialects.mysql import MEDIUMBLOB

from .database import users
from .http_utils import body, check_keys, current_user, ok, trip_admin
from .routes import engine
from .trips import available, cities, route_sites, describe, initialize, plans, publication, request_city, schema

studio = Blueprint("studio", __name__, url_prefix="/api/trips")
versions = Table("trip_submission", schema,
                 Column("id", Integer, primary_key=True),
                 Column("trip_id", Integer, index=True),
                 Column("author_id", Integer, nullable=False, index=True),
                 Column("status", String(16), nullable=False),
                 Column("content", Text, nullable=False),
                 Column("created", DateTime, nullable=False),
                 Column("reviewer", Integer), Column("reviewed", DateTime),
                 Column("remark", String(300)))
photos = Table("trip_photo", schema, Column("id", Integer, primary_key=True),
               Column("version", Integer, nullable=False, index=True),
               Column("image", LargeBinary().with_variant(MEDIUMBLOB(), "mysql"), nullable=False))
MB = 1024 * 1024
CHOICES = dict(duration=["半日", "一日", "两日", "夜游"], mode=["步行", "公交地铁", "自驾"],
               pace=["轻松", "适中", "紧凑"], people=["独自", "朋友", "家庭", "亲子", "情侣"])


def require_admin(db):
    user = current_user(db)
    if not trip_admin(user):
        abort(403, "仅线路管理员可操作")
    return user["user_id"]


def text_field(value, limit, minimum=0):
    if not isinstance(value, str) or not minimum <= len(value.strip()) <= limit:
        abort(400, f"文本长度应为 {minimum} 至 {limit} 字")
    return value.strip()


def number(n, low, high):
    return type(n) is int and low <= n <= high


def validate_day(day, city, sites, seen):
    if not isinstance(day, list) or len(day) != 2:
        abort(400, "行程格式错误")
    start, stops = day
    if not isinstance(start, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", start):
        abort(400, "出发时间无效")
    if not isinstance(stops, list) or not 1 <= len(stops) <= 10:
        abort(400, "每天安排 1 至 10 站")
    length = 0
    for i, stop in enumerate(stops):
        if not isinstance(stop, list) or len(stop) != 3:
            abort(400, "站点格式错误")
        sid, stay, gap = stop
        if type(sid) is not int or str(sid) not in sites or sid in seen:
            abort(400, f"请从{city}站点库选择不同景点")
        if not number(stay, 5, 600) or not number(gap, 0, 360) or (i == 0 and gap):
            abort(400, "停留时间或转场时间无效")
        seen.add(sid)
        length += stay + gap
    if int(start[:2])*60 + int(start[3:]) + length > 1440:
        abort(400, "行程超过午夜，请调整时间或分天安排")
    return length


def validate(obj, city, sites):
    if not isinstance(obj, dict):
        abort(400, "请提交线路信息")
    check_keys(obj, ("title", "intro", "duration", "mode", "pace", "people", "days", "costs"))
    obj["title"] = text_field(obj.get("title"), 40, 2)
    obj["intro"] = text_field(obj.get("intro", ""), 600)
    for key in ("duration", "mode", "pace"):
        if obj.get(key) not in CHOICES[key]:
            abort(400, "请选择游玩时间、交通和强度")
    people = obj.get("people")
    if not isinstance(people, list) or not people or any(x not in CHOICES["people"] for x in people):
        abort(400, "请选择适合人群")
    obj["people"] = list(dict.fromkeys(people))
    days, costs = obj.get("days"), obj.get("costs")
    count = 2 if obj["duration"] == "两日" else 1
    if not isinstance(costs, list) or len(costs) != 2 + count or not all(number(v, 0, 99999) for v in costs):
        abort(400, "请按项填写非负整数费用")
    if not isinstance(days, list) or len(days) != count:
        abort(400, "天数与行程不符")
    seen = set()
    for day in days:
        length = validate_day(day, city, sites, seen)
        if obj["duration"] == "半日" and length > 360:
            abort(400, "半日游请控制在 6 小时内")
    if len(seen) < 2:
        abort(400, "线路至少需要两个不同景点")
    return obj


def encode_image(file):
    raw = file.read(5*MB + 1)
    if len(raw) > 5*MB:
        abort(413, "单张图片不得超过 5 MB")
    try:
        with Image.open(io.BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as im:
            if im.width * im.height > 20000000 or getattr(im, "is_animated", False):
                abort(400, "请上传不超过 2000 万像素的静态照片")
            im.load()
            im = ImageOps.exif_transpose(im)
            im.thumbnail((1600, 1600))
            out = io.BytesIO()
            im.convert("RGB").save(out, "JPEG", quality=86)
            return out.getvalue()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        abort(400, "无法读取图片，请选择有效的 JPG、PNG 或 WebP")


def version_rows(db, condition):
    query = select(versions, users.c.username).join(users, users.c.user_id == versions.c.author_id)
    rows = db.execute(query.where(condition).order_by(versions.c.id.desc())).mappings().all()
    by_version = {r["id"]: [] for r in rows}
    if by_version:
        for vid, pid in db.execute(select(photos.c.version, photos.c.id).where(
                photos.c.version.in_(by_version)).order_by(photos.c.id)):
            by_version[vid].append(pid)
    for r in rows:
        yield dict(**json.loads(r["content"]), id=r["trip_id"], submission=r["id"],
                   author=r["username"], photos=by_version[r["id"]], status=r["status"],
                   created=r["created"].strftime("%Y-%m-%d %H:%M"), remark=r["remark"] or "")


def community_plans(db, ids, sites):
    if not ids:
        return {}
    return {r["id"]: describe(r, sites) for r in version_rows(db, (versions.c.status == "approved") &
                                                       versions.c.trip_id.in_(ids))}


@studio.get("/studio")
def workspace():
    city = request_city()
    initialize()
    with engine().connect() as db:
        user = current_user(db)
        manager = trip_admin(user)
        in_city = versions.c.trip_id.in_(select(publication.c.trip_id).where(publication.c.city == city))
        condition = (versions.c.author_id == user["user_id"]) & in_city
        mine = list(version_rows(db, condition & (versions.c.status != "superseded")))
        payload = dict(city=city, mine=mine, admin=manager, choices=CHOICES,
                       sites=[dict(id=s["id"], name=s["name"], district=s["district"], image=s["image"],
                                   community=s.get("community", False))
                              for s in route_sites(db, city).values()])
        if manager:
            published = dict(db.execute(select(publication.c.trip_id, publication.c.status)
                                        .where(publication.c.city == city)).all())
            payload.update(enabled=bool(db.scalar(select(cities.c.enabled).where(cities.c.city == city))),
                           submissions=list(version_rows(db, in_city & (versions.c.status != "draft"))),
                           official=[dict(id=k, title=v["title"], status=published[k],
                                          districts=v["districts"]) for k, v in plans.items() if k in published])
        return ok(payload)


@studio.post("/submissions")
def submit():
    city = request_city()
    initialize()
    with engine().connect() as db:
        uid = current_user(db)["user_id"]
        sites = route_sites(db, city)
    request.max_content_length = 21*MB
    if request.mimetype != "multipart/form-data":
        abort(400, "请使用线路投稿表单")
    try:
        obj = validate(json.loads(request.form.get("route", "")), city, sites)
        keep = json.loads(request.form.get("keep", "[]"))
        order = json.loads(request.form.get("order", "null"))
    except (ValueError, RecursionError):
        abort(400, "线路内容格式无效")
    status = request.form.get("status", "pending")
    if status not in ("draft", "pending"):
        abort(400, "投稿状态无效")
    source = request.form.get("source", "")
    if source and not re.fullmatch("[1-9][0-9]{0,8}", source):
        abort(400, "原稿编号无效")
    files = request.files.getlist("photos")
    if not isinstance(keep, list) or len(files)+len(keep) > 4 or not all(number(i, 1, 2147483647) for i in keep):
        abort(400, "每条线路最多四张照片")
    images = [encode_image(f) for f in files]
    with engine().begin() as db:
        current_user(db, lock=True)
        tid = None
        if source:
            original = db.execute(select(versions).where(versions.c.id == int(source)).with_for_update()).first()
            if not original or original.author_id != uid:
                abort(403, "只能编辑自己的投稿")
            tid = original.trip_id
            if db.scalar(select(publication.c.city).where(publication.c.trip_id == tid)) != city:
                abort(400, "不能跨城市修改线路")
            latest = db.scalar(select(versions.c.id).where(versions.c.trip_id == tid)
                               .order_by(versions.c.id.desc()).limit(1))
            if latest != original.id or original.status == "pending":
                abort(409, "请刷新后编辑最新版本，审核中不可修改")
            if original.status == "draft":
                db.execute(versions.update().where(versions.c.id == original.id).values(status="superseded"))
            if keep:
                saved = dict(db.execute(select(photos.c.id, photos.c.image).where(
                    photos.c.version == original.id, photos.c.id.in_(keep))).all())
                if len(saved) != len(keep):
                    abort(400, "原图来源不正确")
                if order is None:
                    order = keep + [0]*len(images)
                if (not isinstance(order, list) or any(type(i) is not int for i in order)
                        or sorted(order) != sorted(keep + [0]*len(images))):
                    abort(400, "图片顺序无效")
                fresh = iter(images)
                images = [saved[k] if k else next(fresh) for k in order]
        elif keep:
            abort(400, "无法引用其他线路的图片")
        vid = db.execute(versions.insert().values(author_id=uid, trip_id=tid, status=status,
                         created=datetime.now(), content=json.dumps(obj, ensure_ascii=False))).inserted_primary_key[0]
        if tid is None:
            tid = 100000 + vid
            db.execute(versions.update().where(versions.c.id == vid).values(trip_id=tid))
            db.execute(publication.insert().values(trip_id=tid, city=city, author_id=uid, status="unpublished"))
        for image in images:
            db.execute(photos.insert().values(version=vid, image=image))
        return ok(dict(id=tid, submission=vid, status=status))

@studio.post("/<int:tid>/review")
def review(tid):
    initialize()
    with engine().begin() as db:
        reviewer = require_admin(db)
        obj = body()
        check_keys(obj, ("decision", "submission", "remark"))
        decision = obj.get("decision")
        vid = obj.get("submission")
        if decision not in ("approve", "reject", "offline", "restore"):
            abort(400, "操作无效")
        reason = text_field(obj.get("remark", ""), 300, 1 if decision in ("reject", "offline") else 0)
        pub = db.execute(select(publication).where(publication.c.trip_id == tid).with_for_update()).first()
        if not pub or pub.city != request_city():
            abort(404, "线路不存在")
        if pub.author_id == reviewer:
            abort(403, "不能审核自己的线路")
        v = versions.c
        updates = dict(reviewer=reviewer, reviewed=datetime.now(), remark=reason)
        if decision in ("approve", "reject"):
            if not number(vid, 1, 2147483647):
                abort(400, "请选择审核版本")
            status = "approved" if decision == "approve" else "rejected"
            edited = db.execute(versions.update().where(v.id == vid, v.trip_id == tid, v.status == "pending")
                                .values(status=status, **updates))
            if not edited.rowcount:
                abort(409, "该版本已处理或不在审核队列")
            if decision == "reject":
                return ok(dict(status=status))
            db.execute(versions.update().where(v.trip_id == tid, v.id != vid,
                       v.status.in_(["approved", "offline"])).values(status="archived"))
        else:
            previous, status = ("approved", "offline") if decision == "offline" else ("offline", "approved")
            if pub.status != previous:
                abort(409, "线路状态已变化，请刷新")
            if pub.author_id is not None:
                if not number(vid, 1, 2147483647):
                    abort(400, "请选择线路版本")
                changed = db.execute(versions.update().where(v.trip_id == tid, v.id == vid, v.status == previous)
                                     .values(status=status, **updates))
                if not changed.rowcount:
                    abort(409, "该版本已经更新")
        db.execute(publication.update().where(publication.c.trip_id == tid).values(status=status))
        return ok(dict(status=status))


@studio.put("/city")
def city_switch():
    initialize()
    with engine().begin() as db:
        require_admin(db)
        obj = body()
        check_keys(obj, ("enabled",))
        if type(obj.get("enabled")) is not bool:
            abort(400, "开放状态无效")
        city = request_city()
        db.execute(cities.update().where(cities.c.city == city).values(enabled=int(obj["enabled"])))
        return ok(dict(city=city, **obj))


@studio.get("/photos/<int:pid>")
@studio.get("/photos/<int:pid>/preview")
def photo(pid):
    initialize()
    preview = request.path.endswith("/preview")
    with engine().connect() as db:
        v = versions.c
        row = db.execute(select(photos.c.image, v.author_id, v.status, v.trip_id)
                         .join(versions, v.id == photos.c.version).where(photos.c.id == pid)).first()
        if not row:
            abort(404, "图片不存在")
        if preview:
            user = current_user(db)
            if user["user_id"] != row.author_id and (not trip_admin(user) or row.status in ("draft", "superseded")):
                abort(403, "无权查看图片")
            return ok(base64.b64encode(row.image).decode("ascii"))
        if row.status != "approved" or row.trip_id not in available(db):
            abort(404, "图片未公开")
        return Response(row.image, mimetype="image/jpeg", headers={"X-Content-Type-Options": "nosniff"})
