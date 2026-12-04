"""Dedicated connection candidate; no provisioning or automatic loading."""
from sqlalchemy import event
from backend.integrations.data_logger.mysql_factory import create_data_logger_repository

def open_repository(config):
    if config.username != 'getman_telemetry' or config.host != '127.0.0.1' or config.port != 3306:
        raise ValueError('Dedicated telemetry account required')
    handle=create_data_logger_repository(config)
    @event.listens_for(handle.engine,'checkout')
    def verify(connection, record, proxy):
        try:
            with connection.cursor() as cursor:
                cursor.execute('SELECT DATABASE(), CURRENT_USER(), @@server_uuid')
                if cursor.fetchone()!=('data_logger','getman_telemetry@127.0.0.1','1cc77ef6-bbc9-11f1-8cc9-42010a800002'):
                    raise RuntimeError('Unexpected source identity')
                cursor.execute('SET SESSION TRANSACTION READ ONLY')
        except BaseException:
            record.invalidate()
            raise
    return handle

