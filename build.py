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
from datetime import date
from pathlib import Path

import os

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
WORK = ROOT.parent / "work"
DATA = ROOT / "data"
DIST = ROOT / "dist"

SITE_NAME = "가성비라고 물으면"
SITE_TAGLINE = "아기·아동 용품 GenRank 질문 지도"
ORIGIN = os.environ.get("SITE_ORIGIN", "").rstrip("/")  # 예: https://carghdbs-ui.github.io/genrank-gasungbi

GENRANK = "https://www.genrank.com/ko-kr"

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
header.top nav a{margin-left:16px;font-size:14px;color:var(--muted);text-decoration:none}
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
@media (max-width:520px){h1{font-size:27px}.vs{grid-template-columns:1fr}.vs>div+div{border-left:0;border-top:1px solid var(--rule);padding-left:0}.bignum{font-size:36px}}
"""

JS = r"""
(function(){
  var data = window.__GENRANK_INDEX__ || [];
  var input = document.getElementById('q');
  var box = document.getElementById('search-results');
  function norm(s){ return (s||'').toLowerCase().replace(/\s+/g,''); }
  function run(){
    var raw = input.value.trim();
    if(!raw){ box.innerHTML=''; return; }
    var k = norm(raw);
    var hits = [];
    for(var i=0;i<data.length;i++){
      var d = data[i];
      if(norm(d.t).indexOf(k) >= 0 || norm(d.cat) && norm(d.cat).indexOf(k) >= 0 || norm(d.w).indexOf(k) >= 0){ hits.push(d); }
    }
    hits = hits.slice(0, 30);
    if(!hits.length){ box.innerHTML = '<p class="small">이 말이 들어간 질문이나 1위 브랜드가 없습니다. 카테고리 칩에서 골라 보세요.</p>'; return; }
    var out = '';
    for(var j=0;j<hits.length;j++){
      var x = hits[j];
      out += '<a class="sr" href="'+x.u+'"><div class="s-cat">'+x.cat+'</div><div class="qtext">'+x.h+'</div><div class="s-win">이번 주 1위 · '+x.hw+'</div></a>';
    }
    box.innerHTML = out;
  }
  if(input){ input.addEventListener('input', run); }
})();
"""


def og_png(path: Path, title: str, sub: str, big: str | None = None):
    """1200x630 공유 그림."""
    W, H = 1200, 630
    img = Image.new("RGB", (W, H), "#f6f1e7")
    d = ImageDraw.Draw(img)
    serif = "/usr/share/fonts/pickle-hwp/NotoSerifCJKkr-Regular.ttf"
    sans = "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf"
    f_sub = ImageFont.truetype(sans, 26)
    f_title = ImageFont.truetype(serif, 62 if len(title) <= 22 else 50)
    f_big = ImageFont.truetype(serif, 120)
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
    d.text((70, H - 70), "GenRank.com 데이터 · 2026-12-20 주 측정 · 출처: GenRank.com", font=f_sub, fill="#6c6659")
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path, optimize=True)


QCOUNT = 0


def nav(prefix: str) -> str:
    return (
        '<header class="top">'
        f'<a class="brand" href="{prefix}index.html">{SITE_NAME}</a>'
        f'<nav><a href="{prefix}compare.html">가성비 대조표</a>'
        f'<a href="{prefix}age.html">개월 수</a>'
        f'<a href="{prefix}questions.html">질문 {QCOUNT}</a>'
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
        "</head>\n<body>\n"
        f'<div class="wrap">{nav(prefix)}{body}'
        '<footer class="foot"><p>수치는 모두 GenRank.com API v2 (방법론 v7.2)의 2026-12-20 주 응답에서 계산했습니다. '
        '화면의 순위·비율은 저희가 다시 센 값이며 GenRank.com의 공식 발표가 아닙니다. '
        f'<a href="{GENRANK}/contest">GenRank.com 개발·영상 공모전 2027</a> 출품작 · 출처: GenRank.com</p></footer>'
        "</div>\n"
        + (f"<script>{extra_js}</script>" if extra_js else "")
        + "\n</body>\n</html>\n"
    )


def pct(x: float) -> str:
    return f"{round(x * 100):d}%"


def build():
    global QCOUNT
    cats, questions, runs, models, parent = load()
    QCOUNT = len(questions)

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
        pairs.append({"cat": cat_key, "best": b, "gas": g, "bw": bw, "gw": gw, "flip": flip,
                      "best_link": f"{GENRANK}/q/{best_slug}", "gas_link": f"{GENRANK}/q/{gas_slug}"})
    n_flip = sum(1 for p in pairs if p["flip"])
    n_cats = len({p["cat"] for p in pairs})

    if DIST.exists():
        shutil.rmtree(DIST)
    (DIST / "assets").mkdir(parents=True)
    (DIST / "assets/style.css").write_text(CSS)
    (DIST / "og").mkdir(parents=True)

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
    body = f"""
<main>
<p class="kicker">GenRank.com · 2026-12-20 측정 · {len(questions)}개 질문</p>
<h1>가성비라고 물으면,<br>1위가 바뀐다</h1>
<p class="lead">아기·아동 용품 {n_cats}개 카테고리에서 GenRank.com에 <b>“가장 좋은 ○○”</b>이라고 물었을 때의 1위와,
<b>“가성비 좋은 ○○”</b>이라고 물었을 때의 1위를 나란히 놓았습니다.
{len(pairs)}쌍 가운데 <b>{n_flip}쌍</b>에서 1위 브랜드가 달랐습니다.</p>

<p class="bignum">{n_flip}<small>/ {len(pairs)}쌍에서 1위가 달랐습니다</small></p>
<p class="small">같은 카테고리에서 “가성비”가 붙은 질문과 그에 대응하는 “가장 좋은” 질문을 짝지어 비교한 값입니다(짝짓기는 <a href="about.html">이 화면에 대하여</a>).</p>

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

<h2>이번 주(12월 20일) 1위가 바뀐 카테고리</h2>
{('<ul class="plain">' + ''.join(f'<li><a href="c/{k}.html">{h(nm)}</a> · 이번 주 1위 <b>{h(w)}</b> (지난주 {pr}위 → 1위)</li>' for k, nm, w, pr in changed_cats) + '</ul>') if changed_cats else '<p class="small">이번 주에 1위가 새로 바뀐 카테고리는 없습니다. 지난주와 같은 1위가 이어지고 있습니다.</p>'}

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
            parts.append(f"""
<section>
<h2>{h(c['name'])} — {'1위가 바뀝니다' if flip else '1위가 같습니다'}</h2>
<div class="vs">
  <div><div class="lab">정석 · “{h(p['best']['text'])}”</div><div class="win">{h(bw['name']) if bw else '—'}</div><div class="num">언급 {bw['mentions'] if bw else 0}/{bw['trials'] if bw else 0} · 가중 언급률 {pct(bw['rate']) if bw else '—'} · 평균 {bw['mean_rank'] if bw else '—'}위</div></div>
  <div><div class="lab">가성비 · “{h(p['gas']['text'])}”</div><div class="win">{h(gw['name']) if gw else '—'}</div><div class="num">언급 {gw['mentions'] if gw else 0}/{gw['trials'] if gw else 0} · 가중 언급률 {pct(gw['rate']) if gw else '—'} · 평균 {gw['mean_rank'] if gw else '—'}위</div></div>
</div>
<p>{'<span class="tag flip">1위 바뀜</span> 두 질문의 1위 브랜드가 서로 다릅니다.' if flip else '<span class="tag same">같은 브랜드</span> 두 질문의 1위가 같은 브랜드입니다.'}</p>
<p class="small">다음 할 일: <a href="{GENRANK}/q/{p['gas']['slug']}">GenRank.com 질문 원문 ↗</a> · <a href="{GENRANK}/e/{gw['slug'] if gw else ''}">1위 {h(gw['name']) if gw else ''} 브랜드 페이지 ↗</a> · <a href="https://search.naver.com/search.naver?query={urllib.parse.quote((gw['name'] if gw else '') + ' 가격')}" target="_blank" rel="noopener">네이버에서 가격 보기 ↗</a></p>
<p class="small"><a href="../q/{p['best']['slug']}.html">정석 질문 자세히</a> · <a href="../q/{p['gas']['slug']}.html">가성비 질문 자세히</a> · <a href="{GENRANK}/q/{p['best']['slug']}">GenRank.com 질문 원문 ↗</a></p>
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
    for p in sorted(pairs, key=lambda x: (not x["flip"], cats[x["cat"]]["name"])):
        c = cats[p["cat"]]
        bw, gw = p["bw"], p["gw"]
        trs.append(
            f'<tr><td><a href="c/{p["cat"]}.html">{h(c["name"])}</a></td>'
            f'<td>{h(bw["name"]) if bw else "—"}<div class="small">{h(p["best"]["text"])}</div></td>'
            f'<td>{h(gw["name"]) if gw else "—"}<div class="small">{h(p["gas"]["text"])}</div></td>'
            f'<td>{"<span class=\'tag flip\'>바뀜</span>" if p["flip"] else "<span class=\'tag same\'>같음</span>"}</td></tr>'
        )
    body = f"""
<main>
<p class="kicker">가성비 대조표 · {len(pairs)}쌍</p>
<h1>가성비 대조표</h1>
<p class="lead">아기·아동 용품 {n_cats}개 카테고리, {len(pairs)}쌍의 질문을 나란히 놓았습니다. {len(pairs)}쌍 가운데 {n_flip}쌍에서 1위 브랜드가 달랐습니다.</p>
<table class="t">
<thead><tr><th>카테고리</th><th>정석 1위 — “가장 좋은 ○○”</th><th>가성비 1위 — “가성비 좋은 ○○”</th><th>결과</th></tr></thead>
<tbody>{''.join(trs)}</tbody></table>
<p class="small">숫자는 <a href="index.html">첫 화면</a>과 각 질문 페이지에 있습니다. 2026-12-20 주 측정 · 출처: GenRank.com</p>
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
        if not q["top"]:
            body = f"""
<main>
<p class="kicker">GenRank.com 질문 · 2026-12-20 주 측정</p>
<h1>“{h(q['text'])}”</h1>
<p class="small">카테고리 <a href="../c/{c['key']}.html">{h(c['name'])}</a> · <a href="{GENRANK}/q/{s}">GenRank.com 질문 페이지 ↗</a></p>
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
        body = f"""
<main>
<p class="kicker">GenRank.com 질문 · {q.get('week_start','2026-12-20')} 주 측정 · v7.2</p>
<h1>“{h(q['text'])}”</h1>
<p class="small">카테고리 <a href="../c/{c['key']}.html">{h(c['name'])}</a> · <a href="{GENRANK}/q/{s}">GenRank.com 질문 페이지에서 원문 답변 보기 ↗</a></p>
<p class="lead">GenRank.com이 6개 AI 서비스에 이 질문을 묻고, 최근 4주 답변 24개에서 이름이 나온 브랜드를 센 순서입니다.
1위는 <b>{h(q['top'][0]['name'])}</b> — 24개 답변 가운데 {q['top'][0]['mentions']}개가 이 브랜드를 불렀습니다.</p>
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
</ul>
<div class="note">GenRank.com의 공식 점수나 발표가 아닙니다. GenRank.com 질문 페이지는 “방향성 — 질문 하나의 수치는 … 흐름만 참고하고, 판단은 카테고리 랭킹으로 하세요”라고 안내합니다. 이 화면의 수치는 4주 24개 답변이라는 작은 표본이므로 흐름 정도로만 봐 주세요. 순위는 AI가 추천한 결과를 정리한 것이지 품질이나 판매 순위가 아닙니다.</div>

<h2>짝짓기 기준</h2>
<p>“가성비”가 들어간 질문마다 같은 카테고리에서 대표적인 “가장 좋은/가장 인기 있는/가장 재미있는” 질문 하나를 런타임 규칙이 아니라 손으로 짝지었습니다. {len(pairs)}쌍 전체는 <a href="compare.html">가성비 대조표</a>에 있습니다.</p>

<h2>데이터·갱신</h2>
<ul class="plain">
<li>측정 주: 2026-12-20 (GenRank.com 한국 지수, 방법론 v7.2). 판정 결과는 한국 시간 일요일 00시에 새 측정으로 바뀝니다.</li>
<li>갱신 방법: <code>fetch_data.py</code>가 새 주의 질문 결과·카테고리 랭킹을 받아 <code>work/</code>에 저장하고 <code>build.py</code>가 다시 만듭니다. 이 화면은 저장된 API 응답으로만 그려집니다(화면에서 API를 부르지 않고, API 키는 저장소에 들이지 않습니다).</li>
<li>쓴 GenRank.com API v2 경로: <code>GET /categories</code>, <code>GET /categories/{{key}}/questions</code>, <code>GET /categories/{{key}}/rankings</code>, <code>GET /questions/results?slugs=…</code>, <code>GET /models</code>, <code>GET /runs</code>.</li>
<li>GenRank.com의 데이터는 2026-52 주(12월 20일) 기준이며, 화면의 “출처: GenRank.com”과 각 질문·브랜드 링크는 GenRank.com 원래 페이지로 이어집니다.</li>
</ul>

<h2>다시 여는 이유</h2>
<p>순위는 매주 일요일 새로 매겨집니다. <a href="index.html">첫 화면</a>의 “이번 주 1위가 바뀐 카테고리”가 그 목록이고, 카테고리 페이지의 ▲▼가 지난주 대비 변동입니다.</p>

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
        age_items.append({"s": s_, "t": q["text"], "lo": a[1] if a else None, "hi": a[2] if a else None,
                          "kw": a[0] if a else "", "w": q["top"][0]["name"],
                          "c": cats[q["cat"]]["name"] if q["cat"] in cats else ""})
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
    var m = monthsFrom(birth.value);
    if (m === null){ out.innerHTML = '<p class="small">태어난 날을 먼저 골라 주세요.</p>'; return; }
    var hit = [], rest = [];
    for (var i=0;i<items.length;i++){
      var it = items[i];
      if (it.lo !== null && m >= it.lo && m <= it.hi) hit.push(it);
      else if (it.lo === null) rest.push(it);
    }
    var html = '<p class="bignum">' + m + '<small>개월 차 · 이 시기 질문 ' + hit.length + '개</small></p>';
    if (!hit.length){
      html += '<p class="small">질문 문장에 이 나이(개월)를 적은 GenRank.com 질문은 아직 없습니다. 나이와 상관없는 질문 ' + rest.length + '개는 아래 목록과 <a href="questions.html">질문 전체</a>에서 볼 수 있습니다.</p>';
    } else {
      html += '<ol class="plain">';
      for (var j=0;j<hit.length;j++){
        var h = hit[j];
        html += '<li><div><a class="qtext" href="q/' + h.s + '.html">' + esc(h.t) + '</a>' +
                '<div class="small">' + esc(h.c) + ' · ' + esc(h.kw) + ' · 1위 ' + esc(h.w) + '</div></div>' +
                '<span class="rank-num"><a href="' + 'https://www.genrank.com/ko-kr/q/' + h.s + '">GenRank ↗</a></span></li>';
      }
      html += '</ol>';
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
<p class="small">이 화면은 브라우저에서만 계산합니다(태어난 날은 어디에도 보내지 않습니다). 데이터: GenRank.com API v2, 2026-12-20 주 측정 · 출처: GenRank.com</p>
</main>"""
    og_png(DIST / "og/age.png", "우리 아기 개월 수로 거르기", "GenRank 질문 문장에 적힌 나이로 거르기")
    (DIST / "age.html").write_text(page(
        title="우리 아기 개월 수로 거르기 — GenRank 아기 질문", prefix="",
        desc="아기 태어난 날을 넣으면 GenRank.com 질문 문장에 적힌 나이(신생아·백일·돌·3세·초등)를 기준으로 이 시기에 맞는 질문만 골라 보여 줍니다.",
        body=age_body, og="og/age.png", canonical="age.html",
        extra_js="") .replace("</body>", '<script src="assets/age.js"></script>\n<script>' + age_js + "</script>\n</body>"))

    # ---- robots / sitemap
    urls = ["index.html", "compare.html", "questions.html", "about.html", "age.html"]
    urls += [f"c/{k}.html" for k in cats]
    urls += [f"vs/{k}.html" for k in cats if any(p["cat"] == k for p in pairs)]
    urls += [f"q/{s}.html" for s in questions]
    (DIST / "robots.txt").write_text("User-agent: *\nAllow: /\nSitemap: sitemap.xml\n")
    (DIST / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.schemas.org/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{u}</loc></url>\n" for u in urls) + "</urlset>\n")

    (DIST / "assets/style.css").write_text(CSS)
    print("built", len(list(DIST.rglob('*.html'))), "html pages;", n_flip, "/", len(pairs), "pairs flipped;", n_cats, "cats")


if __name__ == "__main__":
    build()
