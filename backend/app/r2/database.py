"""대화를 SQLite에 저장하고 불러온다."""

import sqlite3
from contextlib import closing

from app.r2.config import database_path
from app.r2.models import Session


def _connect() -> sqlite3.Connection:
    """처음 쓰는 시점에 DB를 만든다. 배포 검사는 읽기 전용이라 import할 때 만들면 안 된다."""
    path = database_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.execute(
        "CREATE TABLE IF NOT EXISTS sessions "
        "(session_id TEXT PRIMARY KEY, data TEXT NOT NULL)"
    )
    return connection


def load_session(session_id: str) -> Session | None:
    """저장된 대화를 돌려준다. 없으면 None이다."""
    with closing(_connect()) as connection:
        row = connection.execute(
            "SELECT data FROM sessions WHERE session_id = ?", (session_id,)
        ).fetchone()
    return Session.model_validate_json(row[0]) if row else None


def save_session(session: Session) -> None:
    """대화 전체를 저장한다. 이미 있으면 덮어쓴다."""
    with closing(_connect()) as connection, connection:
        connection.execute(
            "INSERT INTO sessions (session_id, data) VALUES (?, ?) "
            "ON CONFLICT (session_id) DO UPDATE SET data = excluded.data",
            (session.session_id, session.model_dump_json()),
        )
