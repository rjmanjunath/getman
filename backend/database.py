from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.orm import sessionmaker

import pymysql

from backend.config import get_settings

EXPECTED_IDENTITY = (
    "getman",
    "getman_app@127.0.0.1",
    "1cc77ef6-bbc9-11f1-8cc9-42010a800002",
)


def production_url():
    settings = get_settings()

    if settings.app_env != "production":
        raise RuntimeError("Production environment required")

    if not settings.database_url:
        raise RuntimeError("Database configuration unavailable")

    url = make_url(settings.database_url)

    if (
        url.drivername != "mysql+pymysql"
        or url.database != "getman"
        or url.host != "127.0.0.1"
        or url.port != 3306
        or url.username != "getman_app"
        or not url.password
        or url.query
    ):
        raise RuntimeError("Unauthorized database configuration")

    return url


def verify_identity(connection):
    with connection.cursor() as cur:
        cur.execute(
            "SELECT DATABASE(), CURRENT_USER(), @@server_uuid"
        )

        if cur.fetchone() != EXPECTED_IDENTITY:
            raise RuntimeError("Database identity mismatch")

        cur.execute("SET SESSION innodb_lock_wait_timeout=5")


def production_connection():
    url = production_url()

    conn = pymysql.connect(
        host="127.0.0.1",
        port=3306,
        user="getman_app",
        password=url.password,
        database="getman",
        charset="utf8mb4",
        autocommit=True,
        local_infile=False,
        connect_timeout=5,
        read_timeout=15,
        write_timeout=15,
    )

    try:
        verify_identity(conn)
        return conn
    except BaseException:
        conn.close()
        raise


def create_database_engine() -> Engine:
    if get_settings().app_env == "development":
        from backend.database_local import create_local_engine
        return create_local_engine()

    production_url()

    engine = create_engine(
        "mysql+pymysql://",
        creator=production_connection,
        pool_pre_ping=True,
        pool_size=2,
        max_overflow=0,
        pool_timeout=10,
        pool_recycle=1800,
        isolation_level="READ COMMITTED",
        hide_parameters=True,
    )

    @event.listens_for(engine, "checkout")
    def verify_checkout(connection, record, proxy):
        try:
            verify_identity(connection)
        except BaseException:
            record.invalidate()
            raise

    return engine


def create_session_factory(engine: Engine):
    return sessionmaker(
        bind=engine,
        autoflush=False,
        expire_on_commit=False,
    )
