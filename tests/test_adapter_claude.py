#!/usr/bin/env python3
"""Claude Code's setup on Windows is safe and working (plasma/adapters/claude.py and what it renders):

  hooks       plasma's user-scope rows are exec form: `command` the interpreter running plasma (absolute, forward slashes), `args`
              the script and its arguments; never a `python3 C:\\...` shell line, which Claude Code cannot start with a space in a
              path and then lets the call through (docs/harness-facts.md)
  deny        the secret rules name the checkout as `//c/...` (Read and Edit refuse through it) and never `/c/...` (void); Windows
              adds the %APPDATA% GitHub CLI and Vercel stores; every managed project denies the PowerShell tool
  skills      linked with symbolic links (sysutil.symlink), never junctions (where this system allows symbolic links)
  secrets     ~/.claude.json, which carries the MCP servers' secrets, is private to the user (a protected DACL on Windows)
  ${VAR}      a registry server naming a secret that is not in credentials/secrets.json is left out of the sync (a NOT RUN line, #463), and the literal text never
              reaches ~/.claude.json (Claude Code would start the server with it, docs/harness-facts.md)
  missing     a machine without a claude that runs is told the official install command of its system (missing_cases)

The rendering is checked on every system (the Windows form asked for with sysutil.WINDOWS set in-process); the world (a copy of this
checkout, a toy HOME, the fixture projects, each command a child process) checks what this system really writes, its Windows rows
NOT RUN elsewhere, and their Linux controls run there.

Red before T4 (this file on the commit before it), the in-process rows:
  FAIL Windows row plasma session-start is exec form -- {'command': 'python3 C:/.../bin/plasma session-start || printf ...'}
  FAIL Windows row memory_doctor.py is exec form -- {'command': 'python3 .../memory_doctor.py --hook'}
  FAIL Windows row guard_tool_use.py --consent is exec form -- {'command': 'python3 .../guard_tool_use.py --consent'}
  FAIL sync.tool_deny on Windows -- no sync.tool_deny
"""
import argparse
import contextlib
import importlib
import io
import json
import os
import shutil
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import fakebin  # noqa: E402
import sandbox  # noqa: E402
import test_adapters  # noqa: E402

TOY = sandbox.mkdtemp("adapter-claude-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME", "MISE_CONFIG_DIR",
            "MISE_PYTHON_DEFAULT_PACKAGES_FILE"):
    os.environ.pop(var, None)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib, sysutil  # noqa: E402
lib.SETTINGS = os.path.join(TOY, "plasma.json")
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": dict({k: False for k in lib.INTEGRATIONS}, consent=True)}, fh)
from plasma import hooks, sync  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
failures, looked = [], [0]
PY_MARKERS = ("plasma session-start", "guard_tool_use.py --consent")
MISSING = "TOY_MISSING_SECRET"


def check(label, ok, detail=""):
    looked[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:700]))


def windows_rows():
    """plasma's user-scope rows as Windows renders them: hooks reloaded with sysutil.WINDOWS set."""
    saved = sysutil.WINDOWS
    try:
        sysutil.WINDOWS = True
        importlib.reload(hooks)
        # The rows written, and every integration's code row written or not (off Linux the consent row is not:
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
        check("Windows row %s starts python3 -P" % marker, (f.get("args") or [None])[0] == "-P", f)
    if "hooks/read-injection-scanner.js" in rows:
        f = fields(rows["hooks/read-injection-scanner.js"][1])
        check("Windows row of the read scanner is exec form (node as PATH finds it)", isinstance(f.get("args"), list)
              and f["args"][0].endswith("hooks/read-injection-scanner.js"), f)
    linux = {row[3]: row for row in hooks.USER_HOOKS}
    if not sysutil.WINDOWS:
        check("this system's session-start row is the shell line it always was, with -P (control)",
              linux["plasma session-start"][1].startswith("python3 -P %s/bin/plasma session-start || printf" % lib.ROOT),
              linux["plasma session-start"][1])

    rules = hooks.secret_deny("C:\\src\\a b\\plasma", windows=True)
    check("Windows secret rules name the checkout as //c/", "Read(//c/src/a b/plasma/credentials/**)" in rules, rules)
    check("no Windows rule uses the void /c/ form", not [r for r in rules if r.startswith(("Read(/c/", "Edit(/c/"))], rules)
    check("Windows rules take the %APPDATA% GitHub CLI and Vercel stores",
          {"Read(~/AppData/Roaming/GitHub CLI/hosts.yml)", "Read(~/AppData/Roaming/com.vercel.cli/**)"} <= set(rules), rules)
    tool_deny = getattr(sync, "tool_deny", None)
    check("sync.tool_deny on Windows", tool_deny is not None and tool_deny(windows=True) == ["PowerShell"],
          "no sync.tool_deny" if tool_deny is None else tool_deny(windows=True))
    check("sync.tool_deny elsewhere is empty (control)", tool_deny is not None and tool_deny(windows=False) == [], tool_deny)
    try:
        bad = sysutil.rule_path("C:\\src\\plasma(1)", True)
    except ValueError:
        bad = None
    check("a path holding ')' has no rule form (it would end the rule early)", bad is None, bad)

    # C1 of PR 364's review: plasma/hooks.py computed SECRET_DENY at import, so a checkout under a path with ')' (`plasma (1)`,
    # `Program Files (x86)`) could not even import. Red before: "a checkout path with ')': import plasma.hooks -> rc 1, ... ValueError:
    # 'C:\...\x)y' holds ')', which ends a permission rule early" . It now imports, drops the two rules it cannot name and
    # says so (hooks.SECRET_DENY_ERROR, shown by `plasma sync` and the doctor's `secret deny` row).
    odd = os.path.join(TOY, "odd", "x)y")
    odd_home = os.path.join(TOY, "odd-home")  # the stack is the toy HOME's <stack>, where lib reads config/plasma.json
    odd_stack = sandbox.stack_of(odd_home)
    os.makedirs(os.path.join(odd_stack, "config"))
    shutil.copytree(os.path.join(sandbox.PLASMA, "plasma"), os.path.join(odd, "plasma"), ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(os.path.join(sandbox.PLASMA, "examples", "plasma.json"), os.path.join(odd_stack, "config", "plasma.json"))
    probe = ("from plasma import hooks; "
             "print(len(hooks.SECRET_DENY), sum('/credentials/' in r or '/config/secrets' in r for r in hooks.SECRET_DENY), bool(hooks.SECRET_DENY_ERROR), "
             "hooks.SECRET_DENY_ERROR)")
    r = subprocess.run([sys.executable, "-c", probe], cwd=odd, capture_output=True, text=True, env=sandbox.bare_env(odd_home, TOY, PYTHONPATH=odd))
    check("a checkout path with ')': import plasma.hooks does not crash", r.returncode == 0, (r.returncode, r.stderr[-300:]))
    want = r.stdout.split(None, 3)
    check("...the two rules naming the checkout are skipped, the rest kept, and the error names the path",
          r.returncode == 0 and want[:3] == [str(len(hooks.SECRET_DENY) - 2), "2", "True"] and "x)y" in want[3], r.stdout)
    # plasma_deny: red before, "ValueError: ... holds ')'" out of sync.plasma_deny.
    proj = os.path.join(TOY, "odd-project")
    os.makedirs(proj)
    saved = lib.ROOT
    lib.ROOT = odd
    try:
        try:
            rules, err, _ = sync.plasma_deny("p", {"project_path": proj})
        except ValueError as e:
            rules, err = None, "raised %s" % e
    finally:
        lib.ROOT = saved
    check("plasma_deny for a checkout path with ')': no crash, no rule, a `!` line naming the path and the fix",
          rules == [] and err and err.lstrip().startswith("!") and "x)y" in err and "move it" in err, (rules, err))
    # The doctor's `secret deny` row: WARN, never a PASS, while the error stands (a toy settings.json holding every rule).
    cli = importlib.import_module("plasma.cli")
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
    check("control: a path with no ')' keeps the four rules (the checkout's two and the homes' two) and no error",
          sum('/credentials/' in x or '/config/secrets' in x for x in hooks.SECRET_DENY) == 4 and not hooks.SECRET_DENY_ERROR, hooks.SECRET_DENY_ERROR)


def add_secret_server(engine):
    """A registry server whose env names a secret credentials/secrets.json lacks, asked for by the `app` project."""
    stk = test_adapters.stack_of(engine)
    reg = os.path.join(stk, "config", "mcp-registry.json")
    with open(reg, encoding="utf-8") as fh:
        doc = json.load(fh)
    # The command is this Python, which the machine has: a program no PATH folder holds is left out (mcp.runnable), before its secrets are read.
    doc["servers"]["toy-secret"] = {"type": "stdio", "command": sys.executable, "args": [], "env": {"TOKEN": "${%s}" % MISSING}}
    with open(reg, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
    app = os.path.join(stk, "config", "projects", "app.claude.json")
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
            code, out = test_adapters.plasma(engine, env, *args)
            row = [l for l in out.splitlines() if l.split()[:2] == ["FAIL", "powershell"]]
            check("doctor FAILs a managed project whose settings.local.json lost the PowerShell deny, naming the fix (%s)" % " ".join(args),
                  code == 1 and len(row) == 1 and "plasma sync --apply app" in row[0], (code, out[-1200:]))
        test_adapters.plasma(engine, env, "sync", "--apply", "--all")
        code, out = test_adapters.plasma(engine, env, "doctor", "app")
        check("after a sync the PowerShell deny row passes (control)", any(l.split()[:2] == ["PASS", "powershell"] for l in out.splitlines()),
              out[-1200:])
    else:
        code, out = test_adapters.plasma(engine, env, "doctor")
        check("elsewhere the PowerShell deny row is a SKIP (control)", any(l.split()[:2] == ["SKIP", "powershell"] for l in out.splitlines()),
              out[-1200:])

    ghost = os.path.join(TOY, "w-ghost", "projects", "ghost")  # inside the toy world, or nothing is written at all

    def add_ghost(e):
        with open(os.path.join(test_adapters.stack_of(e), "config", "projects", "ghost.claude.json"), "w", encoding="utf-8") as fh:
            json.dump({"project": "ghost", "project_path": ghost}, fh)
    eng, env3, _ = test_adapters.world(os.path.join(TOY, "w-ghost"), None, edit=add_ghost)
    test_adapters.plasma(eng, env3, "sync", "--apply", "--all")
    check("a project whose folder is not there gets no folder and no settings", not os.path.exists(ghost), os.path.exists(ghost))


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def world():
    top = os.path.join(TOY, "w")
    engine, env, paths = test_adapters.world(top, None, edit=None)
    home = env["HOME"]
    code, out = test_adapters.plasma(engine, env, "sync", "--apply", "--all")
    check("the world's sync --apply exits 0", code == 0, [l for l in out.splitlines() if l.strip().startswith("!")])
    settings = json.loads(read(os.path.join(home, ".claude", "settings.json")))
    starts = [h for g in settings["hooks"]["SessionStart"] for h in g["hooks"] if "session-start" in (lib.hook_line(h) or "")]
    app = next(p for p in paths if os.path.basename(p) == "app")
    deny = json.loads(read(os.path.join(app, ".claude", "settings.local.json"))).get("permissions", {}).get("deny", [])
    cj = os.path.join(home, ".claude.json")
    if sysutil.WINDOWS:
        py = sysutil.interpreter().replace("\\", "/")
        check("Windows: the SessionStart entry written is exec form with the interpreter", len(starts) == 1
              and starts[0].get("command") == py and starts[0].get("args", [None])[-1] == "session-start"
              and starts[0]["args"][0] == "-P", starts)
        check("Windows: a managed project denies the PowerShell tool", "PowerShell" in deny, deny)
        check("Windows: ~/.claude.json is private to the user", sysutil.is_private(cj), cj)
    else:
        print("NOT RUN, NOT ARMED: the Windows rows of the world (exec-form entry, PowerShell deny, ACL): this is %s" % sys.platform)
        check("elsewhere: the SessionStart entry is the shell line (control)", len(starts) == 1 and "args" not in starts[0]
              and starts[0]["command"].startswith("python3 -P "), starts)
        check("elsewhere: no PowerShell deny (control)", "PowerShell" not in deny, deny)
        check("elsewhere: ~/.claude.json is 0600", os.stat(cj).st_mode & 0o777 == 0o600, oct(os.stat(cj).st_mode))
    code, out = test_adapters.plasma(engine, env, "skills", "--apply")
    link = os.path.join(home, ".claude", "skills", "toy-common")
    if sysutil.can_symlink():
        isjunction = getattr(os.path, "isjunction", lambda p: False)
        check("skills are linked with a symbolic link, never a junction", os.path.islink(link) and not isjunction(link), out[-800:])
    else:
        print("NOT RUN, NOT ARMED: the skill-link case (this system refuses symbolic links: turn on Developer Mode)")

    council_cases(engine, env, app)

    top2 = os.path.join(TOY, "w-secret")
    engine2, env2, _ = test_adapters.world(top2, None, edit=add_secret_server)
    code, out = test_adapters.plasma(engine2, env2, "sync", "--apply", "--all")
    # An unset secret leaves out that server only (#463): the sync goes on, exits 0 and names the secret on a NOT RUN, NOT ARMED line.
    # Seen failing before: "an unset ${VAR} leaves the server out, naming it -- (1, ...)" (the whole project aborted).
    check("an unset ${VAR} leaves the server out, naming it", code == 0 and MISSING in out and "NOT RUN, NOT ARMED" in out
          and "left out" in out, (code, out[-1500:]))
    cj2 = os.path.join(env2["HOME"], ".claude.json")
    check("the literal ${VAR} never reaches ~/.claude.json", not os.path.exists(cj2) or "${%s}" % MISSING not in read(cj2),
          read(cj2)[:500] if os.path.exists(cj2) else "")


def linux_only_and_absent(engine):
    """The fixture config with consent switched on and the `other` project's folder gone from this machine."""
    stk = test_adapters.stack_of(engine)
    cfg = os.path.join(stk, "config", "plasma.json")
    with open(cfg, encoding="utf-8") as fh:
        doc = json.load(fh)
    doc["integrations"].update(consent=True)
    with open(cfg, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
    p = os.path.join(stk, "config", "projects", "other.claude.json")
    with open(p, encoding="utf-8") as fh:
        doc = json.load(fh)
    shutil.rmtree(doc["project_path"])


def machine_cases():
    """What this machine runs (heal 04, E3 and E6), in a world whose shared config switches on consent and names a
    project whose folder is not here. Off Linux, `plasma sync --apply --all` writes no consent row, exits 0, and writes nothing
    for the absent project; on Linux the consent row is written (the control). The absent project is one plain line and nothing written on every system.
    Red at 2bce86c on Windows: "off Linux: no consent row, exit 0 -- exit 1, consent row True" and "the absent project: one plain line, no folder, no ~/.claude.json key -- line False, folder True, key
    True" (the sync made the absent project's folder)."""
    top = os.path.join(TOY, "w-machine")
    engine, env, paths = test_adapters.world(top, None, edit=linux_only_and_absent)
    code, out = test_adapters.plasma(engine, env, "sync", "--apply", "--all")
    home = env["HOME"]
    user = read(os.path.join(home, ".claude", "settings.json")) if os.path.exists(os.path.join(home, ".claude", "settings.json")) else ""
    cj = json.loads(read(os.path.join(home, ".claude.json"))) if os.path.exists(os.path.join(home, ".claude.json")) else {}
    keys = cj.get("projects") or {}
    app = next(p for p in paths if os.path.basename(p) == "app")
    other = os.path.join(os.path.dirname(app), "other")
    got = {"consent row": "guard_tool_use.py" in user and "--consent" in user}
    if sysutil.LINUX:
        check("on Linux (control): the consent row is written", all(got.values()), (got, out[-1500:]))
    else:
        check("off Linux: no consent row, exit 0", code == 0 and not any(got.values()),
              "exit %r, %s\n%s" % (code, ", ".join("%s %r" % kv for kv in got.items()),
                                    "\n".join(l for l in out.splitlines() if l.lstrip().startswith("!")) or out[-2500:]))
    said = any(l.strip() == "%s: not on this machine -- nothing written" % other for l in out.splitlines())
    keyed = any(os.path.normcase(os.path.normpath(k)) == os.path.normcase(os.path.normpath(other)) for k in keys)
    check("the absent project: one plain line, no folder, no ~/.claude.json key", said and not os.path.exists(other) and not keyed,
          "line %r, folder %r, key %r\n%s" % (said, os.path.exists(other), keyed, out[-2500:]))


def absent_names_unregistered(engine):
    """The `other` project's folder gone from this machine, and its file naming a server the registry lacks."""
    stk = test_adapters.stack_of(engine)
    p = os.path.join(stk, "config", "projects", "other.claude.json")
    with open(p, encoding="utf-8") as fh:
        doc = json.load(fh)
    shutil.rmtree(doc["project_path"])
    doc["servers"] = list(doc.get("servers", [])) + ["not-in-registry"]
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)


def absent_unregistered_cases():
    """#482: a project whose folder is not on this machine is skipped whole, the registry check included: a server only it
    names is no `! ... references servers not in registry` line and no exit 1 for every other project. Control: the same name
    in a project whose folder is here still prints the line.
    Red before the fix: "an absent project naming an unregistered server: skipped, exit 0 -- exit 1, '! other.claude.json
    references servers not in registry: ['not-in-registry']'"."""
    top = os.path.join(TOY, "w-absent-unreg")
    engine, env, _ = test_adapters.world(top, None, edit=absent_names_unregistered)
    code, out = test_adapters.plasma(engine, env, "sync", "--all")
    bangs = [l for l in out.splitlines() if "not in registry" in l]
    check("an absent project naming an unregistered server: skipped, exit 0, no registry line", code == 0 and not bangs,
          "exit %r, %s" % (code, bangs or out[-1500:]))
    top = os.path.join(TOY, "w-present-unreg")

    def present(engine):
        stk = test_adapters.stack_of(engine)
        p = os.path.join(stk, "config", "projects", "other.claude.json")
        with open(p, encoding="utf-8") as fh:
            doc = json.load(fh)
        doc["servers"] = list(doc.get("servers", [])) + ["not-in-registry"]
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(doc, fh, indent=2)
    engine, env, _ = test_adapters.world(top, None, edit=present)
    code, out = test_adapters.plasma(engine, env, "sync", "--all")
    check("control: a present project naming an unregistered server still prints the line and exits 1",
          code == 1 and any("not in registry" in l for l in out.splitlines()), "exit %r\n%s" % (code, out[-1500:]))


def upgrade_cases():
    """A machine whose ~/.claude/settings.json holds the rows plasma wrote before `-P` (`python3 <script>`) and the retired
    memory_doctor row: two applies leave exactly one entry per plasma row, each with `-P`, none of the old, and the retired row
    (which keeps its pre-`-P` spelling) still goes. Red before the code (11e610c2): "upgrade: no plasma row carries -P -- [...]";
    under a naive `-P` for every python3 call in lib.hook_command: "upgrade: the retired memory_doctor row is gone -- 1 left" (the
    row written with its old spelling no longer equals the one plasma renders)."""
    top = os.path.join(TOY, "w-upgrade")
    engine, env, _ = test_adapters.world(top, None, edit=linux_only_and_absent)
    settings = os.path.join(env["HOME"], ".claude", "settings.json")
    code, out = test_adapters.plasma(engine, env, "sync", "--apply", "--all")
    check("upgrade: the first sync exits 0", code == 0, out[-800:])

    def without_p(h):
        h = dict(h)
        if isinstance(h.get("args"), list) and h["args"][:1] == ["-P"]:
            h["args"] = h["args"][1:]
        elif isinstance(h.get("command"), str):
            h["command"] = h["command"].replace(" -P ", " ", 1)
        return h

    doc = json.loads(read(settings))
    plasma_marks = [m for m in PY_MARKERS if sysutil.LINUX or m != "guard_tool_use.py --consent"]
    old = set()
    for groups in doc["hooks"].values():
        for g in groups:
            g["hooks"] = [without_p(h) if any(m in lib.hook_text(h) for m in plasma_marks) else h for h in g["hooks"]]
            old.update(lib.hook_line(h) for h in g["hooks"] if any(m in lib.hook_text(h) for m in plasma_marks))
    retired = lib.hook_command("python3", os.path.join(os.path.realpath(engine), "scripts", "sync", "memory_doctor.py"), "--hook")
    doc["hooks"]["SessionStart"].append({"hooks": [dict({"type": "command", "timeout": 15}, **lib.hook_fields(retired))]})
    with open(settings, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    check("upgrade: the world holds the old rows (control)", len(old) == len(plasma_marks) and all("-P" not in lib.hook_text(lib.hook_fields(o)).split() for o in old), old)

    for n in (1, 2):
        code, out = test_adapters.plasma(engine, env, "sync", "--apply", "--all")
        check("upgrade: apply %d exits 0" % n, code == 0, out[-800:])
    entries = [h for groups in json.loads(read(settings))["hooks"].values() for g in groups for h in g["hooks"]]
    for mark in plasma_marks:
        mine = [h for h in entries if mark in lib.hook_text(h)]
        check("upgrade: exactly one %s entry, carrying -P" % mark,
              len(mine) == 1 and "-P" in lib.hook_text(mine[0]).split()[:3], mine)
    check("upgrade: none of the old rows is left", not [h for h in entries if lib.hook_line(h) in old], entries)
    left = [h for h in entries if "memory_doctor.py" in lib.hook_text(h)]
    check("upgrade: the retired memory_doctor row is gone -- %d left" % len(left), not left, left)


def missing_cases():
    """A machine whose `claude` is not on PATH, or is there and does not run, is told how to install the official one, with its system's
    command from https://code.claude.com/docs/en/setup: init's preflight line (detect), `plasma start` (claude_missing), the
    `integrations` row of plasma doctor and `plasma toolchain`. The one that does not run is the shim mise leaves when
    config/toolchain.json stops listing claude: measured on mise 2026.12.6, the install and the shim stay, and the shim exits 1 with
    "No version is set for shim: claude". The control is a claude that runs: nobody says a word."""
    from plasma import adapters, cli, profiles, toolchain
    commands = {True: "irm https://claude.ai/install.ps1 | iex", False: "curl -fsSL https://claude.ai/install.sh | bash"}
    here = commands[sysutil.WINDOWS]
    bins = {k: os.path.join(TOY, "bin-" + k) for k in ("none", "dead", "works")}
    os.makedirs(bins["none"])
    fakebin.script(bins["dead"], "claude", "import sys\nsys.exit('mise ERROR No version is set for shim: claude')\n")
    fakebin.script(bins["works"], "claude", "print('2.1.300 (Claude Code)')\n")
    saved = os.environ["PATH"], sysutil.WINDOWS, toolchain.MANIFEST
    toolchain.MANIFEST = os.path.join(TOY, "no-toolchain.json")
    try:
        os.environ["PATH"] = bins["none"]
        for windows, command in commands.items():
            sysutil.WINDOWS = windows
            for who, said in (("detect", adapters.get("claude").detect().detail), ("claude_missing", profiles.claude_missing("plasma start"))):
                check("missing: %s names the command of its system (Windows: %s)" % (who, windows),
                      command in said and commands[not windows] not in said, said)
        sysutil.WINDOWS = saved[1]
        for state, path in bins.items():
            os.environ["PATH"] = path
            level = adapters.get("claude").detect().level
            check("missing: detect with claude %s" % state, level == ("PASS" if state == "works" else "WARN"), level)
            rows = [(r.level, here in r.detail) for r in cli.integrations_row() if "claude" in r.detail.lower()]
            check("missing: the integrations row with claude %s" % state, rows == ([] if state == "works" else [("WARN", True)]), rows)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = toolchain.cmd(argparse.Namespace(fix=False))
            said = [(l[:4], here in l) for l in out.getvalue().splitlines() if "claude" in l.lower()]
            check("missing: plasma toolchain with claude %s" % state, (code, said) == (0, [] if state == "works" else [("WARN", True)]), (code, said))
    finally:
        os.environ["PATH"], sysutil.WINDOWS, toolchain.MANIFEST = saved


def dead_or_planted_cases():
    """The second round of missing_cases, on every place that looks for claude and then runs it: detect(), the `profiles` row, `plasma start
    NAME` and the marketplace step (`plasma start @NAME` and `plasma run` are in test_launch.py and test_run.py).
      planted  a claude in the current folder is never run: Windows looks there first, and a `.` on PATH names it anywhere
      dead     the shim mise leaves: the `profiles` row and `plasma start` give the official install command too; on POSIX, where plasma start
               becomes claude, before it does and only for a mise shim (a link to `mise`) that does not run in the folder of the start: one
               that works is silent, and no other claude is asked
      detect   asks from the home folder, with no stdin and a limit that holds, and says why when claude could not be run at all
    Red on the code before the shim was asked (Windows; the two working shims run on POSIX only), five checks, among them:
      FAIL detect: the limit holds when a .cmd's own child hangs -- ... timed out after 3 seconds (and the child had ended by itself)
      FAIL dead: the profiles row asks the version from the home folder too -- ... this one is 1.0.0; upgrade Claude Code
      FAIL dead: a claude that runs in this folder only, and failed here, is not called dead -- ... claude.CMD does not run"""
    from plasma import adapters, launch, marketplace, profiles, toolchain
    here = "irm https://claude.ai/install.ps1 | iex" if sysutil.WINDOWS else "curl -fsSL https://claude.ai/install.sh | bash"
    detect = adapters.get("claude").detect
    top = os.path.join(TOY, "dead")
    ran = os.path.join(top, "planted-ran")
    planted, none, dead, works, project = (os.path.join(top, n) for n in ("planted", "none", "dead", "works", "project"))
    for d in (none, project):
        os.makedirs(d)
    fakebin.script(planted, "claude", "open(%r, 'w').close()\nprint('2.1.300 (Claude Code)')\n" % ran)
    fakebin.script(dead, "claude", "import sys\nsys.exit('mise ERROR No version is set for shim: claude')\n")
    fakebin.script(works, "claude", "print('2.1.300 (Claude Code)')\n")
    execs = []

    def start():
        """(exit code, what plasma start says) of a launcher with no variables."""
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            code = launch.cmd(argparse.Namespace(name="toy", args=[], dry_run=False))
        return code, said.getvalue()

    saved = (os.environ["PATH"], os.getcwd(), os.environ.pop("NoDefaultCurrentDirectoryInExePath", None), sysutil.WINDOWS, os.execvpe,
             launch._launchers, lib.projects, profiles._problem, profiles.definition)
    os.execvpe = lambda *a: execs.append(a[0])  # the real one would end this process
    launch._launchers = lambda doc: ({"toy": {}}, None)
    lib.projects = lambda *a: {"app": {"project_path": project, "profiles": {"default": "code", "offered": {"p": {}}}}}
    profiles._problem = lambda *a: None
    profiles.definition = lambda name: {"instructions": []}
    try:
        os.chdir(planted)
        for path in (none, "."):
            os.environ["PATH"] = path
            for who, call in (("detect", lambda: detect().level == "WARN"), ("the profiles row", lambda: profiles.doctor_row().level == "FAIL"),
                              ("plasma start", lambda: start()[0] == 127),
                              ("the marketplace step", lambda: "is not on PATH" in marketplace.register(True, "toy", "toy", project)[0])):
                ok = call()
                check("planted: %s takes no claude of the current folder (PATH %s)" % (who, "." if path == "." else "with none"),
                      ok and not os.path.exists(ran) and not execs, (ok, os.path.exists(ran), execs))
                if os.path.exists(ran):
                    os.remove(ran)
                execs.clear()
        os.chdir(project)
        os.environ["PATH"] = dead
        row = profiles.doctor_row()
        check("dead: the profiles row names the command", row.level == "FAIL" and here in row.detail, row)
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            launch.cannot_exec("plasma start", "claude", OSError(2, "no interpreter"))
        check("dead: a claude that cannot be started names the command and not the pin", here in said.getvalue() and "plasma toolchain" not in said.getvalue(),
              said.getvalue())
        if sysutil.WINDOWS:
            code, text = start()
            check("dead: plasma start keeps the exit code and names the command", code == 1 and here in text, (code, text))
            os.environ["PATH"] = works
            check("dead: plasma start with a claude that works says nothing (control)", start() == (0, ""), "")
            pathext = os.environ["PATHEXT"]
            os.environ["PATHEXT"] = ""
            check("detect: an empty PATHEXT is the default list", detect().level == "PASS", detect())
            os.environ["PATHEXT"] = pathext
        os.environ["PATH"] = works
        row = profiles.doctor_row()
        check("dead: the profiles row with a claude that works is a PASS (control)", row.level == "PASS", row)
        by_folder = os.path.join(top, "by-folder")
        fakebin.script(by_folder, "claude", "import os\nprint('2.1.300' if os.path.realpath(os.getcwd()) == os.path.realpath(%r) else '1.0.0')\n" % lib.HOME)
        os.environ["PATH"] = by_folder
        row = profiles.doctor_row()
        check("dead: the profiles row asks the version from the home folder too", row.level == "PASS", row)

        if sysutil.can_symlink():
            sysutil.WINDOWS = False
            asked = os.path.join(top, "asked")
            runs = {"dead": "exit 1", "works": "exit 0", "works in this folder": '[ "$(pwd -P)" = "%s" ]' % os.path.realpath(project)}
            for target, state in (("mise", "dead"), ("mise", "works"), ("mise", "works in this folder"), ("2.1.300", "dead")):
                if saved[3] and state != "dead":
                    print("NOT RUN: a mise shim that %s: Windows runs no #! file" % state)
                    continue
                d = os.path.join(top, "posix", target, state)
                os.makedirs(d)
                with open(os.path.join(d, target), "w") as fh:
                    fh.write("#!/bin/sh\necho >'%s'\n%s\n" % (asked, runs[state]))
                os.chmod(os.path.join(d, target), 0o755)
                sandbox.link(os.path.join(d, target), os.path.join(d, "claude"))
                os.environ["PATH"] = d
                text = start()[1]
                check("dead: POSIX, plasma start becomes claude (%s, %s), and names the command first only for a mise shim that does not run" % (target, state),
                      len(execs) == 1 and ("does not run" in text and "https://claude.ai/install.sh" in text if (target, state) == ("mise", "dead") else not text),
                      (execs, text))
                if not saved[3]:
                    check("dead: POSIX, plasma start asks only a mise shim (%s, %s)" % (target, state), os.path.exists(asked) == (target == "mise"), "")
                    if os.path.exists(asked):
                        os.remove(asked)
                execs.clear()
            sysutil.WINDOWS = saved[3]
        else:
            print("NOT RUN: the mise shim of a POSIX system: this system refuses symbolic links")

        cwd_dir = os.path.join(top, "project-only")
        fakebin.script(cwd_dir, "claude", "import os, sys\nsys.exit(int(os.path.realpath(os.getcwd()) != os.path.realpath(%r)))\n" % project)
        os.environ["PATH"] = cwd_dir
        check("detect: a claude that only the project's own mise file starts is dead", detect().level == "WARN", detect())
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            launch.say_if_dead("plasma start", 3, time.monotonic(), {"PATH": cwd_dir})
        check("dead: a claude that runs in this folder only, and failed here, is not called dead", not said.getvalue(), said.getvalue())
        check("detect: the hint says that the official one comes before any other claude", "before any other claude" in detect().detail, detect())
        broken = os.path.join(top, "broken")
        os.makedirs(broken)
        exe = os.path.join(broken, "claude.exe" if sysutil.WINDOWS else "claude")
        with open(exe, "w") as fh:
            fh.write("not a program\n" if sysutil.WINDOWS else "#!/nonexistent/interpreter\n")
        os.chmod(exe, 0o755)
        os.environ["PATH"] = broken
        check("detect: a claude that could not be run gives the reason", "Error: " in detect().detail and "exit None" not in detect().detail, detect())
        if sysutil.WINDOWS:  # the .cmd is ended at the limit, the program it started is not: detect() has to answer before that one ends
            hangs, release, ended = (os.path.join(top, n) for n in ("hangs", "release", "ended"))
            fakebin.script(hangs, "claude", "import os, time\nend = time.monotonic() + 20\nwhile not os.path.exists(%r) and time.monotonic() < end:\n"
                           "    time.sleep(0.05)\nopen(%r, 'w').close()\n" % (release, ended))
            os.environ["PATH"] = hangs
            real = toolchain.tool_run
            toolchain.tool_run = lambda argv, timeout, **kw: real(argv, 3, **kw)
            try:
                said = detect().detail
            finally:
                toolchain.tool_run = real
            check("detect: the limit holds when a .cmd's own child hangs", "TimeoutExpired" in said and not os.path.exists(ended), said)
            open(release, "w").close()
            end = time.monotonic() + 30
            while not os.path.exists(ended) and time.monotonic() < end:
                time.sleep(0.05)
        stdin_dir = os.path.join(top, "stdin")
        fakebin.script(stdin_dir, "claude", "import sys\nsys.exit(int(bool(sys.stdin.read())))\n")
        r = subprocess.run([sys.executable, "-c", "from plasma import lib, adapters; print(adapters.get('claude').detect().level)"], cwd=sandbox.PLASMA,
                           env=sandbox.bare_env(HOME, TOY, PATH=stdin_dir), input="typed\n", capture_output=True, text=True, timeout=60)
        check("detect: claude --version gets no stdin", r.stdout.strip() == "PASS", r.stdout + r.stderr)
    finally:
        os.environ["PATH"] = saved[0]
        os.chdir(saved[1])
        if saved[2] is not None:
            os.environ["NoDefaultCurrentDirectoryInExePath"] = saved[2]
        (sysutil.WINDOWS, os.execvpe, launch._launchers, lib.projects, profiles._problem, profiles.definition) = saved[3:]


def main():
    rendering()
    missing_cases()
    dead_or_planted_cases()
    world()
    machine_cases()
    absent_unregistered_cases()
    upgrade_cases()
    sandbox.cleanup(failed=bool(failures))


if __name__ == "__main__":
    main()
    for f in failures:
        print("FAIL", f)
    print("%s: %d checks, %d failures" % ("FAIL" if failures else "ok", looked[0], len(failures)))
    sys.exit(1 if failures else 0)
