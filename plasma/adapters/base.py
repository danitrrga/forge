"""The contract every harness adapter keeps, and the check that refuses one that does not.

A harness (Claude Code, Codex, ...) is one module in plasma/adapters/, named in the registry's ADAPTERS (plasma/adapters/__init__.py). It
names six things, each read by one place of the core:

  CAPABILITIES    {feature: True, or a string saying what the harness does not get, or under which condition}, one key per
                  FEATURES entry; the support
                  table (docs/harness-support.md) reads it
  detect()        a lib.Result for init's preflight and for whether init offers the harness: PASS when its program is found
  sync_project(p) the lines a sync prints for project `p` (a Project), each '!' line a failure of the run
  sync_user(ctx)  the lines of the user-scope files the harness owns, in a run whose scope includes them
  doctor_rows()   [(row name, check, fix)] in cli.CHECKS' shape, appended to plasma doctor's checks
  uninstall(run, scope)
                  how many of the harness's by-construction items plasma uninstall takes out in `scope` (plasma/uninstall.py)

and may name, each with the default below: NAME (the module's name, never another adapter's nor one of RESERVED), TITLE (NAME
capitalised), OPTIONAL (True: an integration of config/plasma.json, a name of lib.INTEGRATIONS, written only while it is on; False:
written always), TOOL (the program detect() looks for), ORDER (where its
lines print among the harnesses, lowest first), skill_dir() (the user-scope folder relink_skills mirrors skills/ into, or None),
gaps() (CAPABILITIES, or what of it holds under the present settings: the doctor's `harness gaps` row),
start(ctx) (called once before the projects), finish(ctx) (the lines it prints
once after every project).

sync calls sync_project and sync_user only for an adapter that writes on this run (adapters.active()); for an optional one that is
off it calls off_project(p) and off_user(ctx) instead, the lines that say so (none by default).

sync_project returns a Stopped list when nothing more is written for the project: no later harness runs for it.

An adapter module imports nothing of plasma at its top but this file: plasma.lib builds lib.INTEGRATIONS from the registry while it is
itself being imported, so every other import goes inside the functions."""
import collections

# The integrations of config/plasma.json that are not harnesses: no adapter may take their names.
RESERVED = ("consent",)
REQUIRED = ("CAPABILITIES", "detect", "sync_project", "sync_user", "doctor_rows", "uninstall")
FEATURES = ("skills", "mcp", "hooks", "deny", "instructions")
# OPTIONAL defaults to True: a file dropped here writes nothing until config/plasma.json switches it on.
DEFAULTS = {"OPTIONAL": True, "ORDER": 50, "TOOL": None, "skill_dir": lambda: None, "start": lambda ctx: None,
            "finish": lambda ctx: [], "off_project": lambda p: [], "off_user": lambda ctx: []}

# What sync hands an adapter for one project: the run's context, the project's name, its file's path and contents, the
# registry servers it selects, the registry, the secrets, and `errors`, the list Claude's ~/.claude.json step appends to
# (Codex writes nothing for a project with one).
Project = collections.namedtuple("Project", "ctx name pf prof sel registry secrets errors")


class Stopped(list):
    """sync_project's lines when the project stops there (its inputs failed): nothing more is written for it."""


class Refused(Exception):
    """An adapter that does not keep the contract; the message names the adapter and what it lacks."""


def check(mod, name):
    """Fill in the defaults of adapter module `mod` and return it, or raise Refused naming what it lacks."""
    missing = [k for k in REQUIRED if not hasattr(mod, k)]
    if missing:
        raise Refused("adapter %s (plasma/adapters/%s.py) lacks %s" % (name, name, ", ".join(missing)))
    for k in REQUIRED[1:]:
        if not callable(getattr(mod, k)):
            raise Refused("adapter %s: %s is not a function" % (name, k))
    caps = mod.CAPABILITIES
    if not isinstance(caps, dict) or set(caps) != set(FEATURES):
        got = sorted(caps) if isinstance(caps, dict) else type(caps).__name__
        raise Refused("adapter %s: CAPABILITIES must name exactly %s (it has %s)" % (name, ", ".join(FEATURES), got))
    bad = [k for k, v in caps.items() if v is not True and not (isinstance(v, str) and v.strip())]
    if bad:
        raise Refused("adapter %s: CAPABILITIES %s must be true or say why the harness cannot carry it" % (name, ", ".join(sorted(bad))))
    if not hasattr(mod, "NAME"):
        mod.NAME = name
    if not hasattr(mod, "TITLE"):
        mod.TITLE = mod.NAME.capitalize()
    if not hasattr(mod, "gaps"):
        mod.gaps = lambda: mod.CAPABILITIES
    for k, v in DEFAULTS.items():
        if not hasattr(mod, k):
            setattr(mod, k, v)
    return mod
