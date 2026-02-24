# Discovery Workflow Lab

Demonstrates **API Center (APIC) discovery and invocation** of MCP tools and A2A agents through a single Azure API Management (APIM) gateway — with a browser-based chat app for live demos.

## Architecture

```
┌─────────────── RG-Hub ───────────────┐    ┌───── RG-Agents ──────┐
│  APIM (Basicv2) ← single gateway    │    │  ACR (container reg)  │
│  APIC (Free)    ← central catalog   │    │  ACA Env              │
│  LAW + App Insights ← monitoring    │    │  ├─ weather-mcp       │
│                                      │    │  └─ catalog-mcp       │
│  APIs registered:                    │    └───────────────────────┘
│  ├─ weather-mcp    (MCP, streamable) │
│  ├─ catalog-mcp    (MCP, streamable) │
│  ├─ title-agent    (A2A, policy)     │
│  └─ summary-agent  (A2A, policy)     │
└──────────────────────────────────────┘
```

## Cost

| Resource | SKU | Cost |
|---|---|---|
| APIM | Basicv2 | ~$150/month |
| APIC | Free | $0 (5 API limit) |
| ACA | Consumption | ~$5-10/month |
| ACR | Basic | ~$5/month |
| SWA | Free | $0 |
| **Total** | | **~$160-165/month** |

> A2A agents run as APIM policies — **zero compute cost**.

## Incremental Deployment

Run cells in `discovery-demo.ipynb` top-to-bottom:

1. **Hub** — APIM + APIC + monitoring → `discovery-hub.bicep`
2. **Agent Infra** — ACR + ACA environment → `discovery-agents-infra.bicep`
3. **Weather MCP** — build container + register → `discovery-add-mcp.bicep`
4. **Catalog MCP** — build container + register → `discovery-add-mcp.bicep`
5. **Title A2A** — APIM policy agent → `discovery-add-title-a2a.bicep`
6. **Summary A2A** — APIM policy agent → `discovery-add-summary-a2a.bicep`

After each step, the new API is immediately discoverable via `az apic api list`.

## Discovery Flow

```
APIC (catalog)
  ├─ Query by kind: "mcp" → get runtime URIs
  │   ├─ initialize() → tools/list() → discover tool schemas
  │   └─ tools/call() → invoke with arguments
  │
  └─ Query by kind: "a2a" → get runtime URIs
      ├─ GET /.well-known/agent.json → agent card + skills
      └─ POST / → message/send → get agent response
```

## Chat App

The `chat-app/` folder contains a single-page web app deployed to Azure Static Web Apps:

- **Discovery sidebar**: shows all MCP tools and A2A agents found via APIC
- **Chat interface**: invoke tools/agents from a conversational UI  
- **Protocol viewer**: inspect raw JSON-RPC request/response payloads

Configure via URL params: `?gateway=https://your-apim.azure-api.net&auto=1`

## Files

| File | Purpose |
|---|---|
| `discovery-demo.ipynb` | Main orchestration notebook |
| `discovery-hub.bicep` | Hub infrastructure (APIM + APIC) |
| `discovery-agents-infra.bicep` | Container compute (ACR + ACA) |
| `discovery-add-mcp.bicep` | Generic MCP registration (reusable) |
| `discovery-add-title-a2a.bicep` | Title A2A agent wrapper |
| `discovery-add-summary-a2a.bicep` | Summary A2A agent wrapper |
| `chat-app/index.html` | Browser-based discovery & invocation UI |
| `requirements.txt` | Python dependencies |

## Prerequisites

- Azure CLI (`az`) with API Center extension
- Python 3.10+ with `requests`
- Node.js (for SWA CLI deployment)
- Existing agent source code in `../mcp-from-api/src/`
