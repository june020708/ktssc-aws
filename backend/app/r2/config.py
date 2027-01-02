"""환경 변수와 설정값을 읽는다."""

import os
from pathlib import Path

# 저장소 루트의 .local/r2.db. 루트의 .gitignore가 제외하는 위치다.
DEFAULT_DATABASE_PATH = Path(__file__).resolve().parents[3] / ".local" / "r2.db"


def database_path() -> Path:
    return Path(os.environ.get("R2_DB_PATH") or DEFAULT_DATABASE_PATH)
