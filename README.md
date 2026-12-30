<div align="center">

# Chop-Chop

"부모님 모시고 갈 조용한 곳"처럼 상황을 말하면<br />
근처 식당 3곳과 추천 이유를 알려주는 서비스

![Python](https://img.shields.io/badge/Python-24292f?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-24292f?style=flat-square&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-24292f?style=flat-square&logo=react&logoColor=white)
![PyTorch](https://img.shields.io/badge/PyTorch-24292f?style=flat-square&logo=pytorch&logoColor=white)
![Gemini API](https://img.shields.io/badge/Gemini_API-24292f?style=flat-square&logo=googlegemini&logoColor=white)
![Google Places](https://img.shields.io/badge/Google_Places-24292f?style=flat-square&logo=googlemaps&logoColor=white)

<a href="https://www.youtube.com/watch?v=xnaribUTMJU"><img src="https://img.youtube.com/vi/xnaribUTMJU/hqdefault.jpg" width="480" alt="Chop-Chop 시연 영상" /></a>

**[시연 영상](https://www.youtube.com/watch?v=xnaribUTMJU)** · **[논문 (KSC 2026)](https://drive.google.com/file/d/1cKNF9PayHIkkS7YF1T1bfldKXN1kU-vB/view?usp=sharing)** · **[실행 방법](#실행)**

</div>

---

지도 앱의 별점과 카테고리만으로는 "조용한지", "부모님과 가기 좋은지"를 알기 어렵습니다. Chop-Chop은 반경과 필수 조건으로 식당을 좁힌 뒤, LLM이 리뷰를 읽고 상황에 맞는 곳을 고릅니다.

## 추천 과정

<img src="docs/readme/architecture.png" alt="추천 과정: 수집, 조건 필터, 후보 축소, LLM 리랭킹, 개인화" />

| 단계 | 하는 일 | 코드 |
|---|---|---|
| 수집 | Google Places에서 식당을 실시간으로 검색 | [`recommender.py`](backend/recommender.py) |
| 조건 필터 | 반경 밖이거나 필수 조건에 확실히 맞지 않는 식당을 제외 | [`recommender.py`](backend/recommender.py) · [`mapping_utils.py`](backend/mapping_utils.py) |
| 후보 축소 | 유사도 60%, 별점 20%, 인기 15%, 리뷰 수 5%를 합산해 상위 15곳 선별 | [`recommender.py`](backend/recommender.py) |
| LLM 리랭킹 | 15곳을 한 번에 비교해 3곳과 이유를 생성. 실패하면 점수 순 상위 3곳 | [`llm_reranker.py`](backend/llm_reranker.py) |
| 개인화 | 내가 남긴 평점으로 예상 별점을 계산해 표시 | [`predictor.py`](backend/predictor.py) |

## 설계 의도

| 구조 | 이유 |
|---|---|
| LLM은 마지막에 한 번만 | 모든 식당을 LLM에 넣으면 느리고 비용이 큼. 계산이 싼 필터로 먼저 좁힘 |
| "없음"과 "정보 없음"을 구분 | 정보가 비어 있는 식당까지 제외하자 주차 조건에서 결과가 0개가 됨. 확실히 없는 경우에만 제외 |
| 개인화는 순위를 바꾸지 않음 | 별점 예측은 지금 상황을 모름. LLM은 선택, 개인화는 예상 별점으로 역할을 나눔 |
| 사용자별 재학습 없음 | 식당 인코더는 고정하고, 요청할 때 사용자의 평점 기록만으로 취향을 계산. 기록이 10개 미만이면 평균 기반 예측 |

## 논문으로 검증한 것

서비스에는 평점이 충분히 쌓이지 않아, Yelp 공개 데이터로 같은 구조를 만들어 실험했습니다. 결과는 **「식당 추천에서의 상황 질의 기반 LLM 선택 및 평점 기반 개인화 분석」**(KSC 2026)으로 발표했습니다.

| 구성 | 추천 3곳 적중 ↑ | 별점 오차 RMSE ↓ |
|---|:-:|:-:|
| **LLM은 선택, 개인화는 별점 (현재 구조)** | **0.251** | **1.031** |
| LLM 결과를 개인화로 재정렬 | 0.219 | 1.031 |
| LLM 제거 | 0.160 | 1.031 |
| 개인화 제거 | 0.251 | 1.094 |

- LLM과 개인화 중 하나라도 빼면 성능이 떨어짐
- 정답의 55%는 LLM에 가기 전, 후보를 15곳으로 줄이는 단계에서 빠짐. **다음에 고칠 곳은 LLM이 아니라 후보 축소 단계**

## 실행

Python 3.10 이상, Node.js, [Git LFS](https://git-lfs.com)가 필요합니다. 모델 파일(약 270MB)을 LFS로 받습니다.

```bash
git lfs install
git clone https://github.com/food-recommendation-service/Chop-Chop.git
cd Chop-Chop
```

**서버**

```bash
cd backend
python -m venv venv
source venv/bin/activate      # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env          # 키를 채운 뒤 실행
uvicorn main:app --reload
```

**화면** (새 터미널)

```bash
cd frontend
npm ci
cp .env.example .env          # 키를 채운 뒤 실행
npm start
```

`http://localhost:3000`에서 열립니다. Google Cloud에서 Places API (New)와 Maps JavaScript API를 켜야 합니다.

## 레포 구성

| 폴더 | 내용 |
|---|---|
| [`backend/`](backend) | FastAPI 서버, 추천 파이프라인, 별점 예측 모델 |
| [`frontend/`](frontend) | React 화면. 지도 검색, 추천 결과, 마이페이지 |
| [`experiments/`](experiments) | 별점 예측 모델의 개인화 효과와 Google 데이터 적용 실험 |

## 개발 흐름

PR을 열면 서버 검사와 화면 빌드가 돌고, Claude가 [리뷰 체크리스트](.claude/review-checklist.md)로 코드를 리뷰합니다. 댓글에 `@claude`를 부르면 다시 리뷰하거나 질문에 답합니다.

## 팀

| 이름 | 맡은 일 |
|---|---|
| 전준성 [@junsung-jeon](https://github.com/junsung-jeon) | 팀장. 추천 파이프라인, FastAPI 서버, React 화면, 로그인 · 검색 기록 |
| 유혜린 [@hyeren22](https://github.com/hyeren22) | Yelp 데이터 분석, 별점 예측 모델 |
| 이승훈 | LLM 모델 조사 |

<sub>2026.01 ~ 2026.03</sub>
