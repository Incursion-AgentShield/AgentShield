"""Exposes the inert tools over MCP. Put the gateway in front of this to act as an MCP proxy."""
from fastmcp import FastMCP

from app.tools import mock_tools as t

mcp = FastMCP("agentshield-mock-tools")
for fn in (t.read_file, t.read_email, t.send_email, t.post_webhook):
    mcp.tool(fn)

if __name__ == "__main__":
    mcp.run()
