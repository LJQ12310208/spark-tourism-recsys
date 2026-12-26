"""公共大屏只读 ADS；个人雷达始终校验本人身份。"""
from datetime import datetime

from flask import Blueprint, current_app, request
from sqlalchemy import select, text

from spark_jobs.recommender import interest_weights

from .database import spots
from .history import snapshot
from .http_utils import current_user, number, ok, record, require_owner
from .routes import engine, preferences

dashboard = Blueprint("dashboard", __name__, url_prefix="/api/dashboard")
PROVINCES = (
    "北京市 天津市 河北省 山西省 内蒙古自治区 辽宁省 吉林省 黑龙江省 上海市 江苏省 浙江省 安徽省 "
    "福建省 江西省 山东省 河南省 湖北省 湖南省 广东省 广西壮族自治区 海南省 重庆市 四川省 贵州省 "
    "云南省 西藏自治区 陕西省 甘肃省 青海省 宁夏回族自治区 新疆维吾尔自治区 台湾省 香港特别行政区 澳门特别行政区"
).split()
FULL_NAMES = {p.removesuffix("省").removesuffix("市"): p for p in PROVINCES}
FULL_NAMES.update(dict(内蒙古="内蒙古自治区", 广西="广西壮族自治区", 西藏="西藏自治区",
                       宁夏="宁夏回族自治区", 新疆="新疆维吾尔自治区",
                       香港="香港特别行政区", 澳门="澳门特别行政区"))
BUCKETS = ["0-50", "50-100", "100-200", "200-500", "500+", "免费"]


def rows(db, sql, **params):
    return [record(r) for r in db.execute(text(sql), params).mappings()]


def mock_map():
    # 大屏独立的模拟坐标，不填入推荐验收所用的 12 条景点。
    places = [
        ("北京市", "北京", 116.4, 39.9), ("天津市", "天津", 117.2, 39.1),
        ("浙江省", "杭州", 120.2, 30.3), ("江苏省", "南京", 118.8, 32.1),
        ("四川省", "成都", 104.1, 30.7), ("广东省", "广州", 113.3, 23.1),
        ("上海市", "上海", 121.5, 31.2), ("山东省", "济南", 117.1, 36.7),
        ("湖南省", "长沙", 113.0, 28.2), ("湖北省", "武汉", 114.3, 30.6),
    ]
    stats, points = [], []
    for i, (province, city, lng, lat) in enumerate(places):
        stats.append(dict(province=province, spot_count=3, avg_rating=4.5, total_sales=300))
        for j in range(3):
            points.append(dict(spot_id=9000 + 3*i + j, spot_name=f"{city}模拟点{j+1}",
                               province=province, city=city, lng=lng + j/50, lat=lat + j/50,
                               rating=4.5, sales=100))
    return stats, points


@dashboard.before_request
def guard():
    if not current_app.config["PUBLIC_DASHBOARD"] and request.endpoint != "dashboard.radar":
        with engine().connect() as db:
            current_user(db)


@dashboard.get("/china-map")
def china_map():
    if current_app.config["MODE"] == "mock":
        stats, points = mock_map()
        total, updated = len(points), datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    else:
        with engine().connect() as db:
            stats = rows(db, "SELECT province, spot_count, avg_rating, total_sales FROM ads_province_stats")
            updated = db.scalar(text("SELECT MAX(updated_at) FROM ads_province_stats"))
            updated = updated.strftime("%Y-%m-%d %H:%M:%S") if updated else None
            valid = " FROM dim_scenic_spot WHERE lng IS NOT NULL AND lat IS NOT NULL"
            total = db.scalar(text("SELECT COUNT(*)" + valid))
            points = rows(db, "SELECT spot_id,spot_name,province,city,lng,lat,rating,sales" + valid +
                          " ORDER BY sales DESC,rating DESC,spot_id LIMIT 2000")
    by_name = {FULL_NAMES.get(r["province"], r["province"]): r for r in stats}
    provinces = [{"spot_count": 0, "avg_rating": None, "total_sales": 0,
                  **by_name.get(name, {}), "province": name} for name in PROVINCES]
    return ok(dict(provinces=provinces, points=points, point_total=total, updated_at=updated))


@dashboard.get("/city-top")
def city_top():
    limit = number("limit", 15, 500)
    if current_app.config["MODE"] == "mock":
        stats, points = mock_map()
        return ok([{**r, "city": points[i*3]["city"]} for i, r in enumerate(stats)][:limit])
    with engine().connect() as db:
        return ok(rows(db, "SELECT city,province,spot_count,avg_rating,total_sales "
                       "FROM ads_city_top ORDER BY rank_no LIMIT :n", n=limit))


@dashboard.get("/price-rating")
def price_rating():
    with engine().connect() as db:
        scatter = rows(db, "SELECT spot_id,spot_name,price,rating,level FROM dim_scenic_spot "
                       "WHERE price IS NOT NULL AND rating IS NOT NULL ORDER BY spot_id LIMIT 500")
        if current_app.config["MODE"] == "mock":
            stats = rows(db, """SELECT CASE WHEN price=0 THEN '免费' WHEN price<50 THEN '0-50'
                WHEN price<100 THEN '50-100' WHEN price<200 THEN '100-200'
                WHEN price<500 THEN '200-500' ELSE '500+' END AS price_range,
                COUNT(*) AS spot_count, ROUND(AVG(rating),2) AS avg_rating
                FROM dim_scenic_spot WHERE price IS NOT NULL GROUP BY price_range""")
        else:
            stats = rows(db, "SELECT price_range,spot_count,avg_rating FROM ads_price_rating")
    by_name = {r["price_range"]: r for r in stats}
    return ok({"scatter": scatter, "buckets": [
        by_name.get(k, dict(price_range=k, spot_count=0, avg_rating=None)) for k in BUCKETS]})


@dashboard.get("/wordcloud")
def wordcloud():
    limit = number("limit", 80, 1000)
    province = request.args.get("province", "").strip()
    if current_app.config["MODE"] == "mock":
        sample = [("浙江", "风景", 56), ("江苏", "展览", 42), ("浙江", "森林", 26)]
        return ok([dict(word=w, count=n) for p, w, n in sample if not province or
                   FULL_NAMES.get(province, province) == FULL_NAMES[p]][:limit])
    with engine().connect() as db:
        return ok(rows(db, """SELECT word,SUM(`count`) AS `count` FROM ads_word_cloud
            WHERE (:p='' OR province=:p) AND CHAR_LENGTH(word)>1
            GROUP BY word ORDER BY SUM(`count`) DESC,word LIMIT :n""", p=province, n=limit))


@dashboard.get("/sentiment")
def sentiment():
    if current_app.config["MODE"] == "mock":
        return ok(dict(positive=72.5, neutral=19.2, negative=8.3, unit="%"))
    with engine().connect() as db:
        stats = rows(db, "SELECT positive,neutral,negative FROM ads_sentiment ORDER BY updated_at DESC LIMIT 1")
        return ok({**(stats[0] if stats else dict(positive=None, neutral=None, negative=None)), "unit": "%"})


@dashboard.get("/user-radar/<int:user_id>")
def radar(user_id):
    with engine().connect() as db:
        user = current_user(db)
        require_owner(user, user_id)
        views, feedback = snapshot(db, user_id)
        weights = interest_weights(preferences(user), views, feedback)
        # 保留旧版大屏五个轴。前 3 轴映射 v3 标签，末 2 轴按有效互动景点的占比。
        ids = {r["spot_id"] for r in views + feedback}
        metrics = db.execute(select(spots.c.price, spots.c.sales)
                             .where(spots.c.spot_id.in_(ids))).all() if ids else []
    prices = [r.price for r in metrics if r.price is not None]
    sales = [r.sales for r in metrics if r.sales is not None]
    peak = max(2, max(weights.values()))
    values = {
        "自然风光": round(100 * weights["自然风光"] / peak),
        "人文古迹": round(100 * max(weights["历史古迹"], weights["博物展览"]) / peak),
        "亲子游乐": round(100 * weights["亲子游乐"] / peak),
        "性价比": round(100 * sum(p <= 50 for p in prices) / len(prices)) if prices else 0,
        "热度偏好": round(100 * sum(s >= 1000 for s in sales) / len(sales)) if sales else 0,
    }
    return ok({"user_id": user_id, "dimensions": [
        {"dimension": name, "value": value} for name, value in values.items()]})
