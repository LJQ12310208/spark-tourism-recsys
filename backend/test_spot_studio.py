import io
import json
import unittest

from PIL import Image

from .app import create_app


class SpotStudioTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(dict(MODE="mock", DEMO_URL="sqlite://", TESTING=True))
        self.addCleanup(self.app.extensions["db"].dispose)
        self.client = self.app.test_client()
        self.url = "/api/spot-submissions"
        self.spot = dict(spot_name="湖畔公园", province="福建省", city="福州市", address="湖滨路",
                         tags=["自然风光", "休闲度假"], price=0, intro="湖边散步")
        self.owner, self.admin, self.other = [self.login(n) for n in ("demo1", "demo_admin", "demo_review")]

    def login(self, name):
        res = self.client.post("/api/auth/login", json=dict(username=name, password="123456"))
        return {"Authorization": "Bearer " + res.json["data"]["token"]}

    def review(self, sid, headers, decision="approve", remark=""):
        return self.client.post(f"{self.url}/{sid}/review", headers=headers,
                                json=dict(decision=decision, remark=remark))

    def test_moderated_publication(self):
        self.app.testing = False  # 启用与实际服务相同的地图缓存
        get = self.client.get
        before = get("/api/explore").json["data"]["total"]
        photo = io.BytesIO()
        Image.new("RGB", (12, 8), "blue").save(photo, "PNG")
        photo.seek(0)
        res = self.client.post(self.url, headers=self.owner,
                               data=dict(spot=json.dumps(self.spot), photo=(photo, "cover.png")))
        self.assertEqual(res.status_code, 200, res.json)
        sid = res.json["data"]["id"]
        image = f"{self.url}/{sid}/photo"
        preview = f"{self.url}/{sid}/preview"
        self.assertEqual(get(image).status_code, 404)
        self.assertEqual(get(preview, headers=self.login("demo2")).status_code, 403)
        self.assertEqual(get(preview, headers=self.admin).status_code, 200)
        self.assertEqual(get("/api/spots?keyword=湖畔").json["data"]["total"], 0)
        self.assertEqual(get("/api/explore?province=福建").json["data"]["matched"], 0)
        self.assertEqual(self.client.post(self.url, headers=self.owner, json=self.spot).status_code, 409)
        self.assertEqual(self.review(sid, self.owner).status_code, 403)
        result = self.review(sid, self.admin)
        self.assertEqual(result.status_code, 200, result.json)
        public_id = result.json["data"]["spot_id"]
        self.assertEqual(self.review(sid, self.other).status_code, 409)
        self.assertEqual(get(image).mimetype, "image/jpeg")
        detail = get(f"/api/spots/{public_id}").json["data"]
        self.assertEqual((detail["img_url"], detail["price"], detail["tags"]), (image, 0, self.spot["tags"]))
        self.assertIsNone(detail["rating"])
        self.assertEqual(get("/api/spots?keyword=湖畔").json["data"]["total"], 1)
        result = get("/api/explore?province=福建").json["data"]
        self.assertEqual(result["total"], before + 1)
        self.assertEqual(result["regions"]["福州"][0]["spot_id"], public_id)
        rec = get("/api/recommend/1?province=福建&max_price=0", headers=self.owner).json["data"]
        self.assertEqual(rec["items"][0]["spot_id"], public_id)
        self.assertEqual(self.client.post(self.url, headers=self.owner, json=self.spot).status_code, 409)

    def test_admin_can_only_review_spots(self):
        for headers in (self.admin, self.other):
            self.assertTrue(self.client.get("/api/user/profile", headers=headers).json["data"]["spot_admin"])
            self.assertEqual(self.client.post(self.url, headers=headers, json=self.spot).status_code, 403)
            self.assertEqual(self.client.post(self.url, headers=headers,
                                              data=dict(spot=json.dumps(self.spot))).status_code, 403)
        self.assertFalse(self.client.get("/api/user/profile", headers=self.owner).json["data"]["spot_admin"])
        sid = self.client.post(self.url, headers=self.owner, json=self.spot).json["data"]["id"]
        queue = self.client.get(self.url+"?scope=pending", headers=self.other).json["data"]
        self.assertFalse(queue["items"][0]["mine"])
        self.assertEqual(self.review(sid, self.other).status_code, 200)
        self.assertEqual(self.client.get("/api/trips/studio", headers=self.other).json["data"]["admin"], False)

    def test_reject_and_resubmit(self):
        submit = lambda: self.client.post(self.url, headers=self.owner, json=dict(self.spot, price=None))
        sid = submit().json["data"]["id"]
        self.assertEqual(self.review(sid, self.admin, "reject", " ").status_code, 400)
        self.assertEqual(self.review(sid, self.admin, "reject", "请补充门牌").status_code, 200)
        self.assertEqual(self.review(sid, self.admin).status_code, 409)
        self.assertEqual(self.client.get("/api/spots?keyword=湖畔").json["data"]["total"], 0)
        mine = self.client.get(self.url, headers=self.owner).json["data"]["items"][0]
        self.assertEqual((mine["status"], mine["remark"]), ("rejected", "请补充门牌"))
        self.spot["address"] += "1号"
        again = submit().json["data"]["id"]
        self.assertNotEqual(sid, again)
        self.assertEqual(self.review(again, self.admin).status_code, 200)
        self.assertEqual(self.client.get("/api/spots?keyword=湖畔&max_price=0").json["data"]["total"], 0)

    def test_access_and_validation(self):
        for path in ("/spot-studio", "/spot-studio.js", "/spot-studio.css"):
            with self.client.get(path) as res:
                self.assertEqual(res.status_code, 200)
        self.assertEqual(self.client.post(self.url, json=self.spot).status_code, 401)
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.assertEqual(self.client.get(self.url+"?scope=pending", headers=self.owner).status_code, 403)
        for bad in [dict(status="approved"), dict(rating=5), dict(tags=["其他"]), dict(price=-1),
                    dict(tags=["城市观光"]*2), dict(province="其他"), dict(city=""), dict(price="2.999"),
                    dict(spot_name=" "), dict(intro=""), dict(price=True), dict(author_id=900001)]:
            res = self.client.post(self.url, headers=self.owner, json=dict(self.spot, **bad))
            self.assertEqual(res.status_code, 400, bad)
        res = self.client.post(self.url, headers=self.owner,
                               data=dict(spot=json.dumps(self.spot), photo=(io.BytesIO(b"not a photo"), "x.jpg")))
        self.assertEqual(res.status_code, 400)
        self.assertEqual(self.client.get(self.url, headers=self.owner).json["data"]["items"], [])
