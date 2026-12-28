"""独立演示库验证投稿、身份隔离、版本与图片公开范围。"""
import io
import json
import unittest

from PIL import Image

from .app import create_app
from .trips import sites


class StudioTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app(dict(MODE="mock", DEMO_URL="sqlite://", TESTING=True))
        self.addCleanup(self.app.extensions["db"].dispose)
        self.client = self.app.test_client()

        def login(name):
            res = self.client.post("/api/auth/login", json=dict(username=name, password="123456"))
            return {"Authorization": "Bearer " + res.json["data"]["token"]}

        self.owner, self.other, self.manager = map(login, ["demo1", "demo2", "demo_admin"])
        a, b = list(sites)[:2]
        self.route = dict(title="榕城散步", intro="沿路休息", duration="半日", people=["朋友"],
                          pace="轻松", mode="步行", costs=[10, 20, 30],
                          days=[["09:00", [[int(a), 60, 0], [int(b), 45, 25]]]])
        buf = io.BytesIO()
        Image.new("RGB", (120, 80), "green").save(buf, format="PNG")
        self.image = buf.getvalue()

    def submit(self, files=(), user=None, **extra):
        response = self.client.post("/api/trips/submissions", headers=user or self.owner,
                                data=dict(route=json.dumps(self.route), **extra,
                                          photos=[(io.BytesIO(f), "test.png") for f in files]),
                                content_type="multipart/form-data")
        response.request.input_stream.close()
        return response

    def state(self, user):
        return self.client.get("/api/trips/studio", headers=user).json["data"]

    def review(self, entry, decision, remark="", user=None):
        return self.client.post(f"/api/trips/{entry['id']}/review", headers=user or self.manager,
                                json=dict(decision=decision, submission=entry["submission"], remark=remark))

    def feed(self):
        return self.client.get("/api/trips").json["data"]["items"]

    def test_privacy_and_publish(self):
        result = self.submit([self.image]).json["data"]
        mine = self.state(self.owner)
        self.assertFalse(mine["admin"])
        self.assertNotIn("submissions", mine)
        self.assertEqual(self.state(self.other)["mine"], [])
        self.assertEqual(len(self.feed()), 30)
        self.assertEqual(len(self.state(self.manager)["submissions"]), 1)
        url = "/api/trips/photos/" + str(mine["mine"][0]["photos"][0])
        self.assertEqual(self.client.get(url).status_code, 404)
        for head, code in [(self.owner, 200), (self.other, 403), (self.manager, 200), ({}, 401)]:
            self.assertEqual(self.client.get(url + "/preview", headers=head).status_code, code)
        self.assertEqual(self.review(result, "approve", user=self.other).status_code, 403)
        self.assertEqual(self.review(result, "approve").status_code, 200)
        self.assertEqual(self.review(result, "approve").status_code, 409)
        entry = next(r for r in self.feed() if r["id"] == result["id"])
        self.assertEqual((entry["title"], entry["cost"], entry["author"]), ("榕城散步", 60, "demo1"))
        self.assertEqual(self.client.get(url).mimetype, "image/jpeg")
        self.assertEqual(self.review(result, "offline", "待核验").status_code, 200)
        self.assertEqual(len(self.feed()), 30)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.review(result, "restore").status_code, 200)
        self.assertEqual(len(self.feed()), 31)

    def test_revision_and_rejection(self):
        original = self.submit([self.image]).json["data"]
        self.review(original, "approve")
        self.route["title"] = "修订后的线路"
        source = str(original["submission"])
        self.assertEqual(self.submit(source=source, user=self.other).status_code, 403)
        keep = json.dumps(self.state(self.owner)["mine"][0]["photos"])
        revision = self.submit(source=source, keep=keep).json["data"]
        self.assertEqual(self.submit(source=source).status_code, 409)
        self.assertEqual(self.review(revision, "reject").status_code, 400)
        self.review(revision, "reject", "核对时间")
        self.assertEqual(self.state(self.owner)["mine"][0]["remark"], "核对时间")
        self.assertIn("榕城散步", [r["title"] for r in self.feed()])
        new = self.submit(source=str(revision["submission"])).json["data"]
        self.review(new, "approve")
        self.assertEqual(len(self.feed()), 31)
        self.assertIn("修订后的线路", [r["title"] for r in self.feed()])
        self.assertEqual(self.client.get("/api/trips/photos/" + str(json.loads(keep)[0])).status_code, 404)

    def test_draft_and_invalid_inputs(self):
        self.assertEqual(self.submit([b"not an image"]).status_code, 400)
        self.assertEqual(self.submit([self.image]*5).status_code, 400)
        self.assertEqual(self.submit([b"x"*(5*1024*1024+1)]).status_code, 413)
        self.assertEqual(self.submit(status="approved").status_code, 400)
        self.assertEqual(self.submit(keep="[1]").status_code, 400)
        draft = self.submit([self.image], status="draft").json["data"]
        self.assertEqual(self.state(self.manager)["submissions"], [])
        self.assertEqual(self.review(draft, "approve").status_code, 409)
        self.assertEqual(self.submit(source=str(draft["submission"])).status_code, 200)
        self.assertEqual(len(self.state(self.owner)["mine"]), 1)
        self.route["days"][0][1][1][0] = self.route["days"][0][1][0][0]
        self.assertEqual(self.submit().status_code, 400)

    def test_authority(self):
        self.assertEqual(self.client.get("/api/trips/studio").status_code, 401)
        item = self.submit(user=self.manager).json["data"]
        self.assertEqual(self.review(item, "approve").status_code, 403)
        for head, code in [(self.owner, 403), (self.manager, 200)]:
            res = self.client.put("/api/trips/city", headers=head, json=dict(enabled=False))
            self.assertEqual(res.status_code, code)
        self.assertEqual(self.feed(), [])
        self.assertEqual(self.client.get("/api/trips/cities").json["data"], [])
        self.client.put("/api/trips/city", headers=self.manager, json=dict(enabled=True))
        self.assertEqual(len(self.feed()), 30)
