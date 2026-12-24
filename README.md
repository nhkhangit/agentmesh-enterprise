# AgentMesh Enterprise — A2A v1.0 · MCP · Voice AI Integration Fabric

[![Core Stdlib CI](https://img.shields.io/github/actions/workflow/status/nhkhangit/agentmesh-enterprise/ci.yml?branch=main&label=CI&style=flat-square)](https://github.com/nhkhangit/agentmesh-enterprise/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/nhkhangit/agentmesh-enterprise?style=flat-square)](https://github.com/nhkhangit/agentmesh-enterprise/releases)
[![License: MIT](https://img.shields.io/badge/License-MIT-0284c7?style=flat-square)](./LICENSE)

An open-source **Enterprise AI Integration Fabric** enabling businesses to plug existing **CRM, ERP, Knowledge Bases, and REST/OpenAPI systems** into collaborating **A2A v1.0 Specialist Agents**, **MCP 2025-03-26 Tools/Resources**, and a **Full-Duplex Voice AI Gateway** — governed inline by **RBAC, PII Redaction, Circuit Breakers, FinOps Spend Caps, and an immutable SQLite Audit + Business ROI Ledger**.

![AgentMesh Enterprise Live Console Preview](./docs/assets/console-preview.png)

---

## Why This Exists (CTO Thesis)

Most enterprise AI initiatives stall between prototype and production because organizations lack a vendor-neutral **Integration & Governance Fabric**:
- **Advisory & Consulting (`SalesAdvisorAgent`):** Evaluates account tier + SLA/pricing docs and qualifies expansion pipeline (`LEAD-*`).
- **Deep Enterprise Research (`DeepResearchAgent`):** Executes ACL-filtered hybrid RAG with verifiable document citations (`KB-*`).
- **Customer Care (`CustomerCareAgent`):** Resolves order lookups (`ORD-*`), creates priority support tickets (`TKT-*`), and records ticket-deflection ROI.
- **Full-Duplex Voice AI (`VoiceSessionEngine`):** Connects callers over WebSocket/HTTP with RMS VAD end-of-turn detection and instant **Barge-In** interruption directly into the A2A Supervisor.

Read the CTO & Architecture docs:
- [CTO Executive Brief (Build vs. Buy & 1x→100x Unit Economics)](./docs/CTO_EXECUTIVE_BRIEF.md)
- [System Architecture (C4 & Sequence Diagrams)](./docs/ARCHITECTURE.md)
- [Security, Governance & DR Playbook](./docs/SECURITY_AND_DR.md)
- [RFC-001: Unified A2A + MCP + Voice Fabric](./docs/RFCs/RFC-001-unified-a2a-mcp-voice-fabric.md)
- [Enterprise Adapter SDK Guide](./docs/ADAPTER_SDK_GUIDE.md)

---

## System Architecture

```mermaid
flowchart TB
    Callers["Web Console · Voice Callers · External A2A Clients"] --> Edge["HTTP / SSE / WebSocket Edge\n(Zero-Dep Stdlib or FastAPI ASGI)"]
    Edge --> Voice["Full-Duplex Voice Gateway\n(VAD · Barge-In · STT/TTS Ports)"]
    Voice --> A2A["A2A v1.0 Orchestrator\n(Supervisor + Care · Research · Sales)"]
    Edge --> A2A
    A2A -->|"MCP tools/call"| MCP["MCP JSON-RPC 2.0 Server\n(tools/* · resources/* · prompts/*)"]
    MCP --> Gov["Inline Governance\n(RBAC · PII Masking · FinOps · Circuit Breaker · Audit)"]
    Gov --> Adapters["Pluggable EnterpriseAdapter SDK\n(CRM SQLite · ACL RAG · OpenAPI HTTP · ROI Ledger)"]
```

[Edit this architecture diagram in Geometal](https://tools.geometal.store/mermaid-sandbox#mau=agentmesh) to trace a refund above the automatic limit. Add a manager approval step and show where a rejected request stops.

---

## Protocol & Enterprise Feature Matrix

| Capability | Standard / Mechanism | Endpoints & Interfaces |
| :--- | :--- | :--- |
| **Agent-to-Agent (A2A v1.0)** | `AgentCard` discovery, `messageId` idempotency, SSE streaming, task cancel | `GET /.well-known/agent-card.json` · `POST /a2a/jsonrpc` (`message/send`, `message/stream`, `tasks/get`, `tasks/cancel`) |
| **Model Context Protocol (MCP)** | JSON-RPC 2.0 (`2025-03-26`) over HTTP & Stdio | `POST /mcp` (`initialize`, `tools/*`, `resources/*`, `prompts/*`) · `python -m agentmesh --mode mcp-stdio` |
| **Full-Duplex Voice AI** | `IDLE -> LISTENING -> THINKING -> SPEAKING -> INTERRUPTED` + Barge-In | `POST /api/v1/voice/turn` · `WS /ws/voice/{session_id}` (FastAPI ASGI) |
| **Enterprise Adapter SDK** | Pluggable `EnterpriseAdapter` ABC + declarative `OpenApiHttpAdapter` | `CrmSqliteAdapter`, `KnowledgeRagAdapter`, `OpenApiHttpAdapter`, `AnalyticsRoiAdapter` |
| **Governance & FinOps** | Role allow-lists, PII/secret redaction, `CircuitBreaker`, spend caps, audit | `GET /api/v1/roi/summary` · `GET /api/v1/audit/recent` · `GET /metrics` (Prometheus) |

---

## Quickstart (Zero External Dependencies Required)

### 1. Run Locally in 5 Seconds (Python 3.10+ Stdlib)

```bash
PYTHONPATH=src python -m agentmesh --host 127.0.0.1 --port 8090
```

Open **http://127.0.0.1:8090/** for the interactive **Enterprise Integration Fabric Console** (or `http://127.0.0.1:8090/?demo=1` to auto-run a multi-agent A2A + Voice demo).

### 2. Run Production ASGI + WebSocket Server via Docker

```bash
docker compose up --build
```

### 3. Run as an MCP Stdio Server (for Claude Desktop / Cursor / IDE Agents)

```bash
PYTHONPATH=src python -m agentmesh --mode mcp-stdio
```

---

## Verification

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```
