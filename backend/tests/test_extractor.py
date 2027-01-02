"""가짜 추출기와 추출 결과의 형식을 시험한다."""

import pytest
from pydantic import ValidationError

from app.r2.extractor import (
    _FAKE_RESULTS,
    _NOT_MENTIONED,
    ExtractionError,
    FakeExtractor,
)
from app.r2.models import Extraction


@pytest.mark.parametrize("message", _FAKE_RESULTS)
def test_fake_results_quote_the_message(message):
    result = FakeExtractor().extract(message, None, None)
    assert result.evidence
    assert all(item.quote in message for item in result.evidence)


def test_fake_extractor_does_not_guess():
    with pytest.raises(ExtractionError):
        FakeExtractor().extract("아무 말", None, None)


def test_format_fits_strict_structured_output():
    """OpenAI의 엄격한 구조화 출력: 모든 키가 required이고 추가 키는 금지다."""
    schema = Extraction.model_json_schema()
    for model in (schema, *schema["$defs"].values()):
        if model["type"] == "object":
            assert model["required"] == list(model["properties"])
            assert model["additionalProperties"] is False


@pytest.mark.parametrize(
    "change", [{"quantity": 0}, {"max_budget": -1}, {"action": "BUY_NOW"}]
)
def test_format_rejects_impossible_values(change):
    with pytest.raises(ValidationError):
        Extraction(**{**_NOT_MENTIONED, "action": "ANSWER", **change})
