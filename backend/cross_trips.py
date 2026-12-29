"""跨市行程按天保存站点快照。私人行程经作者送审和管理员批准后公开。"""
import json
from datetime import datetime

from flask import Blueprint, abort, request
from sqlalchemy import Column, DateTime, Integer, String, Table, Text, select

from .database import users
from .http_utils import body, check_keys, current_user, number, ok, trip_admin
from .routes import engine
from .studio import number as integer, require_admin, text_field, validate_day
from .trips import CITY_FILES, cities, initialize, publication, route_sites, schema

cross = Blueprint("cross", __name__, url_prefix="/api/trips/cross")
records = Table("cross_trip", schema,
                Column("id", Integer, primary_key=True),
                Column("author_id", Integer, nullable=False, index=True),
                Column("status", String(16), nullable=False, index=True),
                Column("content", Text, nullable=False),
                Column("created", DateTime, nullable=False),
                Column("reviewer", Integer), Column("reviewed", DateTime),
                Column("remark", String(300)))


def open_cities(db):
    return set(db.scalars(select(cities.c.city).join(publication, publication.c.city == cities.c.city)
                          .where(cities.c.enabled == 1, publication.c.status == "approved").distinct()))


def validate(db, obj, cache):
    check_keys(obj, ("title", "intro", "mode", "days"))
    title = text_field(obj.get("title"), 60, 2)
    intro = text_field(obj.get("intro", ""), 600)
    mode, days = obj.get("mode"), obj.get("days")
    if mode not in ("rail", "car") or not isinstance(days, list) or not 2 <= len(days) <= 30:
        abort(400, "请选择交通方式并安排 2 至 30 天行程")
    opened = open_cities(db)
    visited, previous, end = set(), None, 0
    seen = set()
    for day in days:
        if not isinstance(day, dict):
            abort(400, "每日行程格式无效")
        check_keys(day, ("city", "start", "visits", "cost"))
        city, cost = day.get("city"), day.get("cost")
        if not isinstance(city, str) or city not in CITY_FILES or city not in opened:
            abort(400, "行程包含未开放的城市")
        if city != previous:
            if city in visited:
                abort(400, "同一城市的行程请连续安排")
            if end > 900:
                abort(400, "换城日请在 15:00 前结束游玩")
            visited.add(city)
            previous = city
            seen.clear()
        if cost is not None and not integer(cost, 0, 999999):
            abort(400, "市内费用应为非负整数或留空")
        if city not in cache:
            cache[city] = route_sites(db, city)
        start, visits = day.get("start"), day.get("visits")
        length = validate_day([start, visits], city, cache[city], seen)
        end = int(start[:2])*60 + int(start[3:]) + length
        if any(cache[city][str(stop[0])]["district"] == "金门县" for stop in visits):
            abort(400, "行程包含暂不支持的站点")
    if len(visited) < 2:
        abort(400, "跨市行程至少需要两座城市")
    return dict(title=title, intro=intro, mode=mode, days=days)


@cross.post("")
def create():
    initialize()
    with engine().begin() as db:
        uid = current_user(db, lock=True)["user_id"]
        obj = body()
        action = obj.pop("action", None)
        if action not in ("save", "publish"):
            abort(400, "请选择保存或发布")
        content = json.dumps(validate(db, obj, {}), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        status = "pending" if action == "publish" else "saved"
        prior = db.execute(select(records).where(records.c.author_id == uid, records.c.content == content,
                           records.c.status.in_(["saved", "pending", "approved"])).with_for_update()).first()
        if prior:
            if prior.status == "saved" and action == "publish":
                db.execute(records.update().where(records.c.id == prior.id).values(status="pending"))
            else:
                status = prior.status
            return ok(dict(id=prior.id, status=status))
        rid = db.execute(records.insert().values(author_id=uid, status=status, created=datetime.now(),
                                                 content=content)).inserted_primary_key[0]
        return ok(dict(id=rid, status=status))


@cross.get("")
def listing():
    initialize()
    check_keys(request.args, ("scope", "page"))
    scope = request.args.get("scope", "public")
    page = number("page", 1, 100000)
    with engine().connect() as db:
        user = current_user(db, optional=scope == "public")
        admin = bool(user and trip_admin(user))
        c = records.c
        if scope == "mine":
            condition = c.author_id == user["user_id"]
        elif scope == "public":
            condition = c.status == "approved"
        elif scope in ("pending", "offline"):
            if not admin:
                abort(403, "仅管理员可查看审核列表")
            condition = c.status == scope
        else:
            abort(400, "列表类型无效")
        rows = db.execute(select(records, users.c.username).join(users, users.c.user_id == c.author_id)
                          .where(condition).order_by(c.id.desc()).offset((page-1)*20).limit(21)).all()
        opened = open_cities(db)
        cache, items = {}, []
        for row in rows[:20]:
            plan = json.loads(row.content)
            if scope == "public" and any(day["city"] not in opened for day in plan["days"]):
                continue
            names = []
            for day in plan["days"]:
                city = day["city"]
                if city not in cache:
                    cache[city] = route_sites(db, city)
                names.append([cache[city].get(str(stop[0]), {}).get("name", "景点已不可用")
                              for stop in day["visits"]])
            mine = bool(user and row.author_id == user["user_id"])
            items.append(dict(**plan, id=row.id, status=row.status, author=row.username, mine=mine, names=names,
                              remark=row.remark if scope != "public" else None))
        return ok(dict(items=items, admin=admin, more=len(rows)>20))


@cross.post("/<int:rid>/review")
def review(rid):
    initialize()
    with engine().begin() as db:
        reviewer = require_admin(db)
        obj = body()
        check_keys(obj, ("decision", "remark"))
        decision = obj.get("decision")
        transitions = {"approve": ("pending", "approved"), "reject": ("pending", "rejected"),
                       "offline": ("approved", "offline"), "restore": ("offline", "approved")}
        if not isinstance(decision, str) or decision not in transitions:
            abort(400, "审核操作无效")
        before, after = transitions[decision]
        note = text_field(obj.get("remark", ""), 300, int(after in ("rejected", "offline")))
        row = db.execute(select(records).where(records.c.id == rid).with_for_update()).first()
        if not row or row.status != before:
            abort(409, "行程不存在或状态已更新")
        if row.author_id == reviewer:
            abort(403, "不能审核自己的线路")
        if after == "approved":
            validate(db, json.loads(row.content), {})
        result = db.execute(records.update().where(records.c.id == rid, records.c.status == before)
                            .values(status=after, reviewer=reviewer, reviewed=datetime.now(), remark=note))
        if not result.rowcount:
            abort(409, "该版本已处理")
        return ok(dict(status=after))
