"""세션 ID를 발급하고 데모 사용자와 연결한다."""

import secrets

from app.r2.models import Session


def create_session() -> Session:
    """로그인이 없으므로 세션마다 데모 사용자를 새로 만든다. 두 값은 서로 짐작할 수 없다."""
    return Session(
        session_id=secrets.token_urlsafe(32),
        user_id=f"U-{secrets.token_urlsafe(16)}",
    )
