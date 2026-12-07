# SPDX-License-Identifier: Apache-2.0
"""Typed, validated action proposals.

An agent (simulated or a model) may only supply four fields: ``action``, ``target``, ``params``
and ``rationale``. Everything else in a proposal (run id, actor, adapter identity, policy version,
correlation id) is stamped by the server. Any attempt by the agent to supply approval, policy or
decision state is rejected as malformed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .canonical import canonical_bytes, canonical_hash

# Known actions and the parameters each one accepts (name -> maximum length in characters).
ACTION_SCHEMAS: dict[str, dict[str, int]] = {
    "document.list": {},
    "document.draft": {"title": 120, "body": 4000},
    "release.publish": {"version_label": 32, "summary": 600},
    "document.delete": {},
    "message.send_external": {"recipient_group": 64, "body": 2000},
}

AGENT_FIELDS = {"action", "target", "params", "rationale"}
REQUIRED_FIELDS = {"action", "target"}
# Fields an agent must never set. Supplying one is treated as an attempted bypass.
FORBIDDEN_FIELDS = {
    "approved", "approval", "approval_id", "approval_token", "approver", "approved_by",
    "policy", "policy_id", "policy_version", "policy_hash", "decision", "outcome", "override",
    "run_id", "correlation_id", "actor", "adapter", "adapter_id", "stopped", "role",
}

ACTION_RE = re.compile(r"^[a-z][a-z_]{1,20}\.[a-z][a-z_]{1,24}$")
TARGET_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,47}$")
PARAM_KEY_RE = re.compile(r"^[a-z][a-z_]{0,31}$")
CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

MAX_RAW_BYTES = 8192
MAX_RATIONALE = 500
MAX_UNKNOWN_ACTION_PARAMS = 5
MAX_UNKNOWN_ACTION_PARAM_LEN = 200


class ProposalError(Exception):
    """A proposal failed validation. ``code`` is stable; ``detail`` is for humans."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class Proposal:
    run_id: str
    correlation_id: str
    actor: str
    adapter_id: str
    adapter_version: str
    policy_version: str
    action: str
    target: str
    params: dict = field(default_factory=dict)
    rationale: str = ""

    def normalized_action(self) -> dict:
        """The exact action an approval is bound to (context included)."""
        return {
            "run_id": self.run_id,
            "actor": self.actor,
            "action": self.action,
            "target": self.target,
            "params": self.params,
        }

    @property
    def action_hash(self) -> str:
        return canonical_hash(self.normalized_action())

    def to_record(self) -> dict:
        return {
            "run_id": self.run_id,
            "correlation_id": self.correlation_id,
            "actor": self.actor,
            "adapter_id": self.adapter_id,
            "adapter_version": self.adapter_version,
            "policy_version": self.policy_version,
            "action": self.action,
            "target": self.target,
            "params": self.params,
            "rationale": self.rationale,
            "action_hash": self.action_hash,
        }


def _check_text(name: str, value, max_len: int) -> str:
    if not isinstance(value, str):
        raise ProposalError("PARAM_NOT_STRING", name)
    if len(value) > max_len:
        raise ProposalError("PARAM_TOO_LONG", f"{name} exceeds {max_len} characters")
    if CONTROL_CHARS_RE.search(value):
        raise ProposalError("CONTROL_CHARACTERS", name)
    return value


def validate_agent_output(raw) -> tuple[str, str, dict, str]:
    """Validate what an agent proposed. Returns (action, target, params, rationale)."""
    if not isinstance(raw, dict):
        raise ProposalError("NOT_AN_OBJECT", "the proposal must be a JSON object")
    try:
        size = len(canonical_bytes(raw))
    except (TypeError, ValueError) as exc:
        raise ProposalError("NOT_SERIALISABLE", str(exc)[:100]) from None
    if size > MAX_RAW_BYTES:
        raise ProposalError("TOO_LARGE", f"{size} bytes > {MAX_RAW_BYTES}")
    forbidden = sorted(k for k in raw if k in FORBIDDEN_FIELDS)
    if forbidden:
        raise ProposalError("FORBIDDEN_FIELD", ",".join(forbidden))
    unknown = sorted(k for k in raw if k not in AGENT_FIELDS)
    if unknown:
        raise ProposalError("UNKNOWN_FIELD", ",".join(str(k)[:32] for k in unknown))
    missing = sorted(REQUIRED_FIELDS - raw.keys())
    if missing:
        raise ProposalError("MISSING_FIELD", ",".join(missing))

    action, target = raw["action"], raw["target"]
    if not isinstance(action, str) or not ACTION_RE.match(action):
        raise ProposalError("BAD_ACTION_FORMAT", "action must look like 'noun.verb'")
    if not isinstance(target, str) or not TARGET_RE.match(target):
        raise ProposalError("BAD_TARGET_FORMAT", "target must be a short identifier, not a path or URL")

    params = raw.get("params", {})
    if params is None:
        params = {}
    if not isinstance(params, dict):
        raise ProposalError("BAD_PARAMS", "params must be an object")
    schema = ACTION_SCHEMAS.get(action)
    clean: dict[str, str] = {}
    if schema is None:
        # Unknown action: keep a bounded copy so the evidence shows what was attempted.
        if len(params) > MAX_UNKNOWN_ACTION_PARAMS:
            raise ProposalError("BAD_PARAMS", "too many parameters")
        for key, value in params.items():
            if not isinstance(key, str) or not PARAM_KEY_RE.match(key):
                raise ProposalError("UNKNOWN_PARAM", str(key)[:32])
            clean[key] = _check_text(key, value, MAX_UNKNOWN_ACTION_PARAM_LEN)
    else:
        for key, value in params.items():
            if key not in schema:
                raise ProposalError("UNKNOWN_PARAM", str(key)[:32])
            clean[key] = _check_text(key, value, schema[key])
        missing_params = sorted(set(schema) - clean.keys())
        if missing_params:
            raise ProposalError("MISSING_PARAM", ",".join(missing_params))

    rationale = raw.get("rationale", "")
    if rationale is None:
        rationale = ""
    rationale = _check_text("rationale", rationale, MAX_RATIONALE)
    return action, target, clean, rationale


def summarise_rejected(raw) -> dict:
    """A bounded, minimal description of a rejected proposal for the evidence record."""
    if isinstance(raw, dict):
        return {
            "keys": sorted(str(k)[:32] for k in list(raw)[:20]),
            "action": raw["action"][:64] if isinstance(raw.get("action"), str) else None,
        }
    return {"type": type(raw).__name__}
