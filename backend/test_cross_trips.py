import unittest

from .app import create_app
from .trips import city_sites


class CrossTests(unittest.TestCase):
    def setUp(self):
        app = create_app(dict(MODE="mock", DEMO_URL="sqlite://", TESTING=True))
        self.addCleanup(app.extensions["db"].dispose)
        self.client = app.test_client()
        self.url = "/api/trips/cross"

        def login(name):
            res = self.client.post("/api/auth/login", json=dict(username=name, password="123456"))
            return {"Authorization": "Bearer " + res.json["data"]["token"]}
        self.author, self.admin = map(login, ["demo1", "demo_admin"])
        self.plan = dict(title="双城漫游", mode="rail", days=[
            dict(city=city, start="09:00", visits=[[int(sid), 60, 20 if i else 0]
                for i, sid in enumerate(list(city_sites[city])[:2])], cost=None)
            for city in ("福州市", "厦门市")])

    def save(self, action="save", **extra):
        return self.client.post(self.url, headers=self.author, json=dict(self.plan, action=action, **extra))

    def items(self, scope="public", user=None):
        return self.client.get(self.url+"?scope="+scope, headers=user).json["data"]["items"]

    def review(self, rid, decision, user=None):
        return self.client.post(f"{self.url}/{rid}/review", headers=user or self.admin,
                                json=dict(decision=decision, remark="核对站点"))

    def test_authority(self):
        self.assertEqual(self.client.post(self.url, json=self.plan).status_code, 401)
        self.assertEqual(self.client.get(self.url+"?scope=pending", headers=self.author).status_code, 403)
        self.assertEqual(self.save(status="approved").status_code, 400)
        rid = self.save().json["data"]["id"]
        self.assertEqual(self.items("mine", self.admin), [])
        self.assertEqual(self.items("pending", self.admin), [])
        self.assertEqual(self.review(rid, "approve").status_code, 409)
        self.assertEqual(self.save("publish").json["data"]["id"], rid)
        self.assertEqual(self.save("publish").json["data"]["id"], rid)
        self.assertEqual(len(self.items("pending", self.admin)), 1)
        self.assertEqual(self.items(), [])
        self.assertEqual(self.review(rid, "approve", self.author).status_code, 403)
        self.assertEqual(self.review(rid, "approve").status_code, 200)
        self.assertEqual(self.review(rid, "approve").status_code, 409)
        self.assertEqual(self.items()[0]["days"], self.plan["days"])
        self.assertIsNone(self.items()[0]["remark"])
        self.assertEqual(self.review(rid, "offline").status_code, 200)
        self.assertEqual(self.items(), [])
        self.assertEqual(self.review(rid, "restore").status_code, 200)
        self.client.put("/api/trips/city", headers=self.admin, json=dict(enabled=False))
        self.assertEqual(self.items(), [])
        self.assertEqual(self.save().status_code, 400)

    def test_reject_and_self_review(self):
        rid = self.save("publish").json["data"]["id"]
        self.assertEqual(self.review(rid, "reject").status_code, 200)
        self.assertEqual(self.items("mine", self.author)[0]["remark"], "核对站点")
        self.assertEqual(self.items(), [])
        self.author = self.admin
        rid = self.save("publish").json["data"]["id"]
        self.assertEqual(self.review(rid, "approve").status_code, 403)

    def test_validation(self):
        first, last = self.plan["days"]
        for changes in [dict(visits=[]), dict(city="厦门市"), dict(start="14:00"), dict(cost=-2),
                        dict(visits=[[0, 30, 0]]), dict(visits=first["visits"]*2)]:
            self.assertEqual(self.save(days=[dict(first, **changes), last]).status_code, 400)
        self.assertEqual(self.save(days=[first, first, last]).status_code, 400)
        self.assertEqual(self.save(days=[first, last, first]).status_code, 400)
        self.assertEqual(self.save(days=[first]).status_code, 400)
