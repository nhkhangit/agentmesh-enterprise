# Security, Governance & Disaster Recovery Architecture

## 1. Threat Model & Mitigations

| Threat Vector | Concrete Control in AgentMesh | Verification |
| :--- | :--- | :--- |
| **Unauthorized Tool Execution** | `PolicyEngine` checks `ActorContext.role` against explicit role-to-tool allow-lists before any adapter executes | `tests/test_governance.py` & `test_adapters_and_mcp.py` |
| **PII Leakage into LLM Context / Logs** | `PiiGuardrail.redact()` masks emails, phone numbers, 13–19 digit card numbers, and `api_key/token/secret` fields | `tests/test_governance.py` |
| **Cross-Department Knowledge Exposure** | `KnowledgeRagAdapter` pre-filters passages by `department_acl` prior to hybrid fusion | `tests/test_adapters_and_mcp.py` |
| **Downstream ERP/API Cascading Failure** | `CircuitBreaker` (`CLOSED -> OPEN -> HALF_OPEN`) isolates failing external REST backends | `tests/test_governance.py` & `test_adapters_and_mcp.py` |
| **Runaway LLM / Token Spend** | `FinOpsBudgetTracker` enforces per-tenant daily USD ceilings and rejects over-budget requests | `tests/test_governance.py` |
| **Duplicate Task / Retry Side Effects** | `A2ATaskStore` deduplicates `messageId` idempotently; all mutating calls log to immutable `AuditStore` | `tests/test_a2a_orchestrator.py` |

## 2. Role-Based Access Control (RBAC) Matrix

| Role | Allowed MCP Tool Scopes |
| :--- | :--- |
| `customer_care` | `crm_lookup_customer`, `crm_check_order`, `crm_create_ticket`, `kb_search_research`, `kb_get_document`, `roi_record_impact` |
| `research` | `kb_search_research`, `kb_get_document`, `crm_lookup_customer`, `roi_record_impact` |
| `sales` | `crm_lookup_customer`, `crm_check_order`, `crm_qualify_lead`, `kb_search_research`, `kb_get_document`, `roi_record_impact` |
| `admin` / `supervisor` | Full wildcard access (`*`) across registered enterprise adapters + `roi_executive_summary` |

## 3. Reliability, RTO/RPO & Graceful Degradation

- **Recovery Time Objective (RTO):** `< 60 seconds` (stateless worker restart via Docker/systemd backed by persistent SQLite/PostgreSQL state).
- **Recovery Point Objective (RPO):** `0` committed A2A tasks / audit events / ROI entries (ACID persistence in `AuditStore` & `A2ATaskStore`).
- **Graceful Degradation:** When an external REST adapter opens its `CircuitBreaker`, specialist agents return explicit degraded-status notices and escalate to human ticket creation instead of hanging voice or chat sessions.
