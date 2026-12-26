"""使用联调包的完整响应检查接口、数据持久化与权限。"""
import json
import unittest
from datetime import datetime

from sqlalchemy import func, select
from werkzeug.security import check_password_hash

from .app import create_app
from .database import events, spots, users
from .history import snapshot
from .sample_data import SAMPLES, load_spots


def sample(name):
    return json.loads((SAMPLES / (name + ".json")).read_text(encoding="utf-8"))


class ApiTests(unittest.TestCase):
    def make_app(self):
        return create_app(dict(MODE="mock", DEMO_URL="sqlite://", TESTING=True))

    def setUp(self):
        self.app = self.make_app()
        self.db = self.app.extensions["db"]
        self.addCleanup(self.db.dispose)
        self.client = self.app.test_client()
        self.headers = {}
        for uid in (1, 2):
            data = self.call("auth/login", "POST", dict(username=f"demo{uid}", password="123456"), uid=None)
            self.headers[uid] = {"Authorization": "Bearer " + data["token"]}

    def call(self, path, method="GET", obj=None, uid=1, status=200):
        response = self.client.open("/api/" + path, method=method, json=obj,
                                    headers=self.headers.get(uid, {}))
        self.assertEqual(response.status_code, status, (path, response.json))
        self.assertEqual(response.json["code"], status)
        if status != 200:
            self.assertIsNone(response.json["data"])
        else:
            self.assertEqual(response.json["msg"], "success")
        return response.json["data"]

    def act(self, action, sid=107, **kwargs):
        return self.call("behavior", "POST", dict(behavior_type=action, spot_id=sid, **kwargs))

    def test_recommend_examples(self):
        self.assertEqual(self.call("recommend/1"), sample("recommend_1")["data"])
        self.assertEqual(self.call("recommend/1?max_price=50"), sample("recommend_1_max50")["data"])
        steps = [(1.5, 1.5), (1.5, 2), (2.5, 3), (3.75, 4.25), (3, 3.5), (2, 2.5)]
        for i, action in enumerate(sample("actions_1")):
            state = self.call("behavior", "POST", action)
            data = self.call("recommend/1")
            weights = data["weights"]
            self.assertEqual((weights["历史古迹"], weights["博物展览"]), steps[i])
            self.assertEqual(self.call("recommend/2", uid=2), sample("recommend_2")["data"])
            self.assertEqual(self.call("recommend/1?max_price=0")["weights"], weights)
            if i == 1:
                self.assertEqual(data, sample("recommend_1_after")["data"])
            if i == 3:
                self.assertEqual(data, sample("recommend_1_feedback")["data"])
                self.assertTrue(state["is_favorite"])
            if i == 5:
                self.assertFalse(state["is_favorite"])
                self.assertEqual(state["user_rating"], 2)
        detail = self.call("spots/107")
        self.assertEqual((detail["rating"], detail["user_rating"]), (4.7, 2))
        self.assertIsNone(self.call("spots/107", uid=2)["user_rating"])

    def test_repeat_and_update(self):
        self.assertNotIn("user_rating", self.call("spots/107", uid=None))
        self.assertFalse(self.call("spots/107")["is_favorite"])
        with self.db.connect() as db:
            self.assertEqual(db.scalar(select(func.count()).select_from(events)), 0)
        for _ in range(2):
            self.act("view")
            self.act("fav")
            self.act("rate", rating=5)
            self.assertEqual(self.call("user/profile")["weights"]["历史古迹"], 3.75)
        profile = self.call("user/profile", "PUT", dict(prefer_tags=["历史古迹", "城市观光"]))
        self.assertEqual(profile["weights"]["历史古迹"], 4.75)
        self.assertTrue(self.call("spots/107")["is_favorite"])
        self.assertEqual(self.call("recommend/1")["weights"], profile["weights"])

    def test_register_and_login(self):
        obj = dict(username="travel", password="travel123", prefer_tags=["亲子游乐", "城市观光"])
        for tags in ([], ["自然风光"], ["城市观光"]*2, ["美食", "自然风光"], [[], "自然风光"]):
            self.call("auth/register", "POST", dict(obj, prefer_tags=tags), None, 400)
        new = self.call("auth/register", "POST", obj, None)
        self.assertIn("token", new)
        self.call("auth/register", "POST", obj, None, 400)
        self.call("auth/login", "POST", dict(username="travel", password="badpass"), None, 401)
        with self.db.connect() as db:
            hashed = db.scalar(select(users.c.password_hash).where(users.c.user_id == new["user_id"]))
            self.assertTrue(check_password_hash(hashed, obj["password"]))

    def test_auth(self):
        for path in ("recommend/1", "user/profile", "dashboard/user-radar/1"):
            self.call(path, uid=None, status=401)
        self.call("behavior", "POST", {}, None, 401)
        for path in ("recommend/2", "dashboard/user-radar/2"):
            self.call(path, status=403)
        self.call("user/profile", "PUT", {"user_id": 2}, status=403)
        self.call("user/profile?user_id=2", status=403)
        self.call("behavior", "POST", {"user_id": 2}, status=403)
        self.headers[1] = {"Authorization": "Bearer invalid"}
        self.call("user/profile", status=401)

    def test_invalid(self):
        for value in (False, True, 0, 6, "5", 2.5, 5.0, None):
            self.call("behavior", "POST", dict(behavior_type="rate", spot_id=107, rating=value), status=400)
        for extra in (dict(rating=4), dict(weights={}), dict(spot_id=True),
                      dict(tags=[]), dict(behavior_type="like"), dict(created_at="2020-01-01")):
            payload = {"behavior_type": "fav", "spot_id": 107, **extra}
            self.call("behavior", "POST", payload, status=400)
        self.call("behavior", "POST", dict(behavior_type="view", spot_id=999), status=404)
        self.call("spots/999", status=404)
        self.call("spots/abc", status=400)
        self.call("recommend/-1", status=400)
        for q in ("limit=0", "limit=51", "limit=2.5", "max_price=nan", "max_price=-1"):
            self.call("recommend/1?" + q, status=400)
        self.call("spots?size=101", status=400)
        self.call("spots?page=0", status=400)

    def test_filters(self):
        free = self.call("recommend/1?max_price=0")
        self.assertEqual({s["spot_id"] for s in free["items"]}, {103, 108})
        self.assertEqual(self.call("recommend/1?city=未知")["items"], [])
        self.assertEqual(len(self.call("recommend/1?limit=50")["items"]), 12)
        self.assertEqual(len(self.call("recommend/1?max_price=200&limit=50")["items"]), 11)
        self.assertEqual(len(self.call("recommend/1?province=江苏&city=南京&limit=2")["items"]), 2)
        page = self.call("spots?page=2&size=1&province=浙江&city=杭州&max_price=50&min_rating=4")
        self.assertEqual((page["total"], page["items"][0]["spot_id"]), (4, 103))
        self.assertEqual(self.call("spots?keyword=青瓷")["total"], 1)

    def test_window_and_ties(self):
        with self.db.begin() as db:
            db.execute(spots.insert(), load_spots("window_spots.csv"))
            db.execute(spots.insert().values(spot_id=217, spot_name="未分类", tags="其他"))
        self.act("fav", 201)
        for sid in range(201, 218):
            self.act("view", sid)
        with self.db.begin() as db:
            db.execute(events.update().values(created_at=datetime(2025, 1, 1)))
            views, feedback = snapshot(db, 1)
            self.assertEqual([r["spot_id"] for r in views], list(range(216, 201, -1)))
            self.assertEqual(feedback[0]["spot_id"], 201)
        self.assertEqual(self.call("user/profile")["weights"]["博物展览"], 3)
        self.act("view", 201)
        with self.db.connect() as db:
            views, _ = snapshot(db, 1)
            self.assertEqual([r["spot_id"] for r in views], [201] + list(range(216, 202, -1)))

    def test_legacy_simulated_rows(self):
        with self.db.begin() as db:
            for action in ("view", "fav", "rate"):
                result = db.execute(events.insert().values(
                    user_id=1, spot_id=107, behavior_type=action,
                    rating=5 if action == "rate" else None, created_at=datetime(2020, 1, 1)))
        self.app.config["BEHAVIOR_AFTER_ID"] = result.inserted_primary_key[0]
        self.assertEqual(self.call("recommend/1"), sample("recommend_1")["data"])
        self.assertFalse(self.call("spots/107")["is_favorite"])
        self.act("view")
        self.assertEqual(self.call("user/profile")["weights"]["历史古迹"], 1.5)

    def test_dashboard(self):
        self.assertEqual(self.call("health")["status"], "up")
        geo = self.call("dashboard/china-map")
        self.assertEqual(len(geo["provinces"]), 34)
        if self.app.config["MODE"] == "mock":
            self.assertGreaterEqual(len(geo["points"]), 30)
        self.assertEqual(len(self.call("dashboard/price-rating")["buckets"]), 6)
        self.assertEqual(len(self.call("dashboard/city-top?limit=1")), 1)
        self.assertEqual(len(self.call("dashboard/wordcloud?province=浙江&limit=1")), 1)
        self.assertEqual(self.call("dashboard/sentiment")["unit"], "%")
        self.assertEqual(len(self.call("dashboard/user-radar/1")["dimensions"]), 5)
