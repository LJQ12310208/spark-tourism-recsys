import csv
import json
import unittest
from pathlib import Path

if __package__:
    from .recommender import TAGS, interest_weights, recommend
else:
    from recommender import TAGS, interest_weights, recommend

SAMPLES = Path(__file__).parent / "samples"


def load_json(name):
    return json.loads((SAMPLES / name).read_text(encoding="utf-8"))


def load_spots(filename="spots.csv"):
    with (SAMPLES / filename).open(encoding="utf-8-sig", newline="") as file:
        spots = {}
        for row in csv.DictReader(file):
            row["spot_id"] = int(row["spot_id"])
            row["tags"] = row["tags"].split(",")
            for key in ("price", "rating"):
                row[key] = float(row[key]) if row[key] else None
            spots[row["spot_id"]] = row
    return spots


class RecommendationTests(unittest.TestCase):
    def setUp(self):
        self.spots = load_spots()
        self.a, self.b = [p["prefer_tags"] for p in load_json("profiles.json")]
        self.history = [self.spots[r["spot_id"]] for r in reversed(load_json("views_1.json"))]

    def filtered(self, cap):
        return [s for s in self.spots.values() if s["price"] is not None and s["price"] <= cap]

    def test_initial(self):
        self.assertEqual(list(interest_weights(self.a, []).values()), [2, 1, 1, 1, 2, 1])
        for bad in ([TAGS[0]], [TAGS[0]] * 2, ["无效", TAGS[1]], TAGS[:4]):
            with self.assertRaises(ValueError):
                interest_weights(bad, [])

    def test_clicks(self):
        for views, expected in [([], (12, 58)), (self.history[1:], (8, 78)), (self.history, (5, 98))]:
            result = recommend(self.a, views, self.spots.values(), limit=12)
            target = next(s for s in result["items"] if s["spot_id"] == 109)
            self.assertEqual((target["rank_no"], target["pred_score"]), expected)
        self.assertEqual(list(result["weights"].values()), [2, 1.5, 2, 1.5, 2, 1])

    def test_distinct_recent_views(self):
        rows = [dict(spot_id=i, tags=[TAGS[0]]) for i in range(15)]
        views = [rows[0]] * 4 + rows + [self.spots[109]]
        self.assertEqual(list(interest_weights(self.a, views).values()), [17, 1, 1, 1, 2, 1])
        moved = [self.spots[109]] + views
        self.assertEqual(list(interest_weights(self.a, moved).values()), [16, 1, 2, 1, 2, 1])

    def test_explicit_feedback_outside_recent_views(self):
        rows = [dict(spot_id=i, tags=[TAGS[0]]) for i in range(15)]
        old = dict(self.spots[109], is_favorite=True, user_rating=4)
        weights = interest_weights(self.a, rows + [old], [old])
        self.assertEqual(weights["博物展览"], 5)
        self.assertEqual(weights["自然风光"], 17)

    def test_window_fixture(self):
        spots = load_spots("window_spots.csv")
        views = list(reversed(list(spots.values())))
        favorite = dict(spots[201], is_favorite=True, user_rating=None)
        self.assertEqual(list(interest_weights(self.a, views, [favorite]).values()), [16, 2, 3, 1, 2, 1])
        views.insert(0, spots[201])
        self.assertEqual(list(interest_weights(self.a, views, [favorite]).values()), [16, 1, 4, 1, 2, 1])

    def test_rating_contribution(self):
        for stars in range(1, 6):
            row = dict(self.spots[109], is_favorite=False, user_rating=stars)
            self.assertEqual(interest_weights(self.a, [], [row])["博物展览"], 1 + stars * 0.5)

    def test_invalid_feedback(self):
        row = load_json("feedback_1.json")[0]
        for value in (0, 6, 2.5, True, "5"):
            with self.assertRaises(ValueError):
                interest_weights(self.a, [], [dict(row, user_rating=value)])
        for invalid in ([dict(row, is_favorite="false")], [row, row]):
            with self.assertRaises(ValueError):
                interest_weights(self.a, [], invalid)

    def test_feedback_changes(self):
        # 用联调请求模拟后端合并当前状态，按每次操作逐项核对。
        actions = load_json("actions_1.json")
        self.assertEqual(actions[:2], load_json("views_1.json"))
        row = dict(spot_id=107, tags=self.spots[107]["tags"], is_favorite=False, user_rating=None)
        expected = [(2.5, 3), (3.75, 4.25), (3, 3.5), (2, 2.5)]
        self.assertEqual(len(actions[2:]), len(expected))
        for action, pair in zip(actions[2:], expected):
            self.assertEqual(action["spot_id"], row["spot_id"])
            if action["behavior_type"] == "rate":
                row["user_rating"] = action["rating"]
            else:
                row["is_favorite"] = action["behavior_type"] == "fav"
            for _ in range(2):
                weights = interest_weights(self.a, self.history, [row])
                self.assertEqual((weights["历史古迹"], weights["博物展览"]), pair)
            if row["user_rating"] == 5:
                self.assertEqual([row], load_json("feedback_1.json"))
        self.assertEqual(interest_weights(self.b, [])["博物展览"], 2)

    def test_filter(self):
        result = recommend(self.a, self.history, self.filtered(50))
        by_id = {s["spot_id"]: s["pred_score"] for s in result["items"]}
        self.assertNotIn(111, by_id)
        self.assertEqual(by_id[109], 98)
        self.assertEqual(by_id[101], 98.4)
        self.assertEqual([s["spot_id"] for s in self.filtered(0)], [103, 108])
        self.assertEqual(recommend(self.a, [], [])["items"], [])

    def test_price_does_not_affect_score(self):
        rows = list(self.spots.values())
        changed = [dict(row, price=9999) for row in rows]
        def scores(spots):
            return [(s["spot_id"], s["pred_score"]) for s in recommend(self.a, [], spots, 12)["items"]]
        self.assertEqual(scores(rows), scores(changed))

    def test_responses(self):
        for name, user, views, rows in [
            ("1", self.a, [], self.spots.values()),
            ("2", self.b, [], self.spots.values()),
            ("1_after", self.a, self.history, self.spots.values()),
            ("1_max50", self.a, [], self.filtered(50)),
        ]:
            expected = load_json(f"recommend_{name}.json")["data"]
            self.assertEqual(recommend(user, views, rows), expected)

    def test_feedback_response(self):
        result = recommend(self.a, self.history, self.spots.values(), feedback=load_json("feedback_1.json"))
        self.assertEqual(result, load_json("recommend_1_feedback.json")["data"])
        self.assertEqual(result["items"][0]["spot_id"], 109)
        self.assertEqual(result["items"][0]["pred_score"], 98)
