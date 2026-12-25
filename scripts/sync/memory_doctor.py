#!/usr/bin/env python3
"""memory_doctor.py — assert that memory actually works, per project, per agent.

WHY THIS EXISTS. Memory is the one subsystem on this machine that fails silently. Nothing
breaks, no error appears; the agent simply does not know what it knew yesterday. An
injection abort was found a day later by chance. A timeout was still
unaddressed a day after that. And a store was found that had been collecting
other projects' memories for four months while its own registry entry called it "read-only".

Every one of those was visible in a file on disk the whole time. Nobody was looking.

WHAT IT CHECKS, and why each one earns its place:

  codex-trust       Codex gates hooks behind a persisted trust hash. An entry in
                    [hooks.state] whose manifest no longer exists is a hook that will never
                    fire again, recorded as though it were healthy. No record at all is a warning
                    while `codex_harness` is true in config/plasma.json (plasma registers Codex
                    hooks, and Codex runs none until it trusts it) and normal while it is false
                    or absent (plasma registers none).
  codex-untrusted   The mirror image: a hook registered in the manifest with NO trust record
                    never fires at all. A freshly written one is legitimately untrusted until
                    the next Codex session approves it, so this warns rather than fails -- but
                    one that stays untrusted is a hook doing nothing, silently. That holds
                    while `codex_harness` is true; with it false or absent plasma registered
                    none of them, so they are another program's and a PASS line carries the
                    counts (untrusted, examined). A hooks.json that exists but does not
                    parse FAILs whatever `codex_harness` says: Codex loads none of its
                    hooks, and no next session fixes that.
  lite-*            A claude-mem-lite store: CLAUDE_MEM_DIR derived from the project name,
                    the directory present and writable, rows written, no session stuck
                    'active' (it breaks the next SessionStart), rows labelled for this
                    project, and the plugin actually enabled.

  hindsight-*       A project whose `memory` field names hindsight, on a machine where its client is staged
                    (~/.hindsight/coding-agents/dist/claude-hook.js): the two hook rows in its settings.local.json by exact
                    command (hindsight-hooks), `node` on PATH to run them (hindsight-node: the rows run node, and the user-scope
                    rows' ROW_NEEDS does not cover a project's), and one `GET <url>/health` inside the --hook budget
                    (hindsight-server). Where the client is not staged the project's line is NOT RUN, NOT ARMED naming the
                    install command: another machine runs that Hindsight.

  memory-one-backend  Always, also under --hook: each project has exactly one memory backend, the claude-mem-lite plugin in `plugins_keep`
                    or a `memory` field naming hindsight. None is a
                    WARN naming the project, silent once it is declared in config/memory-known-empty.json as
                    `<project>/memory-backend`; two (which that file cannot excuse) are a FAIL; a project file
                    that could not be read is a FAIL, and so is looking at none. A checkout whose projects grant no backend
                    (a fresh install) is NOT RUN.

claude-mem itself (thedotmack) was retired, and its per-store checks
(store-*, claude-env, codex-mcp, codex-hook-env, capture-agrees, --mcp) went with it. Its
stores were moved out of the checkout to ~/archive/forge-claude-mem.

THE KNOWN BACKLOG IS NOT NOISE. Some stores are empty today by history rather than by fault
(once, nine). A gate that prints the same nine failures at every session start trains the
reader to stop reading it -- the exact failure this tool exists to prevent. So known entries
live in config/memory-known-empty.json with a reason and a date, are silent in --hook mode,
and are listed separately in full output. A known entry that has STOPPED failing is itself
reported, so the backlog cannot quietly rot.

IT NEVER WRITES A MEMORY. Every check here is a read or a stat.

    python3 scripts/sync/memory_doctor.py
    python3 scripts/sync/memory_doctor.py --project plasma --verbose
    python3 scripts/sync/memory_doctor.py --all          # ignore the backlog, show everything

Exits 1 on any unexpected failure (the count is printed), 0 otherwise. Known-backlog entries
and warnings do not fail.
"""
import os, sys
# Run as `python <this file>` the script's own folder is first on sys.path, so a stdlib-named file beside it would run in place of the stdlib's.
# `plasma` is loaded by path from ROOT: neither ROOT nor a `plasma` elsewhere on sys.path is ever imported.
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
if __name__ == "__main__":
    sys.path[:] = [p for p in sys.path if not (p and os.path.realpath(p) == os.path.dirname(os.path.realpath(__file__)))]
if "plasma" not in sys.modules:
    import importlib.util
    _spec = importlib.util.spec_from_file_location("plasma", os.path.join(ROOT, "plasma", "__init__.py"), submodule_search_locations=[os.path.join(ROOT, "plasma")])
    sys.modules["plasma"] = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(sys.modules["plasma"])
import argparse  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import sqlite3  # noqa: E402
import tomllib  # noqa: E402

import urllib.error  # noqa: E402
import urllib.request  # noqa: E402

from plasma import lib, memory, sysutil  # noqa: E402
HOME = lib.HOME
KNOWN = os.path.join(lib.STACK, "config", "memory-known-empty.json")

# $CODEX_HOME, Codex's own convention for relocating its config: the gate can be aimed at a
# fixture without touching the live file, and it reads the file the generator writes.
CODEX_HOME = lib.CODEX_HOME
CODEX_USER_CONFIG = os.path.join(CODEX_HOME, "config.toml")

COLOR = {"PASS": "\033[32m", "FAIL": "\033[31m", "WARN": "\033[33m", "KNOWN": "\033[2m"}
DIM, OFF = "\033[2m", "\033[0m"
if not sys.stdout.isatty():
    COLOR = {k: "" for k in COLOR}
    DIM = OFF = ""

QUIET = False        # --hook: say nothing per check, speak only if something is unexpected
SHOW_ALL = False     # --all: treat the declared backlog as ordinary failures

fails: list[str] = []
warns: list[str] = []
backlog: list[str] = []      # failures declared in config/memory-known-empty.json
known_map: dict[str, dict] = {}
known_still_failing: set[str] = set()
not_armed: list[bool] = []   # check_one_backend found no project granting a backend: the run looked at no memory
looked: list[str] = []       # the projects whose memory was really looked at (a Hindsight project with no client staged is not one)
unstaged: list[str] = []     # the Hindsight projects that were NOT RUN for want of the client


def emit(level: str, name: str, detail: str) -> None:
    if not QUIET:
        print("  %s%-5s%s %-18s %s"
              % (COLOR[level], level, OFF, name, (DIM + detail + OFF) if detail else ""))


def check(scope: str, name: str, ok: bool, detail: str = "", declarable: bool = True) -> bool:
    """Record and print one check. A failed check is the whole point of the script. `declarable` False: config/memory-known-empty.json
    cannot excuse this failure (a project declared empty that has two backends)."""
    key = "%s/%s" % (scope, name)
    if ok:
        emit("PASS", name, detail)
        return True
    if key in known_map and declarable and not SHOW_ALL:
        known_still_failing.add(key)
        entry = known_map[key]
        emit("KNOWN", name, "%s — known since %s: %s"
             % (detail, entry.get("since", "?"), entry.get("why", "no reason recorded")))
        backlog.append("%s: %s" % (key, detail or "no detail"))
        return False
    emit("FAIL", name, detail)
    fails.append("%s: %s" % (key, detail or "no detail"))
    return False


def warn(scope: str, name: str, detail: str) -> None:
    emit("WARN", name, detail)
    warns.append("%s/%s: %s" % (scope, name, detail))


def note(text: str) -> None:
    if not QUIET:
        print("  %s%s%s" % (DIM, text, OFF))


def short(path: str) -> str:
    return path.replace(ROOT, "").replace(HOME, "~")


# --------------------------------------------------------------------------- codex config

def load_toml(path: str) -> dict:
    """Parse a Codex config. tomllib, not a regex: plasma/mcp.py already depends on
    tomllib unconditionally to validate this same file, and it writes array values
    (`args = [...]`) that no flat key = "value" scanner can read."""
    try:
        with open(path, "rb") as f:
            return tomllib.load(f)
    except (OSError, tomllib.TOMLDecodeError):
        return {}


# Codex normalises the manifest's CamelCase event names into snake_case for its trust keys.
CODEX_EVENT_KEY = {"SessionStart": "session_start", "UserPromptSubmit": "user_prompt_submit",
                   "PreToolUse": "pre_tool_use", "PostToolUse": "post_tool_use",
                   "Stop": "stop", "SessionEnd": "session_end", "PreCompact": "pre_compact"}


def codex_untrusted_hooks(config_path: str, manifest_path: str) -> tuple[list[str], int, str | None]:
    """Hooks registered in a manifest that carry no trust record, so they never fire.

    Codex keys a trust record as "<manifest>:<event>:<group index>:<hook index>". A hook with
    no record is not an error -- a newly written one is untrusted until the next Codex session
    approves it -- but one that stays untrusted is a hook that silently does nothing, which is
    the whole class of failure this gate exists for.

    Returns (untrusted, hooks examined, why the manifest is unreadable or None). A missing
    manifest is no hooks. One that exists but does not parse, or is not a JSON object, is
    unreadable: until round 7 (S2) load_json turned it into {}, no hook was examined, and the
    caller PASSed "every registered hook is trusted" on the one input where none can fire.
    lexists, not exists: a dangling link is a manifest Codex cannot open either, and
    lib.read_owned would call it missing. A manifest with any entry of the wrong shape is
    unreadable too (lib.hook_entries counts them): the hooks around it cannot be trusted to be
    the ones Codex loads.
    """
    if not os.path.lexists(manifest_path):
        return [], 0, None
    try:
        with open(manifest_path) as f:
            manifest = json.load(f)
    except (OSError, ValueError) as e:
        return [], 0, "%s: %s" % (type(e).__name__, e)
    if not isinstance(manifest, dict):
        return [], 0, "the top level is %s, not an object" % type(manifest).__name__
    state = (load_toml(config_path).get("hooks") or {}).get("state") or {}
    entries, malformed = lib.hook_entries(manifest)
    if malformed:
        return [], 0, "%d entr%s of the wrong shape" % (malformed, "y" if malformed == 1 else "ies")
    out = []
    for event, gi, hi, hook in entries:
        key = "%s:%s:%d:%d" % (manifest_path, CODEX_EVENT_KEY.get(event, event), gi, hi)
        if key not in state:
            cmd = hook.get("command")
            out.append("%s %s" % (event, (cmd if isinstance(cmd, str) else "")[:70]))
    return out, len(entries), None


def codex_trusted_hook_sources(path: str) -> list[str]:
    """Every trust record in [hooks.state], reduced to the manifest it points at."""
    state = (load_toml(path).get("hooks") or {}).get("state") or {}
    out = set()
    for raw in state:
        # Trailing ":<event>:<i>:<j>" is the hook's position, not part of the source.
        parts = raw.rsplit(":", 3)
        out.add(parts[0] if len(parts) == 4 else raw)
    return sorted(out)


def resolve_codex_hook_source(src: str) -> str | None:
    """Turn a trust-record source into a path on disk, or None if it cannot be resolved.

    Two shapes exist: an absolute path, and "<plugin>@<marketplace>:<relative path>". The
    plugin form walks versions newest-first rather than taking the newest outright, because
    an update can drop a file that an older version still has and the record still names.
    """
    if src.startswith("/") or re.match(r"^[A-Za-z]:[\\/]", src):  # a POSIX or a Windows absolute path, either slash
        return src if os.path.exists(src) else None
    m = re.match(r"^([^@]+)@([^:]+):(.+)$", src)
    if not m:
        return None
    plugin, marketplace, rel = m.groups()
    base = os.path.join(CODEX_HOME, "plugins", "cache", marketplace, plugin)
    if not os.path.isdir(base):
        return None
    versions = sorted(os.listdir(base),
                      key=lambda v: [int(x) if x.isdigit() else x
                                     for x in re.split(r"(\d+)", v)])
    for v in reversed(versions):
        cand = os.path.join(base, v, rel)
        if os.path.exists(cand):
            return cand
    return None


def backends_of(prof: dict) -> list[str]:
    """The memory backends a project file grants, in a fixed order."""
    out = []
    if memory.LITE_PLUGIN in (prof.get("plugins_keep") or []):
        out.append("claude-mem-lite")
    if memory.hindsight_of(prof):
        out.append(memory.HINDSIGHT)
    return out


def check_one_backend(projects: list, unreadable: list, armed: bool) -> None:
    """Each project has at most one memory backend. Two are a FAIL, none is a WARN: a project may have no memory, and one that lost its own
    is named. The row that always prints says how many were looked at. A project file that could not be read is
    a FAIL (its backend was not looked at), and so is looking at none of them.

    `armed`: whether this checkout uses memory at all (some project grants a backend). A stranger's fresh checkout has one
    starter project with none, `plasma init` runs this
    doctor on it and it must pass: that is NOT RUN, NOT ARMED, not a FAIL."""
    if not armed:
        not_armed.append(True)
        return note("memory-one-backend -> NOT RUN, NOT ARMED: no project "
                    "grants a backend, so there is nothing to look at")
    good = declared = bare = failing = 0
    for name, prof in projects:
        have = backends_of(prof)
        if len(have) == 1:
            good += 1
            continue
        if have:  # two memories write the same session twice and answer from either: never declarable as known-empty
            check(name, "memory-backend", False, "%s has two memory backends (%s): keep one" % (name, " and ".join(have)), declarable=False)
            failing += 1
            continue
        why = ("%s has no memory backend, so it remembers nothing between sessions: fine if you want that (%s/memory-backend in "
               "config/memory-known-empty.json silences this line), else list claude-mem-lite in `plugins_keep` or name hindsight in a `memory` field"
               % (name, name))
        if "%s/memory-backend" % name in known_map and not SHOW_ALL:
            check(name, "memory-backend", False, why)  # prints it as KNOWN
            declared += 1
        else:
            warn(name, "memory-backend", why)
            bare += 1
    detail = ("%d project(s) examined, %d with a backend" % (len(projects), good)) if projects \
        else "0 project(s) examined: a check that saw nothing is not a pass"
    if declared:
        detail += ", %d declared in config/memory-known-empty.json" % declared
    if bare:
        detail += ", %d without one" % bare
    if failing:
        detail += ", %d failing (their lines are above)" % failing
    if unreadable:
        detail += "; %d project file(s) could not be read: %s" % (len(unreadable), ", ".join(n for n, _ in unreadable))
    check("machine", "memory-one-backend", bool(projects) and not unreadable and not failing, detail)


# ------------------------------------------------------------------------------ one project

def check_project(name: str, prof: dict) -> None:
    ppath = prof.get("project_path", "")
    settings_path = os.path.join(ppath, ".claude", "settings.local.json")
    try:
        settings_local = lib.read_owned(settings_path)
    except lib.Unreadable as e:
        check(name, "settings-local", False, str(e))
        return

    # ---------------------------------------------------------------- claude-mem-lite
    # A plugin rather than a registry server, so there is no registry entry to compare
    # against: the project opting in IS the grant, and the only outside input is where the
    # database goes. The failure this catches is the loudest-quiet one in the package --
    # CLAUDE_MEM_DIR unset resolves to the single shared default at ~/.claude-mem-lite and
    # every project's memory silently lands in one file together.
    lite_on = (prof.get("plugins_keep") or [])
    if memory.LITE_PLUGIN in lite_on:
        shared = prof.get("memory_lite_store") is not None
        want = os.path.join(memory.LITE_ROOT, memory.lite_store_name(prof, name) or name)
        got = (settings_local.get("env") or {}).get("CLAUDE_MEM_DIR")
        if check(name, "lite-env", got == want,
                 short(want) if got == want
                 else "settings.local.json says %r, the project name says %r" % (got, want)):
            here = os.path.isdir(want)
            if check(name, "lite-dir-exists", here,
                     short(want) if here else "no directory at " + short(want)):
                w = os.access(want, os.W_OK)
                check(name, "lite-dir-writable", w,
                      short(want) if w else "not writable: " + short(want))
                db = os.path.join(want, "claude-mem-lite.db")
                rows = None
                if os.path.exists(db):
                    try:
                        con = sqlite3.connect("file:%s?mode=ro" % db, uri=True)
                        rows = con.execute("select count(*) from observations").fetchone()[0]
                        con.close()
                    except Exception as e:
                        rows = str(e)
                check(name, "lite-store-has-rows", isinstance(rows, int) and rows > 0,
                      "%d observations" % rows if isinstance(rows, int)
                      else "no claude-mem-lite.db yet — nothing has been written"
                      if rows is None else str(rows))
                # And that those rows answer to the name the plugin will ask for. lite derives
                # the label from the directory as `<parent>--<basename>`; claude-mem used its
                # own project name. A store seeded from claude-mem therefore holds its history
                # under one label while every new row arrives under another, and the
                # project-scoped surfaces see only the new ones -- measured on plasma's store,
                # `recent` answered "No recent observations (Projects--plasma)" with 1,901 rows
                # in the file. Nothing errors, which is why it needs a check rather than a
                # reader. Only a store seeded from claude-mem can trip it, and claude-mem was retired
                # since; the repair, relabel_lite_project.py, was removed since
                # and is in git history.
                # A shared store holds rows labelled for every project that writes to it, so a
                # project that has not written yet has none under its own label: not a fault.
                if isinstance(rows, int) and rows and not shared:
                    pp = os.path.normpath(ppath).rstrip(os.sep)
                    clean = lambda x: "".join(c if c.isalnum() else "-" for c in x)
                    want_label = "%s--%s" % (clean(os.path.basename(os.path.dirname(pp))),
                                             clean(os.path.basename(pp)))
                    try:
                        con = sqlite3.connect("file:%s?mode=ro" % db, uri=True)
                        mine = con.execute("select count(*) from observations where project = ?",
                                           (want_label,)).fetchone()[0]
                        top = con.execute("select project, count(*) from observations "
                                          "group by 1 order by 2 desc limit 1").fetchone()
                        con.close()
                    except Exception as e:
                        mine, top = 0, (str(e)[:40], 0)
                    check(name, "lite-rows-are-labelled-for-this-project", mine > 0,
                          "%d of %d under %r" % (mine, rows, want_label) if mine
                          else "0 rows under %r — the store's rows say %r, so every "
                               "project-scoped read returns nothing (repair: "
                               "relabel_lite_project.py from git history: git log --all -- scripts/sync/relabel_lite_project.py)"
                               % (want_label, top[0] if top else "?"))
        plug = (settings_local.get("enabledPlugins", {}) or {}).get(memory.LITE_PLUGIN)
        installed = lib.read_json(os.path.join(lib.HOME, ".claude", "plugins", "installed_plugins.json"), quiet=True)
        have = isinstance(installed, dict) and memory.LITE_PLUGIN in (installed.get("plugins") or {})
        check(name, "lite-capture-agrees", plug is True and have,
              "store configured but the claude-mem-lite plugin is %r" % plug if plug is not True
              else "plugin enabled and installed" if have
              else "the plugin is enabled but not installed, so nothing is remembered -- run `claude plugin install %s`" % memory.LITE_PLUGIN)


# ------------------------------------------------------------------------------ hindsight

HEALTH_TIMEOUT_S = 5  # the --hook budget: one request, never more, so a dead server costs a session start at most this


def health(url: str) -> str | None:
    """None when `GET <url>/health` answers 2xx within the budget, else why not. Read-only, and direct: no proxy decides for a loopback address."""
    req = urllib.request.Request(url.rstrip("/") + "/health", method="GET")
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=HEALTH_TIMEOUT_S) as r:
            return None if 200 <= r.status < 300 else "answered %d" % r.status
    except urllib.error.HTTPError as e:
        return "answered %d" % e.code
    except (OSError, ValueError) as e:  # URLError, a refused connection and a timeout are OSErrors
        return "no answer (%s)" % (getattr(e, "reason", None) or e)


def check_hindsight(name: str, prof: dict) -> None:
    """A project's Hindsight: with the client staged on this machine, the two hook rows in its settings.local.json (by exact command),
    `node` to run them, and the server answering /health. Without the client the project's line is NOT RUN, NOT ARMED (the machine that runs
    it is another one), neither a PASS nor a FAIL. It never writes a memory."""
    url = memory.hindsight_of(prof)["url"]
    if not memory.client_staged():
        unstaged.append(name)
        return note("%s: hindsight checks -> %sthe client is not staged on this machine, so nothing was looked at -- run `%s`, %s"
                    % (name, lib.NOT_ARMED, memory.HINDSIGHT_INSTALL, memory.HINDSIGHT_NEXT))
    looked.append(name)
    if not sysutil.find_program("node"):
        check(name, "hindsight-node", False, "the Hindsight hook rows run `node`, which is on no PATH folder -- install it")
        return
    try:
        entries, bad = lib.hook_entries(lib.read_owned(os.path.join(prof["project_path"], ".claude", "settings.local.json")))
    except lib.Unreadable as e:
        check(name, "settings-local", False, str(e))
        return
    have = {(event, lib.hook_line(h)) for event, _, _, h in entries}
    missing = [script for event, script, _, line in memory.hindsight_hooks() if (event, line) not in have]
    check(name, "hindsight-hooks", not missing, "both rows are in settings.local.json" if not missing
          else "no row for %s in settings.local.json -- run plasma sync --apply %s" % (" and ".join(missing), name))
    why = health(url)
    check(name, "hindsight-server", why is None, "GET %s/health answered" % url.rstrip("/") if why is None else "GET %s/health: %s" % (url.rstrip("/"), why))


# ------------------------------------------------------------------------------------ main

def main() -> int:
    global QUIET, SHOW_ALL

    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--project", help="check only this project")
    ap.add_argument("--verbose", action="store_true", help="show projects with no memory too")
    ap.add_argument("--all", action="store_true", dest="show_all",
                    help="treat the declared backlog as ordinary failures")
    ap.add_argument("--hook", action="store_true",
                    help="SessionStart mode: print only unexpected failures, say nothing "
                         "when clean, and always exit 0 so a sick store never blocks a session")
    args = ap.parse_args()

    QUIET, SHOW_ALL = args.hook, args.show_all
    try:
        doc = lib.read_owned(KNOWN)
        known = doc.get("known", {})
        if not isinstance(known, dict):
            raise lib.Unreadable(KNOWN, "`known` is %s, not an object" % type(known).__name__)
        known_map.update(known)
        outside = sorted(k for k in doc if "/" in k)
        if outside:
            raise lib.Unreadable(KNOWN, '%s: not under `known`, so not read; the shape is {"known": {"NAME/memory-backend": {"why": "...", "since": "..."}}}'
                                 % ", ".join(outside))
    except lib.Unreadable as e:
        check("machine", "known-empty", False, str(e))

    # Through lib, like every other project reader: a project that is not an object or carries a
    # field of the wrong type is skipped instead of raising AttributeError here (`[1]`) or being
    # substring-matched. Skipped from the per-project
    # checks, but not silently: check_one_backend names every skipped file in a FAIL, also under
    # --hook (a project whose backend nobody looked at is not a pass).
    skipped_files: list = []
    every_project = lib.projects(skipped_files)
    if lib.is_bots(every_project.get(args.project, {})):
        if not QUIET:
            print("%s%s is a bots file, which has no memory of its own" % (lib.NOT_ARMED, args.project))
        return 0
    every_project = {n: p for n, p in every_project.items() if not lib.is_bots(p)}
    projects = [(n, p) for n, p in every_project.items() if not args.project or n == args.project]

    if args.project and not projects:
        print("no project named %r under %s" % (args.project, lib.PROJECTS))
        return 1

    for name, prof in projects:
        # claude-mem-lite grants nothing in `servers` -- it is a plugin, and the project
        # listing it IS the grant. Without this a lite-only project (the vault) was skipped
        # entirely and its checks never ran, which looked exactly like passing. A project's Hindsight is its `memory` field.
        has_lite = memory.LITE_PLUGIN in (prof.get("plugins_keep") or [])
        has_hindsight = memory.hindsight_of(prof) is not None
        if not (has_lite or has_hindsight):
            if args.verbose:
                print("\n== %s ==" % name)
                note("no memory server granted")
            continue
        if not QUIET:
            print("\n== %s ==" % name)
        ppath = prof.get("project_path")
        if not (isinstance(ppath, str) and ppath):
            # lib.projects accepts a project file without `project_path`; the settings checks would read the directory the
            # doctor happens to run in and report on another project.
            check(name, "project-path", False, "%s has no project_path in its project file, so its settings.local.json was not "
                  "looked at" % name)
            continue
        if lib.not_here(prof):  # the shared config's project of another machine: no settings here to read
            note("%s is not on this machine (no folder at %s), so its settings.local.json was not looked at" % (name, short(ppath)))
            continue
        if has_lite:
            check_project(name, prof)
            looked.append(name)
        if has_hindsight:
            check_hindsight(name, prof)

    # Whatever is switched on, and under --hook too: a profile with no memory or with two is wrong in every mode.
    if not QUIET:
        print("\n== memory backends ==")
    unreadable = [] if args.project else skipped_files
    # An unreadable project file in scope arms the row too: it may be the one that grants a backend, and "a fresh checkout" is a
    # checkout whose files were all read.
    check_one_backend(projects, unreadable, bool(unreadable)
                      or any(backends_of(p) for p in every_project.values()))

    # ------------------------------------------------------------------ machine-wide checks
    if not QUIET:
        print("\n== machine ==")

    # An integration that is off in config/plasma.json is not checked: its files are not written, so
    # their absence is not a finding. Said once, as the sync's NOT RUN, NOT ARMED lines say it.
    if lib.on("codex"):
        trusted = codex_trusted_hook_sources(CODEX_USER_CONFIG)
        if not trusted:
            if lib.codex_harness():  # plasma registers Codex hooks, and none is trusted yet
                warn("machine", "codex-trust", "no hook trust records in " + CODEX_USER_CONFIG)
            else:  # normal: plasma registers no Codex hook, so this is a line and not a warning
                check("machine", "codex-trust", True, "no hook trust records in %s (0 examined)" % CODEX_USER_CONFIG)
        for src in trusted:
            resolved = resolve_codex_hook_source(src)
            check("machine", "codex-trust", resolved is not None,
                  src if resolved is not None
                  else "%s — trusted but the manifest is gone, so the hook can never fire" % src)

        manifest = os.path.join(CODEX_HOME, "hooks.json")
        untrusted, examined, unreadable = codex_untrusted_hooks(CODEX_USER_CONFIG, manifest)
        if unreadable:
            check("machine", "codex-untrusted", False,
                  "hooks.json unreadable (%s), so Codex loads none of its hooks: %s"
                  % (short(manifest), unreadable))
        elif untrusted and lib.codex_harness():  # plasma registered them, and none fires until trusted
            warn("machine", "codex-untrusted",
                 "%d hook(s) registered with no trust record, so they do not fire until the next "
                 "Codex session approves them: %s" % (len(untrusted), "; ".join(untrusted)))
        elif untrusted:  # normal: plasma registers no Codex hook, so these are another program's
            check("machine", "codex-untrusted", True,
                  "%d hook(s) registered with no trust record, none of them plasma's with codex_harness off "
                  "(%d examined): %s" % (len(untrusted), examined, "; ".join(untrusted)))
        else:
            check("machine", "codex-untrusted", True,
                  "every registered hook is trusted (%d examined)" % examined)
    else:
        note("codex checks -> NOT RUN, NOT ARMED: codex is off in config/plasma.json")

    # A declared backlog entry that stopped failing is a stale declaration. Reporting it is
    # what stops config/memory-known-empty.json from outliving its reasons. Only meaningful
    # on a full sweep -- a --project run never visits the other entries.
    # --all deliberately routes every known entry through the FAIL path, so nothing is ever
    # recorded as still-failing and every entry would look stale. Skip the report there.
    stale_known = [] if (args.project or SHOW_ALL) else sorted(set(known_map) - known_still_failing)

    if fails or warns or stale_known or (backlog and not QUIET):
        if QUIET:
            print("memory_doctor: %d unexpected failure(s), %d warning(s), "
                  "%d stale backlog entr(ies) — %s for detail"
                  % (len(fails), len(warns), len(stale_known), memory.doctor_command()))
        else:
            print()
        for f in fails:
            print("%sFAIL%s  %s" % (COLOR["FAIL"], OFF, f))
        for w in warns:
            print("%sWARN%s  %s" % (COLOR["WARN"], OFF, w))
        for k in stale_known:
            print("%sSTALE%s %s no longer fails — drop it from %s"
                  % (COLOR["WARN"], OFF, k, short(KNOWN)))
        if not QUIET:
            for b in backlog:
                print("%sKNOWN%s %s" % (COLOR["KNOWN"], OFF, b))

    if not QUIET:
        counts = "%d unexpected failure(s), %d warning(s), %d known." % (len(fails), len(warns), len(backlog))
        # The last line is the one `plasma doctor` shows as the memory row: a run that looked at no memory says so (rule 4).
        # Also a Hindsight project with no client staged, when no other project's memory was looked at: that row looked at nothing either.
        if not_armed and not fails:
            print("%sno project grants a memory backend, so none was looked at (%s)" % (lib.NOT_ARMED, counts))
        elif unstaged and not looked and not fails:
            print("%sthe Hindsight client is not staged on this machine, so no memory was looked at (%s)" % (lib.NOT_ARMED, counts))
        else:
            print(counts)

    # --hook always returns 0: a sick store must not stop a session from starting.
    # 0/1, not the count: an exit status is taken modulo 256, so 256 failures would read as 0.
    return 1 if fails and not QUIET else 0


if __name__ == "__main__":
    sys.exit(main())
