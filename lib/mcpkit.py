"""The MCP bits every Clipper connector shares. Expected failures reach Claude as plain messages."""
import functools, logging
try:  # mcp 2.x
    from mcp.server.mcpserver import MCPServer
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as MCPServer
    from mcp.server.fastmcp.exceptions import ToolError
import core

logging.disable(logging.CRITICAL)  # libraries must never print addresses that hold a key


def tool(server):
    def wrap(fn):
        @functools.wraps(fn)
        def run(*a, **k):
            try:
                return fn(*a, **k)
            except core.Problem as e:
                raise ToolError(str(e))
        return server.tool()(run)
    return wrap
