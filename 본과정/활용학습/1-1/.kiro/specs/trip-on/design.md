# Design Document

## Overview

트립온은 단일 웹 주소에서 동작하는 여행지 추천 서비스이다. 브라우저의 정적 화면(HTML/CSS/JavaScript)과 FastAPI 백엔드가 같은 도메인에 노출되고, 백엔드만이 한국관광공사 TourAPI 4.0과 Google Gemini API를 호출한다. 추천 흐름은 두 단계로 나뉜다. 첫째, 지역 조건(시/도)과 세부 지역 조건(시/군/구, 선택)과 장소 유형 조건(6종)으로 TourAPI에서 실제 장소를 최대 5개 조회한다. 둘째, 조회된 장소 목록 전체를 한 번의 Gemini 호출에 넘겨 장소 식별값별 추천 이유 한 문장을 생성하여 화면에 병합해 표시한다.

## Key Decisions

1. **배포 구조는 Vercel 무설정 구성을 따른다.** 프로젝트 루트의 정적 파일(index.html, css/, js/)은 자동으로 웹 루트에서 서빙되고, `api/` 폴더의 Python 함수는 `/api/*` 경로로 노출된다. FastAPI 앱을 `api/index.py`에 ASGI 진입점으로 두고 별도의 `vercel.json` 라우팅 규칙 없이 시작한다. 필요 시 진입점이 `/api/ping`과 그 외 `/api` 라우트를 함께 노출한다.
2. **외부 API 호출 계층을 서버로 완전히 격리한다.** 프론트엔드는 `fetch('/api/...')`만 사용하며 TourAPI·Gemini 도메인을 소스에 등장시키지 않는다.
3. **LLM 모델은 환경변수로 지정한다.** 기본값 `gemini-3.6-flash`(GA 상태의 속도·비용 효율형 Flash 모델)이며 `GEMINI_MODEL`로 교체 가능하다. SDK는 `google-genai` Python SDK를 쓰고 구조화 출력(response_schema)으로 JSON 응답을 강제한다.
4. **프롬프트는 파일로 관리한다.** `prompts/reason.txt`(추천 이유 생성)와 `prompts/analyze.txt`(추가 기능의 조건 제안)를 서버가 읽어 사용한다. 개인정보 취급 금지, 확인 불가능한 사실 단정 금지, 존재하지 않는 장소 생성 금지 문구를 두 파일 모두에 명시한다.
5. **말투 재생성은 별도 엔드포인트로 분리한다.** 검색 시 한 번 생성된 이유는 프론트엔드 상태에 보관하고, 재생성 버튼 클릭 시에만 `/api/reasons`가 기존 장소 목록으로 이유를 다시 만든다. 장소 목록은 재호출하지 않는다.
6. **필수 기능 완료 전 추가 기능을 구현하지 않는다.** 자연어 조건 제안(`/api/analyze`)과 음성 입력(js/voice.js)은 필수 단계 검증이 끝난 뒤 별도 파일로 추가한다.
7. **축소 정책.** 로그인, 회원가입, 광고, 결제, 숙소 예약, 여행 일정 자동 생성, 사용자 입력 저장은 계획에 포함하지 않는다.

## Architecture

```mermaid
flowchart TD
  U[사용자 브라우저] --> FE[프론트엔드: index.html + css/style.css + js/app.js]
  FE -->|GET /api/ping| SRV[FastAPI 서버: api/index.py]
  FE -->|POST /api/places 조건 검색| SRV
  FE -->|POST /api/reasons 말투 재생성| SRV
  FE -.->|POST /api/analyze 자연어 조건 제안(추가)| SRV
  SRV -->|지역/장소유형/키| TOUR[한국관광공사 TourAPI 4.0]
  SRV -->|프롬프트 파일 + 장소 목록 + 말투| LLM[Google Gemini API gemini-3.6-flash]
  SRV --> PF[프롬프트 파일: prompts/reason.txt, prompts/analyze.txt]
  SRV --> ENV[환경변수: TOUR_API_KEY, GEMINI_API_KEY, GEMINI_MODEL]
  FE -.->|Web Speech API(추가 기능)| U
```

## Components and Interfaces

### 저장소 구조

```
/
├─ index.html            기본 화면 및 검색 화면 (필수)
├─ css/style.css         초록·아이보리 힐링 테마, 반응형 (필수)
├─ js/app.js             검색 흐름 상태 관리 (필수)
├─ js/voice.js           음성 입력 (추가 기능 단계에서만 추가)
├─ api/
│  ├─ index.py           FastAPI 진입점, 라우트 등록
│  ├─ models.py          Pydantic 요청/응답 모델
│  ├─ tour_api.py        TourAPI 클라이언트, 파서, 조건 매핑
│  ├─ llm.py             Gemini 클라이언트, 이유 병합, 조건 제안(추가)
│  └─ prompts.py          프롬프트 파일 로더
├─ prompts/
│  ├─ reason.txt         추천 이유 생성 지시문
│  └─ analyze.txt        조건 제안 지시문 (추가 기능 단계에서 추가)
├─ tests/
│  ├─ test_parsers.py    TourAPI 파서 속성/예시 테스트
│  ├─ test_merge.py      LLM 결과 병합 속성 테스트
│  └─ test_api.py        엔드포인트 통합 테스트
├─ requirements.txt      fastapi, uvicorn, httpx, google-genai 등
├─ .env.example          키 이름만 나열한 예시 파일
├─ .gitignore            .env, __pycache__, node_modules 등
├─ 기획서.md, README.md, 제작검증기록.md
```

### API 엔드포인트

모든 엔드포인트는 `/api/` 접두어를 가지며 JSON을 주고받는다.

| 메서드·경로 | 목적 | 요청 주요 필드 | 응답 주요 필드 |
| --- | --- | --- | --- |
| GET /api/ping | 헬스체크 | 없음 | `{"status":"ok"}` |
| POST /api/places | 조건 기반 장소 검색 + 추천 이유 생성 | `areaCode`(필수), `sigunguCode`(선택), `contentTypeId`(필수), `moodText`(선택), `tone` | `status`, `places[]` |
| POST /api/reasons | 기존 장소 목록으로 추천 이유 재생성 | `places[]`, `moodText`, `tone` | `status`, `places[]` |
| POST /api/analyze | 자연어 조건 제안 (추가 기능) | `text` | `areaCode`, `areaConfident`, `contentTypeId`, `contentTypeConfident` |

프론트엔드의 상태 머신은 대기 → 로딩 → (결과 있음 | 0건 | 오류)의 네 상태로 구성하고, 응답의 `status`(`ok` | `empty` | `error`)로 전환한다.

### 서버 내부 인터페이스

- `tour_api.build_query(area_code, sigungu_code, content_type_id) -> dict`: TourAPI 요청 파라미터를 구성하는 순수 함수.
- `tour_api.parse_response(raw_dict) -> ParsedPlaces`: 응답 본문을 그대로 받아 (정상 목록 | 0건 | 오류)를 판정하는 순수 파서. HTTP 200이라도 본문 내부의 결과 코드·빈 항목을 검사한다.
- `tour_api.search_places(...) -> list[Place]`: 파서 결과를 `Place` 모델로 변환하고 최대 5개로 자른다.
- `llm.generate_reasons(places, mood_text, tone) -> dict[str, str]`: 장소 식별값을 키로 추천 이유를 반환. 내부에서 프롬프트 파일을 읽는다.
- `llm.merge_reasons(places, reasons_map) -> list[RecommendedPlace]`: 이유를 장소 목록에 병합하는 순수 함수. 알 수 없는 식별값은 무시한다.
- `prompts.load(name) -> str`: `prompts/` 폴더의 파일을 읽어 문자열로 반환.

## Data Models

서버 Pydantic 모델(`api/models.py`):

- `Place`: `content_id: str`, `name: str`, `address: str`, `image_url: str | None`. 이름·주소·이미지는 TourAPI 응답의 원본 값이다.
- `RecommendedPlace`: `Place` 필드 전부와 `reason: str | None`. `reason`은 Gemini가 생성한 한 문장이며 LLM 실패 시 `None`을 유지한다.
- `SearchRequest`: `area_code: str`, `sigungu_code: str | None = None`, `content_type_id: int`, `mood_text: str | None = None`, `tone: Literal["friend", "curator"] = "friend"`.
- `PlacesResponse`: `status: Literal["ok", "empty", "error"]`, `places: list[RecommendedPlace]`, `message: str | None`. LLM 실패는 `status=ok`와 함께 `reason=None` 목록으로 표현해 장소 목록을 유지한다.
- `AnalyzeRequest`(추가): `text: str`.
- `AnalyzeResponse`(추가): `area_code: str | None`, `area_confident: bool`, `content_type_id: int | None`, `content_type_confident: bool`. `*_confident`가 거짓이면 프론트엔드가 해당 조건을 사용자 선택 상태로 둔다.

Gemini 이유 생성 응답 스키마(구조화 출력으로 강제):

```json
{"places": [{"contentId": "장소 식별값", "reason": "추천 이유 한 문장"}]}
```

조건 코드 체계는 TourAPI 값을 그대로 쓴다. 지역 조건 `areaCode` 1~17(시/도), 세부 지역 조건 `sigunguCode`(해당 시/도의 시/군/구 코드), 장소 유형 `contentTypeId`는 관광지 12, 문화시설 14, 축제 15, 레포츠 28, 쇼핑 38, 음식점 39이다. 축제 유형은 요청 시 이벤트 조회 엔드포인트를 사용하고 다른 유형은 지역기반 목록 엔드포인트를 사용한다.

프론트엔드는 이 코드 표를 `js/app.js`의 상수로 보관하고, 표시 라벨(예: 12 → "관광지")과 함께 드롭다운을 구성한다. 세부 지역 선택 목록은 지역 조건 선택 시 TourAPI 지역 코드 조회 결과를 `/api/places` 응답과 별개의 서버 캐시에서 받아 채운다.

## Error Handling

- **TourAPI 호출 실패**: `httpx` 타임아웃(10초)·네트워크 오류·HTTP 오류 상태는 모두 서버가 `/api/places`에 `status=error`로 변환한다. 프론트엔드는 오류 안내와 재시도 안내를 표시한다(요구사항 6.3).
- **TourAPI 응답 내부 오류**: HTTP 200이어도 파서가 결과 코드·헤더·항목 배열을 검사해 오류를 검출한다(요구사항 5.4). 검출 결과는 항목이 비어 있으면 오류가 아닌 0건으로 정규화한다(요구사항 5.5).
- **Gemini 실패**: 예외·타임아웃·스키마 위반 응답은 이유 생성을 건너뛰고 장소 목록을 그대로 반환한다(요구사항 7.4). 병합 단계에서 장소 식별값이 일치하지 않는 이유 항목은 버린다(요구사항 7.5).
- **프롬프트 파일 부재**: 서버 기동 시 로드에 실패하면 앱 시작 단계에서 오류를 로그로 남긴다. 기능은 장소 검색까지 동작하도록 이유 생성만 건너뛴다.
- **환경변수 부재**: TourAPI 키가 없으면 검색 요청이 `status=error`로 응답하고, Gemini 키가 없으면 이유 없이 장소 목록만 반환한다. 프론트엔드는 각 안내를 구분해 표시한다.
- **프론트엔드 폴백**: 사진이 없는 장소는 대체 요소를 표시하고 목록 렌더링을 중단하지 않는다(요구사항 5.3). 음성 인식은 미지원·실패 시 안내만 표시하고 텍스트 입력 흐름을 유지한다(요구사항 16.2).

## Testing Strategy

- **속성 기반 단위 테스트(Hypothesis)**: 순수 함수인 TourAPI 파서, 조건 매핑, 이유 병합 로직을 검증한다. 아래 올바름 속성 절의 속성과 일대일로 대응시키고 각 테스트에 200회 이상의 임의 입력 반복을 지정한다.
- **통합 테스트(FastAPI TestClient + httpx mock)**: `/api/ping`, `/api/places`(정상·0건·TourAPI 오류·Gemini 실패 네 가지), `/api/reasons`, 그리고 추가 기능의 `/api/analyze`를 검증한다. 외부 네트워크 호출은 mock으로 대체해 실제 키 없이 동작한다.
- **예시·경계 시나리오 테스트**: 파서·병합의 대표 케이스(내부 오류 본문, 빈 목록, 이미지 URL 부재, 알 수 없는 식별값 포함 응답)를 고정 입력으로 남긴다.
- **수동 검증 체크리스트**: 브라우저에서 기본 화면, 반응형 폭 변경, 로딩/0건/오류 안내, 말투 전환·재생성, 개인정보 안내 문구, 출처 표시("출처: 한국관광공사 TourAPI")를 확인한다. 로컬 확인 후 push, Vercel 배포 주소에서 재확인한다. 음성 입력은 배포 주소(HTTPS)와 로컬 두 환경에서 각각 확인한다.
- **배포·저장소 검증**: push 후 자동 배포 결과 확인, `.env` 미포함 확인, revert 후 동작 유지 확인을 수동 절차로 tasks에 명시한다.

## Correctness Properties

속성 테스트는 Hypothesis를 사용하고 각 테스트에 `@settings(max_examples=200)`을 지정한다. 임의 입력 생성기는 실제 TourAPI·Gemini 응답 형태의 경계(빈 배열, 오류 본문, 과잉 항목, 중복 식별값)를 포함하도록 설계한다.

### Property 1: TourAPI 응답 파서의 상태 결정 불변식

임의의 TourAPI 응답 본문에 대해, 파서는 항상 정확히 하나의 결과(장소 목록, 0건, 오류)를 결정한다. 항목이 하나라도 존재하는 유효 본문은 오류나 0건으로 판정되지 않고, 오류 코드를 포함하는 본문은 정상 목록으로 판정되지 않으며, 비어 있는 정상 본문은 0건으로 판정된다. 또한 파서가 정상 판정한 본문에서 추출한 각 장소는 원본 항목의 식별값·이름·주소·이미지 URL을 그대로 보존한다.

**Validates: Requirements 5.4, 5.5**

### Property 2: 검색 조건의 TourAPI 파라미터 매핑 참조 모델

임의의 (지역 코드, 세부 지역 코드의 유무, 장소 유형 코드) 조합에 대해, 조건 매핑 함수가 만드는 TourAPI 요청 파라미터 집합은 참조 모델과 항상 일치한다. 세부 지역 코드가 없으면 파라미터에서 해당 키가 빠지고, 있으면 포함된다. 장소 유형이 축제이면 이벤트 조회 엔드포인트가, 그 외 유형이면 지역기반 목록 엔드포인트가 선택되며, 결과 목록은 항상 최대 5개 길이로 잘린다.

**Validates: Requirements 4.4, 5.1**

### Property 3: 추천 이유 병합의 보존 불변식

임의의 장소 목록과 임의의 (식별값 → 이유) 매핑에 대해, 병합 함수의 출력 장소 수·순서·이름·주소·이미지 URL은 입력 장소 목록과 항상 같다. 매핑에 장소 식별값과 일치하는 항목이 있으면 해당 장소의 이유만 채워지고, 매핑에 존재하지 않는 식별값이나 매핑되지 않은 장소는 이유를 `None`으로 유지한다. 매핑이 비어 있으면 모든 장소가 이유 없이 보존된다.

**Validates: Requirements 7.3, 7.4, 7.5**

## UI and User Flow

기본 화면은 히어로 영역(서비스명, 슬로건, 여행 사진 한 장)과 검색 영역으로 구성한다. 검색 영역은 (1) 기분·상황 자연어 입력(추가 기능 단계에서 노출), (2) 지역 조건 드롭다운, (3) 세부 지역 조건 드롭다운(선택, 기본값 "전체"), (4) 장소 유형 선택 요소 6종, (5) 말투 선택 2종, (6) 검색 버튼 순으로 배치한다. 결과 영역은 장소 카드 가로 목록(모바일에서 세로 스택)으로 사진·이름·주소·추천 이유를 담고, 하단에 재생성 버튼과 출처 표시를 둔다. 색상은 초록(주색)·아이보리(배경) 조합으로 CSS 변수로 정의하고 사진과 여백을 활용한 카드형 레이아웃을 적용한다.

필수 단계의 사용 흐름은 조건 직접 선택 → 검색 → 로딩 안내 → 결과(장소 + 이유) 표시 → 말투 변경 후 재생성 버튼 → 이유만 갱신이다. 추가 기능 단계에서는 자연어 입력 → AI 제안 조건 표시(미확정 항목은 빈 선택 상태로 노출) → 조건 수정 → 검색 흐름이 앞에 추가되고, 마이크 버튼은 자연어 입력창 옆에만 배치한다.

## Requirements Traceability

| 요구사항 | 설계 반영 위치 |
| --- | --- |
| 1(기본 화면·반응형), 17.1(출처 표시) | UI 및 사용 흐름 설계, 저장소 구조(css/style.css) |
| 2(/api/ping, /api 전용 호출) | API 엔드포인트 표, 아키텍처 다이어그램 |
| 3(Git·Vercel 배포) | 핵심 결정 1(무설정 배포), 테스트 전략의 배포 검증 |
| 4(조건 제공, 시/도 필수·시군구 선택) | 데이터 모델(SearchRequest), 서버 내부 인터페이스(build_query), 속성 2 |
| 5(장소 검색·표시, 내부 오류·0건 처리) | tour_api 파서/검색 인터페이스, 오류 처리, 속성 1·2, Place 모델 |
| 6(로딩·0건·오류 안내) | PlacesResponse 상태 필드, 프론트엔드 상태 머신 |
| 7(LLM 추천 이유 생성) | llm 인터페이스, Gemini 응답 스키마, 프롬프트 파일 관리, 오류 처리, 속성 3 |
| 8(말투 선택·재생성) | /api/reasons 엔드포인트, tone 필드, UI 흐름의 재생성 버튼 |
| 9(프롬프트 관리·개선) | 핵심 결정 4, prompts 로더, 수동 검증 절차 |
| 10(환경변수·비공개) | 아키텍처의 환경변수 노드, .env.example, 오류 처리의 환경변수 부재 |
| 11~13(기획서·README·제작검증기록) | 저장소 구조 루트 문서 파일 |
| 14(Git 커밋·revert) | 테스트 전략의 배포·저장소 검증 절차 |
| 15(자연어 조건 제안) | /api/analyze 엔드포인트, AnalyzeResponse 신뢰도 필드, 프롬프트 analyze.txt |
| 16(음성 입력) | js/voice.js, UI 흐름의 마이크 버튼 배치, 오류 처리의 폴백 |
| 17.2(단정 금지), 17.3(제외 기능) | 프롬프트 금지 문구, 핵심 결정 7 |
