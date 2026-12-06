"""급상승의 원인을 추정하기 위한 대상 선정과 증거 수집.

증거 종류
- N: 급상승 시점 전후의 해당 키워드 뉴스 (구글 뉴스)
- E: 위키백과 문서 편집 급증 여부
- C: 같은 시기 함께 오른 키워드
- V: 날짜가 가까운 기념일·이벤트 (events.yaml)
"""
import re
import time
from datetime import date, datetime, timedelta, timezone
from statistics import mean

from . import net, news

MAX_TARGETS = 5


def _clean(title):
    return re.sub(r"\s*\(.*?\)\s*", " ", title).strip()


def peak_day(series, end: date, days=7):
    window = [(end - timedelta(days=i)).isoformat() for i in range(days)]
    vals = [(series.get(d, -1), d) for d in window]
    return max(vals)[1]


def select_targets(spikes, cat_series, categories):
    """뚜렷한 급상승: z≥2, 또는 주간 +50% 이상이면서 주간 조회수 100회 이상."""
    picked = []
    for r in spikes:
        # 조회수가 너무 적으면 작은 흔들림도 급상승처럼 보이므로 제외
        strong = (r["z"] >= 2 and r["avg28"] >= 30) or ((r.get("change7") or 0) >= 50 and r["week"] >= 200)
        if strong:
            picked.append(r)
    picked.sort(key=lambda r: (r["z"] >= 2, (r.get("change7") or 0)), reverse=True)
    targets = picked[:MAX_TARGETS]

    cat_shifts = []
    for k, s in cat_series["series"].items():
        last7, prev7 = sum(s[-7:]), sum(s[-14:-7])
        if prev7 and (last7 - prev7) / prev7 >= 0.3:
            cat_shifts.append({"category": k, "name": categories[k]["name"],
                               "last7": last7, "prev7": prev7,
                               "change7": round((last7 - prev7) / prev7 * 100, 1)})
    return targets, cat_shifts


def co_movers(spikes, title):
    return [{"title": r["title"], "change7": r["change7"], "z": r["z"]}
            for r in spikes
            if r["title"] != title and ((r.get("change7") or 0) >= 30 or r["z"] >= 1.5)][:6]


def mentions(title, names):
    """제목에 키워드가 독립된 단어로 들어 있는지 (예: 'Kim Gu'는 'Kim Gu-ra'와 구분)."""
    for n in names:
        if re.search(r"(?<![\w-])" + re.escape(n) + r"(?![\w-])", title, re.IGNORECASE):
            return True
    return False


def keyword_news(names, peak: date, hl, gl, ceid, limit=8):
    """급상승일 4일 전 ~ 1일 후 기사. 없으면 최근 14일로 넓힌다.
    동명이인·비슷한 이름 기사를 거르기 위해 제목에 키워드가 정확히 들어간 것만 남긴다."""
    q = " OR ".join(f'"{n}"' for n in dict.fromkeys(names))
    if len(names) > 1:
        q = f"({q})"
    after, before = peak - timedelta(days=4), peak + timedelta(days=2)
    for query in (f"{q} after:{after} before:{before}", f"{q} when:14d"):
        items = [n for n in news.google_news_raw(query, hl, gl, ceid) if mentions(n["title"], names)]
        if items:
            return items[:limit], query
        time.sleep(1)
    return [], None


def wiki_edits(lang, real_title, peak: date):
    """급상승 무렵(전 3일~후 1일) 편집 수와 평소(직전 60일) 5일당 평균 편집 수."""
    r = net.get(f"https://{lang}.wikipedia.org/w/api.php", params={
        "action": "query", "format": "json", "prop": "revisions", "titles": real_title,
        "rvprop": "timestamp|comment", "rvlimit": 200, "redirects": 1,
    })
    pages = r.json().get("query", {}).get("pages", {})
    revs = next(iter(pages.values()), {}).get("revisions", [])
    w_start, w_end = peak - timedelta(days=3), peak + timedelta(days=1)
    b_start = w_start - timedelta(days=60)
    in_window, base, comments = 0, 0, []
    for rv in revs:
        d = datetime.fromisoformat(rv["timestamp"].replace("Z", "+00:00")).date()
        if w_start <= d <= w_end:
            in_window += 1
            c = (rv.get("comment") or "").strip()
            if c and len(comments) < 5:
                comments.append(c[:120])
        elif b_start <= d < w_start:
            base += 1
    baseline = round(base / 12, 2)  # 60일 = 5일 구간 12개
    return {"window_edits": in_window, "baseline_per_5days": baseline,
            "surge": in_window >= 3 and in_window >= 3 * max(baseline, 0.5),
            "recent_comments": comments}


def matching_events(events, title, peak: date, days=7):
    out = []
    for ev in events or []:
        kws = ev.get("keywords") or []
        if kws and title not in kws:
            continue
        ds = str(ev["date"])
        try:
            if len(ds) == 5:
                cands = [date(peak.year + dy, int(ds[:2]), int(ds[3:])) for dy in (-1, 0, 1)]
            else:
                cands = [date.fromisoformat(ds)]
        except ValueError:
            continue
        for d in cands:
            gap = (peak - d).days
            if abs(gap) <= days:
                out.append({"name": ev["name"], "date": d.isoformat(), "days_from_peak": gap})
    return out


def gather(spikes, cat_series, categories, wiki_data, events, cfg_target, end: date):
    targets, cat_shifts = select_targets(spikes, cat_series, categories)
    lang = cfg_target["wikipedia_lang"]
    views, resolved = wiki_data.get("views", {}), wiki_data.get("resolved", {})
    items, errors = [], []
    for t in targets:
        title = t["title"]
        real = resolved.get(title) or title
        peak = date.fromisoformat(peak_day(views.get(title, {}), end))
        item = {"key": title, "wiki_title": real, "category": t["category"], "peak_date": peak.isoformat(),
                "metrics": {k: t[k] for k in ("views", "avg28", "z", "week", "change7")},
                "series": {d: views[title][d] for d in sorted(views.get(title, {}))[-45:]},
                "co_movers": co_movers(spikes, title),
                "events": matching_events(events, title, peak), "news": [], "edits": None}
        try:
            names = [_clean(real), _clean(title)]
            got, query = keyword_news(names, peak, cfg_target["gnews_hl"], cfg_target["gnews_gl"], cfg_target["gnews_ceid"])
            item["news"], item["news_query"] = got, query
        except Exception as e:
            errors.append(f"{title} 뉴스: {str(e)[:100]}")
        try:
            item["edits"] = wiki_edits(lang, real, peak)
        except Exception as e:
            errors.append(f"{title} 편집기록: {str(e)[:100]}")
        items.append(item)
    return items, cat_shifts, errors


def evidence_for_ai(items, cat_shifts, categories):
    """AI에 넘길 증거 묶음. 각 증거에 N1, E, C, V1 같은 번호를 붙인다."""
    out = []
    for it in items:
        ev = {}
        for i, n in enumerate(it["news"], 1):
            ev[f"N{i}"] = f'[{n["date"]}] {n["title"]} ({n["source"]})'
        if it["edits"]:
            e = it["edits"]
            ev["E"] = (f'급상승 무렵 편집 {e["window_edits"]}회, 평소 5일당 {e["baseline_per_5days"]}회'
                       + (f', 편집 요약: {" | ".join(e["recent_comments"])}' if e["recent_comments"] else ""))
        if it["co_movers"]:
            ev["C"] = ", ".join(f'{c["title"]}({c["change7"]:+}%)' if c["change7"] is not None else c["title"]
                                for c in it["co_movers"])
        for i, v in enumerate(it["events"], 1):
            ev[f"V{i}"] = f'{v["name"]} ({v["date"]}, 급상승일 기준 {v["days_from_peak"]:+}일)'
        out.append({"key": it["key"], "category": categories.get(it["category"], {}).get("name"),
                    "peak_date": it["peak_date"], "metrics": it["metrics"], "evidence": ev})
    return {"targets": out, "category_shifts": cat_shifts}
