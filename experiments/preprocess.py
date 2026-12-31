"""
Yelp Open Dataset -> 실험용 데이터 구조

출력:
  data/businesses.json   {business_id: place_dict}   predictor가 먹는 형식 그대로
  data/users.json        {user_id: [{business_id, rating, date}, ...]}  날짜 오름차순

place_dict 형식은 predictor.py 의 _build_item_tokens / _build_item_numeric 가
기대하는 키를 그대로 맞춘다. 값은 손대지 않는다 (= C0 기준선).

사용 (이력 50건 조건 = 인계 문서 기준):
  python preprocess.py --raw ./yelp --out ./data --min-user-reviews 60

이전 실행 결과 (재현 확인용, 이력 50건 조건):
  식당 48,026 / 사용자 6,040 / 상호작용 693,994 / 밀도 0.2392%
"""
import argparse
import json
import os
from collections import defaultdict

# TODO(준성): 유혜린에게 확인 후 채울 것
#   - 어떤 식당만 학습에 썼는지 (카테고리 조건)
#   - core filtering 을 걸었는지 (10-core 등)
#   - Yelp 어느 버전인지
RESTAURANT_CATEGORY = "Restaurants"   # categories 에 이 문자열이 포함된 것만
MIN_ITEM_REVIEWS = 5                  # 너무 희귀한 식당 제외 (core filtering)


def load_businesses(raw_dir):
    """business.json -> {business_id: place_dict}, 식당만."""
    path = os.path.join(raw_dir, "yelp_academic_dataset_business.json")
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            b = json.loads(line)
            cats = b.get("categories") or ""
            if RESTAURANT_CATEGORY not in cats:
                continue
            out[b["business_id"]] = {
                "business_id": b["business_id"],
                "latitude":     b.get("latitude"),
                "longitude":    b.get("longitude"),
                "stars":        b.get("stars"),
                "review_count": b.get("review_count"),
                "is_open":      b.get("is_open"),
                "city":         b.get("city"),
                "state":        b.get("state"),
                "categories":   cats,                       # 문자열 그대로
                "attributes":   b.get("attributes") or {},  # 값 손대지 않음
            }
    return out


def load_reviews(raw_dir, valid_bids):
    """review.json -> {user_id: [{business_id, rating, date}, ...]}  (줄 단위로 읽음)"""
    path = os.path.join(raw_dir, "yelp_academic_dataset_review.json")
    by_user = defaultdict(list)
    item_count = defaultdict(int)
    with open(path, encoding="utf-8") as f:
        for i, line in enumerate(f):
            r = json.loads(line)
            bid = r["business_id"]
            if bid not in valid_bids:
                continue
            by_user[r["user_id"]].append({
                "business_id": bid,
                "rating": float(r["stars"]),
                "date": r["date"],
            })
            item_count[bid] += 1
            if i % 1_000_000 == 0:
                print(f"  {i:,} lines...")
    return by_user, item_count


def filter_and_sort(by_user, item_count, min_user_reviews):
    """core filtering + 날짜 오름차순 정렬."""
    keep_items = {b for b, c in item_count.items() if c >= MIN_ITEM_REVIEWS}
    out = {}
    for uid, revs in by_user.items():
        revs = [r for r in revs if r["business_id"] in keep_items]
        if len(revs) < min_user_reviews:
            continue
        revs.sort(key=lambda r: r["date"])   # 시간순 — 정보 누출 방지
        out[uid] = revs
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default="./yelp", help="Yelp json 들이 있는 디렉토리")
    ap.add_argument("--out", default="./data")
    ap.add_argument("--min-user-reviews", type=int, default=60,
                    help="이력 50 + 정답 5 + 여유. 이력 20건 조건은 25")
    args = ap.parse_args()
    os.makedirs(args.out, exist_ok=True)

    print("[1/3] business 로딩")
    businesses = load_businesses(args.raw)
    print(f"  식당 {len(businesses):,}개")

    print("[2/3] review 로딩 (몇 분 걸림)")
    by_user, item_count = load_reviews(args.raw, set(businesses))
    print(f"  사용자 {len(by_user):,}명")

    print(f"[3/3] 필터링 + 정렬 (사용자당 최소 {args.min_user_reviews}건)")
    users = filter_and_sort(by_user, item_count, args.min_user_reviews)
    print(f"  조건 충족 사용자 {len(users):,}명")

    used = {r["business_id"] for revs in users.values() for r in revs}
    businesses = {b: v for b, v in businesses.items() if b in used}

    with open(os.path.join(args.out, "businesses.json"), "w", encoding="utf-8") as f:
        json.dump(businesses, f)
    with open(os.path.join(args.out, "users.json"), "w", encoding="utf-8") as f:
        json.dump(users, f)

    n_rev = sum(len(v) for v in users.values())
    print("\n=== 데이터 통계 (논문 표1) ===")
    print(f"  식당      {len(businesses):,}")
    print(f"  사용자    {len(users):,}")
    print(f"  상호작용  {n_rev:,}")
    print(f"  밀도      {n_rev / (len(businesses) * len(users)) * 100:.4f}%")


if __name__ == "__main__":
    main()
