from collections import Counter
from collections.abc import Iterable

from mypy.errorcodes import ErrorCode
from mypy.messages import format_type_bare
from mypy.nodes import TypeInfo
from mypy.options import Options
from mypy.plugin import Plugin
from mypy.types import Instance, Type, TypeAliasType, get_proper_type

CLIENT = "nuke_di.types.Client"
CONTAINER = "nuke_di.core.Dependencies"
ENTRYPOINT = "nuke_di._entrypoint.entrypoint"
METADATA = "nuke_di"
INDIRECT_DEPS_HOOK = hasattr(Plugin, "get_additional_indirect_deps")

NUKE_DI = ErrorCode("nuke-di", "The container cannot build the clients of a call", "nuke-di")


def class_name(type_info: TypeInfo) -> str:
    qualname = type_info.fullname.removeprefix(f"{type_info.module_name}.")
    parts = (part.partition("@")[0] for part in qualname.split("."))
    return ".".join(parts)


def display_names(classes: Iterable[TypeInfo]) -> dict[TypeInfo, str]:
    names = {type_info: class_name(type_info) for type_info in classes}
    counts = Counter(names.values())
    return {type_info: _display_name(type_info, counts) for type_info in names}


def _display_name(type_info: TypeInfo, counts: Counter[str]) -> str:
    name = class_name(type_info)
    return f"{type_info.module_name}.{name}" if counts[name] > 1 else name


def type_statement(hint: Type) -> str | None:
    if isinstance(hint, TypeAliasType) and hint.alias is not None and hint.alias.python_3_12_type_alias:
        return hint.alias.name
    return None


def type_name(hint: Type, options: Options) -> str:
    alias = type_statement(hint)
    if alias is not None:
        return alias
    proper = get_proper_type(hint)
    if isinstance(proper, Instance) and proper.type.is_newtype:
        module = proper.type.module_name
        return f"{module}.{class_name(proper.type)}"
    if isinstance(proper, Instance) and not proper.args:
        return class_name(proper.type)
    return format_type_bare(hint, options)
