"""Per-client request rate limiting (SEC, ADR-0015 pending item).

Fixed one-minute windows per (client IP, bucket), kept in process memory. Two buckets:
- "auth": unauthenticated entry points (login, callback, invitation accept), tight limit,
  since each login call writes a row and drives the identity provider;
- "api": everything else, generous limit to stop scripted abuse without bothering people.

Limits are per API process. Behind a reverse proxy, run uvicorn with --proxy-headers and
--forwarded-allow-ips set to the proxy, otherwise every client shares the proxy's address.
With several replicas, move the counters to a shared store.
"""

import json
import math
import time
from collections.abc import Callable
from threading import Lock

from starlette.types import ASGIApp, Receive, Scope, Send

AUTH_PATHS = ("/auth/login", "/auth/callback", "/v1/invitations/accept")
MAX_KEYS = 100_000  # memory bound: windows are dropped wholesale when this is exceeded


class RateLimitMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        auth_per_minute: int,
        api_per_minute: int,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.app = app
        self.limits = {"auth": auth_per_minute, "api": api_per_minute}
        self.clock = clock
        self.window = -1
        self.counts: dict[tuple[str, str], int] = {}
        self.lock = Lock()

    def _hit(self, key: tuple[str, str]) -> float | None:
        """Count one request. Returns seconds to wait if over the limit, else None."""
        now = self.clock()
        window = int(now // 60)
        with self.lock:
            if window != self.window or len(self.counts) > MAX_KEYS:
                self.window, self.counts = window, {}
            n = self.counts.get(key, 0) + 1
            self.counts[key] = n
        if n > self.limits[key[1]]:
            return (window + 1) * 60 - now
        return None

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["path"] == "/health":
            await self.app(scope, receive, send)
            return
        client = scope.get("client")
        ip = client[0] if client else "unknown"
        bucket = "auth" if scope["path"].startswith(AUTH_PATHS) else "api"
        wait = self._hit((ip, bucket))
        if wait is None:
            await self.app(scope, receive, send)
            return
        body = json.dumps({"detail": {"code": "rate_limited"}}).encode()
        await send(
            {
                "type": "http.response.start",
                "status": 429,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"retry-after", str(max(1, math.ceil(wait))).encode()),
                    (b"cache-control", b"no-store"),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
