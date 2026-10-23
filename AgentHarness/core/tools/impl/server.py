"""python -m AgentHarness.core.tools.impl.server"""
from mcp.server.fastmcp import FastMCP

from AgentHarness.core.tools.impl.commerce import register_commerce


def main():
    import logging
    logging.getLogger("mcp").setLevel(logging.WARNING)
    server = FastMCP("mcp-commerce")
    register_commerce(server)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
