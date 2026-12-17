# System Architecture — AgentMesh Enterprise

## 1. C4 Container Diagram

```mermaid
flowchart TB
    Users["Enterprise Users & Customers\n(Web Console · Voice · External A2A Clients)"]

    subgraph Fabric["AgentMesh Enterprise Integration Fabric"]
        Edge["HTTP / SSE / WebSocket Edge\n(Stdlib Server or FastAPI ASGI)"]
        Voice["Full-Duplex Voice AI Gateway\n(VAD · Barge-In · STT/TTS Ports)"]
        A2A["A2A v1.0 Orchestrator\n(Supervisor + Care · Research · Sales Agents)"]
        MCP["MCP JSON-RPC 2.0 Server\n(tools/* · resources/* · prompts/*)"]
        Gov["Inline Governance Layer\n(RBAC · PII Masking · FinOps · Circuit Breaker · Audit)"]
    end

    subgraph Adapters["Enterprise System Adapter SDK"]
        CRM["CRM / ERP Adapter (SQLite / SQL)"]
        RAG["ACL Hybrid Knowledge RAG Adapter"]
        OAPI["OpenAPI / REST Adapter (Circuit-Protected)"]
        ROI["Business ROI & Telemetry Adapter"]
    end

    Users --> Edge
    Edge --> Voice --> A2A
    Edge --> A2A
    Edge --> MCP
    A2A -->|"MCP tools/call"| MCP
    MCP --> Gov --> Adapters
```

## 2. Multi-Agent Collaboration & Voice Barge-In Sequence

```mermaid
sequenceDiagram
    participant C as Customer (Voice / Web)
    participant V as Voice Gateway
    participant S as Supervisor Agent (A2A)
    participant Care as CustomerCareAgent
    participant Sales as SalesAdvisorAgent
    participant MCP as MCP + Governance
    participant Sys as CRM / KB / ROI

    C->>V: Audio Turn ("Check order ORD-1001 & upgrade options")
    V->>S: A2A message/send
    S->>Care: A2A Delegate (lookup order)
    Care->>MCP: tools/call crm_check_order
    MCP->>Sys: RBAC + PII Check + Query
    Sys-->>Care: Sanitized Order Data
    S->>Sales: A2A Delegate (upgrade recommendation)
    Sales->>MCP: tools/call kb_search_research + crm_qualify_lead
    MCP-->>Sales: Grounded Tier + Pipeline Logged
    S-->>V: Consolidated Grounded Response + Delegation Trace
    V-->>C: Streaming TTS Chunks (Cancellable via Barge-In)
```
