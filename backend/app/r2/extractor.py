"""사용자의 말에서 조건을 추출한다. 지금은 정해진 문장만 아는 가짜 추출기를 쓴다."""

from typing import Protocol

from app.r2.models import Evidence, ExtractedOption, Extraction, Request


class ExtractionError(Exception):
    """추출하지 못했다. 부른 쪽은 기존 조건을 그대로 두고 MODEL_ERROR로 안내한다."""


class Extractor(Protocol):
    def extract(
        self, message: str, request: Request | None, question: str | None
    ) -> Extraction:
        """message에서 바뀐 것만 뽑는다. 현재 요청과 질문은 뜻을 이해하는 데만 쓴다."""
        ...


_NOT_MENTIONED = {
    "intent": None,
    "product_name": None,
    "quantity": None,
    "unit": None,
    "quantity_condition": None,
    "min_budget": None,
    "max_budget": None,
    "include_shipping": None,
    "sort_by": None,
    "options": [],
    "waived_fields": [],
    "removed_fields": [],
    "evidence": [],
}

_FAKE_RESULTS = {
    "무향 물티슈를 2만 원 안으로 사 줘": {
        "action": "NEW_REQUEST",
        "intent": "PURCHASE",
        "product_name": "물티슈",
        "max_budget": 20000,
        "options": [
            ExtractedOption(key="fragrance", value="무향", strength="REQUIRED")
        ],
        "evidence": [
            Evidence(field="product_name", quote="물티슈"),
            Evidence(field="max_budget", quote="2만 원 안으로"),
            Evidence(field="fragrance", quote="무향"),
        ],
    },
    "80매짜리 정확히 6팩": {
        "action": "ANSWER",
        "quantity": 6,
        "unit": "팩",
        "quantity_condition": "EXACT",
        "options": [
            ExtractedOption(key="sheets_per_pack", value=80, strength="REQUIRED")
        ],
        "evidence": [
            Evidence(field="quantity", quote="6팩"),
            Evidence(field="unit", quote="6팩"),
            Evidence(field="quantity_condition", quote="정확히"),
            Evidence(field="sheets_per_pack", quote="80매짜리"),
        ],
    },
    "물티슈 사 줘": {
        "action": "NEW_REQUEST",
        "intent": "PURCHASE",
        "product_name": "물티슈",
        "evidence": [Evidence(field="product_name", quote="물티슈")],
    },
    "10팩": {
        "action": "ANSWER",
        "quantity": 10,
        "unit": "팩",
        "quantity_condition": "EXACT",
        "evidence": [
            Evidence(field="quantity", quote="10팩"),
            Evidence(field="unit", quote="10팩"),
            Evidence(field="quantity_condition", quote="10팩"),
        ],
    },
    "잘 모르겠어": {"action": "ANSWER"},
    "매수는 상관없어": {
        "action": "ANSWER",
        "waived_fields": ["sheets_per_pack"],
        "evidence": [Evidence(field="sheets_per_pack", quote="매수는 상관없어")],
    },
    "3만 원 이상, 최대 2만 원.": {
        "action": "ANSWER",
        "min_budget": 30000,
        "max_budget": 20000,
        "evidence": [
            Evidence(field="min_budget", quote="3만 원 이상"),
            Evidence(field="max_budget", quote="최대 2만 원"),
        ],
    },
    "최대 4만 원으로 바꿔 줘": {
        "action": "MODIFY",
        "max_budget": 40000,
        "evidence": [Evidence(field="max_budget", quote="최대 4만 원")],
    },
    # 표준값 통일은 추출기가 아니라 코드가 하므로 사용자가 말한 대로 준다.
    "하얀색 마우스 1개 사 줘": {
        "action": "NEW_REQUEST",
        "intent": "PURCHASE",
        "product_name": "마우스",
        "quantity": 1,
        "unit": "개",
        "quantity_condition": "EXACT",
        "options": [
            ExtractedOption(key="color", value="하얀색", strength="REQUIRED")
        ],
        "evidence": [
            Evidence(field="product_name", quote="마우스"),
            Evidence(field="quantity", quote="1개"),
            Evidence(field="unit", quote="1개"),
            Evidence(field="quantity_condition", quote="1개"),
            Evidence(field="color", quote="하얀색"),
        ],
    },
    "물티슈 6개 사 줘": {
        "action": "NEW_REQUEST",
        "intent": "PURCHASE",
        "product_name": "물티슈",
        "quantity": 6,
        "unit": "개",
        "quantity_condition": "EXACT",
        "evidence": [
            Evidence(field="product_name", quote="물티슈"),
            Evidence(field="quantity", quote="6개"),
            Evidence(field="unit", quote="6개"),
            Evidence(field="quantity_condition", quote="6개"),
        ],
    },
    "무선 마우스 1개, 1600dpi 이상으로 사 줘": {
        "action": "NEW_REQUEST",
        "intent": "PURCHASE",
        "product_name": "마우스",
        "quantity": 1,
        "unit": "개",
        "quantity_condition": "EXACT",
        "options": [
            ExtractedOption(key="connection_type", value="무선", strength="REQUIRED"),
            ExtractedOption(key="text", value="1600dpi 이상", strength="REQUIRED"),
        ],
        "evidence": [
            Evidence(field="product_name", quote="마우스"),
            Evidence(field="quantity", quote="1개"),
            Evidence(field="unit", quote="1개"),
            Evidence(field="quantity_condition", quote="1개"),
            Evidence(field="connection_type", quote="무선"),
        ],
    },
    "1600dpi로 해 줘": {
        "action": "ANSWER",
        "options": [ExtractedOption(key="dpi", value=1600, strength="REQUIRED")],
        "removed_fields": ["1600dpi 이상"],
        "evidence": [
            Evidence(field="dpi", quote="1600dpi"),
            Evidence(field="1600dpi 이상", quote="1600dpi로"),
        ],
    },
}
FAKE_MESSAGES = tuple(_FAKE_RESULTS)


class FakeExtractor:
    """정해진 문장에만 정해진 결과를 준다. 모르는 문장은 추측하지 않고 실패한다."""

    def extract(
        self, message: str, request: Request | None, question: str | None
    ) -> Extraction:
        if message not in _FAKE_RESULTS:
            raise ExtractionError("가짜 추출기가 모르는 문장")
        return Extraction(**{**_NOT_MENTIONED, **_FAKE_RESULTS[message]})


def get_extractor() -> Extractor:
    return FakeExtractor()
