import inspect
import logging
import sys
from dataclasses import dataclass
from functools import wraps
from importlib import util as importlib_util
from pathlib import Path
from typing import Annotated, Any, Final, Generic, NewType, TypeVar, cast

import pytest

from nuke_di import Client, Dependencies, InvalidSignatureError

ENTRY: Final = "__nuke_di_arguments__"
_SIGNATURE_ATTR: Final = "__signature__"
_INIT_ATTR: Final = "__init__"


class Database(Client): ...


class Cache(Client): ...


class Repository(Client):
    def __init__(self, db: Database) -> None:
        self.db = db


class Inherits(Repository): ...


class Redefines(Repository):
    def __init__(self, cache: Cache) -> None:
        self.cache = cache


class KeywordOnly(Client):
    def __init__(self, *, db: Database, retries: int = 3, cache: Cache) -> None:
        self.db = db
        self.retries = retries
        self.cache = cache


class SelfInArgs(Client):
    db: Database

    def __init__(*args: Any, db: Database) -> None:
        args[0].db = db


class PositionalOnlyDefault(Client):
    def __init__(self, label: str = "main", /, *, db: Database) -> None:
        self.label = label
        self.db = db


def passthrough(init: Any) -> Any:
    @wraps(init)
    def wrapper(self: Any, *args: Any, **kwargs: Any) -> None:
        init(self, *args, **kwargs)

    return wrapper


class Decorated(Client):
    @passthrough
    def __init__(self, db: Database, retries: int = 3) -> None:
        self.db = db
        self.retries = retries


class DeclaredSignature(Client):
    def __init__(self, **kwargs: Any) -> None:
        self.db = kwargs["db"]


DeclaredSignature.__init__.__annotations__ = {"db": Database, "return": None}
setattr(
    DeclaredSignature.__init__,
    _SIGNATURE_ATTR,
    inspect.Signature(
        [
            inspect.Parameter("self", inspect.Parameter.POSITIONAL_OR_KEYWORD),
            inspect.Parameter("db", inspect.Parameter.KEYWORD_ONLY),
        ]
    ),
)


class ClassSignature(Client):
    __signature__ = inspect.Signature([inspect.Parameter("other", inspect.Parameter.KEYWORD_ONLY)])

    def __init__(self, db: Database) -> None:
        self.db = db


@dataclass(kw_only=True)
class DataclassClient(Client):
    db: Database
    retries: int = 3


def test_arguments_are_read_once_per_class() -> None:
    first = Dependencies().resolve(Repository)
    entry = Repository.__dict__[ENTRY]

    second = Dependencies().resolve(Repository)

    assert Repository.__dict__[ENTRY] is entry
    assert entry == (Repository.__init__, {"db": Database})
    assert isinstance(first.db, Database)
    assert isinstance(second.db, Database)
    assert first is not second


def test_inherited_init_shares_the_entry_of_the_base_class() -> None:
    Dependencies().resolve(Repository)
    client = Dependencies().resolve(Inherits)

    assert isinstance(client.db, Database)
    assert ENTRY not in Inherits.__dict__
    assert getattr(Inherits, ENTRY) is Repository.__dict__[ENTRY]


def test_class_that_forbids_attributes_is_read_every_time() -> None:
    class Frozen(type):
        def __setattr__(cls, name: str, attribute: object) -> None:
            raise AttributeError(f"{cls.__name__} is read-only")

    class Sealed(Client, metaclass=Frozen):
        def __init__(self, db: Database) -> None:
            self.db = db

    for _ in range(2):
        assert isinstance(Dependencies().resolve(Sealed).db, Database)
    assert ENTRY not in Sealed.__dict__


def test_redefined_init_gets_its_own_entry() -> None:
    Dependencies().resolve(Repository)
    client = Dependencies().resolve(Redefines)

    assert isinstance(client.cache, Cache)
    assert Redefines.__dict__[ENTRY] == (Redefines.__init__, {"cache": Cache})
    assert Repository.__dict__[ENTRY] == (Repository.__init__, {"db": Database})


def test_replaced_init_is_read_again() -> None:
    class Patched(Client):
        def __init__(self, db: Database) -> None:
            self.db = db

    assert isinstance(Dependencies().resolve(Patched).db, Database)

    def init(self: Any, cache: Cache) -> None:
        self.cache = cache

    setattr(Patched, _INIT_ATTR, init)
    client = Dependencies().resolve(Patched)

    assert isinstance(client.__dict__["cache"], Cache)
    assert Patched.__dict__[ENTRY] == (init, {"cache": Cache})


def test_failed_type_hints_are_not_cached() -> None:
    class Uses(Client):
        def __init__(self, local: Any) -> None:
            self.local = local

    Uses.__init__.__annotations__["local"] = "Local"

    for _ in range(2):
        with pytest.raises(InvalidSignatureError, match=r"^Cannot evaluate the type hints of \"Uses.__init__\""):
            cast(Any, Dependencies()).resolve(Uses)

    assert ENTRY not in Uses.__dict__


def test_failed_signature_is_not_cached() -> None:
    class NoHint(Client):
        def __init__(self, db: object) -> None:
            self.db = db

    NoHint.__init__.__annotations__ = {"return": None}

    for _ in range(2):
        with pytest.raises(InvalidSignatureError, match=r"has no type hint"):
            cast(Any, Dependencies()).resolve(NoHint)

    assert ENTRY not in NoHint.__dict__


def test_class_without_init_takes_no_arguments() -> None:
    assert isinstance(Dependencies().resolve(Database), Database)
    assert ENTRY not in Database.__dict__


def test_keyword_only_arguments() -> None:
    client = Dependencies().resolve(KeywordOnly)

    arguments = (type(client.db), client.retries, type(client.cache))

    assert arguments == (Database, 3, Cache)


def test_self_through_args() -> None:
    assert isinstance(Dependencies().resolve(SelfInArgs).db, Database)


def test_positional_only_default_is_left_alone() -> None:
    client = Dependencies().resolve(PositionalOnlyDefault)

    assert (client.label, type(client.db)) == ("main", Database)


def test_decorated_init_is_read_through_wrapped() -> None:
    client = Dependencies().resolve(Decorated)

    assert (type(client.db), client.retries) == (Database, 3)


def test_declared_signature_of_init_is_honoured() -> None:
    assert isinstance(Dependencies().resolve(DeclaredSignature).db, Database)


def test_signature_of_the_class_is_ignored() -> None:
    assert isinstance(Dependencies().resolve(ClassSignature).db, Database)


def test_keyword_only_dataclass() -> None:
    client = Dependencies().resolve(DataclassClient)

    assert (type(client.db), client.retries) == (Database, 3)


def test_future_annotations(tmp_path: Path) -> None:
    module_path = tmp_path / "future_annotations_case.py"
    module_path.write_text(
        "from __future__ import annotations\n"
        "class Service(Client):\n"
        "    def __init__(self, db: Database, retries: int = 3) -> None:\n"
        "        self.db, self.retries = db, retries\n",
        encoding="utf-8",
    )
    spec = importlib_util.spec_from_file_location("future_annotations_case", module_path)
    assert spec is not None and spec.loader is not None
    module = importlib_util.module_from_spec(spec)
    module.__dict__.update(Client=Client, Database=Database)
    spec.loader.exec_module(module)
    service = module.Service

    client = Dependencies().resolve(service)

    assert (type(client.db), client.retries) == (Database, 3)
    assert service.__dict__[ENTRY] == (service.__init__, {"db": Database})


def test_resolve_logs_only_when_debug_is_enabled(caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger="nuke_di"):
        Dependencies().resolve(Repository)
    assert caplog.records == []

    with caplog.at_level(logging.DEBUG, logger="nuke_di"):
        Dependencies().resolve(Repository)
    assert [record.getMessage() for record in caplog.records] == [
        'Resolving dependency "Repository"',
        'Resolving dependency "Database"',
    ]
    assert caplog.records[0].__dict__["client"] == "Repository"


ItemT = TypeVar("ItemT")
UserDb = NewType("UserDb", Database)


class GenericRepo(Client, Generic[ItemT]):
    def __init__(self, db: Database) -> None:
        self.db = db


class StringRepo(GenericRepo[str]): ...


async def test_annotated_and_concrete_generic_subclass_are_resolved() -> None:
    class AnnotatedService(Client):
        def __init__(self, db: Annotated[Database, "meta"], repo: StringRepo) -> None:
            self.db = db
            self.repo = repo

    def handler(db: Annotated[Database, "meta"], repo: StringRepo) -> tuple[Database, StringRepo]:
        return db, repo

    deps = Dependencies()
    service = deps.resolve(AnnotatedService)
    assert isinstance(service.db, Database) and isinstance(service.repo, StringRepo)
    assert service.repo.db is service.db and AnnotatedService in deps.clients

    deps = Dependencies()
    bound = deps.inject(handler)
    assert Database in deps.clients and StringRepo in deps.clients
    async with deps:
        db, repo = bound()
    assert isinstance(db, Database) and isinstance(repo, StringRepo) and repo.db is db


def test_newtype_parameterized_generic_and_union_shapes() -> None:
    class TakesNewType(Client):
        def __init__(self, db: UserDb) -> None:
            self.db = db

    class TakesGeneric(Client):
        def __init__(self, repo: GenericRepo[str]) -> None:
            self.repo = repo

    class TakesUnion(Client):
        def __init__(self, dep: Database | Cache) -> None:
            self.dep = dep

    class TakesOptional(Client):
        def __init__(self, dep: Database | None) -> None:
            self.dep = dep

    for bad_client, match in (
        (TakesNewType, "which is not a client"),
        (TakesGeneric, "which is not a client"),
        (TakesUnion, "which is not a client"),
        (TakesOptional, "a client cannot be optional"),
    ):
        with pytest.raises(InvalidSignatureError, match=match):
            Dependencies().resolve(bad_client)

    def caller_owned(db: UserDb, repo: GenericRepo[str], dep: Database | Cache) -> Any:
        return db, repo, dep

    bound = Dependencies().inject(caller_owned)
    assert bound("a", "b", "c") == ("a", "b", "c")


@pytest.mark.skipif(sys.version_info < (3, 12), reason="PEP 695 type statement requires Python 3.12+")
def test_pep695_type_alias_is_rejected_for_client_and_left_to_caller(tmp_path: Path) -> None:
    module_path = tmp_path / "pep695_case.py"
    module_path.write_text(
        "from nuke_di import Client\n"
        "type DbAlias = Database\n"
        "class UsesAlias(Client):\n"
        "    def __init__(self, db: DbAlias) -> None:\n"
        "        self.db = db\n"
        "def handler(db: DbAlias) -> object:\n"
        "    return db\n",
        encoding="utf-8",
    )
    spec = importlib_util.spec_from_file_location("pep695_case", module_path)
    assert spec is not None and spec.loader is not None
    module = importlib_util.module_from_spec(spec)
    module.__dict__.update(Database=Database)
    spec.loader.exec_module(module)

    with pytest.raises(InvalidSignatureError, match="which is not a client"):
        Dependencies().resolve(module.UsesAlias)
    assert Dependencies().inject(module.handler)("caller-value") == "caller-value"
