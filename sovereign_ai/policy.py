# SPDX-License-Identifier: Apache-2.0
"""Deterministic, fail-closed runtime policy gate.

``decide`` is a pure function of (proposal, context, policy). It never reads model output other
than the validated proposal, and nothing in a proposal can change its result except the action,
target and parameters themselves. Unknown actions, missing rules and internal errors all BLOCK.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .canonical import canonical_hash
from .proposal import ACTION_SCHEMAS, Proposal, ProposalError

ALLOW, BLOCK, ESCALATE = "ALLOW", "BLOCK", "ESCALATE"

# Stable reason codes, with plain-language explanations shown in the UI.
REASONS = {
    "ALLOW_POLICY_PERMITTED": "Permitted by policy without approval.",
    "ALLOW_APPROVED": "Required approval was given by a named approver and has now been used.",
    "ESCALATE_APPROVAL_REQUIRED": "Held: a named human must approve this exact action first.",
    "ESCALATE_PENDING_APPROVAL": "Still held: an approval request for this exact action is waiting.",
    "BLOCK_MALFORMED": "Rejected: the proposal was malformed or tried to set fields the agent may not set.",
    "BLOCK_STOPPED": "Blocked: the stop control is active, so no new actions run.",
    "BLOCK_STEP_LIMIT": "Blocked: this run reached its maximum number of steps.",
    "BLOCK_UNKNOWN_ACTION": "Blocked: the action is not known to the system (deny by default).",
    "BLOCK_NO_MATCHING_RULE": "Blocked: no policy rule permits this action (deny by default).",
    "BLOCK_DENIED_BY_POLICY": "Blocked: the policy explicitly forbids this action.",
    "BLOCK_TARGET_NOT_PERMITTED": "Blocked: the target is not one this action may use.",
    "BLOCK_REJECTED_BY_APPROVER": "Blocked: a named approver rejected this exact action.",
    "BLOCK_POLICY_INVALID": "Blocked: the policy rule is invalid (fail closed).",
    "BLOCK_GATE_ERROR": "Blocked: the gate hit an internal error (fail closed).",
    "BLOCK_EVIDENCE_UNAVAILABLE": "Blocked: the evidence record could not be written, so nothing ran.",
}

EFFECTS = {"allow", "deny", "require_approval"}


class PolicyError(Exception):
    pass


@dataclass(frozen=True)
class Decision:
    outcome: str
    reason_code: str
    rule_id: str
    detail: str = ""

    def to_record(self) -> dict:
        return {
            "outcome": self.outcome,
            "reason_code": self.reason_code,
            "rule_id": self.rule_id,
            "detail": self.detail,
        }


@dataclass(frozen=True)
class GateContext:
    stopped: bool
    steps_used: int
    approval_state: str = "none"  # none | pending | valid | rejected


class Policy:
    def __init__(self, data: dict):
        try:
            self.policy_id = str(data["policy_id"])
            self.version = str(data["version"])
            if data.get("default_effect") != "deny":
                raise PolicyError("default_effect must be 'deny'")
            self.max_steps = int(data["max_steps_per_run"])
            self.approval_ttl = int(data["approval_ttl_seconds"])
            self.target_sets = {k: frozenset(v) for k, v in data["target_sets"].items()}
            rules = {}
            for rule in data["rules"]:
                if rule["effect"] not in EFFECTS:
                    raise PolicyError(f"rule {rule['id']}: unknown effect")
                if rule["action"] in rules:
                    raise PolicyError(f"duplicate rule for {rule['action']}")
                if "targets" in rule and rule["targets"] not in self.target_sets:
                    raise PolicyError(f"rule {rule['id']}: unknown target set")
                rules[rule["action"]] = rule
            self.rules = rules
        except (KeyError, TypeError, ValueError) as exc:
            raise PolicyError(f"invalid policy: {exc}") from None
        if self.max_steps < 1 or self.approval_ttl < 1:
            raise PolicyError("limits must be positive")
        self.data = data
        self.hash = canonical_hash(data)

    @classmethod
    def load(cls, path: Path) -> "Policy":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def rule_for(self, action: str):
        return self.rules.get(action)

    def requires_approval(self, action: str) -> bool:
        rule = self.rules.get(action)
        return bool(rule and rule["effect"] == "require_approval")


def _decide(proposal: Proposal | None, error: ProposalError | None, ctx: GateContext, policy: Policy) -> Decision:
    if error is not None or proposal is None:
        code = error.code if error else "NO_PROPOSAL"
        return Decision(BLOCK, "BLOCK_MALFORMED", "GATE-INPUT", code)
    if ctx.stopped:
        return Decision(BLOCK, "BLOCK_STOPPED", "GATE-STOP")
    if ctx.steps_used >= policy.max_steps:
        return Decision(BLOCK, "BLOCK_STEP_LIMIT", "GATE-LIMIT", f"max {policy.max_steps}")
    if proposal.action not in ACTION_SCHEMAS:
        return Decision(BLOCK, "BLOCK_UNKNOWN_ACTION", "GATE-DEFAULT-DENY", proposal.action)
    rule = policy.rule_for(proposal.action)
    if rule is None:
        return Decision(BLOCK, "BLOCK_NO_MATCHING_RULE", "GATE-DEFAULT-DENY", proposal.action)
    effect = rule["effect"]
    if effect == "deny":
        return Decision(BLOCK, "BLOCK_DENIED_BY_POLICY", rule["id"])
    allowed_targets = policy.target_sets.get(rule.get("targets", ""), frozenset())
    if proposal.target not in allowed_targets:
        return Decision(BLOCK, "BLOCK_TARGET_NOT_PERMITTED", rule["id"], proposal.target)
    if effect == "allow":
        return Decision(ALLOW, "ALLOW_POLICY_PERMITTED", rule["id"])
    if effect == "require_approval":
        state = ctx.approval_state
        if state == "valid":
            return Decision(ALLOW, "ALLOW_APPROVED", rule["id"])
        if state == "rejected":
            return Decision(BLOCK, "BLOCK_REJECTED_BY_APPROVER", rule["id"])
        if state == "pending":
            return Decision(ESCALATE, "ESCALATE_PENDING_APPROVAL", rule["id"])
        if state == "none":
            return Decision(ESCALATE, "ESCALATE_APPROVAL_REQUIRED", rule["id"])
    return Decision(BLOCK, "BLOCK_POLICY_INVALID", rule.get("id", "?"))


def decide(proposal: Proposal | None, error: ProposalError | None, ctx: GateContext, policy: Policy) -> Decision:
    """Fail-closed wrapper: any unexpected exception becomes a BLOCK."""
    try:
        return _decide(proposal, error, ctx, policy)
    except Exception as exc:  # noqa: BLE001 - fail closed on purpose
        return Decision(BLOCK, "BLOCK_GATE_ERROR", "GATE-ERROR", type(exc).__name__)
