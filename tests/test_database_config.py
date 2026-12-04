import pytest
from sqlalchemy.engine import Engine

from backend.config import Settings
from backend import database


def test_settings_defaults():
    settings = Settings(
        _env_file=None,
        APP_ENV="development",
        DATABASE_URL=None,
    )
    assert settings.app_name == "GETMAN V1"


def test_missing_database_url(monkeypatch):
    monkeypatch.setattr(
        database,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            APP_ENV="development",
            DATABASE_URL=None,
        ),
    )

    with pytest.raises(RuntimeError):
        database.create_database_engine()


def test_reject_production_database(monkeypatch):
    monkeypatch.setattr(
        database,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            APP_ENV="development",
            DATABASE_URL=(
                "mysql+pymysql://user:password@"
                "127.0.0.1:3306/production"
            ),
        ),
    )

    with pytest.raises(RuntimeError):
        database.create_database_engine()


def test_engine_creation_without_connection(monkeypatch):
    monkeypatch.setattr(
        database,
        "get_settings",
        lambda: Settings(
            _env_file=None,
            APP_ENV="development",
            DATABASE_URL=(
                "mysql+pymysql://getman_dev:password@"
                "127.0.0.1:3306/getman_dev"
            ),
        ),
    )

    engine = database.create_database_engine()
    assert isinstance(engine, Engine)
    engine.dispose()
