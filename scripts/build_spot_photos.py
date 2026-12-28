"""从采集成果和 Wikidata P18 元数据重建 backend/spot_photos.csv。"""
import argparse
import csv
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from spark_jobs.recommender import destination_key


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f)


def lines(path, keyword=""):
    with path.open(encoding="utf-8") as f:
        for line in f:
            if keyword in line:
                yield json.loads(line)


def nearby(row, position):
    if not position or not row["lat"] or not row["lng"]:
        return False
    lat = float(row["lat"])
    dx = (float(row["lng"]) - position["longitude"]) * math.cos(math.radians(lat))
    return math.hypot(dx, lat - position["latitude"]) * 111 <= 2


def build(folder, wiki):
    master, work = folder / "成果", folder / "work"
    spots = {r["spot_id"]: r for r in read_csv(master / "采集主表.csv") if r["needs_review"] == "0"}
    counts = Counter(r["img_url"] for r in spots.values())
    for row in spots.values():
        if counts[row["img_url"]] > 10:
            row["img_url"] = ""
    source = {(r["src"], str(r["key"])): r["img"] for r in lines(work / "rows.jsonl", '"img"')
              if r.get("img") and r["img"].startswith("https://") and counts[r["img"]] <= 10}
    osm = {r[0]: r[5].get("wikidata") for r in lines(work / "china.jsonl", "wikidata")}
    media = {qid: (name, pos) for qid, name, pos, _ in lines(wiki)
             if name and re.search(r"\.(jpe?g|png|webp)$", name, re.I)}
    extras = {}
    for link in read_csv(master / "来源映射.csv"):
        sid, src, key = link["spot_id"], link["source"], link["source_id"]
        if sid not in spots or link["relation"] != "同一景点":
            continue
        row = spots[sid]
        url = source.get((src, key))
        if url and url != row["img_url"]:
            extras[sid] = (src + ":" + key, url)
        elif src == "OSM" and sid not in extras and not row["img_url"]:
            qid = osm.get(key)
            if qid in media and nearby(row, media[qid][1]):
                extras[sid] = ("QID:" + qid, media[qid][0])
    groups = defaultdict(list)
    for row in spots.values():
        groups[destination_key(row)].append(row)
    for group in groups.values():
        donor = next((r for r in group if r["img_url"]), None)
        if donor:
            for r in group:
                if not r["img_url"]:
                    extras[r["spot_id"]] = ("spot:" + donor["spot_id"], donor["img_url"])
    output = Path(__file__).resolve().parents[1] / "backend" / "spot_photos.csv"
    with output.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["spot_id", "spot_name", "source", "image"])
        for sid in sorted(extras, key=int):
            writer.writerow([sid, spots[sid]["spot_name"], *extras[sid]])
    print("补图或替换通用图", sum(not spots[k]["img_url"] for k in extras),
          "备用图", sum(bool(spots[k]["img_url"]) for k in extras))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="含成果、work 两个子目录的采集目录")
    parser.add_argument("wiki", type=Path, help="每行 [Wikidata ID, P18 文件名, P625 坐标, 标签] 的 JSONL")
    args = parser.parse_args()
    build(args.folder, args.wiki)
