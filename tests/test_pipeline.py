"""End-to-end pipeline tests with a scripted LLM: happy path and each failure mode."""

import json

import httpx
import openai
import pytest

from raapid.config import ConfigError
from raapid.llm.base import LLMError
from raapid.llm.mock_client import RuleBasedMockLLM, ScriptedMockLLM
from raapid.llm.nvidia_client import NvidiaClient
from raapid.llm.openai_compat import OpenAICompatibleClient

from conftest import DIABETES_Q, content_response, output_json, test_settings, tool_call_response

TOOL_ARGS = {"query": "type 2 diabetes with diabetic polyneuropathy"}


def test_happy_path_with_real_tool_call(make_pipeline):
    llm = ScriptedMockLLM([tool_call_response(TOOL_ARGS), content_response(output_json())])
    res = make_pipeline(llm).answer(DIABETES_Q)
    assert res.status == "needs_review"
    assert [c.icd10 for c in res.suggested_codes] == ["E11.42"]
    assert res.requires_human_review
    assert res.meta.tool_calls[0]["codes"][0] == "E11.42"
    # the tool result was sent back to the model as a tool message
    second_call_msgs = llm.calls[1]["messages"]
    assert second_call_msgs[-1]["role"] == "tool" and '"E11.42"' in second_call_msgs[-1]["content"]
    assert res.meta.usage.llm_calls == 2 and res.meta.usage.prompt_tokens == 1900
    assert res.prompt_version == "v2"


def test_audit_log_written_without_document_text(make_pipeline, tmp_path):
    llm = ScriptedMockLLM([tool_call_response(TOOL_ARGS), content_response(output_json())])
    p = make_pipeline(llm)
    p.answer(DIABETES_Q + " Call me at 555-123-4567.")
    line = json.loads((tmp_path / "audit.jsonl").read_text(encoding="utf-8").strip().splitlines()[-1])
    assert line["status"] == "needs_review" and line["prompt_version"] == "v2"
    assert "[REDACTED-PHONE]" in line["question"]
    assert "monofilament" not in json.dumps(line)  # chunk text is never logged
    assert {"retrieval", "llm", "tool", "verify", "total"} <= set(line["latency_ms"])


def test_relevance_gate_refuses_without_calling_llm(make_pipeline):
    llm = ScriptedMockLLM([])  # would raise if called
    res = make_pipeline(llm, relevance_threshold=0.99).answer("What is the capital of France?")
    assert res.status == "refused" and llm.calls == []
    assert res.missing_information and res.confidence.label == "low"


def test_empty_question_refused(make_pipeline):
    llm = ScriptedMockLLM([])
    res = make_pipeline(llm).answer("   ")
    assert res.status == "refused" and llm.calls == []


def test_malformed_json_repaired(make_pipeline):
    llm = ScriptedMockLLM([
        tool_call_response(TOOL_ARGS),
        content_response("Sure! Here is the answer: {\"answer\": \"truncated"),
        content_response(output_json()),
    ])
    res = make_pipeline(llm).answer(DIABETES_Q)
    assert res.meta.repair_attempts == 1
    assert res.status == "needs_review" and res.suggested_codes
    repair_call = llm.calls[2]
    assert repair_call["tools"] is None and "Validation error" in repair_call["messages"][1]["content"]


def test_empty_answer_is_regenerated_with_full_context(make_pipeline):
    # Reasoning models can spend the token budget thinking and return no content at all.
    llm = ScriptedMockLLM([tool_call_response(TOOL_ARGS), content_response(""), content_response(output_json())])
    res = make_pipeline(llm).answer(DIABETES_Q)
    assert res.meta.repair_attempts == 1 and res.meta.repair_mode == "regenerate"
    regen = llm.calls[2]
    assert regen["tools"] is None and regen["json_mode"] is True
    assert any(m["role"] == "tool" for m in regen["messages"])  # the context and tool results are kept
    assert res.status == "needs_review" and res.suggested_codes


def test_unexpected_field_triggers_repair(make_pipeline):
    bad = json.loads(output_json())
    bad["notes"] = "extra"
    llm = ScriptedMockLLM([tool_call_response(TOOL_ARGS), content_response(json.dumps(bad)), content_response(output_json())])
    res = make_pipeline(llm).answer(DIABETES_Q)
    assert res.meta.repair_attempts == 1 and res.status == "needs_review"


def test_truncated_response_triggers_repair(make_pipeline):
    llm = ScriptedMockLLM([
        tool_call_response(TOOL_ARGS),
        content_response(output_json(), finish_reason="length"),
        content_response(output_json()),
    ])
    assert make_pipeline(llm).answer(DIABETES_Q).meta.repair_attempts == 1


def test_repair_failure_returns_structured_error(make_pipeline):
    llm = ScriptedMockLLM([tool_call_response(TOOL_ARGS), content_response("not json"), content_response("still not json")])
    res = make_pipeline(llm).answer(DIABETES_Q)
    assert res.status == "error" and res.suggested_codes == []
    assert res.meta.error.startswith("invalid_output_after_repair")


def test_llm_outage_returns_error(make_pipeline):
    llm = ScriptedMockLLM([LLMError("APIConnectionError: connection refused")])
    res = make_pipeline(llm).answer(DIABETES_Q)
    assert res.status == "error" and "llm_failure" in res.meta.error


def test_tool_timeout_downgrades_answer(make_pipeline):
    llm = ScriptedMockLLM([tool_call_response(TOOL_ARGS), content_response(output_json())])
    res = make_pipeline(llm, tool_fault="timeout").answer(DIABETES_Q)
    assert res.meta.tool_calls[0]["error"]["type"] == "timeout"
    assert res.suggested_codes == []  # code could not be verified by the tool
    assert res.status == "needs_review"
    assert any("timeout" in e for e in res.verification.tool_errors)


def test_tool_exception_downgrades_answer(make_pipeline):
    llm = ScriptedMockLLM([tool_call_response(TOOL_ARGS), content_response(output_json())])
    res = make_pipeline(llm, tool_fault="error").answer(DIABETES_Q)
    assert res.meta.tool_calls[0]["error"]["type"] == "exception"
    assert res.suggested_codes == [] and res.status == "needs_review"


def test_code_without_tool_call_is_dropped(make_pipeline):
    llm = ScriptedMockLLM([content_response(output_json())])  # model skips the tool
    res = make_pipeline(llm).answer(DIABETES_Q)
    assert res.suggested_codes == []
    assert res.verification.dropped_codes[0].item == "E11.42"


def test_tool_round_limit(make_pipeline):
    calls = [tool_call_response(TOOL_ARGS, call_id=f"c{i}") for i in range(3)]
    llm = ScriptedMockLLM([*calls, content_response(output_json())])
    res = make_pipeline(llm).answer(DIABETES_Q)
    assert len(llm.calls) == 4 and llm.calls[3]["tools"] is None
    assert res.status == "needs_review"


def test_rule_based_mock_end_to_end(make_pipeline):
    res = make_pipeline(RuleBasedMockLLM()).answer(DIABETES_Q)
    assert "E11.42" in [c.icd10 for c in res.suggested_codes]


# ---- provider client: retries with backoff, then a clear error ---------------------------------

class _FakeCompletions:
    def __init__(self, errors: int):
        self.errors, self.calls = errors, 0

    def create(self, **kwargs):
        self.calls += 1
        if self.calls <= self.errors:
            raise openai.APIConnectionError(request=httpx.Request("POST", "https://example.invalid"))
        msg = type("M", (), {"content": output_json(), "tool_calls": None})()
        choice = type("C", (), {"message": msg, "finish_reason": "stop"})()
        usage = type("U", (), {"prompt_tokens": 10, "completion_tokens": 5})()
        return type("R", (), {"choices": [choice], "usage": usage, "model": "fake"})()


def _client(errors: int):
    comp = _FakeCompletions(errors)
    sdk = type("SDK", (), {"chat": type("Chat", (), {"completions": comp})()})()
    return OpenAICompatibleClient("k", "u", "fake", max_retries=2, backoff_base_s=0.0, sdk_client=sdk), comp


def test_client_retries_transient_errors():
    client, comp = _client(errors=2)
    assert client.chat([{"role": "user", "content": "hi"}]).content
    assert comp.calls == 3


def test_client_gives_up_after_max_retries():
    client, comp = _client(errors=5)
    with pytest.raises(LLMError):
        client.chat([{"role": "user", "content": "hi"}])
    assert comp.calls == 3  # 1 try + 2 retries


def test_missing_api_key_is_clear_config_error():
    with pytest.raises(ConfigError, match="NVIDIA_API_KEY"):
        NvidiaClient.from_settings(test_settings(llm_provider="nvidia", nvidia_api_key=None))
