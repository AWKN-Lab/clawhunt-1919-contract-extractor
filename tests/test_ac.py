"""AC2 / AC3 / AC4 与规则边界：中文大写日期、推算标记、反例、冲突、优先级。"""
from datetime import date

import pytest

from contract_extractor import add_months, parse_chinese_date, rule_extract_basic


def _values(result, field):
    return [item["value"] for item in result[field]]


# ---------------------------------------------------------------- AC2：中文大写日期

def test_chinese_formal_date_parses_to_2026_03_01():
    assert parse_chinese_date("贰零贰陆年叁月壹日") == "2026-03-01"


def test_chinese_formal_date_via_extractor():
    result = rule_extract_basic("合同编号：HT-2026-0004\n签订日期：贰零贰陆年叁月壹日")
    assert _values(result, "sign_date") == ["2026-03-01"]


def test_chinese_formal_date_month_day_variants():
    assert parse_chinese_date("贰零贰陆年拾贰月伍日") == "2026-12-05"
    assert parse_chinese_date("贰零贰陆年壹月廿日") == "2026-01-20"
    assert parse_chinese_date("贰零贰陆年壹月卅壹日") == "2026-01-31"
    assert parse_chinese_date("二零二六年三月一日") == "2026-03-01"


def test_invalid_chinese_date_is_rejected():
    assert parse_chinese_date("贰零贰陆年贰月叁拾日") is None


# ---------------------------------------------------------------- AC3：推算的结束日带标记

def test_derived_end_date_carries_end_date_derived_true():
    result = rule_extract_basic(
        "合同编号：HT-2026-0006\n签订日期：2026年3月1日\n"
        "服务期限为期 12 个月，自2026年3月1日起。"
    )
    ends = result["service_end"]
    assert len(ends) == 1
    assert ends[0]["value"] == "2027-02-28"
    assert ends[0]["end_date_derived"] is True


def test_explicit_end_date_carries_end_date_derived_false():
    result = rule_extract_basic(
        "合同编号：HT-2026-0001\n签订日期：2026年3月1日\n"
        "服务期限：自2026年3月1日起至2027年2月28日止。"
    )
    ends = result["service_end"]
    assert len(ends) == 1
    assert ends[0]["value"] == "2027-02-28"
    assert ends[0]["end_date_derived"] is False


def test_add_months_clamps_month_end():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2024, 2, 29), 12) == date(2025, 2, 28)
    assert add_months(date(2026, 3, 1), 12) == date(2027, 3, 1)


# ---------------------------------------------------------------- AC4：反例

@pytest.mark.parametrize("bad_no", ["138-1234-5678", "2026-03-01", "202603011234", "2026/03/01", "13812345678"])
def test_phone_style_and_pure_date_not_contract_no(bad_no):
    result = rule_extract_basic(f"合同编号：{bad_no}\n签订日期：2026年3月1日")
    assert result["contract_no"] == []


def test_landline_style_not_contract_no():
    result = rule_extract_basic("合同编号：010-12345678\n签订日期：2026年3月1日")
    assert result["contract_no"] == []


# ---------------------------------------------------------------- 冲突、优先级、位置

def test_conflicting_contract_numbers_marked_conflict_true():
    result = rule_extract_basic(
        "合同编号：HT-2026-0001（旧编号：HT-2025-0099）\n签订日期：2026年3月1日"
    )
    numbers = result["contract_no"]
    assert _values(result, "contract_no") == ["HT-2026-0001", "HT-2025-0099"]
    assert all(item["conflict"] is True for item in numbers)


def test_single_candidate_marked_conflict_false():
    result = rule_extract_basic("合同编号：HT-2026-0001\n签订日期：2026年3月1日")
    assert result["contract_no"][0]["conflict"] is False
    assert result["sign_date"][0]["conflict"] is False


def test_sign_date_prefers_signing_page_over_first_paragraph():
    result = rule_extract_basic(
        "本合同由甲乙双方于2026年2月1日初步商定。\n\n"
        "签署页\n签订日期：2026年3月10日\n服务期限：自2026年3月10日起至2027年3月9日止。"
    )
    assert _values(result, "sign_date") == ["2026-03-10"]


def test_sign_date_prefers_signing_page_argument():
    result = rule_extract_basic({
        "text": "甲乙双方于2026年2月1日签署本合同，落款如下：\n\n服务期限：自2026年3月1日起至2027年2月28日止。",
        "signing_page": "签署页\n签订日期：2026年3月10日",
    })
    assert _values(result, "sign_date") == ["2026-03-10"]


def test_contract_no_span_matches_text_slice():
    text = "合同编号：HT-2026-0001\n签订日期：2026年3月1日"
    result = rule_extract_basic(text)
    item = result["contract_no"][0]
    assert text[item["char_start"]:item["char_end"]] == item["value"] == "HT-2026-0001"
    sign = result["sign_date"][0]
    assert text[sign["char_start"]:sign["char_end"]] == "2026年3月1日"
    assert sign["value"] == "2026-03-01"


def test_derived_end_span_covers_months_clause():
    text = "服务期限为期 12 个月，自2026年3月1日起。"
    result = rule_extract_basic(text)
    end = result["service_end"][0]
    assert "12 个月" in text[end["char_start"]:end["char_end"]]


def test_no_start_date_means_no_derived_end():
    result = rule_extract_basic("合同编号：HT-2026-0038。服务期一年。")
    assert result["service_start"] == []
    assert result["service_end"] == []
