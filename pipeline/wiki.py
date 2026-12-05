"""위키백과 문서 조회수 수집 (무료, 키 불필요)."""
from datetime import date, timedelta
from urllib.parse import quote

from . import net


def resolve_titles(lang, titles):
    """문서 제목을 실제 제목으로 보정한다. 없는 문서는 None."""
    result = {}
    api = f"https://{lang}.wikipedia.org/w/api.php"
    for i in range(0, len(titles), 40):
        chunk = titles[i:i + 40]
        r = net.get(api, params={
            "action": "query", "format": "json", "redirects": 1,
            "titles": "|".join(chunk),
        })
        q = r.json().get("query", {})
        mapping = {t: t for t in chunk}
        for step in ("normalized", "redirects"):
            for item in q.get(step, []):
                for orig, cur in mapping.items():
                    if cur == item["from"]:
                        mapping[orig] = item["to"]
        missing = {p["title"] for p in q.get("pages", {}).values() if "missing" in p}
        for orig, cur in mapping.items():
            result[orig] = None if cur in missing else cur
    return result


def fetch_daily(lang, title, start: date, end: date):
    """하루 단위 조회수 {YYYY-MM-DD: 조회수}. 사람(user) 조회만 센다."""
    t = quote(title.replace(" ", "_"), safe="")
    url = (
        "https://wikimedia.org/api/rest_v1/metrics/pageviews/per-article/"
        f"{lang}.wikipedia/all-access/user/{t}/daily/"
        f"{start:%Y%m%d}/{end:%Y%m%d}"
    )
    r = net.get(url, ok_404=True)
    if r is None:
        return {}
    out = {}
    for item in r.json().get("items", []):
        ts = item["timestamp"]  # 2026110100
        out[f"{ts[0:4]}-{ts[4:6]}-{ts[6:8]}"] = int(item["views"])
    return out


def update(store, lang, titles, backfill_days, today: date):
    """저장된 데이터에 최근 조회수를 덧붙인다."""
    data = store.load("wiki.json", {"resolved": {}, "views": {}})
    unresolved = [t for t in titles if t not in data["resolved"]]
    # 매주 월요일에는 전체 제목을 다시 확인 (문서 이동 대비)
    if today.weekday() == 0:
        unresolved = list(titles)
    if unresolved:
        data["resolved"].update(resolve_titles(lang, unresolved))

    end = today - timedelta(days=1)
    errors = []
    for orig in titles:
        real = data["resolved"].get(orig)
        if not real:
            continue
        series = data["views"].setdefault(orig, {})
        start = end - timedelta(days=(backfill_days if len(series) < 7 else 10))
        try:
            series.update(fetch_daily(lang, real, start, end))
        except RuntimeError as e:
            errors.append(f"{orig}: {e}")
    # 설정에서 빠진 키워드 정리
    data["views"] = {k: v for k, v in data["views"].items() if k in titles}
    data["resolved"] = {k: v for k, v in data["resolved"].items() if k in titles}
    store.save("wiki.json", data)
    return data, errors
