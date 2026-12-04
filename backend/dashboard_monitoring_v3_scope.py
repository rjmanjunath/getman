"""Monitoring only; principal must originate from current_principal."""
def require_monitoring(principal):
    if (getattr(getattr(principal, 'role', None), 'value', None) not in {'SUPER_ADMIN','ADMIN','SUBADMIN'}
        or getattr(getattr(principal, 'account_status', None), 'value', None) != 'ACTIVE'
        or type(getattr(principal,'user_id',None)) is not int or principal.user_id < 1):
        raise PermissionError('Monitoring denied')

