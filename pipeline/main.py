"""매일 한 번 실행: 수집 → 통계 → AI 분석 → docs/data 저장.

실행: python -m pipeline.main
"""
import os
import sys
import traceback
from datetime import date, datetime, timedelta, timezone

import yaml

from . import ai, explain, news, stats, wiki
from .store import Store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEEP_HEADLINE_DAYS = 14


def log(msg):
    print(f"[seoul-signal] {msg}", flush=True)


def run(config_path=None, data_dir=None, today=None):
    cfg = yaml.safe_load(open(config_path or os.path.join(ROOT, "config.yaml"), encoding="utf-8"))
    store = Store(data_dir or os.path.join(ROOT, "docs", "data"))
    today = today or datetime.now(timezone.utc).date()
    tgt, cats = cfg["target"], cfg["categories"]
    gc = tgt["gdelt_country"]
    gdelt_countries = gc if isinstance(gc, list) else [gc]
    titles = [t for c in cats.values() for t in c["wiki"]]
    status = {}

    # 1) 위키백과 조회수
    try:
        wdata, werr = wiki.update(store, tgt["wikipedia_lang"], titles, cfg.get("backfill_days", 120), today)
        missing = [t for t, r in wdata["resolved"].items() if r is None]
        status["wikipedia"] = {"ok": True, "missing": missing, "errors": werr[:5]}
        log(f"위키: {len(wdata['views'])}개 문서, 못 찾은 문서 {missing}")
    except Exception as e:
        traceback.print_exc()
        wdata = store.load("wiki.json", {"resolved": {}, "views": {}})
        status["wikipedia"] = {"ok": False, "error": str(e)[:300]}

    # 2) GDELT 보도량·논조
    try:
        tl = store.load("news_timeline.json", {})
        span = "3months" if len(tl) < 30 else "1month"
        got = news.gdelt_timeline(cfg["news_query"], gdelt_countries, span)
        if not got:
            raise RuntimeError("GDELT가 빈 데이터를 돌려줌")
        tl.update(got)
        cutoff = (today - timedelta(days=400)).isoformat()
        tl = {d: v for d, v in sorted(tl.items()) if d >= cutoff}
        store.save("news_timeline.json", tl)
        status["gdelt_timeline"] = {"ok": True, "days": len(tl)}
    except Exception as e:
        traceback.print_exc()
        status["gdelt_timeline"] = {"ok": False, "error": str(e)[:300]}

    # 3) 헤드라인 (구글 뉴스 + GDELT)
    fresh = []
    for name, fn in [
        ("google_news", lambda: news.google_news(cfg["news_query"], tgt["gnews_hl"], tgt["gnews_gl"], tgt["gnews_ceid"])),
        ("gdelt_articles", lambda: news.gdelt_articles(cfg["news_query"], gdelt_countries)),
    ]:
        try:
            got = fn()
            fresh += got
            status[name] = {"ok": True, "count": len(got)}
        except Exception as e:
            traceback.print_exc()
            status[name] = {"ok": False, "error": str(e)[:300]}
    headlines = news.merge_headlines(store.load("headlines.json", []), fresh, KEEP_HEADLINE_DAYS, today.isoformat())

    # 4) AI 분류
    ai_cfg = cfg.get("ai", {})
    models, lang = ai_cfg.get("models", ["gemini-2.5-flash"]), ai_cfg.get("output_language", "한국어")
    used_model = None
    if ai.available():
        todo = [h for h in headlines if "category" not in h][: ai_cfg.get("max_headlines", 80)]
        try:
            labels, used_model = ai.classify(todo, models, lang)
            for h in headlines:
                if h["id"] in labels:
                    h.update(labels[h["id"]])
            status["ai_classify"] = {"ok": True, "classified": len(labels), "model": used_model}
        except Exception as e:
            traceback.print_exc()
            status["ai_classify"] = {"ok": False, "error": str(e)[:300]}
    else:
        status["ai_classify"] = {"ok": False, "error": "GEMINI_API_KEY가 설정되지 않음"}
    store.save("headlines.json", headlines)

    # 5) 통계
    views = wdata.get("views", {})
    end = stats.latest_complete_day(views) or (today - timedelta(days=1))
    st = {
        "as_of": end.isoformat(),
        "categories": stats.category_series(views, cats, end),
        "spikes": stats.spikes(views, cats, end),
        "gap": stats.interest_coverage_gap(views, cats, headlines, end),
    }
    store.save("stats.json", st)

    # 6) AI 일일 브리프 + 주간 리포트
    insights = store.load("insights.json", {"latest": None, "history": []})
    if ai.available():
        week_ago = (today - timedelta(days=7)).isoformat()
        recent = [h for h in headlines if (h.get("date") or "") >= week_ago]
        tl = store.load("news_timeline.json", {})
        ctx = {
            "target": tgt["label"],
            "data_date": end.isoformat(),
            "category_names": {k: f'{c["name"]} ({c["platform"]})' for k, c in cats.items()},
            "category_views_last7_vs_prev7": {
                k: {"last7": sum(st["categories"]["series"][k][-7:]),
                    "prev7": sum(st["categories"]["series"][k][-14:-7])} for k in cats},
            "top_spikes": st["spikes"][:8],
            "interest_vs_coverage": st["gap"]["rows"],
            "news_volume_last14": {d: tl[d] for d in sorted(tl)[-14:]},
            "headlines": [{"id": h["id"], "title": h["title"], "source": h.get("source"),
                           "date": h.get("date"), "category": h.get("category"),
                           "sentiment": h.get("sentiment")} for h in recent[:60]],
        }
        try:
            brief, used_model = ai.daily_brief(ctx, models, lang)
            brief["date"] = today.isoformat()
            brief["model"] = used_model
            insights["latest"] = brief
            insights["history"] = ([brief] + [b for b in insights["history"] if b.get("date") != brief["date"]])[:30]
            status["ai_brief"] = {"ok": True, "model": used_model}
        except Exception as e:
            traceback.print_exc()
            status["ai_brief"] = {"ok": False, "error": str(e)[:300]}

        weekly = store.load("weekly.json", [])
        iso = today.isocalendar()
        week_id = f"{iso[0]}-W{iso[1]:02d}"
        if not any(w.get("week") == week_id for w in weekly) and (today.weekday() == 0 or not weekly):
            try:
                wctx = {"daily_briefs": insights["history"][:7], "spikes": st["spikes"][:10],
                        "interest_vs_coverage": st["gap"]["rows"],
                        "category_views_last7_vs_prev7": ctx["category_views_last7_vs_prev7"]}
                rep, m = ai.weekly_report(wctx, models, lang)
                rep.update({"week": week_id, "date": today.isoformat(), "model": m})
                weekly = [rep] + weekly[:11]
                store.save("weekly.json", weekly)
                status["ai_weekly"] = {"ok": True, "week": week_id}
            except Exception as e:
                traceback.print_exc()
                status["ai_weekly"] = {"ok": False, "error": str(e)[:300]}
    else:
        status["ai_brief"] = {"ok": False, "error": "GEMINI_API_KEY가 설정되지 않음"}
    store.save("insights.json", insights)

    # 7) 급상승 원인 추정
    try:
        ev_path = os.path.join(os.path.dirname(config_path or os.path.join(ROOT, "config.yaml")), "events.yaml")
        events = yaml.safe_load(open(ev_path, encoding="utf-8")) if os.path.exists(ev_path) else []
        items, cat_shifts, xerr = explain.gather(st["spikes"], st["categories"], cats, wdata, events, tgt, end)
        result = {"date": today.isoformat(), "data_date": end.isoformat(), "items": items,
                  "category_shifts": cat_shifts, "groups": [], "model": None}
        if items and ai.available():
            ctx = explain.evidence_for_ai(items, cat_shifts, cats)
            data, m = ai.explain(ctx, models, lang)
            by_key = {x.get("key"): x for x in data.get("items", [])}
            for it in items:
                x = by_key.get(it["key"], {})
                it["summary"] = x.get("summary", "")
                it["hypotheses"] = x.get("hypotheses", [])
                it["unknown"] = bool(x.get("unknown", not it["hypotheses"]))
                it["watch_next"] = x.get("watch_next", "")
            result["groups"], result["model"] = data.get("groups", []), m
        store.save("explanations.json", result)
        status["ai_explain"] = {"ok": True, "targets": len(items), "errors": xerr[:5]}
    except Exception as e:
        traceback.print_exc()
        status["ai_explain"] = {"ok": False, "error": str(e)[:300]}

    meta = {
        "project": cfg["project"],
        "target": tgt["label"],
        "wikipedia_lang": tgt["wikipedia_lang"],
        "categories": {k: {"name": c["name"], "platform": c["platform"], "link": c.get("link", ""),
                           "wiki": c["wiki"]} for k, c in cats.items()},
        "last_run": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "status": status,
    }
    store.save("meta.json", meta)
    log("완료: " + ", ".join(f"{k}={'OK' if v.get('ok') else '실패'}" for k, v in status.items()))
    # 핵심 데이터(위키)가 실패하면 실행 실패로 표시해서 GitHub이 메일로 알려 주게 한다
    return 0 if status.get("wikipedia", {}).get("ok") else 1


if __name__ == "__main__":
    sys.exit(run())
