"""Spec-compliant Agent2Agent (A2A v1.0) data contracts."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class AgentSkill:
    id: str
    name: str
    description: str
    tags: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "tags": self.tags,
        }


@dataclass(frozen=True)
class AgentInterface:
    url: str
    protocol_binding: str = "JSONRPC"
    protocol_version: str = "1.0"

    def to_dict(self) -> dict[str, Any]:
        return {
            "url": self.url,
            "protocolBinding": self.protocol_binding,
            "protocolVersion": self.protocol_version,
        }


@dataclass(frozen=True)
class AgentCapabilities:
    streaming: bool = True
    push_notifications: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "streaming": self.streaming,
            "pushNotifications": self.push_notifications,
        }


@dataclass(frozen=True)
class AgentCard:
    name: str
    description: str
    version: str
    supported_interfaces: list[AgentInterface]
    capabilities: AgentCapabilities
    skills: list[AgentSkill]

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "version": self.version,
            "supportedInterfaces": [i.to_dict() for i in self.supported_interfaces],
            "capabilities": self.capabilities.to_dict(),
            "skills": [s.to_dict() for s in self.skills],
        }


@dataclass(frozen=True)
class MessagePart:
    text: str

    def to_dict(self) -> dict[str, Any]:
        return {"text": self.text}


@dataclass(frozen=True)
class A2AMessage:
    message_id: str
    role: str
    parts: list[MessagePart]
    context_id: str

    def text_content(self) -> str:
        return "\n".join(p.text for p in self.parts if p.text).strip()

    def to_dict(self) -> dict[str, Any]:
        return {
            "messageId": self.message_id,
            "role": self.role,
            "parts": [p.to_dict() for p in self.parts],
            "contextId": self.context_id,
        }


@dataclass(frozen=True)
class DelegationHop:
    from_agent: str
    to_agent: str
    skill_id: str
    mcp_tools_used: list[str]
    summary: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "fromAgent": self.from_agent,
            "toAgent": self.to_agent,
            "skillId": self.skill_id,
            "mcpToolsUsed": self.mcp_tools_used,
            "summary": self.summary,
        }


@dataclass(frozen=True)
class A2ATask:
    task_id: str
    context_id: str
    state: str
    history: list[A2AMessage]
    delegation_trace: list[DelegationHop] = field(default_factory=list)
    mcp_tools_used: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "taskId": self.task_id,
            "contextId": self.context_id,
            "status": {"state": self.state},
            "history": [m.to_dict() for m in self.history],
            "metadata": {
                "delegationTrace": [d.to_dict() for d in self.delegation_trace],
                "mcpToolsUsed": self.mcp_tools_used,
            },
        }
