"""후보 축소 실험에서 같이 쓰는 함수."""
import json
import math
import re

SITUATION = re.compile(
    r"\b(husband|wife|boyfriend|girlfriend|fianc[eé]e?|spouse|partner|date night|first date|"
    r"kids?|children|toddler|baby|family|parents?|mom|mother|dad|father|grandm\w+|grandp\w+|in-laws|"
    r"friends?|co-?workers?|colleagues?|clients?|group of|party of|by myself|alone|solo|"
    r"birthday|anniversary|graduation|celebrat\w+|wedding|reunion|meeting|business (?:lunch|dinner)|"
    r"before (?:the|a) (?:show|game|movie|concert)|after work|lunch break|quick (?:bite|lunch)|"
    r"late[- ]night|out of town|visiting|vacation|road trip)\b", re.I)


def read_jsonl(path):
    with open(path, encoding="utf8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(path, rows):
    with open(path, "w", encoding="utf8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def haversine_km(lat1, lng1, lat2, lng2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    a = (math.sin((p2 - p1) / 2) ** 2
         + math.cos(p1) * math.cos(p2) * math.sin(math.radians(lng2 - lng1) / 2) ** 2)
    return 12742 * math.asin(math.sqrt(a))


def situation_sentences(text):
    """상황(누구와, 무슨 자리)이 드러난 문장만 남긴다."""
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if SITUATION.search(s)]
