"""Claude Code, the harness forge always configures: ~/.claude.json's project keys and MCP servers (with the relocations of
config/project-relocations.json), each project's .claude/settings.local.json (skills and plugins trimmed, its hooks, env and deny
rules, the plugins' part and forge's write deny), and ~/.claude/settings.json's hooks, defaults and secret deny rules. What only
Claude Code has (profiles, plugins, claudeMdExcludes, relocations) stays here, not in the adapter contract."""
import os

TITLE = "Claude Code"
OPTIONAL = False
TOOL = "claude"
ORDER = 0
CAPABILITIES = {"skills": True, "mcp": True, "hooks": True, "deny": True, "instructions": True}

# The run's ~/.claude.json, opened by start() and written by finish(): every project's key is one document.
_run = {}


def install_hint():
    """How a person installs the official Claude Code on this system (https://code.claude.com/docs/en/setup). It updates itself, so forge
    neither pins nor installs it."""
    from forge import sysutil
    how = "`irm https://claude.ai/install.ps1 | iex` in PowerShell" if sysutil.WINDOWS else "`curl -fsSL https://claude.ai/install.sh | bash`"
    return "install the official Claude Code, which updates itself: %s (it goes in ~/.local/bin, which has to be on PATH before any other claude), then open a new terminal" % how


def detect(path=None, cwd=None):
    """PASS with the path of a `claude` (on `path`, else PATH) that runs. Being on PATH is not enough: mise leaves its shim behind when nothing
    requests claude any more, and that shim only exits 1. Asked from HOME, so that a project's own mise file does not answer for the machine; a start
    asks from its own folder (`cwd`), where that file counts. No pipes: on Windows a shim's hung child would hold them past the limit."""
    import subprocess
    from forge import lib, sysutil, toolchain
    found = sysutil.which(TOOL, path)
    if not found:
        return lib.Result("WARN", "claude", "claude is not on PATH: " + install_hint())
    code, _, why = toolchain.tool_run([found, "--version"], 30, cwd=cwd or lib.HOME, pipe=subprocess.DEVNULL)
    if code != 0:
        return lib.Result("WARN", "claude", "%s does not run (`claude --version`: %s): %s" % (
            lib.short(found), why if code is None else "exit %s" % code, install_hint()))
    return lib.Result("PASS", "claude", found)


def skill_dir():
    from forge import lib
    return os.path.join(lib.HOME, ".claude", "skills")


def start(ctx, load):
    """Open ~/.claude.json (its chmod line prints here), then the relocations, then move the keys of the relocated projects."""
    from forge import mcp, sync
    cj = _run["cj"] = mcp.ClaudeJson.open(ctx)
    # Relocated repositories need an explicit migration because unrelated Claude project keys are intentionally preserved. This
    # is canonical/configured here rather than hand-editing the generated ~/.claude.json.
    relocations = sync.load_relocations(sync.CFG)
    cj.relocate(ctx, load(), relocations)


def sync_project(p):
    """The project's ~/.claude.json key and settings.local.json, then the lines of the plugins it lists. Stopped when its inputs fail (the
    memory invariant, forge's write deny): then nothing is written for the project."""
    from forge import lib, plugins, skills, sync
    ctx, prof = p.ctx, p.prof
    inputs = sync.settings_inputs(ctx, p.name, prof, p.pf, p.sel, p.registry, p.secrets)
    if isinstance(inputs, str):
        from forge.adapters.base import Stopped
        return Stopped([inputs])
    out = list(inputs.notes)
    denied = inputs.denied
    deny_lines = sync._deny_lines(prof, denied)

    _run["cj"].project(prof, p.sel, p.registry, p.secrets, p.errors)
    out += ["   ! " + e for e in p.errors]

    env_errors = []
    # settings.local.json carries part of what a listed plugin wants (its enabledPlugins entry, its marketplace, its env,
    # its permissions); the plugins' own lines come after.
    settings_ok = True
    try:
        ov = skills.write_settings_local(ctx, inputs.prof, p.secrets, env_errors, inputs.plans)
    except lib.Unreadable as e:
        ov, settings_ok = sync._unreadable(e), False
    if ov:
        out.append(ov)
    out += ["   ! " + e for e in env_errors]
    if settings_ok:
        out += deny_lines
        out += list(plugins.write(ctx, p.name, prof, p.secrets))
    return out


def finish(ctx):
    from forge import lib, sync
    out = ["== ~/.claude.json (MCP servers, every project) =="]
    try:
        out.append(_run.pop("cj").commit(ctx))
    except lib.Unreadable as e:
        out.append(sync._unreadable(e))
    return out + [""]


def sync_user(ctx):
    from forge import hooks
    return [hooks.write_user_settings(ctx)]


def deny_row(only=None):
    """The `powershell deny` row: on Windows, each managed project (not frozen, its folder there; `only` one name) whose
    settings.local.json lacks the PowerShell deny sync renders (sync.WINDOWS_TOOL_DENY) is a FAIL naming the fix; elsewhere a SKIP."""
    import json
    from forge import lib, sync, sysutil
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
                                  "guard does not read -- forge sync --apply %s" % (slp, ", ".join(missing), name)))
    if not looked:
        return lib.Result("SKIP", "powershell deny", lib.NOT_ARMED + "no managed project folder to look at")
    return out or lib.Result("PASS", "powershell deny", "%d managed project(s) deny the PowerShell tool" % looked)


def doctor_rows():
    return [("powershell deny", deny_row, "")]


def uninstall(run, scope):
    return 0
