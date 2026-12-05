import os
from dataclasses import dataclass, field

CONNECT_TIMEOUT_ENV = "CONNECT_TIMEOUT_SECONDS"
DEFAULT_CONNECT_TIMEOUT = 30.0

DISCONNECT_TIMEOUT_ENV = "DISCONNECT_TIMEOUT_SECONDS"
DEFAULT_DISCONNECT_TIMEOUT = 10.0

DISCONNECT_DEADLINE_ENV = "DISCONNECT_DEADLINE_SECONDS"
DEFAULT_DISCONNECT_DEADLINE = 20.0


def _connect_timeout_from_env() -> float:
    return float(os.environ.get(CONNECT_TIMEOUT_ENV, DEFAULT_CONNECT_TIMEOUT))


def _disconnect_timeout_from_env() -> float:
    return float(os.environ.get(DISCONNECT_TIMEOUT_ENV, DEFAULT_DISCONNECT_TIMEOUT))


def _disconnect_deadline_from_env() -> float:
    return float(os.environ.get(DISCONNECT_DEADLINE_ENV, DEFAULT_DISCONNECT_DEADLINE))


def _require_non_negative(name: str, seconds: float) -> None:
    """Reject negative values and NaN (`not seconds >= 0` avoids converting large ints to float)."""
    if not seconds >= 0:
        raise ValueError(f"{name} must be >= 0, got {seconds}")


@dataclass
class DependenciesSettings:
    """
    Timeouts and disconnect deadline (in seconds) for a `Dependencies` lifecycle.
    """

    connect_timeout: float = field(default_factory=_connect_timeout_from_env)
    disconnect_timeout: float = field(default_factory=_disconnect_timeout_from_env)
    disconnect_deadline: float = field(default_factory=_disconnect_deadline_from_env)

    def __post_init__(self) -> None:
        _require_non_negative("connect_timeout", self.connect_timeout)
        _require_non_negative("disconnect_timeout", self.disconnect_timeout)
        _require_non_negative("disconnect_deadline", self.disconnect_deadline)
