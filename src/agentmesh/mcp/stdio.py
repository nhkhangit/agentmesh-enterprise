"""Stdio JSON-RPC 2.0 runner for MCP clients (Claude Desktop, Cursor, Antigravity)."""

from __future__ import annotations

import json
import sys

from agentmesh.adapters.base import AdapterRegistry
from agentmesh.adapters.crm_sqlite import CrmSqliteAdapter
from agentmesh.adapters.knowledge_rag import KnowledgeRagAdapter
from agentmesh.adapters.roi_analytics import AnalyticsRoiAdapter
from agentmesh.governance.audit import AuditStore
from agentmesh.governance.pii import PiiGuardrail
from agentmesh.governance.rbac import PolicyEngine
from agentmesh.governance.resilience import FinOpsBudgetTracker
from agentmesh.mcp.protocol import McpServer


def serve_stdio(db_path: str = ":memory:") -> None:
    registry = AdapterRegistry(
        policy=PolicyEngine(),
        pii=PiiGuardrail(),
        finops=FinOpsBudgetTracker(),
        audit=AuditStore(db_path),
    )
    registry.register(CrmSqliteAdapter(db_path))
    registry.register(KnowledgeRagAdapter())
    registry.register(AnalyticsRoiAdapter(db_path))

    server = McpServer(registry)
    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        payload = json.loads(raw)
        resp = server.handle_request(payload)
        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    serve_stdio()
