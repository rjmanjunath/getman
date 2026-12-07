from pathlib import Path
import pymysql
from pymysql.constants.SERVER_STATUS import SERVER_STATUS_IN_TRANS

class DevelopmentConnection:
    def __init__(self,connection):
        self._connection=connection

    @property
    def in_transaction(self):
        return bool(self._connection.server_status & SERVER_STATUS_IN_TRANS)

    def start_transaction(self,*,isolation_level,readonly):
        if self.in_transaction or isolation_level!="READ COMMITTED" or readonly is not False:
            raise RuntimeError("Invalid transaction configuration")
        with self._connection.cursor() as cur:
            cur.execute("SET TRANSACTION ISOLATION LEVEL READ COMMITTED")
            cur.execute("START TRANSACTION READ WRITE")

    def cursor(self,*,dictionary=False):
        return self._connection.cursor(
            pymysql.cursors.DictCursor if dictionary else pymysql.cursors.Cursor)

    def commit(self):
        self._connection.commit()

    def rollback(self):
        self._connection.rollback()

    def close(self):
        self._connection.close()

def development_connection():
    from backend.database_runtime import runtime_connection

    return DevelopmentConnection(
        runtime_connection()
    )
