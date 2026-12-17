"""Persistent SQLite audit ledger for all MCP tool calls and governance events."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from agentmesh.core.models import AuditEvent


class AuditStore:
    """Thread-safe SQLite audit ledger storing immutable governance events."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_events (
                    event_id TEXT PRIMARY KEY,
                    tenant_id TEXT NOT NULL,
                    actor_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    action TEXT NOT NULL,
                    target TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    pii_redactions INTEGER NOT NULL DEFAULT 0,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )

    def record(
        self,
        tenant_id: str,
        actor_id: str,
        role: str,
        action: str,
        target: str,
        outcome: str,
        pii_redactions: int = 0,
        metadata: dict[str, Any] | None = None,
    ) -> AuditEvent:
        event = AuditEvent(
            event_id=f"aud-{uuid.uuid4().hex[:12]}",
            tenant_id=tenant_id,
            actor_id=actor_id,
            role=role,
            action=action,
            target=target,
            outcome=outcome,
            pii_redactions=pii_redactions,
            metadata=metadata or {},
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO audit_events (
                    event_id, tenant_id, actor_id, role, action, target,
                    outcome, pii_redactions, metadata_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event.event_id,
                    event.tenant_id,
                    event.actor_id,
                    event.role,
                    event.action,
                    event.target,
                    event.outcome,
                    event.pii_redactions,
                    json.dumps(event.metadata, ensure_ascii=False),
                    event.created_at,
                ),
            )
        return event

    def recent(self, tenant_id: str, limit: int = 20) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            """
            SELECT event_id, tenant_id, actor_id, role, action, target,
                   outcome, pii_redactions, metadata_json, created_at
            FROM audit_events
            WHERE tenant_id = ?
            ORDER BY rowid DESC
            LIMIT ?
            """,
            (tenant_id, limit),
        ).fetchall()
        return [
            {
                "event_id": r["event_id"],
                "tenant_id": r["tenant_id"],
                "actor_id": r["actor_id"],
                "role": r["role"],
                "action": r["action"],
                "target": r["target"],
                "outcome": r["outcome"],
                "pii_redactions": r["pii_redactions"],
                "metadata": json.loads(r["metadata_json"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]
