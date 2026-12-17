"""Policy rules: exact severity selection, branches, baseline and scope precedence.

Pure functions, no I/O. Rules are stored as desired policy (ADR-0013) and evaluated by the
merge gate (ADR-0022): "monitor" only reports, "enforce" makes the customer's CI check fail.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

Module = Literal["sast", "sca", "secrets", "iac", "container"]
MODULES: tuple[Module, ...] = ("sast", "sca", "secrets", "iac", "container")
Severity = Literal["CRITICAL", "HIGH"]
ScopeType = Literal["org", "system", "asset"]
BRANCH_PATTERN = re.compile(r"^[A-Za-z0-9._/*\-]{1,200}$")
# Order matters for precedence: later (more specific) scopes override earlier ones.
PRECEDENCE: tuple[ScopeType, ...] = ("org", "system", "asset")


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid")

    module: Module
    severities: list[Severity] = Field(min_length=1, max_length=2)
    branches: list[str] = Field(min_length=1, max_length=20)
    baseline: Literal["differential", "all_findings"] = "differential"
    mode: Literal["monitor", "enforce"] = "monitor"

    @field_validator("severities")
    @classmethod
    def exact_selection(cls, v: list[str]) -> list[str]:
        if len(set(v)) != len(v):
            raise ValueError("duplicate severity")
        # Canonical order so versions compare cleanly.
        return sorted(v, key=lambda s: 0 if s == "CRITICAL" else 1)

    @field_validator("branches")
    @classmethod
    def valid_branches(cls, v: list[str]) -> list[str]:
        cleaned = []
        for b in v:
            b = b.strip()
            if not BRANCH_PATTERN.match(b) or ".." in b or b.startswith("/") or b.endswith("/"):
                raise ValueError(f"invalid branch pattern: {b!r}")
            cleaned.append(b)
        if len(set(cleaned)) != len(cleaned):
            raise ValueError("duplicate branch pattern")
        return cleaned

    @property
    def high_only(self) -> bool:
        return self.severities == ["HIGH"]


class RuleSet(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rules: list[Rule] = Field(default_factory=list, max_length=len(MODULES))

    @model_validator(mode="after")
    def one_rule_per_module(self) -> "RuleSet":
        modules = [r.module for r in self.rules]
        if len(set(modules)) != len(modules):
            raise ValueError("at most one rule per module")
        self.rules.sort(key=lambda r: MODULES.index(r.module))
        return self


class PolicyViolation(ValueError):
    def __init__(self, code: str, modules: Sequence[str]) -> None:
        super().__init__(code)
        self.code = code
        self.modules = list(modules)


# Modules fed by a scanner today (ADR-0021). Container images have no scanner yet, so a
# blocking rule there would never block anything: refuse it instead of pretending.
GATED_MODULES: frozenset[Module] = frozenset({"sast", "sca", "secrets", "iac"})


def check_rules(rule_set: RuleSet, confirm_high_only: bool) -> None:
    """Business checks beyond the schema."""
    ungated = [
        r.module for r in rule_set.rules if r.mode == "enforce" and r.module not in GATED_MODULES
    ]
    if ungated:
        raise PolicyViolation("enforcement_unavailable", ungated)
    high_only = [r.module for r in rule_set.rules if r.high_only]
    if high_only and not confirm_high_only:
        # "High only" does NOT include Critical. Require an explicit acknowledgement.
        raise PolicyViolation("high_only_requires_confirmation", high_only)


def recommended_template() -> RuleSet:
    """Conservative starting point: Critical + High, differential baseline, monitor mode."""
    branches = ["main", "master", "develop", "dev"]
    return RuleSet(
        rules=[
            Rule(module=m, severities=["CRITICAL", "HIGH"], branches=branches)
            for m in ("sast", "sca", "secrets", "iac")
        ]
    )


class EffectiveRule(BaseModel):
    module: Module
    rule: Rule | None
    source: ScopeType | None


def effective(layers: dict[ScopeType, RuleSet | None]) -> list[EffectiveRule]:
    """Per-module override: the most specific scope with a rule for a module wins.

    A module without any rule is reported with rule=None ("no desired policy"),
    never as a pass.
    """
    out = []
    for module in MODULES:
        chosen: tuple[Rule, ScopeType] | None = None
        for scope in PRECEDENCE:
            layer = layers.get(scope)
            if layer is None:
                continue
            for r in layer.rules:
                if r.module == module:
                    chosen = (r, scope)
        out.append(
            EffectiveRule(
                module=module,
                rule=chosen[0] if chosen else None,
                source=chosen[1] if chosen else None,
            )
        )
    return out


def branch_matches(patterns: Sequence[str], branch: str) -> bool:
    """`*` is the only wildcard (patterns cannot contain `?` or `[`) and it may cross `/`."""
    return any(fnmatchcase(branch, p) for p in patterns)


@dataclass(frozen=True)
class GateFinding:
    """One result from the report under evaluation. Severity is the lower-case SARIF one."""

    fingerprint: str
    module: str
    severity: str
    rule_id: str
    title: str
    path: str
    start_line: int | None


@dataclass(frozen=True)
class GateContext:
    """The effective policy for one system the repository belongs to."""

    system_name: str | None
    rules: Sequence[EffectiveRule]


@dataclass(frozen=True)
class GateHit:
    finding: GateFinding
    mode: Literal["monitor", "enforce"]
    system_name: str | None


def evaluate(
    findings: Sequence[GateFinding],
    contexts: Sequence[GateContext],
    branch: str,
    known_open: set[str],
    triaged: set[str],
) -> list[GateHit]:
    """Findings that a rule selects for this target branch, at most one hit per finding.

    - Triaged findings (accepted risk, false positive) never count.
    - Baseline "differential" ignores what is already open on the default branch, so old
      debt does not block every pull request; a fixed finding coming back counts again.
    - A finding selected by several systems is reported once, as "enforce" if any of them
      enforces: the strictest system wins, never a silent merge.
    """
    hits: list[GateHit] = []
    for f in findings:
        if f.fingerprint in triaged:
            continue
        best: GateHit | None = None
        for ctx in contexts:
            for eff in ctx.rules:
                rule = eff.rule
                if eff.module != f.module or rule is None:
                    continue
                if f.severity.upper() not in rule.severities:
                    continue
                if not branch_matches(rule.branches, branch):
                    continue
                if rule.baseline == "differential" and f.fingerprint in known_open:
                    continue
                if best is None or (rule.mode == "enforce" and best.mode != "enforce"):
                    best = GateHit(f, rule.mode, ctx.system_name)
        if best is not None:
            hits.append(best)
    return hits
