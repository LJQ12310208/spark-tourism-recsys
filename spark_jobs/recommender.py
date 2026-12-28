"""后端传入当前用户的浏览、有效收藏和最新评分，以及筛选后的候选景点。"""

import re

TAGS = ("自然风光", "历史古迹", "博物展览", "亲子游乐", "休闲度假", "城市观光")
HISTORY_SIZE = 15
FAVORITE_BONUS = 2
FEEDBACK_LIMIT = 6
MIN_WEIGHT = 0.5


def valid_tags(spot):
    tags = list(dict.fromkeys(t for t in spot["tags"] if t in TAGS))
    return tags if 1 <= len(tags) <= 2 else []


def feedback_weights(feedback):
    scores = dict.fromkeys(TAGS, 0.0)
    total = 0
    low_rated = set()
    feedback_ids = set()
    for spot in feedback:
        if spot["spot_id"] in feedback_ids:
            raise ValueError("请按景点合并收藏状态和最新评分")
        feedback_ids.add(spot["spot_id"])
        favorite = spot["is_favorite"]
        stars = spot["user_rating"]
        if type(favorite) is not bool:
            raise ValueError("is_favorite 应为布尔值")
        if stars is not None and (type(stars) is not int or not 1 <= stars <= 5):
            raise ValueError("个人评分必须为 1～5 的整数或 None")
        tags = valid_tags(spot)
        if not tags:
            continue
        points = 0 if stars is None else stars - 3
        # 低分优先于同一景点的收藏和浏览，不改变数据库中的收藏状态。
        if points < 0:
            low_rated.add(spot["spot_id"])
        elif favorite:
            points += FAVORITE_BONUS
        total += abs(points)
        for tag in tags:
            scores[tag] += points / len(tags)

    # 按绝对值合计，避免正负反馈相互抵消后绕过上限。
    scale = FEEDBACK_LIMIT / total if total > FEEDBACK_LIMIT else 1
    return {tag: value * scale for tag, value in scores.items()}, low_rated


def interest_weights(prefer_tags, recent_views, feedback=()):
    selected = set(prefer_tags)
    if not (2 <= len(selected) <= 3 and len(selected) == len(prefer_tags)
            and selected.issubset(TAGS)):
        raise ValueError("请选择 2～3 个不同的标准兴趣标签")
    history, low_rated = feedback_weights(feedback)
    weights = {tag: 2 if tag in selected else 1 for tag in TAGS}
    seen = set()
    # 低分景点仍占浏览名额，避免把第 16 个景点补入。
    for spot in recent_views:
        tags = valid_tags(spot)
        if not tags or spot["spot_id"] in seen:
            continue
        seen.add(spot["spot_id"])
        if spot["spot_id"] not in low_rated:
            for tag in tags:
                weights[tag] += 1 / len(tags)
        if len(seen) == HISTORY_SIZE:
            break
    return {tag: round(max(MIN_WEIGHT, weights[tag] + history[tag]), 4) for tag in TAGS}


_SUFFIX = re.compile(r"(?<=..)(国家级风景名胜区|风景名胜区|风景旅游区|旅游风景区|旅游景区|旅游区|风景区|景区)$")


def destination_key(spot):
    """仅用于推荐展示。同名异地、线路、子景点和普通公园保留各自编号。"""
    province, city = spot.get("province"), spot.get("city")
    name = spot.get("spot_name")
    if not (province and city and name):
        return spot["spot_id"]
    name = _SUFFIX.sub("", name.strip())
    if province in ("福建省", "福建") and city in ("南平市", "南平"):
        name = {"武夷山国家公园": "武夷山", "武夷山公园": "武夷山",
                "武夷山自遊小镇": "武夷山自游小镇",
                "福建武夷山国家级自然保护区": "武夷山国家级自然保护区"}.get(name, name)
    return province, city, name


def select_destinations(items, limit, prefer_photos):
    def by_score(s):
        return (-s["pred_score"], s["rating"] is None, -(s["rating"] or 0), s["spot_id"])

    # 先选出不重复的目的地，再按原分数展示。照片不会增加兴趣分或口碑分。
    items.sort(key=by_score)
    if prefer_photos:
        items.sort(key=lambda s: not s.get("img_url"))
    selected, seen = [], set()
    for item in items:
        key = destination_key(item)
        if key in seen:
            continue
        seen.add(key)
        selected.append(item)
        if len(selected) == limit:
            break
    if prefer_photos:
        selected.sort(key=by_score)
    for rank, item in enumerate(selected, 1):
        item["rank_no"] = rank
    return selected


def recommend(prefer_tags, recent_views, spots, limit=10, *, feedback=(), prefer_photos=False):
    if not 1 <= limit <= 50:
        raise ValueError("limit 应在 1～50 之间")
    weights = interest_weights(prefer_tags, recent_views, feedback)
    # 所有类别都被降权时，避免把低权重重新放大成满分。
    peak = max(2, max(weights.values()))
    items = []
    for spot in spots:
        tags = valid_tags(spot)
        if not tags:
            continue
        average = sum(weights[tag] for tag in tags) / len(tags)
        interest = round(80 * average / peak, 1)
        rating = round(4 * (spot["rating"] or 0), 1)
        reason = "、".join(f"{tag}权重 {weights[tag]:g}" for tag in tags)
        items.append({
            **spot,
            "tags": tags,
            "pred_score": round(interest + rating, 1),
            "score_detail": {"interest": interest, "rating": rating},
            "rec_reason": f"{reason}｜兴趣 {interest:g} 分，口碑 {rating:g} 分",
        })
    return {"weights": weights, "items": select_destinations(items, limit, prefer_photos)}
