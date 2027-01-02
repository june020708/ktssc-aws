"""조건을 합치고, 빠진 조건을 찾고, 질문과 확인 문장을 만든다."""

import re
import secrets

from app.r2.models import (
    OPTION_TYPES,
    STANDARD_VALUES,
    Extraction,
    Intent,
    Request,
    RequestState,
    SavedOption,
    SavedQuestion,
)

# 빠진 조건은 최대 두 번만 묻는다. 그다음부터는 안내만 하고 직접 입력을 기다린다.
MAX_QUESTIONS = 2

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

# 안내 문장에 쓸 조건 이름
FIELD_LABELS = {
    "product_name": "상품",
    "quantity": "수량",
    "min_budget": "최소 예산",
    "max_budget": "최대 예산",
    "sheets_per_pack": "매수",
    "fragrance": "향",
    "eco_friendly": "친환경 여부",
    "volume_ml": "용량",
    "weight_g": "무게",
    "food_type": "식품 종류",
    "model": "모델",
    "color": "색상",
    "connection_type": "연결 방식",
    "bluetooth": "블루투스 여부",
    "dpi": "DPI",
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
BUDGET_FIELDS = ("min_budget", "max_budget")
# "상관없다"고 할 수 있는 조건. 상품과 수량은 없으면 살 수 없으므로 받지 않는다.
WAIVABLE_FIELDS = {*BUDGET_FIELDS, *OPTION_TYPES}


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
            changes[field] = _standard(field, value)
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

    # 상관없다거나 빼 달라는 말도 근거가 있어야 한다. 값을 새로 말했으면 그 값을 쓴다.
    waived = [
        name
        for name in extraction.waived_fields
        if name in WAIVABLE_FIELDS and name in quotes and name not in evidence
    ]
    if waived:
        changes["waived_fields"] = waived
        evidence.update({name: quotes[name] for name in waived})
    removed = [name for name in extraction.removed_fields if name in quotes]
    if removed:
        changes["removed_fields"] = removed
    return changes, evidence


def _is_blank(value: str | int | bool | None) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())


def _standard(field: str, value: str | int | bool) -> str | int | bool:
    """같은 뜻의 말을 표준값으로 바꾼다. 목록에 없으면 말한 그대로 둔다."""
    if not isinstance(value, str):
        return value
    word = "".join(value.split()).casefold()
    for standard, same in STANDARD_VALUES.get(field, {}).items():
        if word == standard or word in same:
            return standard
    return value.strip()


def _typed_value(key: str, value: str | int | bool) -> str | int | bool | None:
    """목록에 있는 사양이고 자료형이 맞을 때만 값을 돌려준다. "80매"는 80으로 바꾼다."""
    expected = OPTION_TYPES.get(key)
    if expected is int and isinstance(value, str):
        unit = re.escape(NUMBER_UNITS.get(key, ""))
        number = re.fullmatch(rf"(\d[\d,]*)\s*(?:{unit})?", value.strip(), re.I)
        if number:
            return int(number[1].replace(",", ""))
    if expected is str:
        value = _standard(key, value)
        # R3는 연결 방식이 유선이나 무선이 아니면 요청 전체를 거절한다.
        if key == "connection_type" and value not in STANDARD_VALUES[key]:
            return None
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
    waived = changes.get("waived_fields", [])
    for name in waived:
        _clear(data, name)
    # 지금은 확인할 수 없는 text 조건만 뺀다. 다른 조건을 없애는 것은 5단계에서 만든다.
    for phrase in changes.get("removed_fields", []):
        _clear_text(data, phrase)

    given = {name: changes[name] for name in CONDITION_FIELDS if name in changes}
    data.update(given)
    for group in OPTION_FIELDS.values():
        for key, value in changes.get(group, {}).items():
            given[key] = value
            if key != "text":
                _clear(data, key)
                data[group][key] = value
                continue
            for phrase in value:
                if phrase not in data[group].get("text", []):
                    _clear_text(data, phrase)
                    data[group].setdefault("text", []).append(phrase)

    # 상관없다고 했다가 값을 말하면 그 값을 따른다.
    names = dict.fromkeys([*data["waived_fields"], *waived])
    data["waived_fields"] = [name for name in names if name not in given]
    # 팩으로 파는 물티슈를 "6개"라고 하면 6팩으로 본다.
    if data["unit"] == DEFAULT_RULE["unit"]:
        data["unit"] = _product_rule(data["product_name"])["unit"]

    merged = Request.model_validate(data)
    merged.missing_fields = _find_missing(merged)
    return merged


def _clear(data: dict, name: str) -> None:
    """예산이나 사양 하나를 지운다. 사양이 필수와 선호에 함께 남지 않게 둘 다 지운다."""
    if name in BUDGET_FIELDS:
        data.pop(name, None)
    for group in OPTION_FIELDS.values():
        data[group].pop(name, None)


def _clear_text(data: dict, phrase: str) -> None:
    for group in OPTION_FIELDS.values():
        left = [text for text in data[group].pop("text", []) if text != phrase]
        if left:
            data[group]["text"] = left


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
        known = {*request.required_options, *request.waived_fields}
        missing += [key for key in specs if key not in known]
    return missing


# --- 질문 ---


def conflict_question(request: Request) -> SavedQuestion | None:
    """함께 만족할 수 없는 조건을 설명하고 다시 묻는다. 모순이 없으면 None이다."""
    low, high = request.min_budget, request.max_budget
    if low is None or high is None or low <= high:
        return None
    return SavedQuestion(
        message=f"예산이 {_won(low)} 이상이면서 {_won(high)} 이하일 수는 없어요. "
        "예산을 다시 알려 주세요."
    )


def text_question(request: Request) -> SavedQuestion | None:
    """상품 정보로 확인할 수 없는 필수 조건을 하나씩 알리고 어떻게 바꿀지 묻는다."""
    phrases = request.required_options.get("text")
    if not phrases:
        return None
    return SavedQuestion(
        message=f"'{phrases[0]}' 조건은 상품 정보로 확인할 수 없어요. "
        "정확한 값으로 알려 주시거나, 확인하지 않아도 되면 선호 조건으로 바꿔 주세요.",
        options=[
            SavedOption(
                label="선호 조건으로 바꾸기",
                values={"preferred_options": {"text": [phrases[0]]}},
            )
        ],
    )


def should_ask_budget(state: RequestState) -> bool:
    """예산은 혼자 묻지 않고, 모를 때 다른 질문과 함께 한 번만 묻는다."""
    request = state.request
    known = any(getattr(request, name) is not None for name in BUDGET_FIELDS)
    waived = any(name in request.waived_fields for name in BUDGET_FIELDS)
    return not (known or waived or state.budget_asked)


def missing_message(request: Request) -> str:
    names = ", ".join(_label(name) for name in request.missing_fields)
    return (
        f"아직 {_with_particle(names, '을', '를')} 몰라서 찾을 수 없어요. "
        "직접 입력해 주시면 이어서 찾아볼게요."
    )


def missing_question(request: Request) -> SavedQuestion:
    """빠진 조건 중 먼저 물을 것을 묻는다. 상품과 수량이 정해진 뒤에 규격을 묻는다."""
    field = request.missing_fields[0]
    if field == "product_name":
        if "quantity" in request.missing_fields:
            return SavedQuestion(message="어떤 상품을 몇 개 살까요?")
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

    preferred = dict(request.preferred_options)
    unchecked = preferred.pop("text", None)
    if preferred:
        wishes = ", ".join(_option_text(k, v) for k, v in preferred.items())
        sentence += f" 가능하면 {wishes} 상품을 먼저 볼게요."
    if unchecked:
        # R3는 선호 조건의 text를 순위에 반영하지 않으므로 먼저 보겠다고 말하지 않는다.
        phrases = _option_text("text", unchecked)
        sentence += f" {phrases} 조건은 맞는지 확인하지 못한 채 찾아요."
    if request.waived_fields:
        names = ", ".join(_label(name) for name in request.waived_fields)
        sentence += f" {_with_particle(names, '은', '는')} 상관없이 볼게요."
    if request.sort_by == "LOWEST_PRICE":
        sentence += " 가격이 낮은 순서로 볼게요."
    return sentence


def _label(name: str) -> str:
    return FIELD_LABELS.get(name, name)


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
