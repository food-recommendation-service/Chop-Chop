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

**[시연 영상](https://www.youtube.com/watch?v=xnaribUTMJU)** · **[논문 (KSC 2026)](https://drive.google.com/file/d/1cKNF9PayHIkkS7YF1T1bfldKXN1kU-vB/view?usp=sharing)** · **[실행 방법](#실행)** · **[느낀 점](#느낀-점)**

</div>

---

## 어떤 서비스인가요

맛집을 찾을 때 우리는 "평점 4.5 이상 한식"보다 **"부모님 모시고 갈 조용한 곳"**을 떠올립니다. 그런데 지도 앱은 별점과 카테고리로만 찾을 수 있어서, 조용한지, 가족 식사에 맞는지는 리뷰를 하나씩 읽어야 압니다.

Chop-Chop은 그 일을 대신합니다. 반경과 필수 조건으로 식당을 좁히고, LLM이 리뷰를 읽어 상황에 맞는 3곳을 이유와 함께 알려줍니다.

| 이렇게 입력하면 | 이렇게 처리합니다 |
|---|---|
| 반경 2km | 거리를 직접 계산해 밖에 있는 식당을 제외 |
| 주차 가능 | 주차가 안 된다고 확인된 식당을 제외 |
| "부모님 모시고 갈 조용한 곳" | 리뷰와 의미를 비교해 후보를 고르고, LLM이 최종 3곳을 선택 |

<img src="docs/readme/screens.png" alt="로그인 화면과 검색 조건 입력 화면" />

### 주요 기능

- **상황으로 찾기**: 문장이나 키워드로 원하는 분위기를 말하면 됩니다
- **필수 조건**: 주차, 단체석, 예스키즈존, 매장 식사, 채식
- **추천 이유**: 3곳마다 왜 골랐는지 2~3문장으로 설명합니다
- **내 예상 별점**: 내가 남긴 별점을 바탕으로 이 식당에 몇 점을 줄지 예측합니다
- **마이페이지**: 지난 검색을 다시 보고 별점을 남기거나 기록을 지울 수 있습니다

## 추천 파이프라인

핵심은 **계산이 싼 필터로 먼저 좁히고, 비싼 LLM은 마지막 비교에만 쓰는 것**입니다.

<img src="docs/readme/architecture.png" alt="추천 과정: 수집, 조건 필터, 후보 축소, LLM 리랭킹, 개인화" />

### 1. 수집

카테고리와 입력 문장으로 검색어를 만들어 Google Places에서 식당을 찾습니다. 검색어 하나로는 60곳까지만 나와서, 여러 검색어의 결과를 중복 없이 합쳐 150곳 안팎을 모읍니다. 미리 저장해 둔 데이터가 아니라 요청할 때마다 새로 가져옵니다.

### 2. 조건 필터

반경 밖의 식당과 필수 조건에 맞지 않는 식당을 뺍니다. Google이 주는 정보는 비어 있을 때가 많아서 세 가지로 나눠 봅니다.

| 값 | 뜻 | 처리 |
|:-:|---|---|
| `1` | 있음 | 통과 |
| `0` | 없음 | 제외 |
| `-1` | 정보 없음 | 통과 |

### 3. 후보 축소

입력 문장과 식당 리뷰를 `ko-sroberta-multitask`로 임베딩해 의미가 얼마나 가까운지 계산합니다. 유사도가 0.15보다 낮으면 빼고, 나머지는 아래 점수로 상위 15곳을 고릅니다.

```
점수 = 0.60 × 리뷰 유사도 + 0.20 × 별점 + 0.15 × 인기 + 0.05 × 리뷰 수
```

인기는 리뷰 개수에 로그를 씌워, 리뷰가 수천 개인 유명 식당만 올라오지 않게 했습니다.

### 4. LLM 리랭킹

15곳의 이름, 평점, 주소, 리뷰를 Gemini에 한 번에 보여주고 3곳을 고르게 합니다. 하나씩 점수를 매기는 방식보다 호출이 적고, 식당끼리 비교할 수 있습니다. 답은 JSON으로 받습니다.

```json
{
  "top3": [
    { "rank": 1, "name": "식당명", "reason": "선정 이유 2~3문장" }
  ]
}
```

호출이 실패하거나 형식이 깨지면 3단계 점수 순으로 3곳을 보여줘, 서비스가 멈추지 않습니다.

### 5. 개인화

고른 3곳에 **내가 줄 것 같은 별점**을 붙입니다. 순서는 바꾸지 않습니다.

```
예상 별점 = 전체 평균 + 식당 편향 + 내 편향 + (내 취향 · 식당 특성)
```

- 식당 특성은 Yelp 리뷰로 학습한 인코더가 256차원 벡터로 만듭니다
- 내 취향은 최근 별점으로 릿지 회귀를 풀어 요청할 때마다 계산합니다. 사용자마다 모델을 다시 학습하지 않습니다
- 최근에 남긴 별점일수록 크게 반영합니다
- 별점이 10개보다 적으면 전체 평균과 식당 편향만으로 예측합니다

## 만들면서 부딪힌 문제

<details open>
<summary><b>주차 조건을 켜면 식당이 모두 사라졌다</b></summary>

<br />

- **문제**: 필수 조건을 선택하면 결과가 0개가 되는 경우가 있었습니다
- **원인**: 주차 정보가 비어 있는 식당까지 "주차 불가"로 처리하고 있었습니다
- **해결**: "없음"과 "정보 없음"을 나누고, 확실히 없는 곳만 제외했습니다. 단계마다 몇 곳이 왜 빠졌는지 로그도 남겼습니다
- **결과**: 정보가 부족한 식당도 후보로 남고, 특정 식당이 빠진 이유를 바로 찾을 수 있게 됐습니다. 이 규칙은 [테스트](backend/tests/test_mapping_utils.py)로도 확인합니다

</details>

<details open>
<summary><b>개인화를 넣었더니 예측이 더 나빠졌다</b></summary>

<br />

- **문제**: 취향 벡터까지 쓴 모델의 오차(RMSE 1.093)가, 사용자가 후한지 박한지만 반영한 단순한 모델(1.058)보다 컸습니다
- **원인**: 별점 50개로 취향 값 256개를 추정하다 보니 과적합됐습니다
- **해결**: 취향 벡터에만 정규화를 10배 강하게 걸었습니다
- **결과**: 오차가 1.044로 줄어 비교한 모델 중 가장 정확해졌습니다 (1,000명 평가). 서비스 코드에는 아직 반영하기 전입니다

</details>

<details open>
<summary><b>LLM이 식당 이름을 조금 다르게 답했다</b></summary>

<br />

- **문제**: LLM이 돌려준 이름이 원래 이름과 조금만 달라도 좌표와 주소를 찾을 수 없습니다
- **해결**: 이름이 가장 비슷한 후보를 찾아 원래 정보와 연결했습니다
- **남은 일**: 비슷한 이름이 없을 때 첫 번째 후보로 연결되는 문제가 있어, 이름 대신 후보 번호로 답하게 바꿀 예정입니다

</details>

## 논문으로 검증하기

서비스를 만들고 나니 두 가지가 궁금했습니다. **좋은 식당은 어느 단계에서 놓칠까? 개인화를 순위에 섞으면 더 좋아질까?** 서비스에는 별점이 충분히 쌓이지 않아서, Yelp 공개 데이터로 같은 구조를 만들어 실험했습니다.

> 전준성, 유혜린, 박동현. **「식당 추천에서의 상황 질의 기반 LLM 선택 및 평점 기반 개인화 분석」** KSC 2026. [논문 보기](https://drive.google.com/file/d/1cKNF9PayHIkkS7YF1T1bfldKXN1kU-vB/view?usp=sharing)

**어떻게 평가했나**: 리뷰에서 동행자와 목적만 뽑아 질의를 만들고, 그 사람이 실제로 가서 높게 평가한 식당 1곳을 정답으로 삼았습니다. 정답이 새지 않도록 질의 30일 전까지 다른 사람이 쓴 리뷰만 LLM에 보여줬습니다. 사용자 219명으로 평가했습니다.

### 발견 1. 병목은 LLM이 아니라 그 앞이었다

<img src="docs/readme/bottleneck.png" alt="정답 식당이 남아 있는 비율: 후보 수집 후 92.7%, 후보 축소 후 45.2%, LLM 선택 후 25.1%" />

정답이 들어 있는 15곳을 주면 LLM은 40.6%에서 정답을 3곳 안에 골랐습니다. 별점순(26.9%)보다 뚜렷하게 높습니다. 그런데 정답의 절반 이상은 그 15곳에 들지도 못했습니다.

### 발견 2. LLM과 개인화는 섞지 말고 나눠야 했다

| 구성 | 3곳 적중 (Hit@3) ↑ | 별점 오차 (RMSE) ↓ |
|---|:-:|:-:|
| **LLM은 선택, 개인화는 별점 (현재 구조)** | **0.251** | **1.031** |
| LLM 결과를 개인화로 재정렬 | 0.219 | 1.031 |
| LLM 제거 | 0.160 | 1.031 |
| 개인화 제거 | 0.251 | 1.094 |

LLM을 빼면 선택이, 개인화를 빼면 별점 예측이 나빠졌습니다. 개인화로 순서를 다시 매기면 적중률이 낮아지는 경향이 있었는데, 취향은 알아도 **지금 누구와 가는지는 모르기 때문**으로 보입니다.

<sub>논문 실험은 Yelp 영어 데이터와 영어 임베딩 모델을 썼습니다. 서비스 환경에서의 성능과는 다를 수 있습니다.</sub>

## 다음에 할 일

- [ ] **후보 축소 개선**: 요청에 따라 "분위기 중심", "평점 중심"처럼 가중치를 다르게 적용
- [ ] **다시 찾는 추천**: 후보가 요청과 맞지 않으면 원인을 보고 검색어를 바꿔 다시 탐색. 사용자가 정한 반경과 필수 조건은 바꾸지 않음
- [ ] **되묻기**: 조건에 맞는 곳이 없으면 조건을 몰래 풀지 않고 사용자에게 물어보기
- [ ] 논문에서 찾은 정규화 설정을 서비스에 반영

## 느낀 점

**전준성**

> 처음에는 LLM만 잘 쓰면 추천이 좋아질 줄 알았습니다. 그런데 단계별로 재보니 정답의 절반 이상이 LLM에 닿기도 전에 사라지고 있었습니다. 결과가 아쉬울 때 눈에 띄는 모델부터 바꾸기보다, 어디서 틀리는지 먼저 재봐야 한다는 걸 배웠습니다.
>
> 비어 있는 값 하나를 잘못 다루면 식당이 전부 사라진다는 것도, 더 복잡한 모델이 단순한 모델보다 못할 수 있다는 것도 직접 겪고 나서야 알았습니다. 서비스를 만들며 생긴 질문을 논문까지 이어간 것이 가장 기억에 남습니다.

## 기술 스택

| 구분 | 사용한 것 |
|---|---|
| 화면 | React, Google Maps JavaScript API, Axios |
| 서버 | FastAPI, SQLAlchemy, SQLite, JWT 쿠키 로그인 |
| 추천 | Sentence-Transformers (`ko-sroberta-multitask`), Gemini |
| 개인화 | PyTorch 식당 인코더, 릿지 회귀 (NumPy) |
| 데이터 | Google Places API (New), Yelp Open Dataset |

<details>
<summary><b>API</b></summary>

<br />

| 메서드 | 경로 | 하는 일 |
|---|---|---|
| `POST` | `/register` · `/login` · `/logout` | 회원가입, 로그인, 로그아웃 |
| `GET` | `/me` | 로그인한 사용자 확인 |
| `POST` | `/recommend` | 조건과 문장으로 식당 3곳 추천 |
| `POST` | `/suggest` | 추천한 식당의 내 예상 별점 |
| `POST` | `/rate` | 별점 남기기 (1~5) |
| `GET` | `/my-logs` | 내 검색 기록과 별점 |
| `DELETE` | `/my-logs/{log_id}` | 검색 기록 삭제 |

</details>

<details>
<summary><b>데이터베이스</b></summary>

<br />

```mermaid
erDiagram
    users ||--o{ search_logs : "검색"
    users ||--o{ restaurant_ratings : "평가"
    search_logs ||--o{ restaurant_ratings : "추천 결과"
    users {
        int id PK
        string username
        string hashed_password
    }
    search_logs {
        int id PK
        int user_id FK
        datetime searched_at
        float radius_km
        string user_detail
        string stores
    }
    restaurant_ratings {
        int id PK
        int user_id FK
        int search_log_id FK
        string restaurant_name
        int rating
    }
```

</details>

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

<sub>서비스 개발 2026.01 ~ 2026.03 · 논문 2026.09 ~ 2026.12</sub>
