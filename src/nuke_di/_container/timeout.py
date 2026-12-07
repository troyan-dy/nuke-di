import sys
import sysconfig
import traceback
from pathlib import Path
from types import TracebackType

_PACKAGE_ROOT = Path(__file__).resolve().parents[1]
_PATHS = sysconfig.get_paths()
_BASE_PATHS = sysconfig.get_paths(vars={"base": sys.base_prefix, "platbase": sys.base_exec_prefix})
_STDLIB = Path(_PATHS["stdlib"]).resolve()
_PLATSTDLIB = Path(_PATHS["platstdlib"]).resolve()
_PURELIB = Path(_PATHS["purelib"]).resolve()
_PLATLIB = Path(_PATHS["platlib"]).resolve()
_BASE_PURELIB = Path(_BASE_PATHS["purelib"]).resolve()
_BASE_PLATLIB = Path(_BASE_PATHS["platlib"]).resolve()
_STDLIB_ROOTS = (_STDLIB, _PLATSTDLIB)
_SITE_ROOTS = (_PURELIB, _PLATLIB, _BASE_PURELIB, _BASE_PLATLIB)


def _is_user_frame(filename: str) -> bool:
    if not filename or filename.startswith("<frozen "):
        return False
    try:
        resolved = Path(filename).resolve()
    except (OSError, RuntimeError, ValueError):
        return False
    if resolved.is_relative_to(_PACKAGE_ROOT):
        return False
    if any(resolved.is_relative_to(root) for root in _SITE_ROOTS):
        return True
    return not any(resolved.is_relative_to(root) for root in _STDLIB_ROOTS)


def deepest_user_frame(tb: TracebackType | None) -> traceback.FrameSummary | None:
    if tb is None:
        return None
    frames = [frame for frame in traceback.extract_tb(tb) if _is_user_frame(frame.filename)]
    return frames[-1] if frames else None
