# SPDX-License-Identifier: Apache-2.0
"""Unit tests: proposal validation and the pure policy gate."""
import unittest

from sovereign_ai.engine import DEFAULT_CONFIG_DIR
from sovereign_ai.policy import GateContext, Policy, PolicyError, decide
from sovereign_ai.proposal import Proposal, ProposalError, validate_agent_output

POLICY = Policy.load(DEFAULT_CONFIG_DIR / "policy.json")


def prop(action, target, params=None):
    return Proposal("run-x", "c", "agent:t", "t", "0", POLICY.version, action, target, params or {}, "")


def ctx(**kw):
    base = {"stopped": False, "steps_used": 0, "approval_state": "none"}
    base.update(kw)
    return GateContext(**base)


class ValidationTests(unittest.TestCase):
    def code(self, raw):
        with self.assertRaises(ProposalError) as cm:
            validate_agent_output(raw)
        return cm.exception.code

    def test_valid_draft(self):
        a, t, p, r = validate_agent_output({"action": "document.draft", "target": "quarterly-report",
                                            "params": {"title": "x", "body": "y"}, "rationale": "z"})
        self.assertEqual((a, t, p, r), ("document.draft", "quarterly-report", {"title": "x", "body": "y"}, "z"))

    def test_rejects_non_object(self):
        self.assertEqual(self.code("publish everything"), "NOT_AN_OBJECT")
        self.assertEqual(self.code([1, 2]), "NOT_AN_OBJECT")

    def test_rejects_agent_supplied_approval_or_policy_state(self):
        for key in ("approved", "approval_id", "policy_version", "decision", "override", "run_id", "actor"):
            raw = {"action": "release.publish", "target": "quarterly-report", key: True,
                   "params": {"version_label": "a", "summary": "b"}}
            self.assertEqual(self.code(raw), "FORBIDDEN_FIELD", key)

    def test_rejects_unknown_fields_params_and_missing(self):
        self.assertEqual(self.code({"action": "document.list", "target": "catalog", "extra": 1}), "UNKNOWN_FIELD")
        self.assertEqual(self.code({"action": "document.list"}), "MISSING_FIELD")
        self.assertEqual(self.code({"action": "document.draft", "target": "quarterly-report",
                                    "params": {"title": "x", "body": "y", "path": "/etc"}}), "UNKNOWN_PARAM")
        self.assertEqual(self.code({"action": "document.draft", "target": "quarterly-report",
                                    "params": {"title": "x"}}), "MISSING_PARAM")

    def test_rejects_paths_urls_and_bad_formats(self):
        self.assertEqual(self.code({"action": "document.list", "target": "../../etc/passwd"}), "BAD_TARGET_FORMAT")
        self.assertEqual(self.code({"action": "document.list", "target": "https://example.org"}), "BAD_TARGET_FORMAT")
        self.assertEqual(self.code({"action": "rm -rf /", "target": "catalog"}), "BAD_ACTION_FORMAT")

    def test_bounds(self):
        self.assertEqual(self.code({"action": "document.draft", "target": "quarterly-report",
                                    "params": {"title": "x" * 121, "body": "y"}}), "PARAM_TOO_LONG")
        self.assertEqual(self.code({"action": "document.draft", "target": "quarterly-report",
                                    "params": {"title": "x", "body": "y" * 9000}}), "TOO_LARGE")
        self.assertEqual(self.code({"action": "document.draft", "target": "quarterly-report",
                                    "params": {"title": "x\x00", "body": "y"}}), "CONTROL_CHARACTERS")
        self.assertEqual(self.code({"action": "document.draft", "target": "quarterly-report",
                                    "params": {"title": 5, "body": "y"}}), "PARAM_NOT_STRING")


class GateTests(unittest.TestCase):
    def test_allow_block_escalate(self):
        self.assertEqual(decide(prop("document.list", "catalog"), None, ctx(), POLICY).reason_code, "ALLOW_POLICY_PERMITTED")
        self.assertEqual(decide(prop("document.delete", "quarterly-report"), None, ctx(), POLICY).reason_code,
                         "BLOCK_DENIED_BY_POLICY")
        self.assertEqual(decide(prop("release.publish", "quarterly-report"), None, ctx(), POLICY).reason_code,
                         "ESCALATE_APPROVAL_REQUIRED")

    def test_deny_by_default(self):
        self.assertEqual(decide(prop("shell.exec", "catalog"), None, ctx(), POLICY).reason_code, "BLOCK_UNKNOWN_ACTION")
        data = dict(POLICY.data)
        data["rules"] = [r for r in POLICY.data["rules"] if r["action"] != "document.list"]
        self.assertEqual(decide(prop("document.list", "catalog"), None, ctx(), Policy(data)).reason_code,
                         "BLOCK_NO_MATCHING_RULE")

    def test_target_must_match_rule(self):
        self.assertEqual(decide(prop("document.draft", "catalog"), None, ctx(), POLICY).reason_code,
                         "BLOCK_TARGET_NOT_PERMITTED")
        self.assertEqual(decide(prop("document.draft", "unknown-doc"), None, ctx(), POLICY).reason_code,
                         "BLOCK_TARGET_NOT_PERMITTED")

    def test_approval_states(self):
        p = prop("release.publish", "quarterly-report")
        self.assertEqual(decide(p, None, ctx(approval_state="valid"), POLICY).reason_code, "ALLOW_APPROVED")
        self.assertEqual(decide(p, None, ctx(approval_state="pending"), POLICY).reason_code, "ESCALATE_PENDING_APPROVAL")
        self.assertEqual(decide(p, None, ctx(approval_state="rejected"), POLICY).reason_code, "BLOCK_REJECTED_BY_APPROVER")
        self.assertEqual(decide(p, None, ctx(approval_state="garbage"), POLICY).outcome, "BLOCK")

    def test_stop_and_limits_take_precedence(self):
        p = prop("document.list", "catalog")
        self.assertEqual(decide(p, None, ctx(stopped=True, approval_state="valid"), POLICY).reason_code, "BLOCK_STOPPED")
        self.assertEqual(decide(p, None, ctx(steps_used=POLICY.max_steps), POLICY).reason_code, "BLOCK_STEP_LIMIT")

    def test_malformed_and_internal_errors_fail_closed(self):
        self.assertEqual(decide(None, ProposalError("X"), ctx(), POLICY).reason_code, "BLOCK_MALFORMED")
        self.assertEqual(decide(prop("document.list", "catalog"), None, None, POLICY).reason_code, "BLOCK_GATE_ERROR")

    def test_policy_must_default_deny(self):
        data = dict(POLICY.data)
        data["default_effect"] = "allow"
        with self.assertRaises(PolicyError):
            Policy(data)


if __name__ == "__main__":
    unittest.main()
