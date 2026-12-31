"""
정답 리뷰에서 상황만 뽑아 검색 문장을 만든다. 답변은 저장해 두고 다시 쓴다.

  export GEMINI_API_KEY=...      (PowerShell: $env:GEMINI_API_KEY="...")
  python 2_make_queries.py
"""
import argparse
import json
import os
import re
import time

from common import read_jsonl, write_jsonl

PROMPT = '''You will read a restaurant review. Write ONE short search query (max 15 words) that this reviewer
might have typed BEFORE choosing where to eat, describing ONLY the situation:
who they were with, the occasion, and purpose or time constraints.

Strict rules:
- Do NOT mention any food, dish, drink, cuisine, restaurant type, restaurant name, place name, price, or quality.
- Do NOT copy distinctive phrases from the review.
- If the review has no clear situation, return "NONE".

Return JSON only: {{"query": "..."}}

Review:
"""{review}"""'''
FOOD = set("food pizza burger sushi taco tacos steak seafood chicken bbq pasta noodle noodles ramen coffee "
           "beer wine cocktail cocktails dessert brunch breakfast bar cafe bakery cheap expensive affordable "
           "italian mexican chinese japanese thai indian korean vegan vegetarian".split())
COMMON = set("restaurants restaurant and food the of".split())


def leaks(query, row):
    """정답 식당의 이름이나 종류를 짐작하게 하는 단어가 있으면 버린다."""
    words = set(re.findall(r"[a-z]+", query.lower()))
    name = next((c["name"] for c in row["candidates"] if c["id"] == row["target"]), "")
    clue = set(re.findall(r"[a-z]{4,}", (name + " " + row["target_categories"]).lower()))
    return bool(words & (FOOD | (clue - COMMON)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="./out")
    ap.add_argument("--model", default="gemini-3.5-flash")
    a = ap.parse_args()
    from google import genai
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    cache_path = os.path.join(a.out, "query_cache.json")
    cache = json.load(open(cache_path, encoding="utf8")) if os.path.exists(cache_path) else {}

    def ask(row):
        if row["user"] in cache:
            return cache[row["user"]]
        prompt = PROMPT.format(review=row["target_review"][:2000])
        for attempt in range(5):
            try:
                r = client.models.generate_content(
                    model=a.model, contents=prompt,
                    config={"temperature": 0, "response_mime_type": "application/json"})
                cache[row["user"]] = json.loads(r.text)["query"].strip()
                json.dump(cache, open(cache_path, "w", encoding="utf8"), ensure_ascii=False)
                return cache[row["user"]]
            except Exception as e:  # 호출 한도나 일시 오류
                print(f"  다시 시도 {attempt + 1}/5: {str(e)[:120]}")
                time.sleep(2 ** attempt * 3)
        return None

    for name in ("tune", "eval"):
        rows, none, leak = [], 0, 0
        for i, row in enumerate(read_jsonl(os.path.join(a.out, f"{name}.jsonl")), 1):
            q = ask(row)
            if not q or q.upper() == "NONE":
                none += 1
            elif leaks(q, row):
                leak += 1
            else:
                rows.append(dict(row, query=q))
            if i % 50 == 0:
                print(f"  {name} {i}명")
        write_jsonl(os.path.join(a.out, f"{name}_q.jsonl"), rows)
        print(f"{name}: 사용 {len(rows)}명 (상황 없음·실패 {none}, 정답 단서 {leak} 제외)")


if __name__ == "__main__":
    main()
