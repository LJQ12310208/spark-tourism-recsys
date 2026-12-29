"""福建城市线路。路线编号跨城市唯一，行为仅作用于线路。"""
import json
import math
from datetime import datetime
from pathlib import Path
from threading import Lock

from flask import Blueprint, abort, current_app, request
from sqlalchemy import Column, DateTime, Integer, MetaData, String, Table, select

from spark_jobs.recommender import TAGS, interest_weights
from .database import spots
from .history import snapshot
from .http_utils import body, check_keys, current_user, ok, trip_admin
from .routes import engine, preferences

trips = Blueprint("trips", __name__, url_prefix="/api/trips")
CITY_FILES = {
    "福州市": "fuzhou", "厦门市": "xiamen", "莆田市": "putian",
    "三明市": "sanming", "泉州市": "quanzhou", "漳州市": "zhangzhou",
    "南平市": "nanping", "龙岩市": "longyan", "宁德市": "ningde",
}
city_sites, catalog, route_city = {}, {}, {}
for city, filename in CITY_FILES.items():
    data = json.loads(Path(__file__).with_name(filename + ".json").read_text(encoding="utf8"))
    city_sites[city] = data["sites"]
    for route in data["routes"]:
        tid = route["id"]
        if tid in catalog or not 0 < tid < 100000:
            raise ValueError(f"精选线路编号重复或越界 {tid}")
        catalog[tid] = route
        route_city[tid] = city
sites = city_sites["福州市"]


def request_city():
    name = request.args.get("city", "福州市")
    if name not in CITY_FILES:
        abort(400, "暂不支持该线路城市")
    return name


schema = MetaData()
cities = Table("trip_city", schema, Column("city", String(32), primary_key=True),
               Column("enabled", Integer, nullable=False))
publication = Table("trip_publication", schema, Column("trip_id", Integer, primary_key=True),
                    Column("city", String(32), nullable=False), Column("author_id", Integer),
                    Column("status", String(16), nullable=False))
events = Table("trip_event", schema, Column("id", Integer, primary_key=True),
               Column("user_id", Integer, nullable=False, index=True),
               Column("trip_id", Integer, nullable=False), Column("action", String(10), nullable=False),
               Column("stars", Integer), Column("created_at", DateTime, nullable=False))
lock = Lock()


def initialize():
    # 只初始化新增线路表，不改动原景点、登录或历史表。已关闭或下架的记录不会重新开放。
    with lock:
        if current_app.extensions.get("trips_ready"):
            return
        from .spot_studio import initialize as initialize_spots
        initialize_spots()
        schema.create_all(engine())
        with engine().begin() as db:
            known_cities = set(db.scalars(select(cities.c.city)))
            for name in CITY_FILES.keys() - known_cities:
                db.execute(cities.insert().values(city=name, enabled=1))
            known = set(db.scalars(select(publication.c.trip_id)))
            for tid in catalog.keys() - known:
                db.execute(publication.insert().values(trip_id=tid, city=route_city[tid], status="approved"))
        current_app.extensions["trips_ready"] = True


def available(db, city=None):
    return set(db.scalars(select(publication.c.trip_id).join(
        cities, publication.c.city == cities.c.city).where(
        cities.c.enabled == 1, publication.c.city.in_([city] if city else CITY_FILES.keys()),
        publication.c.status == "approved")))


def route_sites(db, city):
    """按请求合并预置站点与该市已审核入库的景点，不修改共享的精选线路数据。"""
    from .spot_studio import submissions
    catalog_sites = city_sites[city]
    districts = sorted({s["district"] for s in catalog_sites.values()})
    s, c = spots.c, submissions.c
    query = (select(s.spot_id, s.spot_name, s.tags, s.address, s.intro, s.img_url, s.lng, s.lat)
             .select_from(submissions.join(spots, c.spot_id == s.spot_id))
             .where(c.status == "approved", s.province.in_(["福建", "福建省"]),
                    s.city.in_([city, city.removesuffix("市")]))
             .order_by(c.reviewed.desc(), c.id.desc()))
    added = {}
    for row in db.execute(query):
        district = next((name for name in districts if name in (row.address or "")), "区县待确认")
        tags = [TAGS.index(t) for t in (row.tags or "").split(",") if t in TAGS]
        point = [row.lng, row.lat] if row.lng and row.lat else None
        added[str(row.spot_id)] = dict(id=row.spot_id, name=row.spot_name, district=district,
            community=True, tags=tags, image=row.img_url, note=(row.intro or "")[:120],
            location=row.address or "地址待确认", point=point)
    return {**added, **catalog_sites}


def describe(route, sites):
    minutes = [0.] * len(TAGS)
    stops, districts = [], []
    gaps = total = penalty = 0
    for start, day in route["days"]:
        length = 0
        for sid, stay, gap in day:
            site = sites[str(sid)]
            for tag in site["tags"]:
                minutes[tag] += stay / len(site["tags"])
            stops.append(sid)
            districts.append(site["district"])
            gaps += gap
            length += stay + gap
        total += length
        penalty += max(0, length - 480) / 60
    return dict(**route, minutes=total, cost=sum(route["costs"]),
                districts=list(dict.fromkeys(districts)), stops=stops,
                vector=[round(v / (sum(minutes) or 1), 5) for v in minutes],
                quality=round(max(0, 15 - 6 * gaps / total - penalty), 1))


plans = {tid: describe(r, city_sites[route_city[tid]]) for tid, r in catalog.items()}


def history(db, uid, live):
    states, ratings = {}, {}
    e = events.c
    query = select(events).where(e.trip_id.in_(live), (e.user_id == uid) | (e.action == "rate"))
    for row in db.execute(query.order_by(e.id)):
        if row.action == "rate":
            ratings[row.user_id, row.trip_id] = row.stars
        if uid and row.user_id == uid:
            state = states.setdefault(row.trip_id, {})
            if row.action == "view":
                state["last_view"] = row.id
            elif row.action == "rate":
                state["stars"] = row.stars
            else:
                state["favorite"] = row.action == "fav"
    grouped = {tid: [] for tid in live}
    for (_, tid), stars in ratings.items():
        grouped[tid].append(stars)
    return states, grouped, sum(ratings.values()) / len(ratings) if ratings else 3


def score(plan, weights, state, ratings, prior, prefs):
    vector = plan["vector"]
    sim = sum(x*y for x, y in zip(weights, vector)) / (math.hypot(*weights) * math.hypot(*vector) or 1)
    stars = state.get("stars", 3)
    bonus = 2 * (stars - 3)
    if stars >= 3:
        bonus += 2 * bool(state.get("favorite")) + bool(state.get("last_view"))
    interest = min(50, max(0, 50 * sim + min(4, bonus)))
    matches = [k for k, v in prefs.items() if (v in plan[k] if k == "people" else v == plan[k])]
    demand = 25 * len(matches) / len(prefs) if prefs else 25
    public = 2 * (sum(ratings) + 5 * prior) / (len(ratings) + 5)
    parts = [round(interest, 1), round(demand, 1), plan["quality"], round(public, 1)]
    public_fields = ("id", "title", "duration", "people", "mode", "pace", "costs",
                     "days", "districts", "stops", "minutes", "cost")
    result = {k: plan[k] for k in public_fields}
    if "submission" in plan:
        for key in ("submission", "photos", "intro", "author"):
            result[key] = plan[key]
    return dict(**result, **state, score=round(sum(parts), 1),
                count=len(ratings), average=round(sum(ratings)/len(ratings), 1) if ratings else None)


# 按省与城市注册下钻目标，未开通的城市沿用景点列表。
CITY_PAGES = {name: dict(province="福建省", city=name, path="/trips" if name == "福州市"
                         else "/trips?city=" + name) for name in CITY_FILES}


@trips.get("/cities")
def open_cities():
    initialize()
    with engine().connect() as db:
        query = select(cities.c.city).join(publication, cities.c.city == publication.c.city).where(
            cities.c.enabled == 1, publication.c.status == "approved").distinct()
        opened = set(db.scalars(query))
        return ok([page for name, page in CITY_PAGES.items() if name in opened])


@trips.get("")
def recommendations():
    args = request.args
    check_keys(args, ("city", "district", "scope", "duration", "budget", "mode", "pace", "people", "tag"))
    city = request_city()
    budget = args.get("budget", "")
    if budget and (not budget.isascii() or not budget.isdigit() or len(budget) > 6):
        abort(400, "预算应为非负整数")
    prefs = {k: args[k] for k in ("mode", "people", "pace") if args.get(k)}
    initialize()
    with engine().connect() as db:
        user = current_user(db, optional=True)
        uid = user["user_id"] if user else None
        weights = interest_weights(preferences(user), *snapshot(db, uid)) if user else interest_weights(
            ["自然风光", "历史古迹"], [])
        from .studio import community_plans
        public = available(db, city)
        sites = route_sites(db, city) if public else {}
        active = {**plans, **community_plans(db, public - plans.keys(), sites)}
        live = public & active.keys()
        states, ratings, prior = history(db, uid, live)
    vector = [weights[t] for t in TAGS]
    items = []
    for tid in live:
        plan = active[tid]
        if budget and plan["cost"] > int(budget):
            continue
        if args.get("duration") and plan["duration"] != args["duration"]:
            continue
        if args.get("tag") and args["tag"] not in [t for t, v in zip(TAGS, plan["vector"]) if v]:
            continue
        areas = plan["districts"]
        if args.get("district") and (args["district"] not in areas or
                                    (args.get("scope") == "local" and len(areas) > 1)):
            continue
        items.append(score(plan, vector, states.get(tid, {}), ratings[tid], prior, prefs))
    items.sort(key=lambda r: (-r["score"], r["id"]))
    ids = {sid for item in items for sid in item["stops"]}
    # 跨市游自选也能使用尚未被任何线路引用的新景点。
    if not set(args) - {"city"}:
        ids.update(s["id"] for s in sites.values() if s.get("community"))
    return ok(dict(city=city, items=items, tags=TAGS, total=len(live), can_manage=bool(user and trip_admin(user)),
                   sites={str(i): {k: v for k, v in sites[str(i)].items() if k != "tags"}
                          for i in ids}))


@trips.post("/<int:tid>/behavior")
def behavior(tid):
    obj = body()
    check_keys(obj, ("action", "stars"))
    action, stars = obj.get("action"), obj.get("stars")
    if action not in ("view", "fav", "unfav", "rate"):
        abort(400, "无效线路行为")
    if action == "rate":
        if type(stars) is not int or not 1 <= stars <= 5:
            abort(400, "评分须为 1 至 5 星")
    elif stars is not None:
        abort(400, "仅评分时允许填写星级")
    initialize()
    with engine().begin() as db:
        user = current_user(db, lock=True)
        if tid not in available(db, request_city()):
            abort(404, "线路未开放")
        db.execute(events.insert().values(user_id=user["user_id"], trip_id=tid, action=action,
                                         stars=stars, created_at=datetime.now()))
    return ok(dict(trip_id=tid, action=action))
