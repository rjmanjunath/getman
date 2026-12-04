"""Shared login protection candidate."""

from ipaddress import ip_address

from fastapi import HTTPException

from .login_rate_limit_candidate import LoginRateLimiter


_limiter = LoginRateLimiter()


def connection_peer(request):

    client = request.client

    if client is None:
        return None

    host = client.host

    if type(host) is not str:
        return None

    try:
        address = ip_address(host)

        if getattr(address,"ipv4_mapped",None):
            address = address.ipv4_mapped

        return str(address)

    except ValueError:
        return None


def rate_limit_login(
    request,
    username,
    *,
    limiter=None,
):

    peer = connection_peer(request)

    if peer is None:
        raise HTTPException(
            status_code=503,
            detail="Authentication unavailable",
            headers={"Cache-Control":"no-store"},
        )

    active_limiter = (
        _limiter if limiter is None else limiter
    )

    if active_limiter.allow(username,peer) is not True:
        raise HTTPException(
            status_code=429,
            detail="Too many login attempts",
            headers={
                "Cache-Control":"no-store",
                "Retry-After":"60",
            },
        )
