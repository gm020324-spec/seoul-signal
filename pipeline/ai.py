"""Gemini로 헤드라인 분류, 일일 브리프, 주간 리포트를 만든다."""
import json
import os
import time

from . import net

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

CATEGORY_GUIDE = """카테고리 정의:
- peaks: 서울의 자연(산, 한강, 공원, 하천)
- heritage: 궁궐·전통 건축·유산·전통문화
- scenes: K-pop·드라마·영화·패션·음식·핫플레이스 등 대중문화와 관광
- heroes: 일제강점기 독립운동·근현대 역사
- society: 사회·사건·사고·생활
- politics: 정치·외교·안보·북한
- economy: 경제·기업·기술·부동산
- other: 서울과 무관하거나 분류 불가"""


class GeminiError(RuntimeError):
    pass


def available():
    return bool(os.environ.get("GEMINI_API_KEY"))


def discover_models():
    """API 키로 쓸 수 있는 텍스트용 Flash 모델 목록 (최신 버전 우선)."""
    key = os.environ["GEMINI_API_KEY"]
    try:
        r = net.get("https://generativelanguage.googleapis.com/v1beta/models",
                    params={"key": key, "pageSize": 200}, retries=2)
    except RuntimeError:
        return []
    names = []
    for m in r.json().get("models", []):
        name = m.get("name", "").replace("models/", "")
        if ("generateContent" in m.get("supportedGenerationMethods", []) and "flash" in name
                and not any(x in name for x in ("image", "tts", "live", "audio", "embedding", "thinking", "exp"))):
            names.append(name)
    return sorted(names, reverse=True)


def _call(prompt, models):
    key = os.environ["GEMINI_API_KEY"]
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
    }
    errors = []
    tried = set()
    queue = list(models)
    discovered = False
    while True:
        if not queue:
            if discovered:
                break
            discovered = True
            queue = [m for m in discover_models() if m not in tried][:4]
            if not queue:
                break
        model = queue.pop(0)
        tried.add(model)
        for attempt in range(3):
            r = net.post_json(API.format(model=model), payload,
                              headers={"x-goog-api-key": key})
            if r.status_code in (429, 500, 503):
                if attempt < 2:
                    time.sleep(20 * (attempt + 1))
                    continue
                errors.append(f"{model}: 일시적 오류(HTTP {r.status_code})")
                break
            if r.status_code in (400, 404) and "not found" in r.text.lower():
                errors.append(f"{model}: 모델 없음")
                break
            if r.status_code != 200:
                errors.append(f"{model}: HTTP {r.status_code} {r.text[:200]}")
                break
            try:
                text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(text), model
            except (KeyError, IndexError, json.JSONDecodeError) as e:
                errors.append(f"{model}: 응답 해석 실패 {e}")
                break
    raise GeminiError(" / ".join(errors) or "사용 가능한 모델 없음")


def classify(headlines, models, lang):
    """아직 분류 안 된 헤드라인에 category, sentiment, title_ko를 붙인다."""
    if not headlines:
        return {}, None
    lines = "\n".join(f'{i}. [{h.get("source","")}] {h["title"]}' for i, h in enumerate(headlines))
    prompt = f"""너는 해외 언론의 서울 관련 보도를 분석하는 연구 보조원이다.
아래 영어권 뉴스 헤드라인 각각을 분류해라.

{CATEGORY_GUIDE}

sentiment는 서울/한국의 대외 이미지 관점에서 positive, neutral, negative 중 하나.
title_ko는 헤드라인의 자연스러운 {lang} 번역.

헤드라인:
{lines}

JSON으로만 답하라:
{{"items": [{{"i": 번호, "category": "...", "sentiment": "...", "title_ko": "..."}}]}}"""
    data, model = _call(prompt, models)
    out = {}
    for it in data.get("items", []):
        try:
            out[headlines[int(it["i"])]["id"]] = {
                "category": it.get("category", "other"),
                "sentiment": it.get("sentiment", "neutral"),
                "title_ko": it.get("title_ko", ""),
            }
        except (KeyError, ValueError, IndexError):
            continue
    return out, model


def daily_brief(context, models, lang):
    prompt = f"""너는 반크(VANK) '글로벌 서울 AI 문화관광 홍보대사'를 돕는 데이터 분석가다.
아래는 미국·영어권에서 서울에 대한 관심과 보도를 수집한 실제 데이터다.
데이터에 없는 숫자나 사실은 절대 만들지 마라. 근거가 약하면 '신호가 약함'이라고 써라.\ninterest_vs_coverage에서 coverage_share가 null이면 헤드라인 분류가 아직 안 된 것이니 보도 점유율·격차는 언급하지 마라.

[데이터]
{json.dumps(context, ensure_ascii=False, indent=1)}

할 일:
1. brief: 오늘 주목할 점 3~5개. 각 항목은 한두 문장, 반드시 위 데이터의 수치나 헤드라인을 근거로.
2. ideas: 홍보대사가 바로 만들 수 있는 콘텐츠 아이디어 3개.
   platform은 peaks/heritage/scenes/heroes 중 하나 (반크 Seoul Peaks/Heritage/Scenes/Heroes).
   관심은 높은데 보도가 적은 영역(gap이 양수)이나 급상승 키워드를 우선 활용.
   hook_en은 영어권 SNS용 한 문장 훅.
3. watch: 서울·한국에 대한 오해, 부정확한 서술, 부정적 프레임이 있을 수 있어 확인이 필요한 헤드라인
   (없으면 빈 배열). id는 헤드라인 id 그대로.

모든 설명은 {lang}로. JSON으로만 답하라:
{{"brief": ["..."],
 "ideas": [{{"platform": "...", "title": "...", "hook_en": "...", "why": "..."}}],
 "watch": [{{"id": "...", "note": "..."}}]}}"""
    return _call(prompt, models)


def weekly_report(context, models, lang):
    prompt = f"""너는 반크(VANK) '글로벌 서울 AI 문화관광 홍보대사'의 주간 리포트를 쓰는 분석가다.
아래는 지난 7일간 미국·영어권의 서울 관심도·보도 데이터와 일일 브리프다.
데이터에 없는 숫자나 사실은 만들지 마라.

[데이터]
{json.dumps(context, ensure_ascii=False, indent=1)}

JSON으로만 답하라 (설명은 {lang}):
{{"headline": "이번 주를 요약하는 한 문장",
 "summary": ["문단1", "문단2", "문단3"],
 "next_actions": ["다음 주 홍보대사 활동 제안 3개"],
 "sns_post_en": "영어권 SNS에 올릴 서울 소개 게시글 (해시태그 포함, 280자 이내)",
 "sns_post_ko": "같은 내용의 한국어 게시글"}}"""
    return _call(prompt, models)


def explain(context, models, lang):
    prompt = f"""너는 영어권의 서울 관심도 변화를 해석하는 신중한 데이터 분석가다.
아래는 영어 위키백과 조회수가 급상승한 키워드와, 그 시점에 수집한 증거다.
증거 번호: N=그 무렵 해당 키워드 뉴스, E=위키백과 편집 기록, C=함께 오른 키워드, V=가까운 기념일·이벤트.

[데이터]
{json.dumps(context, ensure_ascii=False, indent=1)}

규칙:
- 각 키워드마다 급상승 원인 가설을 가능성 높은 순서로 최대 3개 제시하라.
- 모든 가설에는 반드시 근거 증거 번호를 붙여라. 증거와 연결되지 않는 추측은 쓰지 마라.
- 뉴스가 정말 그 키워드와 같은 대상을 다루는지 먼저 확인하라. 동명이인, 비슷한 이름, 스치듯 언급한 기사는 근거로 쓰지 마라.
- confidence 기준:
  high = 그 키워드를 직접 다룬 뉴스나 이벤트가 급상승일 ±2일 안에 있고, 그 정도 관심을 끌 만한 규모일 때만.
  medium = 직접 관련 뉴스가 있지만 날짜나 규모가 애매하거나, 함께 오른 키워드로 공통 원인이 강하게 시사될 때.
  low = 정황뿐일 때. 함께 오른 키워드(C)만으로는 medium을 넘지 마라.
- 한국 연예 뉴스 한 건이 영어 위키 조회수를 크게 움직이기는 어렵다는 점도 고려하라.
- 증거가 없거나 너무 약하면 hypotheses를 비우고 unknown을 true로 하라. 지어내는 것보다 '원인 불명'이 낫다.
- 여러 키워드가 함께 올랐으면 groups에 묶어라. groups의 summary도 증거로 뒷받침되는 만큼만 쓰고, 공통 원인을 보여 주는 증거가 없으면 '함께 올랐지만 공통 원인은 아직 확인되지 않음'이라고 써라. '가능성이 높다' 같은 단정은 증거가 있을 때만.
- watch_next: 가설을 확인하려면 무엇을 더 보면 되는지 한 문장.
- 모든 문장은 {lang}로.

JSON으로만 답하라:
{{"items": [{{"key": "키워드", "summary": "한 문장 요약",
   "hypotheses": [{{"reason": "...", "confidence": "high|medium|low", "evidence": ["N1", "V1"]}}],
   "unknown": false, "watch_next": "..."}}],
 "groups": [{{"keys": ["...", "..."], "summary": "공통 원인 추정"}}]}}"""
    return _call(prompt, models)
