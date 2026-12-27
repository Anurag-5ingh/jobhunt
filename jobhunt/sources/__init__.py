"""Every module in this package that defines a @register'd Source is auto-loaded.

To add a new ATS: create sources/<name>.py with a Source subclass. Nothing else to wire up.
"""
import importlib
import pkgutil

from .base import REGISTRY, Source, register  # noqa: F401

for _m in pkgutil.iter_modules(__path__):
    if _m.name != "base":
        importlib.import_module(f"{__name__}.{_m.name}")
