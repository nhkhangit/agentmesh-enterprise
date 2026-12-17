# RFC-001: Unified A2A v1.0, MCP, and Full-Duplex Voice AI Fabric

- **Status:** Accepted
- **Author:** Khang Nguyen
- **Date:** 2026-12-18

## Summary

Standardize enterprise AI connectivity around two open protocols—**A2A v1.0** for inter-agent task orchestration and **MCP** for deterministic enterprise system access—fronted by a **Full-Duplex Voice AI Gateway** and a mandatory inline governance layer.

## Motivation

1. Connecting N agents directly to M enterprise systems creates `N x M` custom connectors with inconsistent security.
2. Keeping voice, chat, and internal research on separate backends causes duplicated business logic and fragmented ROI tracking.

## Decision

- **MCP** serves as the *vertical bridge* between agents and enterprise systems (`CRM`, `Knowledge RAG`, `OpenAPI/REST`, `ROI Ledger`).
- **A2A v1.0** serves as the *horizontal mesh* between `SupervisorOrchestratorAgent` and domain specialists (`CustomerCareAgent`, `DeepResearchAgent`, `SalesAdvisorAgent`).
- **Voice AI Gateway** translates audio frames/VAD end-of-turn/Barge-In directly into `A2A` `message/send` turns so voice and text share identical enterprise grounding, RBAC, and audit trails.

## Alternatives Considered

- **Single monolithic agent with 30+ raw tools:** Rejected due to prompt bloat, weak role isolation, and brittle multi-domain reasoning.
- **Proprietary workflow engine without A2A/MCP:** Rejected due to vendor lock-in and inability to federate external partner agents.
