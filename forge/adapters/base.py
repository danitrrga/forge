"""The contract every harness adapter keeps, and the check that refuses one that does not.

A harness (Claude Code, Codex, ...) is one module in forge/adapters/, found by the registry (forge/adapters/__init__.py). It
names six things, each read by one place of the core:

  CAPABILITIES    {feature: True, or a string saying why the harness cannot carry it}, one key per FEATURES entry; the support
                  table (docs/harness-support.md) reads it
  detect()        a lib.Result for init's preflight and for whether init offers the harness: PASS when its program is found
  sync_project(p) the lines a sync prints for project `p` (a Project), each '!' line a failure of the run; called for every
                  adapter, so an optional one that is off returns its own NOT RUN line, or nothing
  sync_user(ctx)  the lines of the user-scope files the harness owns, in a run whose scope includes them (the same holds)
  doctor_rows()   [(row name, check, fix)] in cli.CHECKS' shape, appended to forge doctor's checks
  uninstall(run, scope)
                  how many of the harness's by-construction items forge uninstall takes out in `scope` (forge/uninstall.py)

and may name, each with the default below: NAME (the module's name), TITLE (NAME capitalised), OPTIONAL (False: written always;
True: an integration of config/forge.json, so a name of lib.INTEGRATIONS), TOOL (the program detect() looks for), ORDER (where its
lines print among the harnesses, lowest first), skill_dir() (the user-scope folder relink_skills mirrors skills/ into, or None),
start(ctx, load) (called once before the projects; `load()` returns {project file: its contents}), finish(ctx) (the lines it prints
once after every project).

sync_project returns a Stopped list when nothing more is written for the project: no later harness runs for it.

An adapter module imports nothing of forge at its top but this file: forge.lib builds lib.INTEGRATIONS from the registry while it is
itself being imported, so every other import goes inside the functions."""
import collections

REQUIRED = ("CAPABILITIES", "detect", "sync_project", "sync_user", "doctor_rows", "uninstall")
FEATURES = ("skills", "mcp", "hooks", "deny", "instructions")
DEFAULTS = {"OPTIONAL": False, "ORDER": 50, "TOOL": None, "skill_dir": lambda: None, "start": lambda ctx, load: None,
            "finish": lambda ctx: []}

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
        raise Refused("adapter %s (forge/adapters/%s.py) lacks %s" % (name, name, ", ".join(missing)))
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
    for k, v in DEFAULTS.items():
        if not hasattr(mod, k):
            setattr(mod, k, v)
    return mod
