"""匹配中文维基百科公开数据库快照与景点。离线重建需 shapely、opencc-python-reimplemented。"""
import argparse
import csv
import gzip
import json
import math
import re
from collections import Counter, defaultdict
from pathlib import Path

from shapely.geometry import Point, shape
from shapely.prepared import prep

from backend.photos import enrich_photo


def simplify():
    try:
        from opencc import OpenCC
        return OpenCC("t2s").convert
    except ImportError:
        import ctypes
        def convert(s):
            buf = ctypes.create_unicode_buffer(2 * len(s) + 2)
            ctypes.windll.kernel32.LCMapStringW(0x804, 0x2000000, s, -1, buf, len(buf))
            return buf.value
        return convert


def pages(folder):
    # 只解析 2026-12 快照的一行一条记录格式，不执行外部 SQL。
    coords, images, linked = {}, {}, {}
    with gzip.open(folder / "zh-geo_tags.gz") as f:
        for line in f:
            if b"'earth',1," not in line:
                continue
            fields = line.split(b",", 6)
            lat, lon = map(float, fields[4:6])
            if 16 < lat < 54 and 73 < lon < 136:
                coords[fields[1]] = (lat, lon)
    with gzip.open(folder / "zh-page_props.gz") as f:
        for line in f:
            if b"'page_image_free'," in line:
                m = re.match(rb"\((\d+),'page_image_free','([^'\\\\]+\.jpe?g)',", line, re.I)
                if m:
                    images[m[1]] = m[2].decode()
            elif b"'wikibase_item'," in line:
                m = re.match(rb"\((\d+),'wikibase_item','(Q\d+)'", line)
                if m and m[1] in images:
                    linked[m[1]] = m[2].decode()
    with gzip.open(folder / "zh-page.gz") as f:
        for line in f:
            key = line[1:line.find(b",")]
            if key in images:
                m = re.match(rb"\(\d+,0,'([^'\\]+)',0,", line)
                if m:
                    yield [int(key), m[1].decode(), images[key], *coords.get(key, (None, None)), linked.get(key)]


def boundaries(folder):
    def features(code):
        return json.loads((folder / f"{code}.json").read_text(encoding="utf8"))["features"]
    cities = {}
    for item in features("100000"):
        p = item["properties"]
        if not p["name"] or p["adcode"] == 710000:
            continue
        regions = [item] if p["name"].endswith(("市", "特别行政区")) else features(p["adcode"])
        for city in regions:
            cities[p["name"], city["properties"]["name"]] = prep(shape(city["geometry"]))
    return cities


def match(folder, records):
    convert = simplify()
    def norm(name):
        name = convert(name.replace("_", "").strip())
        return re.sub(r"(?<=..)(国家级风景名胜区|风景名胜区|旅游景区|风景区|景区)$", "", name)
    osm = {}
    with (folder / "work/china.jsonl").open(encoding="utf8") as f:
        for line in f:
            if 'wikipedia' in line or 'wikidata' in line:
                item = json.loads(line)
                osm[item[0]] = item[5]
    ids = defaultdict(set)
    with (folder / "成果/来源映射.csv").open(encoding="utf-8-sig", newline="") as f:
        for link in csv.DictReader(f):
            if link["source"] == "OSM" and link["relation"] == "同一景点":
                attrs = osm.get(link["source_id"], {})
                for field in ("wikidata", "wikipedia"):
                    if attrs.get(field):
                        ids[int(link["spot_id"])].add(attrs[field])
    index = defaultdict(list)
    for pid, title, image, lat, lon, qid in records:
        if re.search(r"规划图|福安市文化馆|《|(?<!\d)19[0-4]\d\.jpg|George_Mallory|(?<![A-Za-z])map(?![A-Za-z])|地图|地圖|标志|標誌|徽章|复原图|旧照|平面图|logo|diagram|(?:^|[ _-])map\b|portrait|flag_of|satellite|painting|sketch", image, re.I):
            continue
        index[norm(re.sub(r"[(（][^()（）]+[)）]$", "", title))].append((pid, title, image, lat, lon, qid))
    areas = boundaries(folder / "raw/areas")
    with (folder / "成果/采集主表.csv").open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            if row["needs_review"] != "0":
                continue
            row["spot_id"] = int(row["spot_id"])
            enrich_photo(row, use_wikipedia=False)
            if row["img_url"]:
                continue
            name = norm(row["spot_name"])
            city = row["city"].removesuffix("市")
            keys = {name}
            if len(city) >= 2:
                keys.update((city + name, row["city"] + name))
                if name.startswith(city) and len(name) >= len(city) + 3:
                    keys.add(name.removeprefix(row["city"]) if name.startswith(row["city"]) else name.removeprefix(city))
            found = []
            for key in keys:
                for pid, title, image, lat, lon, qid in index.get(key, []):
                    if lat is None:
                        # 缺少条目坐标时，必须有同一 OSM 实体的明确链接或文件中的同城证据。
                        linked = ids.get(row["spot_id"], ())
                        same = qid in linked or "zh:" + title.replace("_", " ") in linked
                        local = (name not in {"美术馆", "总工会旧址"} and len(name) >= 3 and len(city) >= 2 and city not in name
                                 and city in convert(title + image) and name in convert(image))
                        if not (same or local):
                            continue
                        dist = -2 if same else -3
                    elif row["lat"] and row["lng"]:
                        dx = (float(row["lng"]) - lon) * math.cos(math.radians(lat))
                        dist = math.hypot(dx, float(row["lat"]) - lat) * 111
                        if dist > (0.35 if len(name) <= 2 else 1.2):
                            continue
                    else:
                        geom = areas.get((row["province"], row["city"]))
                        if len(name) < 3 or not geom or not geom.contains(Point(lon, lat)):
                            continue
                        dist = -1
                    found.append((pid, title, image, round(dist, 3)))
            if len(found) == 1:
                pid, title, image, dist = found[0]
                yield [row["spot_id"], row["spot_name"], "zhwiki:" + str(pid), image, row["city"], title, dist]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("tables", type=Path)
    args = parser.parse_args()
    cache = args.tables / "zh-all-pages.json"
    if not cache.exists():
        data = list(pages(args.tables))
        if not data:
            raise ValueError("未解析到有图和坐标的条目，请检查快照格式")
        cache.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
    data = json.loads(cache.read_text(encoding="utf8"))
    rows = list(match(args.folder, data))
    with (args.tables / "zh-review.csv").open("w", encoding="utf-8-sig", newline="") as out:
        csv.writer(out).writerows(rows)
    print(len(data), len(rows))

    # 同图匹配多个地点时全部暂缓，保留复核表。
    counts = Counter(r[3] for r in rows)
    selected = sorted(r[:4] for r in rows if counts[r[3]] == 1)
    output = Path(__file__).resolve().parents[1] / "backend/wikipedia_photos.csv"
    with output.open("w", encoding="utf8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["spot_id", "spot_name", "source", "image"])
        writer.writerows(selected)
    print("入选", len(selected))
