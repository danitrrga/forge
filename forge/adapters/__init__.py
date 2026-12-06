"""The one registry of harnesses: every module of this folder but base.py is an adapter (base.py says what it must name). Every place
of the core that names a harness reads it: lib.INTEGRATIONS, the sync loop, forge doctor's checks, init's preflight, uninstall and
relink_skills. A new harness is one file here and its tests."""
import functools
import importlib
import os

from forge.adapters import base

HERE = os.path.dirname(os.path.abspath(__file__))


def names():
    """The adapter modules' names, sorted."""
    return sorted(f[:-3] for f in os.listdir(HERE) if f.endswith(".py") and not f.startswith("_") and f != "base.py")


@functools.lru_cache(maxsize=None)
def registry():
    """Every adapter, checked (base.check), in their ORDER then by name. Raises base.Refused for one that breaks the contract."""
    mods = [base.check(importlib.import_module("forge.adapters." + n), n) for n in names()]
    return tuple(sorted(mods, key=lambda m: (m.ORDER, m.NAME)))


def integrations():
    """The names of the optional harnesses, the integrations config/forge.json switches."""
    return tuple(m.NAME for m in registry() if m.OPTIONAL)


def active():
    """The adapters that write on this run: every one that is not optional, and each optional one that is on."""
    from forge import lib
    return [m for m in registry() if not m.OPTIONAL or lib.on(m.NAME)]


def get(name):
    return next(m for m in registry() if m.NAME == name)


def skill_dirs(only_active=True):
    """{harness: its user-scope skill folder} for the harnesses that have one (all of them with only_active False)."""
    return {m.NAME: m.skill_dir() for m in (active() if only_active else registry()) if m.skill_dir()}


def doctor_rows():
    """Every adapter's doctor rows, in registry order, in cli.CHECKS' shape."""
    return [row for m in registry() for row in m.doctor_rows()]
