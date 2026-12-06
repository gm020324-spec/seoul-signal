"""외신 수집: GDELT(보도량·논조) + 구글 뉴스 RSS(헤드라인)."""
import hashlib
import json
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

from . import net

GDELT = "https://api.gdeltproject.org/api/v2/doc/doc"


_blocked = False


def _gdelt(params):
    """GDELT 호출. 한도 초과(429)가 나면 이번 실행에서는 GDELT를 건너뛴다."""
    global _blocked
    if _blocked:
        raise RuntimeError("GDELT 요청 한도 초과로 이번 실행은 건너뜀")
    try:
        r = net.get(GDELT, params={**params, "format": "json"}, wait=15, retries=2)
    except RuntimeError as e:
        if "429" in str(e):
            _blocked = True
        raise
    time.sleep(8)  # GDELT는 5초에 1회 이하 요청을 권장
    text = r.text.strip()
    if not text.startswith("{"):
        raise RuntimeError(f"GDELT 응답 오류: {text[:120]}")
    return json.loads(text)


def gdelt_timeline(query, countries, timespan="3months"):
    """{날짜: {count, total, tone}} 형태의 일별 보도량과 평균 논조.
    countries는 국가 표기 후보 목록 (예: unitedstates, US). 데이터가 나오는 첫 표기를 쓴다."""
    for country in countries:
        out = _gdelt_timeline_one(query, country, timespan)
        if out:
            return out
    return {}


def _gdelt_timeline_one(query, country, timespan):
    q = f"{query} sourcecountry:{country}"
    out = {}
    vol = _gdelt({"query": q, "mode": "timelinevolraw", "timespan": timespan})
    for series in vol.get("timeline", []):
        for p in series.get("data", []):
            d = f"{p['date'][0:4]}-{p['date'][4:6]}-{p['date'][6:8]}"
            row = out.setdefault(d, {"count": 0, "total": 0, "_tone": []})
            row["count"] += int(p.get("value", 0))
            row["total"] += int(p.get("norm", 0))
    tone = _gdelt({"query": q, "mode": "timelinetone", "timespan": timespan})
    for series in tone.get("timeline", []):
        for p in series.get("data", []):
            d = f"{p['date'][0:4]}-{p['date'][4:6]}-{p['date'][6:8]}"
            out.setdefault(d, {"count": 0, "total": 0, "_tone": []})["_tone"].append(float(p.get("value", 0)))
    for row in out.values():
        t = row.pop("_tone")
        row["tone"] = round(sum(t) / len(t), 3) if t else None
    return out


def _hid(title):
    return hashlib.sha1(title.strip().lower().encode()).hexdigest()[:12]


def gdelt_articles(query, countries, timespan="1d", maxrecords=75):
    data = {}
    for country in countries:
        q = f"{query} sourcecountry:{country} sourcelang:english"
        data = _gdelt({"query": q, "mode": "artlist", "timespan": timespan,
                       "maxrecords": maxrecords, "sort": "datedesc"})
        if data.get("articles"):
            break
    out = []
    for a in data.get("articles", []):
        sd = a.get("seendate", "")
        out.append({
            "id": _hid(a.get("title", "")),
            "title": a.get("title", "").strip(),
            "url": a.get("url"),
            "source": a.get("domain"),
            "date": f"{sd[0:4]}-{sd[4:6]}-{sd[6:8]}" if len(sd) >= 8 else None,
            "origin": "GDELT",
        })
    return out


def google_news(query, hl, gl, ceid):
    return google_news_raw(f"{query} when:1d", hl, gl, ceid)


def google_news_raw(q, hl, gl, ceid):
    """구글 뉴스 RSS 검색 (q에 검색 연산자를 그대로 넣는다)."""
    r = net.get("https://news.google.com/rss/search",
                params={"q": q, "hl": hl, "gl": gl, "ceid": ceid})
    root = ET.fromstring(r.content)
    out = []
    for item in root.iter("item"):
        title = (item.findtext("title") or "").strip()
        src_el = item.find("source")
        source = src_el.text.strip() if src_el is not None and src_el.text else ""
        # 구글 뉴스 제목 끝의 " - 언론사명" 제거
        if source and title.endswith(" - " + source):
            title = title[: -len(source) - 3].strip()
        try:
            d = parsedate_to_datetime(item.findtext("pubDate")).astimezone(timezone.utc).date().isoformat()
        except Exception:
            d = datetime.now(timezone.utc).date().isoformat()
        out.append({"id": _hid(title), "title": title, "url": item.findtext("link"),
                    "source": source, "date": d, "origin": "Google News"})
    return out


def merge_headlines(existing, new, keep_days, today_iso):
    """중복 제거 후 최근 keep_days일만 남긴다. 기존 분류 결과는 보존."""
    by_id = {h["id"]: h for h in existing}
    for h in new:
        if h["title"] and h["id"] not in by_id:
            by_id[h["id"]] = h
    from datetime import date, timedelta
    cutoff = (date.fromisoformat(today_iso) - timedelta(days=keep_days)).isoformat()
    items = [h for h in by_id.values() if (h.get("date") or today_iso) >= cutoff]
    items.sort(key=lambda h: h.get("date") or "", reverse=True)
    return items
