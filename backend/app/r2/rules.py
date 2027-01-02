"""조건을 합치고, 빠진 조건을 찾고, 질문과 확인 문장을 만든다."""

import re
import secrets

from app.r2.models import (
    OPTION_TYPES,
    Extraction,
    Intent,
    Request,
    SavedOption,
    SavedQuestion,
)

# 상품 종류별 기준. 필수 규격이 있는 상품이 늘어나면 여기에 추가한다.
PRODUCT_RULES = {
    "물티슈": {"unit": "팩", "quantities": (3, 6, 12), "specs": ("sheets_per_pack",)},
}
DEFAULT_RULE = {"unit": "개", "quantities": (1, 2, 3), "specs": ()}

# 필수 규격을 물을 때 쓰는 문장과 선택지
SPEC_QUESTIONS = {"sheets_per_pack": ("몇 매짜리로 찾을까요?", (70, 80, 100))}

# 숫자 사양의 단위
NUMBER_UNITS = {"sheets_per_pack": "매", "volume_ml": "ml", "weight_g": "g", "dpi": "dpi"}

# 참/거짓 사양을 문장에 쓸 때의 표현(참, 거짓)
BOOL_TEXTS = {
    "bluetooth": ("블루투스", "블루투스가 아닌"),
    "eco_friendly": ("친환경", "친환경이 아닌"),
}

CONDITION_FIELDS = (
    "product_name",
    "quantity",
    "unit",
    "quantity_condition",
    "min_budget",
    "max_budget",
    "include_shipping",
    "sort_by",
)
OPTION_FIELDS = {"REQUIRED": "required_options", "PREFERRED": "preferred_options"}


# --- 추출 결과 확인 ---


def read_changes(extraction: Extraction, message: str) -> tuple[dict, dict[str, str]]:
    """근거가 이번 말에 실제로 있는 값만 골라 바뀐 조건과 근거를 돌려준다.

    바뀐 조건은 Request의 일부와 같은 모양이다. 근거가 없는 값은 모르는 것으로 보고 버린다.
    """
    quotes = {
        item.field: item.quote
        for item in extraction.evidence
        if item.quote.strip() and item.quote in message
    }
    changes, evidence = {}, {}
    for field in CONDITION_FIELDS:
        value = getattr(extraction, field)
        if field in quotes and not _is_blank(value):
            changes[field] = value
            evidence[field] = quotes[field]

    for option in extraction.options:
        # text는 사용자의 표현을 그대로 담으므로 값 자체가 근거다.
        quote = option.value if option.key == "text" else quotes.get(option.key)
        if _is_blank(option.value) or not quote or str(quote) not in message:
            continue
        group = changes.setdefault(OPTION_FIELDS[option.strength], {})
        value = _typed_value(option.key, option.value)
        if value is None:
            group.setdefault("text", []).append(str(quote))
        else:
            group[option.key] = value
            evidence[option.key] = quote
    return changes, evidence


def _is_blank(value: str | int | bool | None) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _typed_value(key: str, value: str | int | bool) -> str | int | bool | None:
    """목록에 있는 사양이고 자료형이 맞을 때만 값을 돌려준다. "80매"는 80으로 바꾼다."""
    expected = OPTION_TYPES.get(key)
    if expected is int and isinstance(value, str):
        unit = re.escape(NUMBER_UNITS.get(key, ""))
        number = re.fullmatch(rf"(\d[\d,]*)\s*(?:{unit})?", value.strip(), re.I)
        if number:
            return int(number[1].replace(",", ""))
    return value if type(value) is expected else None


# --- 조건 합치기 ---


def new_request(user_id: str, intent: Intent, changes: dict) -> Request:
    blank = Request(
        request_id=f"REQ-{secrets.token_hex(8)}",
        request_version=1,
        user_id=user_id,
        intent=intent,
    )
    return _merge(blank, changes)


def update_request(request: Request, changes: dict) -> Request:
    """바뀐 조건만 합친다. 값이 실제로 달라졌을 때만 버전을 1 올린다."""
    merged = _merge(request, changes)
    if merged != request:
        merged.request_version += 1
    return merged


def _merge(request: Request, changes: dict) -> Request:
    data = request.model_dump()
    for field, value in changes.items():
        if field not in OPTION_FIELDS.values():
            data[field] = value
            continue
        for key, option in value.items():
            if key == "text":
                old = data[field].get("text", [])
                data[field]["text"] = [*old, *(t for t in option if t not in old)]
            else:
                # 같은 사양이 필수와 선호에 함께 남지 않게 한다.
                for group in OPTION_FIELDS.values():
                    data[group].pop(key, None)
                data[field][key] = option
    merged = Request.model_validate(data)
    merged.missing_fields = _find_missing(merged)
    return merged


def _product_rule(product_name: str | None) -> dict:
    # R3도 상품명에 종류가 들어 있는지로 필수 규격을 정한다.
    for kind, rule in PRODUCT_RULES.items():
        if kind in (product_name or ""):
            return rule
    return DEFAULT_RULE


def _find_missing(request: Request) -> list[str]:
    missing = [] if request.product_name else ["product_name"]
    if request.intent == "PURCHASE":
        if request.quantity is None:
            missing.append("quantity")
        specs = _product_rule(request.product_name)["specs"]
        missing += [key for key in specs if key not in request.required_options]
    return missing


# --- 질문 ---


def next_question(request: Request) -> SavedQuestion | None:
    """빠진 조건 중 먼저 물을 것 하나를 묻는다. 빠진 것이 없으면 None이다."""
    if not request.missing_fields:
        return None
    field = request.missing_fields[0]
    if field == "product_name":
        return SavedQuestion(message="어떤 상품을 찾으세요?")
    if field == "quantity":
        rule = _product_rule(request.product_name)
        unit = request.unit or rule["unit"]
        return SavedQuestion(
            message=f"몇 {_with_particle(unit, '을', '를')} 살까요?",
            options=[
                SavedOption(
                    label=f"{count}{unit}",
                    values={
                        "quantity": count,
                        "unit": unit,
                        "quantity_condition": "EXACT",
                    },
                )
                for count in rule["quantities"]
            ],
        )
    message, choices = SPEC_QUESTIONS[field]
    return SavedQuestion(
        message=message,
        options=[
            SavedOption(
                label=f"{choice}{NUMBER_UNITS[field]}",
                values={"required_options": {field: choice}},
            )
            for choice in choices
        ],
    )


def pick_option(question: SavedQuestion | None, message: str) -> SavedOption | None:
    """message가 현재 질문의 선택지와 정확히 같으면 그 선택지를 돌려준다."""
    options = question.options if question else []
    return next((option for option in options if option.label == message), None)


def option_evidence(option: SavedOption) -> dict[str, str]:
    """버튼으로 정한 조건의 근거는 버튼의 글자다."""
    evidence = {}
    for field, value in option.values.items():
        names = value if field in OPTION_FIELDS.values() else [field]
        evidence.update(dict.fromkeys(names, option.label))
    return evidence


# --- 확인 문장 ---


def confirm_message(request: Request) -> str:
    """저장된 조건을 빠짐없이 넣는다. 검색 전에 사용자가 조건을 확인하는 유일한 곳이다."""
    required = request.required_options
    words = [
        *(_option_text(k, v) for k, v in required.items() if k not in NUMBER_UNITS),
        request.product_name,
        *(_option_text(k, v) for k, v in required.items() if k in NUMBER_UNITS),
    ]
    if request.quantity is not None:
        unit = request.unit or _product_rule(request.product_name)["unit"]
        amount = f"{request.quantity}{unit}"
        words.append(
            {"EXACT": f"정확히 {amount}", "MIN": f"{amount} 이상", "MAX": f"{amount} 이하"}
            .get(request.quantity_condition, amount)
        )
    sentence = _with_particle(" ".join(words), "을", "를")

    shipping = "배송비 포함" if request.include_shipping else "배송비 제외"
    limits = []
    if request.min_budget is not None:
        limits.append(f"{_won(request.min_budget)} 이상")
    if request.max_budget is not None:
        limits.append(f"{_won(request.max_budget)} 이하")
    if limits:
        budget = _with_particle(" ".join(limits), "으로", "로")
        sentence += f" {shipping} {budget}"
    elif not request.include_shipping:
        sentence += f" {shipping} 금액으로"
    sentence += " 찾아볼게요."

    if request.preferred_options:
        wishes = ", ".join(
            _option_text(k, v) for k, v in request.preferred_options.items()
        )
        sentence += f" 가능하면 {wishes} 상품을 먼저 볼게요."
    if request.sort_by == "LOWEST_PRICE":
        sentence += " 가격이 낮은 순서로 볼게요."
    return sentence


def _option_text(key: str, value: str | int | bool | list[str]) -> str:
    if isinstance(value, list):
        return ", ".join(f"'{text}'" for text in value)
    if key in BOOL_TEXTS:
        return BOOL_TEXTS[key][0 if value else 1]
    if key in NUMBER_UNITS:
        return f"{value}{NUMBER_UNITS[key]}짜리"
    return value if isinstance(value, str) else f"{key} {value}"


def _won(amount: int) -> str:
    if amount and amount % 10000 == 0:
        return f"{amount // 10000:,}만 원"
    return f"{amount:,}원"


def _with_particle(text: str, with_final: str, without_final: str) -> str:
    """마지막 글자의 받침에 맞는 조사를 붙인다."""
    code = ord(text[-1]) - ord("가")
    if not 0 <= code <= ord("힣") - ord("가"):
        return f"{text}{with_final}({without_final})"
    return text + (with_final if code % 28 else without_final)
