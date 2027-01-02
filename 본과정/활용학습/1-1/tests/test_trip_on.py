import os
import unittest
from unittest.mock import patch
from fastapi.testclient import TestClient
from api.index import app, TourError, parse_tour

client = TestClient(app)
ROW = {"contentid":"101","title":"테스트용 장소","addr1":"테스트 주소","contenttypeid":"12"}

class TripTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, {"TOUR_API_KEY":"mock-test-only"})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_mood_is_required(self):
        self.assertEqual(client.post("/api/places",json={}).status_code,422)
        self.assertEqual(client.post("/api/places",json={"mood_text":"  "}).status_code,422)

    def test_ping(self):
        self.assertEqual(client.get("/api/ping").json(), {"status":"ok"})

    def test_tour_body(self):
        self.assertEqual(parse_tour({"response":{"header":{"resultCode":"0000"},"body":{"items":""}}}), [])
        with self.assertRaises(TourError):
            parse_tour({"response":{"header":{"resultCode":"30"},"body":{"items":""}}})

    def test_search_and_regenerate(self):
        calls = []
        async def tour(operation, **params):
            calls.append((operation,params))
            return [{**ROW,"contentid":str(n)} for n in range(7)]
        async def gemini(file, data):
            self.assertNotIn("010-1234-5678", str(data))
            return {"places":[{"content_id":p["content_id"],"reason":data["tone"]+" 추천"} for p in data["places"]]}
        with patch("api.index.tour_request",tour), patch("api.index.gemini_json",gemini):
            data = client.post("/api/places",json={"mood_text":"010-1234-5678 제주 바다에서 쉬고 싶어"}).json()
            self.assertEqual(data["status"],"ok")
            self.assertEqual(len(data["places"]),5)
            self.assertEqual(calls[0][1]["areaCode"],"39")
            self.assertEqual(calls[0][0],"searchKeyword2")
            fresh = client.post("/api/reasons",json={"token":data["token"],"tone":"curator"}).json()
            self.assertEqual(fresh["places"][0]["reason"],"curator 추천")
            self.assertEqual([p["name"] for p in data["places"]],[p["name"] for p in fresh["places"]])
            self.assertEqual(len(calls),1)
            self.assertEqual(client.post("/api/reasons",json={"token":data["token"]+"x"}).status_code,400)

    def test_no_conditions_and_llm_failure(self):
        async def tour(operation, **params):
            self.assertNotIn("areaCode",params)
            self.assertNotIn("contentTypeId",params)
            return [ROW]
        async def fail(*args):
            raise RuntimeError()
        with patch("api.index.tour_request",tour), patch("api.index.gemini_json",fail):
            data=client.post("/api/places",json={"mood_text":"기분 전환"}).json()
            self.assertEqual(data["status"],"ok")
            self.assertIsNone(data["places"][0]["reason"])

    def test_empty_and_failure(self):
        async def empty(*a,**kw): return []
        async def fail(*a,**kw): raise TourError("mock")
        with patch("api.index.tour_request",empty):
            self.assertEqual(client.post("/api/places",json={"mood_text":"기분 전환"}).json()["status"],"empty")
        with patch("api.index.tour_request",fail):
            self.assertEqual(client.post("/api/places",json={"mood_text":"기분 전환"}).json()["status"],"error")

    def test_analyze(self):
        async def gemini(file, data):
            self.assertEqual(file,"analyze.txt")
            return {"content_type_id":12}
        with patch("api.index.gemini_json",gemini):
            data=client.post("/api/analyze",json={"text":"제주 바다를 보며 쉬고 싶어"}).json()
            self.assertEqual(data["area_code"],"39")
            self.assertTrue(data["used_ai"])
            self.assertEqual(data["content_type_id"],12)

if __name__ == "__main__":
    unittest.main()
