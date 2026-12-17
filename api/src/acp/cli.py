"""Operator CLI (break-glass): platform roles and incident containment.

Runs with the migrator credentials (ACP_MIGRATION_DATABASE_URL), the only path allowed to
grant or revoke platform_owner, disable an account or revoke all of a user's sessions.
Every change is written to platform_audit_event. The person must have signed in at least once.

    python -m acp.cli platform-role grant --email owner@example.com --role platform_owner
    python -m acp.cli platform-role revoke --email owner@example.com --role platform_owner
    python -m acp.cli platform-role list
    python -m acp.cli sessions revoke --email someone@example.com --reason "laptop perdido"
    python -m acp.cli user disable --email someone@example.com --reason "conta comprometida"
    python -m acp.cli user enable --email someone@example.com --reason "credenciais trocadas"
    python -m acp.cli org list
    python -m acp.cli org delete --org-id <uuid> --confirm-name "<nome exato>" \
        --reason "fim do contrato" [--yes] [--without-export]

    python -m acp.cli sso set --org-id <uuid> --alias acme-saml --domains acme.com.br,acme.com \
        [--required] [--idp-mfa] --reason "contrato Enterprise"
    python -m acp.cli sso show --org-id <uuid>
    python -m acp.cli sso clear --org-id <uuid> --reason "cliente voltou ao login comum"

    python -m acp.cli demo create --admin-email voce@empresa.com.br [--replace] [--name "..."]

`demo create` builds a demonstration organization with 13 weeks of fictitious history and makes
the given person (who signed in once) its Administrator (docs/ops/DEMONSTRACAO.md).
`sso` ties a Keycloak identity provider (created by deploy/keycloak/add-saml-idp.sh) to one
organization (ADR-0023, docs/ops/SSO-SAML.md).

`org delete` without --yes only shows what would be deleted. With --yes it deletes the
organization and everything it holds, in one transaction, only if its contract is "ended" in
the Owner console (docs/ops/RUNBOOK-INCIDENTES.md, "Encerramento de cliente").
"""

import argparse
import getpass
import json
import os
import sys
import uuid
from typing import Any

from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.exc import DBAPIError

from acp import demo_seed, org_purge


def _engine() -> Engine:
    url = os.environ.get("ACP_MIGRATION_DATABASE_URL")
    if not url:
        sys.exit("ACP_MIGRATION_DATABASE_URL is required (migrator credentials).")
    return create_engine(url)


def _actor() -> str:
    return f"cli:{getpass.getuser()}"


def _record(
    c: Connection, action: str, uid: uuid.UUID, detail: dict[str, Any], kind: str = "user"
) -> None:
    c.execute(
        text(
            "INSERT INTO platform_audit_event (actor, action, target, detail) "
            "VALUES (:a, :act, :t, CAST(:d AS jsonb))"
        ),
        {"a": _actor(), "act": action, "t": f"{kind}:{uid}", "d": json.dumps(detail)},
    )


def _find_user(c: Connection, email: str, *, include_disabled: bool = False) -> uuid.UUID | None:
    cond = "" if include_disabled else " AND disabled_at IS NULL"
    users = c.execute(
        text(f"SELECT id FROM app_user WHERE lower(email) = lower(:e) AND email_verified{cond}"),  # noqa: S608
        {"e": email},
    ).all()
    if len(users) != 1:
        print(
            f"Expected exactly one verified user with that e-mail, found {len(users)}. "
            "The person must sign in once first.",
            file=sys.stderr,
        )
        return None
    return uuid.UUID(str(users[0].id))


def _revoke_sessions(c: Connection, uid: uuid.UUID) -> int:
    return c.execute(
        text(
            "UPDATE user_session SET revoked_at = now() "
            "WHERE user_id = :u AND revoked_at IS NULL AND expires_at > now()"
        ),
        {"u": uid},
    ).rowcount


def _platform_role(c: Connection, args: argparse.Namespace) -> int:
    if args.action == "list":
        rows = c.execute(
            text(
                "SELECT u.email, r.role, r.granted_at FROM platform_role r "
                "JOIN app_user u ON u.id = r.user_id WHERE r.revoked_at IS NULL "
                "ORDER BY r.role, u.email"
            )
        ).all()
        for r in rows:
            print(f"{r.role}\t{r.email}\t{r.granted_at:%Y-%m-%d}")
        return 0
    uid = _find_user(c, args.email)
    if uid is None:
        return 2
    if args.action == "grant":
        n = c.execute(
            text(
                "INSERT INTO platform_role (user_id, role, granted_by) "
                "SELECT :u, :r, :by WHERE NOT EXISTS (SELECT 1 FROM platform_role "
                "WHERE user_id = :u AND role = :r AND revoked_at IS NULL)"
            ),
            {"u": uid, "r": args.role, "by": _actor()},
        ).rowcount
    else:
        n = c.execute(
            text(
                "UPDATE platform_role SET revoked_at = now(), revoked_by = :by "
                "WHERE user_id = :u AND role = :r AND revoked_at IS NULL"
            ),
            {"u": uid, "r": args.role, "by": _actor()},
        ).rowcount
    if n:
        _record(c, f"staff.{args.action}", uid, {"role": args.role})
    print(f"{args.action}: {'done' if n else 'no change'}")
    return 0


def _sessions(c: Connection, args: argparse.Namespace) -> int:
    uid = _find_user(c, args.email, include_disabled=True)
    if uid is None:
        return 2
    n = _revoke_sessions(c, uid)
    _record(c, "sessions.revoke", uid, {"sessions": n, "reason": args.reason})
    print(f"revoked sessions: {n}")
    return 0


def _user(c: Connection, args: argparse.Namespace) -> int:
    uid = _find_user(c, args.email, include_disabled=True)
    if uid is None:
        return 2
    if args.action == "disable":
        n = c.execute(
            text("UPDATE app_user SET disabled_at = now() WHERE id = :u AND disabled_at IS NULL"),
            {"u": uid},
        ).rowcount
        sessions = _revoke_sessions(c, uid)
        detail: dict[str, Any] = {"sessions": sessions, "reason": args.reason}
    else:
        n = c.execute(
            text(
                "UPDATE app_user SET disabled_at = NULL WHERE id = :u AND disabled_at IS NOT NULL"
            ),
            {"u": uid},
        ).rowcount
        detail = {"reason": args.reason}
    if n:
        _record(c, f"user.{args.action}", uid, detail)
    print(f"{args.action}: {'done' if n else 'no change'}")
    return 0


def _org(c: Connection, args: argparse.Namespace) -> int:
    if args.action == "list":
        for r in c.execute(
            text("SELECT id, name, created_at FROM organization ORDER BY created_at")
        ):
            print(f"{r.id}\t{r.created_at:%Y-%m-%d}\t{r.name}")
        return 0
    try:
        org_id = uuid.UUID(args.org_id)
    except ValueError:
        print("--org-id is not a UUID.", file=sys.stderr)
        return 2
    p = org_purge.plan(c, org_id)
    if p is None:
        print("Organization not found.", file=sys.stderr)
        return 2
    print(f"Organization: {p.name} ({p.org_id})")
    print(f"Contract: {p.contract_status or 'none'}{' · demonstration' if p.demo else ''}")
    print(f"Last export by the customer: {p.last_export_at or 'never'}")
    for t, n in p.rows.items():
        if n:
            print(f"  {t}: {n}")
    print(f"Accounts that exist only for this organization: {len(p.users)}")
    if args.confirm_name != p.name:
        print("--confirm-name does not match the organization name exactly.", file=sys.stderr)
        return 2
    if p.contract_status != "ended" and not p.demo:
        print("The contract must be 'ended' in the Owner console before deleting.", file=sys.stderr)
        return 2
    if p.last_export_at is None and not (args.without_export or p.demo):
        print(
            "The customer never exported its data. Ask for the export first, or pass "
            "--without-export if they declined it.",
            file=sys.stderr,
        )
        return 2
    if not args.yes:
        print("Dry run: nothing deleted. Repeat with --yes to delete.")
        return 0
    result = org_purge.purge(c, p)
    c.execute(
        text(
            "INSERT INTO platform_audit_event (actor, action, target, detail) "
            "VALUES (:a, 'org.delete', :t, CAST(:d AS jsonb))"
        ),
        {
            "a": _actor(),
            "t": f"org:{p.org_id}",
            "d": json.dumps(
                {
                    "name": p.name,
                    "reason": args.reason,
                    "demo": p.demo,
                    "contract": p.contract_status,
                    "last_export_at": p.last_export_at,
                    "rows": result.rows,
                    "users_deleted": len(result.users_deleted),
                    "users_kept": len(result.users_kept),
                }
            ),
        },
    )
    print(f"Deleted {sum(result.rows.values())} rows.")
    if result.users_deleted:
        print("Accounts deleted here. Delete them in Keycloak too (Users > search > Delete):")
        for e in result.users_deleted:
            print(f"  {e}")
    if result.users_kept:
        print("Accounts kept (still referenced elsewhere):")
        for e in result.users_kept:
            print(f"  {e}")
    return 0


def _tenant_audit(c: Connection, org_id: uuid.UUID, action: str, detail: dict[str, Any]) -> None:
    c.execute(text("SELECT set_config('app.org_id', :o, true)"), {"o": str(org_id)})
    c.execute(
        text(
            "INSERT INTO audit_event (org_id, actor, action, target, detail) "
            "VALUES (:o, :a, :act, :t, CAST(:d AS jsonb))"
        ),
        {"o": org_id, "a": _actor(), "act": action, "t": f"org:{org_id}", "d": json.dumps(detail)},
    )
    c.execute(text("SELECT set_config('app.org_id', '', true)"))


def _sso(c: Connection, args: argparse.Namespace) -> int:
    try:
        org_id = uuid.UUID(args.org_id)
    except ValueError:
        print("--org-id is not a UUID.", file=sys.stderr)
        return 2
    name = c.execute(
        text("SELECT name FROM organization WHERE id = :o"), {"o": org_id}
    ).scalar_one_or_none()
    if name is None:
        print("Organization not found.", file=sys.stderr)
        return 2
    current = c.execute(
        text("SELECT idp_alias, domains, required, idp_mfa FROM org_sso WHERE org_id = :o"),
        {"o": org_id},
    ).one_or_none()
    if args.action == "show":
        if current is None:
            print(f"{name}: no company login")
        else:
            print(
                f"{name}: alias={current.idp_alias} domains={','.join(current.domains)} "
                f"required={current.required} idp_mfa={current.idp_mfa}"
            )
        return 0
    if args.action == "clear":
        if current is None:
            print("clear: no change")
            return 0
        c.execute(text("DELETE FROM org_sso WHERE org_id = :o"), {"o": org_id})
        detail: dict[str, Any] = {"alias": current.idp_alias, "reason": args.reason}
        _record(c, "sso.clear", org_id, detail, kind="org")
        _tenant_audit(c, org_id, "org.sso_clear", detail)
        print("clear: done")
        return 0
    domains = sorted({d.strip().lower() for d in args.domains.split(",") if d.strip()})
    sp = c.begin_nested()
    try:
        c.execute(
            text(
                "INSERT INTO org_sso (org_id, idp_alias, domains, required, idp_mfa, updated_by) "
                "VALUES (:o, :a, :d, :r, :m, :by) ON CONFLICT (org_id) DO UPDATE SET "
                "idp_alias = EXCLUDED.idp_alias, domains = EXCLUDED.domains, "
                "required = EXCLUDED.required, idp_mfa = EXCLUDED.idp_mfa, "
                "updated_by = EXCLUDED.updated_by, updated_at = now()"
            ),
            {
                "o": org_id,
                "a": args.alias,
                "d": domains,
                "r": args.required,
                "m": args.idp_mfa,
                "by": _actor(),
            },
        )
        sp.commit()
    except DBAPIError as exc:
        sp.rollback()
        print(f"Refused by the database: {str(exc.orig).splitlines()[0]}", file=sys.stderr)
        return 2
    detail = {
        "alias": args.alias,
        "domains": domains,
        "required": args.required,
        "idp_mfa": args.idp_mfa,
        "reason": args.reason,
    }
    _record(c, "sso.set", org_id, detail, kind="org")
    _tenant_audit(c, org_id, "org.sso_set", detail)
    print(f"set: {name} -> {args.alias} ({', '.join(domains)})")
    return 0


def _demo(c: Connection, args: argparse.Namespace) -> int:
    admin = demo_seed.find_admin(c, args.admin_email)
    if admin is None:
        print(
            "Expected exactly one verified, enabled user with that e-mail. "
            "The person must sign in once first.",
            file=sys.stderr,
        )
        return 2
    if demo_seed.existing(c, args.name):
        if not args.replace:
            print(
                "A demonstration with this name already exists. Pass --replace to recreate it.",
                file=sys.stderr,
            )
            return 2
        print(f"replaced: {demo_seed.replace(c, args.name)}")
    org_id = demo_seed.create(c, admin, args.name)
    c.execute(
        text(
            "INSERT INTO platform_audit_event (actor, action, target, detail) "
            "VALUES (:a, 'demo.create', :t, CAST(:d AS jsonb))"
        ),
        {"a": _actor(), "t": f"org:{org_id}", "d": json.dumps({"name": args.name})},
    )
    print(f"created: {args.name} ({org_id}), administrator {args.admin_email}")
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="acp.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("platform-role", help="grant, revoke or list platform roles")
    pr.add_argument("action", choices=["grant", "revoke", "list"])
    pr.add_argument("--email")
    pr.add_argument("--role", choices=["platform_owner", "consultant"])
    se = sub.add_parser("sessions", help="revoke every active session of a user")
    se.add_argument("action", choices=["revoke"])
    se.add_argument("--email", required=True)
    se.add_argument("--reason", required=True)
    us = sub.add_parser("user", help="disable or re-enable an account")
    us.add_argument("action", choices=["disable", "enable"])
    us.add_argument("--email", required=True)
    us.add_argument("--reason", required=True)
    og = sub.add_parser("org", help="list organizations or delete one at the end of a contract")
    og.add_argument("action", choices=["list", "delete"])
    og.add_argument("--org-id")
    og.add_argument("--confirm-name", help="the organization name, exactly")
    og.add_argument("--reason")
    og.add_argument("--yes", action="store_true", help="delete (without it: dry run)")
    og.add_argument(
        "--without-export", action="store_true", help="the customer declined the export"
    )
    ss = sub.add_parser("sso", help="tie a company login (SAML via Keycloak) to an organization")
    ss.add_argument("action", choices=["set", "show", "clear"])
    ss.add_argument("--org-id", required=True)
    ss.add_argument("--alias", help="Keycloak identity provider alias")
    ss.add_argument("--domains", help="comma-separated e-mail domains the IdP may sign in")
    ss.add_argument("--required", action="store_true", help="members must use this login")
    ss.add_argument("--idp-mfa", action="store_true", help="the contract says the IdP enforces MFA")
    ss.add_argument("--reason")
    de = sub.add_parser("demo", help="create a demonstration organization (fictitious data)")
    de.add_argument("action", choices=["create"])
    de.add_argument("--admin-email", required=True)
    de.add_argument("--name", default=demo_seed.DEFAULT_NAME)
    de.add_argument("--replace", action="store_true", help="delete and recreate it")
    args = p.parse_args(argv)
    if args.cmd == "sso" and args.action != "show":
        if args.action == "set" and not (args.alias and args.domains):
            p.error("--alias and --domains are required")
        if not args.reason or len(args.reason.strip()) < 10:
            p.error("--reason needs at least 10 characters")
    if args.cmd == "org" and args.action == "delete":
        if not (args.org_id and args.confirm_name is not None and args.reason):
            p.error("--org-id, --confirm-name and --reason are required")
        if len(args.reason.strip()) < 10:
            p.error("--reason needs at least 10 characters")
    if args.cmd == "platform-role" and args.action != "list" and not (args.email and args.role):
        p.error("--email and --role are required")
    if args.cmd in ("sessions", "user") and len(args.reason.strip()) < 10:
        p.error("--reason needs at least 10 characters")

    handler = {
        "platform-role": _platform_role,
        "sessions": _sessions,
        "user": _user,
        "org": _org,
        "sso": _sso,
        "demo": _demo,
    }[args.cmd]
    with _engine().begin() as c:
        return handler(c, args)


if __name__ == "__main__":
    raise SystemExit(main())
