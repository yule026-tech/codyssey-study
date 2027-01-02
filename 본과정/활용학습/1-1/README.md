# 트립온 (Trip ON)

**기분을 스위치 ON, 여행은 트립온**

일상에 지치거나 기분 전환이 필요한 사람이 현재 기분과 상황을 자연어로 입력하면 국내 여행지와 추천 이유를 확인할 수 있는 웹 서비스입니다. 지역과 장소 유형을 직접 지정하거나 자동 추천을 이용할 수 있습니다.

## 배포 주소

- 웹사이트: https://trip-on-orcin.vercel.app
- 서버 연결 확인: https://trip-on-orcin.vercel.app/api/ping
- GitHub: https://github.com/yule026-tech/codyssey-study
- 프로젝트 경로: `본과정/활용학습/1-1`

## 사용 방법

1. 현재 기분이나 원하는 여행을 입력합니다. (예: 반복되는 일상에 지쳐서 바다를 보며 쉬고 싶어요.)
2. 원하는 경우 음성 입력 버튼을 사용하거나 AI 여행 조건 추천 버튼을 누릅니다.
3. 여행 지역과 세부 지역, 장소 유형을 선택합니다. 선택하지 않고 전국 또는 자동 추천으로 검색할 수도 있습니다.
4. 추천 이유의 말투를 다정한 친구 또는 여행 큐레이터 중 선택하고 여행지 찾기 버튼을 누릅니다.
5. 최대 5개의 여행지와 주소, 사진(제공되는 경우), AI 추천 이유를 확인합니다.
6. 결과 아래에서 말투를 변경하고 추천 이유를 다시 만들면 기존 장소 목록을 유지한 상태에서 추천 이유를 바꿀 수 있습니다.

## 사용 기술

| 구분 | 기술 |
| --- | --- |
| 화면 | HTML, CSS, JavaScript |
| 서버 | Python, FastAPI, Uvicorn |
| 관광 데이터 | 한국관광공사 TourAPI |
| LLM | Google Gemini API (`gemini-3.5-flash-lite`) |
| 음성 입력 | 브라우저 Web Speech API |
| 개발 도구 | Kiro, Cursor, ChatGPT |
| 버전 관리 및 배포 | Git, GitHub, Vercel |

## 서비스 구조

브라우저 → FastAPI 서버의 /api/ 경로 → 한국관광공사 TourAPI 및 Gemini API → 브라우저

- 장소명, 주소, 사진은 관광 데이터 API에서 가져옵니다.
- 추천 이유는 전체 장소 목록(최대 5개)을 한 번의 Gemini 요청으로 전달하여 JSON 형태로 받습니다.
- 추천 이유의 말투와 지시 사항은 `prompts/reason.txt`에서 관리합니다.
- 여행 조건 자동 제안의 프롬프트는 `prompts/analyze.txt`에서 관리합니다.
- 외부 API는 서버에서 호출하며 API 키는 환경변수로 관리합니다.
- 관광 데이터 호출 실패, 결과 없음, 검색 중 상태를 안내합니다. 추천 이유 생성만 실패한 경우에는 장소 목록을 유지합니다.

## 환경변수

| 이름 | 용도 |
| --- | --- |
| `TOUR_API_KEY` | 한국관광공사 TourAPI 인증키 |
| `GEMINI_API_KEY` | Google Gemini API 인증키 |
| `GEMINI_MODEL` | 사용 모델 이름 (기본값: `gemini-3.5-flash-lite`) |

인증키 실제 값은 저장소에 포함하지 않습니다. 로컬에서는 git에서 제외한 `.env` 파일을 사용하고 배포 시 Vercel 환경변수에 등록합니다.

## 로컬 실행 (Windows PowerShell)

프로젝트 폴더(`1-1`)에서 실행합니다. 위 환경변수를 로컬 `.env`에 설정해야 실제 API를 이용할 수 있습니다.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn api.index:app --reload --port 8001
```

브라우저에서 http://127.0.0.1:8001 에 접속합니다.

## 주요 파일

- `index.html`: 서비스 화면
- `css/style.css`, `css/search-v4.css`: 화면 디자인
- `js/app-v4.js`: 검색, 결과 표시, 음성 입력, 말투 변경
- `api/index.py`: API 요청 처리 및 외부 API 연동
- `prompts/reason.txt`, `prompts/analyze.txt`: Gemini 프롬프트
- `tests/test_trip_on.py`: 테스트 코드
- `requirements.txt`: Python 라이브러리 목록
- `기획서.md`: 서비스 기획서
- `제작검증기록.md`: 제작 및 검증 과정 기록

## 참고 사항

- 관광 정보와 사진 출처: 한국관광공사 TourAPI. 일부 장소는 사진이 제공되지 않을 수 있습니다.
- 음성 입력은 지원 브라우저와 마이크 권한이 필요합니다.
- AI 추천 이유는 참고용이며 실제 혼잡도, 운영시간 및 시설 정보는 별도로 확인해야 합니다.
- 이름, 연락처 등 개인정보는 입력하지 않도록 안내하고, LLM에는 일반 여행 관심 키워드와 장소 목록을 전달합니다.
