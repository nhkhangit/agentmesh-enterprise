# Enterprise Adapter SDK Guide

Connect any existing **CRM, ERP, Ticketing, Billing, or Legacy REST API** into AgentMesh in under 50 lines while automatically inheriting **RBAC, PII Redaction, FinOps Budget Caps, Circuit Breakers, and Audit Logging**.

## Option A — Declarative REST / OpenAPI Binding (No Subclass Required)

```python
from agentmesh.adapters.openapi_http import EndpointBinding, OpenApiHttpAdapter

erp_adapter = OpenApiHttpAdapter(
    adapter_id="sap-erp-bridge",
    base_url="https://erp.internal.example",
    bindings=[
        EndpointBinding(
            tool_name="erp_get_inventory",
            method="POST",
            path="/api/v1/inventory/lookup",
            description="Check warehouse stock availability by SKU.",
            input_schema={
                "type": "object",
                "required": ["sku"],
                "properties": {"sku": {"type": "string"}},
            },
        )
    ],
)
registry.register(erp_adapter)
```

## Option B — Custom `EnterpriseAdapter` Subclass

Implement `list_tools()`, `invoke_tool()`, `list_resources()`, and `read_resource()` from `agentmesh.adapters.base.EnterpriseAdapter`, then register with `registry.register(adapter)`. All MCP clients and A2A specialist agents discover your new tools automatically.
