"""SARIF normalization (ADR-0021): no code excerpts or secret values, stable fingerprints."""

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from acp import sarif

FIXTURES = Path(__file__).parent / "fixtures" / "sarif"


def load(name: str) -> dict[str, Any]:
    return json.loads((FIXTURES / f"{name}.sarif").read_text())  # type: ignore[no-any-return]


def test_semgrep_is_sast_with_cwe_and_level_severity() -> None:
    [run] = sarif.parse(load("semgrep"))
    assert run.tool == "semgrep" and run.tool_version == "1.150.0"
    sql, xss = run.findings
    assert sql.category == "sast" and sql.severity == "high" and sql.cwe == ("CWE-89",)
    assert sql.path == "app/orders/views.py" and (sql.start_line, sql.end_line) == (42, 44)
    assert sql.title == "Data from the request reaches a raw SQL query."
    assert sql.help_uri and sql.help_uri.startswith("https://semgrep.dev/")
    assert xss.severity == "medium" and xss.cwe == ("CWE-79",)


def test_code_snippets_are_never_kept() -> None:
    for name in ("semgrep", "gitleaks", "trivy"):
        dumped = json.dumps([f.__dict__ for r in sarif.parse(load(name)) for f in r.findings])
        assert "objects.raw(request" not in dumped
        assert "FAKE-SECRET-VALUE" not in dumped


def test_gitleaks_is_secret_high_without_message() -> None:
    [run] = sarif.parse(load("gitleaks"))
    [f] = run.findings
    assert run.tool == "gitleaks" and f.category == "secrets" and f.severity == "high"
    assert f.message == "" and f.rule_id == "generic-api-key" and f.start_line == 12


def test_trivy_splits_dependencies_and_iac() -> None:
    [run] = sarif.parse(load("trivy"))
    dep, iac = run.findings
    assert dep.category == "sca" and dep.cve == "CVE-2024-6345" and dep.severity == "high"
    assert (dep.package, dep.installed_version, dep.fixed_version) == (
        "setuptools",
        "65.5.0",
        "70.0.0",
    )
    assert iac.category == "iac" and iac.rule_id == "DS002" and iac.package is None
    assert run.categories == ["iac", "sca"]


def test_fingerprint_survives_line_shift_when_scanner_gives_one() -> None:
    a = load("semgrep")
    b = copy.deepcopy(a)
    b["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["region"]["startLine"] = 99
    fa = sarif.parse(a)[0].findings[0].fingerprint
    fb = sarif.parse(b)[0].findings[0].fingerprint
    assert fa == fb


def test_dependency_fingerprint_ignores_installed_version() -> None:
    a = load("trivy")
    b = copy.deepcopy(a)
    b["runs"][0]["results"][0]["message"]["text"] = b["runs"][0]["results"][0]["message"][
        "text"
    ].replace("65.5.0", "66.0.0")
    assert sarif.parse(a)[0].findings[0].fingerprint == sarif.parse(b)[0].findings[0].fingerprint


def test_duplicates_in_one_run_count_once() -> None:
    data = load("gitleaks")
    data["runs"][0]["results"] *= 3
    assert len(sarif.parse(data)[0].findings) == 1


@pytest.mark.parametrize(
    ("mutate", "code"),
    [
        (lambda d: d.update(version="2.0.0"), "sarif_version"),
        (lambda d: d.update(runs=[]), "sarif_invalid"),
        (lambda d: d["runs"][0].pop("results"), "sarif_invalid"),
        (lambda d: d["runs"][0]["tool"]["driver"].update(name=""), "sarif_tool_missing"),
        (
            lambda d: d["runs"][0].update(invocations=[{"executionSuccessful": False}]),
            "sarif_scan_failed",
        ),
    ],
)
def test_rejects_invalid_reports(mutate: Any, code: str) -> None:
    data = load("semgrep")
    mutate(data)
    with pytest.raises(sarif.SarifError) as e:
        sarif.parse(data)
    assert e.value.code == code


def test_rejects_non_objects_and_too_many_results() -> None:
    with pytest.raises(sarif.SarifError):
        sarif.parse([])
    data = load("gitleaks")
    result = data["runs"][0]["results"][0]
    data["runs"][0]["results"] = [result] * (sarif.MAX_RESULTS + 1)
    with pytest.raises(sarif.SarifError) as e:
        sarif.parse(data)
    assert e.value.code == "sarif_too_many_results"


def test_untrusted_text_is_cleaned_and_links_must_be_https() -> None:
    data = load("semgrep")
    rule = data["runs"][0]["tool"]["driver"]["rules"][1]
    rule["shortDescription"]["text"] = "bad\u202etitle\x00 here"
    rule["helpUri"] = "javascript:alert(1)"
    data["runs"][0]["results"][1]["locations"][0]["physicalLocation"]["region"]["startLine"] = -3
    f = sarif.parse(data)[0].findings[1]
    assert f.title == "bad title here" and f.help_uri is None and f.start_line is None


def test_security_severity_maps_to_levels() -> None:
    data = load("semgrep")
    props = data["runs"][0]["tool"]["driver"]["rules"][0]["properties"]
    for score, expected in (("9.8", "critical"), ("7.0", "high"), ("5", "medium"), ("0.1", "low")):
        props["security-severity"] = score
        assert sarif.parse(data)[0].findings[0].severity == expected
