"""추출 결과 확인, 조건 합치기, 질문과 확인 문장을 시험한다."""

import pytest

from app.r2 import rules
from app.r2.extractor import _NOT_MENTIONED
from app.r2.models import (
    STANDARD_VALUES,
    Evidence,
    ExtractedOption,
    Extraction,
    RequestState,
)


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
        ("하얀 색", "color", "하얀 색", {"color": "화이트"}),
        ("WHITE", "color", "WHITE", {"color": "화이트"}),
        ("향 없는", "fragrance", "향 없는", {"fragrance": "무향"}),
        ("wireless", "connection_type", "wireless", {"connection_type": "무선"}),
        # 표준값 목록에 없는 말은 사용자가 말한 대로 둔다
        ("민트색", "color", "민트색", {"color": "민트색"}),
        ("M100", "model", " M100 ", {"model": "M100"}),
        # 숫자로 분명히 바꿀 수 없거나, 자료형이 다르거나, 목록에 없는 사양
        ("1600dpi 이상", "dpi", "1600dpi 이상", {"text": ["1600dpi 이상"]}),
        ("500g", "volume_ml", "500g", {"text": ["500g"]}),
        ("블루투스", "bluetooth", "블루투스", {"text": ["블루투스"]}),
        ("무선", "wireless", True, {"text": ["무선"]}),
        ("검은색 말고", "text", "검은색 말고", {"text": ["검은색 말고"]}),
        # R3는 연결 방식이 유선이나 무선이 아니면 요청 전체를 거절한다
        ("USB", "connection_type", "USB", {"text": ["USB"]}),
    ],
)
def test_option_is_kept_only_in_known_form(message, key, value, expected):
    assert option_changes(message, key, value) == {"required_options": expected}


def test_same_word_has_one_standard_value():
    for values in STANDARD_VALUES.values():
        words = [word for pair in values.items() for word in (pair[0], *pair[1])]
        assert len(words) == len(set(words))
        # 띄어쓰기와 대소문자를 지우고 비교하므로 목록도 그렇게 적혀 있어야 한다.
        assert all(word == "".join(word.split()).casefold() for word in words)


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


@pytest.mark.parametrize(
    ("product_name", "unit", "expected"),
    [
        ("물티슈", "개", "팩"),
        ("물티슈", "박스", "박스"),
        ("물티슈", None, None),  # 말하지 않은 단위는 R3가 채운다
        ("마우스", "개", "개"),
    ],
)
def test_wipes_are_counted_in_packs(product_name, unit, expected):
    changes = {"product_name": product_name, "quantity": 6, "unit": unit}
    assert rules.new_request("U1", "PURCHASE", changes).unit == expected


def test_wipes_become_packs_when_product_is_known_later():
    before = rules.new_request("U1", "PURCHASE", {"quantity": 6, "unit": "개"})
    after = rules.update_request(before, {"product_name": "물티슈"})
    assert (before.unit, after.unit) == ("개", "팩")
    # 같은 수량을 "6개"라고 다시 말해도 달라진 것이 없다.
    again = rules.update_request(after, {"quantity": 6, "unit": "개"})
    assert again.request_version == after.request_version


# --- 상관없다는 말과 빼 달라는 말 ---


def waive(name, message="상관없어", quote="상관없어", **values):
    evidence = [Evidence(field=name, quote=quote)]
    result = extraction(waived_fields=[name], evidence=evidence, **values)
    return rules.read_changes(result, message)[0]


def test_waived_spec_is_no_longer_missing():
    after = rules.update_request(request(quantity=6), waive("sheets_per_pack"))
    assert after.missing_fields == []
    assert after.waived_fields == ["sheets_per_pack"]
    assert after.request_version == 2


def test_waiver_needs_quote():
    assert waive("sheets_per_pack", message="아무거나 좋아") == {}


@pytest.mark.parametrize("name", ["product_name", "quantity"])
def test_product_and_quantity_cannot_be_waived(name):
    assert waive(name) == {}


def test_waiver_clears_saved_value():
    # 값을 남겨 두면 확인 문장에는 보이는데 R3는 검색에서 빼게 된다.
    before = request(
        max_budget=20000,
        required_options={"fragrance": "무향"},
        preferred_options={"color": "화이트"},
    )
    after = before
    for name in ("max_budget", "fragrance", "color"):
        after = rules.update_request(after, waive(name))
    assert after.max_budget is None
    assert (after.required_options, after.preferred_options) == ({}, {})
    assert after.waived_fields == ["max_budget", "fragrance", "color"]


def test_value_given_later_ends_waiver():
    before = rules.update_request(request(), waive("sheets_per_pack"))
    changes = {"required_options": {"sheets_per_pack": 80}}
    after = rules.update_request(before, changes)
    assert after.waived_fields == []
    assert after.required_options == {"sheets_per_pack": 80}


def test_value_wins_over_waiver_in_one_message():
    option = ExtractedOption(key="color", value="화이트", strength="REQUIRED")
    changes = waive("color", message="화이트", quote="화이트", options=[option])
    assert changes == {"required_options": {"color": "화이트"}}


def test_only_named_text_is_removed():
    before = request(required_options={"text": ["1600dpi 이상", "검은색 말고"]})
    after = rules.update_request(before, {"removed_fields": ["1600dpi 이상"]})
    assert after.required_options == {"text": ["검은색 말고"]}


def test_text_removal_needs_quote():
    evidence = [Evidence(field="1600dpi 이상", quote="그건 빼 줘")]
    result = extraction(removed_fields=["1600dpi 이상"], evidence=evidence)
    assert rules.read_changes(result, "그건 빼 줘")[0] == {
        "removed_fields": ["1600dpi 이상"]
    }
    assert rules.read_changes(result, "잘 모르겠어")[0] == {}


# --- 모순과 확인할 수 없는 조건 ---


def test_budget_conflict_is_explained():
    target = request(min_budget=30000, max_budget=20000)
    message = rules.conflict_question(target).message
    assert "3만 원 이상" in message
    assert "2만 원 이하" in message


@pytest.mark.parametrize(
    "budget",
    [
        {},
        {"min_budget": 30000},
        {"max_budget": 20000},
        {"min_budget": 20000, "max_budget": 20000},
    ],
)
def test_possible_budget_is_not_conflict(budget):
    assert rules.conflict_question(request(**budget)) is None


def test_text_conditions_are_asked_one_by_one():
    target = request(required_options={"text": ["1600dpi 이상", "검은색 말고"]})
    for phrase in ("1600dpi 이상", "검은색 말고"):
        question = rules.text_question(target)
        assert phrase in question.message
        option = rules.pick_option(question, "선호 조건으로 바꾸기")
        target = rules.update_request(target, option.values)
    assert rules.text_question(target) is None
    assert target.required_options == {}
    assert target.preferred_options == {"text": ["1600dpi 이상", "검은색 말고"]}


def test_preferred_text_is_not_asked():
    target = request(preferred_options={"text": ["가벼운 것"]})
    assert rules.text_question(target) is None


# --- 질문 ---


@pytest.mark.parametrize(
    ("changes", "asked", "expected"),
    [
        ({}, False, True),
        ({}, True, False),
        ({"min_budget": 10000}, False, False),
        ({"max_budget": 20000}, False, False),
        ({"waived_fields": ["max_budget"]}, False, False),
    ],
)
def test_budget_is_asked_only_when_unknown_and_once(changes, asked, expected):
    state = RequestState(request=request(**changes), budget_asked=asked)
    assert rules.should_ask_budget(state) is expected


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
    assert rules.missing_question(target).message == message


def test_comparison_does_not_need_quantity():
    target = rules.new_request("U1", "COMPARE", {"product_name": "물티슈"})
    assert target.missing_fields == []


def test_product_and_quantity_are_asked_together():
    target = rules.new_request("U1", "PURCHASE", {})
    question = rules.missing_question(target)
    assert (question.message, question.options) == ("어떤 상품을 몇 개 살까요?", [])


def test_missing_message_names_every_missing_field():
    message = rules.missing_message(request())
    assert message.startswith("아직 수량, 매수를 몰라서")


def test_option_needs_exact_label():
    question = rules.missing_question(request())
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
        (
            {"waived_fields": ["sheets_per_pack", "fragrance"]},
            "물티슈를 찾아볼게요. 매수, 향은 상관없이 볼게요.",
        ),
        (
            {"preferred_options": {"color": "화이트", "text": ["가벼운 것"]}},
            "물티슈를 찾아볼게요. 가능하면 화이트 상품을 먼저 볼게요. "
            "'가벼운 것' 조건은 맞는지 확인하지 못한 채 찾아요.",
        ),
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
