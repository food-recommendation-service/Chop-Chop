"""
실험 2·3용 변형(C)과 보정(M)

C : Yelp 데이터를 서비스 조건으로 인위적으로 망가뜨린다
M : 그걸 되돌린다

★ 여기가 논문의 제안 기법이다. 네가 직접 채워야 하는 부분.
"""
import copy

# ─────────────────────────────────────────────────────────
# 실제 mapping_utils.py 가 만드는 키 (= 서비스 상태)
#   Yelp 실존 여부는 restaurants_only_top_attribute_keys.csv 로 대조 완료
# ─────────────────────────────────────────────────────────
GOOGLE_STYLE_KEYS = [
    "BusinessParking",            # Yelp 45,611 — 실존 (단, 원본은 stringified dict)
    "WheelchairAccessible",       # Yelp 13,555 — 실존
    "RestaurantsGoodForGroups",   # Yelp 41,439 — 실존
    "GoodForKids",                # Yelp 40,977 — 실존
    "Alcohol",                    # Yelp 39,980 — 실존 (값 "full_bar" 도 일치)
    "DineIn",                     # ✗ Yelp 에 없음 -> RestaurantsTableService
    "OutdoorSeating",             # Yelp 43,639 — 실존
    "RestaurantsPriceRange2",     # Yelp 44,500 — 실존
    "Vegetarian",                 # ✗ Yelp 에 없음 (DietaryRestrictions 30건뿐)
]

PRICE_ENUM = {
    "1": "PRICE_LEVEL_INEXPENSIVE",
    "2": "PRICE_LEVEL_MODERATE",
    "3": "PRICE_LEVEL_EXPENSIVE",
    "4": "PRICE_LEVEL_VERY_EXPENSIVE",
}
PRICE_ENUM_INV = {v: k for k, v in PRICE_ENUM.items()}

# TODO(준성): M1 카테고리 매핑 사전 ★ 핵심 산출물
#   restaurants_only_top_categories.csv (200개) 를 타깃으로,
#   Google Places 공식 타입 목록을 매핑한다.
#   대응 없는 Google 전용 타입(point_of_interest, establishment 등)은 None -> 드롭.
GOOGLE_TO_YELP_CATEGORY = {
    "korean_restaurant":    "Korean",        # Yelp 497
    "japanese_restaurant":  "Japanese",      # 1,830
    "chinese_restaurant":   "Chinese",       # 3,169
    "italian_restaurant":   "Italian",       # 4,573
    "pizza_restaurant":     "Pizza",         # 7,093
    "cafe":                 "Cafes",         # 2,756
    "bakery":               "Bakeries",      # 1,889
    "bar":                  "Bars",          # 8,337
    "restaurant":           "Restaurants",   # 52,268
    "food":                 "Food",          # 15,472
    # ... 나머지 직접 채울 것
    "point_of_interest":    None,            # 대응 없음 -> 드롭
    "establishment":        None,
}
YELP_TO_GOOGLE_CATEGORY = {v: k for k, v in GOOGLE_TO_YELP_CATEGORY.items() if v}


# ═════════════════════════════════════════════════════════
# C — 서비스 조건 재현 (실험 2)
# ═════════════════════════════════════════════════════════
def to_google_attrs(place):
    """결함 1 재현 — mapping_utils.py 의 출력 형식을 흉내낸다."""
    p = copy.deepcopy(place)
    src = p.get("attributes") or {}
    out = {}

    def check(v):
        if v in (True, "True"):  return 1
        if v in (False, "False"): return 0
        return -1          # ← 결측을 -1 로. Yelp 에 없는 값

    for k in GOOGLE_STYLE_KEYS:
        if k == "RestaurantsPriceRange2":
            v = src.get(k)
            out[k] = PRICE_ENUM.get(str(v), 0) if v is not None else 0
        elif k == "Alcohol":
            v = str(src.get(k, "")).strip("u'\"")
            out[k] = "full_bar" if v in ("full_bar", "beer_and_wine") else "none"
        elif k == "BusinessParking":
            out[k] = 1 if src.get(k) and "True" in str(src.get(k)) else \
                     (-1 if not src.get(k) else 0)     # dict 구조 소실
        else:
            out[k] = check(src.get(k))
    p["attributes"] = out
    return p


def to_google_categories(place):
    """결함 1 재현 — 'Korean, Restaurants' -> 'korean_restaurant, restaurant'."""
    p = copy.deepcopy(place)
    cats = [c.strip() for c in (p.get("categories") or "").split(",") if c.strip()]
    g = [YELP_TO_GOOGLE_CATEGORY.get(c, c.lower().replace(" ", "_")) for c in cats]
    g.append("point_of_interest")   # 구글이 항상 붙이는 잡음 타입
    p["categories"] = ", ".join(g)
    return p


def drop_city_state(place):
    """결함 3 재현 — main.py 가 city/state 를 안 넘긴다."""
    p = copy.deepcopy(place)
    p.pop("city", None)
    p.pop("state", None)
    return p


def to_seoul_coord(place, lng_shift=210.0, lat_shift=2.0):
    """결함 2 재현 — 경도를 학습 분포 밖으로."""
    p = copy.deepcopy(place)
    if p.get("longitude") is not None:
        p["longitude"] = p["longitude"] + lng_shift
    if p.get("latitude") is not None:
        p["latitude"] = p["latitude"] + lat_shift
    return p


CONDITIONS = {
    "C0": lambda p: p,                                                    # 기준선
    "C1": lambda p: drop_city_state(to_google_categories(to_google_attrs(p))),
    "C2": lambda p: to_seoul_coord(p),
    "C3": lambda p: to_seoul_coord(drop_city_state(
                        to_google_categories(to_google_attrs(p)))),       # 현재 서비스
}


# ═════════════════════════════════════════════════════════
# M — 보정 (실험 3) ★ 제안 기법. 네가 채울 부분
# ═════════════════════════════════════════════════════════
def M1_align_notation(place):
    """표기형 정렬 — 1 -> "True", 카테고리 사전 매핑, 가격 enum -> 정수.

    ⚠️ mapping_utils 의 출력은 하드 필터(정수 비교)에서도 쓰인다.
       실제 서비스에 반영할 때는 두 경로를 분리할 것.
    """
    # TODO(준성)
    raise NotImplementedError


def M2_drop_missing(place):
    """결측 처리 — -1 대신 키 자체를 제외."""
    # TODO(준성)
    raise NotImplementedError


def M3_renormalize(rp, businesses):
    """정규화 통계 갱신 — 대상 도메인 좌표로 num_mean/num_std 재계산.

    rp.num_mean, rp.num_std 를 덮어쓴다. place 단위가 아니라 predictor 단위.
    """
    # TODO(준성)
    raise NotImplementedError


def M4_drop_coords(place):
    """좌표 특징 제외 — lat/lng 를 학습 평균값으로 치환(= z=0)."""
    # TODO(준성)
    raise NotImplementedError


def M5_recalibrate_mu(rp, ratings):
    """전역 평균 재보정 — rp.mu 를 대상 도메인 평점 평균으로."""
    # TODO(준성)
    raise NotImplementedError


def M6_restore_city_state(place, city, state):
    """누락 토큰 복원 — city/state 전달."""
    # TODO(준성)
    raise NotImplementedError


def M7_add_unused_attrs(place):
    """미사용 고신호 속성 추가.

    Yelp 최빈 속성인데 현재 매핑이 안 쓰는 것들. Google 필드에서 유도 가능:
      RestaurantsTakeOut        48,713  <- takeout
      RestaurantsDelivery       47,654  <- delivery
      BusinessAcceptsCreditCards 45,557 <- paymentOptions
      RestaurantsReservations   43,106  <- reservable
      GoodForMeal               28,853  <- servesBreakfast/Lunch/Dinner
      RestaurantsTableService   19,737  <- dineIn  (현재 DineIn 으로 잘못 씀)
    """
    # TODO(준성)
    raise NotImplementedError
