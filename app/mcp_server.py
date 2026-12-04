"""The governed tool registry, served over the Model Context Protocol.

Same declarations, same functions, same policy and ledger as the in-process graph:
an external agent runtime (LangGraph on another host, Claude Code, an ADK agent)
sees the tools through MCP and goes through the same gate. Run it with:

    python -m app.mcp_server            # stdio, for a local client
    MCP_TRANSPORT=streamable-http python -m app.mcp_server   # HTTP on 127.0.0.1:8000/mcp

Approval is modelled by a `case_id` plus an `approved` flag that only a human-facing
client may set: in production that flag comes from the orchestration layer's gate,
never from the model.
"""
from __future__ import annotations

import os
from typing import Any

from mcp.server.mcpserver import MCPServer

from . import registry

server = MCPServer("axis-governed-registry",
                   instructions="Tools of the actuarial platform, under policy. Compute, write and "
                                "publish effects need a human approval recorded on the case.")


def _bind(name: str) -> None:
    spec = registry.TOOLS[name]

    def tool(case_id: str, args: dict[str, Any] | None = None, approved: bool = False) -> Any:
        return registry.call(case_id, name, args or {}, role="agent", approved=approved)

    tool.__name__ = name.replace(".", "_")
    tool.__doc__ = f"{spec.description} Effect: {spec.effect}. Version {spec.version}. Owner: {spec.owner}."
    server.tool(name=name, description=tool.__doc__)(tool)


for _name in registry.TOOLS:
    _bind(_name)


@server.resource("registry://manifest")
def manifest() -> str:
    import json
    return json.dumps(registry.manifest(), indent=1)


if __name__ == "__main__":
    server.run(transport=os.environ.get("MCP_TRANSPORT", "stdio"))
