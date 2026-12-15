import pytest

from app.services import permissions


@pytest.fixture(autouse=True)
def isolated_permissions_database(tmp_path, monkeypatch):

    monkeypatch.setattr(
        permissions,
        "DB_PATH",
        tmp_path / "permissions.sqlite3"
    )
