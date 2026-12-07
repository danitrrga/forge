#!/usr/bin/env python3
"""Claude Code's setup on Windows is safe and working (forge/adapters/claude.py and what it renders):

  hooks       forge's user-scope rows are exec form: `command` the interpreter running forge (absolute, forward slashes), `args`
              the script and its arguments; never a `python3 C:\\...` shell line, which Claude Code cannot start with a space in a
              path and then lets the call through (docs/harness-facts.md)
  deny        the secret rules name the checkout as `//c/...` (Read and Edit refuse through it) and never `/c/...` (void); Windows
              adds the %APPDATA% GitHub CLI and Vercel stores; every managed project denies the PowerShell tool
  skills      linked with symbolic links (sysutil.symlink), never junctions (where this system allows symbolic links)
  secrets     ~/.claude.json, which carries the MCP servers' secrets, is private to the user (a protected DACL on Windows)
  ${VAR}      a registry server naming a secret that is not in credentials/secrets.json fails the sync, and the literal text never
              reaches ~/.claude.json (Claude Code would start the server with it, docs/harness-facts.md)

The rendering is checked on every system (the Windows form asked for with sysutil.WINDOWS set in-process); the world (a copy of this
checkout, a toy HOME, the fixture projects, each command a child process) checks what this system really writes, its Windows rows
NOT RUN elsewhere, and their Linux controls run there.

Red before T4 (this file on the commit before it), the in-process rows:
  FAIL Windows row forge session-start is exec form -- {'command': 'python3 C:/.../bin/forge session-start || printf ...'}
  FAIL Windows row memory_doctor.py is exec form -- {'command': 'python3 .../memory_doctor.py --hook'}
  FAIL Windows row guard_tool_use.py --consent is exec form -- {'command': 'python3 .../guard_tool_use.py --consent'}
  FAIL sync.tool_deny on Windows -- no sync.tool_deny
"""
import importlib
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402
import test_adapters  # noqa: E402

TOY = sandbox.mkdtemp("adapter-claude-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)
for var in ("CLAUDE_PROJECT_DIR", "FORGE_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME", "MISE_CONFIG_DIR",
            "MISE_PYTHON_DEFAULT_PACKAGES_FILE"):
    os.environ.pop(var, None)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.FORGE)
from forge import lib, sysutil  # noqa: E402
lib.SETTINGS = os.path.join(TOY, "forge.json")
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": dict({k: False for k in lib.INTEGRATIONS}, hindsight=True, consent=True)}, fh)
from forge import hooks, sync  # noqa: E402

assert lib.HOME == HOME, "forge/lib.py saw the real HOME"
failures, looked = [], [0]
PY_MARKERS = ("forge session-start", "memory_doctor.py", "guard_tool_use.py --consent")
MISSING = "TOY_MISSING_SECRET"


def check(label, ok, detail=""):
    looked[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:700]))


def windows_rows():
    """forge's user-scope rows as Windows renders them: hooks reloaded with sysutil.WINDOWS set."""
    saved = sysutil.WINDOWS
    try:
        sysutil.WINDOWS = True
        importlib.reload(hooks)
        # The rows written, and every integration's code row written or not (off Linux the consent and Hindsight rows are not:
        # lib.LINUX_ONLY_INTEGRATIONS): the form is what is checked.
        return {row[3]: row for row in [r for r in hooks._CODE_ROWS if hooks._integrations(r[3])] + list(hooks.USER_HOOKS)}
    finally:
        sysutil.WINDOWS = saved
        importlib.reload(hooks)


def rendering():
    fields = getattr(lib, "hook_fields", lambda c: {"command": c})
    py = sysutil.interpreter().replace("\\", "/")
    rows = windows_rows()
    for marker in PY_MARKERS:
        row = rows.get(marker)
        f = fields(row[1]) if row else {}
        check("Windows row %s is exec form" % marker, f.get("command") == py and isinstance(f.get("args"), list)
              and all("\\" not in a for a in f.get("args") or [None]), f)
        check("Windows row %s carries no shell fallback" % marker, "||" not in " ".join(f.get("args") or []), f)
    if "hooks/read-injection-scanner.js" in rows:
        f = fields(rows["hooks/read-injection-scanner.js"][1])
        check("Windows row of the read scanner is exec form (node as PATH finds it)", isinstance(f.get("args"), list)
              and f["args"][0].endswith("hooks/read-injection-scanner.js"), f)
    linux = {row[3]: row for row in hooks.USER_HOOKS}
    if not sysutil.WINDOWS:
        check("this system's session-start row is the shell line it always was (control)",
              linux["forge session-start"][1].startswith("python3 %s/bin/forge session-start || printf" % lib.ROOT),
              linux["forge session-start"][1])

    rules = hooks.secret_deny("C:\\src\\a b\\forge", windows=True)
    check("Windows secret rules name the checkout as //c/", "Read(//c/src/a b/forge/credentials/**)" in rules, rules)
    check("no Windows rule uses the void /c/ form", not [r for r in rules if r.startswith(("Read(/c/", "Edit(/c/"))], rules)
    check("Windows rules take the %APPDATA% GitHub CLI and Vercel stores",
          {"Read(~/AppData/Roaming/GitHub CLI/hosts.yml)", "Read(~/AppData/Roaming/com.vercel.cli/**)"} <= set(rules), rules)
    tool_deny = getattr(sync, "tool_deny", None)
    check("sync.tool_deny on Windows", tool_deny is not None and tool_deny(windows=True) == ["PowerShell"],
          "no sync.tool_deny" if tool_deny is None else tool_deny(windows=True))
    check("sync.tool_deny elsewhere is empty (control)", tool_deny is not None and tool_deny(windows=False) == [], tool_deny)
    try:
        bad = sysutil.rule_path("C:\\src\\forge(1)", True)
    except ValueError:
        bad = None
    check("a path holding ')' has no rule form (it would end the rule early)", bad is None, bad)

    # C1 of PR 364's review: forge/hooks.py computed SECRET_DENY at import, so a checkout under a path with ')' (`forge (1)`,
    # `Program Files (x86)`) could not even import. Red before: "a checkout path with ')': import forge.hooks -> rc 1, ... ValueError:
    # 'C:\...\x)y' holds ')', which ends a permission rule early" . It now imports, drops the two rules it cannot name and
    # says so (hooks.SECRET_DENY_ERROR, shown by `forge sync` and the doctor's `secret deny` row).
    odd = os.path.join(TOY, "odd", "x)y")
    os.makedirs(os.path.join(odd, "config"))
    shutil.copytree(os.path.join(sandbox.FORGE, "forge"), os.path.join(odd, "forge"), ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(os.path.join(sandbox.FORGE, "examples", "forge.json"), os.path.join(odd, "config", "forge.json"))
    probe = ("from forge import hooks; "
             "print(len(hooks.SECRET_DENY), sum('/credentials/' in r or '/config/secrets' in r for r in hooks.SECRET_DENY), bool(hooks.SECRET_DENY_ERROR), "
             "hooks.SECRET_DENY_ERROR)")
    r = subprocess.run([sys.executable, "-c", probe], cwd=odd, capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=odd))
    check("a checkout path with ')': import forge.hooks does not crash", r.returncode == 0, (r.returncode, r.stderr[-300:]))
    want = r.stdout.split(None, 3)
    check("...the two rules naming the checkout are skipped, the rest kept, and the error names the path",
          r.returncode == 0 and want[:3] == [str(len(hooks.SECRET_DENY) - 2), "0", "True"] and "x)y" in want[3], r.stdout)
    # forge_deny, per entry: red before, "ValueError: ... holds ')'" out of sync.forge_deny.
    proj = os.path.join(TOY, "odd-project")
    os.makedirs(proj)
    saved = (lib.ROOT, sync._tracked_entries)
    lib.ROOT, sync._tracked_entries = odd, lambda root: ({"a.py": False}, None)
    try:
        try:
            rules, err = sync.forge_deny("p", {"project_path": proj})
        except ValueError as e:
            rules, err = None, "raised %s" % e
    finally:
        lib.ROOT, sync._tracked_entries = saved
    check("forge_deny for a checkout path with ')': no crash, no rule, a `!` line naming the path and the fix",
          rules == [] and err and err.lstrip().startswith("!") and "x)y" in err and "move the checkout" in err, (rules, err))
    # The doctor's `secret deny` row: WARN, never a PASS, while the error stands (a toy settings.json holding every rule).
    cli = importlib.import_module("forge.cli")
    toy_settings = os.path.join(TOY, "toy-settings.json")
    with open(toy_settings, "w", encoding="utf-8") as fh:
        json.dump({"permissions": {"deny": list(hooks.SECRET_DENY)}}, fh)
    saved = (hooks.USER_SETTINGS, hooks.SECRET_DENY_ERROR)
    try:
        hooks.USER_SETTINGS = toy_settings
        ok_row = cli.secret_deny_row()
        hooks.SECRET_DENY_ERROR = "! secret deny: the checkout /x)y cannot be named in a deny rule -- move the checkout to a path without it"
        warn_row = cli.secret_deny_row()
    finally:
        hooks.USER_SETTINGS, hooks.SECRET_DENY_ERROR = saved
    check("doctor secret deny row: PASS with no error (control), WARN naming the fix with one",
          (ok_row.level, warn_row.level, "move the checkout" in warn_row.detail), (ok_row.level, warn_row.level, warn_row.detail))
    check("control: a path with no ')' keeps the two rules and no error",
          sum('/credentials/' in x or '/config/secrets' in x for x in hooks.SECRET_DENY) == 2 and not hooks.SECRET_DENY_ERROR, hooks.SECRET_DENY_ERROR)


def hindsight_off(engine):
    """The fixture config with Hindsight off: its runtime is not in a toy HOME, and its check would fail the run."""
    cfg = os.path.join(engine, "config", "forge.json")
    with open(cfg, encoding="utf-8") as fh:
        doc = json.load(fh)
    doc["integrations"]["hindsight"] = False
    with open(cfg, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)


def add_secret_server(engine):
    """A registry server whose env names a secret credentials/secrets.json lacks, asked for by the `app` project."""
    hindsight_off(engine)
    reg = os.path.join(engine, "config", "mcp-registry.json")
    with open(reg, encoding="utf-8") as fh:
        doc = json.load(fh)
    # The command is this Python, which the machine has: a program no PATH folder holds is left out (mcp.runnable), before its secrets are read.
    doc["servers"]["toy-secret"] = {"type": "stdio", "command": sys.executable, "args": [], "env": {"TOKEN": "${%s}" % MISSING}}
    with open(reg, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
    app = os.path.join(engine, "config", "projects", "app.claude.json")
    with open(app, encoding="utf-8") as fh:
        doc = json.load(fh)
    doc["servers"] = ["toy-secret"]
    with open(app, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)


def council_cases(engine, env, app):
    """The part-5 security review's deny findings. Red before (c2512ab, native Windows):
      FAIL doctor FAILs a managed project whose settings.local.json lost the PowerShell deny, naming the fix -- (0, ...)
      FAIL a project whose folder is not there gets no folder and no settings -- True"""
    slp = os.path.join(app, ".claude", "settings.local.json")
    if sysutil.WINDOWS:
        doc = json.loads(read(slp))
        doc["permissions"]["deny"] = [r for r in doc["permissions"]["deny"] if r != "PowerShell"]
        with open(slp, "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
        for args in (("doctor",), ("doctor", "app")):
            code, out = test_adapters.forge(engine, env, *args)
            row = [l for l in out.splitlines() if l.split()[:2] == ["FAIL", "powershell"]]
            check("doctor FAILs a managed project whose settings.local.json lost the PowerShell deny, naming the fix (%s)" % " ".join(args),
                  code == 1 and len(row) == 1 and "forge sync --apply app" in row[0], (code, out[-1200:]))
        test_adapters.forge(engine, env, "sync", "--apply", "--all")
        code, out = test_adapters.forge(engine, env, "doctor", "app")
        check("after a sync the PowerShell deny row passes (control)", any(l.split()[:2] == ["PASS", "powershell"] for l in out.splitlines()),
              out[-1200:])
    else:
        code, out = test_adapters.forge(engine, env, "doctor")
        check("elsewhere the PowerShell deny row is a SKIP (control)", any(l.split()[:2] == ["SKIP", "powershell"] for l in out.splitlines()),
              out[-1200:])

    ghost = os.path.join(TOY, "w-ghost", "projects", "ghost")  # inside the toy world, or nothing is written at all

    def add_ghost(e):
        hindsight_off(e)
        with open(os.path.join(e, "config", "projects", "ghost.claude.json"), "w", encoding="utf-8") as fh:
            json.dump({"project": "ghost", "project_path": ghost}, fh)
    eng, env3, _ = test_adapters.world(os.path.join(TOY, "w-ghost"), None, edit=add_ghost)
    test_adapters.forge(eng, env3, "sync", "--apply", "--all")
    check("a project whose folder is not there gets no folder and no settings", not os.path.exists(ghost), os.path.exists(ghost))


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def world():
    top = os.path.join(TOY, "w")
    engine, env, paths = test_adapters.world(top, None, edit=hindsight_off)
    home = env["HOME"]
    code, out = test_adapters.forge(engine, env, "sync", "--apply", "--all")
    check("the world's sync --apply exits 0", code == 0, [l for l in out.splitlines() if l.strip().startswith("!")])
    settings = json.loads(read(os.path.join(home, ".claude", "settings.json")))
    starts = [h for g in settings["hooks"]["SessionStart"] for h in g["hooks"] if "session-start" in (lib.hook_line(h) or "")]
    app = next(p for p in paths if os.path.basename(p) == "app")
    deny = json.loads(read(os.path.join(app, ".claude", "settings.local.json"))).get("permissions", {}).get("deny", [])
    cj = os.path.join(home, ".claude.json")
    if sysutil.WINDOWS:
        py = sysutil.interpreter().replace("\\", "/")
        check("Windows: the SessionStart entry written is exec form with the interpreter", len(starts) == 1
              and starts[0].get("command") == py and starts[0].get("args", [None])[-1] == "session-start", starts)
        check("Windows: a managed project denies the PowerShell tool", "PowerShell" in deny, deny)
        check("Windows: ~/.claude.json is private to the user", sysutil.is_private(cj), cj)
    else:
        print("NOT RUN, NOT ARMED: the Windows rows of the world (exec-form entry, PowerShell deny, ACL): this is %s" % sys.platform)
        check("elsewhere: the SessionStart entry is the shell line (control)", len(starts) == 1 and "args" not in starts[0]
              and starts[0]["command"].startswith("python3 "), starts)
        check("elsewhere: no PowerShell deny (control)", "PowerShell" not in deny, deny)
        check("elsewhere: ~/.claude.json is 0600", os.stat(cj).st_mode & 0o777 == 0o600, oct(os.stat(cj).st_mode))
    code, out = test_adapters.forge(engine, env, "skills", "--apply")
    link = os.path.join(home, ".claude", "skills", "toy-common")
    if sysutil.can_symlink():
        isjunction = getattr(os.path, "isjunction", lambda p: False)
        check("skills are linked with a symbolic link, never a junction", os.path.islink(link) and not isjunction(link), out[-800:])
    else:
        print("NOT RUN, NOT ARMED: the skill-link case (this system refuses symbolic links: turn on Developer Mode)")

    council_cases(engine, env, app)

    top2 = os.path.join(TOY, "w-secret")
    engine2, env2, _ = test_adapters.world(top2, None, edit=add_secret_server)
    code, out = test_adapters.forge(engine2, env2, "sync", "--apply", "--all")
    check("an unset ${VAR} fails the sync, naming it", code == 1 and MISSING in out, (code, out[-1500:]))
    cj2 = os.path.join(env2["HOME"], ".claude.json")
    check("the literal ${VAR} never reaches ~/.claude.json", not os.path.exists(cj2) or "${%s}" % MISSING not in read(cj2),
          read(cj2)[:500] if os.path.exists(cj2) else "")


def linux_only_and_absent(engine):
    """The fixture config with consent and Hindsight switched on, the `app` project on Hindsight's server (its program this
    Python, so the server can start anywhere), and the `other` project's folder gone from this machine."""
    cfg = os.path.join(engine, "config", "forge.json")
    with open(cfg, encoding="utf-8") as fh:
        doc = json.load(fh)
    doc["integrations"].update(consent=True, hindsight=True)
    with open(cfg, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
    reg = os.path.join(engine, "config", "mcp-registry.json")
    with open(reg, encoding="utf-8") as fh:
        doc = json.load(fh)
    doc["servers"]["hindsight-coding-agents"] = {"type": "stdio", "command": sys.executable, "args": [], "env": {}}
    with open(reg, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
    for name, change in (("app", lambda d: d.update(servers=["hindsight-coding-agents"])), ("other", None)):
        p = os.path.join(engine, "config", "projects", name + ".claude.json")
        with open(p, encoding="utf-8") as fh:
            doc = json.load(fh)
        if change:
            change(doc)
            with open(p, "w", encoding="utf-8") as fh:
                json.dump(doc, fh, indent=2)
        else:
            shutil.rmtree(doc["project_path"])


def machine_cases():
    """What this machine runs (heal 04, E3 and E6), in a world whose shared config switches on consent and Hindsight and names a
    project whose folder is not here. Off Linux, `forge sync --apply --all` writes neither Linux-only integration (no consent
    row, no Hindsight row, server or config), exits 0, and writes nothing for the absent project; on Linux the two
    integrations are written (the control). The absent project is one plain line and nothing written on every system.
    Red at 2bce86c on Windows: "off Linux: no consent or Hindsight row, server or config, exit 0 -- exit 1, consent row True,
    memory_doctor row True, coding-agents rows True, server True, config True", "off Linux: the hindsight step says it is
    Linux-only" and "the absent project: one plain line, no folder, no ~/.claude.json key -- line False, folder True, key
    True" (the sync made the absent project's folder)."""
    top = os.path.join(TOY, "w-machine")
    engine, env, paths = test_adapters.world(top, None, edit=linux_only_and_absent)
    code, out = test_adapters.forge(engine, env, "sync", "--apply", "--all")
    home = env["HOME"]
    user = read(os.path.join(home, ".claude", "settings.json")) if os.path.exists(os.path.join(home, ".claude", "settings.json")) else ""
    cj = json.loads(read(os.path.join(home, ".claude.json"))) if os.path.exists(os.path.join(home, ".claude.json")) else {}
    keys = cj.get("projects") or {}
    app = next(p for p in paths if os.path.basename(p) == "app")
    other = os.path.join(os.path.dirname(app), "other")
    slp = os.path.join(app, ".claude", "settings.local.json")
    local = read(slp) if os.path.exists(slp) else ""
    server = "hindsight-coding-agents" in ((keys.get(os.path.normpath(app).replace("\\", "/")) or {}).get("mcpServers") or {})
    got = {"consent row": "guard_tool_use.py" in user and "--consent" in user, "memory_doctor row": "memory_doctor.py" in user,
           "coding-agents rows": "claude-hook.js" in local, "server": server,
           "config": os.path.exists(os.path.join(home, ".hindsight", "coding-agent.json"))}
    if sysutil.LINUX:
        check("on Linux (control): the consent row, the Hindsight rows and its server are written",
              all(got[k] for k in ("consent row", "memory_doctor row", "coding-agents rows", "server")), (got, out[-1500:]))
    else:
        check("off Linux: no consent or Hindsight row, server or config, exit 0", code == 0 and not any(got.values()),
              "exit %r, %s\n%s" % (code, ", ".join("%s %r" % kv for kv in got.items()),
                                    "\n".join(l for l in out.splitlines() if l.lstrip().startswith("!")) or out[-2500:]))
        check("off Linux: the hindsight step says it is Linux-only", "hindsight is Linux-only for now" in out, out[-1500:])
    said = any(l.strip() == "%s: not on this machine -- nothing written" % other for l in out.splitlines())
    keyed = any(os.path.normcase(os.path.normpath(k)) == os.path.normcase(os.path.normpath(other)) for k in keys)
    check("the absent project: one plain line, no folder, no ~/.claude.json key", said and not os.path.exists(other) and not keyed,
          "line %r, folder %r, key %r\n%s" % (said, os.path.exists(other), keyed, out[-2500:]))


def main():
    rendering()
    world()
    machine_cases()
    sandbox.cleanup(failed=bool(failures))


if __name__ == "__main__":
    main()
    for f in failures:
        print("FAIL", f)
    print("%s: %d checks, %d failures" % ("FAIL" if failures else "ok", looked[0], len(failures)))
    sys.exit(1 if failures else 0)
