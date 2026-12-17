"""Login, callback and logout (IAM-01)."""

import logging
import re
import secrets
import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import RedirectResponse, Response
from sqlalchemy import Engine, text

from acp import audit
from acp.config import Settings
from acp.db import bind, scoped_session, tenant_session
from acp.deps import (
    Principal,
    engine_dep,
    principal,
    problem,
    settings_dep,
)
from acp.oidc import OidcClient, OidcError, pkce_pair
from acp.tokens import digest, new_token

log = logging.getLogger("acp.auth")
router = APIRouter(prefix="/auth", tags=["auth"])
PURGE_BATCH = 50
SAFE_NEXT = re.compile(r"^/(?![/\\])[A-Za-z0-9/_\-.?=&%]*$")
DOMAIN = re.compile(r"^[a-z0-9.-]{3,253}$")


def oidc_dep(request: Request) -> OidcClient:
    client: OidcClient = request.app.state.oidc
    return client


def safe_next(value: str | None) -> str:
    if value and len(value) <= 512 and SAFE_NEXT.match(value):
        return value
    return "/"


@router.get("/login")
def login(
    settings: Annotated[Settings, Depends(settings_dep)],
    engine: Annotated[Engine, Depends(engine_dep)],
    oidc: Annotated[OidcClient, Depends(oidc_dep)],
    next: Annotated[str | None, Query(max_length=512)] = None,  # noqa: A002
    sso: Annotated[str | None, Query(max_length=320)] = None,
) -> RedirectResponse:
    idp_hint = None
    if sso is not None:
        # Company login: an e-mail (or just its domain) selects the organization's IdP.
        domain = sso.strip().lower().rpartition("@")[2]
        if DOMAIN.match(domain):
            with scoped_session(engine) as s:
                idp_hint = s.execute(
                    text("SELECT acp_sso_alias(:d)"), {"d": domain}
                ).scalar_one_or_none()
        if idp_hint is None:
            return RedirectResponse(f"{settings.public_url}/?login_error=sso_unknown", 303)
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    verifier, challenge = pkce_pair()
    try:
        url = oidc.authorization_url(state, nonce, challenge, idp_hint)
    except OidcError:
        log.exception("OIDC discovery failed")
        raise problem(503, "idp_unavailable") from None
    with scoped_session(engine, login_state_hash=digest(state)) as s:
        # Public endpoint: every call also removes a bounded batch of dead login states and
        # sessions, so storage stays proportional to live logins (migration 0006).
        s.execute(text("SELECT acp_purge_expired_auth(:n)"), {"n": PURGE_BATCH})
        s.execute(
            text(
                "INSERT INTO oidc_login (state_hash, nonce, code_verifier, next_path, expires_at) "
                "VALUES (:h, :n, :v, :p, now() + make_interval(mins => :ttl))"
            ),
            {
                "h": digest(state),
                "n": nonce,
                "v": verifier,
                "p": safe_next(next),
                "ttl": settings.login_ttl_minutes,
            },
        )
    return RedirectResponse(url, status_code=303)


def audit_in_member_orgs(
    engine: Engine, user_id: uuid.UUID, action: str, detail: dict[str, object]
) -> None:
    """Sign-in and sign-out are not tied to one organization: record them in every org the
    user is an active member of, so each org's admins see who entered and left (SEC-04)."""
    with scoped_session(engine, user_id=user_id) as s:
        org_ids = s.execute(
            text("SELECT org_id FROM membership WHERE user_id = :u AND status = 'active'"),
            {"u": user_id},
        ).scalars()
        orgs = list(org_ids)
    for org_id in orgs:
        with tenant_session(engine, org_id) as t:
            audit.record(t, org_id, user_id, action, detail=detail)


@router.get("/callback")
def callback(
    settings: Annotated[Settings, Depends(settings_dep)],
    engine: Annotated[Engine, Depends(engine_dep)],
    oidc: Annotated[OidcClient, Depends(oidc_dep)],
    state: Annotated[str, Query(max_length=128)],
    code: Annotated[str | None, Query(max_length=2048)] = None,
    error: Annotated[str | None, Query(max_length=128)] = None,
) -> RedirectResponse:
    state_hash = digest(state)
    with scoped_session(engine, login_state_hash=state_hash) as s:
        login_row = s.execute(
            text(
                "UPDATE oidc_login SET consumed_at = now() WHERE state_hash = :h "
                "AND consumed_at IS NULL AND expires_at > now() "
                "RETURNING nonce, code_verifier, next_path"
            ),
            {"h": state_hash},
        ).one_or_none()
    if login_row is None:
        raise problem(400, "login_state_invalid")
    if error or not code:
        return RedirectResponse(f"{settings.public_url}/?login_error=1", status_code=303)
    try:
        ident = oidc.exchange(code, login_row.code_verifier, login_row.nonce)
    except OidcError:
        log.exception("OIDC code exchange failed")
        raise problem(401, "login_failed") from None
    if ident.idp is not None:
        # A company IdP may only sign in addresses of the domains tied to it (ADR-0023).
        with scoped_session(engine) as s:
            domains = s.execute(
                text("SELECT acp_sso_domains(:a)"), {"a": ident.idp}
            ).scalar_one_or_none()
        if not domains or ident.email.rpartition("@")[2] not in domains:
            log.warning("SSO login refused: e-mail outside the domains of %s", ident.idp)
            return RedirectResponse(f"{settings.public_url}/?login_error=sso_domain", 303)

    session_raw, session_hash = new_token()
    csrf_raw, csrf_hash = new_token()
    with scoped_session(engine, oidc_iss=ident.issuer, oidc_sub=ident.subject) as s:
        user_id = s.execute(
            text("SELECT id FROM app_user WHERE issuer = :i AND subject = :s"),
            {"i": ident.issuer, "s": ident.subject},
        ).scalar_one_or_none()
        if user_id is None:
            user_id = uuid.uuid4()
            bind(s, user_id=user_id)
            s.execute(
                text(
                    "INSERT INTO app_user "
                    "(id, issuer, subject, email, email_verified, display_name) "
                    "VALUES (:id, :i, :s, :e, :v, :n)"
                ),
                {
                    "id": user_id,
                    "i": ident.issuer,
                    "s": ident.subject,
                    "e": ident.email,
                    "v": ident.email_verified,
                    "n": ident.name,
                },
            )
        else:
            bind(s, user_id=user_id)
            disabled = s.execute(
                text(
                    "UPDATE app_user SET email = :e, email_verified = :v, display_name = :n "
                    "WHERE id = :id RETURNING disabled_at"
                ),
                {"id": user_id, "e": ident.email, "v": ident.email_verified, "n": ident.name},
            ).scalar_one()
            if disabled is not None:
                raise problem(403, "account_disabled")
        s.execute(
            text(
                "INSERT INTO user_session (token_hash, csrf_hash, user_id, amr, idp, expires_at) "
                "VALUES (:t, :c, :u, :a, :idp, now() + make_interval(mins => :ttl))"
            ),
            {
                "t": session_hash,
                "c": csrf_hash,
                "u": user_id,
                "a": list(ident.amr),
                "idp": ident.idp,
                "ttl": settings.session_ttl_minutes,
            },
        )
    detail: dict[str, object] = {"amr": list(ident.amr)}
    if ident.idp:
        detail["idp"] = ident.idp
    audit_in_member_orgs(engine, user_id, "auth.login", detail)
    response = RedirectResponse(f"{settings.public_url}{login_row.next_path}", status_code=303)
    max_age = int(timedelta(minutes=settings.session_ttl_minutes).total_seconds())
    response.set_cookie(
        settings.session_cookie,
        session_raw,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        settings.csrf_cookie,
        csrf_raw,
        max_age=max_age,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="strict",
        path="/",
    )
    return response


@router.post("/logout", status_code=204)
def logout(
    settings: Annotated[Settings, Depends(settings_dep)],
    who: Annotated[Principal, Depends(principal)],
    engine: Annotated[Engine, Depends(engine_dep)],
) -> Response:
    with scoped_session(engine, user_id=who.user_id) as s:
        s.execute(
            text("UPDATE user_session SET revoked_at = now() WHERE id = :id AND user_id = :u"),
            {"id": who.session_id, "u": who.user_id},
        )
    audit_in_member_orgs(engine, who.user_id, "auth.logout", {})
    response = Response(status_code=204)
    for name in (settings.session_cookie, settings.csrf_cookie):
        response.delete_cookie(name, path="/", secure=settings.cookie_secure)
    return response
