"""Generate per-agent / per-project MCP config from the canonical source in plasma, in a fixed order.

agent_config() is what scripts/sync/sync_agent_config.py runs. Each step lives in its component
(mcp, memory, skills, hooks) and this module holds only the sequence: the sequence is the output,
and the output is an API (plasma/cli.py's CHANGED greps it).

It writes for Claude Code and Codex (Antigravity/Gemini support was removed).

Source of truth:
  config/mcp-registry.json    -- one def per server, secret env as ${VAR}
  credentials/secrets.json    -- the only place real tokens live (git-ignored)
  config/projects/*.claude.json -- which server/skill/plugin subset each project gets

Targets written:
  ~/.claude.json  projects["<forward-slash path>"].mcpServers (+ enable flags)
  <project>/.claude/settings.local.json  (plugin/skill overrides, env)
  <project>/.codex/config.toml  (the same servers, for Codex, with codex_harness true; false takes plasma's out)
  <project>/.agents/skills/<name>  (links to the project's .claude/skills, for Codex)
  <project>/.gitignore  (the .codex/ and .agents/ lines, before either is written)
  ~/.claude/settings.json  (user-scope hooks and defaults)
  ~/.codex/hooks.json  (the same hooks, for Codex, with codex_harness true; false takes plasma's out; $CODEX_HOME when set)
  data/memory-lite/<project>  (each project's claude-mem-lite store directory)
  ~/.claude/plugins/known_marketplaces.json  (one `claude plugin marketplace add` per listed plugin that Claude Code loads and the
    registry lacks, run in a temporary folder; a registration is never removed)

Default = DRY RUN (prints what would change). Pass --apply to write.
Writes are atomic (temp -> replace) with a one-time .bak backup. Idempotent.

Invariants (from a split-brain bug):
  * Claude project key is ALWAYS the forward-slash real path (mcp.project_key); never create a backslash dup.
  * Never emit a server whose secret resolves empty -> abort that server, warn loudly.
  * The agents of a project never write in plasma: every project but plasma's own gets `permissions.deny` rules
    (Edit) on the stack, the machine folder and the engine checkout (plasma_deny).
  * claude-mem-lite's store dir is DERIVED from the project name -- see plasma/memory.py.
    claude-mem itself (thedotmack) was retired; RETIRED_MEMORY refuses a project
    that still grants it.
"""
import collections
import contextlib
import os
import sys

from plasma import adapters, lib, mcp, memory, plugins, skills, sysutil, world as worlds

CFG = os.path.join(lib.STACK, "config")

# The agents of a project do not write in plasma's homes: the stack `~/stack` (lib.STACK), the machine folder `~/.plasma` (lib.MACHINE) and
# the engine checkout, one `Edit` rule per home, never read from git (a new folder is covered at once). A deny beats any allow and the
# permission pattern cannot leave a folder out of itself (measured, tests/test_plasma_write_deny.py), so a project inside a home gets no rule
# for that home but one for each sibling along the way down to it, plus the names an agent session loads or runs (SENSITIVE_NAMES) even
# when absent: a one-level wildcard would refuse the project's own folder too (measured). Plasma's own project gets none; a project that is
# the stack (`stack`, the registered project whose path is `~/stack`) none for the stack.
PLASMA_PROJECT = "plasma"
# `Edit` alone: an Edit rule covers every built-in file-writing tool, and Claude Code 2.1.308 prints a warning at each session start for a
# `Write` rule ("never matches, use Edit"); with the Edit rules alone Write was denied too (tests/test_plasma_write_deny.py). It covers the
# built-in file tools only, never Bash: a shell write into a home is refused by the command guard (hooks/guard_tool_use.py, K4), which
# only a project with `command_guard` runs.
PLASMA_DENY_TOOLS = ("Edit",)
PLASMA_DENY_WHY = "agents of a project do not write in plasma"  # the file tools; a shell write is the command guard's
# (name, is a folder): what a session started in or below a folder loads or runs, and the secrets folder. Denied at each level from a
# home down to a project inside it whether or not it exists yet, since a name no rule names is writable.
SENSITIVE_NAMES = (("CLAUDE.md", False), ("CLAUDE.local.md", False), ("AGENTS.md", False), ("AGENTS.local.md", False),
                   ("AGENTS.override.md", False), (".mcp.json", False), (".claude", True), (".codex", True), (".agents", True),
                   ("mise.toml", False), (".envrc", False), ("credentials", True))
# What plasma keeps at the machine folder's root, denied there whether or not it exists yet (a fresh machine has no logs/ until the
# first run); the project's own ancestor is left out like any sibling. Not the data history's folder: the engine is losing every reader of it.
MACHINE_ROOT = (("state", True), ("data", True), ("logs", True), ("engine", True), ("plugins", True))


def _within(path, folder):
    """Whether `path` is `folder` or below it, both resolved and compared as sysutil.canonical spells them."""
    p, f = sysutil.canonical(os.path.realpath(path)), sysutil.canonical(os.path.realpath(folder))
    return p == f or p.startswith(f.rstrip("\\/") + os.sep)


def _denied_paths(home, ppath):
    """([(path, is a folder)], notes) a rule names for one home: the home itself when the project lies outside it; when the project
    lies inside it, at every level from the home down to the project each sibling there is (and each of SENSITIVE_NAMES that is not,
    and at the machine folder's root each of MACHINE_ROOT that is not), so the project's own folder (and what is below it) stays
    writable and the rest of the home does not. A level that cannot be listed gets the names that are not siblings and one `!` note."""
    root = os.path.realpath(home)
    if not _within(ppath, root):
        return [(home, True)], []
    parts = os.path.relpath(os.path.realpath(ppath), root).split(os.sep) if not sysutil.same(ppath, root) else []
    out, notes, cur, named = [], [], root, home  # `cur` is read, `named` is the spelling the rule carries (the link's when `home` is one)
    for i, part in enumerate(parts):
        always = SENSITIVE_NAMES + (MACHINE_ROOT if i == 0 and sysutil.same(home, lib.MACHINE) else ())
        try:
            have = {n: os.path.isdir(os.path.join(cur, n)) for n in os.listdir(cur)}
        except OSError as err:
            have = {}
            notes.append("   ! plasma write deny -> %s cannot be listed (%s) -- its siblings are left writable, the names a session loads are denied "
                         "and the other rules are written; fix its permissions" % (cur, err.strerror or err))
        names = dict(have, **{n: d for n, d in always if n not in have})
        out += [(os.path.join(named, n), names[n]) for n in sorted(names) if n != part]
        cur, named = os.path.join(cur, part), os.path.join(named, part)
    return out, notes


def own_project(name, prof):
    """Whether `prof` is Plasma's own project: by its name, or because its folder is the engine. A bots file never is, whatever its name."""
    return not lib.is_bots(prof) and (name == PLASMA_PROJECT or sysutil.same(prof.get("project_path") or os.curdir, lib.ROOT))


def plasma_deny(name, prof):
    """(rules, error, notes) for the project `name`: `<Tool>(//<home>/**)` for the stack, the machine folder and the engine checkout
    (`lib.STACK`, `lib.MACHINE`, `lib.ROOT`, read at call time; a home reached through a link gets a rule for each of its two paths;
    the engine only when no machine rule covers it), minus the exempt ones of the comment above. Plasma's own project (own_project)
    gets none, and so does a project whose folder does not exist. `error` is the `!` line of a home
    whose path no rule can name: nothing is written for the project. `notes` are the `!` lines of the siblings inside a home that
    no rule can name (a ')' in the name) and of the levels that cannot be listed: the other rules are written."""
    engine = os.path.realpath(lib.ROOT)
    ppath = prof.get("project_path") or ""
    if own_project(name, prof) or not os.path.isdir(ppath):
        # a project folder that is not there gets nothing: writing the file would make the folder and hide the `!` line
        # the codex step prints for it
        return [], None, []
    folders = []
    if not sysutil.same(ppath, lib.STACK):
        folders += lib.home_paths(lib.STACK)
    folders += lib.home_paths(lib.MACHINE)
    if not (_within(engine, lib.MACHINE) and not _within(ppath, lib.MACHINE)):  # the machine rule covers an engine inside it
        folders.append(engine)
    rules, notes = [], []
    for folder in dict.fromkeys(folders):
        try:
            sysutil.rule_path(folder)
        except ValueError as err:  # a ')' in a path ends a rule early: no rule form, say so
            return [], "   ! plasma write deny -> %s cannot be named in a deny rule (%s) -- nothing written for this project; move it" % (folder, err), []
    targets = []
    for folder in dict.fromkeys(folders):
        found, listing = _denied_paths(folder, ppath)
        targets += found
        notes += listing
    for target, is_dir in dict.fromkeys(targets):
        try:
            path = sysutil.rule_path(target)
        except ValueError as err:
            notes.append("   ! plasma write deny -> %s cannot be named in a deny rule (%s) -- left writable, the other rules are written; rename it" % (target, err))
            continue
        rules += ["%s(%s%s)" % (t, path, "/**" if is_dir else "") for t in PLASMA_DENY_TOOLS]
    return rules, None, list(dict.fromkeys(notes))


def with_plasma_deny(prof, rules):
    """`prof` with `rules` added to its `permissions.deny`, after what the project declares itself (as plugins.merge
    does for allow, so plasma/skills.py claims them item by item); `prof` itself with nothing to add."""
    if not rules:
        return prof
    cur = dict(prof.get("permissions") or {})
    have = cur.get("deny")
    cur["deny"] = list(dict.fromkeys((have if isinstance(have, list) else []) + rules))
    return dict(prof, permissions=cur)


# Tools denied natively in every managed project on Windows: Claude Code's PowerShell tool, so Claude uses Bash from Git for Windows,
# whose commands the guard reads (the owner's decision in phase 10: PowerShell is not parsed form by form). Measured on native
# Windows with Claude Code 2.1.335 (docs/harness-facts.md): with `PowerShell` in permissions.deny the session has no PowerShell tool.
WINDOWS_TOOL_DENY = ("PowerShell",)


def tool_deny(windows=None):
    """The tool rules settings_inputs adds to a project's deny list: WINDOWS_TOOL_DENY on Windows (`windows` None is this host)."""
    return list(WINDOWS_TOOL_DENY) if (sysutil.WINDOWS if windows is None else windows) else []


# What skills.write_settings_local is handed for one project (its `prof` and `plans` arguments),
# with the `deny` rules on plasma, whose lines the generator prints after the file.
Inputs = collections.namedtuple("Inputs", "prof plans denied notes")


def settings_inputs(ctx, name, prof, pf, sel, registry, secrets):
    """The Inputs of project `name` (its project file `pf`, its registry servers `sel`), or the lines that stop it:
    then nothing is written for the project. The one place the arguments of skills.settings_document are put
    together, for the generator and for the doctor's frozen drift row alike. `prof` gets memory.derive_lite_env's
    env in place, and its store directory is made only under ctx.apply."""
    # Memory invariant is checked BEFORE any write for this project. Unlike a secret error
    # (which only blocks ~/.claude.json and still lets skill trimming through), a memory
    # mismatch must also block settings.local.json -- that file is where the capture env
    # lands, so writing it while inconsistent is precisely the failure being prevented.
    mem_errs = memory.invariant(ctx, prof, pf)
    if mem_errs:
        return "   ! memory INVARIANT VIOLATED -- no writes for this project:\n" + "".join("     - %s\n" % e for e in mem_errs)

    denied, deny_error, notes = plasma_deny(name, prof)
    if deny_error:
        return deny_error + "\n"
    return Inputs(with_plasma_deny(with_plasma_deny(mcp.with_denied_tools(plugins.with_env(prof, secrets), sel, registry), denied),
                                  # a project folder that is not there gets nothing, as in plasma_deny
                                  tool_deny() if os.path.isdir(prof.get("project_path") or "") else []),
                  plugins.plans(prof), denied, notes)


def _deny_lines(prof, rules):
    """The `+ deny` lines for the rules the project's settings.local.json does not hold yet."""
    cur = lib.read_json(os.path.join(prof["project_path"], ".claude", "settings.local.json"), quiet=True)
    cur = cur.get("permissions") if isinstance(cur, dict) else None
    have = cur.get("deny") if isinstance(cur, dict) and isinstance(cur.get("deny"), list) else []
    return ["  + deny %s  (%s)" % (r, PLASMA_DENY_WHY) for r in rules if r not in have]


def _unreadable(e, what="not written"):
    """The line for a file left alone because it could not be read (lib.Unreadable): `what` says
    what was not written because of it."""
    return "   ! %s unreadable (%s) -- %s" % (lib.short(e.path), e.reason, what)


def agent_config(argv, world=None):
    """One generator run: every step in its order, printing what it did or would do. Returns the
    exit code, by one rule: a line whose first non-space character is '!' means the run exits 1,
    and no other line does. A '!' line says something was not done: a write skipped, a project
    skipped, a server missing from the registry, a file unreadable. The run still goes
    on past it wherever the rest can be done. Since then; before it, nine hand-set flags
    decided, and a missing server, a skipped mirror, an unwritten codex config and a
    settings.json warning printed '!' and exited 0.

    The rule is applied to everything the run prints (lib.Rule wraps its stdout), not per call site:
    lib.read_json prints its own '! could not read' line, and so does every component that reaches
    it (secrets.json, the settings.json the plugin listing reads, a codex config). A line printed inside lib is as much the run's
    line as one printed here, and a new print needs no flag to count.

    A line that deliberately carries no '!' and exits 0:
      * `~/.claude.json -> changed by another process ... next run retries`: a retry.
      * `moved the user-scope MCP servers ...` and `folded the duplicate project key ...`: a repair
        that worked. A session start still shows both (plasma/cli.py's CHANGED).
    The other steps keep the same rule in their own process: relink_skills.py and
    sync_system_doc.py exit 1 exactly when they printed a '!' line."""
    rule = lib.Rule(sys.stdout)
    with contextlib.redirect_stdout(rule):
        _run(argv, rule, world or worlds.World())
    return 1 if rule.failed or lib.BANG.match(rule.rest) else 0


def _run(argv, rule, world):
    """agent_config's steps, in order. What it prints decides the exit code (agent_config)."""
    # Whether this run writes (already a dry-run where lib.may_write refuses: a worktree, a copy),
    # which projects (None = all) and whether the user-scope files too; a SessionStart run is scoped
    # to its own session's project (lib.context).
    ctx = lib.context(argv)
    # The skill and plugin listings are read once per run, never carried over from a previous one
    # in the same process.
    skills.global_skills.cache_clear()
    skills.plugin_universe.cache_clear()
    registry, secrets = world.inputs(CFG)
    if registry is None:
        # lib.read_json turns an unreadable registry into {} after its own line, which exited 0
        # back then: every server was then "not in registry", and the run emptied every
        # project's mcpServers and its .codex/config.toml. A readable {"servers": {}} still runs:
        # it is a legitimate state.
        print("! config/mcp-registry.json has no servers object (unreadable, missing or malformed) -- nothing written")
        return

    # lib.PROJECTS read here, at call time: the in-process test points it at a toy directory.
    projects =[os.path.join(lib.PROJECTS, f) for f in os.listdir(lib.PROJECTS) if f.endswith(".claude.json")]
    print("MODE:", "APPLY" if ctx.apply else "DRY-RUN (no files written; pass --apply to write)")
    print("registry servers: %d | secrets: %d | projects: %d\n" % (len(registry), len(secrets), len(projects)))

    for a in adapters.active():
        a.start(ctx)
    # Keyed and ordered by path: by name, `app` would come before `app-hero`.
    loaded, shared_refused = world.claude_projects(projects)

    for pf, prof in loaded.items():
        name = os.path.basename(pf)[:-len(".claude.json")]
        if not ctx.wants(name):
            continue
        bad = lib.project_error(prof)
        bad = bad or shared_refused.get(pf)
        if bad:
            # Checked before anything reads the project, `frozen` included ("false" is truthy): a
            # wrong type raised in whichever component met it first and took every later project,
            # ~/.claude.json and the user scope with it.
            print("== %s ==\n   ! %s -- nothing written for this project\n" % (os.path.basename(pf), bad))
            continue
        want = prof.get("servers", [])
        missing = [s for s in want if s not in registry]
        # A project whose folder is not on this machine is skipped whole below: a server only it names is not this machine's problem.
        if missing and not (prof.get("project_path") and not os.path.isdir(prof["project_path"])):
            print("  ! %s references servers not in registry: %s" % (os.path.basename(pf), missing))
        sel = [s for s in want if s in registry]
        errors = []
        print("== %s  (%d servers) ==" % (os.path.basename(pf), len(sel)))
        odd = lib.unknown_fields(prof)
        if odd:
            print("   " + odd)
        if prof.get("frozen"):
            # A frozen project gets nothing from plasma: no settings.local.json, .codex, .agents
            # links, and its ~/.claude.json key is left exactly as it is. A project is frozen
            # while it builds its own system and a
            # plasma rewrite would hot-reload every one of its running sessions.
            print("   frozen -- nothing written for this project\n")
            continue
        if not prof.get("project_path"):
            # Malformed (lib.read_json gave {}) or written without one: no directory, no key. Skipping it
            # keeps the later projects, ~/.claude.json and the user scope; a KeyError took them all.
            print("   ! no project_path -- nothing written for this project\n")
            continue
        if not os.path.isdir(prof["project_path"]):
            # A project of the shared config whose folder is not on this machine: nothing for it here, not an error. Written, it
            # made the folder (lib.write_text makes parents) and a ~/.claude.json key holding its resolved secrets.
            print("   %s: not on this machine -- nothing written\n" % prof["project_path"])
            continue
        sel, left = mcp.runnable(sel, registry)
        for s, why in left:
            print("   server %s left out here: %s" % (s, why))
        # A store that failed to load is no store without the secret: nothing is dropped on it, and the adapters fail closed as before.
        unarmed = []
        if mcp.secrets_loaded():
            sel, unarmed = mcp.armed(sel, registry, secrets)
        for s, names in unarmed:
            print("   server %s left out: %ssecret %s is EMPTY/missing in credentials/secrets.json" % (s, lib.NOT_ARMED, ", ".join(names)))

        # Each harness of the registry (plasma/adapters/), in its order. One that stops the project (Claude's, when its inputs
        # fail) ends it there: no later harness writes for it, and its own lines close the section.
        p = adapters.base.Project(ctx, name, pf, prof, sel, registry, secrets, errors)
        for a in adapters.registry():
            if lib.is_bots(prof) and a.NAME != "claude":  # a bots file is a setup of Claude Code's alone
                continue
            lines = a.sync_project(p) if not a.OPTIONAL or lib.on(a.NAME) else a.off_project(p)
            for line in lines:
                print(line)
            if isinstance(lines, adapters.base.Stopped):
                break
        else:
            print()

    for a in adapters.active():
        for line in a.finish(ctx):
            print(line)

    if ctx.globals:
        print("== user-scope hooks and defaults ==")
        for a in adapters.registry():  # an optional one that is off says so (off_user)
            try:
                for line in (a.sync_user(ctx) if not a.OPTIONAL or lib.on(a.NAME) else a.off_user(ctx)):
                    print(line)
            except lib.Unreadable as e:
                print(_unreadable(e))
        print()

        # `local_plugins` in config/plasma.json is refused (a plugin folder of one's own is `plasma plugin add --edit`): after everything
        # else, so a run with the key off prints what it always printed.
        local = plugins.local_refusal()
        if local:
            print("== local plugins ==")
            for line in local:
                print(line)
            print()
    else:
        print("== user-scope files: not this run's scope (%s) ==\n" % ("project " + ", ".join(sorted(ctx.only)) if ctx.only else "no project"))

    if rule.failed:
        print("INCOMPLETE: each '!' line above names a failure and what it left unwritten; the rest %s. "
              "Fix what they name -- credentials/secrets.json, a project or an unreadable file -- and rerun."
              % ("is written" if ctx.apply else "would be, with --apply"))
    else:
        print("OK." + ("" if ctx.apply else "  (dry-run — rerun with --apply after a clean Claude restart)"))
