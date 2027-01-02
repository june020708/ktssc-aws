"""R2의 API 주소와 한 번의 대화 흐름을 제어한다."""

import json
import logging
from typing import Annotated

from fastapi import APIRouter, Body, Depends, HTTPException

from app.r2 import rules
from app.r2.auth import create_session
from app.r2.database import load_session, save_session
from app.r2.extractor import (
    FAKE_MESSAGES,
    ExtractionError,
    Extractor,
    get_extractor,
)
from app.r2.models import (
    CHAT_REQUEST_EXAMPLES,
    CHAT_RESPONSE_EXAMPLES,
    ChatRequest,
    ChatResponse,
    ConfirmedResponse,
    ErrorResponse,
    NoticeReason,
    NoticeResponse,
    QuestionData,
    QuestionResponse,
    RequestState,
    Session,
)

CHAT_DESCRIPTION = f"""`session_id`가 null이면 새로 발급하고, 있으면 저장된 대화를 이어 간다.

예시의 `SES1`과 `REQ1`은 설명용이다. 직전 응답으로 받은 값을 넣어야 하며, 그대로 보내면 404가 온다.

**아직 가짜 추출기를 쓴다.** 선택지 버튼은 모두 동작하지만, 직접 입력은 아래 문장만 이해한다.
다른 말에는 `NOTICE`를 돌려준다.

{"".join(f"- {message}{chr(10)}" for message in FAKE_MESSAGES)}"""

logger = logging.getLogger(__name__)
router = APIRouter(tags=["R2 대화"])


def _docs_examples(examples: dict) -> dict:
    """예시를 JSON 글자로 바꾼다. 객체로 넘기면 FastAPI가 /docs에서 null인 키를 지운다."""
    return {
        name: {
            **example,
            "value": json.dumps(example["value"], ensure_ascii=False, indent=2),
        }
        for name, example in examples.items()
    }


@router.post(
    "/chat",
    summary="사용자의 말을 받아 다음 응답을 돌려준다",
    description=CHAT_DESCRIPTION,
    response_model=ChatResponse,
    responses={
        200: {
            "content": {
                "application/json": {"examples": _docs_examples(CHAT_RESPONSE_EXAMPLES)}
            }
        },
        404: {
            "model": ErrorResponse,
            "description": "서버가 발급하지 않은 session_id이거나 그 대화의 request_id가 아니다",
        },
    },
)
def chat(
    body: Annotated[
        ChatRequest, Body(openapi_examples=_docs_examples(CHAT_REQUEST_EXAMPLES))
    ],
    extractor: Annotated[Extractor, Depends(get_extractor)],
) -> QuestionResponse | ConfirmedResponse | NoticeResponse:
    session = _open_session(body)
    option = rules.pick_option(session.current_question, body.message)
    if option is not None:
        # 선택지 버튼은 저장해 둔 값으로 처리하고 추출기를 부르지 않는다.
        _change_request(session, option.values, rules.option_evidence(option))
    else:
        try:
            _apply_message(session, body.message, extractor)
        except ExtractionError:
            # 기존 조건과 현재 질문은 그대로 둔다.
            save_session(session)
            return _notice(
                session,
                "MODEL_ERROR",
                "말씀을 이해하지 못했어요. 조건은 그대로 두었으니 다시 한번 말씀해 주세요.",
            )
    response = _next_response(session)
    save_session(session)
    return response


def _open_session(body: ChatRequest) -> Session:
    session = load_session(body.session_id) if body.session_id else create_session()
    if session is None or (body.request_id and body.request_id not in session.requests):
        raise HTTPException(
            404,
            "대화를 찾을 수 없어요. "
            "session_id와 request_id를 null로 보내 새로 시작해 주세요.",
        )
    return session


def _apply_message(session: Session, message: str, extractor: Extractor) -> None:
    """직접 입력한 말을 추출해 새 요청을 만들거나 현재 구매 요청을 고친다."""
    current = session.requests.get(session.current_purchase_id)
    question = session.current_question
    extraction = extractor.extract(
        message, current and current.request, question and question.message
    )
    if extraction.action not in ("NEW_REQUEST", "ANSWER", "MODIFY"):
        raise NotImplementedError(f"아직 처리하지 않는 행동: {extraction.action}")

    changes, evidence = rules.read_changes(extraction, message)
    if current is not None and extraction.action != "NEW_REQUEST":
        _change_request(session, changes, evidence)
        return
    request = rules.new_request(
        session.user_id, extraction.intent or "PURCHASE", changes
    )
    session.requests[request.request_id] = RequestState(
        request=request, evidence=evidence
    )
    session.current_purchase_id = request.request_id


def _change_request(session: Session, changes: dict, evidence: dict[str, str]) -> None:
    """화면이 보낸 request_id가 아니라 저장된 현재 구매 요청을 고친다."""
    state = session.requests[session.current_purchase_id]
    state.request = rules.update_request(state.request, changes)
    state.evidence.update(evidence)


def _next_response(
    session: Session,
) -> QuestionResponse | ConfirmedResponse | NoticeResponse:
    """모순, 빠진 조건, 확인할 수 없는 조건 순서로 묻고, 물을 것이 없으면 확정한다.

    질문 횟수는 빠진 조건을 물을 때만 센다. 모순과 확인할 수 없는 조건은 풀리기 전에는
    검색할 수 없으므로 횟수와 상관없이 알린다.
    """
    state = session.requests[session.current_purchase_id]
    request = state.request
    question = rules.conflict_question(request)
    if question is None and request.missing_fields:
        question = rules.missing_question(request)
        if state.question_count >= rules.MAX_QUESTIONS:
            # 더 묻지 않지만, 선택지와 같은 글자를 직접 입력하면 처리할 수 있게 남겨 둔다.
            session.current_question = question
            return _notice(session, "MISSING_INFO", rules.missing_message(request))
        state.question_count += 1
    if question is None:
        question = rules.text_question(request)
    if question is None:
        session.current_question = None
        return ConfirmedResponse(
            session_id=session.session_id,
            request_id=request.request_id,
            type="CONFIRMED",
            message=rules.confirm_message(request),
            data=None,
        )

    if rules.should_ask_budget(state):
        question.message += " 예산이 있으면 함께 알려 주세요."
        state.budget_asked = True
    session.current_question = question
    labels = [option.label for option in question.options]
    return QuestionResponse(
        session_id=session.session_id,
        request_id=request.request_id,
        type="QUESTION",
        message=question.message,
        data=QuestionData(options=labels) if labels else None,
    )


def _notice(session: Session, reason: NoticeReason, message: str) -> NoticeResponse:
    """안내 사유를 기록한다. 세션 ID와 사용자의 말은 기록하지 않는다."""
    logger.warning("NOTICE %s request_id=%s", reason, session.current_purchase_id)
    return NoticeResponse(
        session_id=session.session_id,
        request_id=session.current_purchase_id,
        type="NOTICE",
        message=message,
        data=None,
    )
