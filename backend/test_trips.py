import json
import unittest

from .app import create_app
from .trips import CITY_FILES, cities, publication, plans


class TripTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(dict(MODE="mock", DEMO_URL="sqlite://", TESTING=True))
        self.db = self.app.extensions["db"]
        self.addCleanup(self.db.dispose)
        self.c = self.app.test_client()

    def login(self, name):
        token = self.c.post("/api/auth/login", json={"username": name, "password": "123456"}).json["data"]["token"]
        return {"Authorization": "Bearer " + token}

    def trips(self, headers=None, **filters):
        response = self.c.get("/api/trips", headers=headers, query_string=filters)
        self.assertEqual(response.status_code, 200)
        return response.json["data"]["items"]

    def test_catalog(self):
        data = self.c.get("/api/trips").json["data"]
        rows = data["items"]
        self.assertEqual(len(set(r["title"] for r in rows)), 30)
        self.assertEqual(len({d for r in rows for d in r["districts"]}), 13)
        self.assertEqual(len({tuple(r["stops"]) for r in rows}), 30)
        self.assertEqual(len(data["sites"]), 59)
        for r in rows:
            self.assertTrue(0 <= r["score"] <= 100)
            self.assertAlmostEqual(sum(plans[r["id"]]["vector"]), 1, places=4)
            self.assertEqual(len(r["stops"]), len(set(r["stops"])))
            self.assertEqual(sum(r["costs"]), r["cost"])
            self.assertEqual(r["count"], 0)
            for sid in r["stops"]:
                site = data["sites"][str(sid)]
                self.assertTrue(site["image"].startswith("https://"))
                self.assertIn(site["district"], r["districts"])
                x, y = site["point"]
                self.assertTrue(118 < x < 121 and 25 < y < 27)
        for path in ["/trips", "/trips.js", "/trips.css", "/fuzhou.json"]:
            with self.c.get(path) as res:
                self.assertEqual(res.status_code, 200)

    def test_constraints_and_preferences(self):
        local = self.trips(district="鼓楼区", scope="local")
        self.assertTrue(local)
        self.assertTrue(all(r["districts"] == ["鼓楼区"] for r in local))
        self.assertGreater(len(self.trips(district="鼓楼区")), len(local))
        self.assertEqual(self.trips(budget=0), [])
        self.assertTrue(any(r["cost"] == 20 for r in self.trips(budget=20)))
        self.assertEqual(self.trips(district="厦门市"), [])
        self.assertTrue(all(r["duration"] == "两日" for r in self.trips(duration="两日")))
        self.assertIn("亲子", self.trips(people="亲子")[0]["people"])
        self.assertEqual(self.c.get("/api/trips?budget=-1").status_code, 400)
        self.assertEqual(self.c.get("/api/trips?user_id=1").status_code, 400)

    def test_accounts(self):
        a, b = self.login("demo1"), self.login("demo2")
        self.assertNotEqual(self.trips(a)[0]["id"], self.trips(b)[0]["id"])
        path = "/api/trips/1/behavior"
        self.assertEqual(self.c.post(path, json={"action": "fav"}).status_code, 401)
        for stars in [1.5, True, 6, 0, None]:
            self.assertEqual(self.c.post(path, headers=a, json={"action": "rate", "stars": stars}).status_code, 400)
        for action, stars in [("view", None), ("fav", None), ("rate", 2), ("rate", 5)]:
            self.assertEqual(self.c.post(path, headers=a, json=dict(action=action, stars=stars)).status_code, 200)
        def first(headers):
            return next(r for r in self.trips(headers) if r["id"] == 1)
        mine = first(self.login("demo1"))
        self.assertTrue(mine["favorite"] and mine["last_view"])
        self.assertEqual((mine["count"], mine["average"], mine["stars"]), (1, 5, 5))
        other = first(b)
        self.assertFalse({"favorite", "last_view", "stars"} & other.keys())
        self.c.post(path, headers=a, json={"action": "unfav"})
        self.assertFalse(first(a)["favorite"])
        self.assertEqual(self.c.get("/api/explore", headers=a).json["data"]["view_count"], 0)

    def test_publication(self):
        with self.c.get("/fujian.json") as res:
            names = {f["properties"]["name"] for f in res.json["features"]}
        self.assertEqual(set(CITY_FILES), names)
        self.assertEqual(self.c.get("/api/trips/cities").json["data"],
                         [dict(province="福建省", city=name, path="/trips" if name == "福州市"
                               else "/trips?city=" + name) for name in CITY_FILES])
        with self.db.begin() as db:
            db.execute(publication.update().where(publication.c.trip_id == 1).values(status="pending"))
        self.assertEqual(len(self.trips()), 29)
        self.assertEqual(self.c.post("/api/trips/1/behavior", headers=self.login("demo1"),
                                     json={"action": "fav"}).status_code, 404)
        with self.db.begin() as db:
            db.execute(cities.update().values(enabled=0))
        self.assertEqual(self.trips(), [])
        self.assertEqual(self.c.get("/api/trips/cities").json["data"], [])
        self.assertEqual(self.c.post("/api/trips/submissions").status_code, 401)
        self.assertEqual(self.c.post("/api/trips/1/review").status_code, 401)

    def test_city_catalogs(self):
        seen = set()
        self.assertEqual(self.c.get("/api/trips?city=杭州市").status_code, 400)
        counts = dict(fuzhou=59, quanzhou=54, sanming=52, xiamen=55, putian=39,
                      zhangzhou=55, nanping=49, longyan=48, ningde=51)
        for name, slug in CITY_FILES.items():
            with self.c.get("/" + slug + ".json") as res:
                districts = {f["properties"]["name"] for f in res.json["features"]}
            data = self.c.get("/api/trips", query_string={"city": name}).json["data"]
            self.assertEqual(data["city"], name)
            self.assertEqual(len(data["sites"]), counts[slug], name)
            self.assertEqual(len(data["items"]), 30)
            self.assertEqual(len({tuple(r["stops"]) for r in data["items"]}), 30)
            self.assertEqual({s["district"] for s in data["sites"].values()}, districts)
            for r in data["items"]:
                self.assertNotIn(r["id"], seen)
                seen.add(r["id"])
                self.assertTrue(0 <= r["score"] <= 100)
                self.assertEqual(len(r["costs"]), 2 + len(r["days"]))
                self.assertEqual(len(set(r["stops"])), len(r["stops"]))
                self.assertTrue(all(str(s) in data["sites"] for s in r["stops"]))
            for area in districts:
                rows = self.trips(city=name, district=area)
                self.assertTrue(rows and all(area in r["districts"] for r in rows), area)

    def test_province_preview(self):
        for path in ("/trips/preview", "/preview.js", "/preview.css"):
            with self.c.get(path) as res:
                self.assertEqual(res.status_code, 200)
        for name in CITY_FILES:
            options = self.trips(city=name, duration="半日")
            self.assertTrue(options, name)
            self.assertTrue(all(len(r["days"]) == 1 and r["duration"] == "半日" for r in options))

    def test_separate_city_actions(self):
        owner, manager = self.login("demo1"), self.login("demo_admin")
        path = "/api/trips/1001/behavior"
        self.assertEqual(self.c.post(path, headers=owner, json={"action": "fav"},
                                     query_string={"city": "三明市"}).status_code, 404)
        self.assertEqual(self.c.post(path, headers=owner, json={"action": "fav"},
                                     query_string={"city": "泉州市"}).status_code, 200)
        self.assertTrue(any(r.get("favorite") for r in self.trips(owner, city="泉州市")))
        self.assertFalse(any(r.get("favorite") for r in self.trips(owner, city="三明市")))
        self.assertEqual(self.c.put("/api/trips/city?city=泉州市", headers=manager,
                                    json={"enabled": False}).status_code, 200)
        self.assertEqual(self.trips(city="泉州市"), [])
        self.assertEqual(len(self.trips(city="三明市")), 30)
        self.assertEqual(len(self.trips()), 30)
        self.assertEqual({r["city"] for r in self.c.get("/api/trips/cities").json["data"]},
                         set(CITY_FILES) - {"泉州市"})
