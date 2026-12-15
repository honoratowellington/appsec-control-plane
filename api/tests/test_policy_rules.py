"""Unit tests for policy rules (no database)."""

import pytest
from pydantic import ValidationError

from acp.policy_rules import (
    PolicyViolation,
    Rule,
    RuleSet,
    check_rules,
    effective,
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


def test_enforcement_is_unavailable() -> None:
    with pytest.raises(PolicyViolation, match="enforcement_unavailable"):
        check_rules(RuleSet(rules=[rule(mode="enforce")]), confirm_high_only=True)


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
