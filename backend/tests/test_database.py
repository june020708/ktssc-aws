"""대화 저장과 불러오기, 세션 발급을 시험한다."""

import subprocess
import sys
from pathlib import Path

from app.r2.auth import create_session
from app.r2.config import DEFAULT_DATABASE_PATH, database_path
from app.r2.database import load_session, save_session
from app.r2.models import (
    Request,
    RequestState,
    SavedOption,
    SavedQuestion,
    Session,
)


def full_session(session_id="SES1", product_name="물티슈"):
    """저장해야 하는 값을 모두 채운 대화."""
    purchase = Request(
        request_id="REQ1",
        request_version=3,
        user_id="U1",
        intent="PURCHASE",
        product_name=product_name,
        max_budget=20000,
        required_options={"fragrance": "무향"},
        missing_fields=["quantity"],
    )
    comparison = purchase.model_copy(
        update={"request_id": "REQ2", "request_version": 1, "intent": "COMPARE"}
    )
    return Session(
        session_id=session_id,
        user_id="U1",
        requests={
            "REQ1": RequestState(
                request=purchase,
                evidence={"product_name": product_name, "max_budget": "2만 원 안으로"},
                question_count=1,
                budget_asked=True,
            ),
            "REQ2": RequestState(request=comparison, withdrawn=True),
        },
        current_purchase_id="REQ1",
        current_question=SavedQuestion(
            message="몇 팩을 살까요?",
            options=[
                SavedOption(
                    label="6팩",
                    values={"quantity": 6, "unit": "팩", "quantity_condition": "EXACT"},
                )
            ],
        ),
    )


def test_everything_is_saved():
    session = full_session()
    save_session(session)
    assert load_session("SES1") == session


def test_saving_again_replaces_previous_state():
    session = full_session()
    save_session(session)
    session.requests["REQ1"].question_count = 2
    session.current_question = None
    save_session(session)
    assert load_session("SES1") == session


def test_sessions_do_not_mix():
    wipes, mouse = full_session("SES1", "물티슈"), full_session("SES2", "마우스")
    save_session(wipes)
    save_session(mouse)
    # 두 대화의 request_id가 같아도, 한쪽을 고쳐도 다른 쪽은 그대로다.
    wipes.requests["REQ1"].withdrawn = True
    save_session(wipes)
    assert load_session("SES1") == wipes
    assert load_session("SES2") == mouse


def test_unknown_session_is_none():
    save_session(full_session())
    assert load_session("SES9") is None
    assert load_session("' OR '1'='1") is None


def test_state_survives_restart():
    """다른 프로세스에서도 같은 내용을 읽는다. 서버를 껐다 켠 것과 같다."""
    session = full_session()
    save_session(session)
    code = (
        "from app.r2.database import load_session;"
        "print(ascii(load_session('SES1').model_dump_json()))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == ascii(session.model_dump_json())


def test_database_is_created_on_first_use(database_file):
    code = "import app.main"
    subprocess.run([sys.executable, "-c", code], check=True)
    assert not database_file.parent.exists()
    save_session(full_session())
    assert database_file.exists()


def test_database_path(monkeypatch, database_file):
    assert database_path() == database_file
    monkeypatch.delenv("R2_DB_PATH")
    assert database_path() == DEFAULT_DATABASE_PATH
    # backend/ 안에 두면 git에 올라가므로 저장소 루트에 둔다.
    root = Path(__file__).resolve().parents[2]
    assert DEFAULT_DATABASE_PATH == root / ".local" / "r2.db"


def test_session_id_is_unguessable():
    sessions = [create_session() for _ in range(100)]
    assert len({session.session_id for session in sessions}) == 100
    assert all(len(session.session_id) >= 43 for session in sessions)  # 32바이트


def test_each_session_has_its_own_user():
    # R4가 user_id로 다른 사람의 승인을 구분한다.
    sessions = [create_session() for _ in range(100)]
    assert len({session.user_id for session in sessions}) == 100
    for session in sessions:
        assert session.user_id not in session.session_id
        assert session.session_id not in session.user_id
