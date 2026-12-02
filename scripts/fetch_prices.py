#!/usr/bin/env python3
"""Tải giá TCGplayer hằng ngày (qua tcgcsv.com) cho mọi set Pokémon đã phát hành.

Cấu trúc dữ liệu:
  data/index.json                      danh sách set, các ngày có dữ liệu, set nổi bật
  data/sets/{groupId}.json             thông tin sản phẩm của set (chỉ ghi lại khi thay đổi)
  data/prices/{YYYY-MM-DD}/{gid}.json  giá trong ngày: {"productId-variant": [market, low, mid, high]}
  data/groups.json                     danh sách mọi set trên TCGplayer (để tra cứu)

config.json:
  "sets": "all" (mọi set đã phát hành) hoặc danh sách tên / groupId / "latest"
  "featured": các set hiện đầu danh sách trên web
"""
import json
import os
import re
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
BASE = os.environ.get("TCGCSV_BASE", "https://tcgcsv.com/tcgplayer")
VN_TZ = timezone(timedelta(hours=7))
DELAY = float(os.environ.get("FETCH_DELAY", "0.15"))


def get(url):
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "tcg-price-tracker/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                body = json.load(r)
            time.sleep(DELAY)
            return body["results"] if isinstance(body, dict) and "results" in body else body
        except Exception:
            if attempt == 3:
                raise
            time.sleep(2 * (attempt + 1))


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def resolve_sets(wanted, groups, today):
    released = [g for g in groups if g.get("publishedOn", "")[:10] <= today]
    if wanted == "all":
        return released
    out, seen = [], set()
    for w in wanted:
        g = None
        if isinstance(w, int) or (isinstance(w, str) and w.isdigit()):
            g = next((x for x in groups if x["groupId"] == int(w)), None)
        elif w == "latest":
            bad = re.compile(r"promo|trainer kit|deck|collection|mcdonald|trick or trade|energies", re.I)
            main = [x for x in released if not x.get("isSupplemental")
                    and re.match(r"^[A-Z]{2,4}\d[\w.]*:", x["name"]) and not bad.search(x["name"])]
            main.sort(key=lambda x: x.get("publishedOn", ""), reverse=True)
            g = main[0] if main else None
        else:
            n = norm(w)
            exact = [x for x in groups if norm(x["name"]) == n]
            part = [x for x in groups if n in norm(x["name"])]
            cands = exact or sorted(part, key=lambda x: x.get("publishedOn", ""), reverse=True)
            g = cands[0] if cands else None
        if not g:
            print(f"!! Không tìm thấy set: {w}", file=sys.stderr)
        elif g["groupId"] not in seen:
            seen.add(g["groupId"])
            out.append(g)
    return out


def ext(product, key):
    for e in product.get("extendedData") or []:
        if e.get("name") == key:
            return e.get("value")
    return None


def num_key(number):
    m = re.match(r"\D*(\d+)", number or "")
    return int(m.group(1)) if m else 99999


def read_json(path, default=None):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def write_json(path, obj, indent=None):
    """Chỉ ghi khi nội dung đổi, để git không lưu bản trùng."""
    text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), indent=indent)
    old = None
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            old = f.read()
    if old != text:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)


def build_meta(group, products):
    items = {}
    for p in products:
        number = ext(p, "Number") or ""
        rarity = ext(p, "Rarity") or ("Sealed" if not number else "Khác")
        items[str(p["productId"])] = {
            "name": p.get("name", ""),
            "number": number,
            "rarity": rarity,
            "img": p.get("imageUrl", ""),
            "url": p.get("url", ""),
        }
    items = dict(sorted(items.items(),
                        key=lambda kv: (kv[1]["rarity"] == "Sealed", num_key(kv[1]["number"]), kv[1]["name"])))
    return {
        "groupId": group["groupId"],
        "name": group["name"],
        "abbr": group.get("abbreviation", ""),
        "publishedOn": group.get("publishedOn", "")[:10],
        "products": items,
    }


def update_set(cat, group, today, force_products):
    gid = group["groupId"]
    meta_path = os.path.join(DATA, "sets", f"{gid}.json")
    meta = read_json(meta_path)

    prices = get(f"{BASE}/{cat}/{gid}/prices")
    new_ids = {str(p["productId"]) for p in prices} - set((meta or {}).get("products", {}))
    if meta is None or force_products or new_ids:
        meta = build_meta(group, get(f"{BASE}/{cat}/{gid}/products"))
        write_json(meta_path, meta)

    day = {}
    for pr in prices:
        if str(pr["productId"]) not in meta["products"]:
            continue
        vals = [pr.get("marketPrice"), pr.get("lowPrice"), pr.get("midPrice"), pr.get("highPrice")]
        if all(v is None for v in vals):
            continue
        day[f'{pr["productId"]}-{pr.get("subTypeName") or "Normal"}'] = vals
    if day:
        write_json(os.path.join(DATA, "prices", today, f"{gid}.json"), day)
    return {
        "groupId": gid,
        "name": group["name"],
        "abbr": group.get("abbreviation", ""),
        "publishedOn": group.get("publishedOn", "")[:10],
        "supplemental": bool(group.get("isSupplemental")),
        "count": len(meta["products"]),
        "priced": len(day),
    }


def build_search():
    """data/search.json: [productId, groupId, tên, số thẻ, độ hiếm] của mọi sản phẩm — dùng cho trang quét thẻ."""
    rows = []
    sets_dir = os.path.join(DATA, "sets")
    for fn in sorted(os.listdir(sets_dir)) if os.path.isdir(sets_dir) else []:
        meta = read_json(os.path.join(sets_dir, fn))
        for pid, p in meta["products"].items():
            rows.append([int(pid), meta["groupId"], p["name"], p["number"], p["rarity"]])
    rows.sort()
    write_json(os.path.join(DATA, "search.json"), rows)
    return len(rows)


def main():
    cfg = read_json(os.path.join(ROOT, "config.json"), {})
    cat = cfg.get("categoryId", 3)
    now = datetime.now(VN_TZ)
    today = now.strftime("%Y-%m-%d")
    os.makedirs(DATA, exist_ok=True)

    groups = get(f"{BASE}/{cat}/groups")
    write_json(os.path.join(DATA, "groups.json"), [
        {"groupId": g["groupId"], "name": g["name"], "publishedOn": g.get("publishedOn", "")[:10],
         "supplemental": g.get("isSupplemental", False)}
        for g in sorted(groups, key=lambda x: x.get("publishedOn", ""), reverse=True)], indent=0)

    targets = resolve_sets(cfg.get("sets", "all"), groups, today)
    recent = (now - timedelta(days=90)).strftime("%Y-%m-%d")
    weekly = now.weekday() == 0  # thứ Hai: làm mới thông tin sản phẩm của mọi set

    sets, failed = [], 0
    for i, g in enumerate(targets, 1):
        try:
            info = update_set(cat, g, today, weekly or g.get("publishedOn", "")[:10] >= recent)
            sets.append(info)
            print(f"[{i}/{len(targets)}] {g['name']}: {info['priced']} giá")
        except Exception as e:
            failed += 1
            print(f"!! [{i}/{len(targets)}] Lỗi set {g['name']}: {e}", file=sys.stderr)
            old = read_json(os.path.join(DATA, "sets", f"{g['groupId']}.json"))
            if old:  # vẫn giữ set trên web dù hôm nay lỗi
                sets.append({k: old[k] for k in ("groupId", "name", "abbr", "publishedOn")}
                            | {"supplemental": bool(g.get("isSupplemental")),
                               "count": len(old["products"]), "priced": 0})

    price_dir = os.path.join(DATA, "prices")
    dates = sorted(d for d in os.listdir(price_dir)
                   if re.match(r"\d{4}-\d{2}-\d{2}$", d)) if os.path.isdir(price_dir) else []
    sets.sort(key=lambda s: s.get("publishedOn", ""), reverse=True)
    write_json(os.path.join(DATA, "index.json"), {
        "updated": now.strftime("%Y-%m-%d %H:%M"),
        "dates": dates,
        "featured": cfg.get("featured", []),
        "usdToVnd": cfg.get("usdToVnd", 26500),
        "defaultRarities": cfg.get("defaultRarities", []),
        "sets": sets,
    }, indent=0)
    print(f"Xong: {len(sets)} set, lỗi {failed}, tra cứu {build_search()} sản phẩm")
    if targets and failed > len(targets) // 2:
        sys.exit(1)


if __name__ == "__main__":
    main()
