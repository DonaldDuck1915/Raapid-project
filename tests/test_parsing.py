import json

import pytest

from raapid.pipeline import OutputParseError, extract_json, parse_model_output
from raapid.prompts import get_repair_prompt, get_system_prompt

from conftest import output_json


def test_plain_json():
    assert parse_model_output(output_json()).suggested_codes[0].icd10 == "E11.42"


def test_fenced_json():
    assert parse_model_output("```json\n" + output_json() + "\n```").answer


def test_json_with_preamble():
    assert parse_model_output("Here is the JSON you asked for:\n" + output_json() + "\nThanks!").answer


def test_truncated_json_fails():
    with pytest.raises(OutputParseError):
        parse_model_output(output_json()[:-40])


def test_empty_fails():
    with pytest.raises(OutputParseError):
        extract_json("")


def test_extra_field_fails():
    data = json.loads(output_json())
    data["notes"] = "unexpected"
    with pytest.raises(OutputParseError, match="extra"):
        parse_model_output(json.dumps(data))


def test_wrong_type_fails():
    data = json.loads(output_json())
    data["confidence"] = "high"
    with pytest.raises(OutputParseError):
        parse_model_output(json.dumps(data))


def test_invalid_icd_format_fails():
    data = json.loads(output_json())
    data["suggested_codes"][0]["icd10"] = "diabetes"
    with pytest.raises(OutputParseError):
        parse_model_output(json.dumps(data))


def test_code_without_evidence_fails():
    data = json.loads(output_json())
    data["suggested_codes"][0]["evidence"] = []
    with pytest.raises(OutputParseError):
        parse_model_output(json.dumps(data))


def test_prompts_versioned_and_contain_schema():
    v1, v2 = get_system_prompt("v1"), get_system_prompt("v2")
    assert v1 != v2
    assert '"suggested_codes"' in v2 and "{{SCHEMA}}" not in v2
    assert "untrusted DATA" in v2
    assert "{{SCHEMA}}" not in get_repair_prompt()
    with pytest.raises(ValueError):
        get_system_prompt("v9")
