"""ACL-Scoped Hybrid Knowledge RAG Adapter for enterprise advisory & research."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Any

from agentmesh.adapters.base import EnterpriseAdapter
from agentmesh.core.models import ActorContext, ResourceSpec, ToolSpec


@dataclass(frozen=True)
class KnowledgeDoc:
    doc_id: str
    title: str
    department: str
    category: str
    content: str
    vector: tuple[float, float, float, float]


def _tokenize(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))


def _cosine(a: tuple[float, ...], b: tuple[float, ...]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    return dot / (na * nb) if na > 0 and nb > 0 else 0.0


def _query_vector(query: str) -> tuple[float, float, float, float]:
    t = _tokenize(query)
    # 4 semantic dimensions: [pricing/upgrade, support/sla, voice/a2a, security/compliance]
    return (
        1.0 if t & {"upgrade", "plan", "enterprise", "pricing", "tier", "roi", "sales"} else 0.1,
        1.0 if t & {"order", "sla", "support", "ticket", "refund", "delivery", "care"} else 0.1,
        1.0 if t & {"voice", "a2a", "mcp", "agent", "barge", "adapter", "architecture"} else 0.1,
        1.0 if t & {"security", "rbac", "pii", "compliance", "audit", "privacy", "hr"} else 0.1,
    )


DEFAULT_DOCS: list[KnowledgeDoc] = [
    KnowledgeDoc(
        doc_id="KB-ENT-001",
        title="Enterprise Plan Upgrade & SLA Guide",
        department="sales",
        category="Pricing & SLA",
        content=(
            "Enterprise tier includes 99.95% SLA, dedicated A2A Federation gateway, "
            "unlimited MCP adapters, full-duplex Voice AI with <350ms barge-in, "
            "and custom FinOps budget caps starting at $4,500/month."
        ),
        vector=(0.95, 0.70, 0.80, 0.40),
    ),
    KnowledgeDoc(
        doc_id="KB-SUP-002",
        title="Order Provisioning & Escalation Playbook",
        department="support",
        category="Customer Care",
        content=(
            "Growth and Enterprise provisioning orders settle within 24 hours. "
            "If an order is IN_TRANSIT_PROVISIONING past ETA, issue a HIGH priority "
            "support ticket and notify the customer account lead."
        ),
        vector=(0.30, 0.98, 0.25, 0.35),
    ),
    KnowledgeDoc(
        doc_id="KB-ENG-003",
        title="A2A + MCP + Voice Adapter Integration Reference",
        department="engineering",
        category="Architecture",
        content=(
            "AgentMesh connects legacy ERPs and CRMs through EnterpriseAdapter plugins "
            "exposed over MCP JSON-RPC 2.0, orchestrated by A2A v1.0 AgentCards and "
            "streamed to callers via full-duplex Voice AI sessions."
        ),
        vector=(0.35, 0.25, 0.98, 0.65),
    ),
    KnowledgeDoc(
        doc_id="KB-SEC-004",
        title="Executive Compensation & Restricted HR Policy",
        department="executive-restricted",
        category="Restricted",
        content="Confidential executive compensation bands and internal payroll schedules.",
        vector=(0.60, 0.10, 0.10, 0.98),
    ),
]


class KnowledgeRagAdapter(EnterpriseAdapter):
    """ACL-filtered Hybrid RRF knowledge retrieval adapter for research & consulting."""

    adapter_id = "knowledge-rag"
    domain = "enterprise_knowledge"

    def __init__(self, docs: list[KnowledgeDoc] | None = None) -> None:
        self._docs = docs or list(DEFAULT_DOCS)

    def list_tools(self) -> list[ToolSpec]:
        return [
            ToolSpec(
                name="kb_search_research",
                description="Hybrid ACL-filtered search across enterprise SLA, pricing, and docs.",
                input_schema={
                    "type": "object",
                    "required": ["query"],
                    "properties": {
                        "query": {"type": "string"},
                        "top_k": {"type": "integer", "default": 3},
                    },
                },
                adapter_id=self.adapter_id,
            ),
            ToolSpec(
                name="kb_get_document",
                description="Fetch a specific knowledge document by doc_id if authorized.",
                input_schema={
                    "type": "object",
                    "required": ["doc_id"],
                    "properties": {"doc_id": {"type": "string"}},
                },
                adapter_id=self.adapter_id,
            ),
        ]

    def list_resources(self) -> list[ResourceSpec]:
        return [
            ResourceSpec(
                uri="enterprise://kb/catalog",
                name="Enterprise Knowledge Catalog",
                description="ACL-scoped list of indexed enterprise documents.",
            )
        ]

    def read_resource(self, uri: str, actor: ActorContext) -> dict[str, Any]:
        allowed = actor.tenant.allowed_departments
        visible = [
            {
                "doc_id": d.doc_id,
                "title": d.title,
                "department": d.department,
                "category": d.category,
            }
            for d in self._docs
            if d.department in allowed
        ]
        return {"uri": uri, "documents": visible}

    def invoke_tool(
        self, tool_name: str, arguments: dict[str, Any], actor: ActorContext
    ) -> dict[str, Any]:
        allowed = actor.tenant.allowed_departments
        scoped = [d for d in self._docs if d.department in allowed]

        if tool_name == "kb_get_document":
            doc_id = str(arguments.get("doc_id", "")).strip()
            for doc in scoped:
                if doc.doc_id == doc_id:
                    return {
                        "document": {
                            "doc_id": doc.doc_id,
                            "title": doc.title,
                            "department": doc.department,
                            "category": doc.category,
                            "content": doc.content,
                        }
                    }
            return {"document": None}

        if tool_name == "kb_search_research":
            query = str(arguments.get("query", "")).strip()
            top_k = max(1, int(arguments.get("top_k", 3)))
            if not scoped:
                return {"results": []}

            q_vec = _query_vector(query)
            q_toks = _tokenize(query)
            dense = sorted(scoped, key=lambda d: _cosine(q_vec, d.vector), reverse=True)
            lexical = sorted(
                scoped,
                key=lambda d: len(q_toks & _tokenize(f"{d.title} {d.content}")),
                reverse=True,
            )

            scores: dict[str, float] = defaultdict(float)
            by_id = {d.doc_id: d for d in scoped}
            for rank, doc in enumerate(dense, start=1):
                scores[doc.doc_id] += 1.0 / (60 + rank)
            for rank, doc in enumerate(lexical, start=1):
                scores[doc.doc_id] += 1.0 / (60 + rank)

            top_ids = sorted(scores, key=lambda k: scores[k], reverse=True)[:top_k]
            return {
                "results": [
                    {
                        "doc_id": by_id[did].doc_id,
                        "title": by_id[did].title,
                        "department": by_id[did].department,
                        "score": round(scores[did], 6),
                        "excerpt": by_id[did].content,
                    }
                    for did in top_ids
                ]
            }

        raise ValueError(f"Unsupported KB tool: {tool_name}")
