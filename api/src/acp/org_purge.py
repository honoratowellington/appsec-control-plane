"""Delete one organization and everything it holds (SEC-06, end of contract).

Runs only with the migrator credentials, through `python -m acp.cli org delete`. The
transaction names the organization in `app.purge_org`; the policies and the append-only
trigger of migration 0011 then let the migrator read and delete that organization's rows and
nothing else. One transaction: either everything goes or nothing does.

Kept on purpose: the platform audit (who deleted which organization, when and why, with row
counts) and the accounts of people who still belong to another organization or are platform
staff. Accounts whose only organization was this one are deleted with their sessions.
"""

import uuid
from dataclasses import dataclass, field
from graphlib import CycleError, TopologicalSorter

from sqlalchemy import Connection, text
from sqlalchemy.exc import IntegrityError

# Issuer of the fictitious people of demonstration organizations (acp.demo_seed).
DEMO_ISSUER = "urn:acp:demo"


@dataclass
class PurgePlan:
    org_id: uuid.UUID
    name: str
    demo: bool
    contract_status: str | None
    last_export_at: str | None
    rows: dict[str, int]
    # (user_id, email) of accounts that exist only for this organization.
    users: list[tuple[uuid.UUID, str]]


@dataclass
class PurgeResult:
    rows: dict[str, int]
    users_deleted: list[str] = field(default_factory=list)
    users_kept: list[str] = field(default_factory=list)


def tenant_tables(c: Connection) -> list[str]:
    """Every table with org_id, children before parents (foreign keys), organization last."""
    tables = set(
        c.execute(
            text(
                "SELECT c.table_name FROM information_schema.columns c "
                "JOIN information_schema.tables t ON t.table_schema = c.table_schema "
                " AND t.table_name = c.table_name AND t.table_type = 'BASE TABLE' "
                "WHERE c.table_schema = 'public' AND c.column_name = 'org_id'"
            )
        ).scalars()
    )
    graph: dict[str, set[str]] = {t: set() for t in tables}
    for r in c.execute(
        text(
            "SELECT DISTINCT child.relname AS child, parent.relname AS parent "
            "FROM pg_constraint k JOIN pg_class child ON child.oid = k.conrelid "
            "JOIN pg_class parent ON parent.oid = k.confrelid "
            "JOIN pg_namespace n ON n.oid = child.relnamespace "
            "WHERE k.contype = 'f' AND n.nspname = 'public'"
        )
    ):
        # A parent can only be deleted after its children: parent depends on child.
        if r.child in tables and r.parent in tables and r.child != r.parent:
            graph[r.parent].add(r.child)
    try:
        order = list(TopologicalSorter(graph).static_order())
    except CycleError as exc:  # pragma: no cover - schema guard
        raise RuntimeError(f"foreign key cycle between tenant tables: {exc.args}") from None
    # Row triggers on membership, system and asset rewrite the usage counters: those go last.
    order = [t for t in order if t != "org_usage"] + (
        ["org_usage"] if "org_usage" in tables else []
    )
    return order + ["organization"]


def _bind(c: Connection, org_id: uuid.UUID) -> None:
    c.execute(text("SELECT set_config('app.purge_org', :o, true)"), {"o": str(org_id)})


def plan(c: Connection, org_id: uuid.UUID) -> PurgePlan | None:
    """What a deletion would remove. Must run inside the transaction that deletes."""
    _bind(c, org_id)
    org = c.execute(text("SELECT * FROM organization WHERE id = :o"), {"o": org_id}).one_or_none()
    if org is None:
        return None
    tables = tenant_tables(c)
    rows: dict[str, int] = {}
    for t in tables:
        col = "id" if t == "organization" else "org_id"
        q = c.dialect.identifier_preparer.quote(t)
        rows[t] = c.execute(
            text(f"SELECT count(*) FROM {q} WHERE {col} = :o"),  # noqa: S608 - names from catalog
            {"o": org_id},
        ).scalar_one()
    contract = c.execute(
        text("SELECT status FROM customer_contract WHERE org_id = :o"), {"o": org_id}
    ).scalar_one_or_none()
    last_export = c.execute(
        text(
            "SELECT max(occurred_at) FROM audit_event WHERE org_id = :o AND action = 'org.export'"
        ),
        {"o": org_id},
    ).scalar_one()
    users = [
        (uuid.UUID(str(r.id)), r.email)
        for r in c.execute(
            text(
                "SELECT u.id, u.email FROM membership m JOIN app_user u ON u.id = m.user_id "
                "WHERE m.org_id = :o "
                "AND NOT EXISTS (SELECT 1 FROM membership x WHERE x.user_id = u.id "
                " AND x.org_id <> :o) "
                "AND NOT EXISTS (SELECT 1 FROM platform_role r WHERE r.user_id = u.id) "
                # In a demonstration only the fictitious people go: never the presenter.
                "AND (NOT :demo OR u.issuer = :demo_issuer) "
                "ORDER BY u.email"
            ),
            {"o": org_id, "demo": bool(getattr(org, "demo", False)), "demo_issuer": DEMO_ISSUER},
        )
    ]
    return PurgePlan(
        org_id=org_id,
        name=org.name,
        demo=bool(getattr(org, "demo", False)),
        contract_status=contract,
        last_export_at=last_export.isoformat() if last_export else None,
        rows=rows,
        users=users,
    )


def purge(c: Connection, p: PurgePlan) -> PurgeResult:
    """Delete everything in the plan. The caller owns the transaction (and its commit)."""
    _bind(c, p.org_id)
    result = PurgeResult(rows={})
    for t in tenant_tables(c):
        col = "id" if t == "organization" else "org_id"
        q = c.dialect.identifier_preparer.quote(t)
        result.rows[t] = c.execute(
            text(f"DELETE FROM {q} WHERE {col} = :o"),  # noqa: S608 - names from catalog
            {"o": p.org_id},
        ).rowcount
    for user_id, email in p.users:
        # An account can still be referenced elsewhere (e.g. it invited someone into another
        # organization before leaving it). Then it stays, and the operator is told.
        sp = c.begin_nested()
        try:
            c.execute(text("DELETE FROM user_session WHERE user_id = :u"), {"u": user_id})
            c.execute(text("DELETE FROM app_user WHERE id = :u"), {"u": user_id})
            sp.commit()
            result.users_deleted.append(email)
        except IntegrityError:
            sp.rollback()
            result.users_kept.append(email)
    return result
