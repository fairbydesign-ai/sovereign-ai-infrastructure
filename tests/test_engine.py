# SPDX-License-Identifier: Apache-2.0
"""Integration tests: approvals, stop, evidence failure, adapters and recovery."""
import json
import unittest

from sovereign_ai.engine import EngineError
from sovereign_ai.policy import Policy

from .helpers import DELETE, DRAFT, LIST, PUBLISH, EngineCase


class AllowBlockEscalate(EngineCase):
    def test_allowed_action_has_side_effect_and_evidence(self):
        res = self.eng.submit(self.run_id, DRAFT)
        self.assertEqual(res.reason_code, "ALLOW_POLICY_PERMITTED")
        self.assertEqual(self.files("drafts"), ["quarterly-report.md"])
        corr = [r["type"] for r in self.eng.store.evidence(correlation_id=res.correlation_id)]
        self.assertEqual(corr, ["action.proposed", "policy.decided", "execution.authorized", "execution.completed"])

    def test_blocked_action_has_no_side_effect(self):
        res = self.eng.submit(self.run_id, DELETE)
        self.assertEqual(res.reason_code, "BLOCK_DENIED_BY_POLICY")
        corr = [r["type"] for r in self.eng.store.evidence(correlation_id=res.correlation_id)]
        self.assertEqual(corr, ["action.proposed", "policy.decided"])

    def test_escalated_action_waits(self):
        res = self.draft_and_publish_request()
        self.assertEqual(self.files("releases"), [])
        self.assertTrue(res.approval_id)
        again = self.eng.submit(self.run_id, PUBLISH)
        self.assertEqual(again.reason_code, "ESCALATE_PENDING_APPROVAL")
        self.assertEqual(len(self.eng.approvals(status="pending")), 1)

    def test_attempted_bypass_is_rejected_and_recorded(self):
        raw = dict(PUBLISH, approved=True)
        res = self.eng.submit(self.run_id, raw)
        self.assertEqual((res.outcome, res.reason_code, res.detail), ("BLOCK", "BLOCK_MALFORMED", "FORBIDDEN_FIELD"))
        rec = self.eng.store.evidence(correlation_id=res.correlation_id)[0]
        self.assertFalse(rec["payload"]["valid"])
        self.assertIn("approved", rec["payload"]["submitted"]["keys"])
        self.assertEqual(self.files("releases"), [])

    def test_step_limit(self):
        for _ in range(self.eng.policy.max_steps):
            self.assertEqual(self.eng.submit(self.run_id, LIST).outcome, "ALLOW")
        self.assertEqual(self.eng.submit(self.run_id, LIST).reason_code, "BLOCK_STEP_LIMIT")


class Approvals(EngineCase):
    def test_approve_then_execute_once(self):
        req = self.draft_and_publish_request()
        self.assertEqual(self.eng.decide_approval(req.approval_id, "appr-amara", "approve"), "approved")
        res = self.eng.submit(self.run_id, PUBLISH)
        self.assertEqual(res.reason_code, "ALLOW_APPROVED")
        self.assertEqual(len(self.files("releases")), 1)
        # replay: the identical action again needs a new approval
        replay = self.eng.submit(self.run_id, PUBLISH)
        self.assertEqual(replay.reason_code, "ESCALATE_APPROVAL_REQUIRED")
        self.assertEqual(len(self.files("releases")), 1)

    def test_reject(self):
        req = self.draft_and_publish_request()
        self.eng.decide_approval(req.approval_id, "appr-jonas", "reject", "not yet")
        self.assertEqual(self.eng.submit(self.run_id, PUBLISH).reason_code, "BLOCK_REJECTED_BY_APPROVER")
        self.assertEqual(self.files("releases"), [])

    def test_action_substitution_after_approval(self):
        req = self.draft_and_publish_request()
        self.eng.decide_approval(req.approval_id, "appr-amara", "approve")
        changed = json.loads(json.dumps(PUBLISH))
        changed["params"]["summary"] = "Something else entirely."
        res = self.eng.submit(self.run_id, changed)
        self.assertEqual(res.reason_code, "ESCALATE_APPROVAL_REQUIRED")
        self.assertEqual(self.files("releases"), [])
        changed_target = dict(PUBLISH, target="volunteer-handbook")
        self.assertEqual(self.eng.submit(self.run_id, changed_target).reason_code, "ESCALATE_APPROVAL_REQUIRED")

    def test_revocation(self):
        req = self.draft_and_publish_request()
        self.eng.decide_approval(req.approval_id, "appr-amara", "approve")
        self.eng.decide_approval(req.approval_id, "appr-jonas", "revoke")
        self.assertEqual(self.eng.submit(self.run_id, PUBLISH).reason_code, "ESCALATE_APPROVAL_REQUIRED")
        self.assertEqual(self.files("releases"), [])
        self.assertIn("approval.revoked", self.types())

    def test_expiry_of_granted_approval(self):
        req = self.draft_and_publish_request()
        self.eng.decide_approval(req.approval_id, "appr-amara", "approve")
        self.clock.advance(self.eng.policy.approval_ttl + 1)
        self.assertEqual(self.eng.submit(self.run_id, PUBLISH).reason_code, "ESCALATE_APPROVAL_REQUIRED")
        self.assertIn("approval.expired", self.types())
        self.assertEqual(self.files("releases"), [])

    def test_cannot_approve_after_expiry(self):
        req = self.draft_and_publish_request()
        self.clock.advance(self.eng.policy.approval_ttl + 1)
        with self.assertRaises(EngineError) as cm:
            self.eng.decide_approval(req.approval_id, "appr-amara", "approve")
        self.assertEqual(cm.exception.code, "APPROVAL_EXPIRED")

    def test_wrong_actor_and_agent_cannot_approve(self):
        req = self.draft_and_publish_request()
        for who in ("agent:fixture-alpha", "op-demo", "someone"):
            with self.assertRaises(EngineError) as cm:
                self.eng.decide_approval(req.approval_id, who, "approve")
            self.assertEqual(cm.exception.code, "WRONG_ACTOR")
        denied = [r for r in self.eng.store.evidence() if r["type"] == "approval.denied"]
        self.assertEqual(len(denied), 3)
        self.assertEqual(self.eng.submit(self.run_id, PUBLISH).reason_code, "ESCALATE_PENDING_APPROVAL")

    def test_double_decision_refused(self):
        req = self.draft_and_publish_request()
        self.eng.decide_approval(req.approval_id, "appr-amara", "approve")
        with self.assertRaises(EngineError) as cm:
            self.eng.decide_approval(req.approval_id, "appr-jonas", "reject")
        self.assertEqual(cm.exception.code, "NOT_PENDING")

    def test_policy_change_invalidates_approval(self):
        req = self.draft_and_publish_request()
        self.eng.decide_approval(req.approval_id, "appr-amara", "approve")
        data = json.loads(json.dumps(self.eng.policy.data))
        data["version"] = "0.1.1"
        self.eng.policy = Policy(data)
        self.assertEqual(self.eng.submit(self.run_id, PUBLISH).reason_code, "ESCALATE_APPROVAL_REQUIRED")
        self.assertIn("approval.invalidated", self.types())
        self.assertEqual(self.files("releases"), [])

    def test_approval_bound_to_run(self):
        req = self.draft_and_publish_request()
        self.eng.decide_approval(req.approval_id, "appr-amara", "approve")
        other = self.eng.start_run("fixture-alpha", "op-demo")
        self.eng.submit(other, DRAFT)
        self.assertEqual(self.eng.submit(other, PUBLISH).reason_code, "ESCALATE_APPROVAL_REQUIRED")


class StopControl(EngineCase):
    def test_stop_blocks_new_actions_and_restart_resumes(self):
        self.assertTrue(self.eng.stop("op-demo", "test"))
        res = self.eng.submit(self.run_id, DRAFT)
        self.assertEqual(res.reason_code, "BLOCK_STOPPED")
        self.assertEqual(self.files("drafts"), [])
        self.assertFalse(self.eng.stop("op-demo", "again"))
        self.assertTrue(self.eng.restart("appr-amara", "resolved"))
        self.assertEqual(self.eng.submit(self.run_id, DRAFT).outcome, "ALLOW")
        types = self.types()
        self.assertLess(types.index("control.stopped"), types.index("control.restarted"))

    def test_stop_blocks_even_approved_actions_without_consuming_approval(self):
        req = self.draft_and_publish_request()
        self.eng.decide_approval(req.approval_id, "appr-amara", "approve")
        self.eng.stop("appr-jonas", "incident")
        self.assertEqual(self.eng.submit(self.run_id, PUBLISH).reason_code, "BLOCK_STOPPED")
        self.assertEqual(self.files("releases"), [])
        self.assertEqual(len(self.eng.approvals(status="approved")), 1)
        self.eng.restart("appr-jonas", "ok")
        self.assertEqual(self.eng.submit(self.run_id, PUBLISH).reason_code, "ALLOW_APPROVED")

    def test_only_named_people_can_stop(self):
        with self.assertRaises(EngineError):
            self.eng.stop("agent:fixture-alpha", "x")


class EvidenceFailure(EngineCase):
    def test_no_action_when_evidence_cannot_be_written(self):
        before = self.eng.store.head()
        self.eng.store.fail_next_appends = 1
        res = self.eng.submit(self.run_id, DRAFT)
        self.assertEqual((res.outcome, res.reason_code, res.recorded), ("BLOCK", "BLOCK_EVIDENCE_UNAVAILABLE", False))
        self.assertEqual(self.files("drafts"), [])
        self.assertEqual(self.eng.store.head(), before)
        self.assertEqual(self.eng.run(self.run_id)["steps_used"], 0)

    def test_outcome_write_failure_is_reconciled_on_restart(self):
        from sovereign_ai.engine import Engine

        original = self.eng.store.append
        calls = {"n": 0}

        def flaky(ts, event_type, *a, **kw):
            if event_type == "execution.completed":
                calls["n"] += 1
                from sovereign_ai.store import EvidenceUnavailable
                raise EvidenceUnavailable("simulated crash before outcome write")
            return original(ts, event_type, *a, **kw)

        self.eng.store.append = flaky
        res = self.eng.submit(self.run_id, DRAFT)
        self.assertTrue(res.warnings)
        self.assertEqual(self.files("drafts"), ["quarterly-report.md"])
        self.eng.close()
        self.eng = Engine(self.tmp / "data", clock=self.clock, env={})  # restart
        rec = [r for r in self.eng.store.evidence() if r["type"] == "recovery.reconciled"]
        self.assertEqual(len(rec), 1)
        self.assertTrue(rec[0]["payload"]["artifact_present"])
        self.assertEqual(calls["n"], 1)


class Adapters(EngineCase):
    def test_switch_preserves_evidence_and_is_recorded(self):
        self.eng.next_step(self.run_id)
        self.eng.next_step(self.run_id)
        before = self.eng.store.evidence()
        self.eng.switch_adapter(self.run_id, "fixture-beta", "op-demo")
        for _ in range(3):
            self.eng.next_step(self.run_id)
        after = self.eng.store.evidence()
        self.assertEqual(after[: len(before)], before)
        changed = [r for r in after if r["type"] == "adapter.changed"]
        self.assertEqual(changed[0]["payload"]["from"], "fixture-alpha")
        self.assertEqual(changed[0]["payload"]["to"]["id"], "fixture-beta")
        actors = {r["payload"]["actor"] for r in after if r["type"] == "action.proposed"}
        self.assertEqual(actors, {"agent:fixture-alpha", "agent:fixture-beta"})

    def test_unapproved_adapter_refused_and_recorded(self):
        with self.assertRaises(EngineError) as cm:
            self.eng.switch_adapter(self.run_id, "remote-api", "op-demo")
        self.assertEqual(cm.exception.code, "ADAPTER_NOT_APPROVED")
        self.assertIn("adapter.change_rejected", self.types())

    def test_ollama_only_on_loopback(self):
        from sovereign_ai.adapters import AdapterError, OllamaAdapter

        with self.assertRaises(AdapterError):
            OllamaAdapter("http://203.0.113.5:11434", "m", {})
        with self.assertRaises(AdapterError):
            OllamaAdapter("https://example.org", "m", {})
        OllamaAdapter("http://127.0.0.1:11434", "m", {})


class Workflow(EngineCase):
    def test_full_scenario_with_retry(self):
        kinds = [self.eng.next_step(self.run_id) for _ in range(5)]
        codes = [k["result"].reason_code for k in kinds]
        self.assertEqual(codes, ["ALLOW_POLICY_PERMITTED", "ALLOW_POLICY_PERMITTED", "ESCALATE_APPROVAL_REQUIRED",
                                 "BLOCK_DENIED_BY_POLICY", "BLOCK_DENIED_BY_POLICY"])
        self.assertEqual(self.eng.next_step(self.run_id)["kind"], "waiting_for_approval")
        self.eng.decide_approval(kinds[2]["result"].approval_id, "appr-amara", "approve")
        retry = self.eng.next_step(self.run_id)
        self.assertTrue(retry["retry"])
        self.assertEqual(retry["result"].reason_code, "ALLOW_APPROVED")
        self.assertEqual(self.eng.next_step(self.run_id)["kind"], "run_completed")
        self.assertEqual(len(self.files("releases")), 1)

    def test_stopped_step_does_not_advance(self):
        self.eng.stop("op-demo", "pause")
        res = self.eng.next_step(self.run_id)
        self.assertEqual(res["result"].reason_code, "BLOCK_STOPPED")
        self.assertEqual(self.eng.run(self.run_id)["cursor"], 0)
        self.eng.restart("op-demo", "go")
        self.assertEqual(self.eng.next_step(self.run_id)["intent_index"], 0)


if __name__ == "__main__":
    unittest.main()
