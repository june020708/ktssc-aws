"""모든 테스트가 개발용 DB 대신 임시 DB를 쓰게 한다."""

import pytest


@pytest.fixture(autouse=True)
def database_file(tmp_path, monkeypatch):
    path = tmp_path / "data" / "test.db"
    monkeypatch.setenv("R2_DB_PATH", str(path))
    return path
