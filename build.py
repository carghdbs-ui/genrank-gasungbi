#!/usr/bin/env python3
"""GenRank 아기·아동 용품 질문 지도 — 정적 사이트 빌더.

입력: ../work/ 에 저장된 GenRank.com API v2 원본 응답 (categories.json, baby_questions.json,
      baby_results/batch_*.json, cat_rank/*.json, models.json, runs.json)
출력: dist/ 정적 HTML 사이트

사용: python3 build.py
"""
from __future__ import annotations

import html
import json
import re
import urllib.parse
import shutil
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import os

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
WORK = ROOT.parent / "work"
DATA = ROOT / "data"
DIST = Path(os.environ.get("SITE_DIST", str(ROOT / "docs"))).resolve()

SITE_NAME = "가성비라고 물으면"
SITE_TAGLINE = "아기·아동 용품 GenRank 질문 지도"
ORIGIN = os.environ.get("SITE_ORIGIN", "").rstrip("/")  # 예: https://carghdbs-ui.github.io/genrank-gasungbi
SITE_URL = ORIGIN or "https://carghdbs-ui.github.io/genrank-gasungbi"

GENRANK = "https://www.genrank.com/ko-kr"

# 측정 주 · 방법론 · 자동 갱신 상태 (build()에서 채움)
WEEK_START = "2026-12-20"
WEEK_LABEL = "12월 20일"
METHODOLOGY = "7.2"
REFRESH_STATUS: dict | None = None
NEXT_REFRESH = "2026-12-28 (월) 09:00 KST"
WEEK_KO = ["월", "화", "수", "목", "금", "토", "일"]

# 한글 글꼴 후보 (로컬 개발 환경 / GitHub Actions runner 모두에서 찾도록)
SERIF_FONTS = [
    ("/usr/share/fonts/pickle-hwp/NotoSerifCJKkr-Regular.ttf", 0),
    ("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc", 1),
    ("/usr/share/fonts/opentype/noto/NotoSerifCJKkr-Regular.otf", 0),
    ("/usr/share/fonts/truetype/noto/NotoSerifCJK-Regular.ttc", 1),
]
SANS_FONTS = [
    ("/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf", 0),
    ("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 1),
    ("/usr/share/fonts/opentype/noto/NotoSansCJKkr-Regular.otf", 0),
    ("/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc", 1),
]


def find_font(candidates, size):
    for path, idx in candidates:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size, index=idx)
            except Exception:
                continue
    return None

# 가성비 질문 ↔ 정석 질문 (같은 카테고리 안에서 짝지음, 편집 기준)
PAIRS = [
    ("products-baby-diapering", "diaper-brands-overall-ko", "diapers-offer-value-money-ko"),
    ("products-baby-diapering", "baby-diapering-best-safe-wipes", "baby-diapering-transactional-safe-wipes"),
    ("products-baby-clothing", "baby-kids-clothing-brands-ko", "kids-clothing-brands-offer-value-money-ko"),
    ("products-baby-toys", "toy-brands-trusted-parents-ko", "budget-friendly-toy-brands-ko"),
    ("products-baby-boardgames", "board-games-play-ko", "board-games-offer-value-price-ko"),
    ("products-baby-educational-toys", "stem-toys-kids-ko", "educational-toys-offer-value-money-ko"),
    ("products-baby-educational-toys", "baby-educational-toys-best-block-construction", "baby-educational-toys-transactional-block-construction"),
    ("products-baby-nursery", "cribs-nursery-furniture-brands-ko", "nursery-furniture-offers-value-money-ko"),
    ("products-baby-nursery", "baby-nursery-best-nursery-storage", "baby-nursery-transactional-nursery-storage"),
    ("products-baby-dolls", "doll-action-figure-brands-popular-ko", "affordable-dolls-action-figures-ko"),
    ("products-baby-feeding", "baby-feeding-nursing-products-ko", "baby-feeding-products-offer-value-ko"),
    ("products-baby-care", "baby-lotions-sensitive-skin-ko", "baby-care-transactional-baby-lotion-2"),
    ("products-baby-care", "baby-care-best-baby-sunscreen", "baby-care-transactional-baby-sunscreen"),
    ("products-baby-care", "baby-skincare-bath-products-ko", "baby-care-products-offer-value-money-ko"),
    ("products-baby-safety", "baby-monitors-ko", "baby-monitors-offer-value-money-ko"),
    ("products-baby-safety", "baby-safety-best-baby-cam-2", "baby-safety-transactional-baby-cam"),
    ("products-baby-food", "baby-food-best-general", "baby-food-transactional-general"),
    ("products-baby-strollers", "strollers-car-seats-ko", "strollers-offer-value-money-ko"),
    ("products-baby-strollers", "baby-strollers-best-safety-and-installation", "baby-strollers-transactional-car-seats"),
]

# ---------- 로딩 & 계산 ----------

def load_compact():
    """배포용 압축 데이터(data/)로 빌드할 때."""
    cats_all = json.loads((DATA / "categories.json").read_text())["categories"]
    by_key = {c["key"]: c for c in cats_all}
    qslim = json.loads((DATA / "baby_questions.json").read_text())
    leaf_keys = sorted(k for k in qslim if k != "products-baby" and len(qslim[k]) > 0)
    runs = json.loads((DATA / "runs.json").read_text())["runs"]
    models = json.loads((DATA / "models.json").read_text())["models"]
    qtop = json.loads((DATA / "questions_top.json").read_text())
    questions = {}
    for s_, q in qtop.items():
        questions[s_] = {
            "slug": s_, "text": q["text"], "cat": q["cat"], "weeks_measured": q.get("weeks_measured"),
            "week_start": q.get("week_start"), "n_responses": q.get("n_responses"), "top": q.get("top") or [],
        }
    cats = {}
    for k in leaf_keys:
        c = by_key.get(k)
        if not c:
            continue
        rkf = DATA / "cat_rank" / f"{k}.json"
        rk = json.loads(rkf.read_text()) if rkf.exists() else {}
        cats[k] = {
            "key": k, "name": c["name_ko"], "name_en": c.get("name_en") or "", "level": c["level"],
            "parent_key": c.get("parent_key"), "questions": c["questions"], "brands": c["brands"],
            "leaders": c.get("leaders") or [], "rankings": rk.get("rankings") or [],
            "week_start": rk.get("meta", {}).get("week_start"),
        }
    return cats, questions, runs, models, by_key.get("products-baby")


def load():
    if (DATA / "questions_top.json").exists():
        return load_compact()
    cats_all = json.loads((WORK / "categories.json").read_text())["categories"]
    by_key = {c["key"]: c for c in cats_all}
    baby_q = json.loads((WORK / "baby_questions.json").read_text())
    leaf_keys = sorted(k for k in baby_q if k != "products-baby" and len(baby_q[k]) > 0)
    runs = json.loads((WORK / "runs.json").read_text())["runs"]
    models = json.loads((WORK / "models.json").read_text())["models"]

    # 질문별 결과 (bulk)
    results = {}
    for fn in sorted((WORK / "baby_results").glob("batch_*.json")):
        for r in json.loads(fn.read_text())["results"]:
            results[r["question"]["slug"]] = r

    # 질문 메타
    questions = {}
    for k in baby_q:
        for q in baby_q[k]:
            if q["slug"] in questions:
                continue
            if q["slug"] not in results:
                continue
            cat = None
            for c in results[q["slug"]]["question"].get("categories") or []:
                if c in leaf_keys:
                    cat = c
                    break
            questions[q["slug"]] = {
                "slug": q["slug"],
                "text": q["text"],
                "cat": cat,
                "weeks_measured": q.get("weeks_measured"),
            }

    # 질문별 순위: 4주 cells 로 가중 언급률(6개 AI 가중치) / 원 언급 수 / 평균 순위 계산
    for slug, r in results.items():
        if slug not in questions:
            continue
        w = {m["model_id"]: m["weight"] for m in r["models"]}
        names = {e["id"]: (e["slug"], e["name"]) for e in r["entities"]}
        agg: dict[str, dict] = {}
        for c in r["cells_4w"]["cells"]:
            eid = c["entity_id"]
            tr = c["trials"] or 0
            mi = c["mentions"] or 0
            if tr == 0 or c.get("model_id") not in w:
                continue  # 이번 패널에 없는(퇴역한) 모델 셀은 뺀다
            a = agg.setdefault(eid, {"wt": 0.0, "wm": 0.0, "m": 0, "t": 0, "rm": 0.0, "rw": 0.0, "models": 0})
            ww = w.get(c["model_id"], 0.0)
            a["wt"] += ww * tr
            a["wm"] += ww * mi
            a["m"] += mi
            a["t"] += tr
            if mi and c.get("mean_rank") is not None:
                a["rm"] += ww * mi * c["mean_rank"]
                a["rw"] += ww * mi
                a["models"] += 1
        tops = []
        for eid, a in agg.items():
            if a["wm"] <= 0:
                continue
            slug_e, name_e = names.get(eid, (eid, eid))
            tops.append({
                "slug": slug_e,
                "name": name_e,
                "rate": round(a["wm"] / a["wt"], 4),
                "mentions": a["m"],
                "trials": a["t"],
                "mean_rank": round(a["rm"] / a["rw"], 2) if a["rw"] else None,
                "models": a["models"],
            })
        tops.sort(key=lambda x: (-x["rate"], x["mean_rank"] if x["mean_rank"] else 99))
        questions[slug]["top"] = tops[:12]
        questions[slug]["week_start"] = r["week_start"]
        questions[slug]["n_responses"] = len([x for x in r["responses"] if x.get("status") == "ok"])

    # 카테고리
    cats = {}
    for k in leaf_keys:
        c = by_key.get(k)
        if not c:
            continue
        rk = json.loads((WORK / "cat_rank" / f"{k}.json").read_text()) if (WORK / "cat_rank" / f"{k}.json").exists() else {}
        cats[k] = {
            "key": k,
            "name": c["name_ko"],
            "name_en": c.get("name_en") or "",
            "level": c["level"],
            "parent_key": c.get("parent_key"),
            "questions": c["questions"],
            "brands": c["brands"],
            "leaders": c.get("leaders") or [],
            "rankings": rk.get("rankings") or [],
            "week_start": rk.get("meta", {}).get("week_start"),
        }
    parent = by_key.get("products-baby")
    return cats, questions, runs, models, parent


def brand_family(name: str) -> str:
    t = re.split(r"[\s(]", name.strip())[0]
    return t.lower()


# ---------- HTML ----------

def h(s):
    return html.escape(str(s), quote=True)


CSS = r"""
:root{--paper:#f6f1e7;--ink:#201d18;--muted:#6c6659;--rule:#d8d0bf;--accent:#b4441f;--accent-soft:#f0d9cf;--green:#2f5d3a;}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--paper);color:var(--ink);font-family:"Pretendard","Noto Sans KR","Apple SD Gothic Neo",system-ui,sans-serif;line-height:1.65;font-size:16px}
a{color:inherit;text-decoration-thickness:1px;text-underline-offset:3px}
a:hover{color:var(--accent)}
.wrap{max-width:760px;margin:0 auto;padding:0 20px 80px}
header.top{border-bottom:1px solid var(--rule);padding:18px 0 14px;margin-bottom:34px;display:flex;justify-content:space-between;gap:12px;align-items:baseline;flex-wrap:wrap}
header.top .brand{font-family:"Noto Serif KR",serif;font-weight:700;font-size:19px;text-decoration:none;letter-spacing:-.01em}
header.top nav a{margin-left:16px;font-size:14px;color:var(--muted);text-decoration:none;white-space:nowrap;display:inline-block}
header.top nav a:hover{color:var(--ink)}
.kicker{font-size:12px;letter-spacing:.14em;color:var(--muted);text-transform:uppercase;margin:0 0 10px}
h1{font-family:"Noto Serif KR",serif;font-size:34px;line-height:1.3;letter-spacing:-.02em;margin:0 0 14px;word-break:keep-all}
h2{font-family:"Noto Serif KR",serif;font-size:21px;line-height:1.4;margin:46px 0 12px;letter-spacing:-.01em;word-break:keep-all}
h3{font-size:16px;margin:26px 0 8px}
p{margin:0 0 14px;word-break:keep-all}
.lead{font-size:18px;color:var(--ink)}
.small{font-size:13px;color:var(--muted)}
.rule{border:0;border-top:1px solid var(--rule);margin:30px 0}
ul.plain{list-style:none;padding:0;margin:0}
ul.plain>li{padding:12px 0;border-top:1px solid var(--rule)}
ul.plain>li:last-child{border-bottom:1px solid var(--rule)}
.qtext{font-weight:600}
.mono-num{font-variant-numeric:tabular-nums}
.tag{display:inline-block;font-size:12px;letter-spacing:.02em;padding:1px 7px;border:1px solid var(--rule);border-radius:2px;color:var(--muted);vertical-align:2px}
.tag.flip{background:var(--accent);border-color:var(--accent);color:#fff}
.tag.same{background:var(--green);border-color:var(--green);color:#fff}
.winner{font-family:"Noto Serif KR",serif;font-size:19px;font-weight:700}
.vs{display:grid;grid-template-columns:1fr 1fr;gap:0;border-top:2px solid var(--ink);border-bottom:1px solid var(--rule);margin:14px 0 10px}
.vs>div{padding:12px 14px 12px 0}
.vs>div+div{border-left:1px solid var(--rule);padding-left:16px}
.vs .lab{font-size:12px;letter-spacing:.08em;color:var(--muted);margin-bottom:4px}
.vs .q{font-size:13px;color:var(--muted);margin-top:4px}
.vs .win{font-family:"Noto Serif KR",serif;font-size:20px;font-weight:700;line-height:1.3}
.vs .num{font-size:12px;color:var(--muted);margin-top:2px}
ol.rank{list-style:none;padding:0;margin:0;counter-reset:r}
ol.rank>li{display:grid;grid-template-columns:34px 1fr auto;gap:10px;align-items:baseline;padding:9px 0;border-top:1px solid var(--rule);counter-increment:r}
ol.rank>li:last-child{border-bottom:1px solid var(--rule)}
ol.rank>li::before{content:counter(r);font-variant-numeric:tabular-nums;color:var(--muted);font-size:13px}
.rank-name{font-weight:600}
.rank-num{font-size:13px;color:var(--muted);font-variant-numeric:tabular-nums;white-space:nowrap}
.up{color:var(--accent)} .down{color:var(--muted)}
.new{color:var(--green);font-weight:600}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0 6px;padding:0;list-style:none}
.chips a{display:inline-block;padding:7px 12px;border:1px solid var(--rule);text-decoration:none;font-size:14px;border-radius:2px;background:#fbf7ee}
.chips a:hover{border-color:var(--ink)}
.searchbox{display:flex;gap:8px;margin:10px 0 4px}
.searchbox input{flex:1;font:inherit;padding:12px 14px;border:1px solid var(--ink);background:#fffdf7;border-radius:2px}
.searchbox input:focus{outline:2px solid var(--accent);outline-offset:1px}
button.btn{font:inherit;padding:12px 18px;border:1px solid var(--ink);background:var(--ink);color:var(--paper);border-radius:2px;cursor:pointer}
#search-results{margin-top:10px}
.sr{padding:11px 0;border-top:1px solid var(--rule);display:block;text-decoration:none}
.sr:last-child{border-bottom:1px solid var(--rule)}
.sr .s-cat{font-size:12px;color:var(--muted)}
.sr .s-win{font-size:13px;color:var(--muted)}
footer.foot{margin-top:60px;border-top:1px solid var(--rule);padding-top:18px;font-size:13px;color:var(--muted)}
.note{background:#fbf7ee;border:1px solid var(--rule);padding:14px 16px;margin:16px 0;font-size:14px}
.bignum{font-family:"Noto Serif KR",serif;font-size:44px;line-height:1.05;font-weight:700;letter-spacing:-.03em}
.bignum small{font-size:15px;font-weight:400;letter-spacing:0;color:var(--muted);margin-left:6px}
table.t{border-collapse:collapse;width:100%;font-size:14px}
table.t th{text-align:left;font-weight:600;font-size:12px;letter-spacing:.06em;color:var(--muted);border-bottom:1px solid var(--ink);padding:6px 8px 6px 0}
table.t td{border-bottom:1px solid var(--rule);padding:8px 8px 8px 0;vertical-align:top}
.home-list .row{display:grid;grid-template-columns:1fr;gap:2px;padding:11px 0;border-top:1px solid var(--rule);text-decoration:none}
.home-list .row:last-child{border-bottom:1px solid var(--rule)}
.home-list .row a.pair{text-decoration:none}
.home-list .row a.pair:hover .a{text-decoration:underline}
.home-list .row .small a{color:inherit}
.home-list .cat{font-size:12px;color:var(--muted)}
.home-list .pair{font-size:15px}
.home-list .a{font-weight:700}
.home-list .b{color:var(--accent);font-weight:700}
/* --- v3: 결과 뒤 바로 할 일 · 살 것 목록 · 전환 지수 · 상태 --- */
.act{border:1px solid var(--ink);background:#fffdf7;padding:12px 14px;margin:14px 0 6px;border-radius:2px}
.act-k{font-size:11px;letter-spacing:.14em;color:var(--accent);font-weight:700;margin:0 0 6px}
.act-row{padding:8px 0;border-top:1px solid var(--rule)}
.act-row:first-of-type{border-top:0}
.act-lab{font-size:12px;color:var(--muted);margin-right:6px}
.act-name{font-size:16px;font-weight:700;margin-bottom:6px;word-break:keep-all}
.act-btns{display:flex;flex-wrap:wrap;gap:6px}
.abtn{display:inline-block;font:inherit;font-size:13px;line-height:1.3;padding:8px 11px;border:1px solid var(--ink);background:var(--paper);color:var(--ink);border-radius:2px;cursor:pointer;text-decoration:none}
.abtn:hover{border-color:var(--accent);color:var(--accent)}
.abtn.primary{background:var(--ink);color:var(--paper);border-color:var(--ink)}
.abtn.primary:hover{background:var(--accent);border-color:var(--accent);color:#fff}
.abtn.on{background:var(--green);border-color:var(--green);color:#fff}
.abtn.sm{font-size:12px;padding:5px 8px}
.act-note{margin:8px 0 0}
.tag-soft{display:inline-block;font-size:11px;padding:1px 6px;border:1px solid var(--rule);border-radius:2px;color:var(--muted)}
.insight-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin:18px 0}
.insight{border-top:2px solid var(--ink);padding:10px 12px 8px;background:#fbf7ee}
.insight p{margin:4px 0 0}
.bars{list-style:none;padding:0;margin:12px 0}
.bars li{border-top:1px solid var(--rule);padding:9px 0}
.bars li:last-child{border-bottom:1px solid var(--rule)}
.bar-top{display:flex;justify-content:space-between;gap:10px;font-size:14px;flex-wrap:wrap}
.bar-track{height:10px;background:#ece5d5;margin-top:6px;border-radius:2px;overflow:hidden}
.bar-fill{height:100%;background:var(--accent);display:block}
.bar-fill.same{background:var(--green)}
.bar-num{font-variant-numeric:tabular-nums;font-weight:700;white-space:nowrap}
.bar-sub{font-size:12px;color:var(--muted)}
.plan-bar{display:flex;flex-wrap:wrap;gap:8px;align-items:flex-end;margin:12px 0}
.plan-bar label{font-size:13px;color:var(--muted);display:flex;flex-direction:column;gap:3px}
.plan-bar input{font:inherit;padding:8px 10px;border:1px solid var(--ink);background:#fffdf7;border-radius:2px;width:170px}
.plan-item{display:grid;grid-template-columns:1fr auto;gap:8px;padding:12px 0;border-top:1px solid var(--rule)}
.plan-item:last-child{border-bottom:1px solid var(--rule)}
.plan-item .p-cat{font-size:12px;color:var(--muted)}
.plan-item .p-brand{font-size:17px;font-weight:700}
.plan-item .p-q{font-size:12px;color:var(--muted);margin:2px 0 6px}
.plan-item .p-price{font:inherit;font-size:13px;padding:5px 8px;border:1px solid var(--rule);background:#fffdf7;width:120px;border-radius:2px}
.plan-side{display:flex;flex-direction:column;gap:4px;align-items:flex-end}
.plan-total{border:1px solid var(--ink);padding:12px 14px;margin:12px 0;background:#fbf7ee}
.plan-total .row{display:flex;justify-content:space-between;font-size:14px;padding:2px 0}
.plan-total .over{color:var(--accent);font-weight:700}
.banner{border:1px solid var(--accent);background:var(--accent-soft);padding:8px 12px;margin:10px 0;font-size:13px}
.skel{height:14px;background:linear-gradient(90deg,#ece5d5 25%,#f7f2e8 37%,#ece5d5 63%);background-size:400% 100%;animation:sk 1.2s ease infinite;margin:6px 0;border-radius:2px}
@keyframes sk{0%{background-position:100% 0}100%{background-position:0 0}}
#toast{position:fixed;left:50%;bottom:22px;transform:translateX(-50%);background:var(--ink);color:var(--paper);padding:10px 16px;font-size:14px;border-radius:3px;opacity:0;pointer-events:none;transition:opacity .2s;z-index:50;max-width:90vw}
#toast.show{opacity:1}
.status-line{font-size:12px;color:var(--muted);margin-top:6px}
.status-line button{font:inherit;font-size:12px;border:1px solid var(--rule);background:var(--paper);padding:1px 6px;cursor:pointer;margin-left:6px}
.q-act{margin-top:10px}
@media (max-width:520px){h1{font-size:27px}.vs{grid-template-columns:1fr}.vs>div+div{border-left:0;border-top:1px solid var(--rule);padding-left:0}.bignum{font-size:36px}.insight-grid{grid-template-columns:1fr}.plan-item{grid-template-columns:1fr}.plan-side{align-items:flex-start}}
"""

JS = r"""
(function(){
  var input = document.getElementById('q');
  var box = document.getElementById('search-results');
  if(!input || !box) return;
  function norm(s){ return (s||'').toLowerCase().replace(/\s+/g,''); }
  function render(){
    var arr = window.__GENRANK_INDEX__ || null;
    if(!arr){
      box.innerHTML = '<div class="note">검색 목록을 불러오지 못했습니다. <button class="abtn sm" type="button" id="retry-index">다시 시도</button></div>';
      var b = document.getElementById('retry-index');
      if(b) b.addEventListener('click', function(){
        box.innerHTML = '<div class="skel" style="width:80%"></div><div class="skel" style="width:60%"></div>';
        var s = document.createElement('script'); s.src = 'assets/index.js';
        s.onload = function(){ run(); }; s.onerror = function(){ render(); };
        document.body.appendChild(s);
      });
      return;
    }
    var raw = input.value.trim();
    if(!raw){ box.innerHTML=''; return; }
    var k = norm(raw);
    try{
      var hits = [];
      for(var i=0;i<arr.length;i++){
        var d = arr[i];
        if(norm(d.t).indexOf(k) >= 0 || (norm(d.cat) && norm(d.cat).indexOf(k) >= 0) || norm(d.w).indexOf(k) >= 0){ hits.push(d); }
      }
      hits = hits.slice(0, 30);
      if(!hits.length){ box.innerHTML = '<p class="small">이 말이 들어간 질문이나 1위 브랜드가 없습니다. 카테고리 칩에서 골라 보세요.</p>'; return; }
      var out = '';
      for(var j=0;j<hits.length;j++){
        var x = hits[j];
        out += '<a class="sr" href="'+x.u+'"><div class="s-cat">'+x.cat+'</div><div class="qtext">'+x.h+'</div><div class="s-win">이번 주 1위 · '+x.hw+'</div></a>';
      }
      box.innerHTML = out;
    }catch(e){
      box.innerHTML = '<div class="note">검색 중 문제가 생겼습니다. <button class="abtn sm" type="button" onclick="location.reload()">다시 불러오기</button></div>';
    }
  }
  var timer = null;
  function run(){
    if(!input.value.trim()){ box.innerHTML=''; return; }
    box.innerHTML = '<div class="skel" style="width:70%"></div><div class="skel" style="width:55%"></div><div class="skel" style="width:80%"></div>';
    clearTimeout(timer);
    timer = setTimeout(render, 120);
  }
  input.addEventListener('input', run);
})();
"""

# 모든 페이지에 공통으로 넣는 스크립트: 살 것 목록(localStorage)·공유 복사·데이터 상태·오류 대체 UI
PLAN_JS = r"""
(function(){
  var KEY='genrank_plan_v1', BKEY='genrank_budget_v1';
  var PREFIX=(document.body&&document.body.getAttribute('data-prefix'))||'';
  var mem=[], storageOk=true;
  function read(){
    try{ var raw=localStorage.getItem(KEY); return raw?JSON.parse(raw):[]; }
    catch(e){ storageOk=false; return mem; }
  }
  function write(list){
    mem=list;
    try{ localStorage.setItem(KEY, JSON.stringify(list)); }catch(e){ storageOk=false; }
  }
  function esc(s){ return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];}); }
  function toast(msg){
    var t=document.getElementById('toast');
    if(!t){ t=document.createElement('div'); t.id='toast'; t.setAttribute('role','status'); document.body.appendChild(t); }
    t.textContent=msg; t.className='show';
    clearTimeout(t._tm); t._tm=setTimeout(function(){ t.className=''; }, 2400);
  }
  function copyText(text, cb){
    function fallback(){
      try{
        var ta=document.createElement('textarea'); ta.value=text; ta.style.position='fixed'; ta.style.opacity='0';
        document.body.appendChild(ta); ta.select(); var ok=document.execCommand('copy'); document.body.removeChild(ta); cb(ok);
      }catch(e){ cb(false); }
    }
    if(navigator.clipboard && navigator.clipboard.writeText){
      navigator.clipboard.writeText(text).then(function(){cb(true);}, fallback);
    } else { fallback(); }
  }
  function findIdx(list, id){ for(var i=0;i<list.length;i++){ if(list[i].id===id) return i; } return -1; }
  function syncButtons(){
    var l=read(); var btns=document.querySelectorAll('[data-plan-add]');
    for(var i=0;i<btns.length;i++){
      var b=btns[i]; var on=findIdx(l, b.getAttribute('data-id'))>=0;
      b.setAttribute('aria-pressed', on?'true':'false');
      if(on) b.classList.add('on'); else b.classList.remove('on');
      b.textContent = on ? '✓ 담김 (빼기)' : '＋ 살 것 담기';
    }
    var c=document.getElementById('plan-count'); if(c){ c.textContent = l.length ? (' (' + l.length + ')') : ''; }
  }
  function won(n){ try{ return Number(n).toLocaleString('ko-KR')+'원'; }catch(e){ return n+'원'; } }
  function getBudget(){ try{ var b=localStorage.getItem(BKEY); return b?Number(b):0; }catch(e){ return 0; } }
  function total(){
    var box=document.getElementById('plan-total'); if(!box) return;
    var list=read(); var sum=0, priced=0, i;
    for(i=0;i<list.length;i++){ if(list[i].price){ sum+=Number(list[i].price)||0; priced++; } }
    var budget=getBudget();
    var html='<div class="row"><span>담은 것</span><b>'+list.length+'개</b></div>'+
      '<div class="row"><span>가격을 적은 것</span><b>'+priced+'개</b></div>'+
      '<div class="row"><span>합계</span><b>'+won(sum)+'</b></div>';
    if(budget>0){
      var left=budget-sum;
      html+='<div class="row"><span>예산</span><b>'+won(budget)+'</b></div>'+
        '<div class="row '+(left<0?'over':'')+'"><span>'+(left<0?'예산 초과':'남는 예산')+'</span><b>'+won(Math.abs(left))+'</b></div>';
    } else {
      html+='<div class="row"><span>예산</span><span class="small">위에 넣으면 남는 예산을 계산합니다</span></div>';
    }
    box.innerHTML=html;
  }
  function renderPlan(){
    var box=document.getElementById('plan-list'); if(!box) return;
    var banner=document.getElementById('plan-banner');
    if(banner) banner.innerHTML = storageOk ? '' : '<div class="banner">브라우저가 저장(localStorage)을 막고 있어 이 화면을 닫으면 목록이 사라집니다. 시크릿 모드가 아니면 정상 저장됩니다.</div>';
    var list=read();
    if(!list.length){
      box.innerHTML='<div class="note">아직 담은 것이 없습니다. <a href="index.html">첫 화면</a>이나 <a href="vs/products-baby-diapering.html">기저귀 대조 화면</a>에서 “＋ 살 것 담기”를 눌러 보세요.</div>';
      total(); return;
    }
    var html='';
    for(var i=0;i<list.length;i++){
      var it=list[i];
      html += '<div class="plan-item">'
        + '<div><div class="p-cat">'+esc(it.cat)+'</div><div class="p-brand">'+esc(it.brand)+'</div>'
        + '<div class="p-q">'+esc(it.q)+'</div>'
        + '<div class="act-btns">'
        + '<a class="abtn sm" href="'+esc(it.danawa)+'" target="_blank" rel="noopener">다나와 최저가 ↗</a>'
        + '<a class="abtn sm" href="'+esc(it.naver)+'" target="_blank" rel="noopener">네이버 쇼핑 ↗</a>'
        + '<a class="abtn sm" href="'+esc(it.coupang)+'" target="_blank" rel="noopener">쿠팡 ↗</a>'
        + '<a class="abtn sm" href="'+esc(it.url)+'">질문 화면</a>'
        + '</div></div>'
        + '<div class="plan-side"><input class="p-price" type="number" min="0" step="1000" inputmode="numeric" placeholder="가격(원)" value="'+esc(it.price||'')+'" data-price="'+esc(it.id)+'" aria-label="'+esc(it.brand)+' 가격">'
        + '<button class="abtn sm" type="button" data-plan-remove="'+esc(it.id)+'">빼기</button></div>'
        + '</div>';
    }
    box.innerHTML=html; total();
  }
  function planText(){
    var list=read(); var out='[가성비라고 물으면 — 내 살 것 목록]';
    var sum=0;
    for(var i=0;i<list.length;i++){
      var it=list[i]; if(it.price) sum+=Number(it.price)||0;
      out += '\n'+(i+1)+'. '+it.cat+' · '+it.brand+' — “'+it.q+'”'+(it.price?(' · '+won(it.price)):'');
    }
    if(sum) out += '\n합계: '+won(sum);
    var budget=getBudget(); if(budget>0) out += ' / 예산 '+won(budget)+(sum<=budget?(' (남음 '+won(budget-sum)+')'):(' (초과 '+won(sum-budget)+')'));
    out += '\n출처: GenRank.com · '+location.origin+location.pathname.replace(/plan\.html?$/, '');
    return out;
  }
  document.addEventListener('click', function(ev){
    var t=ev.target;
    while(t && t!==document && !(t.getAttribute && (t.getAttribute('data-plan-add')!==null || t.getAttribute('data-plan-remove')!==null || t.getAttribute('data-copy-text')!==null || t.id==='plan-copy' || t.id==='plan-clear' || t.getAttribute('data-retry-status')!==null))) t=t.parentNode;
    if(!t || t===document) return;
    if(t.getAttribute('data-plan-add')!==null){
      ev.preventDefault();
      var id=t.getAttribute('data-id'); var list=read(); var idx=findIdx(list,id);
      if(idx>=0){ list.splice(idx,1); write(list); syncButtons(); renderPlan(); toast('목록에서 뺐어요'); }
      else {
        list.push({id:id, brand:t.getAttribute('data-brand'), cat:t.getAttribute('data-cat'), q:t.getAttribute('data-q'),
          url:t.getAttribute('data-url'), danawa:t.getAttribute('data-danawa'), naver:t.getAttribute('data-naver'), coupang:t.getAttribute('data-coupang'), price:''});
        write(list); syncButtons(); renderPlan(); toast('살 것 목록에 담았어요 — 상단 “내 목록”에서 확인');
      }
      return;
    }
    if(t.getAttribute('data-plan-remove')!==null){
      var rid=t.getAttribute('data-plan-remove'); var l2=read(); var k=findIdx(l2,rid); if(k>=0){ l2.splice(k,1); write(l2); syncButtons(); renderPlan(); toast('목록에서 뺐어요'); }
      return;
    }
    if(t.getAttribute('data-copy-text')!==null){
      copyText(t.getAttribute('data-copy-text'), function(ok){ toast(ok?'복사했어요 — 카카오톡·메모장에 붙여넣기':'복사가 막혔어요. 길게 눌러 직접 복사해 주세요.'); });
      return;
    }
    if(t.id==='plan-copy'){ copyText(planText(), function(ok){ toast(ok?'목록 전체를 복사했어요 — 카카오톡·메모장에 붙여넣기':'복사가 막혔어요. 직접 선택해 복사해 주세요.'); }); return; }
    if(t.id==='plan-clear'){ if(window.confirm('담은 것을 모두 비울까요?')){ write([]); syncButtons(); renderPlan(); toast('목록을 비웠어요'); } return; }
    if(t.getAttribute('data-retry-status')!==null){ loadStatus(); return; }
  });
  document.addEventListener('input', function(ev){
    var t=ev.target;
    if(t && t.getAttribute && t.getAttribute('data-price')!==null){
      var id=t.getAttribute('data-price'); var l=read(); var k=findIdx(l,id);
      if(k>=0){ l[k].price=t.value; write(l); total(); }
      return;
    }
    if(t && t.id==='budget'){ try{ localStorage.setItem(BKEY, t.value||''); }catch(e){} total(); }
  });
  function loadStatus(){
    var el=document.getElementById('data-status'); if(!el) return;
    el.innerHTML='<span class="skel" style="display:inline-block;width:180px;height:10px;margin:0"></span>';
    var ctl = (window.AbortController ? new AbortController() : null);
    var tm = setTimeout(function(){ if(ctl) ctl.abort(); }, 6000);
    fetch(PREFIX+'status.json', {cache:'no-store', signal: ctl?ctl.signal:undefined}).then(function(r){ if(!r.ok) throw new Error('HTTP '+r.status); return r.json(); }).then(function(s){
      clearTimeout(tm);
      var lr=s.last_refresh||{};
      var note;
      if(lr.status==='ok'){ note='자동 갱신 성공'+(lr.finished_at?(' ('+lr.finished_at+')'):'')+' · '+s.week_start+' 주 측정 · 출처: GenRank.com'; }
      else if(lr.status){ note='자동 갱신 실패('+(lr.note||'오류')+') — 캐시된 데이터로 표시 중 · '+s.week_start+' 주 측정 · 출처: GenRank.com'; }
      else { note=s.week_start+' 주 측정 · 출처: GenRank.com'; }
      el.textContent='데이터 상태: '+note;
    }).catch(function(){
      clearTimeout(tm);
      el.innerHTML='데이터 상태를 불러오지 못했습니다 — 캐시된 화면으로 표시 중.<button type="button" data-retry-status="1">다시 시도</button>';
    });
  }
  function init(){
    var b=document.getElementById('budget'); if(b){ b.value = getBudget()||''; }
    syncButtons(); renderPlan(); loadStatus();
  }
  if(document.readyState==='loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
"""


def short_cat(name: str) -> str:
    return re.split(r" 및 |·|/|, ", name)[0].strip()


def market_links(brand: str, cat_name: str) -> dict:
    kw = f"{brand} {short_cat(cat_name)}".strip()
    q = urllib.parse.quote(kw)
    return {
        "danawa": f"https://search.danawa.com/dsearch.php?query={q}",
        "naver": f"https://search.shopping.naver.com/search/all?query={q}",
        "coupang": f"https://www.coupang.com/np/search?q={q}",
    }


def action_card(prefix: str, cat_key: str, cat_name: str, entries: list[dict]) -> str:
    """결과 뒤 바로 할 일 — 최저가 비교 링크 · 살 것 담기 · 공유 복사."""
    rows = []
    for e in entries:
        brand = e["brand"]
        if not brand or brand == "—":
            continue
        lk = market_links(brand, cat_name)
        item_id = f"{e['q_slug']}__{e.get('brand_slug') or brand}"
        share = (f"[가성비라고 물으면] {cat_name} · {e['label']} {brand} — “{e['q_text']}” "
                 f"(GenRank.com {WEEK_START} 주 측정) {SITE_URL}/q/{e['q_slug']}.html")
        rows.append(
            f'<div class="act-row">'
            f'<div class="act-name"><span class="act-lab">{h(e["label"])}</span><b>{h(brand)}</b></div>'
            f'<div class="act-btns">'
            f'<a class="abtn" href="{lk["danawa"]}" target="_blank" rel="noopener">다나와 최저가 비교 ↗</a>'
            f'<a class="abtn" href="{lk["naver"]}" target="_blank" rel="noopener">네이버 쇼핑 가격 ↗</a>'
            f'<a class="abtn" href="{lk["coupang"]}" target="_blank" rel="noopener">쿠팡 검색 ↗</a>'
            f'<button class="abtn primary" type="button" data-plan-add data-id="{h(item_id)}" data-brand="{h(brand)}" '
            f'data-cat="{h(cat_name)}" data-q="{h(e["q_text"])}" data-url="q/{h(e["q_slug"])}.html" '
            f'data-danawa="{lk["danawa"]}" data-naver="{lk["naver"]}" data-coupang="{lk["coupang"]}">＋ 살 것 담기</button>'
            f'<button class="abtn" type="button" data-copy-text="{h(share)}">공유 문구 복사</button>'
            f'</div></div>'
        )
    if not rows:
        return ""
    return (
        '<div class="act">'
        '<p class="act-k">결과 뒤 바로 할 일</p>'
        + "".join(rows) +
        '<p class="act-note small">가격은 각 쇼핑몰의 검색 결과에서 확인하세요 — 이 화면은 가격을 지어내지 않고 검색으로 연결만 합니다. '
        f'담은 것은 <a href="{prefix}plan.html">내 살 것 목록·예산 계산기</a>에서 한 번에 복사합니다.</p>'
        '</div>'
    )


def switch_index(b: dict, g: dict) -> tuple[int | None, int]:
    """가성비 전환 지수(0~100): 정석 상위 5와 가성비 상위 5의 브랜드 집합이 바뀐 정도."""
    if not b.get("top") or not g.get("top"):
        return None, 0
    fb = {brand_family(x["name"]) for x in b["top"][:5]}
    fg = {brand_family(x["name"]) for x in g["top"][:5]}
    overlap = len(fb & fg)
    return round(100 * (1 - overlap / 5)), overlap


def sw_band(si: int | None) -> tuple[str, str]:
    if si is None:
        return "—", ""
    if si >= 80:
        return "완전히 다른 선택", "flip"
    if si >= 40:
        return "일부 겹침", ""
    return "같은 선택지", "same"


def si_bar_li(p: dict, cats: dict, prefix: str = "", rank: int | None = None) -> str:
    """전환 지수 막대 한 줄."""
    c = cats[p["cat"]]
    si = p["si"] if p["si"] is not None else 0
    band, cls = sw_band(p["si"])
    bw = p["bw"]["name"] if p["bw"] else "—"
    gw = p["gw"]["name"] if p["gw"] else "—"
    tag = '<span class="tag flip">1위 바뀜</span>' if p["flip"] else '<span class="tag same">같은 브랜드</span>'
    rk = f'<span class="bar-sub">{rank}. </span>' if rank else ""
    return (
        f'<li><div class="bar-top"><span>{rk}<a href="{prefix}vs/{p["cat"]}.html"><b>{h(c["name"])}</b></a> '
        f'<span class="bar-sub">“{h(p["best"]["text"])}” vs “{h(p["gas"]["text"])}”</span></span>'
        f'<span class="bar-num">{si}점 <span class="tag-soft">{band}</span></span></div>'
        f'<div class="bar-track"><span class="bar-fill{("" if p["flip"] else " same")}" style="width:{si}%"></span></div>'
        f'<div class="bar-sub">{h(bw)} → {h(gw)} · {tag} · 상위 5개 중 {p["ov"]}개 겹침</div></li>'
    )


def og_png(path: Path, title: str, sub: str, big: str | None = None):
    """1200x630 공유 그림. 글꼴이 없는 환경(CI 등)에서는 기존 파일을 유지한다."""
    W, H = 1200, 630
    f_sub = find_font(SANS_FONTS, 26)
    f_title = find_font(SERIF_FONTS, 62 if len(title) <= 22 else 50)
    f_big = find_font(SERIF_FONTS, 120)
    if not (f_sub and f_title and f_big):
        if path.exists():
            return
        # 글꼴도 없고 기존 그림도 없으면 건너뜀 (빌드는 계속)
        print("skip og (no font):", path.name)
        return
    img = Image.new("RGB", (W, H), "#f6f1e7")
    d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 14], fill="#b4441f")
    d.text((70, 64), sub, font=f_sub, fill="#6c6659")
    y = 130
    if big:
        d.text((70, y), big, font=f_big, fill="#201d18")
        y += 150
    # wrap title by 14 chars
    line = ""
    lines = []
    for ch in title:
        if len(line) >= 15:
            lines.append(line)
            line = ""
        line += ch
    if line:
        lines.append(line)
    for ln in lines[:4]:
        d.text((70, y), ln, font=f_title, fill="#201d18")
        y += int(f_title.size * 1.3)
    d.text((70, H - 70), f"GenRank.com 데이터 · {WEEK_START} 주 측정 · 출처: GenRank.com", font=f_sub, fill="#6c6659")
    import io
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    data = buf.getvalue()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists() or path.read_bytes() != data:
        path.write_bytes(data)


QCOUNT = 0


def nav(prefix: str) -> str:
    return (
        '<header class="top">'
        f'<a class="brand" href="{prefix}index.html">{SITE_NAME}</a>'
        f'<nav><a href="{prefix}compare.html">가성비 대조표</a>'
        f'<a href="{prefix}switch.html">전환 지수</a>'
        f'<a href="{prefix}age.html">개월 수</a>'
        f'<a href="{prefix}questions.html">질문 {QCOUNT}</a>'
        f'<a href="{prefix}plan.html">내 목록<span id="plan-count"></span></a>'
        f'<a href="{prefix}about.html">이 화면에 대하여</a></nav>'
        '</header>'
    )


def page(*, title: str, desc: str, prefix: str, body: str, og: str, extra_js: str = "", canonical: str = "") -> str:
    if ORIGIN:
        canonical = f"{ORIGIN}/{canonical}" if canonical else ORIGIN + "/"
        og = f"{ORIGIN}/{og}"
    return (
        "<!doctype html>\n<html lang=\"ko\">\n<head>\n<meta charset=\"utf-8\">\n"
        '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
        f"<title>{h(title)}</title>\n"
        f'<meta name="description" content="{h(desc)}">\n'
        f'<link rel="canonical" href="{h(canonical)}">\n'
        f'<meta property="og:title" content="{h(title)}">\n'
        f'<meta property="og:description" content="{h(desc)}">\n'
        f'<meta property="og:image" content="{h(og)}">\n'
        f'<meta property="og:type" content="website">\n'
        f'<meta name="twitter:card" content="summary_large_image">\n'
        f'<link rel="stylesheet" href="{prefix}assets/style.css">\n'
        f'<link rel="alternate" type="application/rss+xml" title="{h(SITE_NAME)} 주간 갱신" href="{prefix}feed.xml">\n'
        f"</head>\n<body data-prefix=\"{prefix}\">\n"
        f'<div class="wrap">{nav(prefix)}{body}'
        '<footer class="foot"><p>수치는 모두 GenRank.com API v2 (방법론 v7.2)의 2026-12-20 주 응답에서 계산했습니다. '
        '화면의 순위·비율은 저희가 다시 센 값이며 GenRank.com의 공식 발표가 아닙니다. '
        f'<a href="{GENRANK}/contest">GenRank.com 개발·영상 공모전 2027</a> 출품작 · 출처: GenRank.com</p>'
        '<p class="status-line" id="data-status" aria-live="polite">데이터 상태 확인 중…</p></footer>'
        "</div>\n"
        + (f"<script>{extra_js}</script>" if extra_js else "")
        + f'\n<script src="{prefix}assets/plan.js"></script>\n</body>\n</html>\n'
    )


def pct(x: float) -> str:
    return f"{round(x * 100):d}%"


def build():
    global QCOUNT, WEEK_START, WEEK_LABEL, METHODOLOGY, REFRESH_STATUS
    cats, questions, runs, models, parent = load()
    QCOUNT = len(questions)

    # 측정 주·방법론은 데이터에서 읽는다 (주간 자동 갱신 때 바뀜)
    weeks = [q.get("week_start") for q in questions.values() if q.get("week_start")]
    if weeks:
        WEEK_START = max(weeks)
    _, _mm, _dd = WEEK_START.split("-")
    WEEK_LABEL = f"{int(_mm)}월 {int(_dd)}일"
    try:
        vers = [json.loads(p.read_text()).get("meta", {}).get("methodology_version") for p in sorted((DATA / "cat_rank").glob("*.json"))]
        vers = [v for v in vers if v]
        if vers:
            METHODOLOGY = max(set(vers), key=vers.count)
    except Exception:
        pass
    rf = DATA / "refresh_status.json"
    REFRESH_STATUS = json.loads(rf.read_text()) if rf.exists() else None
    if REFRESH_STATUS is None:
        REFRESH_STATUS = {"status": "ok", "finished_at": "2026-12-23 13:50 KST", "note": "수동 빌드(저장된 API 응답)"}
    print(f"week {WEEK_START} · methodology {METHODOLOGY} · refresh {REFRESH_STATUS.get('status')}")

    # 다음 주간 자동 갱신 시각 (매주 월요일 09:00 KST cron: '0 0 * * 1')
    global NEXT_REFRESH
    now_kst = datetime.now(timezone(timedelta(hours=9)))
    ahead = (0 - now_kst.weekday()) % 7
    if ahead == 0 and now_kst.hour >= 9:
        ahead = 7
    nxt = (now_kst + timedelta(days=ahead)).replace(hour=9, minute=0, second=0, microsecond=0)
    NEXT_REFRESH = f"{nxt.strftime('%Y-%m-%d')} ({WEEK_KO[nxt.weekday()]}) 09:00 KST"

    # 정리: 카테고리별 질문
    by_cat: dict[str, list[str]] = {}
    for s, q in questions.items():
        if q["cat"]:
            by_cat.setdefault(q["cat"], []).append(s)
    for k in by_cat:
        by_cat[k].sort(key=lambda s: (-(questions[s]["top"][0]["rate"] if questions[s]["top"] else 0), questions[s]["text"]))

    # 가성비 대조
    pairs = []
    for cat_key, best_slug, gas_slug in PAIRS:
        if best_slug not in questions or gas_slug not in questions:
            print("MISSING PAIR", cat_key, best_slug, gas_slug)
            continue
        b, g = questions[best_slug], questions[gas_slug]
        bw = b["top"][0] if b["top"] else None
        gw = g["top"][0] if g["top"] else None
        flip = bool(bw and gw and brand_family(bw["name"]) != brand_family(gw["name"]))
        si, ov = switch_index(b, g)
        pairs.append({"cat": cat_key, "best": b, "gas": g, "bw": bw, "gw": gw, "flip": flip, "si": si, "ov": ov,
                      "best_link": f"{GENRANK}/q/{best_slug}", "gas_link": f"{GENRANK}/q/{gas_slug}"})
    n_flip = sum(1 for p in pairs if p["flip"])
    n_cats = len({p["cat"] for p in pairs})
    si_vals = [p["si"] for p in pairs if p["si"] is not None]
    si_avg = round(sum(si_vals) / len(si_vals)) if si_vals else 0
    si_flip_avg = round(sum(p["si"] for p in pairs if p["flip"] and p["si"] is not None) / max(1, sum(1 for p in pairs if p["flip"] and p["si"] is not None)))
    si_same_avg = round(sum(p["si"] for p in pairs if not p["flip"] and p["si"] is not None) / max(1, sum(1 for p in pairs if not p["flip"] and p["si"] is not None)))
    n_high = sum(1 for p in pairs if p["si"] is not None and p["si"] >= 80)
    n_low = sum(1 for p in pairs if p["si"] is not None and p["si"] < 40)

    DIST.mkdir(parents=True, exist_ok=True)
    for sub in ("c", "vs", "q"):
        if (DIST / sub).exists():
            shutil.rmtree(DIST / sub)
    (DIST / "assets").mkdir(parents=True, exist_ok=True)
    (DIST / "og").mkdir(parents=True, exist_ok=True)
    (DIST / "assets/style.css").write_text(CSS)
    (DIST / "assets/plan.js").write_text(PLAN_JS)

    # 자동 갱신 상태 (정적 JSON — 각 페이지가 fetch 로 읽고 실패 시 캐시 안내+재시도)
    (DIST / "status.json").write_text(json.dumps({
        "week_start": WEEK_START, "methodology": METHODOLOGY,
        "last_refresh": REFRESH_STATUS,
        "source": "GenRank.com API v2",
    }, ensure_ascii=False, indent=1))

    # ---- 데이터 인덱스 (검색용)
    idx = []
    for s, q in questions.items():
        if not q["top"]:
            continue
        idx.append({
            "t": q["text"], "s": s, "cat": cats[q["cat"]]["name"] if q["cat"] in cats else "",
            "w": q["top"][0]["name"], "u": f"q/{s}.html",
            "h": h(q["text"]), "hw": h(q["top"][0]["name"]),
        })
    (DIST / "data.json").write_text(json.dumps(idx, ensure_ascii=False))
    (DIST / "assets/index.js").write_text("window.__GENRANK_INDEX__=" + json.dumps(idx, ensure_ascii=False) + ";")

    # ---- 첫 화면
    flip_rows = []
    for p in sorted(pairs, key=lambda x: (not x["flip"], cats[x["cat"]]["name"])):
        c = cats[p["cat"]]
        if p["flip"]:
            flip_rows.append(
                f'<div class="row">'
                f'<span class="cat">{h(c["name"])} · <span class="tag flip">1위 바뀜</span></span>'
                f'<a class="pair" href="vs/{p["cat"]}.html"><span class="a">{h(p["bw"]["name"])}</span> → <span class="b">{h(p["gw"]["name"])}</span></a>'
                f'<span class="small">“<a href="{p["best_link"]}">{h(p["best"]["text"])}</a>” vs “<a href="{p["gas_link"]}">{h(p["gas"]["text"])}</a>”</span></div>'
            )
    changed_cats = []
    for k, c in cats.items():
        rk = c["rankings"]
        if rk and rk[0]["rank"] == 1 and rk[0].get("previous_rank") not in (1, None):
            changed_cats.append((k, c["name"], rk[0]["name"], rk[0]["previous_rank"]))

    chips = "".join(f'<li><a href="c/{k}.html">{h(c["name"])}</a></li>' for k, c in sorted(cats.items(), key=lambda kv: kv[1]["name"]))
    si_top = sorted([p for p in pairs if p["si"] is not None], key=lambda p: (-p["si"], cats[p["cat"]]["name"]))[:5]
    body = f"""
<main>
<p class="kicker">GenRank.com · 2026-12-20 측정 · {len(questions)}개 질문</p>
<h1>가성비라고 물으면,<br>1위가 바뀐다</h1>
<p class="lead">아기·아동 용품 {n_cats}개 카테고리에서 GenRank.com에 <b>“가장 좋은 ○○”</b>이라고 물었을 때의 1위와,
<b>“가성비 좋은 ○○”</b>이라고 물었을 때의 1위를 나란히 놓았습니다.
{len(pairs)}쌍 가운데 <b>{n_flip}쌍</b>에서 1위 브랜드가 달랐습니다.</p>

<p class="bignum">{n_flip}<small>/ {len(pairs)}쌍에서 1위가 달랐습니다</small></p>
<div class="insight-grid">
  <div class="insight"><div class="bignum">{n_flip}<small>쌍</small></div><p class="small">“가성비”라고 물으면 1위 브랜드가 <b>바뀐</b> 쌍</p></div>
  <div class="insight"><div class="bignum">{len(pairs) - n_flip}<small>쌍</small></div><p class="small">같은 브랜드가 1위를 지킨 쌍</p></div>
  <div class="insight"><div class="bignum">{si_avg}<small>점</small></div><p class="small">평균 전환 지수 (1위 바뀜 {si_flip_avg} · 같은 브랜드 {si_same_avg})</p></div>
</div>
<p class="small">‘가성비 전환 지수’는 정석 질문과 가성비 질문의 <b>상위 5개 브랜드 집합이 바뀐 정도</b>(0~100)입니다. 80점 이상 {n_high}쌍 · 40점 미만 {n_low}쌍. <a href="switch.html">전환 지수 전체 랭킹 →</a></p>
<p class="small">같은 카테고리에서 “가성비”가 붙은 질문과 그에 대응하는 “가장 좋은” 질문을 짝지어 비교한 값입니다(짝짓기는 <a href="about.html">이 화면에 대하여</a>).</p>

<div class="act">
<p class="act-k">결과 뒤 바로 할 일</p>
<p style="margin:0 0 6px"><b>1위 브랜드</b>를 보고 끝나지 않도록, 각 대조·질문 화면에는 <b>다나와·네이버 쇼핑·쿠팡 최저가 검색</b> 링크와 <b>＋ 살 것 담기</b>(브라우저 localStorage), <b>공유 문구 복사</b> 버튼이 붙어 있습니다.</p>
<p class="small" style="margin:0">담은 것은 <a href="plan.html"><b>내 살 것 목록·예산 계산기</b></a>에서 모아 보고, 카카오톡·메모장에 한 번에 복사합니다.</p>
</div>

<h2>바뀐 것부터</h2>
<div class="home-list">
{''.join(flip_rows)}
</div>
<p class="small"><a href="compare.html">가성비 대조표 전체 보기 →</a></p>

<h2>질문 찾기</h2>
<p class="small">기저귀, 유모차, 장난감, 침대처럼 물건 이름이나 브랜드 이름을 넣어 보세요.</p>
<div class="searchbox"><input id="q" type="search" placeholder="예: 기저귀, 유모차, 다이소" autocomplete="off" aria-label="질문이나 브랜드 찾기"></div>
<div id="search-results" aria-live="polite"></div>

<h2>카테고리 {len(cats)}개</h2>
<ul class="chips">{chips}</ul>

<h2>가성비 전환 지수 상위 5</h2>
<ol class="bars">{''.join(si_bar_li(p, cats, "", i) for i, p in enumerate(si_top, 1))}</ol>
<p class="small"><a href="switch.html">전환 지수 전체 {len(pairs)}쌍 랭킹 보기 →</a></p>

<h2>이번 주({WEEK_LABEL}) 1위가 바뀐 카테고리</h2>
{('<ul class="plain">' + ''.join(f'<li><a href="c/{k}.html">{h(nm)}</a> · 이번 주 1위 <b>{h(w)}</b> (지난주 {pr}위 → 1위)</li>' for k, nm, w, pr in changed_cats) + '</ul>') if changed_cats else '<p class="small">이번 주에 1위가 새로 바뀐 카테고리는 없습니다. 지난주와 같은 1위가 이어지고 있습니다.</p>'}
<p class="small"><b>다음 자동 갱신: {NEXT_REFRESH}</b> — GitHub Actions가 매주 월요일 09:00 KST에 새 측정 주를 받아 이 화면을 다시 만듭니다. <a href="feed.xml">RSS로 구독</a>하면 새 주가 반영될 때 받아 볼 수 있습니다.</p>

<h2>이 데이터가 나온 곳</h2>
<p class="small">질문·순위·비율은 모두 <a href="https://www.genrank.com/ko-kr/contest">GenRank.com API v2</a>의 응답입니다.
화면의 “언급 15/24”는 6개 AI 서비스의 최근 4주 답변 24개 가운데 그 브랜드를 부른 답의 수이고,
‘가중 언급률’은 AI 서비스마다 다른 가중치(모델 6곳)를 곱해 다시 계산한 값입니다. GenRank.com 공식 점수는 아닙니다.</p>
</main>
"""
    og_png(DIST / "og/main.png", "가성비라고 물으면, 1위가 바뀐다", SITE_TAGLINE, f"{n_flip}/{len(pairs)}")
    (DIST / "index.html").write_text(page(
        title=f"{SITE_NAME} — {SITE_TAGLINE}", desc=f"GenRank.com에 '가성비 좋은 ○○'이라고 물으면 '가장 좋은 ○○'과 1위가 달라집니다. 아기·아동 용품 {n_cats}개 카테고리 {len(pairs)}쌍 가운데 {n_flip}쌍에서 1위가 바뀌었습니다(2026-12-20 측정).",
        prefix="", body=body, og="og/main.png", canonical="index.html",
        extra_js='<script src="assets/index.js"></script>' if False else "") + "")
    # index 는 별도 스크립트 로드가 필요 (JS 안에 window 변수)
    idx_html = (DIST / "index.html").read_text().replace("</body>", '<script src="assets/index.js"></script>\n<script>' + JS + "</script>\n</body>")
    (DIST / "index.html").write_text(idx_html)

    # ---- 카테고리 페이지
    for k, c in cats.items():
        qslugs = by_cat.get(k, [])
        rows = []
        for r in c["rankings"]:
            pr = r.get("previous_rank")
            if pr is None:
                d = '<span class="new">신규</span>'
            elif pr > r["rank"]:
                d = f'<span class="up">▲{pr - r["rank"]}</span>'
            elif pr < r["rank"]:
                d = f'<span class="down">▼{r["rank"] - pr}</span>'
            else:
                d = '<span class="down">—</span>'
            rows.append(
                f'<li><span><a class="rank-name" href="{GENRANK}/e/{r["slug"]}">{h(r["name"])}</a></span>'
                f'<span class="rank-num">{d} · {r["score"]:.1f}</span></li>'
            )
        qrows = []
        for s in qslugs:
            q = questions[s]
            if not q["top"]:
                continue
            t1 = q["top"][0]
            qrows.append(
                f'<li><div><a class="qtext" href="../q/{s}.html">{h(q["text"])}</a>'
                f'<div class="small">1위 {h(t1["name"])} · 언급 {t1["mentions"]}/{t1["trials"]} · 가중 언급률 {pct(t1["rate"])}</div></div>'
                f'<span class="rank-num"><a href="{GENRANK}/q/{s}">GenRank 질문 페이지 ↗</a></span></li>'
            )
        # 이 카테고리의 가성비 대조
        vsp = [p for p in pairs if p["cat"] == k]
        vsblock = ""
        if vsp:
            parts = []
            for p in vsp:
                bw, gw = p["bw"], p["gw"]
                tag = '<span class="tag flip">1위 바뀜</span>' if p["flip"] else '<span class="tag same">같은 브랜드</span>'
                parts.append(f"""
<div class="vs">
  <div><div class="lab">정석 · “{h(p['best']['text'])}”</div><div class="win">{h(bw['name']) if bw else '—'}</div><div class="num">언급 {bw['mentions'] if bw else 0}/{bw['trials'] if bw else 0} · 가중 {pct(bw['rate']) if bw else '—'}</div></div>
  <div><div class="lab">가성비 · “{h(p['gas']['text'])}”</div><div class="win">{h(gw['name']) if gw else '—'}</div><div class="num">언급 {gw['mentions'] if gw else 0}/{gw['trials'] if gw else 0} · 가중 {pct(gw['rate']) if gw else '—'}</div></div>
</div>
<p class="small">{tag} · <a href="../vs/{k}.html">이 카테고리 가성비 대조표</a> · <a href="{GENRANK}/q/{p['best']['slug']}">질문 원문(정석) ↗</a> · <a href="{GENRANK}/q/{p['gas']['slug']}">질문 원문(가성비) ↗</a></p>""")
            vsblock = "<h2>가성비라고 물으면</h2>" + "".join(parts)
            entries = []
            for p in vsp:
                for lab, qq, ww in (("정석 1위", p["best"], p["bw"]), ("가성비 1위", p["gas"], p["gw"])):
                    if ww:
                        entries.append({"label": lab, "brand": ww["name"], "brand_slug": ww["slug"],
                                        "q_slug": qq["slug"], "q_text": qq["text"]})
            vsblock += action_card("../", k, c["name"], entries)

        body = f"""
<main>
<p class="kicker">카테고리 · GenRank.com · 2026-12-20</p>
<h1>{h(c['name'])}</h1>
<p class="small">질문 {c['questions']}개 · 브랜드 {c['brands']}곳 · GenRank.com 카테고리 랭킹 상위 {len(c['rankings'])}곳.
<a href="{GENRANK}/c/{k}">GenRank.com의 {h(c['name'])} 페이지 ↗</a></p>
{vsblock}
<h2>GenRank.com 카테고리 순위 (상위 {len(c['rankings'])})</h2>
<ol class="rank">{''.join(rows)}</ol>
<p class="small">점수는 GenRank.com의 카테고리 점수(가중 합산, 무한대 표시)입니다. ▲▼는 지난주 순위 대비.</p>
<h2>이 카테고리의 질문 {len(qslugs)}개</h2>
<ol class="rank">{''.join(qrows)}</ol>
</main>"""
        og_png(DIST / f"og/c-{k}.png", c["name"], f"가성비 대조 · {SITE_TAGLINE}")
        (DIST / "c").mkdir(exist_ok=True)
        (DIST / "c" / f"{k}.html").write_text(page(
            title=f"{c['name']} — GenRank 질문과 이번 주 1위", prefix="../",
            desc=f"{c['name']} 카테고리(GenRank.com 2026-12-20 측정) 질문 {len(qslugs)}개의 이번 주 1위와 카테고리 순위. '가성비' 질문과 '가장 좋은' 질문의 1위를 나란히 비교합니다.",
            body=body, og=f"og/c-{k}.png", canonical=f"c/{k}.html"))

    # ---- 대조표 페이지 (/vs/{cat}.html)
    (DIST / "vs").mkdir(exist_ok=True)
    for k, c in cats.items():
        vsp = [p for p in pairs if p["cat"] == k]
        if not vsp:
            continue
        parts = []
        for p in vsp:
            bw, gw = p["bw"], p["gw"]
            flip = p["flip"]
            band, _ = sw_band(p["si"])
            act = action_card("../", k, c["name"], [
                {"label": "정석 1위", "brand": bw["name"] if bw else "—", "brand_slug": bw["slug"] if bw else "",
                 "q_slug": p["best"]["slug"], "q_text": p["best"]["text"]},
                {"label": "가성비 1위", "brand": gw["name"] if gw else "—", "brand_slug": gw["slug"] if gw else "",
                 "q_slug": p["gas"]["slug"], "q_text": p["gas"]["text"]},
            ])
            parts.append(f"""
<section>
<h2>{h(c['name'])} — {'1위가 바뀝니다' if flip else '1위가 같습니다'}</h2>
<div class="vs">
  <div><div class="lab">정석 · “{h(p['best']['text'])}”</div><div class="win">{h(bw['name']) if bw else '—'}</div><div class="num">언급 {bw['mentions'] if bw else 0}/{bw['trials'] if bw else 0} · 가중 언급률 {pct(bw['rate']) if bw else '—'} · 평균 {bw['mean_rank'] if bw else '—'}위</div></div>
  <div><div class="lab">가성비 · “{h(p['gas']['text'])}”</div><div class="win">{h(gw['name']) if gw else '—'}</div><div class="num">언급 {gw['mentions'] if gw else 0}/{gw['trials'] if gw else 0} · 가중 언급률 {pct(gw['rate']) if gw else '—'} · 평균 {gw['mean_rank'] if gw else '—'}위</div></div>
</div>
<p>{'<span class="tag flip">1위 바뀜</span> 두 질문의 1위 브랜드가 서로 다릅니다.' if flip else '<span class="tag same">같은 브랜드</span> 두 질문의 1위가 같은 브랜드입니다.'} <span class="tag-soft">전환 지수 {p['si'] if p['si'] is not None else '—'}점 · {band}</span> <a href="../switch.html">전환 지수란?</a></p>
{act}
<p class="small">GenRank.com에서 더 보기: <a href="{GENRANK}/q/{p['gas']['slug']}">질문 원문(가성비) ↗</a> · <a href="{GENRANK}/e/{gw['slug'] if gw else ''}">1위 {h(gw['name']) if gw else ''} 브랜드 페이지 ↗</a></p>
<p class="small"><a href="../q/{p['best']['slug']}.html">정석 질문 자세히</a> · <a href="../q/{p['gas']['slug']}.html">가성비 질문 자세히</a> · <a href="{GENRANK}/q/{p['best']['slug']}">GenRank.com 질문 원문(정석) ↗</a></p>
</section>""")
        body = f"""
<main>
<p class="kicker">가성비 대조 · GenRank.com · 2026-12-20</p>
<h1>{h(c['name'])}:<br>가성비라고 물으면</h1>
<p class="lead">같은 카테고리라도 “가성비”라는 말이 붙으면 GenRank.com의 1위가 달라집니다. 이 카테고리의 질문 {len(vsp)}쌍을 나란히 놓았습니다.</p>
{''.join(parts)}
<p class="small"><a href="../c/{k}.html">← {h(c['name'])} 카테고리 전체</a></p>
</main>"""
        og_png(DIST / f"og/vs-{k}.png", f"{c['name']}: 가성비라고 물으면", "정석 1위 vs 가성비 1위")
        (DIST / "vs" / f"{k}.html").write_text(page(
            title=f"{c['name']} 가성비 대조 — '가성비'라고 물으면 1위가 바뀐다", prefix="../",
            desc=f"{c['name']}에서 GenRank.com에 '가장 좋은' 것과 '가성비'를 물었을 때의 1위를 나란히 비교합니다(2026-12-20 측정).",
            body=body, og=f"og/vs-{k}.png", canonical=f"vs/{k}.html"))

    # ---- 대조표 전체
    trs = []
    for p in sorted(pairs, key=lambda x: (not x["flip"], -(x["si"] or 0), cats[x["cat"]]["name"])):
        c = cats[p["cat"]]
        bw, gw = p["bw"], p["gw"]
        band, _ = sw_band(p["si"])
        trs.append(
            f'<tr><td><a href="c/{p["cat"]}.html">{h(c["name"])}</a></td>'
            f'<td>{h(bw["name"]) if bw else "—"}<div class="small">{h(p["best"]["text"])}</div></td>'
            f'<td>{h(gw["name"]) if gw else "—"}<div class="small">{h(p["gas"]["text"])}</div></td>'
            f'<td>{"<span class=\'tag flip\'>바뀜</span>" if p["flip"] else "<span class=\'tag same\'>같음</span>"}</td>'
            f'<td class="mono-num">{p["si"] if p["si"] is not None else "—"}점<div class="small">{band}</div></td>'
            f'<td><a class="abtn sm" href="vs/{p["cat"]}.html">최저가 비교·담기 →</a></td></tr>'
        )
    body = f"""
<main>
<p class="kicker">가성비 대조표 · {len(pairs)}쌍</p>
<h1>가성비 대조표</h1>
<p class="lead">아기·아동 용품 {n_cats}개 카테고리, {len(pairs)}쌍의 질문을 나란히 놓았습니다. {len(pairs)}쌍 가운데 {n_flip}쌍에서 1위 브랜드가 달랐습니다. 평균 전환 지수는 {si_avg}점입니다.</p>
<table class="t">
<thead><tr><th>카테고리</th><th>정석 1위 — “가장 좋은 ○○”</th><th>가성비 1위 — “가성비 좋은 ○○”</th><th>결과</th><th>전환 지수</th><th>행동</th></tr></thead>
<tbody>{''.join(trs)}</tbody></table>
<p class="small">전환 지수: 정석·가성비 상위 5개 브랜드 집합이 바뀐 정도(0~100). <a href="switch.html">전환 지수 랭킹 →</a> · 숫자는 <a href="index.html">첫 화면</a>과 각 질문 페이지에 있습니다. 2026-12-20 주 측정 · 출처: GenRank.com</p>
</main>"""
    og_png(DIST / "og/compare.png", "가성비 대조표", f"{n_flip}/{len(pairs)}쌍에서 1위가 바뀝니다")
    (DIST / "compare.html").write_text(page(
        title="가성비 대조표 — 아기·아동 용품 19쌍", prefix="",
        desc=f"GenRank.com '가장 좋은 ○○' vs '가성비 좋은 ○○' 1위 대조표. {len(pairs)}쌍 가운데 {n_flip}쌍에서 1위가 바뀌었습니다.",
        body=body, og="og/compare.png", canonical="compare.html"))

    # ---- 질문 페이지
    (DIST / "q").mkdir(exist_ok=True)
    for s, q in questions.items():
        c = cats.get(q["cat"], {"name": "", "key": ""})
        cat_html_no = (f'<a href="../c/{c["key"]}.html">{h(c["name"])}</a>' if c.get("key") else "공통 질문")
        if not q["top"]:
            body = f"""
<main>
<p class="kicker">GenRank.com 질문 · 2026-12-20 주 측정</p>
<h1>“{h(q['text'])}”</h1>
<p class="small">카테고리 {cat_html_no} · <a href="{GENRANK}/q/{s}">GenRank.com 질문 페이지 ↗</a></p>
<div class="note">이번 주(2026-12-20)에는 이 질문에 대한 AI 답변이 모이지 않아 순위를 계산할 수 없습니다. GenRank.com 질문 페이지에서 원문을 확인해 주세요.</div>
<p class="small"><a href="../questions.html">← 질문 전체</a></p>
</main>"""
            og_png(DIST / f"og/q-{s}.png", q["text"], "이번 주 답변 없음 · GenRank.com 2026-12-20")
            (DIST / "q" / f"{s}.html").write_text(page(
                title=f"{q['text']} — 이번 주 답변 없음", prefix="../",
                desc=f"GenRank.com 질문 '{q['text']}' — 2026-12-20 주에는 답변이 모이지 않았습니다.",
                body=body, og=f"og/q-{s}.png", canonical=f"q/{s}.html"))
            continue
        rows = []
        for i, t in enumerate(q["top"][:10], 1):
            rows.append(
                f'<li><span><a class="rank-name" href="{GENRANK}/e/{t["slug"]}">{h(t["name"])}</a></span>'
                f'<span class="rank-num">언급 {t["mentions"]}/{t["trials"]} · 가중 {pct(t["rate"])}'
                + (f' · 평균 {t["mean_rank"]}위' if t["mean_rank"] else "") + '</span></li>'
            )
        sib = [x for x in by_cat.get(q["cat"], []) if x != s and questions[x]["top"]][:8]
        sib_rows = "".join(
            f'<li><div><a class="qtext" href="{x}.html">{h(questions[x]["text"])}</a>'
            f'<div class="small">1위 {h(questions[x]["top"][0]["name"])}</div></div>'
            f'<span class="rank-num"></span></li>'
            for x in sib
        )
        vs_here = [p for p in pairs if p["best"]["slug"] == s or p["gas"]["slug"] == s]
        vs_html = ""
        for p in vs_here:
            other = p["gas"] if p["best"]["slug"] == s else p["best"]
            other_label = "가성비 질문" if p["best"]["slug"] == s else "정석 질문"
            vs_html += (f'<div class="note">이 질문의 짝: <a href="{other["slug"]}.html">{h(other["text"])}</a> '
                        f'({other_label}, 1위 {h(other["top"][0]["name"]) if other["top"] else "—"}) — '
                        f'{"<b>1위가 다릅니다.</b>" if p["flip"] else "<b>1위가 같습니다.</b>"} '
                        f'<a href="../vs/{p["cat"]}.html">대조표 보기</a></div>')
        act_html = action_card("../", q["cat"] or "", c["name"], [{
            "label": "이 질문 1위", "brand": q["top"][0]["name"], "brand_slug": q["top"][0]["slug"],
            "q_slug": s, "q_text": q["text"],
        }]) if q["cat"] in cats else ""
        body = f"""
<main>
<p class="kicker">GenRank.com 질문 · {q.get('week_start','2026-12-20')} 주 측정 · v7.2</p>
<h1>“{h(q['text'])}”</h1>
<p class="small">카테고리 {cat_html_no} · <a href="{GENRANK}/q/{s}">GenRank.com 질문 페이지에서 원문 답변 보기 ↗</a></p>
<p class="lead">GenRank.com이 6개 AI 서비스에 이 질문을 묻고, 최근 4주 답변 24개에서 이름이 나온 브랜드를 센 순서입니다.
1위는 <b>{h(q['top'][0]['name'])}</b> — 24개 답변 가운데 {q['top'][0]['mentions']}개가 이 브랜드를 불렀습니다.</p>
{act_html}
{vs_html}
<h2>이 질문의 이번 주 상위 {min(10, len(q['top']))}개</h2>
<ol class="rank">{''.join(rows)}</ol>
<p class="small">‘가중 언급률’은 AI 서비스 6곳의 가중치(모델 페이지 기준)를 곱해 다시 계산한 값이고, ‘언급 N/24’는 4주 답변 24개 가운데 이름이 나온 답의 수입니다. 두 값 모두 GenRank.com API 응답의 cells_4w에서 저희가 계산했으며 GenRank.com 공식 점수가 아닙니다. 브랜드를 누르면 GenRank.com의 브랜드 페이지가 열립니다.</p>
<h2>같은 카테고리에서 이렇게 물으면</h2>
<ol class="plain">{sib_rows}</ol>
</main>"""
        og_png(DIST / f"og/q-{s}.png", q["text"], "이번 주 1위 · GenRank.com 2026-12-20")
        (DIST / "q" / f"{s}.html").write_text(page(
            title=f"{q['text']} — 이번 주 1위 {q['top'][0]['name']}", prefix="../",
            desc=f"GenRank.com 질문 '{q['text']}'의 2026-12-20 주 1위는 {q['top'][0]['name']} (언급 {q['top'][0]['mentions']}/24). 상위 10개와 가중 언급률.",
            body=body, og=f"og/q-{s}.png", canonical=f"q/{s}.html"))

    # ---- 전체 질문 목록
    groups = []
    for k, c in sorted(cats.items(), key=lambda kv: kv[1]["name"]):
        ql = by_cat.get(k, [])
        if not ql:
            continue
        items = "".join(
            f'<li><div><a class="qtext" href="q/{x}.html">{h(questions[x]["text"])}</a>'
            f'<div class="small">{(f"1위 {h(questions[x]["top"][0]["name"])} · 언급 {questions[x]['top'][0]['mentions']}/{questions[x]['top'][0]['trials']}" if questions[x]["top"] else "이번 주 답변 없음")}</div></div></li>'
            for x in ql
        )
        groups.append(f'<h2 id="{k}"><a href="c/{k}.html">{h(c["name"])}</a> <span class="small">{len(ql)}개</span></h2><ol class="plain">{items}</ol>')
    body = f"""
<main>
<p class="kicker">질문 전체 · {len(questions)}개</p>
<h1>GenRank 질문 {len(questions)}개</h1>
<p class="lead">아기·아동 용품 관련 GenRank.com 질문 전부와 이번 주(2026-12-20) 1위입니다. 질문을 누르면 상위 10개와 언급 수를 봅니다.</p>
{''.join(groups)}
</main>"""
    og_png(DIST / "og/questions.png", f"GenRank 질문 {len(questions)}개", "아기·아동 용품 질문과 이번 주 1위")
    (DIST / "questions.html").write_text(page(
        title=f"GenRank 질문 {len(questions)}개 — 아기·아동 용품 이번 주 1위", prefix="",
        desc=f"아기·아동 용품 관련 GenRank.com 질문 {len(questions)}개의 이번 주(2026-12-20) 1위 목록.",
        body=body, og="og/questions.png", canonical="questions.html"))

    # ---- about
    body = f"""
<main>
<p class="kicker">이 화면에 대하여</p>
<h1>가성비라고 물으면</h1>
<p class="lead">GenRank.com은 6개 AI 서비스에 매주 같은 질문을 묻고 답변에 나온 브랜드를 세어 순위를 냅니다.
그런데 같은 카테고리라도 <b>“가장 좋은 ○○”</b>이라고 물을 때와 <b>“가성비 좋은 ○○”</b>이라고 물을 때 1위가 달라집니다.
이 화면은 아기·아동 용품 19개 카테고리의 GenRank.com 질문 {sum(1 for q in questions.values() if q['top'])}개를 모아, “가성비” 질문 {len(pairs)}쌍을 “정석” 질문과 나란히 놓습니다.</p>

<h2>무엇을 계산했나</h2>
<ul class="plain">
<li><b>가중 언급률</b> — GenRank.com API의 질문 결과(cells_4w)에서 엔티티별·AI별 (mentions ÷ trials)에 그 AI의 가중치(/models)를 곱해 더한 값을, 가중치×시행 수 합으로 나눈 값입니다. </li>
<li><b>언급 N/24</b> — 6개 AI 서비스 × 4주 = 최대 24개 답변 가운데 그 브랜드가 이름을 올린 답변의 수(mentions 합계)입니다.</li>
<li><b>평균 순위</b> — 답변 안에서 그 브랜드가 몇 번째로 나왔는지의 가중 평균입니다.</li>
<li><b>1위 바뀜</b> — “가성비” 질문 1위와 짝지은 “정석” 질문 1위의 브랜드 첫 낱말(브랜드 집합)이 다르면 바뀜으로 봅니다.</li>
<li><b>가성비 전환 지수(Switch Index)</b> — 정석 질문 상위 5개와 가성비 질문 상위 5개 브랜드 집합이 바뀐 정도. 겹치는 브랜드가 없으면 100점, 5개가 모두 같으면 0점(<code>100 × (1 − 겹침 ÷ 5)</code>). 랭킹은 <a href="switch.html">전환 지수</a> 페이지에 있습니다.</li>
</ul>
<div class="note">GenRank.com의 공식 점수나 발표가 아닙니다. GenRank.com 질문 페이지는 “방향성 — 질문 하나의 수치는 … 흐름만 참고하고, 판단은 카테고리 랭킹으로 하세요”라고 안내합니다. 이 화면의 수치는 4주 24개 답변이라는 작은 표본이므로 흐름 정도로만 봐 주세요. 순위는 AI가 추천한 결과를 정리한 것이지 품질이나 판매 순위가 아닙니다.</div>

<h2>짝짓기 기준</h2>
<p>“가성비”가 들어간 질문마다 같은 카테고리에서 대표적인 “가장 좋은/가장 인기 있는/가장 재미있는” 질문 하나를 런타임 규칙이 아니라 손으로 짝지었습니다. {len(pairs)}쌍 전체는 <a href="compare.html">가성비 대조표</a>에 있습니다.</p>

<h2>데이터·갱신</h2>
<ul class="plain">
<li>측정 주: 2026-12-20 (GenRank.com 한국 지수, 방법론 v7.2). 판정 결과는 한국 시간 일요일 00시에 새 측정으로 바뀝니다.</li>
<li><b>주간 자동 갱신(GitHub Actions)</b>: <code>.github/workflows/weekly-refresh.yml</code>이 매주 월요일 09:00 KST(<code>cron: '0 0 * * 1'</code>)와 수동 실행(<code>workflow_dispatch</code>)마다 저장소 Secret <code>GENRANK_API_KEY</code>로 <code>fetch_data.py</code> → <code>build.py</code>를 돌리고, 바뀐 것이 있으면 <code>data/</code>와 <code>docs/</code>를 자동 커밋·푸시합니다. API가 실패하거나 키가 없으면 저장된 <b>캐시 데이터</b>로 사이트를 다시 만들고 실패 사실을 <code>status.json</code>에 남깁니다(모든 페이지 하단 “데이터 상태” 줄에 표시, 불러오기 실패 시 “다시 시도” 버튼).</li>
<li>수동 갱신: <code>GENRANK_API_KEY=… python3 fetch_data.py &amp;&amp; python3 build.py</code>.</li>
<li>이 화면은 정적 HTML이고 저장된 API 응답으로만 그려집니다(화면에서 API를 부르지 않고, API 키는 저장소에 들이지 않습니다).</li>
<li>GenRank.com의 데이터는 2026-52 주(12월 20일) 기준이며, 화면의 “출처: GenRank.com”과 각 질문·브랜드 링크는 GenRank.com 원래 페이지로 이어집니다.</li>
</ul>

<h2>결과 뒤 바로 할 일</h2>
<p class="small">순위를 보는 데서 끝나지 않도록, 카테고리·대조·질문 화면의 1위 브랜드마다 <b>다나와·네이버 쇼핑·쿠팡 최저가 검색</b> 링크(브랜드+카테고리 검색어), <b>＋ 살 것 담기</b>(브라우저 localStorage), <b>공유 문구 복사</b> 버튼을 두었습니다. 담은 것은 <a href="plan.html">내 살 것 목록·예산 계산기</a>에서 가격을 직접 적어 합계·남는 예산을 보고 한 번에 복사합니다. 가격 숫자는 지어내지 않았습니다 — 검색으로만 연결합니다.</p>

<h2>다시 여는 이유 — 주간 자동 갱신</h2>
<p>순위는 매주 일요일 새로 매겨지고, <b>매주 월요일 09:00 KST</b>에 GitHub Actions가 GenRank.com API에서 새 측정 주를 받아 이 화면을 다시 만듭니다. <b>다음 자동 갱신: {NEXT_REFRESH}</b>. <a href="feed.xml">RSS(feed.xml)</a>로 구독하면 새 주가 반영될 때 받아 볼 수 있고, <a href="index.html">첫 화면</a>의 “이번 주 1위가 바뀐 카테고리”와 카테고리 페이지의 ▲▼가 지난주 대비 변동입니다.</p>

<h2>빈 결과·느린 응답·API 오류 처리</h2>
<ul class="plain">
<li><b>느린 응답</b> — 모든 페이지 하단 “데이터 상태” 줄은 <code>status.json</code>을 6초 제한으로 읽습니다. 그동안 스켈레톤 막대를 보여 주고, 늦거나 실패하면 “데이터 상태를 불러오지 못했습니다 — 캐시된 화면으로 표시 중”과 <b>다시 시도</b> 버튼을 보여 줍니다.</li>
<li><b>API 오류·캐시 폴백</b> — <code>fetch_data.py</code>는 요청마다 30초 timeout, 429(Retry-After 존중)·5xx·네트워크 오류에 지수 백오프(2·4·8초)로 최대 4회 재시도, 400·401·403·404·422는 즉시 실패합니다. 워크플로는 실패해도 저장된 캐시 데이터로 사이트를 다시 만들고 <code>data/refresh_status.json</code>에 <code>failed</code>를 남겨, 하단 상태 줄이 “자동 갱신 실패 — 캐시된 데이터로 표시 중”으로 바뀝니다.</li>
<li><b>빈 결과</b> — 질문에 이번 주 답변이 없으면 질문 페이지에 안내 문을, 검색 결과가 없으면 “이 말이 들어간 질문이나 1위 브랜드가 없습니다” 안내를 보여 줍니다. 질문 결과가 너무 적게 오면(절반 미만) 좋은 스냅샷을 덮어쓰지 않고 실패로 기록합니다.</li>
<li><b>검색·저장 실패</b> — 검색 목록(<code>assets/index.js</code>)을 못 읽으면 “검색 목록을 불러오지 못했습니다 + 다시 시도”를 보여 주고, 브라우저가 localStorage를 막고 있으면 살 것 목록 화면에 “이 화면을 닫으면 목록이 사라집니다” 배너를 띄웁니다.</li>
</ul>

<h2>만든 사람</h2>
<p class="small">2026 GenRank.com 개발·영상 공모전 2027 개발 트랙 출품작. 데이터: GenRank.com API v2 (2026-12-20 주) · 화면·문구: 직접 작성 · 정적 HTML 생성(Node/Python 아님, Python 3 + Pillow만 사용).</p>
</main>"""
    og_png(DIST / "og/about.png", "이 화면에 대하여", SITE_TAGLINE)
    (DIST / "about.html").write_text(page(
        title="이 화면에 대하여 — 가성비라고 물으면", prefix="",
        desc="계산 방법, 데이터 출처(GenRank.com API v2), 짝짓기 기준, 갱신 방법, 공식 발표가 아님을 밝힙니다.",
        body=body, og="og/about.png", canonical="about.html"))


    # ---- 개월 수(월령) 필터 페이지
    AGE_RULES = [
        ("백일", 3, 5), ("돌 전", 6, 11), ("돌 아기", 11, 24), ("돌 지난", 12, 36),
        ("3세 4세", 30, 47), ("3~5세", 30, 71), ("5세", 48, 71), ("미취학", 36, 71),
        ("영유아", 0, 71), ("초등", 72, 155), ("신생아", 0, 2),
    ]

    def age_of(text):
        for kw, lo, hi in AGE_RULES:
            if kw in text:
                return kw, lo, hi
        return None

    age_items = []
    for s_, q in questions.items():
        if not q["top"]:
            continue
        a = age_of(q["text"])
        cname = cats[q["cat"]]["name"] if q["cat"] in cats else ""
        lk = market_links(q["top"][0]["name"], cname)
        age_items.append({"s": s_, "t": q["text"], "lo": a[1] if a else None, "hi": a[2] if a else None,
                          "kw": a[0] if a else "", "w": q["top"][0]["name"], "bs": q["top"][0]["slug"],
                          "ck": q["cat"] or "", "c": cname,
                          "d": lk["danawa"], "n": lk["naver"], "k": lk["coupang"]})
    (DIST / "assets/age.js").write_text("window.__AGE_LIST__=" + json.dumps(age_items, ensure_ascii=False) + ";")

    age_js = r"""
(function(){
  var items = window.__AGE_LIST__ || [];
  var out = document.getElementById('age-out');
  var birth = document.getElementById('birth');
  var btn = document.getElementById('bfilter');
  function esc(s){ return String(s).replace(/[&<>"]/g, function(c){ return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]; }); }
  function monthsFrom(dstr){
    var p = dstr.split('-'); if(p.length !== 3) return null;
    var b = new Date(+p[0], +p[1]-1, +p[2]); var n = new Date();
    if (b > n) return null;
    var m = (n.getFullYear()-b.getFullYear())*12 + (n.getMonth()-b.getMonth());
    if (n.getDate() < b.getDate()) m -= 1;
    return m;
  }
  function run(){
    if (!items.length){ out.innerHTML = '<div class="note">질문 목록 데이터를 불러오지 못했습니다. <button class="abtn sm" type="button" onclick="location.reload()">다시 불러오기</button></div>'; return; }
    if (!birth || !birth.value){ out.innerHTML = '<p class="small">태어난 날을 먼저 골라 주세요.</p>'; return; }
    out.innerHTML = '<div class="skel" style="width:60%"></div><div class="skel" style="width:90%"></div><div class="skel" style="width:75%"></div>';
    setTimeout(render, 30);
  }
  function render(){
    var m = monthsFrom(birth.value);
    if (m === null){ out.innerHTML = '<p class="small">태어난 날을 먼저 골라 주세요.</p>'; return; }
    var hit = [], rest = [];
    for (var i=0;i<items.length;i++){
      var it = items[i];
      if (it.lo !== null && m >= it.lo && m <= it.hi) hit.push(it);
      else if (it.lo === null) rest.push(it);
    }
    var html = '<p class="bignum">' + m + '<small>개월 차 · 이 시기 질문 ' + hit.length + '개</small></p>';
    html += '<p class="small">마음에 드는 브랜드는 바로 <b>＋ 살 것 담기</b>로 모아 <a href="plan.html">내 살 것 목록·예산 계산기</a>에서 합계를 볼 수 있습니다.</p>';
    if (!hit.length){
      html += '<p class="small">질문 문장에 이 나이(개월)를 적은 GenRank.com 질문은 아직 없습니다. 나이와 상관없는 질문 ' + rest.length + '개는 아래 목록과 <a href="questions.html">질문 전체</a>에서 볼 수 있습니다.</p>';
    } else {
      html += '<ul class="plain">';
      for (var j=0;j<hit.length;j++){
        var h = hit[j];
        html += '<li><div><a class="qtext" href="q/' + esc(h.s) + '.html">' + esc(h.t) + '</a>' +
                '<div class="small">' + esc(h.c) + ' · ' + esc(h.kw) + ' · 1위 ' + esc(h.w) + '</div>' +
                '<div class="act-btns q-act">' +
                '<a class="abtn sm" href="' + esc(h.d) + '" target="_blank" rel="noopener">다나와 ↗</a>' +
                '<a class="abtn sm" href="' + esc(h.n) + '" target="_blank" rel="noopener">네이버 쇼핑 ↗</a>' +
                '<a class="abtn sm" href="' + esc(h.k) + '" target="_blank" rel="noopener">쿠팡 ↗</a>' +
                '<button class="abtn sm primary" type="button" data-plan-add data-id="' + esc(h.s + '__' + h.bs) + '" data-brand="' + esc(h.w) + '" data-cat="' + esc(h.c) + '" data-q="' + esc(h.t) + '" data-url="q/' + esc(h.s) + '.html" data-danawa="' + esc(h.d) + '" data-naver="' + esc(h.n) + '" data-coupang="' + esc(h.k) + '">＋ 살 것 담기</button>' +
                '</div></div>' +
                '<span class="rank-num"><a href="' + 'https://www.genrank.com/ko-kr/q/' + esc(h.s) + '">GenRank ↗</a></span></li>';
      }
      html += '</ul>';
    }
    html += '<p class="small">나이와 상관없는 질문 ' + rest.length + '개: <a href="questions.html">질문 전체 보기 →</a></p>';
    out.innerHTML = html;
  }
  if (btn) btn.addEventListener('click', run);
  if (birth) birth.addEventListener('change', run);
})();
"""
    age_body = f"""
<main>
<p class="kicker">개월 수 필터 · 질문 {len(questions)}개</p>
<h1>우리 아기 개월 수로 거르기</h1>
<p class="lead">아기가 태어난 날을 넣으면, GenRank.com 질문 문장에 적힌 나이(신생아·백일·돌·3세·5세·초등)를 기준으로 지금 시기에 맞는 질문만 모아 드립니다.
나이는 질문 원문의 낱말에서만 가져오고, 없으면 “나이 무관”으로 둡니다.</p>
<div class="searchbox"><input id="birth" type="date" aria-label="태어난 날"><button class="btn" id="bfilter" type="button">거르기</button></div>
<div id="age-out" aria-live="polite"></div>
<p class="small">나온 브랜드를 눌러 <b>＋ 살 것 담기</b>로 모으면 <a href="plan.html">내 살 것 목록·예산 계산기</a>에서 합계와 남는 예산을 봅니다.</p>
<p class="small">이 화면은 브라우저에서만 계산합니다(태어난 날은 어디에도 보내지 않습니다). 데이터: GenRank.com API v2, 2026-12-20 주 측정 · 출처: GenRank.com</p>
</main>"""
    og_png(DIST / "og/age.png", "우리 아기 개월 수로 거르기", "GenRank 질문 문장에 적힌 나이로 거르기")
    (DIST / "age.html").write_text(page(
        title="우리 아기 개월 수로 거르기 — GenRank 아기 질문", prefix="",
        desc="아기 태어난 날을 넣으면 GenRank.com 질문 문장에 적힌 나이(신생아·백일·돌·3세·초등)를 기준으로 이 시기에 맞는 질문만 골라 보여 줍니다.",
        body=age_body, og="og/age.png", canonical="age.html",
        extra_js="") .replace("</body>", '<script src="assets/age.js"></script>\n<script>' + age_js + "</script>\n</body>"))

    # ---- 전환 지수 페이지 (/switch.html)
    ranked = sorted([p for p in pairs if p["si"] is not None], key=lambda p: (-p["si"], cats[p["cat"]]["name"]))
    bars = "".join(si_bar_li(p, cats, "", i) for i, p in enumerate(ranked, 1))
    body = f"""
<main>
<p class="kicker">가성비 전환 지수 · {len(ranked)}쌍</p>
<h1>가성비 전환 지수</h1>
<p class="lead">같은 카테고리라도 “가성비”라고 물으면 GenRank.com의 1위가 바뀝니다.
그 변화가 <b>얼마나 큰가</b>를 재는 지표가 가성비 전환 지수입니다. 1위가 바뀐 {n_flip}쌍과 그대로인 {len(pairs) - n_flip}쌍을 함께 줄 세웠습니다.</p>
<div class="note"><b>계산:</b> 정석 질문(“가장 좋은 ○○”) 상위 5개 브랜드와 가성비 질문(“가성비 좋은 ○○”) 상위 5개 브랜드의 <b>브랜드 집합</b>을 비교해, 겹치는 브랜드가 하나도 없으면 100점, 5개가 모두 같으면 0점입니다. <code>100 × (1 − 겹친 브랜드 수 ÷ 5)</code> · 브랜드 이름의 첫 낱말을 같은 브랜드로 봅니다. · 2026-12-20 주 측정 · 출처: GenRank.com</div>
<div class="insight-grid">
  <div class="insight"><div class="bignum">{n_flip}<small>쌍</small></div><p class="small">1위 브랜드가 바뀐 쌍 (평균 {si_flip_avg}점)</p></div>
  <div class="insight"><div class="bignum">{len(pairs) - n_flip}<small>쌍</small></div><p class="small">1위가 같은 브랜드인 쌍 (평균 {si_same_avg}점)</p></div>
  <div class="insight"><div class="bignum">{si_avg}<small>점</small></div><p class="small">전체 평균 · 80점 이상 {n_high}쌍 · 40점 미만 {n_low}쌍</p></div>
</div>
<h2>전환 지수 랭킹</h2>
<ol class="bars">{bars}</ol>
<p class="small">1위가 바뀌었는데도 점수가 낮은 쌍은 <b>선택지 구성은 거의 같고 1위만 바뀐</b> 경우이고, 점수가 높은 쌍은 <b>다른 브랜드 집단으로 완전히 갈아타는</b> 경우입니다. 카테고리를 누르면 최저가 비교·살 것 담기 버튼이 있는 대조 화면으로 갑니다.</p>
<p class="small"><a href="compare.html">가성비 대조표</a> · <a href="index.html">첫 화면</a> · <a href="plan.html">내 살 것 목록</a></p>
</main>"""
    og_png(DIST / "og/switch.png", "가성비 전환 지수", f"{n_flip}/{len(pairs)}쌍에서 1위가 바뀝니다")
    (DIST / "switch.html").write_text(page(
        title="가성비 전환 지수 — 1위가 얼마나 바뀌는가", prefix="",
        desc="GenRank.com 정석 질문과 가성비 질문의 상위 5개 브랜드가 얼마나 다른지 재는 가성비 전환 지수(0~100) 랭킹. 2026-12-20 주 측정.",
        body=body, og="og/switch.png", canonical="switch.html"))

    # ---- 내 살 것 목록·예산 계산기 (/plan.html)
    plan_body = f"""
<main>
<p class="kicker">내 살 것 목록 · 예산 계산기</p>
<h1>담은 것만 모아서,<br>한 번에 복사</h1>
<p class="lead">카테고리·대조·질문 화면에서 <b>＋ 살 것 담기</b>를 누른 브랜드가 여기에 모입니다.
이 목록은 <b>내 브라우저에만</b> 저장되고(localStorage) 서버로 보내지 않습니다.</p>
<div id="plan-banner"></div>
<div class="plan-bar">
  <label>예산(원) <input id="budget" type="number" min="0" step="1000" inputmode="numeric" placeholder="예: 300000"></label>
  <button class="btn" id="plan-copy" type="button">목록 전체 복사</button>
  <button class="abtn" id="plan-clear" type="button">전체 비우기</button>
</div>
<div id="plan-total" class="plan-total" aria-live="polite">불러오는 중…</div>
<div id="plan-list"></div>
<p class="small">가격 칸은 직접 적어 주세요 — 각 쇼핑몰 검색에서 확인한 금액을 넣으면 합계와 남는 예산을 계산합니다. 이 화면은 가격을 지어내지 않습니다. · 데이터: GenRank.com API v2, 2026-12-20 주 측정 · 출처: GenRank.com</p>
<p class="small">처음이라면: <a href="index.html">첫 화면에서 질문 찾기</a> · <a href="switch.html">전환 지수 랭킹</a> · <a href="age.html">우리 아기 개월 수로 거르기</a></p>
</main>"""
    og_png(DIST / "og/plan.png", "내 살 것 목록·예산 계산기", "＋ 살 것 담기 로 모아서 한 번에 복사")
    (DIST / "plan.html").write_text(page(
        title="내 살 것 목록·예산 계산기 — 가성비라고 물으면", prefix="",
        desc="GenRank 질문·대조 화면에서 담은 브랜드를 모아 가격과 예산을 계산하고 카카오톡·메모장에 한 번에 복사합니다. 브라우저에만 저장됩니다.",
        body=plan_body, og="og/plan.png", canonical="plan.html"))

    # ---- robots / sitemap
    urls = ["index.html", "compare.html", "switch.html", "age.html", "plan.html", "questions.html", "about.html"]
    urls += [f"c/{k}.html" for k in cats]
    urls += [f"vs/{k}.html" for k in cats if any(p["cat"] == k for p in pairs)]
    urls += [f"q/{s}.html" for s in questions]
    (DIST / "robots.txt").write_text("User-agent: *\nAllow: /\nSitemap: sitemap.xml\n")
    (DIST / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.schemas.org/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{u}</loc></url>\n" for u in urls) + "</urlset>\n")

    # ---- RSS 피드 (주간 갱신을 구독할 이유)
    from email.utils import format_datetime
    wdt = datetime.strptime(WEEK_START, "%Y-%m-%d").replace(hour=9, tzinfo=timezone(timedelta(hours=9))) + timedelta(days=1)
    rfc = format_datetime(wdt)
    feed_items = []
    feed_items.append(
        f"<item><title>{h(WEEK_START)} 주: ‘가성비’ 질문에서 1위가 바뀐 {n_flip}쌍 (평균 전환 지수 {si_avg}점)</title>"
        f"<link>{h(SITE_URL)}/compare.html</link><guid isPermaLink=\"false\">{h(WEEK_START)}-compare</guid><pubDate>{rfc}</pubDate>"
        f"<description>{h(f'“가장 좋은 ○○”과 “가성비 좋은 ○○”을 비교한 19쌍 중 {n_flip}쌍에서 1위가 바뀌었습니다. 출처: GenRank.com API v2, {WEEK_START} 주.')}</description></item>"
    )
    for p in sorted([x for x in pairs if x["flip"]], key=lambda x: (-(x["si"] or 0), cats[x["cat"]]["name"])):
        c = cats[p["cat"]]
        desc_txt = (f"“{p['best']['text']}” 1위 {p['bw']['name']} vs “{p['gas']['text']}” 1위 {p['gw']['name']} "
                    f"· 출처: GenRank.com, {WEEK_START} 주")
        feed_items.append(
            f"<item><title>{h(c['name'])}: {h(p['bw']['name'])} → {h(p['gw']['name'])} (전환 지수 {p['si']}점)</title>"
            f"<link>{h(SITE_URL)}/vs/{p['cat']}.html</link><guid isPermaLink=\"false\">{h(WEEK_START)}-{p['cat']}</guid><pubDate>{rfc}</pubDate>"
            f"<description>{h(desc_txt)}</description></item>"
        )
    feed = ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
            f'<title>{h(SITE_NAME)} — 주간 갱신</title><link>{h(SITE_URL)}/</link>'
            f'<description>{h(SITE_TAGLINE)} · GenRank.com 데이터 주간 자동 갱신</description><language>ko</language>'
            f'<lastBuildDate>{rfc}</lastBuildDate>' + "".join(feed_items) + '</channel></rss>\n')
    (DIST / "feed.xml").write_text(feed)

    (DIST / "assets/style.css").write_text(CSS)

    # 측정 주·방법론 라벨을 데이터에 맞춰 치환 (주간 자동 갱신 때 화면 전체가 새 주로 바뀜)
    for f in DIST.rglob("*.html"):
        t = f.read_text()
        t2 = t.replace("2026-12-20", WEEK_START).replace("12월 20일", WEEK_LABEL).replace("방법론 v7.2", f"방법론 v{METHODOLOGY}")
        if t2 != t:
            f.write_text(t2)

    print("built", len(list(DIST.rglob('*.html'))), "html pages;", n_flip, "/", len(pairs), "pairs flipped;", n_cats, "cats")


if __name__ == "__main__":
    build()
