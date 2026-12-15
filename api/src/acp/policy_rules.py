"""Policy rules: exact severity selection, branches, baseline and scope precedence.

Pure functions, no I/O. v0.3 stores DESIRED policy only (ADR-0013): no evaluation,
no SCM enforcement, mode is always "monitor".
"""

import re
from collections.abc import Sequence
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


def check_rules(rule_set: RuleSet, confirm_high_only: bool) -> None:
    """Business checks beyond the schema."""
    enforce = [r.module for r in rule_set.rules if r.mode != "monitor"]
    if enforce:
        # Enforcement needs trusted evidence and confirmed SCM protection (v0.5).
        raise PolicyViolation("enforcement_unavailable", enforce)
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
