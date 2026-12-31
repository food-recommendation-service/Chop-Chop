"""
후보를 15곳으로 줄이는 방법 비교. LLM을 부르지 않는다.

  python 3_compare_reduction.py            가중치를 tune에서 고르고 결과만 본다
  python 3_compare_reduction.py --final    고른 설정을 eval에서 확인한다. 마지막에 한 번만

지표: 15곳으로 줄인 뒤 정답이 남아 있는 비율 (수집에서 빠진 경우도 실패로 센다)
"""
import argparse
import hashlib
import json
import math
import os

import numpy as np

from common import read_jsonl, situation_sentences

K, THRESHOLD = 15, 0.15


class Embedder:
    def __init__(self, name):
        self.dummy = name == "dummy"       # 코드 점검용. 단어가 겹치는 정도만 본다
        if not self.dummy:
            from sentence_transformers import SentenceTransformer
            self.model = SentenceTransformer(name)

    def __call__(self, texts):
        if not texts:
            return np.zeros((0, 1))
        if self.dummy:
            v = np.zeros((len(texts), 512))
            for i, t in enumerate(texts):
                for w in t.lower().split():
                    v[i, int(hashlib.md5(w.encode()).hexdigest(), 16) % 512] += 1
            return v / np.maximum(np.linalg.norm(v, axis=1, keepdims=True), 1e-9)
        return self.model.encode(texts, normalize_embeddings=True, batch_size=256, show_progress_bar=False)


def features(rows, emb):
    out = []
    for i, r in enumerate(rows, 1):
        q = emb([r["query"]])[0]
        docs = emb([f'{c["name"]} {" ".join(c["reviews"])}' for c in r["candidates"]]) @ q
        sents, owner = [], []
        for j, c in enumerate(r["candidates"]):
            for s in situation_sentences(" ".join(c["reviews"])):
                sents.append(s[:300])
                owner.append(j)
        cue = np.zeros(len(docs))          # 상황 문장이 없는 식당은 0
        if sents:
            np.maximum.at(cue, np.array(owner), emb(sents) @ q)
        n = np.array([c["count"] for c in r["candidates"]], float)
        out.append({
            "hit": np.array([c["id"] == r["target"] for c in r["candidates"]]),
            "doc": docs, "cue": cue,
            "stars": np.array([c["stars"] for c in r["candidates"]]) / 5,
            "pop": np.minimum(np.log10(n + 1) / 4, 1),
            "trust": np.minimum(np.array([len(c["reviews"]) for c in r["candidates"]]) / 5, 1)})
        if i % 50 == 0:
            print(f"  임베딩 {i}명", flush=True)
    return out


def survive(feats, w_sim, sim, threshold=None):
    """유사도 비중만 바꾸고, 나머지는 별점:인기:신뢰도 = 20:15:5 비율을 지킨다."""
    res = []
    for f in feats:
        rest = (0.20 * f["stars"] + 0.15 * f["pop"] + 0.05 * f["trust"]) / 0.40
        score = w_sim * f[sim] + (1 - w_sim) * rest
        if threshold is not None:          # 기준 미달은 뒤로 보내고, 모자라면 채운다
            score = score - 10 * (f[sim] < threshold)
        res.append(bool(f["hit"][np.argsort(-score, kind="stable")[:K]].any()))
    return np.array(res)


def report(name, x, base):
    rng = np.random.default_rng(0)
    d = x.astype(float) - base.astype(float)
    ci = np.percentile(d[rng.integers(0, len(d), (5000, len(d)))].mean(1), [2.5, 97.5])
    up, down = int((x & ~base).sum()), int((~x & base).sum())
    n = up + down                          # McNemar 정확 검정
    p = min(1.0, 2 * sum(math.comb(n, k) for k in range(min(up, down) + 1)) / 2 ** n) if n else 1.0
    print(f"{name:<34}{x.mean():>7.1%}   {d.mean():+.1%} ({ci[0]:+.1%} ~ {ci[1]:+.1%})  p={p:.3f}")
    return {"name": name, "survival": x.mean(), "diff": d.mean(), "ci": ci.tolist(), "p": p}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="./out")
    ap.add_argument("--model", default="all-MiniLM-L6-v2")
    ap.add_argument("--final", action="store_true")
    a = ap.parse_args()
    emb = Embedder(a.model)
    grid = [i / 10 for i in range(11)]
    chosen_path = os.path.join(a.out, "chosen.json")

    if a.final:
        chosen = json.load(open(chosen_path, encoding="utf8"))
    else:
        tune = features(read_jsonl(os.path.join(a.out, "tune_q.jsonl")), emb)
        print(f"\n[tune {len(tune)}명] 유사도 비중별 정답이 남는 비율")
        print("비중      " + "".join(f"{w:>7}" for w in grid))
        chosen = {}
        for sim, label in (("doc", "리뷰 전체"), ("cue", "상황 문장")):
            s = [survive(tune, w, sim).mean() for w in grid]
            print(f"{label}  " + "".join(f"{x:>7.1%}" for x in s))
            chosen[sim] = grid[int(np.argmax(s))]
        json.dump(chosen, open(chosen_path, "w", encoding="utf8"))
        print(f"\n고른 비중: {chosen}\n이대로 확정하면 --final 로 eval을 한 번만 돌리세요.")
        return

    rows = read_jsonl(os.path.join(a.out, "eval_q.jsonl"))
    feats = features(rows, emb)
    print(f"\n[eval {len(feats)}명] 괄호는 지금 방식과의 차이, 95% 신뢰구간")
    base = survive(feats, 0.6, "doc", THRESHOLD)
    print(f"{'무작위 15곳':<34}{np.mean([f['hit'].any() * min(1, K / len(f['hit'])) for f in feats]):>7.1%}")
    result = [report("지금 방식 (리뷰 유사도 0.6)", base, base),
              report("유사도 제거", survive(feats, 0.0, "doc"), base),
              report(f"리뷰 유사도, 비중 조정 ({chosen['doc']})", survive(feats, chosen["doc"], "doc"), base),
              report(f"상황 문장 유사도 ({chosen['cue']})", survive(feats, chosen["cue"], "cue"), base)]
    json.dump(result, open(os.path.join(a.out, "result.json"), "w", encoding="utf8"),
              ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
