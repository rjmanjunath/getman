from sqlalchemy.sql.elements import TextClause
from sqlalchemy.dialects.mysql import pymysql

import re


class AuthorityAdapterError(RuntimeError):
    pass


class ResultView:
    def __init__(self, columns, rows):
        self.columns = tuple(columns)
        self.rows = tuple(tuple(row) for row in rows)

    def mappings(self):
        return MappingView(self.columns, self.rows)

    def scalars(self):
        return ScalarView(self.rows)

    def one(self):
        if len(self.rows) != 1:
            raise AuthorityAdapterError(
                "Expected exactly one result"
            )

        return self.rows[0]

    def scalar_one(self):
        if len(self.rows) != 1:
            raise AuthorityAdapterError(
                "Expected exactly one result"
            )
        return self.rows[0][0]

    def scalar_one_or_none(self):
        if not self.rows:
            return None
        return self.scalar_one()


class MappingView:
    def __init__(self, columns, rows):
        self.rows = [
            dict(zip(columns, row))
            for row in rows
        ]

    def all(self):
        return list(self.rows)

    def first(self):
        return self.rows[0] if self.rows else None


class ScalarView:
    def __init__(self, rows):
        self.rows = [row[0] for row in rows]

    def all(self):
        return list(self.rows)


class IdentityTransactionAdapter:
    def __init__(self, connection):
        if connection.in_transaction is not True:
            raise AuthorityAdapterError(
                "Active transaction required"
            )

        self.connection = connection

    def execute(self, statement, parameters=None):
        if self.connection.in_transaction is not True:
            raise AuthorityAdapterError(
                "Authorization transaction unavailable"
            )

        if not isinstance(statement, TextClause):
            raise AuthorityAdapterError(
                "Unsupported authorization statement"
            )

        sql = statement.text.strip()

        if (
            not bool(re.match(r"SELECT\s+", sql, re.IGNORECASE))
            or ";" in sql
            or "--" in sql
            or "/*" in sql
            or "#" in sql
            or "INTO" in sql.upper().split()
        ):
            raise AuthorityAdapterError(
                "Read-only authority statement required"
            )

        if parameters is None:
            parameters = {}

        if type(parameters) is not dict:
            raise AuthorityAdapterError(
                "Invalid authorization parameters"
            )

        if set(parameters) != set(statement._bindparams):
            raise AuthorityAdapterError(
                "Authorization parameter mismatch"
            )

        compiled = statement.bindparams(
            **parameters
        ).compile(
            dialect=pymysql.dialect(
                paramstyle="pyformat"
            )
        )

        with self.connection.cursor() as cursor:
            cursor.execute(
                str(compiled),
                compiled.params,
            )

            if cursor.description is None:
                raise AuthorityAdapterError(
                    "Authorization result unavailable"
                )

            columns = [
                item[0]
                for item in cursor.description
            ]

            rows = cursor.fetchall()

        if self.connection.in_transaction is not True:
            raise AuthorityAdapterError(
                "Authorization transaction ended"
            )

        return ResultView(columns, rows)
