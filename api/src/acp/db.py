"""Database access with per-transaction tenant binding (ADR-0005)."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session


def make_engine(url: str) -> Engine:
    return create_engine(url, pool_pre_ping=True)


@contextmanager
def tenant_session(engine: Engine, org_id: uuid.UUID) -> Iterator[Session]:
    """Open a transaction bound to one organization.

    org_id must come from the authenticated membership, never from request input.
    SET LOCAL scopes the value to this transaction, so pooled connections never leak it.
    """
    if not isinstance(org_id, uuid.UUID):
        raise TypeError("org_id must be a UUID resolved from the session")
    with Session(engine) as session, session.begin():
        session.execute(text("SELECT set_config('app.org_id', :org, true)"), {"org": str(org_id)})
        yield session
