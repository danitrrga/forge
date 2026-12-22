"""The one registry of harnesses: the modules ADAPTERS names, each in this folder (base.py says what it must name). Every place of the
core that names a harness reads it: lib.INTEGRATIONS, the sync loop, plasma doctor's checks, init's preflight, uninstall and
relink_skills. A new harness is one file here, one line in ADAPTERS, and its tests; a file of this folder that ADAPTERS does not name
is never imported (owner's decision: a list, not a scan of the folder)."""
import functools
import importlib

from plasma.adapters import base

ADAPTERS = ("claude", "codex", "agy")


@functools.lru_cache(maxsize=None)
def registry():
    """Every adapter ADAPTERS names, checked (base.check), in their ORDER then by name. Raises base.Refused for one that breaks the
    contract or whose NAME is another adapter's or an integration that is not a harness (base.RESERVED)."""
    mods = [base.check(importlib.import_module("plasma.adapters." + n), n) for n in ADAPTERS]
    seen = {}
    for m in mods:
        if m.NAME in base.RESERVED or m.NAME in seen:
            raise base.Refused("adapter %s (plasma/adapters/%s.py) takes the name %r, which %s" % (
                m.__name__.rsplit(".", 1)[-1], m.__name__.rsplit(".", 1)[-1], m.NAME,
                "is an integration of config/plasma.json" if m.NAME in base.RESERVED else "plasma/adapters/%s.py has" % seen[m.NAME]))
        seen[m.NAME] = m.__name__.rsplit(".", 1)[-1]
    return tuple(sorted(mods, key=lambda m: (m.ORDER, m.NAME)))


def integrations():
    """The names of the optional harnesses, the integrations config/plasma.json switches."""
    return tuple(m.NAME for m in registry() if m.OPTIONAL)


def active():
    """The adapters that write on this run: every one that is not optional, and each optional one that is on."""
    from plasma import lib
    return [m for m in registry() if not m.OPTIONAL or lib.on(m.NAME)]


def get(name):
    return next(m for m in registry() if m.NAME == name)


def skill_dirs(only_active=True):
    """{harness: its user-scope skill folder} for the harnesses that have one (all of them with only_active False)."""
    return {m.NAME: m.skill_dir() for m in (active() if only_active else registry()) if m.skill_dir()}


def gaps():
    """The `harness gaps` doctor row: one SKIP per feature a harness that writes on this run does not get (its CAPABILITIES
    string), so doctor names what plasma cannot give it; none when every one gets everything."""
    from plasma import lib
    return [lib.Result("SKIP", "harness gaps", "%s%s %s: %s" % (lib.NOT_ARMED, m.TITLE, k, v))
            for m in active() for k, v in m.CAPABILITIES.items() if v is not True]


def doctor_rows():
    """Every adapter's doctor rows, in registry order, in cli.CHECKS' shape, then the harness gaps row."""
    return [row for m in registry() for row in m.doctor_rows()] + [("harness gaps", gaps, "")]
