"""福州精选线路。路线编号独立于景点编号，行为仅作用于线路。"""
import json
import math
from datetime import datetime
from pathlib import Path
from threading import Lock

from flask import Blueprint, abort, current_app, request
from sqlalchemy import Column, DateTime, Integer, MetaData, String, Table, select

from spark_jobs.recommender import TAGS, interest_weights
from .history import snapshot
from .http_utils import body, check_keys, current_user, ok
from .routes import engine, preferences

trips = Blueprint("trips", __name__, url_prefix="/api/trips")
data = json.loads(Path(__file__).with_name("fuzhou.json").read_text(encoding="utf8"))
sites = data["sites"]
catalog = {r["id"]: r for r in data["routes"]}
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
        schema.create_all(engine())
        with engine().begin() as db:
            if not db.scalar(select(cities.c.city).where(cities.c.city == "福州市")):
                db.execute(cities.insert().values(city="福州市", enabled=1))
            known = set(db.scalars(select(publication.c.trip_id)))
            for tid in catalog.keys() - known:
                db.execute(publication.insert().values(trip_id=tid, city="福州市", status="approved"))
        current_app.extensions["trips_ready"] = True


def available(db):
    return set(db.scalars(select(publication.c.trip_id).join(
        cities, publication.c.city == cities.c.city).where(
        cities.c.enabled == 1, publication.c.city == "福州市", publication.c.status == "approved")))


def describe(route):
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
                vector=[round(v / sum(minutes), 5) for v in minutes],
                quality=round(max(0, 15 - 6 * gaps / total - penalty), 1))


plans = {tid: describe(r) for tid, r in catalog.items()}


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
    sim = sum(x*y for x, y in zip(weights, vector)) / (math.hypot(*weights) * math.hypot(*vector))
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
CITY_PAGES = {"福州市": {"province": "福建省", "city": "福州市", "path": "/trips"}}


@trips.get("/cities")
def open_cities():
    initialize()
    with engine().connect() as db:
        query = select(cities.c.city).join(publication, cities.c.city == publication.c.city).where(
            cities.c.enabled == 1, publication.c.status == "approved").distinct()
        return ok([CITY_PAGES[name] for name in db.scalars(query) if name in CITY_PAGES])


@trips.get("")
def recommendations():
    args = request.args
    check_keys(args, ("district", "scope", "duration", "budget", "mode", "pace", "people", "tag"))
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
        from .studio import admin, community_plans
        public = available(db)
        active = {**plans, **community_plans(db, public - plans.keys())}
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
    return ok(dict(items=items, tags=TAGS, total=len(live), can_manage=bool(user and admin(user)),
                   sites={str(i): {k: v for k, v in sites[str(i)].items() if k != "tags"}
                          for i in {s for p in items for s in p["stops"]}}))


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
        if tid not in available(db):
            abort(404, "线路未开放")
        db.execute(events.insert().values(user_id=user["user_id"], trip_id=tid, action=action,
                                         stars=stars, created_at=datetime.now()))
    return ok(dict(trip_id=tid, action=action))
