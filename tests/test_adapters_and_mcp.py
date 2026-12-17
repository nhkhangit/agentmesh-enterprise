"""Tests for Enterprise Adapters (CRM, KB RAG, OpenAPI REST, ROI) and MCP Server."""

from __future__ import annotations

import json
import unittest

from agentmesh.adapters.base import AdapterRegistry
from agentmesh.adapters.crm_sqlite import CrmSqliteAdapter
from agentmesh.adapters.knowledge_rag import KnowledgeRagAdapter
from agentmesh.adapters.openapi_http import EndpointBinding, OpenApiHttpAdapter
from agentmesh.adapters.roi_analytics import AnalyticsRoiAdapter
from agentmesh.core.models import ActorContext, TenantContext
from agentmesh.governance.audit import AuditStore
from agentmesh.governance.pii import PiiGuardrail
from agentmesh.governance.rbac import PolicyEngine
from agentmesh.governance.resilience import CircuitBreaker, FinOpsBudgetTracker
from agentmesh.mcp.protocol import McpServer


class TestAdaptersAndMcp(unittest.TestCase):
    def setUp(self) -> None:
        self.audit = AuditStore()
        self.registry = AdapterRegistry(
            policy=PolicyEngine(),
            pii=PiiGuardrail(),
            finops=FinOpsBudgetTracker(),
            audit=self.audit,
        )
        self.registry.register(CrmSqliteAdapter())
        self.registry.register(KnowledgeRagAdapter())
        self.registry.register(AnalyticsRoiAdapter())
        self.mcp = McpServer(self.registry)

        self.tenant = TenantContext(
            tenant_id="acme",
            allowed_departments=frozenset({"sales", "support", "engineering"}),
        )
        self.sales_actor = ActorContext("agent-sales", "sales", self.tenant)
        self.research_actor = ActorContext("agent-res", "research", self.tenant)

    def test_mcp_initialize_tools_resources_and_prompts(self) -> None:
        init = self.mcp.handle_request({"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        self.assertEqual(init["result"]["protocolVersion"], "2025-03-26")

        tools = self.mcp.handle_request({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        names = {t["name"] for t in tools["result"]["tools"]}
        self.assertTrue(
            {"crm_check_order", "kb_search_research", "roi_record_impact"}.issubset(names)
        )

        res_list = self.mcp.handle_request({"jsonrpc": "2.0", "id": 3, "method": "resources/list"})
        uris = {r["uri"] for r in res_list["result"]["resources"]}
        self.assertIn("enterprise://crm/overview", uris)

        res_read = self.mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "resources/read",
                "params": {"uri": "enterprise://crm/overview"},
            },
            actor=self.sales_actor,
        )
        overview = json.loads(res_read["result"]["contents"][0]["text"])
        self.assertEqual(overview["customers_count"], 3)

        prompt = self.mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "prompts/get",
                "params": {"name": "consult_solution", "arguments": {"company": "Acme"}},
            }
        )
        self.assertIn("Acme", prompt["result"]["messages"][0]["content"]["text"])

    def test_crm_pii_masking_and_rbac_enforcement(self) -> None:
        lookup = self.mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {"name": "crm_lookup_customer", "arguments": {"query": "Acme"}},
            },
            actor=self.sales_actor,
        )
        self.assertFalse(lookup["result"]["isError"])
        body = json.loads(lookup["result"]["content"][0]["text"])
        self.assertEqual(body["matches"][0]["company_name"], "Acme Logistics")
        self.assertEqual(body["matches"][0]["contact_email"], "[REDACTED_EMAIL]")

        denied = self.mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 11,
                "method": "tools/call",
                "params": {
                    "name": "crm_create_ticket",
                    "arguments": {"customer_id": "CUST-101", "subject": "x", "priority": "LOW"},
                },
            },
            actor=self.research_actor,
        )
        self.assertTrue(denied["result"]["isError"])
        self.assertIn("not permitted", denied["result"]["content"][0]["text"])

    def test_knowledge_rag_acl_isolation_and_roi_calculation(self) -> None:
        res = self.mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 20,
                "method": "tools/call",
                "params": {
                    "name": "kb_search_research",
                    "arguments": {"query": "executive payroll hr policy", "top_k": 5},
                },
            },
            actor=self.research_actor,
        )
        body = json.loads(res["result"]["content"][0]["text"])
        doc_ids = [item["doc_id"] for item in body["results"]]
        self.assertNotIn("KB-SEC-004", doc_ids)

        roi_call = self.mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 21,
                "method": "tools/call",
                "params": {
                    "name": "roi_record_impact",
                    "arguments": {
                        "category": "ticket_deflection",
                        "value_usd": 45.0,
                        "llm_cost_usd": 0.05,
                        "hours_saved": 0.75,
                    },
                },
            },
            actor=self.sales_actor,
        )
        roi = json.loads(roi_call["result"]["content"][0]["text"])
        self.assertEqual(roi["total_value_usd"], 45.0)
        self.assertGreater(roi["net_roi_percent"], 1000.0)

    def test_openapi_adapter_circuit_breaker_trips_on_failures(self) -> None:
        calls = 0

        def flaky_transport(
            method: str, path: str, payload: dict[str, object]
        ) -> dict[str, object]:
            nonlocal calls
            calls += 1
            raise TimeoutError("ERP upstream timeout")

        erp = OpenApiHttpAdapter(
            adapter_id="erp-mock",
            base_url="https://erp.example",
            bindings=[
                EndpointBinding(
                    tool_name="erp_ping",
                    method="GET",
                    path="/health",
                    description="Check ERP",
                    input_schema={"type": "object", "properties": {}},
                )
            ],
            transport=flaky_transport,
            circuit_breaker=CircuitBreaker(failure_threshold=2, recovery_timeout_sec=60.0),
        )
        self.registry.register(erp)
        admin = ActorContext("admin-1", "admin", self.tenant)

        for _ in range(2):
            out = self.mcp.handle_request(
                {
                    "jsonrpc": "2.0",
                    "id": 30,
                    "method": "tools/call",
                    "params": {"name": "erp_ping", "arguments": {}},
                },
                actor=admin,
            )
            self.assertTrue(out["result"]["isError"])

        third = self.mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": 31,
                "method": "tools/call",
                "params": {"name": "erp_ping", "arguments": {}},
            },
            actor=admin,
        )
        self.assertTrue(third["result"]["isError"])
        self.assertIn("OPEN", third["result"]["content"][0]["text"])
        self.assertEqual(calls, 2)


if __name__ == "__main__":
    unittest.main()
