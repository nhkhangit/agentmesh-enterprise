"""Composition Root assembling Governance, Adapters, MCP, A2A, and Voice Gateway."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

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
from agentmesh.voice.session import VoiceSessionEngine


@dataclass
class AgentMeshRuntime:
    audit: AuditStore
    finops: FinOpsBudgetTracker
    registry: AdapterRegistry
    roi_adapter: AnalyticsRoiAdapter
    mcp: McpServer
    a2a: A2AServer
    voice: VoiceSessionEngine
    default_tenant: TenantContext

    @classmethod
    def create(
        cls,
        db_path: str | Path = ":memory:",
        public_base_url: str = "http://127.0.0.1:8090",
    ) -> AgentMeshRuntime:
        audit = AuditStore(db_path)
        finops = FinOpsBudgetTracker()
        registry = AdapterRegistry(
            policy=PolicyEngine(),
            pii=PiiGuardrail(),
            finops=finops,
            audit=audit,
        )
        crm = CrmSqliteAdapter(db_path)
        kb = KnowledgeRagAdapter()
        roi = AnalyticsRoiAdapter(db_path)
        registry.register(crm)
        registry.register(kb)
        registry.register(roi)

        mcp = McpServer(registry)
        supervisor = SupervisorOrchestratorAgent(mcp)
        a2a = A2AServer(
            supervisor=supervisor,
            task_store=A2ATaskStore(db_path),
            public_base_url=public_base_url,
        )
        voice = VoiceSessionEngine(a2a_server=a2a)
        default_tenant = TenantContext(
            tenant_id="default",
            allowed_departments=frozenset({"public", "sales", "support", "engineering"}),
            daily_budget_usd=50.0,
        )
        return cls(
            audit=audit,
            finops=finops,
            registry=registry,
            roi_adapter=roi,
            mcp=mcp,
            a2a=a2a,
            voice=voice,
            default_tenant=default_tenant,
        )
