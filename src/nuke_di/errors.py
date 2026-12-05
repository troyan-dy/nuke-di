class InvalidSignatureError(TypeError):
    __slots__ = ("__weakref__",)


class CircularDependencyError(InvalidSignatureError):
    __slots__ = ()


class ConnectError(Exception):
    __slots__ = ("__weakref__",)


class ConnectTimeoutError(ConnectError):
    __slots__ = ()


class InitializeDependencyError(Exception):
    __slots__ = ("__weakref__",)
