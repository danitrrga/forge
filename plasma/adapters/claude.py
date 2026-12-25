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
    from plasma import lib, owned, plugins, sync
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
    lines, settings_ok = _write_settings(p, inputs)
    return out + lines + (_write_plugins(p) if settings_ok else [])


def _write_settings(p, inputs):
    """(the lines of the settings.local.json in the folder `inputs.prof` names, whether that file could be read)."""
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
    if settings_ok and not lib.BANG.match(ov or ""):  # a refused file got no rule
        out += deny_lines
    return out, settings_ok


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
    base = lib.short(p.prof["project_path"])
    try:
        folders, left = lib.setup_folders(p.prof)
    except OSError as e:
        return ["   ! %s cannot be listed (%s) -- nothing written below it" % (base, e.strerror or e)]
    refused, out = plugins.refused(p.prof), []
    for folder in folders:
        if refused and owned.previous(os.path.join(folder, ".claude", "settings.local.json"))[0]:
            out.append("   %s: what the last sync wrote stays until the plugin is fixed" % lib.short(folder))
            continue
        inputs = sync.settings_inputs(p.ctx, p.name, dict(p.prof, project_path=folder), p.pf, p.sel, p.registry, p.secrets)
        if isinstance(inputs, str):
            out.append(inputs)
            continue
        out += inputs.notes + _write_settings(p, inputs)[0]
    owned.forget_gone(p.prof["project_path"], p.ctx.apply)
    out.append("   %s below %s" % ("%d folder(s)" % len(folders) if folders else "no folder", base)
               + "".join("; %s left alone (%s)" % (os.path.basename(path), why) for path, why in left))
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
    settings.local.json lacks the PowerShell deny sync renders (sync.WINDOWS_TOOL_DENY) is a FAIL naming the fix; elsewhere a SKIP."""
    import json
    from plasma import lib, sync, sysutil
    if not sysutil.WINDOWS:
        return lib.Result("SKIP", "powershell deny", lib.NOT_ARMED + "Claude Code's PowerShell tool is denied on Windows only")
    out, looked = [], 0
    for name, prof in sorted(lib.projects().items()):
        pp = prof.get("project_path") or ""
        if (only and name != only) or prof.get("frozen") or not os.path.isdir(pp):
            continue
        looked += 1
        slp = os.path.join(pp, ".claude", "settings.local.json")
        try:
            with open(slp, encoding="utf-8") as fh:
                deny = ((json.load(fh).get("permissions") or {}).get("deny") or [])
        except (OSError, ValueError, AttributeError):
            deny = []
        if not isinstance(deny, list):  # Claude Code reads a list; a string holding the word denies nothing
            deny = []
        missing = [r for r in sync.tool_deny(windows=True) if r not in deny]
        if missing:
            out.append(lib.Result("FAIL", "powershell deny", "%s does not deny %s, so Claude Code's PowerShell tool runs commands the "
                                  "guard does not read -- plasma sync --apply %s" % (slp, ", ".join(missing), name)))
    if not looked:
        return lib.Result("SKIP", "powershell deny", lib.NOT_ARMED + "no managed project folder to look at")
    return out or lib.Result("PASS", "powershell deny", "%d managed project(s) deny the PowerShell tool" % looked)


def doctor_rows():
    return [("powershell deny", deny_row, "")]


def uninstall(run, scope):
    return 0
