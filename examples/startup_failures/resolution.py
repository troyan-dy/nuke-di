from nuke_di import Client, Dependencies, InvalidSignatureError

from startup_failures.clients import Postgres


class Cache(Client):
    def __init__(self, url: str) -> None:
        self.url = url


class Audit(Client):
    def __init__(self, pg: object) -> None:
        self.pg = pg


Audit.__init__.__annotations__ = {"return": None}


class Orders(Client):
    def __init__(self, pg: Postgres, payments: "Payments") -> None:
        self.pg = pg
        self.payments = payments


class Payments(Client):
    def __init__(self, orders: Orders) -> None:
        self.orders = orders


class Checkout(Client):
    def __init__(self, pg: Postgres, cache: Cache) -> None:
        self.pg = pg
        self.cache = cache


def main() -> None:
    for root in (Checkout, Audit, Orders):
        deps = Dependencies()
        try:
            deps.resolve(root)
        except InvalidSignatureError as exc:
            print(f"{type(exc).__name__}: {exc}")


if __name__ == "__main__":
    main()
