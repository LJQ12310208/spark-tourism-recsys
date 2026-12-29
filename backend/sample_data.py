"""只为本地 SQLite 演示和自动化测试载入联调包的虚构样例。"""
import csv
import json
from pathlib import Path

from sqlalchemy import select
from werkzeug.security import generate_password_hash

from .database import schema, spots, users

SAMPLES = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "recommender"


def load_spots(filename="spots.csv"):
    with (SAMPLES / filename).open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    for row in rows:
        row["spot_id"] = int(row["spot_id"])
        for key in ("price", "rating"):
            row[key] = float(row[key]) if row[key] else None
    return rows


def init_demo(engine):
    schema.create_all(engine)
    with engine.begin() as db:
        if db.scalar(select(spots.c.spot_id).limit(1)) is None:
            db.execute(spots.insert(), load_spots())
        if db.scalar(select(users.c.user_id).limit(1)) is None:
            for profile in json.loads((SAMPLES / "profiles.json").read_text(encoding="utf-8")):
                uid = profile["user_id"]
                db.execute(users.insert().values(
                    user_id=uid, username=f"demo{uid}", password_hash=generate_password_hash("123456"),
                    prefer_tags=",".join(profile["prefer_tags"]),
                ))
        # 仅本机 SQLite 演示库。正式库的管理员由服务端按用户编号指定。
        for uid, name in [(900001, "demo_admin"), (899999, "demo_review")]:
            if not db.scalar(select(users.c.user_id).where(
                    (users.c.user_id == uid) | (users.c.username == name))):
                db.execute(users.insert().values(
                    user_id=uid, username=name, password_hash=generate_password_hash("123456"),
                    prefer_tags="自然风光,历史古迹"))
