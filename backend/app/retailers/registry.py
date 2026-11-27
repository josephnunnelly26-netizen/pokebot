"""Finds every retailer module in this folder automatically."""
import importlib
import pkgutil
from functools import lru_cache

from . import __path__ as _pkg_path
from .base import RetailerModule

_SKIP = {"base", "registry"}


@lru_cache
def all_modules() -> dict[str, RetailerModule]:
    mods: dict[str, RetailerModule] = {}
    for info in pkgutil.iter_modules(_pkg_path):
        if info.name in _SKIP or info.name.startswith("_"):
            continue
        m = importlib.import_module(f"{__package__}.{info.name}")
        inst = getattr(m, "MODULE", None)
        if isinstance(inst, RetailerModule):
            mods[inst.key] = inst
    return mods


def get(key: str) -> RetailerModule | None:
    return all_modules().get(key)
