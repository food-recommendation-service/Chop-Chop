# 후보 축소 개선 실험

논문에서 정답의 55%가 "15곳으로 줄이는 단계"까지 오며 사라졌습니다. 이 단계를 고치는 실험입니다. 질의를 만들 때만 LLM을 부르고, 비교할 때는 부르지 않습니다.

## 준비

- `experiments/data/` 에 `businesses.json`, `users.json` (`preprocess.py` 의 결과)
- `experiments/yelp/` 에 Yelp Open Dataset 의 `yelp_academic_dataset_business.json`, `yelp_academic_dataset_review.json`
- `pip install sentence-transformers google-genai numpy`

## 실행

```bash
cd experiments/retrieval
python 1_build_dataset.py --yelp ../yelp --data ../data
python 2_make_queries.py            # GEMINI_API_KEY 필요
python 3_compare_reduction.py       # tune 사용자로 비중 고르기
python 3_compare_reduction.py --final   # eval 사용자로 마지막 확인, 한 번만
```

## 비교하는 방법

| 방법 | 내용 |
|---|---|
| 지금 방식 | 리뷰 10건 전체와 질의의 유사도 60% + 별점, 인기, 리뷰 수 |
| 유사도 제거 | 별점, 인기, 리뷰 수만 |
| 비중 조정 | 유사도 비중을 tune 사용자로 선택 |
| 상황 문장 유사도 | "남편과", "생일"처럼 상황이 드러난 문장만 골라 가장 비슷한 문장으로 계산 |

## 논문 실험과 다른 점

- 표본과 질의를 새로 만들어 숫자가 논문(45.2%)과 다를 수 있습니다. 그래서 지금 방식도 같은 데이터에서 다시 잽니다
- 후보의 별점과 리뷰 수를 질의 시점 30일 전까지의 리뷰로 다시 계산해, 미래 정보가 들어가지 않습니다
- 가중치를 고르는 사용자와 평가하는 사용자가 겹치지 않습니다
