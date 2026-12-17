"""Unit tests for policy rules (no database)."""

from typing import Any

import pytest
from pydantic import ValidationError

from acp.policy_rules import (
    GateContext,
    GateFinding,
    PolicyViolation,
    Rule,
    RuleSet,
    branch_matches,
    check_rules,
    effective,
    evaluate,
    recommended_template,
)


def rule(**kw: object) -> Rule:
    base: dict[str, object] = {"module": "sast", "severities": ["CRITICAL"], "branches": ["main"]}
    return Rule.model_validate({**base, **kw})


@pytest.mark.parametrize(
    "sev", [["CRITICAL"], ["HIGH"], ["CRITICAL", "HIGH"], ["HIGH", "CRITICAL"]]
)
def test_exact_severity_selections_accepted(sev: list[str]) -> None:
    r = rule(severities=sev)
    assert r.severities in (["CRITICAL"], ["HIGH"], ["CRITICAL", "HIGH"])


@pytest.mark.parametrize(
    "sev",
    [
        [],
        ["MEDIUM"],
        ["LOW"],
        ["CRITICAL", "CRITICAL"],
        ["CRITICAL", "HIGH", "MEDIUM"],
        ["critical"],
    ],
)
def test_other_severity_selections_rejected(sev: list[str]) -> None:
    with pytest.raises(ValidationError):
        rule(severities=sev)


def test_high_only_does_not_imply_critical_and_needs_confirmation() -> None:
    rs = RuleSet(rules=[rule(severities=["HIGH"])])
    assert rs.rules[0].severities == ["HIGH"] and rs.rules[0].high_only
    with pytest.raises(PolicyViolation) as exc:
        check_rules(rs, confirm_high_only=False)
    assert exc.value.code == "high_only_requires_confirmation" and exc.value.modules == ["sast"]
    check_rules(rs, confirm_high_only=True)


def test_enforcement_only_where_a_scanner_reports() -> None:
    check_rules(RuleSet(rules=[rule(mode="enforce")]), confirm_high_only=True)
    with pytest.raises(PolicyViolation, match="enforcement_unavailable"):
        check_rules(RuleSet(rules=[rule(module="container", mode="enforce")]), True)


def finding(fp: str = "a", module: str = "sast", severity: str = "high") -> GateFinding:
    return GateFinding(fp, module, severity, "rule", "title", "app.py", 3)


def ctx(name: str | None, **kw: Any) -> GateContext:
    kw = {"severities": ["CRITICAL", "HIGH"], **kw}
    return GateContext(name, effective({"org": RuleSet(rules=[rule(**kw)])}))


@pytest.mark.parametrize(
    ("patterns", "branch", "ok"),
    [
        (["main"], "main", True),
        (["main"], "main2", False),
        (["release/*"], "release/1.2", True),
        (["release/*"], "release", False),
        (["*"], "feature/a/b", True),
    ],
)
def test_branch_patterns(patterns: list[str], branch: str, ok: bool) -> None:
    assert branch_matches(patterns, branch) is ok


def test_gate_selects_exact_severity_branch_and_module() -> None:
    contexts = [ctx(None, severities=["HIGH"], mode="enforce")]
    hits = evaluate(
        [finding("a"), finding("b", severity="critical"), finding("c", module="sca")],
        contexts,
        "main",
        set(),
        set(),
    )
    # "High only" does not include Critical, and the rule is for SAST only.
    assert [h.finding.fingerprint for h in hits] == ["a"] and hits[0].mode == "enforce"
    assert evaluate([finding()], contexts, "feature/x", set(), set()) == []


def test_gate_baselines_and_triage() -> None:
    diff = [ctx(None, mode="enforce")]
    full = [ctx(None, mode="enforce", baseline="all_findings")]
    # Differential: what is already open on the default branch does not block.
    assert evaluate([finding("a")], diff, "main", {"a"}, set()) == []
    assert len(evaluate([finding("a")], full, "main", {"a"}, set())) == 1
    # Accepted risk and false positive never block, whatever the baseline.
    assert evaluate([finding("a")], full, "main", set(), {"a"}) == []


def test_gate_strictest_system_wins_and_reports_once() -> None:
    contexts = [ctx("Loja"), ctx("Pagamentos", mode="enforce")]
    [hit] = evaluate([finding()], contexts, "main", set(), set())
    assert (hit.mode, hit.system_name) == ("enforce", "Pagamentos")
    [hit] = evaluate([finding()], [ctx("Loja")], "main", set(), set())
    assert hit.mode == "monitor"


@pytest.mark.parametrize(
    "branch",
    [
        "main",
        "develop",
        "release/*",
        "hotfix-1.2",
        "feature/x_y",
        "homolog",
        "pre-prod",
        "production",
        "*",
    ],
)
def test_branch_patterns_accepted(branch: str) -> None:
    assert rule(branches=[branch]).branches == [branch]


@pytest.mark.parametrize(
    "branch", ["", "a b", "../x", "/main", "main/", "a" * 201, "$(id)", "main;rm"]
)
def test_branch_patterns_rejected(branch: str) -> None:
    with pytest.raises(ValidationError):
        rule(branches=[branch])


def test_rules_need_at_least_one_branch_and_one_rule_per_module() -> None:
    with pytest.raises(ValidationError):
        rule(branches=[])
    with pytest.raises(ValidationError):
        RuleSet(rules=[rule(), rule(severities=["HIGH"])])
    with pytest.raises(ValidationError):
        Rule.model_validate({"module": "dast", "severities": ["HIGH"], "branches": ["main"]})


def test_template_is_conservative_monitor_only() -> None:
    t = recommended_template()
    assert {r.module for r in t.rules} == {"sast", "sca", "secrets", "iac"}
    assert all(r.severities == ["CRITICAL", "HIGH"] and r.mode == "monitor" for r in t.rules)
    assert all(r.baseline == "differential" for r in t.rules)
    check_rules(t, confirm_high_only=False)


def test_effective_precedence_per_module() -> None:
    org = RuleSet(rules=[rule(module="sast"), rule(module="sca")])
    system = RuleSet(rules=[rule(module="sca", severities=["CRITICAL", "HIGH"])])
    asset = RuleSet(rules=[rule(module="sast", branches=["release/*"])])
    eff = {e.module: e for e in effective({"org": org, "system": system, "asset": asset})}
    assert eff["sast"].source == "asset" and eff["sast"].rule.branches == ["release/*"]  # type: ignore[union-attr]
    assert eff["sca"].source == "system"
    assert eff["secrets"].rule is None and eff["secrets"].source is None
    only_org = {e.module: e for e in effective({"org": org, "system": None})}
    assert only_org["sca"].source == "org"
