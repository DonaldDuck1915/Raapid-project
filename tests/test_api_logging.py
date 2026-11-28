from fastapi.testclient import TestClient

from raapid.api import create_app
from raapid.llm.mock_client import ScriptedMockLLM
from raapid.logging_utils import redact

from conftest import DIABETES_Q, content_response, output_json, tool_call_response


def test_api_query_and_health(make_pipeline):
    llm = ScriptedMockLLM([tool_call_response({"query": "type 2 diabetes with diabetic polyneuropathy"}),
                           content_response(output_json())])
    client = TestClient(create_app(make_pipeline(llm)))
    r = client.post("/query", json={"question": DIABETES_Q, "prompt_version": "v2"})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "needs_review" and body["suggested_codes"][0]["icd10"] == "E11.42"
    h = client.get("/health").json()
    assert h["status"] == "ok" and h["pipeline_loaded"] and h["chunks_indexed"] > 0


def test_api_rejects_bad_input(make_pipeline):
    client = TestClient(create_app(make_pipeline(ScriptedMockLLM([]))))
    assert client.post("/query", json={"question": ""}).status_code == 422
    assert client.post("/query", json={"question": "x", "prompt_version": "v7"}).status_code == 422


def test_redaction():
    text = "SSN 123-45-6789, MRN: 99812345, phone (555) 123-4567, mail a.b@example.com, DOB 01/02/1960"
    out = redact(text)
    for secret in ["123-45-6789", "99812345", "123-4567", "a.b@example.com", "01/02/1960"]:
        assert secret not in out
