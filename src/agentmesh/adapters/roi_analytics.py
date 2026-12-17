"""Business ROI & Efficiency Analytics Adapter tracking ticket deflection, hours, and pipeline."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agentmesh.adapters.base import EnterpriseAdapter
from agentmesh.core.models import ActorContext, ResourceSpec, ToolSpec


class AnalyticsRoiAdapter(EnterpriseAdapter):
    """Persists measurable business outcomes (deflection savings, research hours, deal value)."""

    adapter_id = "roi-analytics"
    domain = "business_roi"

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS roi_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tenant_id TEXT NOT NULL,
                    category TEXT NOT NULL,
                    value_usd REAL NOT NULL,
                    llm_cost_usd REAL NOT NULL,
                    hours_saved REAL NOT NULL,
                    notes TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

    def list_tools(self) -> list[ToolSpec]:
        return [
            ToolSpec(
                name="roi_record_impact",
                description="Record measurable business value (USD saved/pipeline, hours, AI cost).",
                input_schema={
                    "type": "object",
                    "required": ["category", "value_usd", "llm_cost_usd"],
                    "properties": {
                        "category": {"type": "string"},
                        "value_usd": {"type": "number"},
                        "llm_cost_usd": {"type": "number"},
                        "hours_saved": {"type": "number", "default": 0.0},
                        "notes": {"type": "string", "default": ""},
                    },
                },
                adapter_id=self.adapter_id,
                is_write=True,
            ),
            ToolSpec(
                name="roi_executive_summary",
                description="Aggregate total business value, AI cost, hours saved, and Net ROI %.",
                input_schema={"type": "object", "properties": {}},
                adapter_id=self.adapter_id,
            ),
        ]

    def list_resources(self) -> list[ResourceSpec]:
        return [
            ResourceSpec(
                uri="enterprise://roi/summary",
                name="Executive Business ROI Summary",
                description="Aggregated financial impact and FinOps cost ratio per tenant.",
            )
        ]

    def read_resource(self, uri: str, actor: ActorContext) -> dict[str, Any]:
        summary = self.get_summary(actor.tenant.tenant_id)
        summary["uri"] = uri
        return summary

    def get_summary(self, tenant_id: str) -> dict[str, Any]:
        row = self._conn.execute(
            """
            SELECT
                COUNT(*) AS event_count,
                COALESCE(SUM(value_usd), 0.0) AS total_value_usd,
                COALESCE(SUM(llm_cost_usd), 0.0) AS total_llm_cost_usd,
                COALESCE(SUM(hours_saved), 0.0) AS total_hours_saved
            FROM roi_events
            WHERE tenant_id = ?
            """,
            (tenant_id,),
        ).fetchone()
        total_val = float(row["total_value_usd"])
        total_cost = float(row["total_llm_cost_usd"])
        net_val = total_val - total_cost
        roi_pct = ((net_val / total_cost) * 100.0) if total_cost > 0 else 0.0
        return {
            "tenant_id": tenant_id,
            "events_recorded": int(row["event_count"]),
            "total_value_usd": round(total_val, 2),
            "total_llm_cost_usd": round(total_cost, 4),
            "net_value_usd": round(net_val, 2),
            "total_hours_saved": round(float(row["total_hours_saved"]), 2),
            "net_roi_percent": round(roi_pct, 1),
        }

    def invoke_tool(
        self, tool_name: str, arguments: dict[str, Any], actor: ActorContext
    ) -> dict[str, Any]:
        if tool_name == "roi_record_impact":
            now = datetime.now(timezone.utc).isoformat()
            with self._conn:
                self._conn.execute(
                    """
                    INSERT INTO roi_events (
                        tenant_id, category, value_usd, llm_cost_usd,
                        hours_saved, notes, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        actor.tenant.tenant_id,
                        str(arguments.get("category", "general")),
                        float(arguments.get("value_usd", 0.0)),
                        float(arguments.get("llm_cost_usd", 0.0)),
                        float(arguments.get("hours_saved", 0.0)),
                        str(arguments.get("notes", "")),
                        now,
                    ),
                )
            return self.get_summary(actor.tenant.tenant_id)

        if tool_name == "roi_executive_summary":
            return self.get_summary(actor.tenant.tenant_id)

        raise ValueError(f"Unsupported ROI tool: {tool_name}")
