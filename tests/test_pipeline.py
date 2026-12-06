"""인터넷 없이 가짜 응답으로 전체 파이프라인을 돌려 보는 테스트.
실행: python -m pytest tests  (또는 python tests/test_pipeline.py)
여기서 만드는 숫자는 모두 테스트용 가짜 데이터입니다."""
import json
import os
import random
import sys
import tempfile
from datetime import date, timedelta
from urllib.parse import unquote

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pipeline import main, net  # noqa: E402


class FakeResp:
    def __init__(self, status=200, body=None, text=None):
        self.status_code = status
        self._body = body
        self.text = text if text is not None else json.dumps(body)
        self.content = self.text.encode()

    def json(self):
        return self._body if self._body is not None else json.loads(self.text)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


MISSING = {"Seoul Forest"}  # 없는 문서 처리 확인용
REDIRECT = {"March 1st Movement": "March 1st Movement (Korea)"}


def fake_get(today):
    rnd = random.Random(42)

    def _get(url, params=None, **kw):
        params = params or {}
        if "w/api.php" in url and params.get("prop") == "revisions":
            revs = [{"timestamp": (today - timedelta(days=i)).strftime("%Y-%m-%dT10:00:00Z"),
                     "comment": f"edit {i}"} for i in (1, 1, 2, 2, 30, 50)]
            return FakeResp(body={"query": {"pages": {"1": {"title": params["titles"], "revisions": revs}}}})
        if "w/api.php" in url:
            titles = params["titles"].split("|")
            pages, redirects = {}, []
            for i, t in enumerate(titles):
                real = REDIRECT.get(t, t)
                if real != t:
                    redirects.append({"from": t, "to": real})
                pages[str(-i if t in MISSING else i + 1)] = {"title": real, **({"missing": ""} if t in MISSING else {})}
            return FakeResp(body={"query": {"redirects": redirects, "pages": pages}})
        if "pageviews/per-article" in url:
            parts = url.split("/")
            title = unquote(parts[-4])
            start, end = date.fromisoformat(f"{parts[-2][:4]}-{parts[-2][4:6]}-{parts[-2][6:8]}"), \
                date.fromisoformat(f"{parts[-1][:4]}-{parts[-1][4:6]}-{parts[-1][6:8]}")
            base = 200 + (hash(title) % 3000)
            items, d = [], start
            while d <= end:
                v = base + rnd.randint(-80, 80)
                if title == "Gyeongbokgung" and d == end:
                    v = base * 4  # 급상승 시나리오
                items.append({"timestamp": d.strftime("%Y%m%d00"), "views": max(v, 0)})
                d += timedelta(days=1)
            return FakeResp(body={"items": items})
        if "gdeltproject" in url:
            mode = params["mode"]
            if mode == "artlist":
                return FakeResp(body={"articles": [
                    {"title": "Seoul palace night tours draw record crowds", "url": "https://ex.com/a",
                     "domain": "ex.com", "seendate": today.strftime("%Y%m%dT010000Z")},
                    {"title": "Seoul stocks slide as chipmakers fall", "url": "https://ex.com/b",
                     "domain": "ex.com", "seendate": today.strftime("%Y%m%dT020000Z")}]})
            days = 90 if params["timespan"] == "3months" else 30
            data = []
            for i in range(days):
                d = today - timedelta(days=days - i)
                v = rnd.randint(150, 400) if mode == "timelinevolraw" else round(rnd.uniform(-3, 2), 2)
                data.append({"date": d.strftime("%Y%m%dT000000Z"), "value": v, "norm": 90000})
            return FakeResp(body={"timeline": [{"series": "x", "data": data}]})
        if "news.google.com" in url:
            rss = f"""<rss><channel>
<item><title>K-pop fans flock to Seongsu pop-up stores - Example Times</title><link>https://ex.org/1</link>
<pubDate>{today.strftime('%a, %d %b %Y')} 03:00:00 GMT</pubDate><source url="https://ex.org">Example Times</source></item>
<item><title>Gyeongbokgung night tours draw record crowds - Daily Ex</title><link>https://ex.org/3</link>
<pubDate>{today.strftime('%a, %d %b %Y')} 05:00:00 GMT</pubDate><source url="https://ex.net">Daily Ex</source></item>
<item><title>Seoul announces new Han River park plan - Daily Ex</title><link>https://ex.org/2</link>
<pubDate>{today.strftime('%a, %d %b %Y')} 04:00:00 GMT</pubDate><source url="https://ex.net">Daily Ex</source></item>
</channel></rss>"""
            return FakeResp(text=rss)
        raise AssertionError("예상 못한 URL " + url)

    return _get


def fake_post(url, payload, headers=None, timeout=0):
    prompt = payload["contents"][0]["parts"][0]["text"]
    if "gemini-3-flash:" in url:  # 첫 모델이 없는 상황 → 자동 전환 확인
        return FakeResp(status=404, text='{"error":{"message":"models/gemini-3-flash is not found"}}')
    if "헤드라인 각각을 분류" in prompt:
        n = sum(1 for line in prompt.splitlines() if line[:1].isdigit() and ". [" in line)
        cats = ["heritage", "economy", "scenes", "peaks"]
        out = {"items": [{"i": i, "category": cats[i % 4], "sentiment": "positive" if i % 2 == 0 else "neutral",
                          "title_ko": f"(테스트 번역 {i})"} for i in range(n)]}
    elif "급상승한 키워드" in prompt:
        out = {"items": [{"key": "Gyeongbokgung", "summary": "야간 개장 보도와 겹침",
                          "hypotheses": [{"reason": "궁궐 야간 관람 기록 보도", "confidence": "high", "evidence": ["N1", "E"]}],
                          "unknown": False, "watch_next": "다음 주 보도 추이"}],
               "groups": []}
    elif "주간 리포트" in prompt:
        out = {"headline": "테스트 주간 요약", "summary": ["문단"], "next_actions": ["a", "b", "c"],
               "sns_post_en": "Test post #Seoul", "sns_post_ko": "테스트 게시글"}
    else:
        out = {"brief": ["테스트 브리프 1", "테스트 브리프 2"],
               "ideas": [{"platform": "heritage", "title": "테스트 아이디어", "hook_en": "Test hook", "why": "테스트 근거"}],
               "watch": []}
    return FakeResp(body={"candidates": [{"content": {"parts": [{"text": json.dumps(out, ensure_ascii=False)}]}}]})


def run_fake(data_dir, today):
    net.get = fake_get(today)
    net.post_json = fake_post
    import time
    time.sleep = lambda s: None
    os.environ["GEMINI_API_KEY"] = "test"
    return main.run(data_dir=data_dir, today=today)


def test_full_pipeline():
    today = date(2026, 12, 7)  # 월요일 → 주간 리포트 생성
    with tempfile.TemporaryDirectory() as d:
        assert run_fake(d, today) == 0
        first = json.load(open(os.path.join(d, "meta.json"), encoding="utf-8"))
        assert first["status"]["ai_classify"]["model"] == "gemini-3-flash-preview", "모델 자동 전환"
        assert run_fake(d, today + timedelta(days=1)) == 0  # 두 번째 실행(증분)
        load = lambda n: json.load(open(os.path.join(d, n), encoding="utf-8"))
        meta, st, wiki, hs = load("meta.json"), load("stats.json"), load("wiki.json"), load("headlines.json")
        assert meta["status"]["wikipedia"]["missing"] == ["Seoul Forest"]
        assert wiki["resolved"]["March 1st Movement"] == "March 1st Movement (Korea)"
        assert len(wiki["views"]["Gyeongbokgung"]) >= 120
        assert st["spikes"], "급상승 계산"
        assert all(h.get("category") for h in hs), "모든 헤드라인 분류"
        assert load("insights.json")["latest"]["brief"]
        assert load("weekly.json")[0]["week"] == "2026-W50"
        assert st["gap"]["headlines_classified"] > 0
        ex = load("explanations.json")
        g = [i for i in ex["items"] if i["key"] == "Gyeongbokgung"][0]
        assert g["hypotheses"] and g["news"] and g["edits"]["surge"], "원인 추정"
        assert meta["status"]["ai_explain"]["ok"]
        print("OK", json.dumps(meta["status"], ensure_ascii=False))


if __name__ == "__main__":
    test_full_pipeline()
