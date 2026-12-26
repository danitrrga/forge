"""Claude Code, the harness plasma always configures: ~/.claude.json's project keys and MCP servers, each
project's .claude/settings.local.json (skills and plugins trimmed, its hooks, env and deny rules, the plugins' part and plasma's write deny), and ~/.claude/settings.json's hooks, defaults and secret deny rules. What only
Claude Code has (profiles, plugins, claudeMdExcludes) stays here, not in the adapter contract."""
import os

TITLE = "Claude Code"
OPTIONAL = False
TOOL = "claude"
ORDER = 0
CAPABILITIES = {"skills": True, "mcp": True, "hooks": True, "deny": True, "instructions": True}

# The run's ~/.claude.json, opened by start() and written by finish(): every project's key is one document.
_run = {}


def install_hint():
    """How a person installs the official Claude Code on this system (https://code.claude.com/docs/en/setup). It updates itself, so plasma
    neither pins nor installs it."""
    from plasma import sysutil
    how = "`irm https://claude.ai/install.ps1 | iex` in PowerShell" if sysutil.WINDOWS else "`curl -fsSL https://claude.ai/install.sh | bash`"
    return "install the official Claude Code, which updates itself: %s (it goes in ~/.local/bin, which has to be on PATH before any other claude), then open a new terminal" % how


def detect():
    """PASS with the path of a `claude` on PATH that runs. Being on PATH is not enough: mise leaves its shim behind when nothing
    requests claude any more, and that shim only exits 1. Asked from HOME, so that a project's own mise file does not answer for the machine.
    No pipes: on Windows a shim's hung child would hold them past the limit."""
    import subprocess
    from plasma import lib, sysutil, toolchain
    found = sysutil.which(TOOL)
    if not found:
        return lib.Result("WARN", "claude", "claude is not on PATH: " + install_hint())
    code, _, why = toolchain.tool_run([found, "--version"], 30, cwd=lib.HOME, pipe=subprocess.DEVNULL)
    if code != 0:
        return lib.Result("WARN", "claude", "%s does not run (`claude --version`: %s): %s" % (
            lib.short(found), why if code is None else "exit %s" % code, install_hint()))
    return lib.Result("PASS", "claude", found)


def skill_dir():
    from plasma import lib
    return os.path.join(lib.HOME, ".claude", "skills")


def start(ctx):
    """Open ~/.claude.json (its chmod line prints here)."""
    from plasma import mcp
    _run["cj"] = mcp.ClaudeJson.open(ctx)


def sync_project(p):
    """The project's ~/.claude.json key and settings.local.json, then the lines of the plugins it lists. Stopped when its inputs fail (the
    memory invariant, plasma's write deny): then nothing is written for the project; and, after its key, when a listed plugin is refused.
    A bots file goes its own way (_sync_bots)."""
    from plasma import lib, owned, plugins, skills, sync
    from plasma.adapters.base import Stopped
    ctx, prof = p.ctx, p.prof
    if lib.is_bots(prof):
        return _sync_bots(p)
    inputs = sync.settings_inputs(ctx, p.name, prof, p.pf, p.sel, p.registry, p.secrets)
    if isinstance(inputs, str):
        return Stopped([inputs])
    out = list(inputs.notes)

    # The record names the owner of each server: a file without a `project` field goes by its name, as plasma uninstall NAME looks for it.
    _run["cj"].project(dict(prof, project=prof.get("project") or p.name), p.sel, p.registry, p.secrets, p.errors)
    out += ["   ! " + e for e in p.errors]

    # Nothing records which rule, variable or skill came from which plugin, so while a listed one is refused what the last sync wrote stays whole.
    refused = plugins.refused(prof)
    if refused and owned.previous(os.path.join(prof["project_path"], ".claude", "settings.local.json"))[0]:
        return Stopped(out + ["   ! plugin %s -> %s: what the last sync wrote in this project stays, and only its servers are written, until the "
                              "file is fixed" % r for r in refused] + [""])
    lines, settings_ok, written = _write_settings(p, inputs)
    if written:
        try:
            line = skills.worktree_include(ctx, prof)
        except lib.Unreadable as e:
            line = sync._unreadable(e)
        lines += [line] if line else []
    return out + lines + (_write_plugins(p) if settings_ok else [])


def _write_settings(p, inputs):
    """(the lines of the settings.local.json in the folder `inputs.prof` names, whether that file could be read, whether it holds what
    the project says)."""
    from plasma import lib, skills, sync
    out, env_errors = [], []
    deny_lines = sync._deny_lines(inputs.prof, inputs.denied)
    # settings.local.json carries part of what a listed plugin wants (its enabledPlugins entry, its marketplace, its env,
    # its permissions); the plugins' own lines come after.
    settings_ok = True
    try:
        ov = skills.write_settings_local(p.ctx, inputs.prof, p.secrets, env_errors, inputs.plans)
    except lib.Unreadable as e:
        ov, settings_ok = sync._unreadable(e), False
    if ov:
        out.append(ov)
    out += ["   ! " + e for e in env_errors]
    taken = settings_ok and not lib.BANG.match(ov or "")
    if taken:  # a refused file got no rule
        out += deny_lines
    return out, settings_ok, bool(ov) and taken


def _write_plugins(p):
    """The lines of the plugins the project file lists."""
    from plasma import plugins
    untouched = _run["cj"].untouched()
    out = list(plugins.write(p.ctx, p.name, p.prof, p.secrets))
    if untouched and not _run["cj"].untouched():  # registering a plugin starts `claude`, which writes the file too
        _run["cj"] = _run["cj"].reopened(p.ctx)
    return out


def _sync_bots(p):
    """The lines of a bots file: the settings file of each folder of lib.setup_folders, the plugins' marketplaces once, and no key in
    ~/.claude.json, where a project's empty server list would switch off the servers the agents have there."""
    from plasma import lib, owned, plugins, sync
    base, skipped = lib.short(p.prof["project_path"]), []
    try:
        folders, left = lib.setup_folders(p.prof, lib.projects(skipped), skipped)
    except OSError as e:
        return ["   ! %s cannot be listed (%s) -- nothing written below it" % (base, e.strerror or e)]
    refused, out = plugins.refused(p.prof), []
    if skipped:
        out.append("   ! %s, so a folder below %s may be another project's: one that has a settings file stays as it is until every project "
                   "file can be read, one that has none gets the setup" % (
                       ", ".join("config/projects/%s could not be read (%s)" % s for s in skipped), base))
    for folder in folders:
        if refused and owned.previous(os.path.join(folder, ".claude", "settings.local.json"))[0]:
            out.append("   %s: what the last sync wrote stays until the plugin is fixed" % lib.short(folder))
            continue
        try:
            inputs = sync.settings_inputs(p.ctx, p.name, dict(p.prof, project_path=folder), p.pf, p.sel, p.registry, p.secrets)
            out += [inputs] if isinstance(inputs, str) else inputs.notes + _write_settings(p, inputs)[0]
        except Exception as e:  # an agent writes in its own folder: whatever is wrong there must not keep the setup from the others
            out.append("   ! %s: not set up (%s: %s)" % (lib.short(folder), type(e).__name__, e))
    owned.forget_gone(p.prof["project_path"], p.prof.get("project") or "", p.ctx.apply)
    out.append("   %s below %s%s" % ("%d folder(s)" % len(folders) if folders else "no folder", base, lib.left_alone(left)))
    return out + _write_plugins(p)


def finish(ctx):
    from plasma import lib, sync
    out = ["== ~/.claude.json (MCP servers, every project) =="]
    try:
        out.append(_run.pop("cj").commit(ctx))
    except lib.Unreadable as e:
        out.append(sync._unreadable(e))
    return out + [""]


def sync_user(ctx):
    from plasma import hooks
    return [hooks.write_user_settings(ctx)]


def deny_row(only=None):
    """The `powershell deny` row: on Windows, each managed project (not frozen, its folder there; `only` one name) whose
    settings.local.json lacks the PowerShell deny sync renders (sync.WINDOWS_TOOL_DENY) is a FAIL naming the fix; elsewhere a SKIP.
    A bots file has a line of its own, for the folders below it."""
    import json
    from plasma import lib, sync, sysutil
    if not sysutil.WINDOWS:
        return lib.Result("SKIP", "powershell deny", lib.NOT_ARMED + "Claude Code's PowerShell tool is denied on Windows only")
    out, below, looked, profs = [], [], 0, lib.projects()
    for name, prof in sorted(profs.items()):
        pp = prof.get("project_path") or ""
        if (only and name != only) or prof.get("frozen") or not os.path.isdir(pp):
            continue
        folders, bad = lib.setup_folders(prof, profs)[0], []
        for folder in folders:
            slp = os.path.join(folder, ".claude", "settings.local.json")
            try:
                with open(slp, encoding="utf-8") as fh:
                    deny = ((json.load(fh).get("permissions") or {}).get("deny") or [])
            except (OSError, ValueError, AttributeError):
                deny = []
            if not isinstance(deny, list):  # Claude Code reads a list; a string holding the word denies nothing
                deny = []
            missing = [r for r in sync.tool_deny(windows=True) if r not in deny]
            if missing:
                bad.append(lib.Result("FAIL", "powershell deny", "%s does not deny %s, so Claude Code's PowerShell tool runs commands the "
                                      "guard does not read -- plasma sync --apply %s" % (slp, ", ".join(missing), name)))
        if not lib.is_bots(prof):
            looked += 1
            out += bad
        elif folders:
            below += bad or [lib.Result("PASS", "powershell deny", "looked at %d folder(s) below %s, each denies the PowerShell tool" % (
                len(folders), lib.short(pp)))]
        else:
            below.append(lib.Result("SKIP", "powershell deny", lib.NOT_ARMED + "no folder below %s to look at" % lib.short(pp)))
    if looked and not out:
        out.append(lib.Result("PASS", "powershell deny", "%d managed project(s) deny the PowerShell tool" % looked))
    return out + below or lib.Result("SKIP", "powershell deny", lib.NOT_ARMED + "no managed project folder to look at")


def worktree_include_row(only=None, windows=None):
    """The `worktree include` row: on Windows, each main checkout of a managed project (as deny_row counts them) whose .worktreeinclude
    does not name the settings file is a WARN with its fix; elsewhere a SKIP. `windows` None is this host."""
    from plasma import lib, skills, sysutil
    title = "worktree include"
    if not (sysutil.WINDOWS if windows is None else windows):
        return lib.Result("SKIP", title, lib.NOT_ARMED + "plasma writes .worktreeinclude on Windows only")
    looked, lacking = 0, []
    for name, prof in sorted(lib.projects().items()):
        pp = prof.get("project_path") or ""
        if (only and name != only) or prof.get("frozen") or lib.is_bots(prof) or not os.path.isdir(pp):
            continue
        path = lib.short(os.path.join(pp, ".worktreeinclude"))
        try:
            state = skills.worktree_include_state(pp)
        except lib.Unreadable as e:
            state = "unreadable"
            lacking.append("%s cannot be read (%s): save it as UTF-8" % (path, e.reason))
        looked += state is not None
        if state in ("tracked", "link"):
            lacking.append("%s is %s: add the line %s to it%s" % (
                path, "a link" if state == "link" else "tracked by git", skills.LOCAL_SETTINGS, "" if state == "link" else " and commit it"))
        elif state == "lacks":
            lacking.append("%s lacks the line %s -- plasma sync --apply %s" % (path, skills.LOCAL_SETTINGS, name))
    if not looked:
        return lib.Result("SKIP", title, lib.NOT_ARMED + "no main checkout of a managed project to look at")
    count = "looked at %d main checkout(s)" % looked
    if lacking:
        return lib.Result("WARN", title, "%s; a new worktree starts without the project's setup: %s" % (count, "; ".join(lacking)))
    return lib.Result("PASS", title, count + ", each names its settings file for new worktrees")


def doctor_rows():
    return [("powershell deny", deny_row, ""), ("worktree include", worktree_include_row, "")]


def uninstall(run, scope):
    return 0
