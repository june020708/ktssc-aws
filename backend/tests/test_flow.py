"""가짜 추출기로 이어지는 한 줄기 대화를 시험한다."""

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.r2.database import load_session
from app.r2.extractor import FakeExtractor, get_extractor
from app.r2.models import Evidence

FIRST = "무향 물티슈를 2만 원 안으로 사 줘"
ANSWER = "80매짜리 정확히 6팩"
CONFIRMED = "무향 물티슈 80매짜리 정확히 6팩을 배송비 포함 2만 원 이하로 찾아볼게요."

client = TestClient(app)


class SpyExtractor(FakeExtractor):
    """추출기가 받은 말을 기록한다."""

    def __init__(self):
        self.messages = []

    def extract(self, message, request, question):
        self.messages.append(message)
        return super().extract(message, request, question)


@pytest.fixture(autouse=True)
def extractor():
    spy = SpyExtractor()
    app.dependency_overrides[get_extractor] = lambda: spy
    yield spy
    app.dependency_overrides.clear()


def say(message, previous=None):
    previous = previous or {"session_id": None, "request_id": None}
    body = {key: previous[key] for key in ("session_id", "request_id")}
    response = client.post("/chat", json={**body, "message": message})
    assert response.status_code == 200
    return response.json()


def saved(reply):
    """서버에 저장된 현재 구매 요청의 상태."""
    session = load_session(reply["session_id"])
    return session.requests[session.current_purchase_id]


def test_first_message_asks_quantity():
    reply = say(FIRST)
    assert (reply["type"], reply["message"]) == ("QUESTION", "몇 팩을 살까요?")
    assert reply["data"] == {"options": ["3팩", "6팩", "12팩"]}

    state = saved(reply)
    assert state.request.request_id == reply["request_id"]
    assert state.request.request_version == 1
    assert state.request.missing_fields == ["quantity", "sheets_per_pack"]
    assert state.question_count == 1
    assert state.evidence == {
        "product_name": "물티슈",
        "max_budget": "2만 원 안으로",
        "fragrance": "무향",
    }


def test_typed_answer_confirms_request():
    first = say(FIRST)
    reply = say(ANSWER, first)
    assert reply == {
        "session_id": first["session_id"],
        "request_id": first["request_id"],
        "type": "CONFIRMED",
        "message": CONFIRMED,
        "data": None,
    }
    # 인계서 5.3절의 Request. 식별자는 서버가 발급한 값이다.
    assert saved(reply).request.model_dump() == {
        "request_id": first["request_id"],
        "request_version": 2,
        "user_id": load_session(first["session_id"]).user_id,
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
    assert load_session(first["session_id"]).current_question is None


def test_button_asks_second_question_without_extractor(extractor):
    first = say(FIRST)
    second = say("6팩", first)
    assert (second["type"], second["message"]) == ("QUESTION", "몇 매짜리로 찾을까요?")
    assert second["data"] == {"options": ["70매", "80매", "100매"]}
    assert extractor.messages == [FIRST]

    state = saved(second)
    assert state.question_count == 2
    assert state.request.request_version == 2
    request = state.request
    assert (request.quantity, request.unit, request.quantity_condition) == (
        6,
        "팩",
        "EXACT",
    )
    assert state.evidence["quantity"] == "6팩"


def test_buttons_alone_confirm_request(extractor):
    reply = say("80매", say("6팩", say(FIRST)))
    assert (reply["type"], reply["message"]) == ("CONFIRMED", CONFIRMED)
    assert extractor.messages == [FIRST]
    state = saved(reply)
    assert state.request.request_version == 3
    assert state.evidence["sheets_per_pack"] == "80매"


def test_old_button_is_not_applied(extractor):
    """지난 질문의 버튼 글자는 현재 질문의 선택지가 아니므로 추출기로 보낸다."""
    second = say("6팩", say(FIRST))
    before = saved(second)
    assert say("3팩", second)["type"] == "NOTICE"
    assert extractor.messages == [FIRST, "3팩"]
    assert saved(second) == before


def test_same_answer_does_not_raise_version():
    reply = say(ANSWER, say(ANSWER, say(FIRST)))
    assert reply["type"] == "CONFIRMED"
    assert saved(reply).request.request_version == 2


def test_unknown_message_keeps_conditions_and_question(caplog):
    first = say(FIRST)
    before = load_session(first["session_id"])
    reply = say("비밀 문장", first)
    assert (reply["type"], reply["data"]) == ("NOTICE", None)
    assert reply["request_id"] == first["request_id"]
    assert load_session(first["session_id"]) == before
    # 사유 코드는 남기고, 세션 ID와 사용자의 말은 남기지 않는다.
    assert "MODEL_ERROR" in caplog.text
    assert first["session_id"] not in caplog.text
    assert "비밀 문장" not in caplog.text
    # 안내 뒤에도 버튼이 그대로 동작한다.
    assert say("6팩", reply)["message"] == "몇 매짜리로 찾을까요?"


def test_unknown_first_message_still_opens_session():
    reply = say("안녕")
    assert (reply["type"], reply["request_id"]) == ("NOTICE", None)
    assert say(FIRST, reply)["session_id"] == reply["session_id"]


def test_answer_without_request_asks_product():
    reply = say(ANSWER)
    assert (reply["type"], reply["message"]) == (
        "QUESTION",
        "어떤 상품을 찾으세요? 예산이 있으면 함께 알려 주세요.",
    )
    assert reply["data"] is None
    assert saved(reply).request.missing_fields == ["product_name"]


def test_new_request_does_not_change_previous_one():
    first = say(FIRST)
    second = say(FIRST, say(ANSWER, first))
    assert second["request_id"] != first["request_id"]
    session = load_session(first["session_id"])
    assert session.current_purchase_id == second["request_id"]
    assert session.requests[first["request_id"]].request.quantity == 6
    assert session.requests[second["request_id"]].request.quantity is None


def test_server_decides_which_request_to_change():
    """화면이 예전 request_id를 보내도 현재 구매 요청을 고친다."""
    first = say(FIRST)
    second = say(FIRST, first)
    reply = say("6팩", first)
    assert reply["request_id"] == second["request_id"]
    session = load_session(first["session_id"])
    assert session.requests[first["request_id"]].request.quantity is None


def test_conversations_do_not_mix():
    one, other = say(FIRST), say(FIRST)
    say(ANSWER, one)
    assert saved(one).request.quantity == 6
    assert saved(other).request.quantity is None


def test_rejects_request_of_another_conversation():
    one, other = say(FIRST), say(FIRST)
    before = load_session(one["session_id"])
    for session_id in (one["session_id"], None):
        body = {"session_id": session_id, "request_id": other["request_id"]}
        response = client.post("/chat", json={**body, "message": ANSWER})
        assert response.status_code == 404
    assert load_session(one["session_id"]) == before


def test_value_without_real_quote_is_not_used(extractor, monkeypatch):
    """모델이 사용자가 하지 않은 말을 근거로 대면 그 값을 쓰지 않는다."""
    result = extractor.extract(FIRST, None, None)
    for item in result.evidence:
        if item.field == "max_budget":
            item.quote = "5만 원 안으로"
    result.max_budget = 50000
    result.quantity = 99
    result.evidence.append(Evidence(field="quantity", quote="99팩"))
    monkeypatch.setattr(extractor, "extract", lambda *args: result)

    request = saved(say(FIRST)).request
    assert (request.product_name, request.max_budget, request.quantity) == (
        "물티슈",
        None,
        None,
    )


# --- T03: 규격을 답하지 않으면 보류한다 ---


def test_t03_holds_request_without_required_spec(extractor, caplog):
    first = say("물티슈 사 줘")
    assert first["message"] == "몇 팩을 살까요? 예산이 있으면 함께 알려 주세요."
    assert first["data"] == {"options": ["3팩", "6팩", "12팩"]}

    second = say("10팩", first)  # 수량은 버튼이 아니라 직접 입력한다
    assert second["message"] == "몇 매짜리로 찾을까요?"  # 예산은 다시 묻지 않는다
    assert saved(second).question_count == 2
    before = saved(second)

    for _ in range(2):
        held = say("잘 모르겠어", second)
        assert (held["type"], held["data"]) == ("NOTICE", None)
        assert "매수" in held["message"]
        assert saved(held) == before  # 더 묻지 않고, 추측해서 채우지도 않는다
    assert "MISSING_INFO" in caplog.text

    # 보류한 뒤에도 매수를 직접 입력하면 이어서 확정한다.
    done = say("80매", held)
    assert done["type"] == "CONFIRMED"
    assert done["message"] == "물티슈 80매짜리 정확히 10팩을 찾아볼게요."


def test_t03_continues_when_user_does_not_care():
    reply = say("매수는 상관없어", say("10팩", say("물티슈 사 줘")))
    assert reply["type"] == "CONFIRMED"
    assert "매수는 상관없이" in reply["message"]
    state = saved(reply)
    assert state.request.waived_fields == ["sheets_per_pack"]
    assert state.request.missing_fields == []
    assert state.evidence["sheets_per_pack"] == "매수는 상관없어"


def test_question_limit_counts_per_request():
    first = say("잘 모르겠어", say("10팩", say("물티슈 사 줘")))
    reply = say("물티슈 사 줘", say("잘 모르겠어", first))
    assert reply["type"] == "QUESTION"
    assert saved(reply).question_count == 1


def test_old_quantity_button_is_not_applied_while_on_hold():
    """두 번째 질문까지 수량을 못 정한 뒤 정하면, 수량 버튼은 지난 질문의 것이 된다."""
    second = say("잘 모르겠어", say("물티슈 사 줘"))
    assert second["data"] == {"options": ["3팩", "6팩", "12팩"]}
    held = say("6팩", second)
    assert held["type"] == "NOTICE"
    assert say("3팩", held)["type"] == "NOTICE"
    assert saved(held).request.quantity == 6
    assert say("80매", held)["type"] == "CONFIRMED"


# --- T04: 모순을 설명하고 검색하지 않는다 ---


def test_t04_conflicting_budget_is_not_confirmed():
    confirmed = say(ANSWER, say(FIRST))
    reply = say("3만 원 이상, 최대 2만 원.", confirmed)
    assert reply["type"] == "QUESTION"
    assert "3만 원 이상" in reply["message"]
    assert "2만 원 이하" in reply["message"]
    # 고치기 전에는 무엇을 말해도 확정하지 않는다.
    for _ in range(3):
        assert say("잘 모르겠어", reply)["type"] == "QUESTION"
    assert saved(reply).question_count == 1  # 모순은 질문 횟수에 넣지 않는다

    fixed = say("최대 4만 원으로 바꿔 줘", reply)
    assert fixed["type"] == "CONFIRMED"
    assert "3만 원 이상 4만 원 이하" in fixed["message"]
    before, after = saved(reply), saved(fixed)
    assert after.request.request_version == 4
    assert (after.request.min_budget, after.request.max_budget) == (30000, 40000)
    # 예산 말고는 그대로다.
    assert after.request.required_options == {"fragrance": "무향", "sheets_per_pack": 80}
    assert after.request.quantity == before.request.quantity == 6


def test_t04_conflict_is_explained_before_missing_information():
    reply = say("3만 원 이상, 최대 2만 원.")
    assert "3만 원 이상" in reply["message"]
    fixed = say("최대 4만 원으로 바꿔 줘", reply)
    assert fixed["message"] == "어떤 상품을 몇 개 살까요?"
    request = saved(fixed).request
    assert (request.min_budget, request.max_budget) == (30000, 40000)


# --- 표준값 통일 ---


def test_color_is_standardized():
    reply = say("하얀색 마우스 1개 사 줘")
    assert reply["message"] == "화이트 마우스 정확히 1개를 찾아볼게요."
    state = saved(reply)
    assert state.request.required_options == {"color": "화이트"}
    assert state.evidence["color"] == "하얀색"  # 근거는 사용자가 쓴 말 그대로다


def test_wipes_are_confirmed_in_packs():
    reply = say("80매", say("물티슈 6개 사 줘"))
    assert reply["message"] == "물티슈 80매짜리 정확히 6팩을 찾아볼게요."
    assert saved(reply).request.unit == "팩"


# --- 확인할 수 없는 필수 조건 ---

TEXT_REQUEST = "무선 마우스 1개, 1600dpi 이상으로 사 줘"


def test_text_condition_is_asked_before_search(extractor):
    reply = say(TEXT_REQUEST)
    assert reply["type"] == "QUESTION"
    assert "'1600dpi 이상'" in reply["message"]
    assert reply["data"] == {"options": ["선호 조건으로 바꾸기"]}
    assert say("잘 모르겠어", reply)["data"] == reply["data"]

    done = say("선호 조건으로 바꾸기", reply)
    assert extractor.messages == [TEXT_REQUEST, "잘 모르겠어"]
    assert done["type"] == "CONFIRMED"
    assert "'1600dpi 이상' 조건은 맞는지 확인하지 못한 채" in done["message"]
    request = saved(done).request
    assert request.required_options == {"connection_type": "무선"}
    assert request.preferred_options == {"text": ["1600dpi 이상"]}


def test_text_condition_can_become_exact_value():
    done = say("1600dpi로 해 줘", say(TEXT_REQUEST))
    assert done["message"] == "무선 마우스 1600dpi짜리 정확히 1개를 찾아볼게요."
    request = saved(done).request
    assert request.required_options == {"connection_type": "무선", "dpi": 1600}
    assert request.preferred_options == {}
