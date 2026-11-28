import pytest
from pydantic import ValidationError

from raapid.tools.icd10_lookup import ICD10_TOOL_SPEC, execute_tool_call, load_table, lookup_icd10


def test_table_has_about_twenty_entries():
    assert 20 <= len(load_table()) <= 30


def test_lookup_by_query_finds_specific_code():
    res = lookup_icd10(query="type 2 diabetes with diabetic polyneuropathy")
    assert res.found and res.matches[0].code == "E11.42"
    assert res.matches[0].hcc_category == "HCC 37"


def test_lookup_by_code():
    res = lookup_icd10(code="i50.22")
    assert res.found and res.matches[0].code == "I50.22"


def test_unknown_code_returns_found_false():
    res = lookup_icd10(code="Z99.89")
    assert not res.found and res.matches == [] and res.error is None


def test_unrelated_query_returns_found_false():
    assert not lookup_icd10(query="broken left wrist").found


def test_args_validation():
    with pytest.raises(ValidationError):
        lookup_icd10()
    with pytest.raises(ValidationError):
        lookup_icd10(code="not-a-code")


def test_execute_invalid_arguments_is_structured_error():
    res = execute_tool_call("lookup_icd10", '{"code": "BAD"}')
    assert not res.found and res.error.type == "invalid_arguments"
    res = execute_tool_call("lookup_icd10", "{not json")
    assert res.error.type == "invalid_arguments"
    res = execute_tool_call("lookup_icd10", '{"query": "copd", "extra": 1}')
    assert res.error.type == "invalid_arguments"


def test_execute_unknown_tool():
    assert execute_tool_call("delete_chart", "{}").error.type == "unknown_tool"


def test_execute_timeout():
    res = execute_tool_call("lookup_icd10", '{"query": "copd"}', timeout_s=0.2, fault="timeout")
    assert not res.found and res.error.type == "timeout"


def test_execute_exception():
    res = execute_tool_call("lookup_icd10", '{"query": "copd"}', fault="error")
    assert not res.found and res.error.type == "exception" and "503" in res.error.message


def test_execute_success():
    res = execute_tool_call("lookup_icd10", {"query": "chronic kidney disease stage 3a"})
    assert res.found and res.matches[0].code == "N18.31"


def test_tool_spec_shape():
    assert ICD10_TOOL_SPEC["function"]["name"] == "lookup_icd10"
    assert set(ICD10_TOOL_SPEC["function"]["parameters"]["properties"]) == {"query", "code"}
