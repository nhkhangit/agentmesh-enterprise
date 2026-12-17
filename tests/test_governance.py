"""Unit tests for AgentMesh governance: PII, RBAC, CircuitBreaker, FinOps, Audit."""

from __future__ import annotations

import unittest

from agentmesh.core.models import ActorContext, TenantContext
from agentmesh.governance.audit import AuditStore
from agentmesh.governance.pii import PiiGuardrail
from agentmesh.governance.rbac import AccessDeniedError, PolicyEngine
from agentmesh.governance.resilience import (
    BudgetExceededError,
    CircuitBreaker,
    CircuitOpenError,
    FinOpsBudgetTracker,
)


class FakeClock:
    def __init__(self, now: float = 100.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


class TestGovernance(unittest.TestCase):
    def test_pii_guardrail_redacts_email_phone_card_and_secrets(self) -> None:
        guard = PiiGuardrail()
        raw = (
            "Contact alice@example.com or +1-555-019-2834, "
            "card 4111 2222 3333 4444, api_key=supersecret123"
        )
        cleaned, count = guard.redact_text(raw)
        self.assertEqual(count, 4)
        self.assertIn("[REDACTED_EMAIL]", cleaned)
        self.assertIn("[REDACTED_PHONE]", cleaned)
        self.assertIn("[REDACTED_CARD]", cleaned)
        self.assertIn("[REDACTED_SECRET]", cleaned)

        nested, n_count = guard.redact_obj({"email": "bob@acme.io", "token": "tok_abc"})
        self.assertEqual(n_count, 2)
        self.assertEqual(nested["email"], "[REDACTED_EMAIL]")
        self.assertEqual(nested["token"], "[REDACTED_SECRET]")

    def test_rbac_policy_enforces_role_scopes(self) -> None:
        policy = PolicyEngine()
        tenant = TenantContext(tenant_id="acme")
        research_actor = ActorContext(actor_id="agent-res", role="research", tenant=tenant)
        sales_actor = ActorContext(actor_id="agent-sales", role="sales", tenant=tenant)

        policy.authorize_tool(research_actor, "kb_search_research")
        with self.assertRaises(AccessDeniedError):
            policy.authorize_tool(research_actor, "crm_create_ticket")

        policy.authorize_tool(sales_actor, "crm_qualify_lead")

    def test_circuit_breaker_transitions_closed_open_half_open_closed(self) -> None:
        clk = FakeClock(10.0)
        cb = CircuitBreaker(failure_threshold=2, recovery_timeout_sec=15.0, clock=clk)

        self.assertEqual(cb.state, "CLOSED")
        cb.record_failure()
        self.assertEqual(cb.state, "CLOSED")
        cb.record_failure()
        self.assertEqual(cb.state, "OPEN")

        with self.assertRaises(CircuitOpenError):
            cb.before_call()

        clk.now = 26.0
        self.assertEqual(cb.state, "HALF_OPEN")
        cb.before_call()
        cb.record_success()
        self.assertEqual(cb.state, "CLOSED")

    def test_finops_budget_and_audit_ledger(self) -> None:
        tracker = FinOpsBudgetTracker()
        snap = tracker.check_and_record(
            "acme", daily_budget_usd=1.0, estimated_cost_usd=0.6, tokens=500
        )
        self.assertEqual(snap["spent_usd"], 0.6)
        with self.assertRaises(BudgetExceededError):
            tracker.check_and_record(
                "acme", daily_budget_usd=1.0, estimated_cost_usd=0.5, tokens=500
            )

        audit = AuditStore()
        ev = audit.record("acme", "agent-1", "sales", "tools/call", "crm_qualify_lead", "OK", 1)
        self.assertTrue(ev.event_id.startswith("aud-"))
        rows = audit.recent("acme")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["pii_redactions"], 1)


if __name__ == "__main__":
    unittest.main()
