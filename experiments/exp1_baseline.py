"""
실험 1 — 개인화가 작동하는가 (기준선)

  1-a  mu 만
  1-b  mu + b_i                       (콜드스타트 조건)
  1-c  mu + b_u + b_i + p_u·q_i       (개인화)
  1-d  1-c 에서 시간 감쇠 제거

이력 개수(--n-history)와 fit_N 을 항상 같은 값으로 맞춘다.
이전 버전은 PredictorConfig() 기본값(fit_N=20)을 써서, 이력 50건 조건에서도
실제로는 최근 20건만 적합에 쓰였을 수 있다. 여기서는 명시적으로 맞춘다.

사용 (이력 50건 조건):
  python exp1_baseline.py --data ./data --ckpt ../backend/item_encoder.pt --n-users 1000 --n-history 50
  # 이력 규모별 곡선(5/10/20/50)까지:
  python exp1_baseline.py ... --curve
"""
import argparse
import json
import os
import sys
from dataclasses import replace

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "backend"))
from predictor import RatingPredictor, PredictorConfig, _clip15  # noqa: E402

N_TEST = 5
N_HISTORY = 50


def split_user(reviews, n_history=N_HISTORY, n_test=N_TEST):
    """시간순 정렬된 리뷰를 (입력, 정답)으로 자른다. 정답 직전 n_history 건이 입력."""
    if len(reviews) < n_history + n_test:
        return None
    return reviews[-(n_history + n_test):-n_test], reviews[-n_test:]


def build_history(rows, businesses):
    out = []
    for r in rows:
        place = businesses.get(r["business_id"])
        if place is None:
            continue
        out.append({"place": place, "rating": r["rating"], "date": r["date"]})
    return out


def metrics(preds, trues):
    p, t = np.asarray(preds, dtype=float), np.asarray(trues, dtype=float)
    return {
        "RMSE": float(np.sqrt(np.mean((p - t) ** 2))),
        "MAE":  float(np.mean(np.abs(p - t))),
        "N":    int(len(p)),
    }


def make_configs(n_history):
    """세 조건 모두 fit_N = n_history 로 통일."""
    base = PredictorConfig(fit_N=n_history)
    return {
        "base": base,
        "no_decay": replace(base, tau_days=1e9),        # 시간 감쇠 사실상 제거
        "force_fb": replace(base, min_history=10**9),   # 항상 fallback -> mu + b_i
    }


def select_users(users, n_users, n_history, n_test=N_TEST):
    """조건과 무관하게 같은 사용자 집합을 쓰도록 미리 고정."""
    out = []
    for uid, reviews in users.items():
        if len(out) >= n_users:
            break
        if len(reviews) >= n_history + n_test:
            out.append(uid)
    return out


def run_condition(name, uids, users, businesses, predict_fn, n_history):
    preds, trues, per_user = [], [], {}
    for uid in uids:
        sp = split_user(users[uid], n_history)
        if sp is None:
            continue
        hist_rows, test_rows = sp
        history = build_history(hist_rows, businesses)
        if len(history) < n_history:
            continue
        up, ut = [], []
        for tr in test_rows:
            place = businesses.get(tr["business_id"])
            if place is None:
                continue
            up.append(predict_fn(history, place))
            ut.append(tr["rating"])
        preds += up
        trues += ut
        per_user[uid] = {"pred": up, "true": ut}
    m = metrics(preds, trues)
    print(f"  {name:38s} RMSE {m['RMSE']:.4f}   MAE {m['MAE']:.4f}   N={m['N']:,}")
    return m, per_user


def paired_sq_err_test(pu_a, pu_b):
    """두 조건의 예측별 제곱오차 차이에 대한 대응 표본 t-검정."""
    from scipy.stats import ttest_rel
    ea, eb = [], []
    for uid in pu_a:
        if uid not in pu_b:
            continue
        a, b = pu_a[uid], pu_b[uid]
        for pa, pb, t in zip(a["pred"], b["pred"], a["true"]):
            ea.append((pa - t) ** 2)
            eb.append((pb - t) ** 2)
    res = ttest_rel(ea, eb)
    return {"t": float(res.statistic), "p": float(res.pvalue), "n": len(ea)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="./data")
    ap.add_argument("--ckpt", default="../backend/item_encoder.pt")
    ap.add_argument("--n-users", type=int, default=1000)
    ap.add_argument("--n-history", type=int, default=N_HISTORY)
    ap.add_argument("--curve", action="store_true", help="이력 5/10/20/50 곡선도 측정")
    ap.add_argument("--out", default="./results/exp1.json")
    args = ap.parse_args()

    businesses = json.load(open(os.path.join(args.data, "businesses.json"), encoding="utf-8"))
    users = json.load(open(os.path.join(args.data, "users.json"), encoding="utf-8"))
    rp = RatingPredictor(args.ckpt, device="cpu")
    uids = select_users(users, args.n_users, args.n_history)
    print(f"식당 {len(businesses):,} / 사용자 {len(users):,} (평가 {len(uids):,}명) / "
          f"mu={rp.mu:.4f} / n_history=fit_N={args.n_history}\n")

    cfg = make_configs(args.n_history)
    nh = args.n_history
    results, per_user = {}, {}
    print("실험 1 — 개인화 기준선")
    results["1-a"], per_user["1-a"] = run_condition(
        "1-a  mu only", uids, users, businesses, lambda h, p: _clip15(rp.mu), nh)
    results["1-b"], per_user["1-b"] = run_condition(
        "1-b  mu + b_i (cold-start)", uids, users, businesses,
        lambda h, p: rp.predict_rating(h, p, cfg["force_fb"])["pred_rating"], nh)
    results["1-c"], per_user["1-c"] = run_condition(
        "1-c  + personalization", uids, users, businesses,
        lambda h, p: rp.predict_rating(h, p, cfg["base"])["pred_rating"], nh)
    results["1-d"], per_user["1-d"] = run_condition(
        "1-d  - time decay", uids, users, businesses,
        lambda h, p: rp.predict_rating(h, p, cfg["no_decay"])["pred_rating"], nh)

    print("\n대응 표본 검정 (예측별 제곱오차)")
    tests = {}
    for a, b in [("1-b", "1-c"), ("1-c", "1-d")]:
        tests[f"{a}_vs_{b}"] = r = paired_sq_err_test(per_user[a], per_user[b])
        print(f"  {a} vs {b}:  t={r['t']:.3f}  p={r['p']:.4g}  (n={r['n']:,})")
    results["tests"] = tests

    gain = results["1-b"]["RMSE"] - results["1-c"]["RMSE"]
    print(f"\n개인화 이득 (1-b → 1-c): {gain:+.4f}")

    if args.curve:
        # 같은 사용자, 같은 정답. 정답 직전 n건만 입력으로 사용.
        print("\n이력 규모별 곡선 (fallback 없이 강제 적합)")
        curve = {}
        for n in [5, 10, 20, 50]:
            if n > args.n_history:
                continue
            c = replace(cfg["base"], fit_N=n, min_history=1)
            curve[n], _ = run_condition(
                f"history={n}", uids, users, businesses,
                lambda h, p, c=c: rp.predict_rating(h, p, c)["pred_rating"], n)
        results["curve"] = {str(k): v for k, v in curve.items()}

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    json.dump(results, open(args.out, "w"), indent=2)
    print(f"\n저장: {args.out}")


if __name__ == "__main__":
    main()
