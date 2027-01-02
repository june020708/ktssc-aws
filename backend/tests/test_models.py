"""R3·R4에 넘기는 Request의 형식을 시험한다."""

import pytest
from pydantic import ValidationError

from app.r2.models import Request

# 인계서 5.3절의 예시
REQUEST = {
    "request_id": "REQ1",
    "request_version": 2,
    "user_id": "U1",
    "intent": "PURCHASE",
    "product_name": "물티슈",
    "quantity": 6,
    "unit": "팩",
    "quantity_condition": "EXACT",
    "max_budget": 20000,
    "include_shipping": True,
    "required_options": {"fragrance": "무향", "sheets_per_pack": 80},
    "preferred_options": {},
    "sort_by": "PREFERENCE",
    "missing_fields": [],
    "waived_fields": [],
}


def test_request_matches_handoff_example():
    # 말하지 않은 min_budget은 null이 아니라 키가 없어야 한다.
    assert Request.model_validate(REQUEST).model_dump() == REQUEST


def test_unknown_values_are_null_and_budget_is_omitted():
    request = Request(
        request_id="REQ1", request_version=1, user_id="U1", intent="COMPARE"
    )
    assert request.model_dump() == {
        "request_id": "REQ1",
        "request_version": 1,
        "user_id": "U1",
        "intent": "COMPARE",
        "product_name": None,
        "quantity": None,
        "unit": None,
        "quantity_condition": None,
        "include_shipping": True,
        "required_options": {},
        "preferred_options": {},
        "sort_by": "PREFERENCE",
        "missing_fields": [],
        "waived_fields": [],
    }


def test_option_types_survive_saving():
    # R3는 자료형까지 같아야 일치로 본다. 1과 True, 80과 "80"이 섞이면 안 된다.
    options = {
        "sheets_per_pack": 80,
        "bundle": 1,
        "bluetooth": True,
        "eco_friendly": False,
        "model": "80",
        "text": ["1600dpi 이상"],
    }
    request = Request.model_validate({**REQUEST, "required_options": options})
    loaded = Request.model_validate_json(request.model_dump_json()).required_options
    assert loaded == options
    assert {k: type(v) for k, v in loaded.items()} == {
        k: type(v) for k, v in options.items()
    }


@pytest.mark.parametrize(
    "change",
    [
        {"intent": "CANCEL"},
        {"quantity_condition": "ABOUT"},
        {"sort_by": "CHEAP"},
        {"request_version": 0},
        {"quantity": 0},
        {"max_budget": -1},
        {"budget": 20000},  # 정의하지 않은 키
        {"required_options": {"text": "1600dpi 이상"}},  # text는 항상 목록이다
        {"required_options": {"color": ["화이트", "블랙"]}},  # 목록은 text에만 쓴다
        {"preferred_options": {"weight_g": 80.5}},
        {"preferred_options": {"color": None}},
    ],
)
def test_request_rejects_wrong_values(change):
    with pytest.raises(ValidationError):
        Request.model_validate({**REQUEST, **change})


def test_contradictory_budget_can_be_saved():
    # T04: 모순은 저장한 뒤 설명하고 고치게 해야 하므로 형식에서 막지 않는다.
    request = Request.model_validate(
        {**REQUEST, "min_budget": 30000, "max_budget": 20000}
    )
    assert (request.min_budget, request.max_budget) == (30000, 20000)
