"""POST /chat의 입출력 형식과 /docs 예시를 시험한다."""

import json

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter, ValidationError

from app.main import app
from app.r2.database import load_session
from app.r2.models import (
    CHAT_REQUEST_EXAMPLES,
    CHAT_RESPONSE_EXAMPLES,
    ChatResponse,
    ComparisonResponse,
)

client = TestClient(app)
chat_response = TypeAdapter(ChatResponse)

# 인계서 5.2절의 질문 예시
QUESTION = {
    "session_id": "SES1",
    "request_id": "REQ1",
    "type": "QUESTION",
    "message": "몇 팩을 살까요?",
    "data": {"options": ["3팩", "6팩", "12팩"]},
}


@pytest.mark.parametrize(
    "body",
    [
        CHAT_REQUEST_EXAMPLES["first"]["value"],
        {"message": CHAT_REQUEST_EXAMPLES["first"]["value"]["message"]},
    ],
)
def test_first_message_issues_ids(body):
    response = client.post("/chat", json=body)
    assert response.status_code == 200
    reply = response.json()
    session = load_session(reply["session_id"])
    assert session.current_purchase_id == reply["request_id"]
    # 식별자 말고는 인계서의 예시와 같다.
    ids = {key: reply[key] for key in ("session_id", "request_id")}
    assert reply == {**QUESTION, **ids}


@pytest.mark.parametrize("name", ["answer", "button"])
def test_docs_examples_work_with_issued_ids(name):
    first = client.post("/chat", json=CHAT_REQUEST_EXAMPLES["first"]["value"]).json()
    ids = {key: first[key] for key in ("session_id", "request_id")}
    body = {**CHAT_REQUEST_EXAMPLES[name]["value"], **ids}
    reply = client.post("/chat", json=body).json()
    assert reply["type"] == {"answer": "CONFIRMED", "button": "QUESTION"}[name]
    assert {key: reply[key] for key in ids} == ids


def test_each_conversation_gets_its_own_session():
    ids = {
        client.post("/chat", json={"message": "물티슈 사 줘"}).json()["session_id"]
        for _ in range(2)
    }
    assert len(ids) == 2


def test_user_belongs_to_one_session_and_stays_on_server():
    first, other = (
        client.post("/chat", json={"message": "물티슈 사 줘"}) for _ in range(2)
    )
    session_id = first.json()["session_id"]
    user_id = load_session(session_id).user_id
    assert user_id != load_session(other.json()["session_id"]).user_id
    assert user_id not in first.text

    client.post("/chat", json={"session_id": session_id, "message": "6팩"})
    assert load_session(session_id).user_id == user_id


def test_rejects_session_not_issued_by_server():
    response = client.post("/chat", json={"session_id": "SES1", "message": "6팩"})
    assert response.status_code == 404
    assert load_session("SES1") is None


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"message": None},
        {"message": 6},
        {"message": ""},
        {"message": "   "},
        {"message": "\n\t"},
        {"message": "\u3000"},  # 한글 입력기의 전각 공백
        {"message": "6팩", "session_id": ""},
        {"message": "6팩", "request_id": ""},
        # 3판에 있던 키와 서버만 정하는 키
        {"message": "6팩", "question_id": "ASK1"},
        {"message": "6팩", "option_id": "ASK1-2"},
        {"message": "6팩", "request_version": 1},
        {"message": "6팩", "user_id": "U1"},
    ],
)
def test_rejects_invalid_input(body):
    assert client.post("/chat", json=body).status_code == 422


def shown_values(content):
    """/docs에 보이는 예시를 객체로 되돌린다."""
    return {name: json.loads(e["value"]) for name, e in content["examples"].items()}


def test_docs_show_formats_and_examples():
    assert client.get("/docs").status_code == 200
    schema = client.get("/openapi.json").json()
    operation = schema["paths"]["/chat"]["post"]

    request = operation["requestBody"]["content"]["application/json"]
    assert request["schema"]["$ref"].endswith("/ChatRequest")
    assert shown_values(request) == {
        name: example["value"] for name, example in CHAT_REQUEST_EXAMPLES.items()
    }

    assert "404" in operation["responses"]
    response = operation["responses"]["200"]["content"]["application/json"]
    assert set(response["schema"]["discriminator"]["mapping"]) == {
        "QUESTION",
        "CONFIRMED",
        "NOTICE",
    }
    keys = ["session_id", "request_id", "type", "message", "data"]
    shown = shown_values(response)
    assert {value["type"] for value in shown.values()} == {
        "QUESTION",
        "CONFIRMED",
        "NOTICE",
    }
    # 값이 null이어도 다섯 개 키가 모두 보여야 한다.
    assert all(list(value) == keys for value in shown.values())

    for name in ("QuestionResponse", "ConfirmedResponse", "NoticeResponse"):
        model = schema["components"]["schemas"][name]
        assert list(model["properties"]) == keys
        assert model["required"] == keys


@pytest.mark.parametrize("name", CHAT_RESPONSE_EXAMPLES)
def test_response_examples_match_format(name):
    value = CHAT_RESPONSE_EXAMPLES[name]["value"]
    assert chat_response.validate_python(value).model_dump() == value


@pytest.mark.parametrize(
    "change",
    [
        {"data": {"options": []}},  # 선택지가 없으면 data가 null이어야 한다
        {"type": "CONFIRMED"},  # CONFIRMED의 data는 항상 null이다
        {"type": "NOTICE", "data": {"code": "MODEL_ERROR"}},  # 서버 내부용 코드
        {"request_version": 1},
    ],
)
def test_response_rejects_wrong_data(change):
    with pytest.raises(ValidationError):
        chat_response.validate_python({**QUESTION, **change})


def test_comparison_example_matches_format():
    # 인계서 5.2절의 비교 예시
    value = {
        "session_id": "SES2",
        "request_id": "REQ2",
        "type": "COMPARISON",
        "message": "6팩 기준으로 비교했어요. 주문은 하지 않았어요.",
        "data": {
            "items": [
                {
                    "quote_id": "Q4",
                    "seller": "판매처 라",
                    "name": "무향 물티슈",
                    "detail": "80매 6팩 묶음, 무료배송",
                    "total_price": 19800,
                }
            ]
        },
    }
    assert ComparisonResponse.model_validate(value).model_dump() == value
