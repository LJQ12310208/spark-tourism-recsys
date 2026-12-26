"""按用户读取行为快照。浏览、收藏和评分分别确定最后一次操作。"""
from flask import current_app, has_app_context
from sqlalchemy import case, func, or_, select

from spark_jobs.recommender import HISTORY_SIZE, valid_tags

from .database import events, spots

TAG_ALIASES = {"人文古迹": "历史古迹"}


def normalize_tags(tags):
    return [TAG_ALIASES.get(t, t) if isinstance(t, str) else t for t in tags]


def split_tags(value):
    tags = normalize_tags(t.strip() for t in (value or "").split(",") if t.strip())
    return list(dict.fromkeys(tags))


def snapshot(db, uid, spot_id=None):
    e = events.c
    # 收藏、取消收藏同属一个状态。先排除旧库无效评分，再按时间及主键选新值。
    channel = case((e.behavior_type == "unfav", "fav"), else_=e.behavior_type)
    row_no = func.row_number().over(
        partition_by=[e.spot_id, channel], order_by=[e.created_at.desc(), e.id.desc()]
    )
    latest = select(e.spot_id, e.behavior_type, e.rating, e.created_at, e.id,
                    row_no.label("rn")).where(
        e.user_id == uid, or_(e.behavior_type != "rate", e.rating.in_([1, 2, 3, 4, 5]))
    )
    if has_app_context() and current_app.config["BEHAVIOR_AFTER_ID"]:
        latest = latest.where(e.id > current_app.config["BEHAVIOR_AFTER_ID"])
    if spot_id is not None:
        latest = latest.where(e.spot_id == spot_id, e.behavior_type != "view")
    ranked = latest.subquery()
    r = ranked.c
    query = (select(r.spot_id, r.behavior_type, r.rating, spots.c.tags)
             .join_from(ranked, spots, r.spot_id == spots.c.spot_id)
             .where(r.rn == 1, r.behavior_type != "unfav")
             .order_by(r.created_at.desc(), r.id.desc()))
    views, feedback = [], {}
    for row in db.execute(query):
        item = {"spot_id": row.spot_id, "tags": split_tags(row.tags)}
        if row.behavior_type == "view":
            if len(views) < HISTORY_SIZE and valid_tags(item):
                views.append(item)
            continue
        state = feedback.setdefault(row.spot_id, {**item, "is_favorite": False, "user_rating": None})
        if row.behavior_type == "fav":
            state["is_favorite"] = True
        elif row.behavior_type == "rate":
            state["user_rating"] = int(row.rating)
    return views, list(feedback.values())


def spot_state(db, uid, spot_id):
    _, feedback = snapshot(db, uid, spot_id)
    if feedback:
        return {"is_favorite": feedback[0]["is_favorite"], "user_rating": feedback[0]["user_rating"]}
    return {"is_favorite": False, "user_rating": None}
