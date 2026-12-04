"""Only authorized snapshots; no historical or financial access."""
from backend.dashboard_subadmin_scope_candidate import resolve_scope, ScopeDenied

def read_scoped(principal, engine, repository, *, permission_code=None):
    scope=resolve_scope(principal, engine, permission_code=permission_code)
    if scope is None:
        page=repository.list_snapshots(limit=50)
        if page.next_cursor is not None: raise ScopeDenied("Population exceeds candidate limit")
        return tuple(page.items)
    results=[]
    for device_id in scope:
        snapshot=repository.get_snapshot(device_id)
        if snapshot is None or snapshot.identity.device_id!=device_id: raise ScopeDenied()
        results.append(snapshot)
    if resolve_scope(principal, engine, permission_code=permission_code)!=scope: raise ScopeDenied()
    return tuple(results)

