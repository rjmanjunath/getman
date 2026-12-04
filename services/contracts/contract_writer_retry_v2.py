import time
import pymysql
from .contract_writer import create as create_once

def create(*args, **kwargs):
    for attempt in range(3):
        try:
            return create_once(*args, **kwargs)
        except pymysql.err.OperationalError as exc:
            if not exc.args or exc.args[0] != 1213 or getattr(exc, '__notes__', None) or attempt == 2:
                raise
            print('Confirmed deadlock victim; retrying whole transaction', flush=True)
            time.sleep(0.05 * (attempt + 1))
