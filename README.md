# 가성비라고 물으면 — 아기·아동 용품 GenRank 질문 지도

GenRank.com 공개 API v2(2026-12-20 주, 방법론 v7.2)로 만든 정적 웹사이트입니다.

**한 줄:** 아기·아동 용품 12개 카테고리에서 GenRank.com에 **“가장 좋은 ○○”**이라고 물었을 때의 1위와 **“가성비 좋은 ○○”**이라고 물었을 때의 1위를 나란히 놓았습니다. 19쌍 가운데 **13쌍에서 1위 브랜드가 달랐습니다**.

- 배포 주소: https://carghdbs-ui.github.io/genrank-gasungbi/
- 소스: 이 저장소 (`build.py` 가 `data/` 의 API 응답 스냅샷을 읽어 `docs/` 를 만듭니다)

## 누가, 언제, 왜 여는가

- **누가:** 아기·아동 용품을 사기 직전의 부모.
- **언제:** 장바구니에 담기 전 밤, “가성비 좋은 걸로 사자”는 말이 나온 순간.
- **무엇을 하나:** 카테고리(기저귀·유모차·장난감…)를 고르면 “정석” 질문 1위와 “가성비” 질문 1위를 나란히 보여 줍니다. 두 1위가 다르면 “1위 바뀜”, 같으면 “같은 브랜드”로 표시합니다. 질문 하나를 누르면 상위 10개와 언급 수(24개 답변 중 몇 개가 그 브랜드를 불렀는지), 같은 카테고리의 다른 질문(같은 물건도 이렇게 물으면 1위가 이렇다)을 봅니다.

## 이 데이터로 찾은 것 (2026-12-20 주)

- “가성비” 질문과 대응하는 “정석” 질문 19쌍 가운데 **13쌍**에서 1위 브랜드가 바뀜
  (기저귀: 하기스 → 보솜이, 유모차: 조이 아이스핀 360 → 리안 솔로, 아동복: 베베드피노 → 탑텐키즈, 장난감: 레고 → 다이소, 베이비 모니터: eufy E21 → TP-Link Tapo C210 …)
- “가성비”라고 물었는데 1위가 그대로인 쌍도 6쌍 (유아 가구: 이케아 → 이케아, 수유용품: 마더스베이비 → 마더스베이비, 튜브형 카시트: Joie Duallo → Joie Duallo …)
- 이번 주(12-20)에 카테고리 1위가 바뀐 곳: 아동 도서, 보드게임 및 퍼즐, 교육용 및 STEM 완구, 유아 가구 및 아침대, 장난감, 기저귀 및 물티슈 등 (첫 화면에 자동 표시)

## 계산 방법

| 값 | 계산 |
| --- | --- |
| 가중 언급률 | `/questions/results` 의 `cells_4w` 에서 AI별 `mentions ÷ trials` × AI 가중치(`/models`)를 더해 가중치×시행 수 합으로 나눈 값 |
| 언급 N/24 | 6개 AI 서비스 × 4주 = 최대 24개 답변 중 그 브랜드가 나온 답의 수 (`mentions` 합) |
| 평균 순위 | 답변 안에서 그 브랜드가 나온 순서의 가중 평균 |
| 1위 바뀜 | “가성비” 질문 1위와 짝지은 “정석” 질문 1위의 브랜드 첫 낱말이 다르면 바뀜 |

**GenRank.com의 공식 점수·발표가 아닙니다.** 화면의 순위·언급 수는 저희가 API 응답에서 다시 계산한 값이고, 각 질문·브랜드 이름에는 GenRank.com 원래 페이지로 가는 링크가 붙어 있습니다.

## 쓴 GenRank.com API v2 경로 (모두 GET, `language=ko`)

- `GET /categories` — 아기·아동 관련 카테고리 19개 추출
- `GET /categories/{key}/questions` — 카테고리별 질문 168개
- `GET /questions/results?slugs=…` (50개씩) — 질문별 4주 `cells_4w`·엔티티·모델 가중치
- `GET /categories/{key}/rankings?limit=30` — 카테고리 순위와 지난주 대비(`previous_rank`)
- `GET /models`, `GET /runs` — 가중치·측정 주 확인

API 키는 환경변수 `GENRANK_API_KEY` 로만 읽습니다. 저장소에 키를 넣지 않았고, 브라우저에서 API를 호출하지 않습니다(정적 스냅샷만 내려받습니다).

## 파일 구조

```
README.md
build.py          # data/ -> docs/ 정적 사이트 생성 (Python 3 + Pillow)
prepare_data.py   # ../work 원본 -> data/ 압축 스냅샷 (개발용 보조)
fetch_data.py     # GenRank API -> data/ 갱신
data/             # 2026-12-20 주 API 응답 스냅샷 (categories, questions_top, cat_rank, models, runs)
docs/             # 배포되는 정적 사이트 (index, c/, vs/, q/, compare, questions, about, og/, assets/, sitemap.xml, robots.txt)
```

## 실행 / 갱신

```bash
pip install pillow
python3 build.py                    # docs/ 재생성
GENRANK_API_KEY=grk_... python3 fetch_data.py && python3 build.py   # 새 측정 주 받아 갱신
python3 -m http.server -d docs 8000 # 로컬 확인
```

배포: GitHub Pages (branch `main`, folder `/docs`). 매주 일요일 00시(KST) 새 측정이 나오면 `fetch_data.py` → `build.py` → 커밋을 반복합니다.

## 화면

- `/` 첫 화면: “가성비라고 물으면, 1위가 바뀐다” + 바뀐 쌍 목록(각 질문의 GenRank.com 원문 링크 포함) + 질문·브랜드 검색 + 카테고리 18개 칩 + 이번 주 1위가 바뀐 카테고리
- `/age.html` 개월 수 필터: 아기 태어난 날을 넣으면 질문 문장에 적힌 나이(신생아·백일·돌·3세·5세·초등)로 이 시기에 맞는 질문만 모아 줍니다(브라우저에서만 계산)
- `/c/{key}.html` 카테고리 18개: 정석·가성비 대조, 카테고리 순위 상위 30(▲▼), 질문 목록
- `/vs/{key}.html` 가성비 대조 페이지 12개
- `/q/{slug}.html` 질문 168개: 상위 10개, 언급 N/24, 가중 언급률, 평균 순위, 짝 질문, 같은 카테고리 질문
- `/compare.html` 19쌍 대조표, `/questions.html` 질문 전체, `/about.html` 방법·출처·한계
- 각 대조 페이지의 “다음 할 일”: GenRank.com 질문 원문, 1위 브랜드 GenRank 페이지, 네이버에서 그 브랜드 가격 보기
- 화면 자료: `screens/01-home-mobile.png`, `02-vs-diaper-mobile.png`, `03-question-mobile.png`, `04-age-mobile.png`, `05-home-desktop.png`, `06-compare-desktop.png` (390×844 휴대폰 화면과 1280×720 데스크톱 화면)
- 페이지마다 GenRank.com 원래 질문·카테고리·브랜드 페이지로 링크, 측정 주 표기, `출처: GenRank.com`, 페이지별 title/description/og:image, sitemap.xml

## 변경 기록

- 2026-12-23 v2: 첫 화면 바뀐 쌍 목록에 질문별 GenRank.com 원문 링크 추가, 대조 페이지에 “다음 할 일”(GenRank 질문·브랜드 페이지, 네이버 가격 보기) 추가, `/age.html` 개월 수 필터 추가, 화면 자료(`screens/`) 추가. 언급 N/24 를 GenRank.com 페이지와 같게 고침(이번 패널 6개 AI의 4주 셀만 합산 — 퇴역 모델 셀 제외: 예 하기스 22/24).

## 한계와 안내

- 표본이 작습니다: 질문 하나의 수치는 4주 × 6곳 = 24개 답변에서 나옵니다. GenRank.com 질문 페이지도 “흐름만 참고하고 판단은 카테고리 랭킹으로 하라”고 안내합니다.
- AI가 추천한 순위는 품질이나 판매 순위가 아닙니다. 이 사이트는 브랜드를 평가·보증하지 않습니다.
- ‘짝짓기’(가성비 질문 ↔ 정석 질문)는 같은 카테고리 안에서 손으로 정한 편집 기준입니다(`build.py` 의 `PAIRS`).
- 만들기 도구: Claude(Anthropic)를 코드·문구·화면 설계와 검수에 썼습니다. 데이터는 GenRank.com API 원응답이며, 없는 데이터를 지어내지 않았습니다. 글꼴은 Noto Serif KR / Pretendard(웹폰트), 그림은 직접 생성한 PNG(og)입니다.
