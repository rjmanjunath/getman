from fastapi import APIRouter, Depends, HTTPException, Response
from backend.api.auth_identity import current_principal
from backend.dashboard_monitoring_v3_scope import require_monitoring
from backend.dashboard_monitoring_v3_reads import read_devices
router=APIRouter()

def authorized(principal=Depends(current_principal)):
    try: require_monitoring(principal)
    except PermissionError: raise HTTPException(403,'Monitoring denied',headers={'Cache-Control':'no-store'}) from None
    return principal

def repository_provider():
    try: return telemetry_handle().repository
    except Exception: raise HTTPException(503,'Telemetry unavailable',headers={'Cache-Control':'no-store'}) from None

@router.get('/api/monitoring/devices')
def devices(response:Response, principal=Depends(authorized), repository=Depends(repository_provider)):
    try: result=read_devices(principal,repository)
    except Exception: raise HTTPException(503,'Telemetry unavailable',headers={'Cache-Control':'no-store'}) from None
    response.headers['Cache-Control']='no-store'
    return result


from functools import lru_cache
from pathlib import Path
from pydantic import SecretStr
from backend.integrations.data_logger.mysql_config import DataLoggerMySQLConfig
from backend.dashboard_monitoring_v3_connection import open_repository
@lru_cache(maxsize=1)
def telemetry_handle():
    p,o=(Path(__file__).resolve().parents[2]/'runtime/live01r/telemetry.secret').read_text().splitlines()
    return open_repository(DataLoggerMySQLConfig(enabled=True,username='getman_telemetry',password=SecretStr(p),source_utc_offset_minutes=int(o),max_overflow=0))
