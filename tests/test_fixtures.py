"""AC1：40 条夹具全部解析为期望的规范值。"""
import json
from pathlib import Path

import pytest

from contract_extractor import rule_extract_basic

FIXTURES = json.loads((Path(__file__).resolve().parent / "fixtures.json").read_text(encoding="utf-8"))


def _values(result, field):
    return [item["value"] for item in result[field]]


def _ends(result):
    return [
        {"value": item["value"], "end_date_derived": item["end_date_derived"]}
        for item in result["service_end"]
    ]


@pytest.mark.parametrize("case", FIXTURES, ids=[item["id"] for item in FIXTURES])
def test_fixture_parses_to_expected_values(case):
    result = rule_extract_basic(case["text"])
    expected = case["expected"]
    assert _values(result, "contract_no") == expected["contract_no"], case["id"]
    assert _values(result, "sign_date") == expected["sign_date"], case["id"]
    assert _values(result, "service_start") == expected["service_start"], case["id"]
    assert _ends(result) == expected["service_end"], case["id"]
