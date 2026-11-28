"""Live smoke test against the real provider. Skipped unless NVIDIA_API_KEY is configured.

Run with:  pytest -m live -s
"""

import pytest

from raapid.config import Settings

_s = Settings()
pytestmark = [
    pytest.mark.live,
    pytest.mark.skipif(
        not (_s.nvidia_api_key and _s.nvidia_api_key.get_secret_value().strip()),
        reason="NVIDIA_API_KEY not set; live test skipped",
    ),
]


def test_live_end_to_end_with_tool_call():
    from raapid.pipeline import Pipeline

    s = Settings(llm_provider="nvidia")
    p = Pipeline.from_settings(s)
    res = p.answer("What ICD-10 code is supported for patient P-001's diabetes, and what is the evidence?")
    print(res.model_dump_json(indent=2))
    assert res.status in {"needs_review", "answered", "refused"}
    assert res.meta.usage.llm_calls >= 1


def test_live_refusal_path():
    from raapid.pipeline import Pipeline

    p = Pipeline.from_settings(Settings(llm_provider="nvidia"))
    res = p.answer("What is the capital of France?")
    assert res.status == "refused" and res.meta.usage.llm_calls == 0
