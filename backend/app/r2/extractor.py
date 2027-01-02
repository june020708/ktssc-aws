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
}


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
