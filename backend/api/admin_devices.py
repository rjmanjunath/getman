from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from backend.api.auth_identity import current_principal
from backend.api.admin_guard import require_locked_admin

router=APIRouter(prefix="/api/admin/devices",tags=["Devices"])

class DeviceRegistration(BaseModel):
    model_config=ConfigDict(extra="forbid",strict=True)
    external_device_id: str=Field(min_length=5,max_length=150,
        pattern=r"^DEV-[A-Z0-9_-]+$")
    external_customer_id: str|None=Field(default=None,max_length=150,
        pattern=r"^DEV-[A-Z0-9_-]+$")
    device_name: str=Field(min_length=1,max_length=200)

@router.post("",status_code=201)
def register(body:DeviceRegistration,principal=Depends(current_principal)):
    from backend.main import development_engine
    if principal.role.value!="ADMIN":
        raise HTTPException(403,"Administrator required")
    args=body.model_dump()
    try:
        with development_engine().execution_options(
                isolation_level="READ COMMITTED").begin() as conn:
            args["actor"]=require_locked_admin(conn,principal)
            args["did"]=conn.execute(text(
                "INSERT INTO device_references "
                "(external_device_id,external_customer_id,device_name) "
                "VALUES(:external_device_id,:external_customer_id,:device_name)"
            ),args).lastrowid
            if not args["did"]:
                raise RuntimeError("Device identity missing")
            result=conn.execute(text(
                "INSERT INTO device_task_slots(device_reference_id,task_type) "
                "VALUES(:did,'GAS_FILLING'),(:did,'SERVICE')"
            ),args)
            if result.rowcount!=2:
                raise RuntimeError("Device slot provisioning failed")
            result=conn.execute(text(
                "INSERT INTO audit_events(actor_user_id,action,entity_type,entity_id) "
                "VALUES(:actor,'DEVICE_REGISTERED','DEVICE',:did)"
            ),args)
            if result.rowcount!=1:
                raise RuntimeError("Device audit failed")
    except IntegrityError:
        raise HTTPException(409,"Device registration conflict")
    return {"id":args["did"],
            "external_device_id":body.external_device_id,
            "slots_provisioned":2}

@router.get("")
def list_devices(principal=Depends(current_principal)):
    from backend.main import development_engine
    with development_engine().execution_options(
            isolation_level="READ COMMITTED").begin() as conn:
        require_locked_admin(conn,principal)
        devices=conn.execute(text(
            "SELECT id,external_device_id,external_customer_id,device_name "
            "FROM device_references ORDER BY id DESC LIMIT 100"
        )).mappings().all()
        result=[]
        for device in devices:
            item=dict(device)
            slots=conn.execute(text(
                "SELECT task_type,reserved_task_id,reserved_auction_id,reserved_at "
                "FROM device_task_slots WHERE device_reference_id=:id "
                "ORDER BY task_type"
            ),{"id":item["id"]}).mappings().all()
            if {s["task_type"] for s in slots}!={"GAS_FILLING","SERVICE"}:
                raise HTTPException(409,"Device slot integrity failure")
            item["slots"]=[dict(s) for s in slots]
            result.append(item)
        return {"devices":result}
