from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel


class Order(BaseModel):
    id: int
    product: str
    quantity: int


@dataclass(frozen=True)
class OutboxRow:
    id: int
    topic: str
    payload: dict[str, Any]
