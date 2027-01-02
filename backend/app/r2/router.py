"""R2의 API 주소와 한 번의 대화 흐름을 제어한다."""

import json
from typing import Annotated

from fastapi import APIRouter, Body

from app.r2.models import (
    CHAT_REQUEST_EXAMPLES,
    CHAT_RESPONSE_EXAMPLES,
    ChatRequest,
    ChatResponse,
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
        }
    },
)
def chat(
    body: Annotated[
        ChatRequest, Body(openapi_examples=_docs_examples(CHAT_REQUEST_EXAMPLES))
    ],
) -> QuestionResponse:
    """**1단계 고정 응답이다.** 입력 형식만 검사하고, 내용과 상관없이 같은 질문을 돌려준다."""
    return QuestionResponse(
        session_id="SES1",
        request_id="REQ1",
        type="QUESTION",
        message="몇 팩을 살까요?",
        data=QuestionData(options=["3팩", "6팩", "12팩"]),
    )
