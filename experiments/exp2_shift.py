"""
실험 2 — 이식 손실 분해

핵심 통제: 사용자·정답·식당은 네 조건 모두 동일. 식당 정보의 형식만 바꾼다.

  C0  Yelp 표기 / 미국 좌표   기준선
  C1  구글 표기 / 미국 좌표   표기 불일치만
  C2  Yelp 표기 / 서울 좌표   분포 이탈만
  C3  구글 표기 / 서울 좌표   현재 서비스 상태

조건마다 측정:
  - RMSE/MAE (개인화)            : mu + b_u + b_i + p_u·q_i
  - RMSE (콜드스타트)            : mu + b_i   → 같은 표본에서 "개인화 이득"을 계산
  - ||q_i|| 평균, 중심화 노름     : 모든 식당 공통 성분을 뺀 노름 (공통 오프셋 가설 확인)
  - 커버리지 2종                  : (노름 기준) 임베딩 노름 상위 1% 행에 닿는 비율 — 이전 수치와 같은 정의
                                    (어휘 기준) C0 식당에서 나온 토큰 집합에 속하는 비율
C0 대비:
  - ΔRMSE 의 사용자 단위 부트스트랩 95% 신뢰구간
  - 예측별 제곱오차 대응 t-검정
  - 사용자별 정답 5개에 대한 예측 순위 상관(스피어만) 평균

사용:
  python exp2_shift.py --data ./data --ckpt ../backend/item_encoder.pt --n-users 1000 --n-history 50
"""
import argparse
import json
import os
import sys
from dataclasses import replace

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "backend"))
sys.path.insert(0, HERE)
from predictor import RatingPredictor, PredictorConfig, _build_item_tokens, _stable_hash  # noqa: E402
from transforms import CONDITIONS                                                         # noqa: E402
from exp1_baseline import (split_user, build_history, metrics, select_users,              # noqa: E402
                           N_HISTORY)


def coverage_norm(rp, places, pct=99):
    """이전 정의: 임베딩 행 노름이 상위 (100-pct)% 인 행에 닿는 토큰 비율."""
    E = rp.enc.emb.weight.detach().cpu().numpy()
    norms = np.linalg.norm(E, axis=1)
    thr = np.percentile(norms, pct)
    hit = tot = 0
    for p in places:
        for t in _build_item_tokens(p, rp.max_tokens):
            tot += 1
            hit += norms[_stable_hash(t) % rp.hash_dim] > thr
    return hit / tot if tot else 0.0


def coverage_vocab(rp, places, vocab):
    """C0 식당 토큰 집합(학습 어휘 근사)에 속하는 토큰 비율."""
    hit = tot = 0
    for p in places:
        for t in _build_item_tokens(p, rp.max_tokens):
            tot += 1
            hit += t in vocab
    return hit / tot if tot else 0.0


def qnorm_stats(rp, places):
    Q = np.stack([rp.encode_item(p, enable_cache=False)[0] for p in places])
    n = np.linalg.norm(Q, axis=1)
    nc = np.linalg.norm(Q - Q.mean(axis=0, keepdims=True), axis=1)
    return float(n.mean()), float(n.std()), float(nc.mean())


def spearman(a, b):
    ra = np.argsort(np.argsort(a)).astype(float)
    rb = np.argsort(np.argsort(b)).astype(float)
    if ra.std() == 0 or rb.std() == 0:
        return np.nan
    return float(np.corrcoef(ra, rb)[0, 1])


def user_rmse_parts(pu):
    """사용자별 (제곱오차 합, 개수) — 부트스트랩용."""
    out = {}
    for uid, d in pu.items():
        e = (np.asarray(d["pred"]) - np.asarray(d["true"])) ** 2
        out[uid] = (float(e.sum()), len(e))
    return out


def bootstrap_delta(pu_base, pu_x, n_boot=2000, seed=0):
    """ΔRMSE = RMSE(x) - RMSE(base), 사용자 단위 재표집 95% CI."""
    common = [u for u in pu_base if u in pu_x]
    A, B = user_rmse_parts(pu_base), user_rmse_parts(pu_x)
    sa = np.array([A[u][0] for u in common]); na = np.array([A[u][1] for u in common])
    sb = np.array([B[u][0] for u in common]); nb = np.array([B[u][1] for u in common])
    rng = np.random.default_rng(seed)
    deltas = np.empty(n_boot)
    for i in range(n_boot):
        idx = rng.integers(0, len(common), len(common))
        deltas[i] = np.sqrt(sb[idx].sum() / nb[idx].sum()) - np.sqrt(sa[idx].sum() / na[idx].sum())
    point = np.sqrt(sb.sum() / nb.sum()) - np.sqrt(sa.sum() / na.sum())
    lo, hi = np.percentile(deltas, [2.5, 97.5])
    return {"delta": float(point), "ci95": [float(lo), float(hi)]}


def paired_t(pu_base, pu_x):
    from scipy.stats import ttest_rel
    ea, eb = [], []
    for uid, d in pu_base.items():
        if uid not in pu_x:
            continue
        for pa, pb, t in zip(d["pred"], pu_x[uid]["pred"], d["true"]):
            ea.append((pa - t) ** 2)
            eb.append((pb - t) ** 2)
    r = ttest_rel(eb, ea)
    return {"t": float(r.statistic), "p": float(r.pvalue)}


def rank_agreement(pu_base, pu_x):
    vals = [spearman(d["pred"], pu_x[u]["pred"]) for u, d in pu_base.items()
            if u in pu_x and len(d["pred"]) >= 3]
    vals = [v for v in vals if not np.isnan(v)]
    return float(np.mean(vals)) if vals else float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="./data")
    ap.add_argument("--ckpt", default="../backend/item_encoder.pt")
    ap.add_argument("--n-users", type=int, default=1000)
    ap.add_argument("--n-history", type=int, default=N_HISTORY)
    ap.add_argument("--sample", type=int, default=500, help="노름 계산에 쓸 식당 수")
    ap.add_argument("--out", default="./results/exp2.json")
    args = ap.parse_args()

    businesses = json.load(open(os.path.join(args.data, "businesses.json"), encoding="utf-8"))
    users = json.load(open(os.path.join(args.data, "users.json"), encoding="utf-8"))
    rp = RatingPredictor(args.ckpt, device="cpu")
    cfg = PredictorConfig(fit_N=args.n_history)
    cfg_fb = replace(cfg, min_history=10**9)
    nh = args.n_history
    uids = select_users(users, args.n_users, nh)

    # 평가에 실제로 쓰이는 식당만 (변형 비용 절약 + 커버리지 계산 대상)
    used = set()
    for u in uids:
        sp = split_user(users[u], nh)
        if sp:
            used |= {r["business_id"] for r in sp[0] + sp[1]}
    base_places = {b: businesses[b] for b in used if b in businesses}
    vocab = {t for p in base_places.values() for t in _build_item_tokens(p, rp.max_tokens)}
    sample_ids = sorted(base_places)[: args.sample]

    print(f"실험 2 — 이식 손실 분해  (평가 {len(uids):,}명, 식당 {len(base_places):,}개, "
          f"n_history=fit_N={nh})\n")
    hdr = f"{'조건':5} {'RMSE':>7} {'RMSE_fb':>8} {'개인화이득':>9} {'||q||':>7} {'중심화':>7} {'커버(노름)':>9} {'커버(어휘)':>9}"
    print(hdr); print("-" * len(hdr))

    results, per_user, per_user_fb = {}, {}, {}
    for cname, transform in CONDITIONS.items():
        bt = {bid: transform(p) for bid, p in base_places.items()}
        rp._cache = {}   # 조건마다 캐시 초기화 (business_id 키라 안 비우면 C0 임베딩 재사용됨)

        preds, trues, fb_preds, pu, pu_fb = [], [], [], {}, {}
        for uid in uids:
            sp = split_user(users[uid], nh)
            if sp is None:
                continue
            hist_rows, test_rows = sp
            history = build_history(hist_rows, bt)
            if len(history) < nh:
                continue
            up, ufb, ut = [], [], []
            for tr in test_rows:
                place = bt.get(tr["business_id"])
                if place is None:
                    continue
                up.append(rp.predict_rating(history, place, cfg)["pred_rating"])
                ufb.append(rp.predict_rating(history, place, cfg_fb)["pred_rating"])
                ut.append(tr["rating"])
            preds += up; fb_preds += ufb; trues += ut
            pu[uid] = {"pred": up, "true": ut}
            pu_fb[uid] = {"pred": ufb, "true": ut}

        m = metrics(preds, trues)
        m_fb = metrics(fb_preds, trues)
        places_all = list(bt.values())
        qm, qs, qc = qnorm_stats(rp, [bt[b] for b in sample_ids])
        m.update({
            "RMSE_fallback": m_fb["RMSE"],
            "personalization_gain": m_fb["RMSE"] - m["RMSE"],
            "q_norm_mean": qm, "q_norm_std": qs, "q_norm_centered": qc,
            "coverage_norm": coverage_norm(rp, places_all),
            "coverage_vocab": coverage_vocab(rp, places_all, vocab),
        })
        results[cname], per_user[cname], per_user_fb[cname] = m, pu, pu_fb
        print(f"{cname:5} {m['RMSE']:7.4f} {m['RMSE_fallback']:8.4f} {m['personalization_gain']:+9.4f} "
              f"{qm:7.2f} {qc:7.2f} {m['coverage_norm']*100:8.1f}% {m['coverage_vocab']*100:8.1f}%")

    print("\n=== C0 대비 (개인화 예측 기준) ===")
    c0_gain = results["C0"]["personalization_gain"]
    comp = {}
    for c in ["C1", "C2", "C3"]:
        bd = bootstrap_delta(per_user["C0"], per_user[c])
        pt = paired_t(per_user["C0"], per_user[c])
        ra = rank_agreement(per_user["C0"], per_user[c])
        share = bd["delta"] / c0_gain if c0_gain > 0 else float("nan")
        comp[c] = {**bd, "paired_t": pt, "rank_spearman_vs_C0": ra, "loss_over_C0_gain": share}
        print(f"  {c}: ΔRMSE {bd['delta']:+.4f}  95%CI [{bd['ci95'][0]:+.4f}, {bd['ci95'][1]:+.4f}]  "
              f"p={pt['p']:.3g}  순위상관 {ra:.3f}  손실/개인화이득 {share*100:.0f}%")
    results["vs_C0"] = comp

    print("\n읽는 법:")
    print("  - CI 가 0 을 포함하지 않으면 그 조건의 악화는 표본 노이즈가 아니다.")
    print("  - '손실/개인화이득' 이 클수록 이식 결함이 개인화 효과를 많이 잠식한 것.")
    print("  - ||q|| 는 크게 늘었는데 중심화 노름이 비슷하면, 공통 오프셋이 더해진 것(릿지가 흡수 가능).")

    os.makedirs(os.path.dirname(args.out) or ".", exist_ok=True)
    json.dump(results, open(args.out, "w"), indent=2)
    print(f"\n저장: {args.out}")


if __name__ == "__main__":
    main()
