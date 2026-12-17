"""SQLite-backed Enterprise CRM/ERP Adapter exposing customer, order, ticket, and lead tools."""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agentmesh.adapters.base import EnterpriseAdapter
from agentmesh.core.models import ActorContext, ResourceSpec, ToolSpec


class CrmSqliteAdapter(EnterpriseAdapter):
    """Connects AI agents to operational CRM/Order/Ticket/Lead records stored in SQLite."""

    adapter_id = "crm-sqlite"
    domain = "crm_and_orders"

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema_and_seed()

    def _init_schema_and_seed(self) -> None:
        with self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS customers (
                    customer_id TEXT PRIMARY KEY,
                    company_name TEXT NOT NULL,
                    tier TEXT NOT NULL,
                    contact_email TEXT NOT NULL,
                    annual_contract_usd REAL NOT NULL,
                    account_health TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS orders (
                    order_id TEXT PRIMARY KEY,
                    customer_id TEXT NOT NULL,
                    product_name TEXT NOT NULL,
                    amount_usd REAL NOT NULL,
                    status TEXT NOT NULL,
                    eta TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS tickets (
                    ticket_id TEXT PRIMARY KEY,
                    customer_id TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    priority TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS leads (
                    lead_id TEXT PRIMARY KEY,
                    company_name TEXT NOT NULL,
                    use_case TEXT NOT NULL,
                    estimated_deal_usd REAL NOT NULL,
                    stage TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            count = self._conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
            if count == 0:
                self._conn.executemany(
                    "INSERT INTO customers VALUES (?, ?, ?, ?, ?, ?)",
                    [
                        (
                            "CUST-101",
                            "Acme Logistics",
                            "Growth",
                            "ops@acmelogistics.example",
                            18000.0,
                            "GREEN",
                        ),
                        (
                            "CUST-102",
                            "Nova Retail Group",
                            "Enterprise",
                            "it@novaretail.example",
                            72000.0,
                            "EXPANSION_READY",
                        ),
                        (
                            "CUST-103",
                            "Horizon Cloud Labs",
                            "Starter",
                            "founder@horizonlabs.example",
                            4800.0,
                            "AT_RISK",
                        ),
                    ],
                )
                self._conn.executemany(
                    "INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)",
                    [
                        (
                            "ORD-1001",
                            "CUST-101",
                            "AgentMesh Growth Plan (10 Seats)",
                            1500.0,
                            "IN_TRANSIT_PROVISIONING",
                            "2026-12-19",
                        ),
                        (
                            "ORD-1002",
                            "CUST-102",
                            "Enterprise Voice + A2A Cluster",
                            6000.0,
                            "DELIVERED",
                            "2026-12-10",
                        ),
                    ],
                )

    def list_tools(self) -> list[ToolSpec]:
        return [
            ToolSpec(
                name="crm_lookup_customer",
                description="Look up enterprise account tier, health, and contract value.",
                input_schema={
                    "type": "object",
                    "required": ["query"],
                    "properties": {"query": {"type": "string"}},
                },
                adapter_id=self.adapter_id,
            ),
            ToolSpec(
                name="crm_check_order",
                description="Check order fulfillment status and ETA by order_id (e.g. ORD-1001).",
                input_schema={
                    "type": "object",
                    "required": ["order_id"],
                    "properties": {"order_id": {"type": "string"}},
                },
                adapter_id=self.adapter_id,
            ),
            ToolSpec(
                name="crm_create_ticket",
                description="Open a tracked support ticket for a customer.",
                input_schema={
                    "type": "object",
                    "required": ["customer_id", "subject", "priority"],
                    "properties": {
                        "customer_id": {"type": "string"},
                        "subject": {"type": "string"},
                        "priority": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH"]},
                    },
                },
                adapter_id=self.adapter_id,
                is_write=True,
            ),
            ToolSpec(
                name="crm_qualify_lead",
                description="Qualify and persist a consulting/expansion sales opportunity.",
                input_schema={
                    "type": "object",
                    "required": ["company_name", "use_case", "estimated_deal_usd"],
                    "properties": {
                        "company_name": {"type": "string"},
                        "use_case": {"type": "string"},
                        "estimated_deal_usd": {"type": "number"},
                    },
                },
                adapter_id=self.adapter_id,
                is_write=True,
            ),
        ]

    def list_resources(self) -> list[ResourceSpec]:
        return [
            ResourceSpec(
                uri="enterprise://crm/overview",
                name="CRM Accounts & Orders Snapshot",
                description="Summary counts of enterprise accounts, orders, tickets, and leads.",
            )
        ]

    def read_resource(self, uri: str, actor: ActorContext) -> dict[str, Any]:
        customers = self._conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0]
        orders = self._conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        tickets = self._conn.execute("SELECT COUNT(*) FROM tickets").fetchone()[0]
        leads = self._conn.execute("SELECT COUNT(*) FROM leads").fetchone()[0]
        return {
            "uri": uri,
            "tenant_id": actor.tenant.tenant_id,
            "customers_count": customers,
            "orders_count": orders,
            "open_tickets": tickets,
            "qualified_leads": leads,
        }

    def invoke_tool(
        self, tool_name: str, arguments: dict[str, Any], actor: ActorContext
    ) -> dict[str, Any]:
        if tool_name == "crm_lookup_customer":
            q = f"%{str(arguments.get('query', '')).strip()}%"
            rows = self._conn.execute(
                """
                SELECT customer_id, company_name, tier, contact_email,
                       annual_contract_usd, account_health
                FROM customers
                WHERE customer_id LIKE ? OR company_name LIKE ?
                """,
                (q, q),
            ).fetchall()
            return {"matches": [dict(r) for r in rows]}

        if tool_name == "crm_check_order":
            order_id = str(arguments.get("order_id", "")).strip().upper()
            row = self._conn.execute(
                """
                SELECT o.order_id, o.customer_id, c.company_name, c.tier,
                       o.product_name, o.amount_usd, o.status, o.eta
                FROM orders o
                JOIN customers c ON c.customer_id = o.customer_id
                WHERE o.order_id = ?
                """,
                (order_id,),
            ).fetchone()
            return {"order": dict(row) if row else None}

        if tool_name == "crm_create_ticket":
            ticket_id = f"TKT-{uuid.uuid4().hex[:6].upper()}"
            now = datetime.now(timezone.utc).isoformat()
            customer_id = str(arguments.get("customer_id", "CUST-101")).strip()
            subject = str(arguments.get("subject", "Support request")).strip()
            priority = str(arguments.get("priority", "MEDIUM")).upper()
            with self._conn:
                self._conn.execute(
                    "INSERT INTO tickets VALUES (?, ?, ?, ?, ?, ?)",
                    (ticket_id, customer_id, subject, priority, "OPEN", now),
                )
            return {
                "ticket_id": ticket_id,
                "customer_id": customer_id,
                "subject": subject,
                "priority": priority,
                "status": "OPEN",
            }

        if tool_name == "crm_qualify_lead":
            lead_id = f"LEAD-{uuid.uuid4().hex[:6].upper()}"
            now = datetime.now(timezone.utc).isoformat()
            company = str(arguments.get("company_name", "Enterprise Prospect")).strip()
            use_case = str(arguments.get("use_case", "AI Automation")).strip()
            deal_usd = float(arguments.get("estimated_deal_usd", 25000.0))
            with self._conn:
                self._conn.execute(
                    "INSERT INTO leads VALUES (?, ?, ?, ?, ?, ?)",
                    (lead_id, company, use_case, deal_usd, "QUALIFIED", now),
                )
            return {
                "lead_id": lead_id,
                "company_name": company,
                "use_case": use_case,
                "estimated_deal_usd": deal_usd,
                "stage": "QUALIFIED",
            }

        raise ValueError(f"Unsupported CRM tool: {tool_name}")
