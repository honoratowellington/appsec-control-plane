"""Operator CLI (break-glass): grant or revoke platform roles.

Runs with the migrator credentials (ACP_MIGRATION_DATABASE_URL), the only path allowed to
grant or revoke platform_owner. The person must have signed in at least once.

    python -m acp.cli platform-role grant --email owner@example.com --role platform_owner
    python -m acp.cli platform-role revoke --email owner@example.com --role platform_owner
    python -m acp.cli platform-role list
"""

import argparse
import getpass
import json
import os
import sys

from sqlalchemy import Engine, create_engine, text


def _engine() -> Engine:
    url = os.environ.get("ACP_MIGRATION_DATABASE_URL")
    if not url:
        sys.exit("ACP_MIGRATION_DATABASE_URL is required (migrator credentials).")
    return create_engine(url)


def _actor() -> str:
    return f"cli:{getpass.getuser()}"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="acp.cli")
    sub = p.add_subparsers(dest="cmd", required=True)
    pr = sub.add_parser("platform-role")
    pr.add_argument("action", choices=["grant", "revoke", "list"])
    pr.add_argument("--email")
    pr.add_argument("--role", choices=["platform_owner", "consultant"])
    args = p.parse_args(argv)

    with _engine().begin() as c:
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
        if not args.email or not args.role:
            p.error("--email and --role are required")
        users = c.execute(
            text(
                "SELECT id FROM app_user WHERE lower(email) = lower(:e) "
                "AND email_verified AND disabled_at IS NULL"
            ),
            {"e": args.email},
        ).all()
        if len(users) != 1:
            print(
                f"Expected exactly one verified user with that e-mail, found {len(users)}. "
                "The person must sign in once first.",
                file=sys.stderr,
            )
            return 2
        uid = users[0].id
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
            c.execute(
                text(
                    "INSERT INTO platform_audit_event (actor, action, target, detail) "
                    "VALUES (:a, :act, :t, CAST(:d AS jsonb))"
                ),
                {
                    "a": _actor(),
                    "act": f"staff.{args.action}",
                    "t": f"user:{uid}",
                    "d": json.dumps({"role": args.role}),
                },
            )
        print(f"{args.action}: {'done' if n else 'no change'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
