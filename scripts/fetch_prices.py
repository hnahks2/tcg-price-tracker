#!/usr/bin/env python3
"""Tải giá TCGplayer hằng ngày (qua tcgcsv.com) và nối vào lịch sử giá trong data/.

Cấu hình trong config.json:
  "sets": danh sách set cần theo dõi. Mỗi mục là:
     - "latest"            -> set chính (không phải supplemental) mới phát hành gần nhất
     - tên set (chuỗi)     -> khớp gần đúng với tên trên TCGplayer, ví dụ "Ascended Heroes"
     - groupId (số)        -> mã set chính xác trên TCGplayer
"""
import json
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
BASE = os.environ.get("TCGCSV_BASE", "https://tcgcsv.com/tcgplayer")
VN_TZ = timezone(timedelta(hours=7))


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "tcg-price-tracker/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if isinstance(body, dict) and "results" in body:
        return body["results"]
    return body


def norm(s):
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def resolve_sets(wanted, groups, today):
    released = [g for g in groups if g.get("publishedOn", "")[:10] <= today]
    out, seen = [], set()
    for w in wanted:
        g = None
        if isinstance(w, int) or (isinstance(w, str) and w.isdigit()):
            g = next((x for x in groups if x["groupId"] == int(w)), None)
        elif w == "latest":
            # Set chính có mã dạng "SV10:", "ME02:"... — loại promo, trainer kit, deck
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
            continue
        if g["groupId"] not in seen:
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


def update_set(cat, group, today):
    gid = group["groupId"]
    products = get(f"{BASE}/{cat}/{gid}/products")
    prices = get(f"{BASE}/{cat}/{gid}/prices")
    meta = {}
    for p in products:
        number = ext(p, "Number")
        if not number:  # bỏ qua hàng sealed (booster, ETB...)
            continue
        meta[p["productId"]] = {
            "name": p.get("name", ""),
            "number": number,
            "rarity": ext(p, "Rarity") or "Không rõ",
            "img": p.get("imageUrl", ""),
            "url": p.get("url", ""),
        }

    path = os.path.join(DATA, f"{gid}.json")
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            hist = json.load(f)
    else:
        hist = {"dates": [], "cards": {}}

    dates = hist["dates"]
    if dates and dates[-1] == today:
        idx = len(dates) - 1  # chạy lại trong ngày -> ghi đè
    else:
        dates.append(today)
        idx = len(dates) - 1
    n = len(dates)

    cards = hist["cards"]
    for c in cards.values():  # đảm bảo mọi thẻ có đủ độ dài lịch sử
        c["p"] += [None] * (n - len(c["p"]))

    for pr in prices:
        m = meta.get(pr["productId"])
        if not m:
            continue
        variant = pr.get("subTypeName") or "Normal"
        key = f'{pr["productId"]}-{variant}'
        c = cards.get(key)
        if not c:
            c = cards[key] = {"p": [None] * n}
        c.update(m)
        c["id"] = pr["productId"]
        c["variant"] = variant
        c["low"] = pr.get("lowPrice")
        c["mid"] = pr.get("midPrice")
        c["high"] = pr.get("highPrice")
        c["p"][idx] = pr.get("marketPrice")

    hist.update({
        "groupId": gid,
        "name": group["name"],
        "abbr": group.get("abbreviation", ""),
        "publishedOn": group.get("publishedOn", "")[:10],
        "updated": datetime.now(VN_TZ).strftime("%Y-%m-%d %H:%M"),
        "dates": dates,
        "cards": dict(sorted(cards.items(), key=lambda kv: (num_key(kv[1].get("number")), kv[0]))),
    })
    with open(path, "w", encoding="utf-8") as f:
        json.dump(hist, f, ensure_ascii=False, separators=(",", ":"))
    print(f"OK {group['name']} ({gid}): {len(cards)} thẻ/biến thể, {n} ngày")
    return {k: hist[k] for k in ("groupId", "name", "abbr", "publishedOn", "updated")} | {"count": len(cards)}


def main():
    with open(os.path.join(ROOT, "config.json"), encoding="utf-8") as f:
        cfg = json.load(f)
    cat = cfg.get("categoryId", 3)
    today = datetime.now(VN_TZ).strftime("%Y-%m-%d")
    os.makedirs(DATA, exist_ok=True)

    groups = get(f"{BASE}/{cat}/groups")
    targets = resolve_sets(cfg.get("sets", ["latest"]), groups, today)

    # Danh sách mọi set (để tra tên/groupId chính xác khi muốn thêm set)
    with open(os.path.join(DATA, "groups.json"), "w", encoding="utf-8") as f:
        rows = sorted(groups, key=lambda x: x.get("publishedOn", ""), reverse=True)
        json.dump([{"groupId": g["groupId"], "name": g["name"], "publishedOn": g.get("publishedOn", "")[:10],
                    "supplemental": g.get("isSupplemental", False)} for g in rows],
                  f, ensure_ascii=False, indent=0)

    index_path = os.path.join(DATA, "index.json")
    index = {}

    failed = 0
    for g in targets:
        try:
            index[g["groupId"]] = update_set(cat, g, today)
        except Exception as e:  # một set lỗi không làm hỏng cả lần chạy
            failed += 1
            print(f"!! Lỗi set {g['name']}: {e}", file=sys.stderr)

    sets = sorted(index.values(), key=lambda s: s.get("publishedOn", ""), reverse=True)
    with open(index_path, "w", encoding="utf-8") as f:
        json.dump({
            "sets": sets,
            "usdToVnd": cfg.get("usdToVnd", 26500),
            "defaultRarities": cfg.get("defaultRarities", []),
        }, f, ensure_ascii=False, indent=1)
    if failed and failed == len(targets):
        sys.exit(1)


if __name__ == "__main__":
    main()
