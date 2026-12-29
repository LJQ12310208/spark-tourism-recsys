"""地图批量查询，景点维表可短暂复用，用户反馈始终按当前令牌实时读取。"""
from collections import defaultdict
from threading import Lock
from time import monotonic

from flask import Blueprint, abort, current_app, request
from sqlalchemy import func, select

from spark_jobs.recommender import TAGS, recommend

from .database import spots
from .history import snapshot
from .http_utils import check_keys, current_user, number, ok
from .routes import as_spot, engine, preferences, prefer_photos, public_ranking

explore = Blueprint("explore", __name__)
PAGE_SIZE = 12


class Catalog:
    """缓存只属于一个 Flask 实例，不包含个人信息。"""

    def __init__(self):
        self.lock = Lock()
        self.expires = 0
        self.data = None

    def invalidate(self):
        with self.lock:
            self.expires = 0

    def read(self):
        with self.lock:
            if self.data is not None and monotonic() < self.expires:
                return self.data
            s = spots.c
            query = select(s.spot_id, s.spot_name, s.province, s.city, s.tags,
                           s.price, s.rating, s.img_url).where(s.tags.is_not(None), s.tags != "")
            with engine().connect() as db:
                total = db.scalar(select(func.count()).select_from(spots))
                index = {row["spot_id"]: as_spot(row) for row in db.execute(query).mappings()}
            self.data = total, index
            self.expires = monotonic() + (0 if current_app.testing else 60)
            return self.data


@explore.get("/api/explore")
def map_recommendations():
    check_keys(request.args, ("province", "tag", "max_price", "spot_id", "prefer_photos"))
    photos_first = prefer_photos()
    province = request.args.get("province", "").strip()
    tag = request.args.get("tag", "").strip()
    if tag and tag not in TAGS:
        abort(400, "未知兴趣标签")
    cap = number("max_price", None, 99999999.99, integer=False)
    sid = number("spot_id", None, 2147483647)
    with engine().connect() as db:
        user = current_user(db, optional=True)
        if user:
            prefs = preferences(user)
            views, feedback = snapshot(db, user["user_id"])
        else:
            prefs, views, feedback = ["自然风光", "历史古迹"], [], []

    def ranked(rows):
        return public_ranking(recommend(prefs, views, rows, limit=PAGE_SIZE, feedback=feedback,
                         prefer_photos=photos_first))

    total, index = current_app.extensions["spot_catalog"].read()
    if sid is not None:
        if sid not in index:
            abort(404, "该景点没有推荐标签")
        return ok(ranked([index[sid]]))

    states = {f["spot_id"]: f for f in feedback}

    def decorate(item):
        state = states.get(item["spot_id"], {})
        return dict(item, is_favorite=state.get("is_favorite", False),
                    user_rating=state.get("user_rating"))

    groups = defaultdict(list)
    for spot in index.values():
        if province and spot["province"] != province:
            continue
        if cap is not None and (spot["price"] is None or spot["price"] > cap):
            continue
        if tag and tag not in spot["tags"]:
            continue
        key = spot["city"] if province else spot["province"]
        groups[key or ""].append(spot)

    # 同一组权重和排序规则下，总榜前 12 必在各地区前 12 的并集中。
    regions, finalists = {}, []
    for name, group in groups.items():
        top = ranked(group)["items"]
        regions[name] = [decorate(row) for row in top]
        finalists.extend(index[row["spot_id"]] for row in top)
    result = ranked(finalists)
    result["items"] = [decorate(row) for row in result["items"]]
    return ok(dict(**result, regions=regions, total=total, tagged=len(index),
                   matched=sum(map(len, groups.values())), view_count=len(views),
                   fav_count=sum(f["is_favorite"] for f in feedback)))
