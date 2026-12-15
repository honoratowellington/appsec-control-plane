"""Append-only audit records (SEC-04). Never store secrets or tokens in detail."""

import json
import uuid
from typing import Any

from sqlalchemy import text
from sqlalchemy.orm import Session


def record(
    session: Session,
    org_id: uuid.UUID,
    actor: uuid.UUID | str,
    action: str,
    target: str | None = None,
    detail: dict[str, Any] | None = None,
) -> None:
    session.execute(
        text(
            "INSERT INTO audit_event (org_id, actor, action, target, detail) "
            "VALUES (:o, :a, :act, :t, CAST(:d AS jsonb))"
        ),
        {"o": org_id, "a": str(actor), "act": action, "t": target, "d": json.dumps(detail or {})},
    )
