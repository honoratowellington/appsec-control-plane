"""Keep credentials out of logs (SEC-02).

Uvicorn's access log prints the request path with its query string. The OIDC callback
carries a one-time `code` and the `state` there. Headers (Authorization, Cookie) are never
logged by uvicorn; Caddy redacts them and the same query values (deploy/caddy/sites.caddy).
"""

import logging
import re
from typing import Any
from urllib.parse import parse_qsl, urlencode

SENSITIVE_QUERY = frozenset({"code", "state", "session_state", "token", "id_token", "access_token"})
_TOKEN = re.compile(r"acp_ing_[A-Za-z0-9_\-]{8,}")
REDACTED = "REDACTED"


def redact_path(path: str) -> str:
    """Replace sensitive query values in a request path; leave everything else as is."""
    base, sep, query = path.partition("?")
    if not sep:
        return path
    pairs = parse_qsl(query, keep_blank_values=True)
    clean = [(k, REDACTED if k.lower() in SENSITIVE_QUERY else v) for k, v in pairs]
    return base + "?" + urlencode(clean, safe="/:,")


def redact_text(value: str) -> str:
    """Ingest tokens have a recognizable prefix: never let one reach a log line."""
    return _TOKEN.sub(lambda m: m.group(0)[:12] + "…" + REDACTED, value)


def _redact(record: logging.LogRecord) -> None:
    if isinstance(record.args, tuple) and record.args:
        record.args = tuple(
            redact_text(redact_path(a)) if isinstance(a, str) else a for a in record.args
        )
    elif isinstance(record.args, dict):
        record.args = {
            k: redact_text(redact_path(v)) if isinstance(v, str) else v
            for k, v in record.args.items()
        }
    if isinstance(record.msg, str):
        record.msg = redact_text(record.msg)


class RedactingFilter(logging.Filter):
    """For handlers configured elsewhere (a logging config file, for example)."""

    def filter(self, record: logging.LogRecord) -> bool:
        _redact(record)
        return True


_installed = False


def install() -> None:
    """Idempotent. Redacts every record when it is created, whatever logger or handler emits it
    (a filter on a logger would miss records from its children)."""
    global _installed
    if _installed:
        return
    previous = logging.getLogRecordFactory()

    def factory(*args: Any, **kwargs: Any) -> logging.LogRecord:
        record = previous(*args, **kwargs)
        _redact(record)
        return record

    logging.setLogRecordFactory(factory)
    _installed = True
