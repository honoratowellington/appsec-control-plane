"""Opaque random tokens. Only SHA-256 hashes are stored server-side."""

import hashlib
import hmac
import secrets


def new_token() -> tuple[str, str]:
    raw = secrets.token_urlsafe(32)
    return raw, digest(raw)


def digest(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def matches(raw: str | None, expected_hash: str) -> bool:
    if not raw:
        return False
    return hmac.compare_digest(digest(raw), expected_hash)
