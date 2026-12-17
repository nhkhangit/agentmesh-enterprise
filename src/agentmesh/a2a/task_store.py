"""Persistent SQLite A2A task store with messageId idempotency and cancellation."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from agentmesh.a2a.models import A2AMessage, A2ATask, DelegationHop, MessagePart


class A2ATaskStore:
    """Persists A2A tasks and prevents duplicate execution on retried messageIds."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS a2a_tasks (
                    task_id TEXT PRIMARY KEY,
                    context_id TEXT NOT NULL,
                    state TEXT NOT NULL,
                    history_json TEXT NOT NULL,
                    trace_json TEXT NOT NULL,
                    tools_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS a2a_message_dedup (
                    message_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL
                );
                """
            )

    def find_by_message_id(self, message_id: str) -> A2ATask | None:
        row = self._conn.execute(
            "SELECT task_id FROM a2a_message_dedup WHERE message_id = ?",
            (message_id,),
        ).fetchone()
        if not row:
            return None
        return self.get(row["task_id"])

    def save(self, task: A2ATask, trigger_message_id: str | None = None) -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self._conn:
            self._conn.execute(
                """
                INSERT INTO a2a_tasks (
                    task_id, context_id, state, history_json, trace_json, tools_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(task_id) DO UPDATE SET
                    state = excluded.state,
                    history_json = excluded.history_json,
                    trace_json = excluded.trace_json,
                    tools_json = excluded.tools_json,
                    updated_at = excluded.updated_at
                """,
                (
                    task.task_id,
                    task.context_id,
                    task.state,
                    json.dumps([m.to_dict() for m in task.history], ensure_ascii=False),
                    json.dumps([d.to_dict() for d in task.delegation_trace], ensure_ascii=False),
                    json.dumps(task.mcp_tools_used, ensure_ascii=False),
                    now,
                ),
            )
            if trigger_message_id:
                self._conn.execute(
                    "INSERT OR IGNORE INTO a2a_message_dedup (message_id, task_id) VALUES (?, ?)",
                    (trigger_message_id, task.task_id),
                )

    def get(self, task_id: str) -> A2ATask | None:
        row = self._conn.execute(
            "SELECT * FROM a2a_tasks WHERE task_id = ?",
            (task_id,),
        ).fetchone()
        if not row:
            return None
        history = [
            A2AMessage(
                message_id=m["messageId"],
                role=m["role"],
                parts=[MessagePart(text=p["text"]) for p in m["parts"]],
                context_id=m["contextId"],
            )
            for m in json.loads(row["history_json"])
        ]
        trace = [
            DelegationHop(
                from_agent=d["fromAgent"],
                to_agent=d["toAgent"],
                skill_id=d["skillId"],
                mcp_tools_used=d["mcpToolsUsed"],
                summary=d["summary"],
            )
            for d in json.loads(row["trace_json"])
        ]
        tools = json.loads(row["tools_json"])
        return A2ATask(
            task_id=row["task_id"],
            context_id=row["context_id"],
            state=row["state"],
            history=history,
            delegation_trace=trace,
            mcp_tools_used=tools,
        )

    def cancel(self, task_id: str) -> A2ATask | None:
        task = self.get(task_id)
        if not task:
            return None
        canceled = A2ATask(
            task_id=task.task_id,
            context_id=task.context_id,
            state="TASK_STATE_CANCELED",
            history=task.history,
            delegation_trace=task.delegation_trace,
            mcp_tools_used=task.mcp_tools_used,
        )
        self.save(canceled)
        return canceled
