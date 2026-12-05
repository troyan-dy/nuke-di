from mcp.server.mcpserver import MCPServer
from nuke_di.mcp import setup

from mcp_server.clients import Catalog, Database

server = MCPServer("bookshop")
setup(server)


@server.tool(description="How many books of a genre the shop has.")
async def count_books(genre: str, catalog: Catalog) -> int:
    return await catalog.count(genre)


@server.tool(description="The titles of a genre.")
async def list_books(genre: str, db: Database) -> list[str]:
    return await db.titles(genre)


if __name__ == "__main__":
    server.run()
