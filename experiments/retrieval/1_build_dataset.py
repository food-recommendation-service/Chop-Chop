"""
평가 데이터 만들기: 정답 식당과, 그때 갈 수 있었던 후보 식당.

  python 1_build_dataset.py --yelp ../yelp --data ../data

사용자를 두 그룹으로 나눈다. 서로 겹치지 않는다.
  tune  가중치를 고르는 데만 사용
  eval  마지막에 한 번만 사용
"""
import argparse
import json
import math
import os
import random
import sqlite3
from collections import defaultdict
from datetime import datetime, timedelta

from common import SITUATION, haversine_km, write_jsonl

N_LAST = 5            # 평가 구간
GAP_DAYS = 30         # 정답 날짜 직전 리뷰는 동행자가 썼을 수 있어 제외
RADIUS_KM, MAX_CANDIDATES, MAX_REVIEWS, MAX_CHARS = 3.0, 150, 10, 500


def build_db(path, review_path, businesses):
    """5GB 원본을 한 번만 읽어 식당 리뷰만 SQLite에 넣는다."""
    con = sqlite3.connect(path)
    if con.execute("SELECT 1 FROM sqlite_master WHERE name='done'").fetchone():
        return con
    con.executescript("DROP TABLE IF EXISTS r; PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;"
                      "CREATE TABLE r(b TEXT, u TEXT, stars REAL, date TEXT, text TEXT);")
    batch, n = [], 0
    with open(review_path, encoding="utf8") as f:
        for line in f:
            x = json.loads(line)
            if x["business_id"] in businesses:
                batch.append((x["business_id"], x["user_id"], x["stars"], x["date"], x["text"][:2000]))
            if len(batch) >= 50000:
                con.executemany("INSERT INTO r VALUES(?,?,?,?,?)", batch)
                n += len(batch)
                batch = []
                print(f"  식당 리뷰 {n:,}건", flush=True)
    con.executemany("INSERT INTO r VALUES(?,?,?,?,?)", batch)
    print("  색인 만드는 중")
    con.executescript("CREATE INDEX rb ON r(b, date); CREATE INDEX ru ON r(u); CREATE TABLE done(x);")
    con.commit()
    return con


def pick_target(con, uid, rows):
    """평가 구간에서 4점 이상 최고 평점, 상황 단서가 있는 리뷰. 동점이면 최근 것."""
    texts = {(b, d): t for b, d, t in con.execute("SELECT b, date, text FROM r WHERE u=?", (uid,))}
    best = None
    for r in rows[-N_LAST:]:
        text = texts.get((r["business_id"], r["date"]), "")
        if r["rating"] >= 4 and SITUATION.search(text):
            if best is None or (r["rating"], r["date"]) >= (best["rating"], best["date"]):
                best = dict(r, text=text)
    # 최고 평점 리뷰에 단서가 없으면 이 사용자는 쓰지 않는다
    if best and best["rating"] < max(r["rating"] for r in rows[-N_LAST:]):
        return None
    return best


def collect(con, target, uid, visited, businesses, grid, opened, rng):
    t = businesses[target["business_id"]]
    # 정답을 중심에 두면 정답이 늘 1등으로 가까우므로 1km 안의 임의 지점을 쓴다
    dist, ang = math.sqrt(rng.random()), rng.random() * 2 * math.pi
    lat = t["latitude"] + dist * math.cos(ang) / 111.0
    lng = t["longitude"] + dist * math.sin(ang) / (111.0 * math.cos(math.radians(t["latitude"])))
    cutoff = (datetime.fromisoformat(target["date"]) - timedelta(days=GAP_DAYS)).isoformat(sep=" ")
    near = []
    gy, gx = int(lat // 0.05), int(lng // 0.05)
    for y in range(gy - 1, gy + 2):
        for x in range(gx - 1, gx + 2):
            for b in grid.get((y, x), ()):
                if b in visited or opened.get(b, "9") > cutoff:
                    continue
                d = haversine_km(lat, lng, businesses[b]["latitude"], businesses[b]["longitude"])
                if d <= RADIUS_KM:
                    near.append((d, b))
    out = []
    for d, b in sorted(near)[:MAX_CANDIDATES]:
        n, stars = con.execute("SELECT COUNT(*), AVG(stars) FROM r WHERE b=? AND date<? AND u<>?",
                               (b, cutoff, uid)).fetchone()
        if not n:
            continue
        texts = [x[0][:MAX_CHARS] for x in con.execute(
            "SELECT text FROM r WHERE b=? AND date<? AND u<>? ORDER BY date DESC LIMIT ?",
            (b, cutoff, uid, MAX_REVIEWS))]
        out.append({"id": b, "name": businesses[b].get("name", ""), "stars": round(stars, 3),
                    "count": n, "km": round(d, 3), "reviews": texts})
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--yelp", required=True, help="Yelp 원본 json 두 개가 있는 폴더")
    ap.add_argument("--data", default="../data")
    ap.add_argument("--out", default="./out")
    ap.add_argument("--n-users", type=int, default=380, help="그룹마다 뽑을 인원")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    businesses = json.load(open(os.path.join(a.data, "businesses.json"), encoding="utf8"))
    users = json.load(open(os.path.join(a.data, "users.json"), encoding="utf8"))
    # 전처리한 businesses.json 에는 식당 이름이 없어 원본에서 가져온다
    with open(os.path.join(a.yelp, "yelp_academic_dataset_business.json"), encoding="utf8") as f:
        for line in f:
            x = json.loads(line)
            if x["business_id"] in businesses:
                businesses[x["business_id"]]["name"] = x["name"]

    print("1/3 리뷰 읽기 (처음 한 번만 오래 걸림)")
    con = build_db(os.path.join(a.out, "reviews.db"),
                   os.path.join(a.yelp, "yelp_academic_dataset_review.json"), businesses)
    opened = dict(con.execute("SELECT b, MIN(date) FROM r GROUP BY b"))
    grid = defaultdict(list)
    for b, x in businesses.items():
        grid[(int(x["latitude"] // 0.05), int(x["longitude"] // 0.05))].append(b)

    print("2/3 정답 고르기")
    targets = {}
    for uid in sorted(users):
        t = pick_target(con, uid, users[uid])
        if t:
            targets[uid] = t
    print(f"  조건에 맞는 사용자 {len(targets):,}명 (논문 2,841명)")

    print("3/3 후보 모으기")
    rng = random.Random(a.seed)
    order = sorted(targets)
    rng.shuffle(order)
    for g, name in enumerate(("eval", "tune")):
        rows = []
        for uid in order[g * a.n_users:(g + 1) * a.n_users]:
            t = targets[uid]
            visited = {r["business_id"] for r in users[uid] if r["date"] < t["date"]}
            if t["business_id"] in visited:
                continue
            # 그때 리뷰가 하나도 없던 정답은 어떤 방법으로도 못 찾으므로 제외 (논문과 같은 기준)
            cutoff = (datetime.fromisoformat(t["date"]) - timedelta(days=GAP_DAYS)).isoformat(sep=" ")
            if not con.execute("SELECT 1 FROM r WHERE b=? AND date<? AND u<>? LIMIT 1",
                               (t["business_id"], cutoff, uid)).fetchone():
                continue
            cands = collect(con, t, uid, visited, businesses, grid, opened, rng)
            if len(cands) > 15:
                rows.append({"user": uid, "target": t["business_id"], "date": t["date"],
                             "target_review": t["text"],
                             "target_categories": businesses[t["business_id"]].get("categories", ""),
                             "candidates": cands})
        write_jsonl(os.path.join(a.out, f"{name}.jsonl"), rows)
        if rows:
            hit = sum(any(c["id"] == r["target"] for c in r["candidates"]) for r in rows) / len(rows)
            avg = sum(len(r["candidates"]) for r in rows) / len(rows)
            print(f"  {name}: {len(rows)}명, 평균 후보 {avg:.0f}곳, 수집 뒤 정답이 남은 비율 {hit:.1%}")


if __name__ == "__main__":
    main()
