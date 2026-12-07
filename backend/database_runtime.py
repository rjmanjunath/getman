"""Environment-specific GETMAN database dispatch."""

from backend.config import get_settings


def runtime_connection():
    environment = get_settings().app_env

    if environment == "development":
        from backend.database_local import local_connection
        return local_connection()

    if environment == "production":
        from backend.database import production_connection
        return production_connection()

    raise RuntimeError("Unsupported database environment")


def runtime_engine():
    environment = get_settings().app_env

    if environment == "development":
        from backend.database_local import create_local_engine
        return create_local_engine()

    if environment == "production":
        from backend.database import create_database_engine
        return create_database_engine()

    raise RuntimeError("Unsupported database environment")


def runtime_database_contract():
    environment = get_settings().app_env

    if environment == "development":
        from backend.database_local import require_local_environment

        require_local_environment()

        return {
            "database": "getman",
            "account": "getman_local_app@127.0.0.1",
            "tables": 78,
            "environment": "development",
        }

    if environment == "production":
        return {
            "database": "getman",
            "account": "getman_app@127.0.0.1",
            "tables": 75,
            "environment": "production",
        }

    raise RuntimeError("Unsupported database environment")
