"""Unregistered telemetry candidate. Caller must verify grants before supplying config."""
from sqlalchemy import event
from backend.integrations.data_logger.mysql_factory import create_data_logger_repository
from backend.dashboard_monitoring_scope_candidate import require_monitoring

EXPECTED = ("data_logger", "getman_telemetry@127.0.0.1", "1cc77ef6-bbc9-11f1-8cc9-42010a800002")

def open_monitoring(config):
    if config.username != "getman_telemetry":
        raise ValueError("Dedicated telemetry account required")
    handle = create_data_logger_repository(config)
    @event.listens_for(handle.engine, "checkout")
    def verify(connection, record, proxy):
        with connection.cursor() as cursor:
            cursor.execute("SELECT DATABASE(), CURRENT_USER(), @@server_uuid")
            if cursor.fetchone() != EXPECTED:
                record.invalidate()
                raise RuntimeError("Telemetry identity mismatch")
    return handle

def read_page(principal, handle, *, limit=50, after_device_id=None):
    require_monitoring(principal)
    return handle.repository.list_snapshots(limit=limit, after_device_id=after_device_id)

