from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from threading import Lock
from time import monotonic
from backend.dashboard_monitoring_v3_scope import require_monitoring

def num(v):
    if v is None: return None
    d=Decimal(str(v))
    return d if d.is_finite() else None

def rounded(v, places):
    return float(v.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)) if v is not None else None

def classify(s, now):
    t=s.telemetry; c=s.thresholds
    g,d,p,l,power=[num(getattr(t,k,None)) for k in ('gas_level','gas_detector','tank_pressure','line_pressure','power_level')]
    a,b,e,f,i=[num(getattr(c,k,None)) for k in ('ang2_lower_limit','ang3_lower_limit','ang5_lower_limit','ang6_lower_limit','http_post_interval')]
    configured=all(x is not None and x>=0 for x in (a,b,e,f,i)) and i>0
    def flag(v,limit):
        if v is None or v<0 or not configured: return 'UNKNOWN'
        return 'Issue' if v*1000<limit else 'Alert' if v*1000<2*limit else 'Safe'
    tank=flag(g,b); line=flag(l,e)
    leak='UNKNOWN' if d is None or d<0 or not configured else 'Issue' if d>=a/1000 else 'Alert' if (d-4)*100/16>=15 else 'Safe'
    stamp=getattr(t,'log_time',None)
    age=(now-stamp).total_seconds() if stamp is not None and stamp.tzinfo is not None else None
    online='UNKNOWN' if not configured or age is None or age<0 else 'OFFLINE' if int(age)>4*i else 'ONLINE'
    fault=None if power is None or power<0 or not configured else power*1000<f
    system='Fault' if online=='OFFLINE' or fault is True else 'OK' if online=='ONLINE' and fault is False else 'UNKNOWN'
    operation='Issue' if 'Issue' in (tank,line) else 'UNKNOWN' if 'UNKNOWN' in (tank,line) else 'Alert' if 'Alert' in (tank,line) else 'Safe'
    return dict(device_id=s.identity.device_id,customer_name=s.identity.customer_name,location=s.identity.device_location,coordinates=s.identity.coordinates,configured=configured,telemetry_available=t is not None,gas_percentage=rounded(g*20 if g is not None and 0<=g<=5 else None,0),tank_pressure_bar=rounded(p*4 if p is not None and 0<=p<=5 else None,2),line_pressure_bar=rounded(l*Decimal('0.4') if l is not None and 0<=l<=5 else None,4),detector_percentage=rounded(max(Decimal(0),min(Decimal(100),(d-4)*100/16)) if d is not None and d>=0 else None,0),classification={'Issue':'CRITICAL','Alert':'LOW','Safe':'NORMAL'}.get(tank,'UNKNOWN'),connectivity=online,system_status=system,gas_alarm_status=leak,operation_status=operation,last_log_time=stamp.isoformat() if stamp else None)

_lock=Lock(); _cache=None; _until=0

def read_devices(principal, repository):
    require_monitoring(principal)
    global _cache,_until
    with _lock:
        if _cache is not None and monotonic()<_until: return _cache
        items=[]; cursor=None; seen=set(); now=datetime.now(timezone.utc)
        for _ in range(10):
            page=repository.list_snapshots(limit=200,after_device_id=cursor)
            for s in page.items:
                if s.identity.device_id in seen: raise RuntimeError('Duplicate device')
                seen.add(s.identity.device_id); items.append(classify(s,now))
            if page.next_cursor is None: break
            if page.next_cursor==cursor: raise RuntimeError('Cursor stalled')
            cursor=page.next_cursor
        else: raise RuntimeError('Population exceeds limit')
        _cache=dict(devices=items,total_devices=len(items),classification_verified=True)
        _until=monotonic()+5
        return _cache
