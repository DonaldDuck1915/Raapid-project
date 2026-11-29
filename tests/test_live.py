"""Live smoke tests against the real providers. Each is skipped unless its API key is configured.

Run with:  pytest -m live -s
"""

import pytest

from raapid.config import Settings

_s = Settings()


def _has(key) -> bool:
    return bool(key and key.get_secret_value().strip())


HAS_MISTRAL = _has(_s.mistral_api_key)
HAS_NVIDIA = _has(_s.nvidia_api_key)
pytestmark = pytest.mark.live

QUESTION = "What ICD-10 code is supported for patient P-001's diabetes, and what is the evidence?"


def _run(provider: str):
    from raapid.pipeline import Pipeline

    p = Pipeline.from_settings(Settings(llm_provider=provider, llm_fallback_provider="none"))
    res = p.answer(QUESTION)
    print(f"\n[{provider}] {res.model_dump_json(indent=2)}")
    assert res.status in {"needs_review", "answered", "refused"}, res.meta.error
    assert res.meta.usage.llm_calls >= 1
    return res


@pytest.mark.skipif(not HAS_MISTRAL, reason="MISTRAL_API_KEY not set")
def test_live_mistral_end_to_end():
    _run("mistral")


@pytest.mark.skipif(not HAS_NVIDIA, reason="NVIDIA_API_KEY not set")
def test_live_nvidia_backup_end_to_end():
    _run("nvidia")


@pytest.mark.skipif(not (HAS_MISTRAL or HAS_NVIDIA), reason="no LLM API key set")
def test_live_refusal_path():
    from raapid.pipeline import Pipeline

    res = Pipeline.from_settings(Settings()).answer("What is the capital of France?")
    assert res.status == "refused" and res.meta.usage.llm_calls == 0
