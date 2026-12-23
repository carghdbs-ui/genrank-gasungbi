#!/usr/bin/env python3
"""원본 API 응답(../work)에서 배포용 압축 데이터(site/data)를 만든다.

사용: python3 prepare_data.py   (build.py 보다 먼저 실행)
"""
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORK = ROOT.parent / "work"
DATA = ROOT / "data"


def main():
    DATA.mkdir(exist_ok=True)
    (DATA / "cat_rank").mkdir(exist_ok=True)

    # categories: 아기·아동 관련만 추리기 위해 전체 중 필요한 키만 저장
    cats_all = json.loads((WORK / "categories.json").read_text())["categories"]
    baby_q = json.loads((WORK / "baby_questions.json").read_text())
    leaf_keys = sorted(k for k in baby_q if k != "products-baby" and len(baby_q[k]) > 0)
    keep = set(leaf_keys) | {"products-baby"}
    slim_cats = [c for c in cats_all if c["key"] in keep]
    (DATA / "categories.json").write_text(json.dumps({"total": len(slim_cats), "categories": slim_cats}, ensure_ascii=False))

    # 카테고리 랭킹
    for k in leaf_keys:
        src = WORK / "cat_rank" / f"{k}.json"
        if src.exists():
            shutil.copy(src, DATA / "cat_rank" / f"{k}.json")

    # 질문 (텍스트만)
    qslim = {}
    for k in leaf_keys:
        qslim[k] = [{"slug": q["slug"], "text": q["text"], "weeks_measured": q.get("weeks_measured")} for q in baby_q[k]]
    (DATA / "baby_questions.json").write_text(json.dumps(qslim, ensure_ascii=False))

    # 질문별 상위 12개 (미리 계산한 값)
    import importlib.util
    spec = importlib.util.spec_from_file_location("build", ROOT / "build.py")
    b = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(b)
    cats, questions, runs, models, parent = b.load()
    out = {}
    for s, q in questions.items():
        out[s] = {
            "text": q["text"], "cat": q["cat"], "weeks_measured": q.get("weeks_measured"),
            "week_start": q.get("week_start"), "n_responses": q.get("n_responses"),
            "top": q.get("top") or [],
        }
    (DATA / "questions_top.json").write_text(json.dumps(out, ensure_ascii=False))
    for fn in ("models.json", "runs.json"):
        shutil.copy(WORK / fn, DATA / fn)
    print("data prepared:", len(out), "questions,", len(leaf_keys), "categories")


if __name__ == "__main__":
    main()
