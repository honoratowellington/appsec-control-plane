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

from acp import org_purge


def _engine() -> Engine:
    url = os.environ.get("ACP_MIGRATION_DATABASE_URL")
    if not url:
        sys.exit("ACP_MIGRATION_DATABASE_URL is required (migrator credentials).")
    return create_engine(url)


def _actor() -> str:
    return f"cli:{getpass.getuser()}"


def _record(c: Connection, action: str, uid: uuid.UUID, detail: dict[str, Any]) -> None:
    c.execute(
        text(
            "INSERT INTO platform_audit_event (actor, action, target, detail) "
            "VALUES (:a, :act, :t, CAST(:d AS jsonb))"
        ),
        {"a": _actor(), "act": action, "t": f"user:{uid}", "d": json.dumps(detail)},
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
    args = p.parse_args(argv)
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
    }[args.cmd]
    with _engine().begin() as c:
        return handler(c, args)


if __name__ == "__main__":
    raise SystemExit(main())
