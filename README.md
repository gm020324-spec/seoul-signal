# 서울 시그널 (Seoul Signal)

미국·영어권에서 서울에 대한 관심과 보도를 **매일 자동으로 수집하고 AI로 분석**하는 대시보드입니다.
반크(VANK) 글로벌 서울 AI 문화관광 홍보대사 활동용으로, 반크의 4개 플랫폼
(Seoul Peaks · Seoul Heritage · Seoul Scenes · Seoul Heroes) 카테고리에 맞춰 만들었습니다.

## 무엇을 하나요

| 매일 하는 일 | 데이터 출처 |
|---|---|
| 서울 관련 영어 위키백과 문서 26개의 조회수 수집 | Wikimedia Pageviews API |
| 미국 언론의 'Seoul' 보도량과 논조 수집 | GDELT Project |
| 최근 영어권 뉴스 헤드라인 수집 | Google News RSS, GDELT |
| 헤드라인을 카테고리·논조별로 분류하고 한국어로 번역 | Google Gemini |
| 급상승 키워드 탐지, 관심-보도 격차 계산 | 자체 통계 |
| 오늘의 브리프, 콘텐츠 아이디어 3개, 확인이 필요한 보도 | Google Gemini |
| 급상승 키워드의 원인 추정 (그 무렵 뉴스·위키 편집 기록·함께 오른 키워드·기념일을 근거로 가설 제시) | Google News, Wikipedia, Gemini |
| (매주 월요일) 주간 리포트와 SNS 게시글 초안 | Google Gemini |

비용은 **0원**입니다. GitHub(무료)이 매일 아침 7시쯤 자동으로 돌리고, 결과를 웹페이지로 공개합니다.

---

## 설정 방법 (약 20분, 코딩 필요 없음)

### 1단계. Gemini API 키 받기

1. https://aistudio.google.com 에 구글 계정으로 로그인
2. 왼쪽 메뉴나 상단에서 **Get API key** (API 키 만들기)를 누르고 새 키를 만듭니다
3. `AIza…`로 시작하는 키를 복사해서 메모장에 잠시 붙여 둡니다

> 키는 비밀번호와 같습니다. 다른 사람에게 보여 주거나 파일에 직접 적지 마세요.

### 2단계. GitHub 계정과 저장소 만들기

1. https://github.com 에서 회원가입 (이미 있으면 로그인)
2. 오른쪽 위 **+** 버튼 → **New repository**
3. Repository name: `seoul-signal`
4. **Public** 선택 (무료로 웹페이지를 공개하려면 Public이어야 해요)
5. 다른 옵션은 건드리지 말고 **Create repository**

### 3단계. 파일 올리기

1. 받은 `seoul-signal.zip`의 압축을 풉니다
2. 방금 만든 저장소 화면에서 **uploading an existing file** 링크를 누릅니다
3. 압축 푼 `seoul-signal` 폴더 **안에 있는 것 전부**를 끌어다 놓습니다
   (`config.yaml`, `docs`, `pipeline`, `requirements.txt`, `README.md`, `tests`, `.github`)
4. 아래쪽 **Commit changes** 클릭

**맥 사용자 주의:** `.github` 폴더는 이름이 점(.)으로 시작해서 Finder에서 숨겨져 있어요.
Finder에서 `Cmd + Shift + .` 을 누르면 보입니다. 이 폴더도 꼭 같이 올려야 해요.

올린 뒤 저장소 첫 화면에 `.github` 폴더가 보이면 성공입니다.
안 보이면 → 아래 [자주 묻는 질문](#자주-묻는-질문)의 "`.github` 폴더가 안 올라가요"를 보세요.

### 4단계. API 키 등록

1. 저장소 상단 **Settings** → 왼쪽 **Secrets and variables** → **Actions**
2. **New repository secret**
3. Name: `GEMINI_API_KEY` (정확히 이대로)
4. Secret: 1단계에서 복사한 키 붙여넣기 → **Add secret**

### 5단계. 자동 실행 권한 켜기

1. **Settings** → 왼쪽 **Actions** → **General**
2. 맨 아래 **Workflow permissions**에서 **Read and write permissions** 선택 → **Save**

### 6단계. 첫 수집 실행

1. 저장소 상단 **Actions** 탭 (활성화 버튼이 나오면 눌러 주세요)
2. 왼쪽 **매일 데이터 수집** → 오른쪽 **Run workflow** → 초록 **Run workflow**
3. 5~10분 기다리면 초록색 체크가 뜹니다. 처음에는 지난 120일치 데이터를 한꺼번에 채워요

빨간 X가 뜨면 눌러서 **수집·분석 실행** 단계의 로그를 확인하세요.

### 7단계. 웹페이지 공개

1. **Settings** → 왼쪽 **Pages**
2. Source: **Deploy from a branch**
3. Branch: **main**, 폴더: **/docs** → **Save**
4. 1~2분 뒤 같은 화면 위쪽에 주소가 나타납니다:
   `https://내아이디.github.io/seoul-signal/`

이제 매일 아침 자동으로 업데이트됩니다. 끝!

---

## 내 마음대로 바꾸기

모든 설정은 `config.yaml` 한 파일에 있어요. GitHub에서 파일을 열고 연필(✏️) 아이콘을 눌러 고친 뒤
**Commit changes**하면 다음 실행부터 반영됩니다.

- **키워드 추가/삭제:** `wiki:` 아래에 영어 위키백과 문서 제목을 한 줄씩 추가
  (위키백과 주소 `en.wikipedia.org/wiki/Gyeongbokgung`의 마지막 부분, `_`는 띄어쓰기로)
- **반크 플랫폼 링크:** 각 카테고리의 `link: ""` 안에 주소를 넣으면 대시보드 아이디어 카드에 링크가 생겨요
- **다른 나라로 바꾸기:** `target`에서 언어와 나라를 바꿉니다. 예) 스페인어·멕시코:
  `wikipedia_lang: "es"`, `gdelt_country: "mexico"`, `gnews_hl: "es-419"`, `gnews_gl: "MX"`, `gnews_ceid: "MX:es-419"`.
  이때 `wiki:` 키워드도 그 언어판의 문서 제목으로 바꿔야 해요

- **기념일·이벤트 추가:** `events.yaml`에 드라마 공개일, 축제, 기념일을 적어 두면 원인 추정 때 증거로 쓰여요

대시보드 맨 아래 **수집 상태**에 위키에서 찾지 못한 키워드가 표시되니, 제목을 틀려도 바로 알 수 있어요.

## 지표 읽는 법

- **관심도(위키 조회수):** 영어권 사람들이 그 주제를 얼마나 찾아보는지. 실제 방문객 수가 아니라 관심의 상대적 크기
- **z 점수:** 어제 조회수가 평소보다 얼마나 튀었는지. 2 이상이면 뚜렷한 급상승
- **관심 vs 보도 격차:** 관심 점유율이 보도 점유율보다 크면, 사람들은 궁금해하는데 언론이 덜 다루는 영역 → 홍보대사가 콘텐츠로 채울 기회
- **보도 논조:** GDELT의 평균 어조 점수. 0보다 크면 긍정적 단어가 많은 보도

AI가 쓴 요약과 분류는 틀릴 수 있어요. 활동에 쓰기 전에 원문 링크를 꼭 확인하세요.

## 자주 묻는 질문

**`.github` 폴더가 안 올라가요.**
저장소에서 **Add file → Create new file**을 누르고, 파일 이름 칸에
`.github/workflows/daily.yml` 을 그대로 입력하세요 (슬래시를 치면 폴더가 자동으로 생겨요).
그리고 압축 푼 폴더의 `.github/workflows/daily.yml` 파일을 메모장으로 열어 내용을 전부 붙여넣고 **Commit changes**.

**실패하면 어떻게 알 수 있나요?**
GitHub이 가입 이메일로 실패 알림을 보내요. 대시보드의 **수집 상태**에서도 어떤 소스가 실패했는지 보여요.
GDELT나 뉴스 하나가 실패해도 나머지는 계속 수집됩니다.

**AI 브리프가 비어 있어요.**
4단계 키 이름이 정확히 `GEMINI_API_KEY`인지 확인하세요. 수집 상태에 오류 내용이 나옵니다.
Gemini 모델 이름이 바뀌면 `config.yaml`의 `ai: models:` 목록에 새 모델 이름을 앞에 추가하세요.

**돈이 나가나요?**
GitHub Actions(공개 저장소)와 Pages는 무료이고, Gemini는 무료 등급 키로 하루 몇 번만 호출합니다.
참고로 Gemini 무료 등급은 입력 내용이 구글 서비스 개선에 쓰일 수 있는데, 여기서는 공개된 뉴스 제목과 통계만 보냅니다.

**한동안 신경 안 써도 계속 돌아가나요?**
매일 데이터를 저장하면서 저장소가 활동 상태로 유지돼요. 그래도 Actions 탭에서
"workflow disabled" 안내가 보이면 **Enable workflow**를 눌러 주세요.

## 파일 구조

```
config.yaml              설정 (여기만 고치면 됨)
events.yaml              원인 추정에 쓰는 기념일·이벤트 달력
pipeline/                수집·분석 프로그램
  wiki.py                위키백과 조회수
  news.py                GDELT, 구글 뉴스
  stats.py               급상승·격차 계산
  explain.py             급상승 원인 추정용 증거 수집
  ai.py                  Gemini 분석
  main.py                전체 실행 순서
docs/index.html          대시보드 웹페이지
docs/data/               매일 쌓이는 데이터 (자동 생성)
.github/workflows/       매일 자동 실행 설정
tests/                   인터넷 없이 돌려 보는 테스트
```
