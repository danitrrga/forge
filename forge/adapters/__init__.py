"""The one registry of harnesses: every module of this folder but base.py is an adapter (base.py says what it must name). Every place
of the core that names a harness reads it: lib.INTEGRATIONS, the sync loop, forge doctor's checks, init's preflight, uninstall and
relink_skills. A new harness is one file here and its tests."""
import ast
import functools
import importlib
import os

from forge.adapters import base

HERE = os.path.dirname(os.path.abspath(__file__))


def names():
    """The adapter modules' names, sorted. base.Refused for a file whose name is not a Python identifier (`foo.bar.py`): it could
    never be imported as an adapter, and a file left there by mistake must not pass unseen."""
    out = sorted(f[:-3] for f in os.listdir(HERE) if f.endswith(".py") and not f.startswith("_") and f != "base.py")
    bad = [n for n in out if not n.isidentifier()]
    if bad:
        raise base.Refused("forge/adapters/%s.py is not an adapter's file name (a Python identifier): rename or remove it" % bad[0])
    return out


def _declares(name):
    """Refuse, before it is imported (so before any of its code runs), a file whose top level does not define every name of the
    contract (base.REQUIRED)."""
    path = os.path.join(HERE, name + ".py")
    with open(path, encoding="utf-8") as fh:
        try:
            tree = ast.parse(fh.read(), path)
        except SyntaxError as e:
            raise base.Refused("adapter %s (forge/adapters/%s.py) does not parse: %s" % (name, name, e))
    defined = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            defined.add(node.name)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            for t in (node.targets if isinstance(node, ast.Assign) else [node.target]):
                defined.update(n.id for n in ast.walk(t) if isinstance(n, ast.Name))
    missing = [k for k in base.REQUIRED if k not in defined]
    if missing:
        raise base.Refused("adapter %s (forge/adapters/%s.py) lacks %s" % (name, name, ", ".join(missing)))


@functools.lru_cache(maxsize=None)
def registry():
    """Every adapter, checked (base.check), in their ORDER then by name. Raises base.Refused for one that breaks the contract or whose
    NAME is another adapter's or an integration that is not a harness (base.RESERVED)."""
    mods = []
    for n in names():
        _declares(n)
        mods.append(base.check(importlib.import_module("forge.adapters." + n), n))
    seen = {}
    for m in mods:
        if m.NAME in base.RESERVED or m.NAME in seen:
            raise base.Refused("adapter %s (forge/adapters/%s.py) takes the name %r, which %s" % (
                m.__name__.rsplit(".", 1)[-1], m.__name__.rsplit(".", 1)[-1], m.NAME,
                "is an integration of config/forge.json" if m.NAME in base.RESERVED else "forge/adapters/%s.py has" % seen[m.NAME]))
        seen[m.NAME] = m.__name__.rsplit(".", 1)[-1]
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


def gaps():
    """The `harness gaps` doctor row: one SKIP per feature a harness that writes on this run does not get (its CAPABILITIES
    string), so doctor names what forge cannot give it; none when every one gets everything."""
    from forge import lib
    return [lib.Result("SKIP", "harness gaps", "%s%s %s: %s" % (lib.NOT_ARMED, m.TITLE, k, v))
            for m in active() for k, v in m.CAPABILITIES.items() if v is not True]


def doctor_rows():
    """Every adapter's doctor rows, in registry order, in cli.CHECKS' shape, then the harness gaps row."""
    return [row for m in registry() for row in m.doctor_rows()] + [("harness gaps", gaps, "")]
