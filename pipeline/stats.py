"""통계 계산: 카테고리 추이, 급상승 키워드, 관심-보도 격차."""
from datetime import date, timedelta
from statistics import mean, pstdev

CORE = ["peaks", "heritage", "scenes", "heroes"]


def _days(end: date, n):
    return [(end - timedelta(days=i)).isoformat() for i in range(n - 1, -1, -1)]


def latest_complete_day(views):
    """모든 문서 중 데이터가 있는 가장 최근 날짜."""
    ds = [d for s in views.values() for d in s]
    return date.fromisoformat(max(ds)) if ds else None


def category_series(views, categories, end: date, n=120):
    days = _days(end, n)
    out = {"dates": days, "series": {}}
    for key, cat in categories.items():
        out["series"][key] = [
            sum(views.get(t, {}).get(d, 0) for t in cat["wiki"]) for d in days
        ]
    return out


def spikes(views, categories, end: date):
    """문서별 급상승 지표.
    z: 어제 조회수가 직전 28일 평균에서 표준편차 몇 배만큼 벗어났는지
    change7: 최근 7일 합계가 그 전 7일 대비 몇 % 변했는지"""
    cat_of = {t: k for k, c in categories.items() for t in c["wiki"]}
    rows = []
    for title, s in views.items():
        last = s.get(end.isoformat())
        base = [s[d] for d in _days(end - timedelta(days=1), 28) if d in s]
        if last is None or len(base) < 14:
            continue
        m, sd = mean(base), pstdev(base)
        z = (last - m) / sd if sd > 0 else 0.0
        recent = sum(s.get(d, 0) for d in _days(end, 7))
        prev = sum(s.get(d, 0) for d in _days(end - timedelta(days=7), 7))
        change7 = (recent - prev) / prev * 100 if prev else None
        rows.append({
            "title": title, "category": cat_of.get(title),
            "views": last, "avg28": round(m, 1), "z": round(z, 2),
            "week": recent, "change7": None if change7 is None else round(change7, 1),
        })
    rows.sort(key=lambda r: r["z"], reverse=True)
    return rows


def interest_coverage_gap(views, categories, headlines, end: date, days=7):
    """카테고리별 '관심 점유율'(위키 조회수)과 '보도 점유율'(헤드라인 분류)을 비교.
    관심은 큰데 보도가 적으면 홍보대사가 채울 수 있는 빈틈이다."""
    window = set(_days(end, days))
    interest = {k: sum(v for t in categories[k]["wiki"]
                       for d, v in views.get(t, {}).items() if d in window)
                for k in CORE}
    cutoff = (end - timedelta(days=days - 1)).isoformat()
    coverage = {k: 0 for k in CORE}
    for h in headlines:
        if h.get("category") in coverage and (h.get("date") or "") >= cutoff:
            coverage[h["category"]] += 1
    ti, tc = sum(interest.values()), sum(coverage.values())
    rows = []
    for k in CORE:
        ishare = interest[k] / ti * 100 if ti else 0
        cshare = coverage[k] / tc * 100 if tc else None
        rows.append({"category": k, "interest_views": interest[k],
                     "interest_share": round(ishare, 1),
                     "headline_count": coverage[k],
                     "coverage_share": None if cshare is None else round(cshare, 1),
                     "gap": None if cshare is None else round(ishare - cshare, 1)})
    return {"rows": rows, "headlines_classified": tc, "window_days": days}
