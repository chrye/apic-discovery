"""
Dynamic Orchestration Chat Server (v2 — APIC-first)
=====================================================
Live-queries Azure API Center as the 'phone book' for all APIs,
then uses APIM gateway for actual MCP/A2A execution.

Architecture:
  APIC  →  discovers APIs  (metadata, kind, deployment URLs)
  APIM  →  routes calls    (MCP/A2A to backend container apps)
  LLM   →  orchestrates    (decides which tools to call)
  User  →  selects         (when multiple APIs match)

Use cases:
  1. Auto-match:  "What's the weather in London?"  → one MCP tool → auto-execute
  2. Multi-tool:  "Search laptops and check stock"  → multiple tools → chain calls
  3. Discovery:   "What APIs are available?"        → search_apic → list all
  4. Selection:   "Help with content"               → multiple APIs → user picks
  5. No match:    "What's 2+2?"                     → LLM general knowledge

Env vars:
  APIC_SUBSCRIPTION_ID    Azure subscription ID
  APIC_RESOURCE_GROUP     Resource group containing APIC
  APIC_SERVICE_NAME       API Center service name
  APIM_GATEWAY_URL        APIM gateway base URL (fallback)
  APIM_API_KEY            APIM subscription key
  AZURE_OPENAI_ENDPOINT   Azure OpenAI endpoint
  AZURE_OPENAI_DEPLOYMENT Model deployment name
"""

import argparse
import json
import os
import time
import uuid
from typing import Any

import requests
import uvicorn
from azure.identity import DefaultAzureCredential, get_bearer_token_provider
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from openai import AzureOpenAI
from pydantic import BaseModel

# ──────────────────────────────────────────────
#  MCP Client helpers  (Streamable HTTP + SSE)
# ──────────────────────────────────────────────

_mcp_sessions: dict[str, str] = {}  # url → Mcp-Session-Id


def _mcp_call(url: str, method: str, params: dict | None = None, api_key: str = "") -> dict | None:
    """Low-level MCP JSON-RPC call with SSE response handling."""
    headers = {
        "Content-Type": "application/json",
        "Accept": "text/event-stream, application/json",
    }
    if api_key:
        headers["Ocp-Apim-Subscription-Key"] = api_key
    sid = _mcp_sessions.get(url)
    if sid:
        headers["Mcp-Session-Id"] = sid

    body: dict[str, Any] = {"jsonrpc": "2.0", "id": str(uuid.uuid4()), "method": method}
    if params:
        body["params"] = params

    resp = requests.post(url, headers=headers, json=body, timeout=30)
    new_sid = resp.headers.get("Mcp-Session-Id")
    if new_sid:
        _mcp_sessions[url] = new_sid

    ct = resp.headers.get("content-type", "")
    if "text/event-stream" in ct:
        for line in resp.text.split("\n"):
            if line.startswith("data: "):
                try:
                    return json.loads(line[6:])
                except json.JSONDecodeError:
                    continue
        return None
    return resp.json()


def mcp_initialize(url: str, api_key: str = "") -> dict | None:
    _mcp_sessions.pop(url, None)
    return _mcp_call(url, "initialize", {
        "protocolVersion": "2025-03-26",
        "capabilities": {},
        "clientInfo": {"name": "orchestrator", "version": "1.0"},
    }, api_key)


def mcp_list_tools(url: str, api_key: str = "") -> list[dict]:
    resp = _mcp_call(url, "tools/list", {}, api_key)
    return resp.get("result", {}).get("tools", []) if resp else []


def mcp_call_tool(url: str, tool_name: str, arguments: dict, api_key: str = "") -> str:
    resp = _mcp_call(url, "tools/call", {"name": tool_name, "arguments": arguments}, api_key)
    if resp and "result" in resp:
        content = resp["result"].get("content", [])
        texts = [c.get("text", "") for c in content if c.get("type") == "text" or "text" in c]
        return "\n".join(texts) if texts else json.dumps(resp["result"])
    return json.dumps(resp or {"error": "No response"})


# ──────────────────────────────────────────────
#  APIC Discovery Client  (live phone-book)
# ──────────────────────────────────────────────

class ApicClient:
    """Queries Azure API Center REST API to discover registered APIs."""

    def __init__(self, subscription_id: str, resource_group: str,
                 service_name: str, credential):
        self.base = (
            f"https://management.azure.com/subscriptions/{subscription_id}"
            f"/resourceGroups/{resource_group}"
            f"/providers/Microsoft.ApiCenter/services/{service_name}"
            f"/workspaces/default"
        )
        self.credential = credential
        self.api_version = "2024-06-01-preview"

    def _headers(self):
        token = self.credential.get_token("https://management.azure.com/.default").token
        return {"Authorization": f"Bearer {token}"}

    def list_apis(self) -> list[dict]:
        """List all APIs from APIC."""
        resp = requests.get(
            f"{self.base}/apis?api-version={self.api_version}",
            headers=self._headers(), timeout=30,
        )
        resp.raise_for_status()
        return resp.json().get("value", [])

    def get_deployments(self, api_id: str) -> list[dict]:
        """Get deployments for an API — contains runtime URLs."""
        resp = requests.get(
            f"{self.base}/apis/{api_id}/deployments?api-version={self.api_version}",
            headers=self._headers(), timeout=30,
        )
        resp.raise_for_status()
        return resp.json().get("value", [])

    def discover(self, kind_filter: str | None = None) -> list[dict]:
        """Discover all APIs + deployment URLs.  Returns list of dicts."""
        result = []
        for api in self.list_apis():
            p = api.get("properties", {})
            kind = p.get("kind", "rest")
            if kind_filter and kind != kind_filter:
                continue
            api_id = api["name"]
            urls: list[str] = []
            try:
                for d in self.get_deployments(api_id):
                    urls.extend(
                        d.get("properties", {}).get("server", {}).get("runtimeUri", [])
                    )
            except Exception:
                pass
            result.append({
                "id": api_id,
                "title": p.get("title", api_id),
                "kind": kind,
                "summary": p.get("summary", ""),
                "description": p.get("description", ""),
                "urls": urls,
            })
        return result


# ──────────────────────────────────────────────
#  Discovery:  APIC → MCP tools → OpenAI defs
# ──────────────────────────────────────────────

class DiscoveredTool:
    """An MCP tool discovered from APIC, with its gateway endpoint."""
    def __init__(self, server_name: str, mcp_url: str, tool: dict):
        self.server_name = server_name
        self.mcp_url = mcp_url
        self.name = tool["name"]
        self.description = tool.get("description", "")
        self.input_schema = tool.get("inputSchema", {})

    @property
    def openai_function(self) -> dict:
        """Convert to OpenAI function-calling format."""
        # Build a clean JSON schema for parameters
        props = self.input_schema.get("properties", {})
        required = self.input_schema.get("required", list(props.keys()))
        return {
            "type": "function",
            "function": {
                "name": f"{self.server_name}__{self.name}",
                "description": f"[{self.server_name}] {self.description}",
                "parameters": {
                    "type": "object",
                    "properties": props,
                    "required": required,
                },
            },
        }


def discover_from_apic(apic_client: "ApicClient | None", api_key: str,
                       catalog_fallback: str = "") -> tuple[list[DiscoveredTool], list[dict]]:
    """Live-query APIC for registered APIs → init MCP tools → return tools + catalog.

    Returns:
        (tools, api_catalog)  where api_catalog is the raw APIC metadata for search.
    """
    tools: list[DiscoveredTool] = []
    api_catalog: list[dict] = []

    # ── Try APIC live discovery first ──
    if apic_client:
        print("[apic] Querying API Center for registered APIs...")
        try:
            apis = apic_client.discover()
            print(f"[apic] Found {len(apis)} API(s) in API Center")

            for api in apis:
                api_catalog.append(api)

                if api["kind"] == "mcp" and api["urls"]:
                    mcp_url = api["urls"][0]
                    server_name = api["id"].replace("-", "_")
                    print(f"[apic]   MCP: {api['title']}  →  {mcp_url}")
                    try:
                        init = mcp_initialize(mcp_url, api_key)
                        if not init or "result" not in init:
                            print(f"[apic]     ✗ init failed")
                            continue
                        info = init["result"].get("serverInfo", {})
                        print(f"[apic]     ✓ {info.get('name', '?')} v{info.get('version', '?')}")
                        for t in mcp_list_tools(mcp_url, api_key):
                            tools.append(DiscoveredTool(server_name, mcp_url, t))
                            print(f"[apic]     → tool: {t['name']}")
                    except Exception as e:
                        print(f"[apic]     ✗ error: {e}")

                elif api["kind"] in ("a2a",) and api["urls"]:
                    print(f"[apic]   A2A: {api['title']}  →  {api['urls'][0]}")

            print(f"[apic] Total: {len(tools)} MCP tools from {len(api_catalog)} APIs")
            return tools, api_catalog

        except Exception as e:
            print(f"[apic] ✗ APIC query failed: {e} — trying catalog fallback")

    # ── Fallback: static catalog.json ──
    if catalog_fallback and os.path.exists(catalog_fallback):
        print(f"[discovery] Falling back to {catalog_fallback}")
        with open(catalog_fallback) as f:
            catalog = json.load(f)
        for ep in catalog.get("mcpEndpoints", []):
            mcp_url = ep.get("url", "")
            server_name = ep["name"].replace(" ", "_").lower()
            api_catalog.append({
                "id": server_name, "title": ep["name"], "kind": "mcp",
                "summary": "", "description": "", "urls": [mcp_url],
            })
            try:
                init = mcp_initialize(mcp_url, api_key)
                if not init or "result" not in init:
                    continue
                for t in mcp_list_tools(mcp_url, api_key):
                    tools.append(DiscoveredTool(server_name, mcp_url, t))
            except Exception:
                pass
        for ep in catalog.get("a2aEndpoints", []):
            api_catalog.append({
                "id": ep["name"].replace(" ", "_").lower(),
                "title": ep["name"], "kind": "a2a",
                "summary": ep.get("skills", [{}])[0].get("description", ""),
                "description": "", "urls": [ep.get("url", "")],
            })

    print(f"[discovery] Total: {len(tools)} tools discovered")
    return tools, api_catalog


# ── Meta-tool: search_apic (the LLM can browse the phone book) ──

SEARCH_APIC_TOOL = {
    "type": "function",
    "function": {
        "name": "search_apic",
        "description": (
            "Search Azure API Center to discover available APIs and services. "
            "Use this when the user asks 'what can you do?', 'what APIs are available?', "
            "or when you need to find relevant APIs for an ambiguous request."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "description": "Optional keyword to filter APIs (e.g. 'weather', 'catalog'). "
                                   "Leave empty to list all registered APIs.",
                }
            },
        },
    },
}


def _handle_search_apic(query: str, catalog: list[dict]) -> tuple[str, list[dict]]:
    """Handle the search_apic meta-tool.  Returns (text_result, matching_apis)."""
    results = catalog
    if query:
        q = query.lower()
        results = [
            a for a in catalog
            if q in a["title"].lower()
            or q in a.get("summary", "").lower()
            or q in a.get("description", "").lower()
            or q in a["id"].lower()
            or q in a.get("kind", "").lower()
        ]
    if not results:
        return "No APIs found matching your query in Azure API Center.", []

    lines = [f"Found {len(results)} API(s) in Azure API Center:\n"]
    for api in results:
        kind_badge = api["kind"].upper()
        lines.append(f"• [{kind_badge}] {api['title']} (id: {api['id']})")
        if api.get("summary"):
            lines.append(f"  {api['summary']}")
        if api["urls"]:
            lines.append(f"  Endpoint: {api['urls'][0]}")
        lines.append("")
    return "\n".join(lines), results


# ──────────────────────────────────────────────
#  Orchestrator:  User → LLM → MCP → Response
# ──────────────────────────────────────────────

SYSTEM_PROMPT = """\
You are an intelligent assistant powered by Azure API Center (APIC) dynamic discovery.

You have access to MCP tools that were automatically discovered from APIC — the central \
"phone book" for all APIs in the organization.  You also have a special `search_apic` tool \
that lets you browse APIC to find what APIs are available.

Rules:
1. When the user's request clearly matches one of your tools, call it immediately.
2. When the user asks "what can you do?", "what APIs are available?", or similar → call `search_apic`.
3. When the request is ambiguous and could match multiple APIs, call `search_apic` first, \
   then present the matching options and ask the user which one to use.  Format each option \
   on a separate line starting with "→ " so the UI can render selection buttons.
4. If no tool is relevant, answer from your general knowledge but mention that no registered \
   API was used.
5. Always be concise and friendly.  Format tool results nicely.
"""


class Orchestrator:
    def __init__(self, openai_client: AzureOpenAI, deployment: str,
                 discovered_tools: list[DiscoveredTool], api_key: str,
                 api_catalog: list[dict] | None = None):
        self.client = openai_client
        self.deployment = deployment
        self.tools = {t.openai_function["function"]["name"]: t for t in discovered_tools}
        self.openai_tools = [t.openai_function for t in discovered_tools]
        # Always include search_apic meta-tool
        self.openai_tools.append(SEARCH_APIC_TOOL)
        self.api_key = api_key
        self.api_catalog = api_catalog or []
        self.conversation: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]

    def chat(self, user_message: str) -> dict:
        """Process a user message through the LLM → tool-call → response loop."""
        self.conversation.append({"role": "user", "content": user_message})

        trace: list[dict] = []
        options: list[dict] = []   # Selection options for the UI
        max_rounds = 5

        for _ in range(max_rounds):
            response = self.client.chat.completions.create(
                model=self.deployment,
                messages=self.conversation,
                tools=self.openai_tools if self.openai_tools else None,
                temperature=0.3,
            )
            choice = response.choices[0]

            # ── Tool calls ──
            if choice.finish_reason == "tool_calls" and choice.message.tool_calls:
                self.conversation.append(choice.message.model_dump())

                for tc in choice.message.tool_calls:
                    fn_name = tc.function.name
                    fn_args = json.loads(tc.function.arguments)

                    # Handle meta-tool: search_apic
                    if fn_name == "search_apic":
                        query = fn_args.get("query", "")
                        trace.append({
                            "step": "tool_call", "tool": "search_apic",
                            "server": "apic", "mcp_url": "Azure API Center",
                            "arguments": fn_args,
                        })
                        result_text, matching = _handle_search_apic(query, self.api_catalog)
                        trace.append({
                            "step": "tool_result", "tool": "search_apic",
                            "result": result_text,
                        })
                        # Build selection options for UI
                        options = [
                            {
                                "label": a["title"],
                                "description": a.get("summary", "") or a["kind"].upper(),
                                "kind": a["kind"],
                            }
                            for a in matching
                        ]
                        self.conversation.append({
                            "role": "tool", "tool_call_id": tc.id,
                            "content": result_text,
                        })
                        continue

                    # Handle real MCP tool calls
                    discovered = self.tools.get(fn_name)
                    if discovered:
                        trace.append({
                            "step": "tool_call",
                            "tool": discovered.name,
                            "server": discovered.server_name,
                            "mcp_url": discovered.mcp_url,
                            "arguments": fn_args,
                        })
                        mcp_initialize(discovered.mcp_url, self.api_key)
                        result_text = mcp_call_tool(
                            discovered.mcp_url, discovered.name, fn_args, self.api_key
                        )
                        trace.append({
                            "step": "tool_result",
                            "tool": discovered.name,
                            "result": result_text,
                        })
                        self.conversation.append({
                            "role": "tool", "tool_call_id": tc.id,
                            "content": result_text,
                        })
                    else:
                        self.conversation.append({
                            "role": "tool", "tool_call_id": tc.id,
                            "content": f"Error: tool '{fn_name}' not found",
                        })
                continue  # Go back to LLM with tool results

            # ── Final text response ──
            assistant_text = choice.message.content or ""
            self.conversation.append({"role": "assistant", "content": assistant_text})

            # Extract inline options from "→ " lines (LLM selection format)
            if not options:
                for line in assistant_text.split("\n"):
                    stripped = line.strip()
                    if stripped.startswith("→ "):
                        options.append({"label": stripped[2:].strip(), "description": ""})

            return {
                "response": assistant_text,
                "trace": trace,
                "tools_available": len(self.openai_tools),
                "options": options,
            }

        return {
            "response": "Reached maximum tool-call rounds.",
            "trace": trace,
            "tools_available": len(self.openai_tools),
            "options": [],
        }

    def reset(self):
        self.conversation = [{"role": "system", "content": SYSTEM_PROMPT}]


# ──────────────────────────────────────────────
#  FastAPI app
# ──────────────────────────────────────────────

app = FastAPI(title="Discovery Orchestrator")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

orchestrator: Orchestrator | None = None
_apic_client: ApicClient | None = None
_config: dict = {}


class ChatRequest(BaseModel):
    message: str


class ChatResponse(BaseModel):
    response: str
    trace: list[dict] = []
    tools_available: int = 0
    options: list[dict] = []   # Selection options for the UI


@app.get("/")
async def index():
    return FileResponse(os.path.join(os.path.dirname(__file__), "orchestrator.html"))


@app.get("/health")
async def health():
    tools_count = len(orchestrator.tools) if orchestrator else 0
    catalog_count = len(orchestrator.api_catalog) if orchestrator else 0
    return {
        "status": "ok",
        "tools": tools_count,
        "apis_in_catalog": catalog_count,
        "source": "apic" if _apic_client else "catalog.json",
    }


@app.post("/chat")
async def chat(req: ChatRequest):
    if not orchestrator:
        raise HTTPException(500, "Orchestrator not initialized")
    result = orchestrator.chat(req.message)
    return result


@app.post("/reset")
async def reset():
    if orchestrator:
        orchestrator.reset()
    return {"status": "conversation reset"}


@app.get("/tools")
async def list_tools():
    if not orchestrator:
        return {"tools": []}
    return {
        "tools": [
            {
                "name": t.name,
                "server": t.server_name,
                "description": t.description,
                "parameters": t.input_schema.get("properties", {}),
            }
            for t in orchestrator.tools.values()
        ]
    }


@app.get("/discover")
async def discover_apis(query: str = ""):
    """Search APIC catalog — same as the search_apic meta-tool."""
    if not orchestrator:
        return {"apis": [], "count": 0}
    _, matching = _handle_search_apic(query, orchestrator.api_catalog)
    return {"apis": matching, "count": len(matching)}


@app.post("/refresh")
async def refresh():
    """Re-query APIC and refresh the tool catalog."""
    global orchestrator
    if not orchestrator or not _apic_client:
        raise HTTPException(400, "APIC client not configured")
    api_key = orchestrator.api_key
    tools, catalog = discover_from_apic(_apic_client, api_key)
    # Rebuild tool index, keep existing conversation
    orchestrator.tools = {t.openai_function["function"]["name"]: t for t in tools}
    orchestrator.openai_tools = [t.openai_function for t in tools] + [SEARCH_APIC_TOOL]
    orchestrator.api_catalog = catalog
    return {"status": "refreshed", "tools": len(tools), "apis": len(catalog)}


# ──────────────────────────────────────────────
#  Main
# ──────────────────────────────────────────────

def main():
    global orchestrator, _config, _apic_client

    parser = argparse.ArgumentParser(description="Discovery Orchestrator v2 — APIC-first")
    parser.add_argument("--gateway", default=os.environ.get("APIM_GATEWAY_URL", ""), help="APIM Gateway URL (fallback)")
    parser.add_argument("--api-key", default=os.environ.get("APIM_API_KEY", ""), help="APIM subscription key")
    parser.add_argument("--openai-endpoint", default=os.environ.get("AZURE_OPENAI_ENDPOINT", ""), help="Azure OpenAI endpoint URL")
    parser.add_argument("--openai-key", default=os.environ.get("AZURE_OPENAI_KEY", ""), help="Azure OpenAI API key (omit for Entra ID)")
    parser.add_argument("--deployment", default=os.environ.get("AZURE_OPENAI_DEPLOYMENT", "gpt-4o"), help="Azure OpenAI deployment name")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8080")), help="Server port")
    parser.add_argument("--catalog", default=os.environ.get("CATALOG_PATH", "catalog.json"), help="Fallback catalog.json path")
    # APIC settings
    parser.add_argument("--apic-subscription", default=os.environ.get("APIC_SUBSCRIPTION_ID", ""), help="Azure subscription ID for APIC")
    parser.add_argument("--apic-rg", default=os.environ.get("APIC_RESOURCE_GROUP", ""), help="Resource group for APIC")
    parser.add_argument("--apic-name", default=os.environ.get("APIC_SERVICE_NAME", ""), help="API Center service name")
    args = parser.parse_args()

    if not args.openai_endpoint:
        parser.error("--openai-endpoint or AZURE_OPENAI_ENDPOINT is required")

    _config = vars(args)

    # 1. Create credential (used for APIC + OpenAI)
    credential = DefaultAzureCredential()

    # 2. Create APIC client (if configured)
    _apic_client = None
    if args.apic_subscription and args.apic_rg and args.apic_name:
        _apic_client = ApicClient(args.apic_subscription, args.apic_rg, args.apic_name, credential)
        print(f"[apic] API Center: {args.apic_name} in {args.apic_rg}")
    else:
        print("[apic] APIC not configured — using catalog.json fallback")

    # 3. Discover MCP tools
    print("=" * 60)
    print("  Discovery Orchestrator v2 — APIC-first")
    print("=" * 60)
    discovered, api_catalog = discover_from_apic(_apic_client, args.api_key, args.catalog)

    # 4. Create OpenAI client
    if args.openai_key:
        print("[auth] Using API key for Azure OpenAI")
        client = AzureOpenAI(
            azure_endpoint=args.openai_endpoint,
            api_key=args.openai_key,
            api_version="2025-01-01-preview",
        )
    else:
        print("[auth] Using Entra ID (DefaultAzureCredential) for Azure OpenAI")
        token_provider = get_bearer_token_provider(
            credential, "https://cognitiveservices.azure.com/.default"
        )
        client = AzureOpenAI(
            azure_endpoint=args.openai_endpoint,
            azure_ad_token_provider=token_provider,
            api_version="2025-01-01-preview",
        )

    # 5. Create orchestrator
    orchestrator = Orchestrator(client, args.deployment, discovered, args.api_key, api_catalog)

    print(f"\n{'=' * 60}")
    print(f"  Ready — {len(discovered)} tools from {len(api_catalog)} APIs")
    print(f"  Source: {'APIC (' + args.apic_name + ')' if _apic_client else 'catalog.json'}")
    print(f"  Chat UI: http://localhost:{args.port}")
    print(f"{'=' * 60}\n")

    uvicorn.run(app, host="0.0.0.0", port=args.port, log_level="info")


if __name__ == "__main__":
    main()
