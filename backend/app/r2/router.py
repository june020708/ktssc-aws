"""R2의 API 주소와 한 번의 대화 흐름을 제어한다."""

import json
from typing import Annotated

from fastapi import APIRouter, Body, HTTPException

from app.r2.auth import create_session
from app.r2.database import load_session, save_session
from app.r2.models import (
    CHAT_REQUEST_EXAMPLES,
    CHAT_RESPONSE_EXAMPLES,
    ChatRequest,
    ChatResponse,
    ErrorResponse,
    QuestionData,
    QuestionResponse,
)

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
    response_model=ChatResponse,
    responses={
        200: {
            "content": {
                "application/json": {"examples": _docs_examples(CHAT_RESPONSE_EXAMPLES)}
            }
        },
        404: {"model": ErrorResponse, "description": "서버가 발급하지 않은 session_id"},
    },
)
def chat(
    body: Annotated[
        ChatRequest, Body(openapi_examples=_docs_examples(CHAT_REQUEST_EXAMPLES))
    ],
) -> QuestionResponse:
    """`session_id`가 null이면 새로 발급하고, 있으면 저장된 대화를 이어 간다.

    **질문 내용은 아직 고정 응답이다.** `request_id`는 항상 `REQ1`이고, 받은 값은 확인하지 않는다.
    예시의 `SES1`은 설명용이므로 그대로 보내면 404가 온다.
    """
    if body.session_id is None:
        session = create_session()
        save_session(session)
    else:
        session = load_session(body.session_id)
        if session is None:
            raise HTTPException(
                404, "대화를 찾을 수 없어요. session_id를 null로 보내 새로 시작해 주세요."
            )
    return QuestionResponse(
        session_id=session.session_id,
        request_id="REQ1",
        type="QUESTION",
        message="몇 팩을 살까요?",
        data=QuestionData(options=["3팩", "6팩", "12팩"]),
    )
