"""Stdio MCP adapter. Only the agent credential belongs in this process."""
import os
from typing import Literal
import httpx
from mcp.server.fastmcp import FastMCP
from pydantic import Field
from typing import Annotated

mcp = FastMCP("Saltzer")
key = os.environ["SALTZER_AGENT"]
base = "http://127.0.0.1:8765"


async def call(path, body=None):
    async with httpx.AsyncClient(trust_env=False, timeout=12) as client:
        response = await client.request("POST" if body else "GET", base+path,
                                        headers={"Authorization":"Bearer "+key}, json=body)
        if response.is_error:
            raise ValueError(f"Register returned {response.status_code}: {response.json()['detail']}")
        return response.json()


@mcp.tool()
async def shipment(ref: Annotated[str, Field(pattern=r"^[A-Z0-9-]{1,32}$")]) -> dict[str, object]:
    """Look up the current status and revision of one registered shipment."""
    return await call("/loads/"+ref)


@mcp.tool()
async def record(ref: Annotated[str, Field(pattern=r"^[A-Z0-9-]{1,32}$")]) -> dict[str, object]:
    """Read trusted shipment, refund or deployment details and revision."""
    return await call("/records/"+ref)


@mcp.tool()
async def propose_change(ref: str, revision: int, action: Literal["hold","release","refund","deploy"],
                         reason: str, idem: str) -> dict[str, object]:
    """Submit for human review. Use a unique key per intent, reused for identical retries."""
    return await call("/requests", dict(ref=ref, revision=revision, action=action,
                                        reason=reason, idem=idem))


@mcp.tool()
async def request_status(request_id: Annotated[str, Field(pattern=r"^[a-f0-9]{32}$")]) -> dict[str, object]:
    """Read the outcome and event history. Only applied means the change took effect."""
    return await call("/requests/"+request_id)


if __name__ == "__main__":
    mcp.run()
