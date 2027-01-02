import os
from pathlib import Path
from datetime import date, timedelta
import logging
import json
import re
import hmac
import hashlib
import base64
import time

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from typing import Literal

ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")
app = FastAPI(title="Trip ON")
logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)
TOUR_URL = "https://apis.data.go.kr/B551011/KorService2"

class TourError(Exception):
    pass

def parse_tour(data):
    if not isinstance(data, dict):
        raise TourError("응답 형식 오류")
    response = data.get("response")
    if not isinstance(response, dict):
        raise TourError("응답 형식 오류")
    header = response.get("header", {})
    if not isinstance(header, dict):
        raise TourError("응답 헤더 오류")
    if str(header.get("resultCode")) not in ("0000", "00"):
        raise TourError("TourAPI 응답 오류")
    body = response.get("body")
    if not isinstance(body, dict):
        raise TourError("응답 본문 오류")
    items = body.get("items")
    if items in (None, "", []) or items == {}:
        return []
    if not isinstance(items, dict):
        raise TourError("목록 형식 오류")
    rows = items.get("item", [])
    if isinstance(rows, dict):
        rows = [rows]
    if not isinstance(rows, list) or any(not isinstance(x, dict) for x in rows):
        raise TourError("목록 형식 오류")
    return rows

async def tour_request(operation, **params):
    key = os.getenv("TOUR_API_KEY")
    if not key:
        raise TourError("TOUR_API_KEY 미설정")
    try:
        async with httpx.AsyncClient(timeout=12) as client:
            response = await client.get(
                f"{TOUR_URL}/{operation}",
                params={"serviceKey": key, "MobileOS": "ETC", "MobileApp": "TripON",
                        "_type": "json", "pageNo": 1, **params},
            )
            response.raise_for_status()
            return parse_tour(response.json())
    except (httpx.HTTPError, ValueError):
        raise TourError("TourAPI 통신 또는 응답 형식 오류") from None

# 원문 기분 입력은 외부 LLM에 전송하지 않고 허용된 여행 키워드만 사용한다.
INTERESTS = {
    "휴식": ("지쳐", "지친", "피곤", "쉬고", "휴식", "힐링", "스트레스", "힘들", "일상"),
    "조용한 분위기": ("조용", "한적", "여유", "차분"),
    "자연": ("자연", "풍경", "초록", "푸른", "오름"),
    "바다": ("바다", "해변", "해안", "파도"),
    "숲": ("숲", "나무", "산림"),
    "산책": ("산책", "걷고", "걸으", "걷기"),
    "혼자 여행": ("혼자", "나 홀로"),
    "함께 여행": ("친구", "가족", "연인", "엄마", "부모"),
    "기분 전환": ("기분 전환", "새로운", "답답", "지루"),
    "문화 체험": ("문화", "전시", "박물관", "미술관", "역사"),
    "레포츠": ("레포츠", "운동", "액티비티", "스포츠", "서핑", "등산"),
    "맛집": ("맛집", "음식", "먹고", "맛있는", "카페", "디저트"),
    "쇼핑": ("쇼핑", "백화점", "기념품"),
    "축제": ("축제", "공연", "행사"),
}
# TourAPI 지역코드: 명확한 국내 지명만 자동 인식한다.
AREA_HINTS = {"1":("서울",),"2":("인천",),"3":("대전",),"4":("대구",),
    "5":("광주광역시",),"6":("부산",),"7":("울산",),"8":("세종",),
    "31":("경기", "수원","성남"),"32":("강원","강릉","속초","춘천"),
    "33":("충북","충청북도","청주"),"34":("충남","충청남도","천안"),
    "35":("경북","경상북도","경주","포항"),"36":("경남","경상남도","창원","통영"),
    "37":("전북","전라북도","전북특별자치도","전주"),"38":("전남","전라남도","여수","순천"),
    "39":("제주","서귀포")}
TYPES = {12,14,15,28,38,39}
Tone = Literal["friend", "curator"]

def interests_from(text):
    return [label for label, words in INTERESTS.items() if any(word in text for word in words)]

def infer_area(text):
    matches = [code for code, words in AREA_HINTS.items() if any(word in text for word in words)]
    return matches[0] if len(matches) == 1 else None

def infer_type(tags):
    for label, code in (("축제",15),("맛집",39),("쇼핑",38),("레포츠",28),("문화 체험",14)):
        if label in tags: return code
    return 12 if any(t in tags for t in ("자연","바다","숲","산책","휴식","조용한 분위기")) else 0

class SearchRequest(BaseModel):
    area_code: str | None = Field(default=None, pattern=r"^(all|[0-9]{1,3})$")
    sigungu_code: str | None = Field(default=None, pattern=r"^[0-9]{1,3}$")
    content_type_id: Literal[0, 12, 14, 15, 28, 38, 39] | None = None
    mood_text: str = Field(min_length=1, max_length=300)
    tone: Tone = "friend"

    @field_validator("mood_text")
    @classmethod
    def require_mood(cls, value):
        value = value.strip()
        if not value:
            raise ValueError("기분과 상황을 입력해 주세요.")
        return value

class AnalyzeRequest(BaseModel):
    text: str = Field(default="", max_length=300)

class ReasonsRequest(BaseModel):
    token: str = Field(max_length=24000)
    tone: Tone = "friend"

async def gemini_json(prompt_file, data):
    key = os.getenv("GEMINI_API_KEY")
    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
    if not key:
        raise RuntimeError("GEMINI_API_KEY missing")
    if not re.fullmatch(r"gemini-[a-zA-Z0-9.-]+", model):
        raise RuntimeError("Invalid GEMINI_MODEL")
    prompt = (ROOT_DIR / "prompts" / prompt_file).read_text(encoding="utf-8")
    async with httpx.AsyncClient(timeout=25) as client:
        response = await client.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": key},
            json={"contents":[{"parts":[{"text":prompt + "\n입력 JSON:\n" + json.dumps(data, ensure_ascii=False)}]}],
                  "generationConfig":{"responseMimeType":"application/json",
                    "responseJsonSchema": (
                      {"type":"object","properties":{"content_type_id":{"type":"integer","enum":[0,12,14,15,28,38,39]}},"required":["content_type_id"]}
                      if prompt_file=="analyze.txt" else
                      {"type":"object","properties":{"places":{"type":"array","items":{"type":"object","properties":{"content_id":{"type":"string"},"reason":{"type":"string"}},"required":["content_id","reason"]}}},"required":["places"]}
                    )}},
        )
        if response.status_code >= 400:
            logger.warning("Gemini HTTP %s (model=%s)", response.status_code, model)
            raise RuntimeError("Gemini request failed")
        parts = response.json()["candidates"][0]["content"]["parts"]
        return json.loads("".join(p.get("text","") for p in parts if not p.get("thought")))

async def with_reasons(places, tags, tone):
    safe_places = [{"content_id":p["content_id"],"name":p["name"],"address":p["address"]} for p in places]
    try:
        output = await gemini_json("reason.txt", {"places":safe_places,"interests":tags,"tone":tone})
        valid = {p["content_id"] for p in places}
        reasons = {str(x["content_id"]):x["reason"].strip()[:300] for x in output["places"]
                   if isinstance(x,dict) and str(x.get("content_id")) in valid and isinstance(x.get("reason"),str)}
        return [{**p,"reason":reasons.get(p["content_id"]) or None} for p in places]
    except Exception as exc:
        logger.warning("추천 이유 생성 실패: %s", type(exc).__name__)
        return [{**p,"reason":None} for p in places]

# 검색 결과를 서명해 재생성 때 클라이언트가 임의로 만든 장소를 LLM에 넘기지 않는다.
def sign_token(places, tags):
    secret = os.getenv("TOUR_API_KEY", "").encode()
    body = base64.urlsafe_b64encode(json.dumps({"places":places,"tags":tags,"exp":int(time.time())+3600},ensure_ascii=False).encode()).decode()
    sig = hmac.new(secret, body.encode(), hashlib.sha256).hexdigest()
    return body + "." + sig

def read_token(token):
    body, sig = token.rsplit(".",1)
    secret = os.getenv("TOUR_API_KEY", "").encode()
    if not secret or not hmac.compare_digest(sig,hmac.new(secret,body.encode(),hashlib.sha256).hexdigest()):
        raise ValueError("invalid token")
    data = json.loads(base64.urlsafe_b64decode(body))
    if data["exp"] < time.time(): raise ValueError("expired token")
    return data["places"], data["tags"]

@app.post("/api/analyze")
async def analyze(request: AnalyzeRequest):
    tags = interests_from(request.text)
    kind = infer_type(tags)
    used_ai = False
    if tags:
        try:
            result = await gemini_json("analyze.txt", {"interests":tags})
            proposed = result.get("content_type_id")
            if type(proposed) is int and proposed in TYPES | {0}:
                kind = proposed
                used_ai = True
        except Exception as exc:
            logger.warning("AI 조건 분석 실패: %s", type(exc).__name__)
    return {"area_code":infer_area(request.text),"content_type_id":kind,"tags":tags,"used_ai":used_ai}

@app.get("/api/ping")
@app.get("/ping")
def ping():
    return {"status": "ok"}

@app.get("/api/regions")
async def regions(area_code: str | None = Query(default=None, pattern=r"^[0-9]{1,3}$")):
    try:
        params = {"numOfRows": 100}
        if area_code:
            params["areaCode"] = area_code
        rows = await tour_request("areaCode2", **params)
        return {"status": "ok", "regions": [
            {"code": str(r["code"]), "name": str(r["name"])}
            for r in rows if r.get("code") is not None and r.get("name")
        ]}
    except TourError as error:
        logger.warning("지역 조회 실패: %s", error)
        raise HTTPException(502, "지역 정보를 불러오지 못했습니다.") from None

@app.post("/api/places")
async def places(request: SearchRequest):
    tags = interests_from(request.mood_text)
    area = infer_area(request.mood_text) if request.area_code is None else request.area_code
    if area == "all": area = None
    kind = request.content_type_id if request.content_type_id is not None else infer_type(tags)
    params = {"numOfRows": 30 if kind == 0 else 5}
    if area: params["areaCode"] = area
    if area and request.sigungu_code: params["sigunguCode"] = request.sigungu_code
    operation = "areaBasedList2"
    if kind == 15:
        operation = "searchFestival2"
        params["eventStartDate"] = date.today().strftime("%Y%m%d")
        params["eventEndDate"] = (date.today() + timedelta(days=90)).strftime("%Y%m%d")
    elif kind:
        params["contentTypeId"] = kind
    try:
        # 자연 키워드가 뚜렷하면 실제 TourAPI 키워드 검색을 먼저 수행한다.
        keyword = next((k for t,k in (("바다","해변"),("숲","숲"),("산책","산책")) if t in tags),None)
        rows = []
        if keyword and kind == 12:
            try:
                rows = await tour_request("searchKeyword2", **params, keyword=keyword)
            except TourError:
                logger.warning("키워드 검색 실패, 일반 지역 검색으로 전환")
        if not rows:
            rows = await tour_request(operation, **params)
        result = []
        seen = set()
        for row in rows:
            if not row.get("contentid") or not row.get("title"): continue
            if kind == 0 and str(row.get("contenttypeid")) not in {str(x) for x in TYPES}: continue
            cid = str(row["contentid"])
            if cid in seen: continue
            seen.add(cid)
            result.append({
                "content_id": cid, "name": row["title"],
                "address": " ".join(str(row.get(k) or "").strip() for k in ("addr1", "addr2")).strip(),
                "image_url": row.get("firstimage") or row.get("firstimage2") or None,
                "reason": None,
            })
            if len(result) == 5: break
        if not result:
            return {"status":"empty","places":[]}
        token = sign_token(result, tags)
        final = await with_reasons(result, tags, request.tone)
        return {"status":"ok","places":final,"token":token,"model":os.getenv("GEMINI_MODEL","gemini-3.5-flash-lite"),
                "notice": "일부 추천 이유를 불러오지 못했습니다." if any(not p["reason"] for p in final) else None}
    except TourError as error:
        logger.warning("장소 조회 실패: %s", error)
        return {"status":"error","places":[],"message":"장소 정보를 불러오지 못했습니다. 잠시 뒤 다시 시도해 주세요."}

@app.post("/api/reasons")
async def reasons(request: ReasonsRequest):
    try:
        original, tags = read_token(request.token)
    except Exception:
        raise HTTPException(400,"기존 추천이 만료되었습니다. 다시 검색해 주세요.") from None
    result = await with_reasons(original,tags,request.tone)
    return {"status":"ok","places":result,"notice":"일부 추천 이유를 불러오지 못했습니다." if any(not p["reason"] for p in result) else None}

@app.get("/")
def home():
    return FileResponse(ROOT_DIR / "index.html")

app.mount("/css", StaticFiles(directory=ROOT_DIR / "css"), name="css")
app.mount("/js", StaticFiles(directory=ROOT_DIR / "js"), name="js")
