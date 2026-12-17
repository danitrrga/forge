#!/usr/bin/env python3
"""lib/fwx/config.py: the one reader of the generated .claude/fwx.json.

A worktree finds the main checkout's file, defaults apply when the file is missing (one stderr line per
process), a bad file is a ConfigError that names the fix, and the Linear label mapping works both ways.

Seen red before config.py existed (the file was not there):
  Traceback ...: ImportError: cannot import name 'config' from 'fwx' (lib/fwx/__init__.py)

Controls seen red, each on a copy of config.py changed in one place (78 checks each):
  - the file read from the cwd instead of the main checkout (the plan's control), 9 failed:
      FAIL: load from a worktree subfolder: the file's rounds: got 3, want 7
      FAIL: load from a worktree subfolder: _source is the main checkout's file: got None, want '<main>/.claude/fwx.json'
      FAIL: the file's model: got 'sonnet', want 'haiku'
  - no alias check on a model (the plan's control: the full id is accepted):
      FAIL: a full model id is a ConfigError: load accepted it
  - no schema check:
      FAIL: schema 2 is a ConfigError: load accepted it
  - label_to_linear that ignores the mapping (the plan's control):
      FAIL: label_to_linear maps a neutral name: got 'needs-owner', want 'toy-needs-help'
  - no check for two neutral names sent to one Linear name:
      FAIL: two neutral names to one Linear name: label_to_linear raises: returned
  - the seed's planner at "big" changed to sonnet (`models["planner"] = {z: ("sonnet" if z == "big" else "opus") ...}`),
    1 failed; "seed: planner is opus" (normal size) still passed, as it must:
      FAIL: seed: planner is opus at every size
  - the missing-file line printed on every call:
      FAIL: no file, second call: no more lines: got 'fwx: no .claude/fwx.json at <main>/.claude/fwx.json; using defaults\\n', want ''
"""
import contextlib
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx import config  # noqa: E402

for k in [k for k in os.environ if k.startswith("GIT_")]:  # a hook run exports GIT_DIR: not for these toy repos
    del os.environ[k]

s = helpers.Suite()


def put(main, data):
    text = data if isinstance(data, str) else json.dumps(data)
    return helpers.write(main, ".claude/fwx.json", text)


def load(cwd):
    """(cfg, stderr) of config.load(cwd=cwd); cfg is the ConfigError when it raises."""
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        try:
            cfg = config.load(cwd=cwd)
        except config.ConfigError as e:
            cfg = e
    return cfg, err.getvalue()


def refuses(label, cwd, needle):
    cfg, _ = load(cwd)
    if not s.ok("%s is a ConfigError" % label, isinstance(cfg, config.ConfigError), "load accepted it"):
        return
    s.ok("%s: the message names %r" % (label, needle), needle in str(cfg), "message: %s" % cfg)
    s.ok("%s: the message names the fix" % label, "forge sync --apply --all" in str(cfg), "message: %s" % cfg)


# --- the file of the main checkout, found from a worktree
main = helpers.toy_repo()
wt = helpers.add_worktree(main, "side")
sub = os.path.join(wt, "src", "deep")
os.makedirs(sub)
path = put(main, {"schema": 1, "rounds": 7, "models": {"executor": {"small": "haiku"}},
                  "project": {"name": "toyfw"}})
cfg, err = load(sub)
s.eq("load from a worktree subfolder: the file's rounds", cfg.get("rounds") if isinstance(cfg, dict) else cfg, 7)
s.eq("load from a worktree subfolder: _source is the main checkout's file",
     cfg.get("_source") if isinstance(cfg, dict) else cfg, path)
s.eq("load from a worktree subfolder: stderr is quiet", err, "")
if isinstance(cfg, dict):
    s.eq("the file's model", cfg["models"]["executor"]["small"], "haiku")
    s.eq("a role the file lacks keeps the seed", cfg["models"]["planner"], config.DEFAULTS["models"]["planner"])
    s.eq("a size the file lacks keeps the seed", cfg["models"]["executor"]["big"],
         config.DEFAULTS["models"]["executor"]["big"])
    s.eq("the file's project name", cfg["project"]["name"], "toyfw")
    s.eq("a key the file lacks keeps its default", cfg["critique_rounds_unattended"],
         config.DEFAULTS["critique_rounds_unattended"])
s.eq("main_checkout from a worktree subfolder", config.main_checkout(sub), main)
s.eq("main_checkout from the main checkout", config.main_checkout(main), main)
cfg2, _ = load(main)
s.eq("load from the main checkout: the same file", cfg2.get("_source") if isinstance(cfg2, dict) else cfg2, path)

# --- a generated file that still carries a key fwx no longer has (`project.surface_context`, dropped by the owner's decision)
# loads: an unknown key under `project` is ignored. The default table has no such key either.
# Seen red on the code before the key was removed from DEFAULTS:
#   FAIL: DEFAULTS.project has no surface_context key: present: {}
old = helpers.toy_repo()
put(old, {"schema": 1, "project": {"name": "toyfw", "surface_context": {"a": 1}}})
cfg_old, _ = load(old)
s.ok("an old file with project.surface_context loads", isinstance(cfg_old, dict), "load raised: %s" % cfg_old)
if isinstance(cfg_old, dict):
    s.eq("an old file's other project keys are still read", cfg_old["project"]["name"], "toyfw")
s.ok("DEFAULTS.project has no surface_context key", "surface_context" not in config.DEFAULTS["project"],
     "present: %r" % config.DEFAULTS["project"].get("surface_context"))

# --- no file: defaults, one line per process
bare = helpers.toy_repo()
bare_wt = helpers.add_worktree(bare, "side")
config._warned = False
cfg, err = load(bare_wt)
want_line = "fwx: no .claude/fwx.json at %s; using defaults\n" % os.path.join(bare, ".claude", "fwx.json")
s.eq("no file: one stderr line", err, want_line)
cfg3, err3 = load(bare_wt)
s.eq("no file, second call: no more lines", err3, "")
if isinstance(cfg, dict):
    s.eq("no file: _source is None", cfg["_source"], None)
    s.eq("no file: the seed models", cfg["models"], config.DEFAULTS["models"])
    s.eq("no file: the project name is the main checkout's folder", cfg["project"]["name"], os.path.basename(bare))
    s.eq("no file: the project main_checkout", cfg["project"]["main_checkout"], bare)
    s.eq("no file: schema", cfg["schema"], 1)
    s.eq("no file: empty label mapping", cfg["linear"]["labels"], {})
    cfg["models"]["executor"]["small"] = "changed"
    s.ok("no file: the caller's edits do not reach DEFAULTS", config.DEFAULTS["models"]["executor"]["small"] != "changed")

# --- a bad file is a ConfigError with the fix
bad = helpers.toy_repo()
put(bad, {"schema": 2})
refuses("schema 2", bad, "schema")
put(bad, {"schema": 1, "models": {"nosuch": {"small": "sonnet"}}})
refuses("an unknown role", bad, "nosuch")
put(bad, {"schema": 1, "models": {"executor": {"huge": "sonnet"}}})
refuses("an unknown size", bad, "huge")
put(bad, {"schema": 1, "models": {"executor": {"small": "claude-sonnet-5-5"}}})
refuses("a full model id", bad, "claude-sonnet-5-5")
put(bad, {"schema": 1, "models": {"executor": "sonnet"}})
refuses("a role that is not a table of sizes", bad, "executor")
put(bad, "{not json")
refuses("a file that is not JSON", bad, "fwx.json")
put(bad, "[1, 2]")
refuses("a file that is not an object", bad, "fwx.json")
put(bad, {"schema": 1, "models": {"executor": {"small": "fable"}}})
cfg, _ = load(bad)
s.ok("an alias the engine knows is accepted (fable)", isinstance(cfg, dict), str(cfg))
for alias in ("sonnet", "opus", "haiku", "fable"):
    s.ok("%s is an alias" % alias, alias in config.ALIASES)

# --- _bad() suggests `forge sync --apply --all` (plain `forge sync` is a dry-run, and `--apply` alone exits 2)
# Seen red on origin/master (b919211, 23 of 282 checks failed):
#   FAIL: schema 2: the message names the fix: message: <tmp>/.claude/fwx.json: schema is 2, this fwx reads schema 1; run `forge sync`, or edit the file by hand to the schema in README.md
#   FAIL: _bad(path, ...): names `forge sync --apply --all`: message: toy/.claude/fwx.json: schema is 2; run `forge sync`, or edit the file by hand to the schema in README.md
#   FAIL: _bad(None, ...): names `forge sync --apply --all`: message: configuration: limits is 'many'; run `forge sync`
bad_with_path = config._bad("toy/.claude/fwx.json", "schema is 2")
s.ok("_bad(path, ...): returns ConfigError", isinstance(bad_with_path, config.ConfigError), repr(bad_with_path))
s.ok("_bad(path, ...): names the path", "toy/.claude/fwx.json" in str(bad_with_path), "message: %s" % bad_with_path)
s.ok("_bad(path, ...): names `forge sync --apply --all`",
     "forge sync --apply --all" in str(bad_with_path), "message: %s" % bad_with_path)
s.ok("_bad(path, ...): mentions README.md", "README.md" in str(bad_with_path), "message: %s" % bad_with_path)
bad_no_path = config._bad(None, "limits is 'many'")
s.ok("_bad(None, ...): returns ConfigError", isinstance(bad_no_path, config.ConfigError), repr(bad_no_path))
s.ok("_bad(None, ...): starts with configuration", str(bad_no_path).startswith("configuration:"), "message: %s" % bad_no_path)
s.ok("_bad(None, ...): names `forge sync --apply --all`",
     "forge sync --apply --all" in str(bad_no_path), "message: %s" % bad_no_path)
s.ok("_bad(None, ...): does not mention README.md", "README.md" not in str(bad_no_path), "message: %s" % bad_no_path)

# --- a file that still names a role fwx dropped (state, decisions, the six reserved ones, ui-walker, ui-verifier) is refused, as any
# unknown role is. fwx used to drop those roles on read (RETIRED_ROLES, _drop_retired) so that the files forge had written before
# kept loading; forge no longer writes them, so the list and the dropping are gone and a stale file fails loudly, naming the role
# and the fix (`forge sync --apply --all` after the role is out of config/forge.json's framework.models).
# Seen red on master (the role was dropped on read): for each of the roles below
#   FAIL: a file whose models hold the retired `state` role is refused naming it: load returned a configuration
#   FAIL: RETIRED_ROLES and _drop_retired are gone: still there: ['RETIRED_ROLES', '_drop_retired']
GONE_ROLES = ("state", "decisions", "factory-orchestrator", "intake", "classifier", "detector", "analytics-verifier", "vision",
              "ui-walker", "ui-verifier")
s.ok("RETIRED_ROLES and _drop_retired are gone", not hasattr(config, "RETIRED_ROLES") and not hasattr(config, "_drop_retired"),
     "still there: %s" % [n for n in ("RETIRED_ROLES", "_drop_retired") if hasattr(config, n)])
for role in GONE_ROLES:
    old = helpers.toy_repo()
    put(old, {"schema": 1, "models": {role: {"small": "haiku"}, "executor": {"small": "haiku"}}})
    got, _ = load(old)
    s.ok("a file whose models hold the retired `%s` role is refused naming it" % role,
         isinstance(got, config.ConfigError) and "unknown role %r in models" % role in str(got)
         and "forge sync --apply --all" in str(got), "load returned %s" % (str(got)[:200] if isinstance(got, Exception) else "a configuration"))
    s.ok("`%s` is no role" % role, role not in config.ROLES)
    # the message names the place forge generates the role from: a hand edit of .claude/fwx.json is overwritten at the next session
    # start, so "edit the file by hand" alone sends the user nowhere. Seen red before the fix (the generic fix text):
    #   FAIL: the retired `state` role: the message names config/forge.json framework.models: message: <tmp>/.claude/fwx.json: unknown role 'state' in models (roles: ...); run `forge sync --apply --all`, or edit the file by hand to the schema in README.md
    s.ok("the retired `%s` role: the message names config/forge.json framework.models" % role,
         isinstance(got, config.ConfigError)
         and "remove the role from config/forge.json framework.models, then run `forge sync --apply --all`" in str(got)
         and "overwritten at the next session start" in str(got), "message: %s" % got)
# the same file without the role loads, so the refusal above is the role's and not the file's (negative control)
ok_repo = helpers.toy_repo()
put(ok_repo, {"schema": 1, "models": {"executor": {"small": "haiku"}}})
got, _ = load(ok_repo)
s.ok("control: the file without the retired role loads", isinstance(got, dict) and config.model(got, "executor", "small") == "haiku", repr(got)[:200])
r = helpers.fwx(old, "model", "planner", "normal")
s.ok("fwx model on a stale file exits 2 naming the unknown role", r.returncode == 2 and "unknown role 'ui-verifier' in models" in r.stderr,
     repr((r.returncode, r.stderr[:300])))

# --- outside a git repo
outside = helpers.mkdtemp_nogit()
cfg, _ = load(outside)
s.ok("outside a git repo is a ConfigError", isinstance(cfg, config.ConfigError), "load returned a configuration")
s.ok("outside a git repo: the message says so", isinstance(cfg, Exception) and "git" in str(cfg), "load returned a configuration")
try:
    config.main_checkout(outside)
    s.ok("main_checkout outside a repo raises", False, "returned")
except config.ConfigError:
    s.ok("main_checkout outside a repo raises", True)
try:
    config.main_checkout(os.path.join(outside, "missing"))
    s.ok("main_checkout of a missing folder raises", False, "returned")
except config.ConfigError:
    s.ok("main_checkout of a missing folder raises", True)

# --- roles, sizes, model()
s.eq("sizes", config.SIZES, ("small", "normal", "big"))
s.eq("13 roles (12.4 adds the council seat)", len(config.ROLES), 13)
s.ok("`state` is no role", "state" not in config.ROLES)
for role in ("orchestrator", "pre-mortem", "planner", "executor", "review-verifier", "skill-proposer", "runner"):
    s.ok("role %s" % role, role in config.ROLES)
s.eq("the seed has every role and size", sorted((r, z) for r in config.ROLES for z in config.SIZES),
     sorted((r, z) for r, v in config.DEFAULTS["models"].items() for z in v))
s.ok("every seeded model is an alias, but the council's, which runs on antigravity (test_council_seat.py)",
     all(m in config.ALIASES for r, v in config.DEFAULTS["models"].items() if r != "council" for m in v.values())
     and set(config.DEFAULTS["models"]["council"].values()) == {"gemini-4-neon"} and config.DEFAULTS["agents"] == {"council": "antigravity"})
cfg = config.DEFAULTS
s.eq("seed: planner is opus", config.model(cfg, "planner", "normal"), "opus")
s.eq("seed: pre-mortem is sonnet", config.model(cfg, "pre-mortem", "normal"), "sonnet")
s.ok("seed: planner is opus at every size", all(config.model(cfg, "planner", z) == "opus" for z in config.SIZES))
s.eq("seed: executor is sonnet", config.model(cfg, "executor", "big"), "sonnet")
s.eq("seed: runner is haiku at every size", [config.model(cfg, "runner", z) for z in config.SIZES], ["haiku"] * 3)
for role, size, what in (("nosuch", "small", "role"), ("executor", "huge", "size")):
    try:
        config.model(cfg, role, size)
        s.ok("model(%s, %s) raises" % (role, size), False, "returned")
    except config.ConfigError as e:
        s.ok("model(%s, %s): the message lists the valid %ss" % (role, size, what),
             all(x in str(e) for x in (config.ROLES if what == "role" else config.SIZES)), str(e))

# --- Linear labels (neutral name <-> the user's name)
mapped = {"linear": {"labels": {"needs-owner": "toy-needs-help"}}}
s.eq("label_to_linear maps a neutral name", config.label_to_linear(mapped, "needs-owner"), "toy-needs-help")
s.eq("label_from_linear maps back", config.label_from_linear(mapped, "toy-needs-help"), "needs-owner")
s.eq("label_to_linear without an entry is the same name", config.label_to_linear(mapped, "blocked"), "blocked")
s.eq("label_from_linear without an entry is the same name", config.label_from_linear(mapped, "blocked"), "blocked")
s.eq("an empty mapping is the same name", config.label_to_linear({"linear": {"labels": {}}}, "needs-owner"), "needs-owner")
for label, labels in (("two neutral names to one Linear name", {"a": "same", "b": "same"}),
                      ("a value that is not a string", {"a": 3}),
                      ("a mapping that is not a table", ["a"])):
    for fn in (config.label_to_linear, config.label_from_linear):
        try:
            fn({"linear": {"labels": labels}}, "a")
            s.ok("%s: %s raises" % (label, fn.__name__), False, "returned")
        except config.ConfigError as e:
            s.ok("%s: %s raises" % (label, fn.__name__), "forge sync" in str(e) or "labels" in str(e), str(e))

# --- the cap of agents at once: a number in the configuration, nothing measured (D90)
# Seen red on master (no config.cap, and `limits` still carrying the two RAM keys and `on`):
#   Traceback ...: AttributeError: module 'fwx.config' has no attribute 'cap'
#   FAIL: limits keeps no RAM key: got ['default_cap', 'on', 'per_project', 'ram_min_free_gb', 'ram_per_agent_mb'], want ['default_cap', 'per_project']
capdir = helpers.toy_repo()
cfg, _ = load(capdir)
s.eq("limits keeps no RAM key and no switch", sorted(cfg["limits"]) if isinstance(cfg, dict) else cfg, ["default_cap", "per_project"])
has_cap = hasattr(config, "cap")
s.ok("config.cap exists", has_cap, "no such function")
if has_cap:
    s.eq("no limits in the file: the documented default, 3 with the owner present", config.cap(cfg, "executor"), 3)
    s.eq("no limits in the file: the documented default, 4 with nobody present", config.cap(cfg, "executor", unattended=True), 4)
    s.eq("a role with no per_project row takes the default", config.cap(cfg, "reviewer"), 3)
    # the old RAM keys, `on` and a key nobody knows are ignored, with no error and no change of the cap
    put(capdir, {"schema": 1, "limits": {"on": False, "ram_min_free_gb": 3, "ram_per_agent_mb": 512, "nosuch": 1,
                                         "default_cap": {"supervised": 2, "unattended": 6}, "per_project": {"reviewer": 5}}})
    old, _ = load(capdir)
    s.ok("a file with the removed limits keys loads", isinstance(old, dict), "ConfigError: %s" % old)
    if isinstance(old, dict):
        s.eq("the removed keys: the cap is read, supervised", config.cap(old, "executor"), 2)
        s.eq("the removed keys: the cap is read, unattended", config.cap(old, "executor", unattended=True), 6)
        s.eq("limits.on false is ignored: never an unlimited run", config.cap(old, "executor"), 2)
        s.eq("per_project of a role wins over default_cap", (config.cap(old, "reviewer"), config.cap(old, "reviewer", unattended=True)), (5, 5))
    # a value that is no positive whole number is an error that names the key, never "unlimited" (a missing, null, 0, text, float or boolean cap)
    for what, limits, needle in (("default_cap null", {"default_cap": None}, "limits.default_cap"),
                                 ("default_cap a number", {"default_cap": 3}, "limits.default_cap"),
                                 ("supervised 0", {"default_cap": {"supervised": 0}}, "limits.default_cap.supervised"),
                                 ("supervised text", {"default_cap": {"supervised": "3"}}, "limits.default_cap.supervised"),
                                 ("supervised float", {"default_cap": {"supervised": 2.5}}, "limits.default_cap.supervised"),
                                 ("supervised true", {"default_cap": {"supervised": True}}, "limits.default_cap.supervised"),
                                 ("unattended null", {"default_cap": {"unattended": None}}, "limits.default_cap.unattended"),
                                 ("per_project not a table", {"per_project": [1]}, "limits.per_project"),
                                 ("per_project row 0", {"per_project": {"executor": 0}}, "limits.per_project.executor"),
                                 ("limits not a table", "many", "limits")):
        put(capdir, {"schema": 1, "limits": limits})
        c, _ = load(capdir)
        got = None
        if isinstance(c, dict):
            try:
                got = config.cap(c, "executor", unattended="unattended" in what)
                msg = "returned %r" % (got,)
            except config.ConfigError as e:
                got, msg = e, str(e)
            s.ok("%s: a ConfigError naming %s" % (what, needle), isinstance(got, config.ConfigError) and needle in msg, msg)
        else:
            s.ok("%s: a ConfigError naming %s" % (what, needle), needle in str(c), str(c))
    try:
        config.cap(cfg, "nosuch")
        s.ok("an unknown role raises", False, "returned")
    except config.ConfigError as e:
        s.ok("an unknown role: the message lists the roles", all(r in str(e) for r in config.ROLES), str(e))

# --- project.team: false unless the file says true; anything but a boolean is refused, naming the field
# Seen red before the code: FAIL: project.team default: KeyError 'team'
tdir = helpers.toy_repo()
cfg, _ = load(tdir)
s.eq("project.team default", cfg["project"].get("team", "missing") if isinstance(cfg, dict) else cfg, False)
put(tdir, {"schema": 1, "project": {"team": True}})
cfg, _ = load(tdir)
s.eq("project.team true is read", cfg["project"].get("team", "missing") if isinstance(cfg, dict) else cfg, True)
for label, value in (("a string", "true"), ("1", 1), ("null", None), ("a list", [True])):
    put(tdir, {"schema": 1, "project": {"team": value}})
    refuses("project.team %s" % label, tdir, "project.team")

# --- project.wave_ci: false unless the file says true (CI after every wave); anything but a boolean is refused, naming the field
# Seen red before the code: FAIL: project.wave_ci default: KeyError 'wave_ci' (the key was not in the default table; a string was accepted)
tdir = helpers.toy_repo()
cfg, _ = load(tdir)
s.eq("project.wave_ci default", cfg["project"].get("wave_ci", "missing") if isinstance(cfg, dict) else cfg, False)
put(tdir, {"schema": 1, "project": {"wave_ci": True}})
cfg, _ = load(tdir)
s.eq("project.wave_ci true is read", cfg["project"].get("wave_ci", "missing") if isinstance(cfg, dict) else cfg, True)
for label, value in (("a string", "true"), ("1", 1), ("null", None), ("a list", [True])):
    put(tdir, {"schema": 1, "project": {"wave_ci": value}})
    refuses("project.wave_ci %s" % label, tdir, "project.wave_ci")

# --- the time limit of one check: project.check_timeout_s, a positive whole number of seconds, default 1200 (DTC-113)
# Seen red on master (no such key: the default table had none, and a bad value was never looked at):
#   FAIL: no file value: project.check_timeout_s is the default 1200: got 'missing', want 1200
#   FAIL: check_timeout_s 0 is a ConfigError: load accepted it   (the same for -5, a string, 12.5, true, null and a list)
tdir = helpers.toy_repo()
cfg, _ = load(tdir)
s.eq("no file value: project.check_timeout_s is the default 1200",
     cfg["project"].get("check_timeout_s", "missing") if isinstance(cfg, dict) else cfg, 1200)
put(tdir, {"schema": 1, "project": {"check_timeout_s": 2700}})
cfg, _ = load(tdir)
s.eq("a file value is read", cfg["project"].get("check_timeout_s", "missing") if isinstance(cfg, dict) else cfg, 2700)
for label, value in (("0", 0), ("-5", -5), ("a string", "1200"), ("a float", 12.5), ("true", True), ("null", None), ("a list", [1])):
    put(tdir, {"schema": 1, "project": {"check_timeout_s": value}})
    refuses("check_timeout_s %s" % label, tdir, "project.check_timeout_s")
# An upper bound of 7 days (604800 s): 10**400 passed, then run_check raised OverflowError after starting the child, which nobody killed (PR 223 review).
# Seen red: FAIL: check_timeout_s 604801 is a ConfigError: load accepted it   (also 10**400)
put(tdir, {"schema": 1, "project": {"check_timeout_s": 604800}})
cfg, _ = load(tdir)
s.eq("check_timeout_s 604800 (7 days) is accepted", cfg["project"].get("check_timeout_s") if isinstance(cfg, dict) else cfg, 604800)
for label, value in (("604801", 604801), ("10**400", 10 ** 400)):
    put(tdir, {"schema": 1, "project": {"check_timeout_s": value}})
    refuses("check_timeout_s %s" % label, tdir, "project.check_timeout_s")
# A `project` that is no table has no such key to read: a ConfigError naming the key, never an AttributeError out of load (PR 223 review).
# Seen red: Traceback ...: AttributeError: 'str' object has no attribute 'get'   (config.py _check_timeout)
for label, value in (("a string", "x"), ("a list", [1]), ("an empty list", []), ("a number", 3), ("null", None)):
    put(tdir, {"schema": 1, "project": value})
    try:
        refuses("project %s: check_timeout_s" % label, tdir, "project.check_timeout_s")
    except AttributeError as e:
        s.ok("project %s: load raises a ConfigError, not %s" % (label, type(e).__name__), False, str(e))

# --- a workspace whose code lives in nested repos (DTC-64): `project.repos` names them, and a command run in one of them, or in
# a linked worktree of one, finds the workspace's file, the workspace's state folder and that repo's own checks and setup.
# Seen red on the code before `repos` existed (config.py with no repo_checkout and no fwx_dir):
#   FAIL: home of a declared repo's worktree: got '<tmp>/ws/a', want '<tmp>/ws'
#   AttributeError: module 'fwx.config' has no attribute 'repo_checkout'   (the next case)
#   FAIL: setup of repo a: got [], want ['echo a-setup']   (setup_commands read the plugin's own missing file)
# Controls seen red, each on config.py changed in one place:
#   - `_home` never walks up:                  FAIL: main_checkout from repo a is the workspace: got '<tmp>/ws/a', want '<tmp>/ws'
#   - an entry's missing key inherits the workspace's:  FAIL: repo c leaves checks out: the default, not the workspace's: got ['echo ws-check'], want []
#   - setup_commands ignores the entry:        FAIL: setup_commands from repo a: got ['echo ws-setup'], want ['echo a-setup']
#   - no containment check on `path`:          FAIL: a path that is the workspace itself, load from the workspace, is a ConfigError: load accepted it
def nested(ws, name):
    """A git repository `name` inside the workspace's folder, ignored by it and no submodule: its own commit, its own history."""
    d = os.path.join(ws, name)
    os.makedirs(d)
    helpers.git(d, "init", "-q", "-b", "master")
    helpers.write(d, "README", "nested %s\n" % name)
    helpers.git(d, "add", "-A")
    helpers.git(d, "commit", "-q", "-m", name)
    return os.path.realpath(d)


def missing(name):
    return lambda cwd: "no config.%s" % name  # a case reads the answer, so the first absent function does not end the run


fwx_dir = getattr(config, "fwx_dir", missing("fwx_dir"))
repo_checkout = getattr(config, "repo_checkout", missing("repo_checkout"))
ws = os.path.realpath(helpers.toy_repo())
a, b, c = (nested(ws, n) for n in ("a", "b", "c"))
a_wt = helpers.add_worktree(a, "side")
a_sub = os.path.join(a, "src")
os.makedirs(a_sub)
ws_wt = helpers.add_worktree(ws, "side")
ws_file = put(ws, {"schema": 1, "project": {
    "name": "wsname", "linear_project": "ws-linear", "default_branch": "master", "checks": ["echo ws-check"],
    "checks_quick": ["echo ws-quick"], "worktree_setup": ["echo ws-setup"], "protected_paths": ["ws/**"],
    "repos": {"a": {"path": "a", "checks": ["echo a-check"], "checks_quick": ["echo a-quick"],
                    "worktree_setup": ["echo a-setup"], "protected_paths": ["src/guarded/**"], "default_branch": "trunk"},
              "c": {"path": "c"}}}})
for label, cwd in (("repo a", a), ("a folder of repo a", a_sub), ("a linked worktree of repo a", a_wt)):
    s.eq("main_checkout from %s is the workspace" % label, config.main_checkout(cwd), ws)
    s.eq("fwx_dir from %s is the workspace's" % label, fwx_dir(cwd), os.path.join(ws, ".git", "fwx"))
s.eq("main_checkout from the workspace", config.main_checkout(ws), ws)
s.eq("main_checkout from a worktree of the workspace", config.main_checkout(ws_wt), ws)
s.eq("fwx_dir from the workspace", fwx_dir(ws), os.path.join(ws, ".git", "fwx"))
s.eq("fwx_dir from a worktree of the workspace", fwx_dir(ws_wt), os.path.join(ws, ".git", "fwx"))
s.eq("home of a repo the file does not declare is itself", config.main_checkout(b), b)
s.eq("fwx_dir of a repo the file does not declare is its own", fwx_dir(b), os.path.join(b, ".git", "fwx"))
s.ok("fwx_dir makes nothing", not os.path.exists(os.path.join(ws, ".git", "fwx")) and not os.path.exists(os.path.join(a, ".git", "fwx")),
     "a folder exists")
s.eq("repo_checkout from a linked worktree of a declared repo", repo_checkout(a_wt), a)
s.eq("repo_checkout from a folder of a declared repo", repo_checkout(a_sub), a)
s.eq("repo_checkout from the workspace", repo_checkout(ws), ws)
s.eq("repo_checkout from a worktree of the workspace", repo_checkout(ws_wt), ws)
s.eq("repo_checkout of an undeclared nested repo", repo_checkout(b), b)
for label, cwd in (("a linked worktree of a", a_wt), ("a", a)):
    cfg, err = load(cwd)
    s.eq("load from %s: _source is the workspace's file" % label, cfg.get("_source") if isinstance(cfg, dict) else cfg, ws_file)
    s.eq("load from %s: stderr is quiet" % label, err, "")
    if isinstance(cfg, dict):
        p = cfg["project"]
        s.eq("load from %s: the repo's checks" % label, p["checks"], ["echo a-check"])
        s.eq("load from %s: the repo's checks_quick" % label, p["checks_quick"], ["echo a-quick"])
        s.eq("load from %s: the repo's setup" % label, p["worktree_setup"], ["echo a-setup"])
        s.eq("load from %s: the repo's protected paths" % label, p["protected_paths"], ["src/guarded/**"])
        s.eq("load from %s: the repo's default branch" % label, p["default_branch"], "trunk")
        s.eq("load from %s: the workspace's name" % label, p["name"], "wsname")
        s.eq("load from %s: main_checkout is the workspace" % label, p["main_checkout"], ws)
        s.eq("load from %s: the workspace's Linear project" % label, p["linear_project"], "ws-linear")
cfg, _ = load(c)
if isinstance(cfg, dict):  # an entry that leaves a key out gets fwx's default, never the workspace's value
    for key in ("checks", "checks_quick", "worktree_setup", "protected_paths"):
        s.eq("repo c leaves %s out: the default, not the workspace's" % key, cfg["project"][key], [])
    s.eq("repo c leaves default_branch out: the default", cfg["project"]["default_branch"], config.DEFAULTS["project"]["default_branch"])
else:
    s.ok("load from repo c", False, str(cfg))
for label, cwd in (("the workspace", ws), ("a worktree of the workspace", ws_wt)):
    cfg, _ = load(cwd)
    if isinstance(cfg, dict):
        p = cfg["project"]
        s.eq("load from %s: its checks" % label, p["checks"], ["echo ws-check"])
        s.eq("load from %s: its checks_quick" % label, p["checks_quick"], ["echo ws-quick"])
        s.eq("load from %s: its setup" % label, p["worktree_setup"], ["echo ws-setup"])
        s.eq("load from %s: its protected paths" % label, p["protected_paths"], ["ws/**"])
        s.eq("load from %s: its default branch" % label, p["default_branch"], "master")
    else:
        s.ok("load from %s" % label, False, str(cfg))
for label, cwd, want in (("a worktree of repo a", a_wt, ["echo a-setup"]), ("repo a", a, ["echo a-setup"]),
                         ("repo c, which names no setup, never the workspace's", c, []),
                         ("the workspace", ws, ["echo ws-setup"]), ("a worktree of the workspace", ws_wt, ["echo ws-setup"]),
                         ("an undeclared repo (its own file is missing)", b, [])):
    try:
        got = config.setup_commands(cwd)
    except config.ConfigError as e:
        got = e
    s.eq("setup_commands from %s" % label, got, want)
# a repo that has a file of its own is its own project: never re-homed, even when the workspace declares it
helpers.write(a, ".claude/fwx.json", json.dumps({"schema": 1, "project": {"name": "own", "checks": ["echo own"]}}))
s.eq("a repo with its own file is its own home", config.main_checkout(a), a)
s.eq("a repo with its own file keeps its own state folder", fwx_dir(a), os.path.join(a, ".git", "fwx"))
cfg, _ = load(a)
s.eq("a repo with its own file: its own checks", cfg["project"]["checks"] if isinstance(cfg, dict) else cfg, ["echo own"])
os.remove(os.path.join(a, ".claude", "fwx.json"))

# a `repos` entry is checked where it is read, and the message names the key
for label, entry, needle in (("a path outside the workspace", {"path": "../elsewhere"}, "project.repos.a.path"),
                             ("an absolute path", {"path": ws}, "project.repos.a.path"),
                             ("a path that is the workspace itself", {"path": "."}, "project.repos.a.path"),
                             ("a missing path", {"path": "nosuch"}, "project.repos.a.path"),
                             ("a path that is no string", {"path": 3}, "project.repos.a.path"),
                             ("no path", {"checks": []}, "project.repos.a.path"),
                             ("checks that is a string", {"path": "a", "checks": "make"}, "project.repos.a.checks"),
                             ("a setup that is a string", {"path": "a", "worktree_setup": "make"}, "project.repos.a.worktree_setup"),
                             ("an entry that is no table", "a", "project.repos.a")):
    put(ws, {"schema": 1, "project": {"repos": {"a": entry}}})
    for where, cwd in (("the workspace", ws), ("repo a", a_wt)):
        cfg, _ = load(cwd)
        if s.ok("%s, load from %s, is a ConfigError" % (label, where), isinstance(cfg, config.ConfigError), "load accepted it"):
            s.ok("%s, load from %s: the message names %s" % (label, where, needle), needle in str(cfg), "message: %s" % cfg)
    try:
        config.setup_commands(a_wt)
        s.ok("%s: setup_commands from repo a raises" % label, False, "returned")
    except config.ConfigError as e:
        s.ok("%s: setup_commands from repo a raises, naming %s" % (label, needle), needle in str(e), "message: %s" % e)
put(ws, {"schema": 1, "project": {"repos": "a"}})
cfg, _ = load(ws)
s.ok("repos that is no table is a ConfigError naming project.repos", isinstance(cfg, config.ConfigError) and "project.repos" in str(cfg), str(cfg))
put(ws, {"schema": 1, "project": {"repos": {"a": {"path": "a", "checks": ["x"]}}}})
s.eq("a file that declares nothing named a: the repo b is still its own home", config.main_checkout(b), b)
s.ok("repos is part of the defaults", config.DEFAULTS["project"].get("repos") == {}, "got %r" % config.DEFAULTS["project"].get("repos"))

# A file that is not UTF-8 is an UnreadableFile (it raised UnicodeDecodeError, a traceback in `fwx session --json`), and an explicit
# `"repos": null` reads as no repos (it reached plan_form as None).
# Seen red before the fix:
#   FAIL: a non-UTF-8 file: load raises UnreadableFile: UnicodeDecodeError: 'utf-8' codec can't decode byte 0xff in position 0: invalid start byte
#   FAIL: a non-UTF-8 file: setup_commands raises UnreadableFile: UnicodeDecodeError: 'utf-8' codec can't decode byte 0xff in position 0: invalid start byte
#   FAIL: "repos": null is normalized to {}: got None, want {}
ws2 = os.path.realpath(helpers.toy_repo())
os.makedirs(os.path.join(ws2, ".claude"), exist_ok=True)
with open(os.path.join(ws2, ".claude", "fwx.json"), "wb") as f:
    f.write(b"\xff\xfe{}")
for label, call in (("load", lambda: config.load(cwd=ws2)), ("setup_commands", lambda: config.setup_commands(ws2))):
    try:
        call()
        s.ok("a non-UTF-8 file: %s raises UnreadableFile" % label, False, "returned")
    except config.UnreadableFile:
        s.ok("a non-UTF-8 file: %s raises UnreadableFile" % label, True)
    except Exception as e:  # noqa: BLE001 - the failure under test is any other type
        s.ok("a non-UTF-8 file: %s raises UnreadableFile" % label, False, "%s: %s" % (type(e).__name__, e))
put(ws2, {"schema": 1, "project": {"repos": None}})
cfg, _ = load(ws2)
s.eq('"repos": null is normalized to {}', cfg["project"].get("repos", "<absent>") if isinstance(cfg, dict) else cfg, {})

# --- project.app_run: how the UI walk starts and stops the app; None by default, and a file's object is loaded unchanged.
# Seen red on config.py without the key: FAIL: DEFAULTS project.app_run is None: missing
tdir = helpers.toy_repo()
cfg, _ = load(tdir)
s.eq("DEFAULTS project.app_run is None", cfg["project"].get("app_run", "missing") if isinstance(cfg, dict) else cfg, None)
APP = {"up": "make up", "run": "", "down": "make down", "url": "http://localhost:3000", "login": "make login",
       "ready": "Dashboard", "ready_timeout_s": 45}
put(tdir, {"schema": 1, "project": {"app_run": APP}})
cfg, _ = load(tdir)
s.eq("a file's project.app_run is loaded unchanged", cfg["project"].get("app_run", "missing") if isinstance(cfg, dict) else cfg, APP)

# --- config.team(): only project.team is read, so a bad value elsewhere (check_timeout_s 0) or an unreadable file never stops `phase new`.
# Seen red before config.team existed: FAIL: team(): AttributeError: module 'fwx.config' has no attribute 'team' (each case below)
def team_of(ws):
    try:
        return config.team(ws)
    except Exception as e:  # noqa: BLE001 - the failure under test is any exception
        return "%s: %s" % (type(e).__name__, e)

tdir = helpers.toy_repo()
s.eq("team(): no file is False", team_of(tdir), False)
put(tdir, {"schema": 1, "project": {"team": True}})
s.eq("team(): true is read", team_of(tdir), True)
put(tdir, {"schema": 1, "project": {"team": True, "check_timeout_s": 0}})
s.eq("team(): a bad check_timeout_s does not stop it", team_of(tdir), True)
put(tdir, {"schema": 1, "project": {"team": "yes"}})
s.ok("team(): a non-boolean team is a ConfigError naming project.team", "project.team" in str(team_of(tdir)) and "ConfigError" in str(team_of(tdir)), team_of(tdir))
with open(os.path.join(tdir, ".claude", "fwx.json"), "w") as f:
    f.write("{not json")
s.eq("team(): a file that is no JSON is False, as before the key existed", team_of(tdir), False)

# --- project.docs_branch: false unless the file says true; a boolean, needs team true, refused beside default_branch_protected true
# Seen red before the code: FAIL: project.docs_branch default: got 'missing', want False
tdir = helpers.toy_repo()
cfg, _ = load(tdir)
s.eq("project.docs_branch default", cfg["project"].get("docs_branch", "missing") if isinstance(cfg, dict) else cfg, False)
put(tdir, {"schema": 1, "project": {"team": True, "docs_branch": True}})
cfg, _ = load(tdir)
s.eq("project.docs_branch true is read", cfg["project"].get("docs_branch", "missing") if isinstance(cfg, dict) else cfg, True)
for label, value in (("a string", "true"), ("1", 1), ("null", None), ("a list", [True])):
    put(tdir, {"schema": 1, "project": {"team": True, "docs_branch": value}})
    refuses("project.docs_branch %s" % label, tdir, "project.docs_branch")
put(tdir, {"schema": 1, "project": {"docs_branch": True}})
refuses("project.docs_branch true without team", tdir, "project.team")
put(tdir, {"schema": 1, "project": {"team": False, "docs_branch": True}})
refuses("project.docs_branch true with team false", tdir, "project.team")
put(tdir, {"schema": 1, "project": {"team": True, "docs_branch": True, "default_branch_protected": True}})
refuses("project.docs_branch beside default_branch_protected", tdir, "default_branch_protected")
refuses("project.docs_branch beside default_branch_protected names both", tdir, "project.docs_branch")
put(tdir, {"schema": 1, "project": {"team": True, "docs_branch": False, "default_branch_protected": True}})
cfg, _ = load(tdir)
s.eq("docs_branch false beside default_branch_protected is fine", cfg["project"].get("docs_branch", "missing") if isinstance(cfg, dict) else cfg, False)

# --- config.docs_branch(): only docs_branch and team are read, so a bad check_timeout_s never stops it.
# Seen red before it existed: FAIL: docs_branch(): AttributeError: module 'fwx.config' has no attribute 'docs_branch' (each case below)
def docs_branch_of(ws):
    try:
        return config.docs_branch(ws)
    except Exception as e:  # noqa: BLE001 - the failure under test is any exception
        return "%s: %s" % (type(e).__name__, e)

tdir = helpers.toy_repo()
s.eq("docs_branch(): no file is False", docs_branch_of(tdir), False)
put(tdir, {"schema": 1, "project": {"team": True, "docs_branch": True}})
s.eq("docs_branch(): true is read", docs_branch_of(tdir), True)
put(tdir, {"schema": 1, "project": {"team": True, "docs_branch": True, "check_timeout_s": 0}})
s.eq("docs_branch(): a bad check_timeout_s does not stop it", docs_branch_of(tdir), True)
put(tdir, {"schema": 1, "project": {"team": True}})
s.eq("docs_branch(): absent is False", docs_branch_of(tdir), False)
put(tdir, {"schema": 1, "project": {"team": True, "docs_branch": "yes"}})
s.ok("docs_branch(): a non-boolean is a ConfigError naming project.docs_branch", "project.docs_branch" in str(docs_branch_of(tdir)) and "ConfigError" in str(docs_branch_of(tdir)), docs_branch_of(tdir))
put(tdir, {"schema": 1, "project": {"docs_branch": True}})
s.ok("docs_branch(): true without team is a ConfigError naming project.team", "project.team" in str(docs_branch_of(tdir)) and "ConfigError" in str(docs_branch_of(tdir)), docs_branch_of(tdir))
put(tdir, {"schema": 1, "project": {"team": True, "docs_branch": True, "default_branch_protected": True}})
s.ok("docs_branch(): beside default_branch_protected is a ConfigError naming both", all(x in str(docs_branch_of(tdir)) for x in ("default_branch_protected", "project.docs_branch", "ConfigError")), docs_branch_of(tdir))
with open(os.path.join(tdir, ".claude", "fwx.json"), "w") as f:
    f.write("{not json")
s.eq("docs_branch(): a file that is no JSON is False", docs_branch_of(tdir), False)

s.done()
