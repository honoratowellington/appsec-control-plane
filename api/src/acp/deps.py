"""Request context: authenticated user, active organization, CSRF and Origin checks."""

import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, HTTPException, Path, Request
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from acp import audit
from acp.config import Settings
from acp.db import bind, scoped_session
from acp.rbac import Perm, Role, allowed
from acp.tokens import digest, matches

SESSION_COOKIE = "acp_session"
CSRF_COOKIE = "acp_csrf"
CSRF_HEADER = "x-csrf-token"
UNSAFE = frozenset({"POST", "PUT", "PATCH", "DELETE"})


def problem(status: int, code: str) -> HTTPException:
    return HTTPException(status_code=status, detail={"code": code})


def settings_dep(request: Request) -> Settings:
    s: Settings = request.app.state.settings
    return s


def engine_dep(request: Request) -> Engine:
    e: Engine = request.app.state.engine
    return e


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    session_id: uuid.UUID
    amr: tuple[str, ...]


def check_origin(request: Request, settings: Settings) -> None:
    if request.method not in UNSAFE:
        return
    origin = request.headers.get("origin")
    if origin not in settings.allowed_origins:
        raise problem(403, "origin_rejected")
    if request.headers.get("sec-fetch-site") not in (None, "same-origin", "same-site", "none"):
        raise problem(403, "origin_rejected")


def principal(
    request: Request,
    settings: Annotated[Settings, Depends(settings_dep)],
    engine: Annotated[Engine, Depends(engine_dep)],
) -> Principal:
    """Resolve the session cookie. Unsafe methods also need Origin and CSRF token."""
    check_origin(request, settings)
    raw = request.cookies.get(SESSION_COOKIE)
    if not raw or len(raw) > 128:
        raise problem(401, "unauthenticated")
    token_hash = digest(raw)
    with scoped_session(engine, session_hash=token_hash) as s:
        row = s.execute(
            text(
                "SELECT id, user_id, amr, csrf_hash FROM user_session "
                "WHERE token_hash = :h AND revoked_at IS NULL AND expires_at > now()"
            ),
            {"h": token_hash},
        ).one_or_none()
        if row is not None:
            bind(s, user_id=row.user_id)
            active = s.execute(
                text("SELECT 1 FROM app_user WHERE id = :u AND disabled_at IS NULL"),
                {"u": row.user_id},
            ).scalar_one_or_none()
            if active is None:
                row = None
    if row is None:
        raise problem(401, "unauthenticated")
    if request.method in UNSAFE and not matches(request.headers.get(CSRF_HEADER), row.csrf_hash):
        raise problem(403, "csrf_rejected")
    return Principal(user_id=row.user_id, session_id=row.id, amr=tuple(row.amr))


@dataclass(frozen=True)
class OrgContext:
    org_id: uuid.UUID
    user_id: uuid.UUID
    role: Role
    db: Session
    # Set when access comes from a time-boxed consultant grant instead of membership (IAM-05).
    grant_id: uuid.UUID | None = None


def has_mfa(who: Principal, settings: Settings) -> bool:
    return bool(set(who.amr) & set(settings.mfa_amr_values))


# A consultant entering a customer is logged at most once per grant per this window.
CONSULTANT_ACCESS_LOG_WINDOW = "1 hour"


def org_context(
    org_id: Annotated[uuid.UUID, Path()],
    who: Annotated[Principal, Depends(principal)],
    settings: Annotated[Settings, Depends(settings_dep)],
    engine: Annotated[Engine, Depends(engine_dep)],
) -> Iterator[OrgContext]:
    """Open one transaction bound to an organization the user may act in.

    Access comes from an active membership or, for platform consultants, from an active,
    unexpired grant made by the customer. Platform roles alone never grant access.
    Anyone else gets 404 so organization existence is not disclosed.
    """
    with scoped_session(engine, user_id=who.user_id, org_id=org_id) as s:
        row = s.execute(
            text(
                "SELECT m.role, o.mfa_required FROM membership m "
                "JOIN organization o ON o.id = m.org_id "
                "WHERE m.org_id = :o AND m.user_id = :u AND m.status = 'active'"
            ),
            {"o": org_id, "u": who.user_id},
        ).one_or_none()
        if row is not None:
            if row.mfa_required and not has_mfa(who, settings):
                raise problem(403, "mfa_required")
            yield OrgContext(org_id=org_id, user_id=who.user_id, role=Role(row.role), db=s)
            return
        grant = s.execute(
            text(
                "SELECT g.id, g.role FROM consultant_grant g "
                "WHERE g.org_id = :o AND g.user_id = :u AND g.revoked_at IS NULL "
                "AND g.expires_at > now() AND EXISTS (SELECT 1 FROM platform_role r "
                " WHERE r.user_id = :u AND r.role = 'consultant' AND r.revoked_at IS NULL)"
            ),
            {"o": org_id, "u": who.user_id},
        ).one_or_none()
        if grant is None:
            raise problem(404, "not_found")
        if not has_mfa(who, settings):  # consultants always need MFA
            raise problem(403, "mfa_required")
        _log_consultant_access(s, org_id, who.user_id, grant.id)
        yield OrgContext(
            org_id=org_id, user_id=who.user_id, role=Role(grant.role), db=s, grant_id=grant.id
        )


def _log_consultant_access(
    s: Session, org_id: uuid.UUID, user_id: uuid.UUID, gid: uuid.UUID
) -> None:
    recent = s.execute(
        text(
            "SELECT 1 FROM audit_event WHERE org_id = :o AND action = 'consultant.access' "
            "AND target = :t AND occurred_at > now() - CAST(:w AS interval) LIMIT 1"
        ),
        {"o": org_id, "t": f"grant:{gid}", "w": CONSULTANT_ACCESS_LOG_WINDOW},
    ).first()
    if recent is None:
        audit.record(s, org_id, user_id, "consultant.access", f"grant:{gid}", {})


@dataclass(frozen=True)
class PlatformContext:
    user_id: uuid.UUID
    db: Session


def platform_owner(
    who: Annotated[Principal, Depends(principal)],
    settings: Annotated[Settings, Depends(settings_dep)],
    engine: Annotated[Engine, Depends(engine_dep)],
) -> Iterator[PlatformContext]:
    """Owner console context (IAM-04). Not a tenant context: binds no organization."""
    with scoped_session(engine, user_id=who.user_id) as s:
        ok = s.execute(
            text(
                "SELECT 1 FROM platform_role WHERE user_id = :u AND role = 'platform_owner' "
                "AND revoked_at IS NULL"
            ),
            {"u": who.user_id},
        ).first()
        if ok is None:
            raise problem(404, "not_found")
        if not has_mfa(who, settings):
            raise problem(403, "mfa_required")
        bind(s, platform="owner")
        yield PlatformContext(user_id=who.user_id, db=s)


def require(perm: Perm):  # type: ignore[no-untyped-def]
    # scope="function": the transaction commits BEFORE the response is sent. With FastAPI's
    # default ("request") a client could get 2xx for a write that later fails to commit, and a
    # follow-up request could race the commit and miss the row (seen as flaky 404s in E2E).
    def checker(
        ctx: Annotated[OrgContext, Depends(org_context, scope="function")],
    ) -> OrgContext:
        if not allowed(ctx.role, perm):
            raise problem(403, "forbidden")
        return ctx

    return checker
