"""입출력 형식, 서버에 저장하는 형식, 허용값을 정의한다."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, JsonValue, field_validator


class StrictModel(BaseModel):
    """정의하지 않은 키를 거절한다."""

    model_config = ConfigDict(extra="forbid")


# --- 요청: POST /chat ---


class ChatRequest(StrictModel):
    session_id: str | None = Field(
        default=None,
        min_length=1,
        description="대화 세션. 첫 요청은 null, 그다음부터는 응답으로 받은 값을 보낸다",
    )
    request_id: str | None = Field(
        default=None, min_length=1, description="현재 요청. 첫 요청은 null"
    )
    # 근거 대조와 선택지 비교에 원문이 필요하므로 앞뒤 공백을 지우지 않는다.
    message: str = Field(
        pattern=r"\S",
        description="사용자가 쓴 말. 선택지 버튼을 누르면 버튼의 글자를 그대로 보낸다. "
        "비어 있거나 공백뿐이면 거절한다",
    )


# --- 응답: 모든 응답은 같은 다섯 개 키를 쓰고 type으로 구분한다 ---

# 화면 상태가 바뀌어야 하는 안내만 화면에 코드를 보낸다.
NoticeCode = Literal["WITHDRAWN", "NO_MATCH", "ALL_REJECTED", "SEARCH_ERROR"]


class QuestionData(StrictModel):
    options: list[str] = Field(min_length=1, description="선택지 버튼에 쓸 글자")


class ComparisonItem(StrictModel):
    quote_id: str
    seller: str
    name: str
    detail: str
    total_price: int = Field(description="배송비와 할인을 반영한 총액(원)")


class ComparisonData(StrictModel):
    items: list[ComparisonItem]


class NoticeData(StrictModel):
    code: NoticeCode


class BaseResponse(StrictModel):
    session_id: str = Field(description="대화 세션. 서버가 발급한다")
    request_id: str | None = Field(
        description="현재 요청. 아직 구매·비교 요청이 없으면 null"
    )
    type: str = Field(description="응답 종류")
    message: str = Field(description="사용자에게 보여 줄 문장")


class QuestionResponse(BaseResponse):
    """정보가 부족하거나 모순될 때. 선택지가 없으면 data가 null이다."""

    type: Literal["QUESTION"]
    data: QuestionData | None


class ConfirmedResponse(BaseResponse):
    """조건이 확정됐을 때."""

    type: Literal["CONFIRMED"]
    data: None


class ComparisonResponse(BaseResponse):
    """가격 비교 결과를 보여 줄 때. /chat이 아니라 상품 검색의 응답이다."""

    type: Literal["COMPARISON"]
    data: ComparisonData


class NoticeResponse(BaseResponse):
    """그 밖의 안내. 화면 상태가 바뀌어야 할 때만 data에 code가 있다."""

    type: Literal["NOTICE"]
    data: NoticeData | None


ChatResponse = Annotated[
    QuestionResponse | ConfirmedResponse | NoticeResponse,
    Field(discriminator="type"),
]


class ErrorResponse(BaseModel):
    detail: str = Field(description="거절한 이유")


# --- R3·R4에 넘기는 값: Request ---

Options = dict[str, str | int | bool | list[str]]


class Request(StrictModel):
    """구매·비교 조건. 모르는 값도 저장해야 하므로 누락과 모순은 여기서 검사하지 않는다."""

    request_id: str
    request_version: int = Field(ge=1)
    user_id: str
    intent: Literal["PURCHASE", "COMPARE"]
    product_name: str | None = None
    quantity: int | None = Field(default=None, ge=1)
    unit: str | None = None
    quantity_condition: Literal["EXACT", "MIN", "MAX"] | None = None
    # 예산은 말하지 않았으면 null로 두지 않고 키를 생략한다.
    min_budget: int | None = Field(
        default=None, ge=0, exclude_if=lambda value: value is None
    )
    max_budget: int | None = Field(
        default=None, ge=0, exclude_if=lambda value: value is None
    )
    include_shipping: bool = True
    required_options: Options = Field(default_factory=dict)
    preferred_options: Options = Field(default_factory=dict)
    sort_by: Literal["PREFERENCE", "LOWEST_PRICE"] = "PREFERENCE"
    missing_fields: list[str] = Field(default_factory=list)
    waived_fields: list[str] = Field(default_factory=list)

    @field_validator("required_options", "preferred_options")
    @classmethod
    def only_text_is_list(cls, options: Options) -> Options:
        for key, value in options.items():
            if isinstance(value, list) != (key == "text"):
                raise ValueError("문자열 목록은 text에만 쓰고, text는 항상 목록이다")
        return options


# --- 서버에만 저장하는 대화 상태 ---


class SavedOption(StrictModel):
    label: str = Field(description="버튼의 글자. message와 정확히 같은지 비교한다")
    values: dict[str, JsonValue] = Field(description="이 선택지를 고르면 정해지는 값")


class SavedQuestion(StrictModel):
    message: str
    options: list[SavedOption] = Field(default_factory=list)


class RequestState(StrictModel):
    """요청 하나와 그 요청을 만들며 쌓인 기록."""

    request: Request
    evidence: dict[str, str] = Field(
        default_factory=dict, description="조건 이름과 근거가 된 사용자의 표현"
    )
    question_count: int = Field(default=0, ge=0)
    budget_asked: bool = False
    withdrawn: bool = False


class Session(StrictModel):
    """대화 하나의 전체 상태. 요청이 생기기 전에도 물을 수 있어 현재 질문은 여기에 둔다."""

    session_id: str
    user_id: str
    requests: dict[str, RequestState] = Field(default_factory=dict)
    current_purchase_id: str | None = Field(
        default=None, description="현재 구매 요청의 request_id"
    )
    current_question: SavedQuestion | None = None


# --- /docs에 보여 줄 예시 ---

CHAT_REQUEST_EXAMPLES = {
    "first": {
        "summary": "첫 요청",
        "value": {
            "session_id": None,
            "request_id": None,
            "message": "무향 물티슈를 2만 원 안으로 사 줘",
        },
    },
    "answer": {
        "summary": "질문에 직접 입력으로 답하기",
        "value": {
            "session_id": "SES1",
            "request_id": "REQ1",
            "message": "80매짜리 정확히 6팩",
        },
    },
    "button": {
        "summary": "선택지 버튼 누르기",
        "value": {"session_id": "SES1", "request_id": "REQ1", "message": "6팩"},
    },
}

CHAT_RESPONSE_EXAMPLES = {
    "QUESTION": {
        "summary": "QUESTION: 정보가 부족할 때",
        "value": {
            "session_id": "SES1",
            "request_id": "REQ1",
            "type": "QUESTION",
            "message": "몇 팩을 살까요?",
            "data": {"options": ["3팩", "6팩", "12팩"]},
        },
    },
    "CONFIRMED": {
        "summary": "CONFIRMED: 조건이 확정됐을 때",
        "value": {
            "session_id": "SES1",
            "request_id": "REQ1",
            "type": "CONFIRMED",
            "message": "무향 물티슈 80매짜리 정확히 6팩을 "
            "배송비 포함 2만 원 이하로 찾아볼게요.",
            "data": None,
        },
    },
    "NOTICE": {
        "summary": "NOTICE: 안내만 할 때",
        "value": {
            "session_id": "SES1",
            "request_id": None,
            "type": "NOTICE",
            "message": "상품 구매와 가격 비교만 도와드릴 수 있어요.",
            "data": None,
        },
    },
    "NOTICE_WITH_CODE": {
        "summary": "NOTICE: 화면 상태가 바뀌어야 할 때",
        "value": {
            "session_id": "SES1",
            "request_id": "REQ1",
            "type": "NOTICE",
            "message": "구매 요청을 철회했어요.",
            "data": {"code": "WITHDRAWN"},
        },
    },
}
