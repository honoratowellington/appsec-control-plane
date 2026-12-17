"""Policy Center routes (ADR-0013): desired policy, versioned and audited.

Rules in "enforce" mode are applied by the merge gate (ADR-0022) in the customer's CI, never
by changing any SCM setting from here.
"""

import json
import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import text
from sqlalchemy.orm import Session

from acp import audit
from acp.deps import OrgContext, problem, require
from acp.inventory_routes import _get_asset, _get_system
from acp.policy_rules import (
    EffectiveRule,
    GateContext,
    PolicyViolation,
    Rule,
    RuleSet,
    ScopeType,
    check_rules,
    effective,
    recommended_template,
)
from acp.rbac import Perm, scope_limited

router = APIRouter(prefix="/v1/orgs/{org_id}", tags=["policies"])

# Every policy payload says plainly that no SCM setting is changed from here: blocking happens
# only through the check in the customer's CI (ADR-0022).
APPLIED_STATE: Literal["desired_only"] = "desired_only"


class PolicyOut(BaseModel):
    scope_type: ScopeType
    scope_id: uuid.UUID | None
    scope_name: str
    version: int
    rules: list[Rule]
    comment: str
    updated_at: datetime | None
    updated_by_email: str | None
    state: Literal["desired_only"] = APPLIED_STATE


class PolicyPut(BaseModel):
    model_config = ConfigDict(extra="forbid")

    base_version: int = Field(ge=0)
    rules: list[dict[str, Any]] = Field(max_length=10)
    comment: str = Field(default="", max_length=2000)
    confirm_high_only: bool = False


class VersionOut(BaseModel):
    version: int
    rules: list[Rule]
    comment: str
    created_by_email: str | None
    created_at: datetime


class Template(BaseModel):
    id: str
    rules: list[Rule]


class EffectiveContext(BaseModel):
    system_id: uuid.UUID | None
    system_name: str | None
    modules: list[EffectiveRule]


class EffectiveOut(BaseModel):
    target_type: Literal["system", "asset"]
    target_id: uuid.UUID
    contexts: list[EffectiveContext]
    state: Literal["desired_only"] = APPLIED_STATE


def _scope(ctx: OrgContext, scope_type: ScopeType, scope_key: str) -> tuple[uuid.UUID | None, str]:
    """Resolve and authorize the scope. Returns (scope_id, display name)."""
    if scope_type == "org":
        if scope_key != "org":
            raise problem(404, "not_found")
        name = ctx.db.execute(
            text("SELECT name FROM organization WHERE id = :o"), {"o": ctx.org_id}
        ).scalar_one()
        return None, str(name)
    try:
        sid = uuid.UUID(scope_key)
    except ValueError:
        raise problem(404, "not_found") from None
    if scope_type == "system":
        return sid, _get_system(ctx, sid).name  # applies developer scope
    return sid, _get_asset(ctx, sid).name


def _current(ctx: OrgContext, scope_type: ScopeType, scope_id: uuid.UUID | None) -> Any:
    return _current_in(ctx.db, ctx.org_id, scope_type, scope_id)


def _current_in(
    db: Session, org_id: uuid.UUID, scope_type: ScopeType, scope_id: uuid.UUID | None
) -> Any:
    return db.execute(
        text(
            "SELECT p.id, p.current_version, v.rules, v.comment, v.created_at, u.email "
            "FROM policy p LEFT JOIN policy_version v ON v.policy_id = p.id "
            " AND v.version = p.current_version "
            "LEFT JOIN app_user u ON u.id = v.created_by "
            "WHERE p.org_id = :o AND p.scope_type = :t AND p.scope_id IS NOT DISTINCT FROM :s"
        ),
        {"o": org_id, "t": scope_type, "s": scope_id},
    ).one_or_none()


def _ruleset(raw: Any) -> RuleSet:
    return RuleSet(rules=raw or [])


@router.get("/policy-templates", response_model=list[Template])
def templates(ctx: Annotated[OrgContext, Depends(require(Perm.POLICY_READ))]) -> list[Template]:
    return [Template(id="recommended", rules=recommended_template().rules)]


@router.get("/policies", response_model=list[PolicyOut])
def list_policies(
    ctx: Annotated[OrgContext, Depends(require(Perm.POLICY_READ))],
) -> list[PolicyOut]:
    rows = ctx.db.execute(
        text(
            "SELECT p.scope_type, p.scope_id, p.current_version, v.rules, v.comment, v.created_at, "
            "u.email, COALESCE(s.name, a.name, o.name) AS scope_name "
            "FROM policy p JOIN policy_version v ON v.policy_id = p.id "
            " AND v.version = p.current_version "
            "LEFT JOIN app_user u ON u.id = v.created_by "
            "LEFT JOIN system s ON p.scope_type = 'system' AND s.id = p.scope_id "
            "LEFT JOIN asset a ON p.scope_type = 'asset' AND a.id = p.scope_id "
            "JOIN organization o ON o.id = p.org_id "
            "WHERE p.org_id = :o ORDER BY array_position(ARRAY['org','system','asset'], "
            " p.scope_type), scope_name"
        ),
        {"o": ctx.org_id},
    ).all()
    out = []
    for r in rows:
        if scope_limited(ctx.role) and r.scope_type != "org":
            try:
                _scope(ctx, r.scope_type, str(r.scope_id))
            except HTTPException:  # out of the developer's scope: omit, do not reveal
                continue
        out.append(
            PolicyOut(
                scope_type=r.scope_type,
                scope_id=r.scope_id,
                scope_name=r.scope_name,
                version=r.current_version,
                rules=_ruleset(r.rules).rules,
                comment=r.comment,
                updated_at=r.created_at,
                updated_by_email=r.email,
            )
        )
    return out


@router.get("/policies/effective", response_model=EffectiveOut)
def effective_policy(
    ctx: Annotated[OrgContext, Depends(require(Perm.POLICY_READ))],
    system_id: uuid.UUID | None = None,
    asset_id: uuid.UUID | None = None,
) -> EffectiveOut:
    """Per-module precedence asset > system > organization.

    An asset shared by several systems gets one context per system, so differing
    system policies are visible instead of silently merged.
    """
    if (system_id is None) == (asset_id is None):
        raise problem(422, "exactly_one_target")
    org_layer = _layer(ctx, "org", None)
    if system_id is not None:
        system = _get_system(ctx, system_id)
        layers: dict[ScopeType, RuleSet | None] = {
            "org": org_layer,
            "system": _layer(ctx, "system", system_id),
        }
        return EffectiveOut(
            target_type="system",
            target_id=system_id,
            contexts=[
                EffectiveContext(
                    system_id=system_id, system_name=system.name, modules=effective(layers)
                )
            ],
        )
    assert asset_id is not None
    asset = _get_asset(ctx, asset_id)
    asset_layer = _layer(ctx, "asset", asset_id)
    contexts = [
        EffectiveContext(
            system_id=s.id,
            system_name=s.name,
            modules=effective(
                {"org": org_layer, "system": _layer(ctx, "system", s.id), "asset": asset_layer}
            ),
        )
        for s in asset.systems
    ] or [
        EffectiveContext(
            system_id=None,
            system_name=None,
            modules=effective({"org": org_layer, "asset": asset_layer}),
        )
    ]
    return EffectiveOut(target_type="asset", target_id=asset_id, contexts=contexts)


def _layer(ctx: OrgContext, scope_type: ScopeType, scope_id: uuid.UUID | None) -> RuleSet | None:
    return _layer_in(ctx.db, ctx.org_id, scope_type, scope_id)


def _layer_in(
    db: Session, org_id: uuid.UUID, scope_type: ScopeType, scope_id: uuid.UUID | None
) -> RuleSet | None:
    row = _current_in(db, org_id, scope_type, scope_id)
    return _ruleset(row.rules) if row is not None and row.current_version > 0 else None


def gate_contexts(db: Session, org_id: uuid.UUID, asset_id: uuid.UUID) -> list[GateContext]:
    """Effective policy of a repository, one context per linked system (as /policies/effective).

    Used by the merge gate, which has no user and so no developer scope to apply.
    """
    org_layer = _layer_in(db, org_id, "org", None)
    asset_layer = _layer_in(db, org_id, "asset", asset_id)
    systems = db.execute(
        text(
            "SELECT s.id, s.name FROM system_asset l JOIN system s ON s.id = l.system_id "
            "WHERE l.asset_id = :a AND l.unlinked_at IS NULL ORDER BY lower(s.name), s.id"
        ),
        {"a": asset_id},
    ).all()
    if not systems:
        return [GateContext(None, effective({"org": org_layer, "asset": asset_layer}))]
    return [
        GateContext(
            s.name,
            effective(
                {
                    "org": org_layer,
                    "system": _layer_in(db, org_id, "system", s.id),
                    "asset": asset_layer,
                }
            ),
        )
        for s in systems
    ]


@router.get("/policies/{scope_type}/{scope_key}", response_model=PolicyOut)
def get_policy(
    scope_type: ScopeType,
    scope_key: str,
    ctx: Annotated[OrgContext, Depends(require(Perm.POLICY_READ))],
) -> PolicyOut:
    scope_id, name = _scope(ctx, scope_type, scope_key)
    row = _current(ctx, scope_type, scope_id)
    if row is None:
        return PolicyOut(
            scope_type=scope_type,
            scope_id=scope_id,
            scope_name=name,
            version=0,
            rules=[],
            comment="",
            updated_at=None,
            updated_by_email=None,
        )
    return PolicyOut(
        scope_type=scope_type,
        scope_id=scope_id,
        scope_name=name,
        version=row.current_version,
        rules=_ruleset(row.rules).rules,
        comment=row.comment,
        updated_at=row.created_at,
        updated_by_email=row.email,
    )


@router.put("/policies/{scope_type}/{scope_key}", response_model=PolicyOut)
def put_policy(
    scope_type: ScopeType,
    scope_key: str,
    body: PolicyPut,
    ctx: Annotated[OrgContext, Depends(require(Perm.POLICY_MANAGE))],
) -> PolicyOut:
    scope_id, _ = _scope(ctx, scope_type, scope_key)
    try:
        rule_set = RuleSet.model_validate({"rules": body.rules})
    except ValidationError as exc:
        errors = [
            {"loc": [str(x) for x in e["loc"]], "msg": e["msg"]}
            for e in exc.errors(include_url=False)
        ]
        raise HTTPException(422, {"code": "invalid_rules", "errors": errors}) from None
    try:
        check_rules(rule_set, body.confirm_high_only)
    except PolicyViolation as v:
        raise HTTPException(422, {"code": v.code, "modules": v.modules}) from None

    if scope_type != "org":
        _assert_active_target(ctx, scope_type, scope_id)
    row = _current(ctx, scope_type, scope_id)
    current = row.current_version if row else 0
    if current != body.base_version:
        raise problem(409, "version_conflict")
    if row is None:
        policy_id = ctx.db.execute(
            text(
                "INSERT INTO policy (org_id, scope_type, scope_id) VALUES (:o, :t, :s) RETURNING id"
            ),
            {"o": ctx.org_id, "t": scope_type, "s": scope_id},
        ).scalar_one()
    else:
        policy_id = row.id
    new_version = current + 1
    updated = ctx.db.execute(
        text(
            "UPDATE policy SET current_version = :n, updated_at = now() "
            "WHERE id = :p AND current_version = :c RETURNING id"
        ),
        {"n": new_version, "p": policy_id, "c": current},
    ).scalar_one_or_none()
    if updated is None:
        raise problem(409, "version_conflict")
    payload = rule_set.model_dump(mode="json")["rules"]
    ctx.db.execute(
        text(
            "INSERT INTO policy_version (org_id, policy_id, version, rules, comment, created_by) "
            "VALUES (:o, :p, :v, CAST(:r AS jsonb), :c, :u)"
        ),
        {
            "o": ctx.org_id,
            "p": policy_id,
            "v": new_version,
            "r": json.dumps(payload),
            "c": body.comment,
            "u": ctx.user_id,
        },
    )
    audit.record(
        ctx.db,
        ctx.org_id,
        ctx.user_id,
        "policy.version",
        f"{scope_type}:{scope_id or 'org'}",
        {
            "version": new_version,
            "modules": [r.module for r in rule_set.rules],
            "high_only_confirmed": [r.module for r in rule_set.rules if r.high_only],
            "enforced": [r.module for r in rule_set.rules if r.mode == "enforce"],
            "state": APPLIED_STATE,
        },
    )
    return get_policy(scope_type, scope_key, ctx)


def _assert_active_target(
    ctx: OrgContext, scope_type: ScopeType, scope_id: uuid.UUID | None
) -> None:
    assert scope_id is not None
    if scope_type == "system" and _get_system(ctx, scope_id).status != "active":
        raise problem(409, "system_decommissioned")
    if scope_type == "asset" and _get_asset(ctx, scope_id).status != "active":
        raise problem(409, "asset_retired")


@router.get("/policies/{scope_type}/{scope_key}/versions", response_model=list[VersionOut])
def policy_versions(
    scope_type: ScopeType,
    scope_key: str,
    ctx: Annotated[OrgContext, Depends(require(Perm.POLICY_READ))],
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> list[VersionOut]:
    scope_id, _ = _scope(ctx, scope_type, scope_key)
    rows = ctx.db.execute(
        text(
            "SELECT v.version, v.rules, v.comment, u.email AS created_by_email, v.created_at "
            "FROM policy_version v JOIN policy p ON p.id = v.policy_id "
            "LEFT JOIN app_user u ON u.id = v.created_by "
            "WHERE p.org_id = :o AND p.scope_type = :t AND p.scope_id IS NOT DISTINCT FROM :s "
            "ORDER BY v.version DESC LIMIT :l"
        ),
        {"o": ctx.org_id, "t": scope_type, "s": scope_id, "l": limit},
    ).all()
    return [
        VersionOut(
            version=r.version,
            rules=_ruleset(r.rules).rules,
            comment=r.comment,
            created_by_email=r.created_by_email,
            created_at=r.created_at,
        )
        for r in rows
    ]
