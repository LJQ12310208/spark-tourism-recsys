"""只读的景点图片补充表。原有 MySQL 和离线导入文件无需迁移。"""
import csv
import hashlib
import re
from pathlib import Path
from urllib.parse import quote


# 采集主表中 127～2278 个不同景点共用的三张图，不能用作景点实景。
PLACEHOLDERS = {
    "CghzflW7H_iATdynAAA-FlXAIeA738_C_900_504.jpg_280x200_e742c64d.jpg",
    "30d54820c6727b9958d585769ab3c5c2.png_280x200_7ef61cce.png",
    "0102u1200086k28vc0A5C_C_900_504.jpg_280x200_b6c087a4.jpg",
}


def photo_url(value):
    url = (value or "").strip()
    if re.fullmatch(r"/api/spot-submissions/[1-9]\d*/photo", url):
        return url
    if (url.startswith(("https://", "http://")) and not any(c in url for c in "\"'<>")
            and url.partition("?")[0].rsplit("/", 1)[-1] not in PLACEHOLDERS):
        return url
    return None


def commons_photo(filename):
    name = filename.replace(" ", "_")
    # Commons 以文件名的 MD5 前缀作为目录名。
    prefix = hashlib.md5(name.encode(), usedforsecurity=False).hexdigest()[:2]
    escaped = quote(name, safe="")
    base = f"https://thumb.wikimedia.org/wikipedia/commons/thumb/{prefix[0]}/{prefix}"
    return (f"{base}/{escaped}/500px-{escaped}",
            "https://commons.wikimedia.org/wiki/File:" + escaped)


def load_photos(filename="spot_photos.csv"):
    photos = {}
    with Path(__file__).with_name(filename).open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            image = row["image"]
            url, credit = commons_photo(image) if row["source"].startswith(("QID:", "zhwiki:")) else (photo_url(image), None)
            photos[int(row["spot_id"])] = row["spot_name"], url, credit
    return photos


PHOTOS = load_photos()
WIKI_PHOTOS = load_photos("wikipedia_photos.csv")


def enrich_photo(spot, *, use_wikipedia=True):
    spot["img_url"] = photo_url(spot.get("img_url"))
    extra = PHOTOS.get(spot["spot_id"])
    if not extra and use_wikipedia:
        extra = WIKI_PHOTOS.get(spot["spot_id"])
    if extra and extra[0] == spot["spot_name"]:
        _, url, credit = extra
        if not spot["img_url"]:
            spot["img_url"] = url
            if credit:
                spot["img_credit"] = credit
        elif url and not credit and url != spot["img_url"]:
            spot["img_backup"] = url

    # 部分去哪儿缩略图会中断传输，同一文件的原图仍可用。
    if spot["img_url"] and not spot.get("img_backup"):
        match = re.fullmatch(r"(https://[\w-]+\.qunarzz\.com/[^?#]+\.(?:jpg|jpeg|png))"
                             r"_\d+x\d+(?:x\d+)?_[0-9a-f]{8}\.(?:jpg|jpeg|png)", spot["img_url"], re.I)
        if match:
            spot["img_backup"] = match[1]
