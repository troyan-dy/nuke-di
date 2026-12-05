from fastmcp import FastMCP
from fastmcp.dependencies import Depends
from nuke_di.fastmcp import setup

from mcp_server.clients import Catalog, Database

mcp = FastMCP("bookshop")
setup(mcp)


async def bestseller(db: Database) -> str:
    return (await db.titles("fantasy"))[0]


_BESTSELLER = Depends(bestseller)


@mcp.tool(description="How many books of a genre the shop has.")
async def count_books(genre: str, catalog: Catalog) -> int:
    return await catalog.count(genre)


@mcp.tool(description="The book to start with.")
async def recommend(title: str = _BESTSELLER) -> str:
    return f"Start with {title}."


@mcp.resource("books://genres")
async def genres(catalog: Catalog) -> list[str]:
    return await catalog.genres()


@mcp.prompt
async def review(genre: str, catalog: Catalog) -> str:
    count = await catalog.count(genre)
    return f"Write a short review of our {count} {genre} books."


if __name__ == "__main__":
    mcp.run(show_banner=False)
