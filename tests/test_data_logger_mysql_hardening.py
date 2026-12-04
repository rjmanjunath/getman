"""Offline hardened query contract tests."""

import hashlib
import re

from sqlalchemy.dialects import mysql

from backend.integrations.data_logger import (
    mysql_queries as queries,
    mysql_repository as repository,
)


def normalize(statement):
    return " ".join(str(statement).split())


def test_native_lookup_predicate():
    sql = normalize(queries.GET_QUERY)
    assert "WHERE d.device_id = :device_id" in sql


def test_exact_lookup_filter():
    sql = normalize(queries.GET_QUERY)
    assert (
        "CAST(d.device_id AS BINARY) "
        "= CAST(:device_id AS BINARY)"
    ) in sql
    assert sql.endswith("LIMIT 2")


def test_first_page_binary_order():
    sql = normalize(queries.FIRST_PAGE_QUERY)
    assert (
        "ORDER BY CAST(d.device_id AS BINARY) "
        "LIMIT :fetch_limit"
    ) in sql


def test_next_page_binary_boundary():
    sql = normalize(queries.NEXT_PAGE_QUERY)
    assert (
        "WHERE CAST(d.device_id AS BINARY) "
        "> CAST(:after_device_id AS BINARY)"
    ) in sql
    assert (
        "ORDER BY CAST(d.device_id AS BINARY) "
        "LIMIT :fetch_limit"
    ) in sql


def test_execution_time_hint():
    for query in (
        queries.GET_QUERY,
        queries.FIRST_PAGE_QUERY,
        queries.NEXT_PAGE_QUERY,
    ):
        sql = normalize(query)
        assert sql.startswith(
            "SELECT /*+ MAX_EXECUTION_TIME(3000) */"
        )
        assert sql.count("MAX_EXECUTION_TIME") == 1


def test_projection_and_joins_preserved():
    restored = queries.BASE_SELECT.replace(
        "SELECT /*+ MAX_EXECUTION_TIME(3000) */",
        "SELECT",
    )
    assert hashlib.sha256(
        restored.encode("utf-8")
    ).hexdigest() == (
        "3479258960005b0ee0e96c9724f0c4fc8d96fb87e5b8994367f8d43a62bf201f"
    )
    assert restored.count("LEFT JOIN") == 4
    projection = restored.split("FROM", 1)[0]
    assert len(re.findall(r" AS ", projection)) == 25


def test_mysql_compilation_and_parameters():
    cases = (
        (queries.GET_QUERY, {"device_id"}),
        (queries.FIRST_PAGE_QUERY, {"fetch_limit"}),
        (
            queries.NEXT_PAGE_QUERY,
            {"after_device_id", "fetch_limit"},
        ),
    )

    for statement, expected in cases:
        compiled = statement.compile(
            dialect=mysql.dialect()
        )
        assert set(compiled.params) == expected
        assert str(compiled).lstrip().startswith("SELECT")


def test_repository_uses_canonical_queries():
    assert repository.GET_QUERY is queries.GET_QUERY
    assert (
        repository.FIRST_PAGE_QUERY
        is queries.FIRST_PAGE_QUERY
    )
    assert (
        repository.NEXT_PAGE_QUERY
        is queries.NEXT_PAGE_QUERY
    )
