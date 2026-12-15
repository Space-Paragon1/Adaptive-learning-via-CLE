"""Rate limits, keyed by the client's IP address.

Behind proxies the TCP peer is the proxy, so every learner would share one bucket.
With ``TRUSTED_PROXY_HOPS`` = n the client is the n-th X-Forwarded-For entry from the
right: the entries the trusted proxies appended. Entries further left came from the
client and can be forged, so they are never used.
"""
from slowapi import Limiter
from slowapi.util import get_remote_address
from starlette.requests import Request

from .settings import settings


def client_ip(request: Request) -> str:
    hops = settings.TRUSTED_PROXY_HOPS
    if hops > 0:
        chain = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
        if len(chain) >= hops:
            return chain[-hops]
    return get_remote_address(request)


limiter = Limiter(key_func=client_ip)
