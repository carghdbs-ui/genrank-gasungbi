#!/usr/bin/env python3
"""GenRank.com API v2 에서 새 측정 주 데이터를 받아 data/ 를 갱신한다.

사용:
    GENRANK_API_KEY=grk_... python3 fetch_data.py
그 뒤 python3 build.py 로 정적 사이트를 다시 만든다.
(GitHub Actions `.github/workflows/weekly-refresh.yml` 이 매주 월요일 09:00 KST 에 자동 실행)

쓰는 경로 (모두 GET, language=ko):
    /categories
    /categories/{key}/questions
    /questions/results?slugs=...
    /categories/{key}/rankings
    /models
    /runs

안정성:
    - 요청마다 timeout 30초
    - 429(Retry-After 존중)·5xx·네트워크 오류는 지수 백오프(2·4·8초 + 지터)로 최대 4회 재시도
    - 400·401·403·404·422 는 재시도해도 같으므로 즉시 실패
    - 모든 시도와 실패를 로그로 남기고, 결과를 data/refresh_status.json 에 기록
      (성공: status=ok / 실패: status=failed + note → build.py 가 사이트 하단 "데이터 상태"에 표시)
"""
from __future__ import annotations

import json
import os
import random
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
API = "https://www.genrank.com/api/v2"
KEY = os.environ.get("GENRANK_API_KEY", "").strip()
KST = timezone(timedelta(hours=9))

TIMEOUT = 30
MAX_ATTEMPTS = 4
RETRYABLE_HTTP = {408, 425, 429, 500, 502, 503, 504}
CALLS = 0


def now_kst() -> str:
    return datetime.now(KST).strftime("%Y-%m-%d %H:%M KST")


def log(msg: str) -> None:
    print(f"[fetch {datetime.now(KST).strftime('%H:%M:%S')}] {msg}", flush=True)


def write_status(status: str, note: str, *, week_start: str | None = None, questions: int | None = None,
                 categories: int | None = None) -> None:
    DATA.mkdir(exist_ok=True)
    payload = {
        "status": status,
        "finished_at": now_kst(),
        "note": note,
        "week_start": week_start,
        "questions": questions,
        "categories": categories,
        "api_calls": CALLS,
    }
    tmp = DATA / "refresh_status.json.tmp"
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=1))
    os.replace(tmp, DATA / "refresh_status.json")


def get(path: str, **params):
    """GET + timeout + 지수 백오프 재시도. 실패 시 RuntimeError."""
    global CALLS
    q = urllib.parse.urlencode(params)
    url = f"{API}{path}" + (f"?{q}" if q else "")
    last = ""
    wait = 0.0
    for attempt in range(1, MAX_ATTEMPTS + 1):
        req = urllib.request.Request(url, headers={
            "Authorization": f"Bearer {KEY}",
            "Accept": "application/json",
            "User-Agent": "genrank-weekly-refresh/1.0 (+https://carghdbs-ui.github.io/genrank-gasungbi/)",
        })
        try:
            CALLS += 1
            with urllib.request.urlopen(req, timeout=TIMEOUT) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode()[:200].replace("\n", " ")
            except Exception:
                pass
            last = f"HTTP {e.code} {body}".strip()
            log(f"{path} → {last} (시도 {attempt}/{MAX_ATTEMPTS})")
            if e.code not in RETRYABLE_HTTP:
                raise RuntimeError(f"{path}: {last} (재시도 불가)")
            ra = e.headers.get("Retry-After") if e.headers else None
            wait = float(ra) if ra and str(ra).isdigit() else float(2 ** attempt)
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, json.JSONDecodeError) as e:
            last = f"{type(e).__name__}: {e}"
            log(f"{path} → {last} (시도 {attempt}/{MAX_ATTEMPTS})")
            wait = float(2 ** attempt)
        if attempt < MAX_ATTEMPTS:
            wait = min(max(wait, 1.0), 30.0) + random.uniform(0, 1)
            log(f"{wait:.1f}초 뒤 재시도")
            time.sleep(wait)
    raise RuntimeError(f"{path}: {MAX_ATTEMPTS}회 시도 실패 — {last}")


def compute_top(r):
    w = {m["model_id"]: m["weight"] for m in r["models"]}
    names = {e["id"]: (e["slug"], e["name"]) for e in r["entities"]}
    agg = {}
    for c in r["cells_4w"]["cells"]:
        tr, mi = c["trials"] or 0, c["mentions"] or 0
        if tr == 0 or c.get("model_id") not in w:
            continue  # 이번 패널에 없는(퇴역한) 모델 셀은 뺀다
        a = agg.setdefault(c["entity_id"], {"wt": 0.0, "wm": 0.0, "m": 0, "t": 0, "rm": 0.0, "rw": 0.0})
        ww = w.get(c["model_id"], 0.0)
        a["wt"] += ww * tr
        a["wm"] += ww * mi
        a["m"] += mi
        a["t"] += tr
        if mi and c.get("mean_rank") is not None:
            a["rm"] += ww * mi * c["mean_rank"]
            a["rw"] += ww * mi
    tops = []
    for eid, a in agg.items():
        if a["wm"] <= 0:
            continue
        slug_e, name_e = names.get(eid, (eid, eid))
        tops.append({"slug": slug_e, "name": name_e, "rate": round(a["wm"] / a["wt"], 4),
                     "mentions": a["m"], "trials": a["t"],
                     "mean_rank": round(a["rm"] / a["rw"], 2) if a["rw"] else None})
    tops.sort(key=lambda x: (-x["rate"], x["mean_rank"] if x["mean_rank"] else 99))
    return tops[:12]


def atomic_write(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


def main() -> int:
    if not KEY:
        msg = "GENRANK_API_KEY 환경변수가 없습니다"
        log(msg)
        write_status("failed", msg)
        return 1
    DATA.mkdir(exist_ok=True)
    try:
        cats = get("/categories", language="ko")
        baby = [c for c in cats["categories"] if c["key"].startswith("products-baby") or c["key"] in (
            "services-care-childcare", "services-care-postpartum", "services-care-babysitting", "content-books-children")]
        leaf = [c for c in baby if c["key"] != "products-baby"]
        keep = {c["key"] for c in leaf} | {"products-baby"}
        atomic_write(DATA / "categories.json", json.dumps(
            {"total": len(keep), "categories": [c for c in cats["categories"] if c["key"] in keep]}, ensure_ascii=False))

        # 카테고리별 질문
        qslim, slugs = {}, []
        for c in leaf:
            q = get(f"/categories/{c['key']}/questions", language="ko", limit=200)
            qslim[c["key"]] = [{"slug": x["slug"], "text": x["text"], "weeks_measured": x.get("weeks_measured")} for x in q["questions"]]
            slugs += [x["slug"] for x in q["questions"]]
        # 부모 카테고리(products-baby)의 공통 질문도 포함 (예: “믿을 만한 유아용품 브랜드 추천해 줘”)
        try:
            parent_q = get("/categories/products-baby/questions", language="ko", limit=200)
            qslim["products-baby"] = [{"slug": x["slug"], "text": x["text"], "weeks_measured": x.get("weeks_measured")} for x in parent_q["questions"]]
            slugs += [x["slug"] for x in parent_q["questions"]]
        except Exception as e:  # 부모 질문이 없어도 나머지는 갱신
            log(f"부모 카테고리 질문 건너뜀: {e}")
        slugs = list(dict.fromkeys(slugs))
        atomic_write(DATA / "baby_questions.json", json.dumps(qslim, ensure_ascii=False))
        log(f"categories {len(leaf)} · questions {len(slugs)}")

        # 질문 결과 (50개씩)
        qtop, week = {}, None
        for i in range(0, len(slugs), 50):
            batch = slugs[i:i + 50]
            r = get("/questions/results", language="ko", slugs=",".join(batch))
            for res in r["results"]:
                q = res["question"]
                cat = next((x for x in (q.get("categories") or []) if x in keep and x != "products-baby"), None)
                qtop[q["slug"]] = {
                    "text": q["text"], "cat": cat, "weeks_measured": None, "week_start": res["week_start"],
                    "n_responses": len([x for x in res["responses"] if x.get("status") == "ok"]),
                    "top": compute_top(res),
                }
                if res.get("week_start") and (week is None or res["week_start"] > week):
                    week = res["week_start"]
            log(f"questions/results {min(i + 50, len(slugs))}/{len(slugs)} · week {week}")
            time.sleep(1)
        # 빈 응답으로 좋은 데이터를 덮어쓰지 않도록 최소 개수 확인
        if len(qtop) < max(50, len(slugs) // 2):
            raise RuntimeError(f"질문 결과가 너무 적습니다 ({len(qtop)}/{len(slugs)}) — 이전 스냅샷 유지")
        atomic_write(DATA / "questions_top.json", json.dumps(qtop, ensure_ascii=False))

        # 카테고리 랭킹
        (DATA / "cat_rank").mkdir(exist_ok=True)
        for c in leaf:
            rk = get(f"/categories/{c['key']}/rankings", language="ko", limit=30)
            atomic_write(DATA / "cat_rank" / f"{c['key']}.json", json.dumps(rk, ensure_ascii=False))

        atomic_write(DATA / "models.json", json.dumps(get("/models", language="ko"), ensure_ascii=False))
        atomic_write(DATA / "runs.json", json.dumps(get("/runs", language="ko", weeks=4), ensure_ascii=False))
        write_status("ok", f"GenRank API 갱신 완료 ({len(qtop)}개 질문 · {CALLS}회 호출)", week_start=week,
                     questions=len(qtop), categories=len(leaf))
        log(f"fetched {len(qtop)} questions / {len(leaf)} categories · week {week} · {CALLS} calls")
        return 0
    except Exception as e:  # noqa
        log(f"FAILED: {e}")
        try:
            prev_week = None
            qt = DATA / "questions_top.json"
            if qt.exists():
                prev_week = max((v.get("week_start") or "") for v in json.loads(qt.read_text()).values()) or None
            write_status("failed", str(e)[:300], week_start=prev_week)
        except Exception:
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
