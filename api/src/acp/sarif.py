"""Normalize SARIF 2.1.0 from open source scanners into findings (ADR-0021).

Input is untrusted: it comes from the customer's CI. The parser keeps only metadata needed to
triage a finding and never reads code excerpts (`region.snippet`, `contextRegion`), so source
code and secret values are not stored even when the scanner includes them. For secrets, the
scanner's free-text message is dropped too.

Known producers: Semgrep (SAST), Gitleaks (secrets) and Trivy (dependencies and IaC). Other
SARIF producers are accepted and classified as SAST unless their tags say otherwise.
"""

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Literal

Category = Literal["sast", "secrets", "sca", "iac"]
Severity = Literal["critical", "high", "medium", "low", "info"]
SEVERITIES: tuple[Severity, ...] = ("critical", "high", "medium", "low", "info")
CATEGORIES: tuple[Category, ...] = ("sast", "secrets", "sca", "iac")

MAX_RUNS = 20
MAX_RESULTS = 10_000
MAX_RULES = 50_000

_CWE = re.compile(r"\bCWE-(\d{1,5})\b", re.I)
_ADVISORY = re.compile(
    r"^(CVE-\d{4}-\d{3,}|GHSA(-[23456789cfghjmpqrvwx]{4}){3}|PYSEC-\d{4}-\d+|GO-\d{4}-\d+"
    r"|RUSTSEC-\d{4}-\d+)$",
    re.I,
)
_TOOL = re.compile(r"[^a-z0-9._-]+")
_SHA = re.compile(r"^[0-9a-f]{7,64}$")
_TRIVY_FIELD = re.compile(r"^(Package|Installed Version|Fixed Version):\s*(.+)$", re.M)
_LEVELS: dict[str, Severity] = {"error": "high", "warning": "medium", "note": "low", "none": "info"}


class SarifError(ValueError):
    """The report cannot be accepted. `code` is a stable, user-facing error code."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Finding:
    fingerprint: str
    category: Category
    rule_id: str
    title: str
    message: str
    severity: Severity
    path: str
    start_line: int | None
    end_line: int | None
    cwe: tuple[str, ...]
    cve: str | None
    package: str | None
    installed_version: str | None
    fixed_version: str | None
    help_uri: str | None


@dataclass
class Run:
    tool: str
    tool_version: str
    findings: list[Finding] = field(default_factory=list)

    @property
    def categories(self) -> list[str]:
        return sorted({f.category for f in self.findings})


def clean(value: Any, limit: int, *, multiline: bool = False) -> str:
    """Plain text: no control or format characters, bounded length."""
    if value is None or isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return ""
    keep = "\n" if multiline else ""
    text = "".join(
        ch if ch in keep or unicodedata.category(ch) not in ("Cc", "Cf", "Cs", "Co") else " "
        for ch in str(value)
    )
    if multiline:
        lines = (" ".join(line.split()) for line in text.split("\n"))
        return "\n".join(line for line in lines if line)[:limit]
    return " ".join(text.split())[:limit]


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def _text(obj: Any) -> str:
    o = _dict(obj)
    t = o.get("text")
    return t if isinstance(t, str) else ""


def _line(value: Any) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value > 0 else None


def tool_name(driver: dict[str, Any]) -> str:
    raw = clean(driver.get("name"), 80).lower()
    if raw.startswith("semgrep"):
        return "semgrep"
    if raw.startswith("gitleaks"):
        return "gitleaks"
    if raw.startswith("trivy"):
        return "trivy"
    name = _TOOL.sub("-", raw).strip("-")[:80]
    if not name:
        raise SarifError("sarif_tool_missing")
    return name


def _severity(props: dict[str, Any], level: str, category: Category) -> Severity:
    score = props.get("security-severity")
    if score is not None and not isinstance(score, bool):
        try:
            n = float(score)
        except (TypeError, ValueError):
            n = -1.0
        if 0 <= n <= 10:
            if n >= 9:
                return "critical"
            if n >= 7:
                return "high"
            if n >= 4:
                return "medium"
            return "low" if n > 0 else "info"
    if category == "secrets":
        return "high"  # an exposed credential is high until someone triages it
    return _LEVELS.get(level, "medium")


def _category(tool: str, rule_id: str, tags: list[str]) -> Category:
    lowered = {t.lower() for t in tags}
    if tool == "gitleaks" or "secret" in lowered or "secrets" in lowered:
        return "secrets"
    if "vulnerability" in lowered or _ADVISORY.match(rule_id):
        return "sca"
    if "misconfiguration" in lowered or "iac" in lowered:
        return "iac"
    return "sast"


def _uri(value: Any) -> str:
    uri = value if isinstance(value, str) else ""
    for prefix in ("file://", "./"):
        if uri.startswith(prefix):
            uri = uri[len(prefix) :]
    return clean(uri, 1000)


def _help_uri(value: Any) -> str | None:
    if isinstance(value, str) and value.startswith("https://") and len(value) <= 1000:
        if not any(ch.isspace() or unicodedata.category(ch)[0] == "C" for ch in value):
            return value
    return None


def _anchor(result: dict[str, Any], start_line: int | None) -> str:
    """Stable identity within a file. Prefer scanner fingerprints that survive line shifts."""
    prints: dict[str, Any] = {
        **_dict(result.get("partialFingerprints")),
        **_dict(result.get("fingerprints")),
    }
    stable = sorted(
        (k, v)
        for k, v in prints.items()
        if isinstance(v, str)
        and "commit" not in k.lower()
        and k.lower() not in ("author", "email", "date", "commitmessage")
    )
    if stable:
        return json.dumps(stable, separators=(",", ":"))
    return str(start_line or "")


def _title(rule: dict[str, Any], rule_id: str) -> str:
    """Short description, unless it only repeats the rule id (Semgrep does that)."""
    for candidate in (
        _text(rule.get("shortDescription")),
        _text(rule.get("fullDescription")),
        rule.get("name"),
    ):
        title = clean(candidate, 500)
        if title and rule_id not in title:
            return title
    return rule_id


def fingerprint(*parts: str) -> str:
    return hashlib.sha256(json.dumps(parts, separators=(",", ":")).encode()).hexdigest()


def _run(run: dict[str, Any], budget: list[int]) -> Run:
    driver = _dict(_dict(run.get("tool")).get("driver"))
    tool = tool_name(driver)
    results = run.get("results")
    if not isinstance(results, list):
        raise SarifError("sarif_invalid")
    for inv in _list(run.get("invocations")):
        if _dict(inv).get("executionSuccessful") is False:
            raise SarifError("sarif_scan_failed")
    rules_raw = _list(driver.get("rules"))
    if len(rules_raw) > MAX_RULES:
        raise SarifError("sarif_too_large")
    rules: dict[str, dict[str, Any]] = {}
    for r in rules_raw:
        rid = _dict(r).get("id")
        if isinstance(rid, str):
            rules.setdefault(rid, r)
    version = clean(driver.get("semanticVersion") or driver.get("version"), 80)
    out = Run(tool=tool, tool_version=version)
    seen: set[str] = set()
    for raw in results:
        item = _dict(raw)
        budget[0] += 1
        if budget[0] > MAX_RESULTS:
            raise SarifError("sarif_too_many_results")
        rule_index = item.get("ruleIndex")
        rid = item.get("ruleId") or _dict(item.get("rule")).get("id")
        if not isinstance(rid, str) and isinstance(rule_index, int):
            if 0 <= rule_index < len(rules_raw):
                rid = _dict(rules_raw[rule_index]).get("id")
        rule_id = clean(rid, 300) or "unknown"
        rule = _dict(rules.get(rid)) if isinstance(rid, str) else {}
        props = {**_dict(rule.get("properties")), **_dict(item.get("properties"))}
        tags = [t for t in _list(props.get("tags")) if isinstance(t, str)][:100]
        category = _category(tool, rule_id, tags)
        level = item.get("level") or _dict(rule.get("defaultConfiguration")).get("level") or ""
        severity = _severity(props, str(level), category)

        locations = _list(item.get("locations"))
        loc = _dict(_dict(locations[0] if locations else {}).get("physicalLocation"))
        path = _uri(_dict(loc.get("artifactLocation")).get("uri"))
        region = _dict(loc.get("region"))
        start, end = _line(region.get("startLine")), _line(region.get("endLine"))

        message = _text(item.get("message"))
        title = _title(rule, rule_id)
        cwe_source = " ".join([*tags, json.dumps(props.get("cwe", ""))])
        cwe = tuple(sorted({f"CWE-{m}" for m in _CWE.findall(cwe_source)}))[:20]
        cve = rule_id.upper() if _ADVISORY.match(rule_id) else None

        package = installed = fixed = None
        if category == "sca":
            fields = dict(_TRIVY_FIELD.findall(message))
            package = clean(fields.get("Package"), 300) or None
            installed = clean(fields.get("Installed Version"), 100) or None
            fixed = clean(fields.get("Fixed Version"), 300) or None

        if category == "secrets":
            message = ""  # may quote the match; the rule title says what was found
        fp = fingerprint(
            tool,
            category,
            rule_id,
            path,
            package or "",
            "" if category == "sca" else _anchor(item, start),
        )
        if fp in seen:
            continue
        seen.add(fp)
        out.findings.append(
            Finding(
                fingerprint=fp,
                category=category,
                rule_id=rule_id,
                title=title,
                message=clean(message, 2000, multiline=True),
                severity=severity,
                path=path,
                start_line=start,
                end_line=end if end and start and end >= start else None,
                cwe=cwe,
                cve=cve,
                package=package,
                installed_version=installed,
                fixed_version=fixed,
                help_uri=_help_uri(rule.get("helpUri")),
            )
        )
    return out


def parse(data: Any) -> list[Run]:
    """Validate and normalize a SARIF log. Raises SarifError with a stable code."""
    if not isinstance(data, dict):
        raise SarifError("sarif_invalid")
    if data.get("version") != "2.1.0":
        raise SarifError("sarif_version")
    runs = data.get("runs")
    if not isinstance(runs, list) or not runs:
        raise SarifError("sarif_invalid")
    if len(runs) > MAX_RUNS:
        raise SarifError("sarif_too_large")
    budget = [0]
    return [_run(_dict(r), budget) for r in runs]


def valid_commit(value: str | None) -> bool:
    return value is None or bool(_SHA.match(value))
