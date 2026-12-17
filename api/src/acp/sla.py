"""Remediation deadlines (SLA) per severity. Pure helpers shared by findings and metrics.

A finding's deadline is `first_seen_at + days[severity]`, only while it is open. Triaged
(accepted risk, false positive) and fixed findings have no deadline. A reopened finding keeps
its first sighting: a regression does not reset the clock.
"""

import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text
from sqlalchemy.orm import Session

from acp.sarif import SEVERITIES

# Common practice in AppSec programs (and in PCI DSS 6.3.3 for critical patches: 30 days at
# most). Organizations can change them; `None` means no deadline.
DEFAULT_DAYS: dict[str, int | None] = {
    "critical": 7,
    "high": 30,
    "medium": 90,
    "low": 180,
    "info": None,
}

Days = Field(default=None, ge=1, le=3650)


class SlaDays(BaseModel):
    model_config = ConfigDict(extra="forbid")

    critical: int | None = Days
    high: int | None = Days
    medium: int | None = Days
    low: int | None = Days
    info: int | None = Days


def days_for(db: Session, org_id: uuid.UUID) -> tuple[dict[str, int | None], int, bool]:
    """(days per severity, version, is_default)."""
    row = db.execute(
        text(
            "SELECT critical_days, high_days, medium_days, low_days, info_days, version "
            "FROM finding_sla WHERE org_id = :o"
        ),
        {"o": org_id},
    ).one_or_none()
    if row is None:
        return dict(DEFAULT_DAYS), 0, True
    days: dict[str, int | None] = {s: getattr(row, f"{s}_days") for s in SEVERITIES}
    return days, int(row.version), False


def params(days: dict[str, int | None]) -> dict[str, Any]:
    return {f"sla_{s}": days[s] for s in SEVERITIES}


# SQL for a finding aliased `f`; needs the params() above.
DAYS_SQL = (
    "CASE f.severity "
    + " ".join(f"WHEN '{s}' THEN CAST(:sla_{s} AS integer)" for s in SEVERITIES)
    + " END"
)
DUE_SQL = (
    f"CASE WHEN f.status = 'open' AND ({DAYS_SQL}) IS NOT NULL "
    f"THEN f.first_seen_at + make_interval(days => ({DAYS_SQL})) END"
)
