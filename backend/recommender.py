"""后端传入当前用户的浏览、有效收藏和最新评分，以及筛选后的候选景点。"""

TAGS = ("自然风光", "历史古迹", "博物展览", "亲子游乐", "休闲度假", "城市观光")
HISTORY_SIZE = 15
FAVORITE_BONUS = 2
RATING_FACTOR = 0.5


def valid_tags(spot):
    tags = list(dict.fromkeys(t for t in spot["tags"] if t in TAGS))
    return tags if 1 <= len(tags) <= 2 else []


def interest_weights(prefer_tags, recent_views, feedback=()):
    selected = set(prefer_tags)
    if not (2 <= len(selected) <= 3 and len(selected) == len(prefer_tags)
            and selected.issubset(TAGS)):
        raise ValueError("请选择 2～3 个不同的标准兴趣标签")
    weights = {tag: 2 if tag in selected else 1 for tag in TAGS}
    seen = set()
    # 仅遍历当前用户的有效详情浏览，最近的排在前面。
    for spot in recent_views:
        tags = valid_tags(spot)
        if not tags or spot["spot_id"] in seen:
            continue
        seen.add(spot["spot_id"])
        for tag in tags:
            weights[tag] += 1 / len(tags)
        if len(seen) == HISTORY_SIZE:
            break

    # 每个景点只接收一条当前状态。收藏与个人评分独立于最近浏览。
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
        bonus = (FAVORITE_BONUS if favorite else 0) + (stars or 0) * RATING_FACTOR
        tags = valid_tags(spot)
        for tag in tags:
            weights[tag] += bonus / len(tags)
    return weights


def recommend(prefer_tags, recent_views, spots, limit=10, *, feedback=()):
    if not 1 <= limit <= 50:
        raise ValueError("limit 应在 1～50 之间")
    weights = interest_weights(prefer_tags, recent_views, feedback)
    peak = max(weights.values())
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
    items.sort(key=lambda s: (-s["pred_score"], s["rating"] is None,
                              -(s["rating"] or 0), s["spot_id"]))
    items = items[:limit]
    for rank, item in enumerate(items, 1):
        item["rank_no"] = rank
    return {"weights": weights, "items": items}
