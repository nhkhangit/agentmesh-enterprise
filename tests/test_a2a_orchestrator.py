"""Tests for A2A v1.0 AgentCard discovery, multi-agent delegation, SSE stream, and tasks."""

from __future__ import annotations

import unittest

from agentmesh.a2a.agents import SupervisorOrchestratorAgent
from agentmesh.a2a.server import A2AServer
from agentmesh.a2a.task_store import A2ATaskStore
from agentmesh.adapters.base import AdapterRegistry
from agentmesh.adapters.crm_sqlite import CrmSqliteAdapter
from agentmesh.adapters.knowledge_rag import KnowledgeRagAdapter
from agentmesh.adapters.roi_analytics import AnalyticsRoiAdapter
from agentmesh.core.models import TenantContext
from agentmesh.governance.audit import AuditStore
from agentmesh.governance.pii import PiiGuardrail
from agentmesh.governance.rbac import PolicyEngine
from agentmesh.governance.resilience import FinOpsBudgetTracker
from agentmesh.mcp.protocol import McpServer


class TestA2AOrchestrator(unittest.TestCase):
    def setUp(self) -> None:
        registry = AdapterRegistry(
            policy=PolicyEngine(),
            pii=PiiGuardrail(),
            finops=FinOpsBudgetTracker(),
            audit=AuditStore(),
        )
        registry.register(CrmSqliteAdapter())
        registry.register(KnowledgeRagAdapter())
        registry.register(AnalyticsRoiAdapter())
        mcp = McpServer(registry)
        self.a2a = A2AServer(
            supervisor=SupervisorOrchestratorAgent(mcp),
            task_store=A2ATaskStore(),
        )
        self.tenant = TenantContext(
            tenant_id="acme",
            allowed_departments=frozenset({"sales", "support", "engineering"}),
        )

    def test_agent_card_discovery_matches_v1_schema(self) -> None:
        card = self.a2a.get_agent_card()
        self.assertEqual(card["name"], "AgentMesh Enterprise Orchestrator")
        self.assertEqual(card["supportedInterfaces"][0]["protocolBinding"], "JSONRPC")
        skill_ids = {s["id"] for s in card["skills"]}
        self.assertEqual(
            skill_ids,
            {
                "enterprise_orchestration",
                "customer_care_resolution",
                "enterprise_research_synthesis",
                "consulting_and_sales_advisory",
            },
        )

    def test_multi_agent_fanout_and_idempotent_message_replay(self) -> None:
        req = {
            "jsonrpc": "2.0",
            "id": "req-1",
            "method": "message/send",
            "params": {
                "message": {
                    "messageId": "msg-multi-001",
                    "role": "ROLE_USER",
                    "contextId": "ctx-enterprise-1",
                    "parts": [
                        {
                            "text": (
                                "Check order ORD-1001 status, research SLA policy, "
                                "and recommend an Enterprise plan upgrade."
                            )
                        }
                    ],
                }
            },
        }
        resp = self.a2a.handle_request(req, tenant=self.tenant)
        res = resp["result"]
        self.assertEqual(res["status"]["state"], "TASK_STATE_COMPLETED")
        trace = res["metadata"]["delegationTrace"]
        delegated_agents = [h["toAgent"] for h in trace]
        self.assertEqual(
            delegated_agents,
            ["customer-care-agent", "deep-research-agent", "sales-advisor-agent"],
        )
        reply_text = res["history"][1]["parts"][0]["text"]
        self.assertIn("ORD-1001", reply_text)
        self.assertIn("KB-ENT-001", reply_text)
        self.assertIn("LEAD-", reply_text)

        # Replay with identical messageId must return the exact same taskId without duplicating
        replay = self.a2a.handle_request(req, tenant=self.tenant)
        self.assertEqual(replay["result"]["taskId"], res["taskId"])

    def test_tasks_get_cancel_and_sse_streaming(self) -> None:
        events = list(
            self.a2a.stream_request(
                {
                    "jsonrpc": "2.0",
                    "id": "req-stream",
                    "method": "message/stream",
                    "params": {
                        "message": {
                            "messageId": "msg-stream-001",
                            "role": "ROLE_USER",
                            "parts": [{"text": "Open a ticket for delayed order ORD-1001"}],
                        }
                    },
                },
                tenant=self.tenant,
            )
        )
        event_types = [e["event"] for e in events]
        self.assertEqual(event_types[0], "status")
        self.assertIn("delegation", event_types)
        self.assertEqual(event_types[-1], "completed")

        task_id = events[-1]["data"]["taskId"]
        fetched = self.a2a.handle_request(
            {"jsonrpc": "2.0", "id": 2, "method": "tasks/get", "params": {"taskId": task_id}}
        )
        self.assertEqual(fetched["result"]["taskId"], task_id)

        canceled = self.a2a.handle_request(
            {"jsonrpc": "2.0", "id": 3, "method": "tasks/cancel", "params": {"taskId": task_id}}
        )
        self.assertEqual(canceled["result"]["status"]["state"], "TASK_STATE_CANCELED")


if __name__ == "__main__":
    unittest.main()
