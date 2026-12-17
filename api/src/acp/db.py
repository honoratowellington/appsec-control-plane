"""Database access with per-transaction context binding (ADR-0005).

Every value bound here must come from authenticated server-side context
(session, verified membership, verified token), never from raw request input.
SET LOCAL semantics (set_config(..., true)) scope values to one transaction,
so pooled connections never leak them.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

ALLOWED_KEYS = frozenset(
    {
        "org_id",
        "user_id",
        "session_hash",
        "login_state_hash",
        "oidc_iss",
        "oidc_sub",
        "invite_hash",
        "ingest_hash",
        "platform",
    }
)


def make_engine(url: str) -> Engine:
    return create_engine(url, pool_pre_ping=True)


def bind(session: Session, **values: str | uuid.UUID | None) -> None:
    """Set (or clear) transaction-local context values inside an open transaction."""
    for key, value in values.items():
        if key not in ALLOWED_KEYS:
            raise ValueError(f"unknown context key {key}")
        if key in ("org_id", "user_id") and value is not None and not isinstance(value, uuid.UUID):
            raise TypeError(f"{key} must be a UUID resolved server-side")
        if key == "platform" and value not in (None, "owner"):
            raise ValueError("platform context accepts only 'owner'")
        session.execute(
            text("SELECT set_config(:k, :v, true)"),
            {"k": f"app.{key}", "v": "" if value is None else str(value)},
        )


@contextmanager
def scoped_session(engine: Engine, **values: str | uuid.UUID | None) -> Iterator[Session]:
    with Session(engine) as session, session.begin():
        bind(session, **values)
        yield session


@contextmanager
def tenant_session(engine: Engine, org_id: uuid.UUID) -> Iterator[Session]:
    """Open a transaction bound to one organization."""
    if not isinstance(org_id, uuid.UUID):
        raise TypeError("org_id must be a UUID resolved from the session")
    with scoped_session(engine, org_id=org_id) as session:
        yield session
