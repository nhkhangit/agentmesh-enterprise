"""Domain specialist agents collaborating over A2A v1.0 and invoking MCP tools."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from agentmesh.a2a.models import (
    AgentCapabilities,
    AgentCard,
    AgentInterface,
    AgentSkill,
    DelegationHop,
)
from agentmesh.core.models import ActorContext, TenantContext
from agentmesh.mcp.protocol import McpServer


@dataclass(frozen=True)
class SpecialistReply:
    agent_name: str
    skill_id: str
    text: str
    mcp_tools_used: list[str]
    data: dict[str, Any]


class BaseSpecialistAgent:
    name: str
    role: str
    skill: AgentSkill

    def __init__(self, mcp: McpServer) -> None:
        self.mcp = mcp

    def agent_card(self, base_url: str = "http://localhost:8090") -> AgentCard:
        return AgentCard(
            name=self.name,
            description=self.skill.description,
            version="1.0.0",
            supported_interfaces=[AgentInterface(url=f"{base_url.rstrip('/')}/a2a/jsonrpc")],
            capabilities=AgentCapabilities(streaming=True, push_notifications=False),
            skills=[self.skill],
        )

    def _call_mcp(
        self, req_id: int, tool_name: str, arguments: dict[str, Any], tenant: TenantContext
    ) -> tuple[dict[str, Any], bool]:
        actor = ActorContext(actor_id=self.name, role=self.role, tenant=tenant)
        resp = self.mcp.handle_request(
            {
                "jsonrpc": "2.0",
                "id": req_id,
                "method": "tools/call",
                "params": {"name": tool_name, "arguments": arguments},
            },
            actor=actor,
        )
        res = resp.get("result", {})
        is_err = bool(res.get("isError", False))
        text = res.get("content", [{}])[0].get("text", "{}")
        if is_err:
            return {"error": text}, True
        return json.loads(text), False


class CustomerCareAgent(BaseSpecialistAgent):
    name = "customer-care-agent"
    role = "customer_care"
    skill = AgentSkill(
        id="customer_care_resolution",
        name="Customer Care & Order Support",
        description="Resolves order status inquiries, creates support tickets, and tracks SLA.",
        tags=["support", "orders", "tickets", "care"],
    )

    def handle(self, prompt: str, tenant: TenantContext) -> SpecialistReply:
        tools_used: list[str] = []
        order_match = re.search(r"\bORD-\d+\b", prompt.upper())
        order_id = order_match.group(0) if order_match else "ORD-1001"

        order_data, _ = self._call_mcp(1, "crm_check_order", {"order_id": order_id}, tenant)
        tools_used.append("crm_check_order")
        order = order_data.get("order")

        ticket_created = None
        if order and any(w in prompt.lower() for w in ("ticket", "delay", "issue")):
            tkt, err = self._call_mcp(
                2,
                "crm_create_ticket",
                {
                    "customer_id": order["customer_id"],
                    "subject": f"Priority follow-up for {order_id}",
                    "priority": "HIGH",
                },
                tenant,
            )
            tools_used.append("crm_create_ticket")
            if not err:
                ticket_created = tkt

        self._call_mcp(
            3,
            "roi_record_impact",
            {
                "category": "ticket_deflection",
                "value_usd": 35.0,
                "llm_cost_usd": 0.012,
                "hours_saved": 0.4,
                "notes": f"Automated care resolution for {order_id}",
            },
            tenant,
        )
        tools_used.append("roi_record_impact")

        if order:
            msg = (
                f"[CustomerCare] Order `{order['order_id']}` for **{order['company_name']}** "
                f"({order['tier']} tier) — product *{order['product_name']}* is currently "
                f"**{order['status']}** (ETA: {order['eta']})."
            )
            if ticket_created:
                msg += f" Opened support ticket `{ticket_created['ticket_id']}` (HIGH priority)."
        else:
            msg = f"[CustomerCare] No matching order found for `{order_id}`."

        return SpecialistReply(
            agent_name=self.name,
            skill_id=self.skill.id,
            text=msg,
            mcp_tools_used=tools_used,
            data={"order": order, "ticket": ticket_created},
        )


class DeepResearchAgent(BaseSpecialistAgent):
    name = "deep-research-agent"
    role = "research"
    skill = AgentSkill(
        id="enterprise_research_synthesis",
        name="Enterprise Knowledge Research",
        description="Performs ACL-filtered hybrid RAG synthesis with grounded document citations.",
        tags=["research", "rag", "sla", "knowledge"],
    )

    def handle(self, prompt: str, tenant: TenantContext) -> SpecialistReply:
        tools_used: list[str] = []
        kb_data, _ = self._call_mcp(
            1, "kb_search_research", {"query": prompt, "top_k": 2}, tenant
        )
        tools_used.append("kb_search_research")
        results = kb_data.get("results", [])

        self._call_mcp(
            2,
            "roi_record_impact",
            {
                "category": "research_time_saved",
                "value_usd": 60.0,
                "llm_cost_usd": 0.018,
                "hours_saved": 0.75,
                "notes": "Enterprise knowledge synthesis with citations",
            },
            tenant,
        )
        tools_used.append("roi_record_impact")

        if results:
            top = results[0]
            citations = ", ".join(f"`{r['doc_id']}`" for r in results)
            msg = (
                f"[DeepResearch] Grounded in {citations}: **{top['title']}** — {top['excerpt']}"
            )
        else:
            msg = "[DeepResearch] No authorized knowledge documents matched this query."

        return SpecialistReply(
            agent_name=self.name,
            skill_id=self.skill.id,
            text=msg,
            mcp_tools_used=tools_used,
            data={"results": results},
        )


class SalesAdvisorAgent(BaseSpecialistAgent):
    name = "sales-advisor-agent"
    role = "sales"
    skill = AgentSkill(
        id="consulting_and_sales_advisory",
        name="Solution Consulting & Lead Qualification",
        description="Evaluates account tier, recommends upgrade plans, and qualifies pipeline.",
        tags=["consulting", "sales", "upgrade", "pricing", "advisory"],
    )

    def handle(self, prompt: str, tenant: TenantContext) -> SpecialistReply:
        tools_used: list[str] = []
        acct_query = "Nova" if "nova" in prompt.lower() else "Acme"
        cust_data, _ = self._call_mcp(1, "crm_lookup_customer", {"query": acct_query}, tenant)
        tools_used.append("crm_lookup_customer")
        matches = cust_data.get("matches", [])
        company = matches[0]["company_name"] if matches else "Enterprise Prospect"
        current_tier = matches[0]["tier"] if matches else "Growth"

        kb_data, _ = self._call_mcp(
            2, "kb_search_research", {"query": "enterprise plan upgrade SLA pricing", "top_k": 1},
            tenant,
        )
        tools_used.append("kb_search_research")
        kb_top = kb_data.get("results", [{}])[0]

        lead_data, err = self._call_mcp(
            3,
            "crm_qualify_lead",
            {
                "company_name": company,
                "use_case": "Enterprise A2A + Voice AI Upgrade",
                "estimated_deal_usd": 54000.0,
            },
            tenant,
        )
        tools_used.append("crm_qualify_lead")

        self._call_mcp(
            4,
            "roi_record_impact",
            {
                "category": "consulting_pipeline_lift",
                "value_usd": 250.0,
                "llm_cost_usd": 0.02,
                "hours_saved": 1.0,
                "notes": f"Qualified expansion opportunity for {company}",
            },
            tenant,
        )
        tools_used.append("roi_record_impact")

        lead_id = lead_data.get("lead_id", "N/A") if not err else "N/A"
        sla_note = kb_top.get("excerpt", "99.95% SLA with dedicated A2A & Voice gateway.")
        msg = (
            f"[SalesAdvisor] Account **{company}** (current tier: `{current_tier}`) is a strong "
            f"fit for the Enterprise Plan ({sla_note}) — Qualified pipeline opportunity "
            f"`{lead_id}` ($54,000 est. ARR)."
        )
        return SpecialistReply(
            agent_name=self.name,
            skill_id=self.skill.id,
            text=msg,
            mcp_tools_used=tools_used,
            data={"account": matches[0] if matches else None, "lead": lead_data},
        )


class SupervisorOrchestratorAgent:
    """Routes & fans out requests across specialist A2A agents and builds trace."""

    name = "agentmesh-supervisor"

    def __init__(self, mcp: McpServer) -> None:
        self.care = CustomerCareAgent(mcp)
        self.research = DeepResearchAgent(mcp)
        self.sales = SalesAdvisorAgent(mcp)

    def all_skills(self) -> list[AgentSkill]:
        return [
            AgentSkill(
                id="enterprise_orchestration",
                name="Multi-Agent Enterprise Orchestration",
                description=(
                    "Coordinates Customer Care, Deep Research, and Consulting/Sales agents "
                    "over A2A v1.0 and MCP."
                ),
                tags=["a2a", "orchestrator", "enterprise"],
            ),
            self.care.skill,
            self.research.skill,
            self.sales.skill,
        ]

    def execute_turn(
        self, prompt: str, tenant: TenantContext
    ) -> tuple[str, list[DelegationHop], list[str]]:
        lower = prompt.lower()
        targets: list[BaseSpecialistAgent] = []

        if any(
            k in lower
            for k in ("ord-", "order", "ticket", "support", "delay", "shipping", "status", "care")
        ):
            targets.append(self.care)
        if any(
            k in lower
            for k in ("research", "sla", "policy", "architecture", "doc", "guide", "citation")
        ):
            targets.append(self.research)
        if any(
            k in lower
            for k in ("upgrade", "plan", "price", "pricing", "consult", "sales", "lead", "roi")
        ):
            targets.append(self.sales)

        if not targets:
            targets.append(self.research)

        replies: list[SpecialistReply] = []
        hops: list[DelegationHop] = []
        all_tools: list[str] = []

        for agent in targets:
            reply = agent.handle(prompt, tenant)
            replies.append(reply)
            hops.append(
                DelegationHop(
                    from_agent=self.name,
                    to_agent=reply.agent_name,
                    skill_id=reply.skill_id,
                    mcp_tools_used=reply.mcp_tools_used,
                    summary=reply.text,
                )
            )
            for t in reply.mcp_tools_used:
                if t not in all_tools:
                    all_tools.append(t)

        combined = "\n\n".join(r.text for r in replies)
        return combined, hops, all_tools
