"""추출 결과 확인, 조건 합치기, 질문과 확인 문장을 시험한다."""

import pytest

from app.r2 import rules
from app.r2.extractor import _NOT_MENTIONED
from app.r2.models import Evidence, ExtractedOption, Extraction


def extraction(**values):
    return Extraction(**{**_NOT_MENTIONED, "action": "ANSWER", **values})


def option_changes(message, key, value, strength="REQUIRED"):
    """사양 하나만 뽑힌 결과를 확인한 뒤 바뀐 조건을 돌려준다."""
    result = extraction(
        options=[ExtractedOption(key=key, value=value, strength=strength)],
        evidence=[Evidence(field=key, quote=message)],
    )
    return rules.read_changes(result, message)[0]


def request(**changes):
    return rules.new_request("U1", "PURCHASE", {"product_name": "물티슈", **changes})


# --- 추출 결과 확인 ---


@pytest.mark.parametrize("quote", [None, "", "  ", "열두 팩"])
def test_value_needs_quote_from_message(quote):
    evidence = [] if quote is None else [Evidence(field="quantity", quote=quote)]
    result = extraction(quantity=12, evidence=evidence)
    assert rules.read_changes(result, "6팩  주세요") == ({}, {})


def test_blank_value_is_unknown():
    result = extraction(
        product_name="",
        unit=" ",
        options=[ExtractedOption(key="color", value="", strength="REQUIRED")],
        evidence=[
            Evidence(field=field, quote="그거")
            for field in ("product_name", "unit", "color")
        ],
    )
    assert rules.read_changes(result, "그거 주세요") == ({}, {})


@pytest.mark.parametrize(
    ("message", "key", "value", "expected"),
    [
        ("80매", "sheets_per_pack", 80, {"sheets_per_pack": 80}),
        ("80매", "sheets_per_pack", "80매", {"sheets_per_pack": 80}),
        ("1,600 DPI", "dpi", "1,600 DPI", {"dpi": 1600}),
        ("블루투스", "bluetooth", True, {"bluetooth": True}),
        # 숫자로 분명히 바꿀 수 없거나, 자료형이 다르거나, 목록에 없는 사양
        ("1600dpi 이상", "dpi", "1600dpi 이상", {"text": ["1600dpi 이상"]}),
        ("500g", "volume_ml", "500g", {"text": ["500g"]}),
        ("블루투스", "bluetooth", "블루투스", {"text": ["블루투스"]}),
        ("무선", "wireless", True, {"text": ["무선"]}),
        ("검은색 말고", "text", "검은색 말고", {"text": ["검은색 말고"]}),
    ],
)
def test_option_is_kept_only_in_known_form(message, key, value, expected):
    assert option_changes(message, key, value) == {"required_options": expected}


def test_preferred_option_is_separate():
    changes = option_changes("화이트", "color", "화이트", "PREFERRED")
    assert changes == {"preferred_options": {"color": "화이트"}}


# --- 조건 합치기 ---


def test_only_changed_condition_is_replaced():
    before = request(max_budget=30000, required_options={"fragrance": "무향"})
    after = rules.update_request(before, {"max_budget": 20000})
    assert after.model_dump() == {
        **before.model_dump(),
        "max_budget": 20000,
        "request_version": 2,
    }
    assert before.max_budget == 30000


def test_version_rises_once_per_message():
    before = request()
    changes = {
        "quantity": 6,
        "unit": "팩",
        "required_options": {"sheets_per_pack": 80},
    }
    after = rules.update_request(before, changes)
    assert after.request_version == 2
    assert rules.update_request(after, changes).request_version == 2
    assert rules.update_request(after, {}).request_version == 2


def test_option_moves_between_required_and_preferred():
    before = request(required_options={"color": "화이트", "fragrance": "무향"})
    after = rules.update_request(before, {"preferred_options": {"color": "화이트"}})
    assert after.required_options == {"fragrance": "무향"}
    assert after.preferred_options == {"color": "화이트"}


def test_text_conditions_accumulate():
    before = request(required_options={"text": ["1600dpi 이상"]})
    changes = {"required_options": {"text": ["검은색 말고", "1600dpi 이상"]}}
    after = rules.update_request(before, changes)
    assert after.required_options == {"text": ["1600dpi 이상", "검은색 말고"]}


def test_request_ids_are_unique():
    assert len({request().request_id for _ in range(100)}) == 100


# --- 질문 ---


@pytest.mark.parametrize(
    ("product_name", "missing", "message"),
    [
        ("물티슈", ["quantity", "sheets_per_pack"], "몇 팩을 살까요?"),
        ("아기 물티슈", ["quantity", "sheets_per_pack"], "몇 팩을 살까요?"),
        ("마우스", ["quantity"], "몇 개를 살까요?"),
    ],
)
def test_required_information_depends_on_product(product_name, missing, message):
    target = request(product_name=product_name)
    assert target.missing_fields == missing
    assert rules.next_question(target).message == message


def test_comparison_does_not_ask_quantity():
    target = rules.new_request("U1", "COMPARE", {"product_name": "물티슈"})
    assert target.missing_fields == []
    assert rules.next_question(target) is None


def test_option_needs_exact_label():
    question = rules.next_question(request())
    assert rules.pick_option(question, "6팩").values["quantity"] == 6
    for message in ("6", "6팩 ", "6팩 주세요", "16팩"):
        assert rules.pick_option(question, message) is None
    assert rules.pick_option(None, "6팩") is None


# --- 확인 문장 ---


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({}, "물티슈를 찾아볼게요."),
        ({"quantity": 6, "quantity_condition": "MIN"}, "물티슈 6팩 이상을 찾아볼게요."),
        ({"quantity": 6, "quantity_condition": "MAX"}, "물티슈 6팩 이하를 찾아볼게요."),
        ({"quantity": 6, "unit": "박스"}, "물티슈 6박스를 찾아볼게요."),
        (
            {"min_budget": 30000, "max_budget": 40000},
            "물티슈를 배송비 포함 3만 원 이상 4만 원 이하로 찾아볼게요.",
        ),
        ({"min_budget": 5000}, "물티슈를 배송비 포함 5,000원 이상으로 찾아볼게요."),
        (
            {"max_budget": 19999, "include_shipping": False},
            "물티슈를 배송비 제외 19,999원 이하로 찾아볼게요.",
        ),
        ({"include_shipping": False}, "물티슈를 배송비 제외 금액으로 찾아볼게요."),
        ({"sort_by": "LOWEST_PRICE"}, "물티슈를 찾아볼게요. 가격이 낮은 순서로 볼게요."),
    ],
)
def test_confirm_message(changes, expected):
    assert rules.confirm_message(request(**changes)) == expected


@pytest.mark.parametrize("group", ["required_options", "preferred_options"])
@pytest.mark.parametrize(
    ("key", "value", "expected"),
    [
        ("fragrance", "무향", "무향"),
        ("sheets_per_pack", 80, "80매짜리"),
        ("volume_ml", 500, "500ml짜리"),
        ("weight_g", 300, "300g짜리"),
        ("dpi", 1600, "1600dpi짜리"),
        ("bluetooth", True, "블루투스"),
        ("bluetooth", False, "블루투스가 아닌"),
        ("eco_friendly", True, "친환경"),
        ("text", ["검은색 말고", "가벼운 것"], "'검은색 말고', '가벼운 것'"),
        ("new_key", 3, "new_key 3"),  # 표에 없는 사양도 빠뜨리지 않는다
    ],
)
def test_confirm_message_shows_every_option(group, key, value, expected):
    assert expected in rules.confirm_message(request(**{group: {key: value}}))
