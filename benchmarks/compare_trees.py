import sys
from collections.abc import Iterator, Mapping
from types import MappingProxyType
from typing import Final, NamedTuple

from libraries.compared import LIBRARIES
from suite.infrastructure import Sleeper
from suite.shapes import SHAPES
from suite.trees import Tree, client

from nuke_di import Client

PRODUCT_PAGE: Final = "product page: 21 clients, connect() of 10\u2013300 ms"
_CONNECT_SECONDS: Final = "connect_seconds"
_DISCONNECT_SECONDS: Final = "disconnect_seconds"


class Node(NamedTuple):
    connect: float
    disconnect: float
    dependencies: tuple[str, ...] = ()


_PRODUCT_PAGE_ROWS: Final = (
    ("CatalogClient", 0.25, 0.01, ()),
    ("PricesClient", 0.2, 0.01, ()),
    ("StockClient", 0.2, 0.01, ()),
    ("ReviewsClient", 0.15, 0.01, ()),
    ("ProductCard", 0.05, 0.005, ("CatalogClient", "PricesClient", "StockClient", "ReviewsClient")),
    ("PaymentsClient", 0.3, 0.01, ()),
    ("DeliveryClient", 0.2, 0.01, ()),
    ("LoyaltyClient", 0.15, 0.01, ()),
    ("PromotionsClient", 0.2, 0.01, ()),
    ("Checkout", 0.02, 0.3, ("PaymentsClient", "DeliveryClient", "LoyaltyClient", "PromotionsClient")),
    ("UsersClient", 0.2, 0.01, ()),
    ("RecommendationsClient", 0.25, 0.01, ()),
    ("FavoritesClient", 0.15, 0.01, ()),
    ("EventsProducer", 0.3, 0.3, ()),
    ("Personalization", 0.02, 0.005, ("UsersClient", "RecommendationsClient", "FavoritesClient", "EventsProducer")),
    ("Elasticsearch", 0.25, 0.01, ()),
    ("Redis", 0.1, 0.01, ()),
    ("SynonymsClient", 0.15, 0.01, ()),
    ("CategoriesClient", 0.2, 0.01, ()),
    ("Search", 0.02, 0.005, ("Elasticsearch", "Redis", "SynonymsClient", "CategoriesClient")),
    ("ProductPageApi", 0.01, 0.05, ("ProductCard", "Checkout", "Personalization", "Search")),
)
PRODUCT_PAGE_TREE: Final[Mapping[str, Node]] = MappingProxyType(
    {name: Node(connect, disconnect, dependencies) for name, connect, disconnect, dependencies in _PRODUCT_PAGE_ROWS}
)


def product_page() -> type[Client]:
    made: dict[str, type[Client]] = {}
    for name, node in PRODUCT_PAGE_TREE.items():
        dependencies = [made[dependency] for dependency in node.dependencies]
        client_class = client(name, dependencies, base=Sleeper)
        setattr(client_class, _CONNECT_SECONDS, node.connect)
        setattr(client_class, _DISCONNECT_SECONDS, node.disconnect)
        made[name] = client_class
    return made["ProductPageApi"]


def allow_recursion(size: int) -> None:
    sys.setrecursionlimit(max(sys.getrecursionlimit(), 4 * size + 1000))


def trees(sizes: list[int]) -> Iterator[tuple[str, int, Tree]]:
    for shape, build in SHAPES.items():
        for size in sizes:
            tree = build(size)
            for library in LIBRARIES:
                library.prepare(tree)
            yield shape, size, tree
