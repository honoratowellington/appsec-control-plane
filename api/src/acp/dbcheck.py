"""Backup manifest and restore verification (SEC-05).

    python -m acp.dbcheck manifest --url <superuser URL of the source>  > manifest.json
    python -m acp.dbcheck verify --url <superuser URL of the restored DB> --manifest manifest.json \
        [--app-url <acp_app URL of the restored DB>]

`manifest` records what a restore must reproduce: schema version, every table with its row
count and a content digest, RLS policies, triggers and SECURITY DEFINER functions. `verify`
compares a restored database with that manifest and checks the security invariants that a
careless restore can lose: forced RLS on every table, runtime role without BYPASSRLS or
superuser, append-only triggers. With --app-url it also connects as `acp_app` and confirms that
tenant tables return no rows without an organization context (default deny).

Needs a superuser (or equivalent) URL because row counts must see every tenant. Never point it
at a database you are not authorized to read; the manifest holds counts and hashes, no data.
"""

import argparse
import json
import sys
from typing import Any

from sqlalchemy import Connection, create_engine, text

APPEND_ONLY = ("audit_event", "system_owner_event", "policy_version", "platform_audit_event")
TENANT_TABLES = (
    "organization",
    "membership",
    "system",
    "asset",
    "audit_event",
    "policy_version",
    "finding",
    "scan",
    "ingest_token",
    "gate_check",
)


def _tables(c: Connection) -> list[str]:
    return list(
        c.execute(
            text(
                "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND c.relkind = 'r' ORDER BY c.relname"
            )
        ).scalars()
    )


def _triggers(c: Connection) -> list[str]:
    return sorted(
        f"{r.tbl}.{r.tgname}"
        for r in c.execute(
            text(
                "SELECT c.relname AS tbl, t.tgname FROM pg_trigger t "
                "JOIN pg_class c ON c.oid = t.tgrelid "
                "JOIN pg_namespace n ON n.oid = c.relnamespace "
                "WHERE n.nspname = 'public' AND NOT t.tgisinternal"
            )
        )
    )


def manifest(c: Connection) -> dict[str, Any]:
    tables: dict[str, dict[str, Any]] = {}
    for t in _tables(c):
        q = c.dialect.identifier_preparer.quote(t)
        row = c.execute(
            text(
                f"SELECT count(*) AS n, "  # noqa: S608 - table names come from pg_class
                f"coalesce(md5(string_agg(x::text, '|' ORDER BY x::text)), '') AS d FROM {q} x"
            )
        ).one()
        tables[t] = {"rows": row.n, "digest": row.d}
    policies = {
        r.tablename: r.n
        for r in c.execute(
            text(
                "SELECT tablename, count(*) AS n FROM pg_policies WHERE schemaname = 'public' "
                "GROUP BY tablename ORDER BY tablename"
            )
        )
    }
    triggers = _triggers(c)
    definers = sorted(
        c.execute(
            text(
                "SELECT p.proname FROM pg_proc p JOIN pg_namespace n ON n.oid = p.pronamespace "
                "WHERE n.nspname = 'public' AND p.prosecdef"
            )
        ).scalars()
    )
    version = c.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    return {
        "schema_version": version,
        "tables": tables,
        "policies": policies,
        "triggers": triggers,
        "security_definer_functions": definers,
    }


def invariants(c: Connection) -> list[str]:
    problems: list[str] = []
    no_rls = c.execute(
        text(
            "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relkind = 'r' AND c.relname <> 'alembic_version' "
            "AND NOT (c.relrowsecurity AND c.relforcerowsecurity) ORDER BY 1"
        )
    ).scalars()
    problems += [f"RLS not forced on {t}" for t in no_rls]
    for r in c.execute(
        text("SELECT rolname, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = 'acp_app'")
    ):
        if r.rolsuper or r.rolbypassrls:
            problems.append("acp_app is superuser or has BYPASSRLS")
    triggers = set(_triggers(c))
    for t in APPEND_ONLY:
        if not any(x.startswith(f"{t}.") for x in triggers):
            problems.append(f"append-only trigger missing on {t}")
    return problems


def app_probe(app_url: str) -> list[str]:
    problems: list[str] = []
    with create_engine(app_url).connect() as c:
        for t in TENANT_TABLES:
            q = c.dialect.identifier_preparer.quote(t)
            n = c.execute(text(f"SELECT count(*) FROM {q}")).scalar_one()  # noqa: S608
            if n:
                problems.append(f"acp_app sees {n} rows in {t} without organization context")
    return problems


def diff(expected: dict[str, Any], actual: dict[str, Any]) -> list[str]:
    problems: list[str] = []
    if expected["schema_version"] != actual["schema_version"]:
        problems.append(
            f"schema version {actual['schema_version']} != {expected['schema_version']}"
        )
    for t, e in expected["tables"].items():
        a = actual["tables"].get(t)
        if a is None:
            problems.append(f"table {t} missing")
        elif a != e:
            problems.append(
                f"table {t}: {a['rows']} rows, expected {e['rows']} (or content differs)"
            )
    for t in actual["tables"].keys() - expected["tables"].keys():
        problems.append(f"unexpected table {t}")
    for key in ("policies", "triggers", "security_definer_functions"):
        if expected[key] != actual[key]:
            problems.append(f"{key} differ")
    return problems


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="acp.dbcheck")
    sub = p.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("manifest")
    m.add_argument("--url", required=True)
    v = sub.add_parser("verify")
    v.add_argument("--url", required=True)
    v.add_argument("--manifest", required=True)
    v.add_argument("--app-url")
    args = p.parse_args(argv)
    with create_engine(args.url).connect() as c:
        if args.cmd == "manifest":
            json.dump(manifest(c), sys.stdout, indent=2, sort_keys=True)
            print()
            return 0
        with open(args.manifest, encoding="utf-8") as f:
            expected = json.load(f)
        actual = manifest(c)
        problems = diff(expected, actual) + invariants(c)
    if args.app_url:
        problems += app_probe(args.app_url)
    total = sum(t["rows"] for t in actual["tables"].values())
    report = {
        "ok": not problems,
        "schema_version": actual["schema_version"],
        "tables": len(actual["tables"]),
        "rows": total,
        "problems": problems,
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())
