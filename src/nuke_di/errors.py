class InvalidSignatureError(TypeError):
    __slots__ = ()


class CircularDependencyError(InvalidSignatureError):
    __slots__ = ()


class ConnectError(Exception):
    __slots__ = ()


class ConnectTimeoutError(ConnectError):
    __slots__ = ()


class InitializeDependencyError(Exception):
    __slots__ = ()
