"""Provider setup: Mistral primary, NVIDIA (Nemotron) backup, fallback behaviour, reasoning stripping."""

import pytest
from pydantic import SecretStr

from raapid.config import ConfigError
from raapid.llm import build_llm_client
from raapid.llm.base import LLMError
from raapid.llm.fallback import FallbackLLMClient
from raapid.llm.mistral_client import MistralClient
from raapid.llm.mock_client import RuleBasedMockLLM, ScriptedMockLLM
from raapid.llm.nvidia_client import NvidiaClient
from raapid.llm.openai_compat import strip_reasoning

from conftest import DIABETES_Q, content_response, output_json, test_settings, tool_call_response

KEYS = dict(mistral_api_key=SecretStr("m-test"), nvidia_api_key=SecretStr("nvapi-test"))


def test_defaults_are_mistral_primary_and_nemotron_backup():
    s = test_settings(llm_provider="mistral", llm_fallback_provider="nvidia")
    assert s.mistral_model == "mistral-large-4-0"
    assert s.nvidia_model == "nvidia/nemotron-3.5-lightning-30b-a3b"


def test_both_keys_give_fallback_client():
    c = build_llm_client(test_settings(llm_provider="mistral", llm_fallback_provider="nvidia", **KEYS))
    assert isinstance(c, FallbackLLMClient)
    assert isinstance(c.primary, MistralClient) and isinstance(c.backup, NvidiaClient)


def test_missing_primary_key_uses_backup_alone(capsys):
    c = build_llm_client(test_settings(llm_provider="mistral", llm_fallback_provider="nvidia",
                                       mistral_api_key=None, nvidia_api_key=SecretStr("nvapi-test")))
    assert isinstance(c, NvidiaClient)
    assert "MISTRAL_API_KEY" in capsys.readouterr().err


def test_no_keys_is_a_clear_error():
    with pytest.raises(ConfigError, match="MISTRAL_API_KEY"):
        build_llm_client(test_settings(llm_provider="mistral", llm_fallback_provider="nvidia",
                                       mistral_api_key=None, nvidia_api_key=None))


def test_fallback_none_and_mock():
    assert isinstance(build_llm_client(test_settings(llm_provider="mistral", llm_fallback_provider="none", **KEYS)), MistralClient)
    assert isinstance(build_llm_client(test_settings(llm_provider="mock")), RuleBasedMockLLM)


def test_nemotron_thinking_disabled_but_not_for_llama():
    nemo = NvidiaClient.from_settings(test_settings(**KEYS))
    assert nemo.extra_body == {"chat_template_kwargs": {"enable_thinking": False}}
    llama = NvidiaClient.from_settings(test_settings(nvidia_model="meta/llama-3.3-70b-instruct", **KEYS))
    assert llama.extra_body is None


def test_strip_reasoning():
    assert strip_reasoning('<think>let me reason</think>\n{"a": 1}') == '{"a": 1}'
    assert strip_reasoning('reasoning without opening tag</think>{"a": 1}') == '{"a": 1}'
    assert strip_reasoning('{"a": 1}') == '{"a": 1}'
    assert strip_reasoning(None) is None


def test_fallback_switches_to_backup_when_primary_fails(make_pipeline):
    primary = ScriptedMockLLM([LLMError("RateLimitError: 429")], model="mistral-large-4-0")
    backup = ScriptedMockLLM([tool_call_response({"query": "type 2 diabetes with diabetic polyneuropathy"}),
                              content_response(output_json())], model="nemotron")
    primary.script.append(LLMError("RateLimitError: 429"))  # still failing on the second call
    res = make_pipeline(FallbackLLMClient(primary, backup)).answer(DIABETES_Q)
    assert res.status == "needs_review" and [c.icd10 for c in res.suggested_codes] == ["E11.42"]
    assert len(res.meta.llm_fallbacks) == 2 and "used nemotron" in res.meta.llm_fallbacks[0]


def test_fallback_both_fail_returns_error(make_pipeline):
    primary = ScriptedMockLLM([LLMError("APIConnectionError")], model="p")
    backup = ScriptedMockLLM([LLMError("APIConnectionError")], model="b")
    res = make_pipeline(FallbackLLMClient(primary, backup)).answer(DIABETES_Q)
    assert res.status == "error" and "both failed" in res.meta.error


def test_extra_body_is_sent():
    calls = {}

    class Comp:
        def create(self, **kw):
            calls.update(kw)
            msg = type("M", (), {"content": "<think>x</think>{}", "tool_calls": None})()
            choice = type("C", (), {"message": msg, "finish_reason": "stop"})()
            return type("R", (), {"choices": [choice], "usage": None, "model": "n"})()

    sdk = type("SDK", (), {"chat": type("Chat", (), {"completions": Comp()})()})()
    c = NvidiaClient("k", "u", "nvidia/nemotron-3.5-lightning-30b-a3b", sdk_client=sdk,
                     extra_body={"chat_template_kwargs": {"enable_thinking": False}})
    out = c.chat([{"role": "user", "content": "hi"}])
    assert calls["extra_body"] == {"chat_template_kwargs": {"enable_thinking": False}}
    assert out.content == "{}"
