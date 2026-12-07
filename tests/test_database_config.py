import pytest
from sqlalchemy.engine import Engine

from backend.config import Settings
from backend import database, database_local


def test_settings_defaults():
    settings = Settings(
        _env_file=None,
        app_env="development",
        database_url=None,
    )
    assert settings.app_name == "GETMAN V1"


def test_missing_production_database_url(monkeypatch):
    monkeypatch.setattr(
        database,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            app_env="production",
            database_url=None,
        ),
    )

    with pytest.raises(RuntimeError, match="Database configuration unavailable"):
        database.create_database_engine()


def test_reject_unapproved_production_database_url(monkeypatch):
    monkeypatch.setattr(
        database,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            app_env="production",
            database_url=(
                "mysql+pymysql://user:password@"
                "127.0.0.1:3306/production"
            ),
        ),
    )

    with pytest.raises(RuntimeError, match="Unauthorized database configuration"):
        database.create_database_engine()


@pytest.mark.parametrize("database_url", [
    None, "mysql+pymysql://user:password@127.0.0.1:3306/unapproved",
])
def test_development_engine_uses_fixed_local_connection(monkeypatch, database_url):
    monkeypatch.setattr(
        database,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            app_env="development",
            database_url=database_url,
        ),
    )

    engine = database.create_database_engine()
    assert isinstance(engine, Engine)
    assert engine.url.database is None
    assert engine.pool._creator is database_local.local_connection
    engine.dispose()
