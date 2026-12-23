#!/usr/bin/env python3
"""GenRank.com API v2 에서 새 측정 주 데이터를 받아 data/ 를 갱신한다.

사용:
    GENRANK_API_KEY=grk_... python3 fetch_data.py
그 뒤 python3 build.py 로 정적 사이트를 다시 만든다.

쓰는 경로 (모두 GET, language=ko):
    /categories
    /categories/{key}/questions
    /questions/results?slugs=...
    /categories/{key}/rankings
    /models
    /runs
"""
import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
API = "https://www.genrank.com/api/v2"
KEY = os.environ.get("GENRANK_API_KEY", "")


def get(path: str, **params):
    q = urllib.parse.urlencode(params)
    url = f"{API}{path}" + (f"?{q}" if q else "")
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {KEY}", "Accept": "application/json"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.loads(r.read().decode())
        except Exception as e:  # noqa
            if attempt == 2:
                raise
            time.sleep(2)
    raise RuntimeError("unreachable")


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


def main():
    if not KEY:
        raise SystemExit("GENRANK_API_KEY 환경변수가 필요합니다.")
    DATA.mkdir(exist_ok=True)

    cats = get("/categories", language="ko")
    baby = [c for c in cats["categories"] if c["key"].startswith("products-baby") or c["key"] in (
        "services-care-childcare", "services-care-postpartum", "services-care-babysitting", "content-books-children")]
    leaf = [c for c in baby if c["key"] != "products-baby"]
    keep = {c["key"] for c in leaf} | {"products-baby"}
    (DATA / "categories.json").write_text(json.dumps(
        {"total": len(keep), "categories": [c for c in cats["categories"] if c["key"] in keep]}, ensure_ascii=False))

    # 카테고리별 질문
    qslim, slugs = {}, []
    for c in leaf:
        q = get(f"/categories/{c['key']}/questions", language="ko", limit=200)
        qslim[c["key"]] = [{"slug": x["slug"], "text": x["text"], "weeks_measured": x.get("weeks_measured")} for x in q["questions"]]
        slugs += [x["slug"] for x in q["questions"]]
    slugs = list(dict.fromkeys(slugs))
    (DATA / "baby_questions.json").write_text(json.dumps(qslim, ensure_ascii=False))

    # 질문 결과 (50개씩)
    qtop = {}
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
        time.sleep(1)
    (DATA / "questions_top.json").write_text(json.dumps(qtop, ensure_ascii=False))

    # 카테고리 랭킹
    (DATA / "cat_rank").mkdir(exist_ok=True)
    for c in leaf:
        rk = get(f"/categories/{c['key']}/rankings", language="ko", limit=30)
        (DATA / "cat_rank" / f"{c['key']}.json").write_text(json.dumps(rk, ensure_ascii=False))

    (DATA / "models.json").write_text(json.dumps(get("/models", language="ko"), ensure_ascii=False))
    (DATA / "runs.json").write_text(json.dumps(get("/runs", language="ko", weeks=4), ensure_ascii=False))
    print("fetched", len(qtop), "questions /", len(leaf), "categories")


if __name__ == "__main__":
    main()
