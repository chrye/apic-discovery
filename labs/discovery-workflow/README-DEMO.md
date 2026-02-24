# Discovery Workflow — Customer Demo Guide

This guide walks you through demonstrating the **API Center Discovery Chat App** to a customer. The demo shows how Azure API Center enables real-time discovery and invocation of MCP tools and A2A agents through a single APIM gateway.

---

## Pre-Demo Checklist

Before the demo, confirm everything is running:

| Resource | Verify |
|---|---|
| APIM Gateway | Open `https://apim-discovery-1.azure-api.net/weather-mcp` — should return SSE/JSON (not 404) |
| Chat App (SWA) | Open `https://lemon-river-05d60ff03.6.azurestaticapps.net` — page loads |
| Weather MCP | Container app `weather-mcp` is running in `rg-lab-discovery-agents-prod-1` |
| Catalog MCP | Container app `catalog-mcp` is running in `rg-lab-discovery-agents-prod-1` |

> **Tip**: Bookmark the chat URL with auto-discovery: `https://lemon-river-05d60ff03.6.azurestaticapps.net?gateway=https://apim-discovery-1.azure-api.net&auto=1`

---

## Demo Script (5 minutes)

### 1. Open the Chat App (30 sec)

Open the chat app URL in a browser. If using the `?auto=1` URL, it will auto-discover. Otherwise:

1. Enter the APIM Gateway URL: `https://apim-discovery-1.azure-api.net`
2. Click **Discover APIs**
3. The sidebar populates with discovered tools and agents:
   - **MCP Tools (6)**: `get_cities`, `get_weather`, `search_products`, `get_product`, `list_categories`, `check_stock`
   - **A2A Agents (2)**: Title Generator, Summary Generator

**Talking point**: _"The app queries Azure API Center to discover all registered APIs. It found 2 MCP servers with 6 tools, and 2 A2A agents — all through a single gateway."_

---

### 2. Demo MCP Tool — Weather (1 min)

1. In the sidebar, click the **`get_cities`** tool tag under Weather MCP
2. The chat shows the tool's parameters: `country` (string)
3. Type: `usa` → press Enter
4. Result shows: `['New York', 'Los Angeles', 'Chicago', 'Houston', 'Phoenix']`
5. Click **"Show JSON-RPC"** to expand the raw protocol payload

**Talking point**: _"This is calling the Weather MCP server using the standard JSON-RPC protocol over Streamable HTTP. The request goes: Browser → APIM → Container App. APIM handles auth, rate-limiting, and logging."_

Now try the weather:

1. Click the **`get_weather`** tool tag
2. Type: `London` → Enter
3. Result shows: weather condition, temperature, humidity

---

### 3. Demo MCP Tool — Product Catalog (1 min)

1. Click **`search_products`** under Product Catalog MCP
2. Type: `keyboard` → Enter
3. Result: product details for "Mechanical Keyboard"

4. Click **`list_categories`**
5. Type anything (no params needed) → Enter
6. Result: `{'Electronics': 4, 'Office': 3, 'Accessories': 1}`

7. Click **`check_stock`**
8. Type: `PROD-002` → Enter
9. Result: stock count for Mechanical Keyboard

**Talking point**: _"Same discovery pattern, different MCP server. Adding a new MCP server is just: build container, register in APIC, done — it appears automatically."_

---

### 4. Demo A2A Agent — Title Generator (1 min)

1. Click **Title Generator A2A Agent** in the sidebar
2. Type: `artificial intelligence in healthcare` → Enter
3. Result: A generated blog title like _"Why AI in Healthcare Matters: Insights and Strategies for Success"_
4. Click **"Show JSON-RPC"** — note the `message/send` method (A2A protocol)

**Talking point**: _"A2A agents use a different protocol — Google's Agent-to-Agent standard. But from the user's perspective, discovery is identical: query API Center, find the agent card, invoke. The A2A agents here are implemented as APIM policies — zero compute cost."_

---

### 5. Demo A2A Agent — Summary Generator (30 sec)

1. Click **Summary Generator A2A Agent**
2. Type or paste: `Azure API Center is a service that helps organizations catalog and govern their APIs. It supports REST APIs, MCP servers, and A2A agents. By centralizing API discovery, teams can reduce duplication, improve governance, and enable dynamic agent workflows.`
3. Result: A concise summary with word count

**Talking point**: _"Both MCP and A2A coexist in API Center. An AI agent can query APIC at runtime to discover what tools are available, then decide which to call."_

---

### 6. Show the Architecture (30 sec)

Switch to the architecture slide or draw on whiteboard:

```
┌──── API Center (Free) ────────┐
│  weather-mcp   (kind: mcp)    │     ← Discovery catalog
│  catalog-mcp   (kind: mcp)    │        (az apic api list)
│  title-agent   (kind: a2a)    │
│  summary-agent (kind: a2a)    │
└──────────────┬────────────────┘
               │ runtime URIs
               ▼
┌──── APIM Gateway (Basicv2) ───┐
│  /weather-mcp  → ACA backend  │     ← Single gateway
│  /catalog-mcp  → ACA backend  │        (auth, CORS, logging)
│  /title-agent  → policy stub  │
│  /summary-agent→ policy stub  │
└───────────────────────────────┘
```

**Talking points**:
- _"APIC is the catalog — it knows what exists. APIM is the gateway — it handles routing."_
- _"MCP servers run as containers. A2A agents run as APIM policies — no extra compute."_
- _"Total cost: ~$6.50/day. APIC is free. A2A agents are free."_

---

## Sample Chat Inputs by Tool

Quick reference for each tool — copy/paste during demo:

### MCP Tools

| Tool | Example Input | Expected Output |
|---|---|---|
| `get_cities` | `usa` | List of 5 US cities |
| `get_cities` | `portugal` | Lisbon, Porto, Braga, Faro, Coimbra |
| `get_weather` | `London` | Random weather data (temp, humidity, condition) |
| `get_weather` | `New York` | Random weather data |
| `search_products` | `keyboard` | Mechanical Keyboard (PROD-002) |
| `search_products` | `laptop` | Laptop Backpack (PROD-006) |
| `search_products` | `office` | Standing Desk Mat, Monitor Arm, Desk Organizer |
| `get_product` | `PROD-001` | Wireless Mouse details |
| `get_product` | `PROD-003` | USB-C Hub details |
| `list_categories` | (anything) | Electronics: 4, Office: 3, Accessories: 1 |
| `check_stock` | `PROD-002` | Stock count for Mechanical Keyboard |
| `check_stock` | `PROD-006` | Stock count for Laptop Backpack |

### A2A Agents

| Agent | Example Input | Expected Output |
|---|---|---|
| Title Generator | `artificial intelligence in healthcare` | Creative blog title |
| Title Generator | `cloud computing for startups` | Creative blog title |
| Title Generator | `sustainable energy innovations` | Creative blog title |
| Summary Generator | `Azure API Center is a service that helps organizations catalog and govern their APIs. It supports REST APIs, MCP servers, and A2A agents.` | Concise summary + word count |
| Summary Generator | `Kubernetes is an open-source container orchestration platform that automates deployment, scaling, and management of containerized applications across clusters of machines.` | Concise summary + word count |

---

## Troubleshooting

| Problem | Fix |
|---|---|
| Chat app shows "No MCP servers discovered" | Check APIM gateway URL is correct (no trailing slash). Verify containers are running: `az containerapp list -g rg-lab-discovery-agents-prod-1 -o table` |
| MCP discovery shows "Could not reach" | CORS may not be applied. Re-run the CORS cell in the notebook |
| A2A agent returns empty response | Check APIM subscription key is not required (set to `subscriptionRequired: false` in Bicep) |
| 404 errors on all calls | APIM may be stopped or deleted. Check resource group exists: `az group show -n rg-lab-discovery-hub-prod-1` |
| Chat app won't load | SWA may be deleted. Redeploy: run Part 10 cells in the notebook |

---

## Key Customer Questions & Answers

**Q: How does an AI agent discover available tools at runtime?**
> Query `az apic api list --query "[?kind=='mcp']"` to find MCP servers, then call `initialize` + `tools/list` to enumerate tool schemas. For A2A agents, query `kind=='a2a'` and fetch `/.well-known/agent.json`.

**Q: What protocols are supported?**
> MCP (Model Context Protocol) for structured tool invocation via JSON-RPC over Streamable HTTP. A2A (Agent-to-Agent) for natural-language inter-agent communication. Both coexist in the same API Center catalog.

**Q: What does this cost?**
> APIC Free tier ($0, 5 APIs). APIM Basicv2 (~$150/mo). ACA Consumption (~$5-10/mo). A2A agents are APIM policies — zero additional cost. Total: ~$165/mo.

**Q: Can this work with real LLM-powered agents?**
> Yes. The A2A agents here use stub policies for demo simplicity. In production, replace the policy with a backend pointing to an Azure OpenAI-powered agent. The discovery pattern is identical.

**Q: How do I add a new tool or agent?**
> Run `discovery-add-mcp.bicep` with new parameters (name, URL, path). It deploys the APIM proxy and registers in APIC in one step. The new API is immediately discoverable.

---

## Live URLs

| Resource | URL |
|---|---|
| Chat App | https://lemon-river-05d60ff03.6.azurestaticapps.net |
| Chat App (auto-discover) | https://lemon-river-05d60ff03.6.azurestaticapps.net?gateway=https://apim-discovery-1.azure-api.net&auto=1 |
| APIM Gateway | https://apim-discovery-1.azure-api.net |
| Weather MCP (direct) | https://weather-mcp.graymeadow-01cd526d.westeurope.azurecontainerapps.io |
| Catalog MCP (direct) | https://catalog-mcp.graymeadow-01cd526d.westeurope.azurecontainerapps.io |
