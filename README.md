# 가성비라고 물으면 — 아기·아동 용품 GenRank 질문 지도

[![Weekly data refresh](https://github.com/carghdbs-ui/genrank-gasungbi/actions/workflows/weekly-refresh.yml/badge.svg)](https://github.com/carghdbs-ui/genrank-gasungbi/actions/workflows/weekly-refresh.yml)
[![Live site](https://img.shields.io/badge/site-carghdbs--ui.github.io%2Fgenrank--gasungbi-b4441f)](https://carghdbs-ui.github.io/genrank-gasungbi/)

GenRank.com 공개 API v2(2026-12-20 주, 방법론 v7.2)로 만든 정적 웹사이트입니다.
**매주 월요일 09:00 KST에 GitHub Actions가 GenRank.com API에서 새 측정 주를 받아 data/와 docs/를 자동 갱신합니다.**

**한 줄:** 아기·아동 용품 12개 카테고리에서 GenRank.com에 **“가장 좋은 ○○”**이라고 물었을 때의 1위와 **“가성비 좋은 ○○”**이라고 물었을 때의 1위를 나란히 놓았습니다. 19쌍 가운데 **13쌍에서 1위 브랜드가 달랐습니다**. 그리고 1위를 본 다음 바로 이어지는 행동(다나와·네이버 쇼핑·쿠팡 최저가 비교, ＋ 살 것 담기, 공유 문구 복사)까지 한 화면에 붙였습니다.

- 배포 주소: https://carghdbs-ui.github.io/genrank-gasungbi/
- 소스: 이 저장소 (`build.py` 가 `data/` 의 API 응답 스냅샷을 읽어 `docs/` 를 만듭니다)
- 자동 갱신: `.github/workflows/weekly-refresh.yml` (매주 월요일 09:00 KST + 수동 실행)

## 누가, 언제, 왜 여는가

- **누가:** 아기·아동 용품을 사기 직전의 부모.
- **언제:** 장바구니에 담기 전 밤, “가성비 좋은 걸로 사자”는 말이 나온 순간.
- **무엇을 하나:** 카테고리(기저귀·유모차·장난감…)를 고르면 “정석” 질문 1위와 “가성비” 질문 1위를 나란히 보여 줍니다. 두 1위가 다르면 “1위 바뀜”, 같으면 “같은 브랜드”로 표시합니다. 질문 하나를 누르면 상위 10개와 언급 수(24개 답변 중 몇 개가 그 브랜드를 불렀는지), 같은 카테고리의 다른 질문(같은 물건도 이렇게 물으면 1위가 이렇다)을 봅니다.
- **결과 뒤 바로 할 일:** 1위 브랜드마다 **다나와 ·네이버 쇼핑 ·쿠팡 최저가 검색**(브랜드+카테고리 검색어 URL, 가격 숫자는 지어내지 않음), **＋ 살 것 담기**(브라우저 localStorage), **공유 문구 복사** 버튼이 붙습니다. 담은 것은 `/plan.html`에서 가격을 직접 적어 합계·남는 예산을 계산하고 카카오톡·메모장에 한 번에 복사합니다.
- **가성비 전환 지수(Switch Index):** 1위가 바뀌는 13쌍 vs 안 바뀌는 6쌍을 넘어, 정석·가성비 상위 5개 브랜드 집합이 얼마나 바뀌는지를 0~100점으로 계산해 랭킹(/switch.html)으로 보여 줍니다.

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
| 가성비 전환 지수 (Switch Index) | 정석 질문 상위 5개와 가성비 질문 상위 5개 브랜드 집합이 바뀐 정도: `100 × (1 − 겹친 브랜드 수 ÷ 5)` (겹침 없음 100점, 5개 모두 같음 0점). 브랜드 이름 첫 낱말을 같은 브랜드로 봄 |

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
.github/workflows/weekly-refresh.yml  # 매주 월요일 09:00 KST 자동 갱신 (schedule + workflow_dispatch)
build.py          # data/ -> docs/ 정적 사이트 생성 (Python 3 + Pillow)
prepare_data.py   # ../work 원본 -> data/ 압축 스냅샷 (개발용 보조)
fetch_data.py     # GenRank API -> data/ 갱신 (timeout 30초 · 지수 백오프 4회 · 429 Retry-After · 상태 로깅)
data/             # API 응답 스냅샷 (categories, baby_questions, questions_top, cat_rank, models, runs, refresh_status.json)
docs/             # 배포되는 정적 사이트 (index, c/, vs/, q/, compare, switch, age, plan, questions, about, status.json, og/, assets/, sitemap.xml, robots.txt)
```

## 자동 갱신 (GitHub Actions)

`.github/workflows/weekly-refresh.yml` 이 다음을 합니다.

1. **매주 월요일 09:00 KST** (`cron: '0 0 * * 1'` — 00:00 UTC 월요일)에 자동 실행. **Actions 탭 → Run workflow(`workflow_dispatch`)** 로 언제든 수동 실행도 가능합니다.
2. 저장소 Secret **`GENRANK_API_KEY`** 를 환경변수로 넣어 `python3 fetch_data.py` 실행 — timeout·지수 백오프 재시도·HTTP 상태코드 처리·로깅 포함. 실패하거나 키가 없으면 **저장된 캐시 데이터로 폴백**하고 `data/refresh_status.json` 에 `status: failed` 를 남깁니다.
3. `python3 build.py` 로 `docs/` 전체 재생성(측정 주 라벨·OG 그림 포함). 모든 페이지 하단 “데이터 상태” 줄은 `docs/status.json` 을 읽어 성공/캐시 폴백을 표시하고, 읽기 실패 시 “다시 시도” 버튼을 보여 줍니다.
4. `data/`·`docs/` 에 변경이 있으면 `github-actions[bot]` 이름으로 자동 커밋·푸시 → GitHub Pages 자동 배포.

```bash
pip install pillow
python3 build.py                                               # docs/ 재생성
GENRANK_API_KEY=grk_... python3 fetch_data.py && python3 build.py  # 새 측정 주 받아 갱신
python3 -m http.server -d docs 8000                            # 로컬 확인
```

Pages 설정: branch `main`, folder `/docs`.

## 화면

- `/` 첫 화면: “가성비라고 물으면, 1위가 바뀐다” + 13쌍 vs 6쌍 인사이트 카드 + 가성비 전환 지수 상위 5 막대 + 바뀐 쌍 목록(각 질문의 GenRank.com 원문 링크 포함) + 질문·브랜드 검색(로딩 스켈레톤·실패 시 재시도) + 카테고리 18개 칩 + 이번 주 1위가 바뀐 카테고리
- `/switch.html` 가성비 전환 지수: 19쌍 랭킹 막대 + 13쌍/6쌍 평균 비교 + 계산식 안내
- `/plan.html` 내 살 것 목록·예산 계산기: 담은 브랜드 목록(localStorage), 가격 입력 → 합계·남는 예산, 목록 전체 복사, 비우기 (저장이 막힌 브라우저에서는 안내 배너)
- `/age.html` 개월 수 필터: 아기 태어난 날을 넣으면 질문 문장에 적힌 나이로 거르고, 각 질문에서 바로 최저가 검색·＋ 살 것 담기
- `/c/{key}.html` 카테고리 18개: 정석·가성비 대조 + 바로 할 일 카드, 카테고리 순위 상위 30(▲▼), 질문 목록
- `/vs/{key}.html` 가성비 대조 페이지 12개: 대조 + 전환 지수 + 정석/가성비 1위별 **다나와·네이버 쇼핑·쿠팡 최저가 검색 · ＋ 살 것 담기 · 공유 문구 복사**
- `/q/{slug}.html` 질문 171개: 1위 바로 할 일 카드, 상위 10개, 언급 N/24, 가중 언급률, 평균 순위, 짝 질문, 같은 카테고리 질문
- `/compare.html` 19쌍 대조표(전환 지수·행동 링크 열 추가), `/questions.html` 질문 전체, `/about.html` 방법·출처·한계·자동 갱신 안내
- 화면 자료: `screens/` 8장 — 아래 “화면 자료”의 실제 화면 캡처(휴대폰 390×844, 데스크톱 1280×800, Playwright로 배포 사이트를 직접 열어 캡처)
- 페이지마다 GenRank.com 원래 질문·카테고리·브랜드 페이지로 링크, 측정 주 표기, `출처: GenRank.com`, 페이지별 title/description/og:image, sitemap.xml
- `/feed.xml` RSS 피드 — 새 측정 주가 반영되면 받아 보는 주간 갱신 구독(모든 페이지 `<link rel="alternate">`). 첫 화면과 about에 “다음 자동 갱신: 매주 월요일 09:00 KST” 표시
- 함께 쓰는 스크립트 `assets/plan.js`: 살 것 목록·공유 복사·데이터 상태 표시·실패 시 재시도 UI

### 화면 자료 (실제 화면 캡처)

| 휴대폰 (390×844) | 데스크톱 (1280×800) |
| --- | --- |
| ![첫 화면 · 휴대폰](screens/01-home-mobile.png) | ![첫 화면 · 데스크톱](screens/05-home-desktop.png) |
| ![기저귀 대조 · 결과 뒤 바로 할 일 · 휴대폰](screens/02-vs-diaper-mobile.png) | ![가성비 대조표 · 데스크톱](screens/06-compare-desktop.png) |
| ![질문 화면 · 휴대폰](screens/03-question-mobile.png) | ![전환 지수 랭킹 · 데스크톱](screens/07-switch-desktop.png) |
| ![개월 수 필터 · 휴대폰](screens/04-age-mobile.png) | |
| ![내 살 것 목록·예산 계산기 · 휴대폰](screens/08-plan-mobile.png) | |

## 오류·느린 응답·빈 결과 처리 (안정성)

- **느린 응답**: 모든 페이지 하단 “데이터 상태” 줄이 `status.json`을 6초 제한(AbortController)으로 읽습니다. 읽는 동안 스켈레톤을 보여 주고, 늦거나 실패하면 “데이터 상태를 불러오지 못했습니다 — 캐시된 화면으로 표시 중” + **다시 시도** 버튼을 보여 줍니다.
- **API 오류·캐시 폴백**: `fetch_data.py`는 30초 timeout, 429(Retry-After 존중)·5xx·네트워크 오류에 지수 백오프(2·4·8초 + 지터)로 최대 4회 재시도, 400·401·403·404·422는 즉시 실패, 모든 시도를 로그로 남깁니다. 워크플로는 API가 실패하거나 키가 없어도 **저장된 캐시 데이터로 빌드**하고 `data/refresh_status.json`에 `failed`를 남겨, 하단 상태 줄이 “자동 갱신 실패 — 캐시된 데이터로 표시 중”으로 바뀝니다.
- **빈 결과**: 이번 주 답변이 없는 질문은 안내 문을 보여 주고, 검색 결과가 없으면 “이 말이 들어간 질문이나 1위 브랜드가 없습니다” 안내를 보여 줍니다. 질문 결과가 절반 미만으로 오면 좋은 스냅샷을 덮어쓰지 않고 실패로 기록합니다.
- **검색·저장 실패**: `assets/index.js`를 못 읽으면 “검색 목록을 불러오지 못했습니다 + 다시 시도”를 보여 주고, localStorage가 막힌 브라우저에서는 살 것 목록 화면에 안내 배너를 띄웁니다.
- 같은 내용은 `/about.html`의 “빈 결과·느린 응답·API 오류 처리” 절에도 적어 두었습니다.

## 변경 기록

- 2026-12-23 **v4**: 화면 캡처 8장(휴대폰 390×844·데스크톱 1280×800)으로 갱신해 README에 첨부, `/feed.xml` RSS와 “다음 자동 갱신” 표시, about에 “빈 결과·느린 응답·API 오류 처리” 절 추가, README에 안정성 절 추가.
- 2026-12-23 **v3**: (1) GitHub Actions 주간 자동 갱신(`.github/workflows/weekly-refresh.yml` — 매주 월요일 09:00 KST + `workflow_dispatch`, 실패 시 캐시 폴백·상태 기록) (2) 결과 뒤 바로 할 일 — 1위 브랜드마다 다나와·네이버 쇼핑·쿠팡 최저가 검색 링크, ＋ 살 것 담기(localStorage), 공유 문구 복사, `/plan.html` 예산 계산기 (3) 가성비 전환 지수와 `/switch.html` 랭킹·13쌍 vs 6쌍 인사이트 (4) 안정성 — `fetch_data.py` timeout·지수 백오프·429 Retry-After·HTTP 상태 처리·로깅, 검색/저장/상태 로드 실패 시 스켈레톤·폴백·재시도 UI, `status.json` 데이터 상태 표시.
- 2026-12-23 v2: 첫 화면 바뀐 쌍 목록에 질문별 GenRank.com 원문 링크 추가, 대조 페이지에 “다음 할 일”(GenRank 질문·브랜드 페이지, 네이버 가격 보기) 추가, `/age.html` 개월 수 필터 추가, 화면 자료(`screens/`) 추가. 언급 N/24 를 GenRank.com 페이지와 같게 고침(이번 패널 6개 AI의 4주 셀만 합산 — 퇴역 모델 셀 제외: 예 하기스 22/24).

## 한계와 안내

- 표본이 작습니다: 질문 하나의 수치는 4주 × 6곳 = 24개 답변에서 나옵니다. GenRank.com 질문 페이지도 “흐름만 참고하고 판단은 카테고리 랭킹으로 하라”고 안내합니다.
- AI가 추천한 순위는 품질이나 판매 순위가 아닙니다. 이 사이트는 브랜드를 평가·보증하지 않습니다.
- ‘짝짓기’(가성비 질문 ↔ 정석 질문)는 같은 카테고리 안에서 손으로 정한 편집 기준입니다(`build.py` 의 `PAIRS`).
- 만들기 도구: Claude(Anthropic)를 코드·문구·화면 설계와 검수에 썼습니다. 데이터는 GenRank.com API 원응답이며, 없는 데이터를 지어내지 않았습니다. 글꼴은 Noto Serif KR / Pretendard(웹폰트), 그림은 직접 생성한 PNG(og)입니다.
