#!/usr/bin/env python3
"""Codex adapter (forge/adapters/codex.py, forge/hooks.py, forge/mcp.py):

  hooks       ~/.codex/hooks.json renders `command` (POSIX) and `commandWindows` (Windows, no nested quotes, safe
              quoting for paths with spaces); Orca-shaped foreign hook rows survive applied syncs untouched
  mcp merge   <project>/.codex/config.toml merges by table/key: preserves foreign tables AND preserves an
              Orca-written `enabled = false` (or other non-forge key) inside a forge-managed `[mcp_servers.<name>]`
              table across syncs; when Codex or codex_harness is off, only forge's tables go
  deny rules  <project>/.codex/rules/forge.rules renders Starlark `prefix_rule(pattern=[...], decision="forbidden",
              justification=...)` rules for secret stores; removed when Codex is off, codex_harness is off, or on
              uninstall (never removing a hand-written file without forge's header)
  trust gate  `codex trust` doctor row checks ~/.codex/config.toml `[projects."<path>"]` `trust_level = "trusted"`
              for managed projects: PASS when trusted, FAIL naming the project and how to trust it when missing or
              untrusted, SKIP when Codex is off
  gaps        codex.CAPABILITIES names AGENTS.local.md, common_opt_out and common_exclude, matching doctor's
              `harness gaps` row

Everything runs in-process against a toy HOME and toy checkout paths (including a path with spaces); nothing real
is read or written, and no test depends on symbolic links so the full suite runs on both Windows and POSIX.
"""
import ast
import copy
import importlib
import json
import os
import shutil
import subprocess
import sys
import tomllib

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("adapter-codex-test-")
HOME = os.path.join(TOY, "my home")
CODEX_HOME = os.path.join(HOME, ".codex")
os.makedirs(CODEX_HOME)
sandbox.set_home(HOME)  # before forge import: HOME-derived constants are computed there
for var in ("CLAUDE_PROJECT_DIR", "FORGE_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME",
            "MISE_CONFIG_DIR", "MISE_PYTHON_DEFAULT_PACKAGES_FILE"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.FORGE)
from forge import lib, sysutil  # noqa: E402
# The cases switch consent or Hindsight on and test what forge does with them; off Linux forge does none of it
# (lib.LINUX_ONLY_INTEGRATIONS, whose gate tests/test_lib.py and tests/test_adapter_claude.py test): here they run as on Linux.
lib.LINUX_ONLY_INTEGRATIONS = ()

lib.SETTINGS = os.path.join(TOY, "forge-0.json")
with open(lib.SETTINGS, "w", encoding="utf-8", newline="\n") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)

from forge import adapters, cli, hooks, mcp, owned, skills, uninstall  # noqa: E402

assert lib.HOME == HOME, "forge/lib.py saw the real HOME"
lib.may_write = lambda: (True, "")
lib.CODEX_HOME = CODEX_HOME
lib.STATE = os.path.join(HOME, ".local", "state", "forge")
lib.LOCK = os.path.join(lib.STATE, "sync.lock")
lib.PROJECTS = os.path.join(TOY, "config", "projects")
os.makedirs(lib.PROJECTS, exist_ok=True)

failures, looked = [], [0]
_cfg_n = [0]


def check(label, ok, detail=""):
    looked[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:700]))


def set_forge_json(codex=True, harness=True, **extra):
    _cfg_n[0] += 1
    doc = {"integrations": {"codex": codex, "hindsight": False, "consent": False},
           "codex_harness": harness, "user_settings": {}, "user_hooks": []}
    doc.update(extra)
    path = os.path.join(TOY, "forge-%d.json" % _cfg_n[0])
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh)
    lib.SETTINGS = path
    lib.settings.cache_clear()
    importlib.reload(hooks)
    hooks.CODEX_HOOKS = os.path.join(CODEX_HOME, "hooks.json")
    hooks.USER_SETTINGS = os.path.join(HOME, ".claude", "settings.json")
    return hooks


def read(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def seed(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def git_repo(path):
    os.makedirs(path, exist_ok=True)
    subprocess.run(["git", "-C", path, "init", "-q"], check=True, env=dict(os.environ, **sandbox.GIT_ENV))


def has_nested_quotes(cmd):
    """True when `cmd` holds nested/doubled double-quote or mixed-quote sequences that break shells."""
    return any(bad in cmd for bad in ('""', "'\"", "\"'"))


# --------------------------------------------------------------------------------------------- 1. Hooks
def test_hooks():
    """Codex hooks render `command` (POSIX) + `commandWindows` (PowerShell `& '...'` single-quoted,
    immune to spaces, `$foo`, `"`, `'`), with Orca-shaped foreign hook rows untouched across syncs."""
    spaced_root = os.path.join(TOY, "my $foo O'Brien forge")
    os.makedirs(os.path.join(spaced_root, "hooks"), exist_ok=True)
    toy_row = {"event": "UserPromptSubmit", "command": "python3 <ROOT>/hooks/toy_codex.py --flag",
               "timeout": 15, "marker": "toy_codex.py", "matcher": None, "agents": ["claude", "codex"]}

    saved_root, saved_win = lib.ROOT, sysutil.WINDOWS
    try:
        orca_cmd = os.path.join(HOME, ".orca", "agent-hooks", "codex-hook.sh").replace("\\", "/")
        orca_win = "& '%s'" % os.path.join(HOME, ".orca", "agent-hooks", "codex-hook.cmd").replace("\\", "/")
        orca_row = {"type": "command", "command": orca_cmd, "commandWindows": orca_win}

        for mode_label, win_flag in (("POSIX", False), ("Windows", True)):
            lib.ROOT = spaced_root
            sysutil.WINDOWS = win_flag
            h = set_forge_json(codex=True, harness=True, user_hooks=[toy_row],
                               integrations={"codex": True, "hindsight": True, "consent": False})
            doc = {"hooks": {
                "UserPromptSubmit": [{"hooks": [copy.deepcopy(orca_row)]}],
                "Stop": [{"hooks": [copy.deepcopy(orca_row)]}],
            }}
            h.reconcile(doc, h.CODEX)
            all_entries = [(ev, entry) for ev, groups in doc.get("hooks", {}).items()
                           for g in groups for entry in g.get("hooks", [])]
            forge_entries = [(ev, e) for ev, e in all_entries if e != orca_row]

            check("hooks (%s): forge wrote Codex hook entries" % mode_label, len(forge_entries) >= 2, forge_entries)
            check("hooks (%s): every forge entry has string `command` and PowerShell `&` `commandWindows` and no `args`" % mode_label,
                  bool(forge_entries) and all(
                      isinstance(e.get("command"), str) and e["command"].strip()
                      and isinstance(e.get("commandWindows"), str) and e["commandWindows"].startswith("& '")
                      and "args" not in e
                      for _, e in forge_entries),
                  forge_entries)
            check("hooks (%s): no forge entry has nested quotes in commandWindows" % mode_label,
                  bool(forge_entries) and all(
                      not has_nested_quotes(e.get("commandWindows", ""))
                      for _, e in forge_entries),
                  forge_entries)
            spaced_entries = [e for _, e in forge_entries if "toy_codex.py" in e.get("command", "")]
            want_ps_script = "'%s'" % (spaced_root.replace("\\", "/").replace("'", "''") + "/hooks/toy_codex.py")
            check("hooks (%s): path with spaces, $foo, and apostrophe uses PowerShell single-quoted call operator" % mode_label,
                  len(spaced_entries) == 1
                  and spaced_entries[0].get("commandWindows", "").startswith("& '")
                  and want_ps_script in spaced_entries[0].get("commandWindows", ""),
                  (want_ps_script, spaced_entries))
            check("hooks (%s): Orca hook rows preserved intact" % mode_label,
                  ("UserPromptSubmit", orca_row) in all_entries and ("Stop", orca_row) in all_entries,
                  all_entries)
            check("hooks (%s): second reconcile is idempotent" % mode_label,
                  h.reconcile(doc, h.CODEX) == [], doc)

        # Live PowerShell execution probe on Windows (verifies B1: spaces + $foo + apostrophe -> rc=0)
        ps = shutil.which("powershell") or shutil.which("pwsh")
        if sysutil.WINDOWS and ps:
            probe_script = os.path.join(spaced_root, "hooks", "toy_codex.py")
            seed(probe_script, "import sys\nprint('PS_OK:' + '|'.join(sys.argv[1:]))\n")
            lib.ROOT = spaced_root
            sysutil.WINDOWS = True
            h = set_forge_json(codex=True, harness=True, user_hooks=[toy_row],
                               integrations={"codex": True, "hindsight": False, "consent": False})
            ps_cmd = h.codex_hook_fields(h._expand(toy_row["command"]))["commandWindows"]
            # CI run 47716783923 (windows-latest): "subprocess.TimeoutExpired: Command '[...powershell.EXE', '-NoProfile', '-Command', ..." at timeout=20:
            # a cold runner starts PowerShell slowly and an inherited stdin can keep it waiting. stdin is closed and the cap is 120 s; a
            # timeout is NOT RUN (the probe never ran), not a traceback and not a PASS.
            try:
                r = subprocess.run([ps, "-NoProfile", "-NonInteractive", "-Command", ps_cmd], stdin=subprocess.DEVNULL,
                                   capture_output=True, text=True, timeout=120,
                                   env=dict(os.environ, foo="SHOULD_NOT_EXPAND"))
            except subprocess.TimeoutExpired:
                r = None
                print("NOT RUN, NOT ARMED: hooks (B1 live PowerShell): PowerShell did not answer in 120 s")
            if r is not None:
                check("hooks (B1 live PowerShell): commandWindows runs cleanly with spaces, $foo, and apostrophe (rc=0)",
                      r.returncode == 0 and r.stdout.strip() == "PS_OK:--flag",
                      (r.returncode, ps_cmd, r.stdout, r.stderr))

        # Full disk round-trip via write_codex_hooks on this host OS
        lib.ROOT = spaced_root
        sysutil.WINDOWS = saved_win
        h = set_forge_json(codex=True, harness=True, user_hooks=[toy_row],
                           integrations={"codex": True, "hindsight": True, "consent": False})
        seed(h.CODEX_HOOKS, json.dumps({"hooks": {
            "UserPromptSubmit": [{"hooks": [copy.deepcopy(orca_row)]}],
            "Stop": [{"hooks": [copy.deepcopy(orca_row)]}],
        }}, indent=2))
        h.write_codex_hooks(lib.Ctx(True, None, True))
        disk_doc = json.loads(read(h.CODEX_HOOKS))
        disk_entries = [(ev, e) for ev, groups in disk_doc.get("hooks", {}).items()
                        for g in groups for e in g.get("hooks", [])]
        check("hooks (disk): Orca hook rows survive write_codex_hooks",
              ("UserPromptSubmit", orca_row) in disk_entries and ("Stop", orca_row) in disk_entries, disk_entries)
        before = open(h.CODEX_HOOKS, "rb").read()
        line2 = h.write_codex_hooks(lib.Ctx(True, None, True))
        check("hooks (disk): second write_codex_hooks is already current and keeps bytes",
              "already current" in line2 and open(h.CODEX_HOOKS, "rb").read() == before, line2)
    finally:
        lib.ROOT, sysutil.WINDOWS = saved_root, saved_win
        set_forge_json(codex=True, harness=True)


# ----------------------------------------------------------------------------------------- 2. MCP Merge
def test_mcp_merge():
    """`.codex/config.toml` merges by table/key: preserves Orca's `enabled = false` under a forge table
    AND preserves foreign tables and top-level keys across repeated syncs; drops only forge's when off."""
    proj = os.path.join(TOY, "proj-merge")
    git_repo(proj)
    cfg = os.path.join(proj, ".codex", "config.toml")
    registry = {
        "toy-a": {"command": "node", "args": ["a.js"], "env": {"TOKEN": "${SECRET_A}"}},
        "toy-b": {"url": "https://192.0.2.1/mcp"},
        "toy-retired": {"command": "node", "args": ["old.js"]},
    }
    secrets = {"SECRET_A": "resolved-a-val"}
    prof = {"project": "proj-merge", "project_path": proj, "servers": ["toy-a", "toy-b"], "env": {"APP_ENV": "dev"}}

    initial = (
        '# user settings\n'
        'model = "gpt-5"\n\n'
        '[profiles.review]\n'
        'model = "o3"\n\n'
        '[mcp_servers.orca-todo]\n'
        'command = "orca"\n'
        'args = ["mcp", "connect", "todo"]\n\n'
        '[mcp_servers.orca-todo.env]\n'
        'ORCA_USER_DATA_PATH = "/opt/orca"\n\n'
        '[mcp_servers."toy-a"]\n'
        'command = "node"\n'
        'args = ["stale.js"]\n'
        'enabled = false\n'
        'startup_timeout_sec = 45\n\n'
        '[mcp_servers."toy-retired"]\n'
        'command = "node"\n'
        'args = ["old.js"]\n'
    )
    seed(cfg, initial)

    set_forge_json(codex=True, harness=True)
    errors = []
    line = mcp.write_codex_project_mcp(lib.Ctx(True, None, True), prof, ["toy-a", "toy-b"], registry, secrets, errors)
    check("mcp merge: sync succeeds with no errors", not errors and "codex mcp" in (line or ""), (line, errors))
    doc = tomllib.loads(read(cfg))
    check("mcp merge: Orca `enabled = false` preserved inside forge [mcp_servers.toy-a]",
          doc.get("mcp_servers", {}).get("toy-a", {}).get("enabled") is False,
          doc.get("mcp_servers", {}).get("toy-a"))
    check("mcp merge: extra non-forge key `startup_timeout_sec` preserved inside forge [mcp_servers.toy-a]",
          doc.get("mcp_servers", {}).get("toy-a", {}).get("startup_timeout_sec") == 45,
          doc.get("mcp_servers", {}).get("toy-a"))
    check("mcp merge: forge updated toy-a args and resolved env secret",
          doc.get("mcp_servers", {}).get("toy-a", {}).get("args") == ["a.js"]
          and doc.get("mcp_servers", {}).get("toy-a", {}).get("env") == {"TOKEN": "resolved-a-val"},
          doc.get("mcp_servers", {}).get("toy-a"))
    check("mcp merge: forge added toy-b and dropped unselected registry server toy-retired",
          "toy-b" in doc.get("mcp_servers", {}) and "toy-retired" not in doc.get("mcp_servers", {}),
          sorted(doc.get("mcp_servers", {})))
    check("mcp merge: foreign top-level key, foreign table, and foreign MCP server preserved",
          doc.get("model") == "gpt-5"
          and doc.get("profiles") == {"review": {"model": "o3"}}
          and doc.get("mcp_servers", {}).get("orca-todo") == {
              "command": "orca", "args": ["mcp", "connect", "todo"], "env": {"ORCA_USER_DATA_PATH": "/opt/orca"}},
          doc)

    # Idempotence on a second sync
    before = open(cfg, "rb").read()
    errors2 = []
    line2 = mcp.write_codex_project_mcp(lib.Ctx(True, None, True), prof, ["toy-a", "toy-b"], registry, secrets, errors2)
    check("mcp merge: second sync is already current and preserves bytes",
          not errors2 and "already current" in (line2 or "") and open(cfg, "rb").read() == before, (line2, errors2))

    # Turning codex_harness off drops only forge's servers and policy, keeping foreign tables
    set_forge_json(codex=True, harness=False)
    errors3 = []
    mcp.drop_codex_project_mcp(lib.Ctx(True, None, True), prof, registry, errors3)
    after_off = tomllib.loads(read(cfg))
    check("mcp merge -> harness off: forge servers & policy gone, foreign tables kept",
          not errors3
          and sorted(after_off.get("mcp_servers", {})) == ["orca-todo"]
          and after_off.get("model") == "gpt-5"
          and after_off.get("profiles") == {"review": {"model": "o3"}}
          and "shell_environment_policy" not in after_off,
          after_off)

    # B2 regression 1: unparseable TOML fails closed and preserves existing bytes untouched
    set_forge_json(codex=True, harness=True)
    bad_toml = '[features]\nunified_exec = true\n[broken\n'
    seed(cfg, bad_toml)
    errs = []
    line_bad = mcp.write_codex_project_mcp(lib.Ctx(True, None, True), prof, ["toy-a"], registry, secrets, errs)
    check("mcp merge (B2): unparseable TOML fails closed ('!' line) and leaves file untouched",
          isinstance(line_bad, str) and line_bad.lstrip().startswith("!") and read(cfg) == bad_toml,
          (line_bad, read(cfg)))

    # B2 regression 2: inline managed server in [mcp_servers] alongside foreign tables fails closed
    inline_toml = (
        '[features]\nunified_exec = true\n\n'
        '[projects."/srv/a"]\ntrust_level = "trusted"\n\n'
        '[mcp_servers]\n'
        'other = { command = "other" }\n'
        'toy-a = { command = "node", enabled = false }\n'
    )
    seed(cfg, inline_toml)
    errs = []
    line_inline = mcp.write_codex_project_mcp(lib.Ctx(True, None, True), prof, ["toy-a"], registry, secrets, errs)
    check("mcp merge (B2): inline managed server fails closed ('!' line) without wiping [features], [projects], or other",
          isinstance(line_inline, str) and line_inline.lstrip().startswith("!") and read(cfg) == inline_toml,
          (line_inline, read(cfg)))

    # B2 regression 3: multiline string containing a managed header merges cleanly without wiping foreign tables
    ml_toml = (
        '[features]\n'
        'unified_exec = true\n'
        'note = """\n'
        '[mcp_servers."toy-a"]\n'
        'command = "fake-inside-string"\n'
        '"""\n\n'
        '[projects."/srv/a"]\n'
        'trust_level = "trusted"\n\n'
        '[mcp_servers.other]\n'
        'command = "other"\n\n'
        '[mcp_servers."toy-a"]\n'
        'command = "node"\n'
        'enabled = false\n'
    )
    seed(cfg, ml_toml)
    errs = []
    line_ml = mcp.write_codex_project_mcp(lib.Ctx(True, None, True), prof, ["toy-a"], registry, secrets, errs)
    ml_doc = tomllib.loads(read(cfg))
    check("mcp merge (B2): multiline string matching managed header preserves [features], note, [projects], and other",
          not errs and not (line_ml or "").lstrip().startswith("!")
          and ml_doc.get("features", {}).get("unified_exec") is True
          and '[mcp_servers."toy-a"]' in ml_doc.get("features", {}).get("note", "")
          and ml_doc.get("projects", {}).get("/srv/a", {}).get("trust_level") == "trusted"
          and ml_doc.get("mcp_servers", {}).get("other") == {"command": "other"}
          and ml_doc.get("mcp_servers", {}).get("toy-a", {}).get("enabled") is False,
          (line_ml, ml_doc))

    # SF1 regression: nested sub-tables under [shell_environment_policy] (e.g. .filters) preserved
    pol_toml = (
        '[shell_environment_policy]\n'
        'inherit = "core"\n'
        'exclude = ["*SECRET*"]\n\n'
        '[shell_environment_policy.filters]\n'
        'include_only = ["PATH", "HOME"]\n\n'
        '[shell_environment_policy.set]\n'
        'APP_ENV = "old"\n'
    )
    seed(cfg, pol_toml)
    errs = []
    line_pol = mcp.write_codex_project_mcp(lib.Ctx(True, None, True), prof, ["toy-a"], registry, secrets, errs)
    pol_doc = tomllib.loads(read(cfg))
    check("mcp merge (SF1): nested [shell_environment_policy.filters] preserved across sync",
          not errs and not (line_pol or "").lstrip().startswith("!")
          and pol_doc.get("shell_environment_policy", {}).get("filters") == {"include_only": ["PATH", "HOME"]}
          and pol_doc.get("shell_environment_policy", {}).get("exclude") == ["*SECRET*"]
          and pol_doc.get("shell_environment_policy", {}).get("set", {}).get("APP_ENV") == "dev",
          (line_pol, pol_doc))
    before_pol = open(cfg, "rb").read()
    line_pol2 = mcp.write_codex_project_mcp(lib.Ctx(True, None, True), prof, ["toy-a"], registry, secrets, [])
    check("mcp merge (SF1): second sync with [shell_environment_policy.filters] is idempotent",
          "already current" in (line_pol2 or "") and open(cfg, "rb").read() == before_pol, line_pol2)


# ---------------------------------------------------------------------------------------- 3. Deny Rules
def test_deny_rules():
    """`.codex/rules/forge.rules` renders Starlark `prefix_rule(..., decision="forbidden")` for secret stores,
    is removed when Codex is off / codex_harness is off / uninstall, and never deletes an unmanaged file."""
    codex = adapters.get("codex")
    proj = os.path.join(TOY, "proj-rules")
    git_repo(proj)
    rules_path = os.path.join(proj, ".codex", "rules", "forge.rules")
    prof = {"project": "proj-rules", "project_path": proj, "servers": []}
    p_obj = adapters.base.Project(lib.Ctx(True, None, True), "proj-rules",
                                  os.path.join(lib.PROJECTS, "proj-rules.claude.json"),
                                  prof, [], {}, {}, [])

    set_forge_json(codex=True, harness=True)
    lines = codex.sync_project(p_obj)
    check("deny rules: .codex/rules/forge.rules written when codex + codex_harness on",
          os.path.isfile(rules_path), lines)
    text = read(rules_path) if os.path.isfile(rules_path) else ""
    parsed_ok = False
    calls = []
    if text:
        try:
            tree = ast.parse(text)
            calls = [n.value for n in tree.body if isinstance(n, ast.Expr) and isinstance(n.value, ast.Call)]
            parsed_ok = True
        except SyntaxError:
            parsed_ok = False
    check("deny rules: valid Starlark/Python AST of prefix_rule() calls",
          parsed_ok and len(calls) >= 5
          and all(isinstance(c.func, ast.Name) and c.func.id == "prefix_rule" for c in calls),
          (parsed_ok, len(calls), text[:300]))
    check("deny rules: every prefix_rule sets pattern=[...], decision='forbidden', justification=...",
          bool(calls) and all(
              {kw.arg for kw in c.keywords} >= {"pattern", "decision", "justification"}
              and any(kw.arg == "decision" and isinstance(kw.value, ast.Constant) and kw.value.value == "forbidden"
                      for kw in c.keywords)
              for c in calls),
          text[:400])
    check("deny rules: covers forge credentials and standard secret stores (.npmrc, .aws/credentials, .ssh/id_rsa)",
          all(s in text for s in ("credentials", ".npmrc", ".aws/credentials", ".ssh/id_rsa")),
          text[:600])

    # Dry-run when already current does not report a change
    dry_p = adapters.base.Project(lib.Ctx(False, None, True), "proj-rules",
                                  os.path.join(lib.PROJECTS, "proj-rules.claude.json"),
                                  prof, [], {}, {}, [])
    dry_lines = codex.sync_project(dry_p)
    check("deny rules: dry-run after apply reports already current",
          any("forge.rules" in l and "already current" in l for l in dry_lines), dry_lines)

    # Codex off removes forge-managed forge.rules
    set_forge_json(codex=False, harness=True)
    codex.off_project(p_obj)
    check("deny rules: removed when Codex is turned off", not os.path.exists(rules_path), rules_path)

    # Re-create, then remove via uninstall (by construction, with no owned.json)
    set_forge_json(codex=True, harness=True)
    codex.sync_project(p_obj)
    check("deny rules: re-created when Codex back on (control)", os.path.isfile(rules_path), "")
    set_forge_json(codex=False, harness=False)
    fake_scope = type("Scope", (), {
        "has": lambda self, *what: "codex" in what or "whole" in what,
        "ppaths": [proj],
    })()
    run = uninstall.Run(apply=True)
    removed = codex.uninstall(run, fake_scope)
    run.commit()
    check("deny rules: removed by codex.uninstall", removed >= 1 and not os.path.exists(rules_path), (removed, os.path.exists(rules_path)))

    # Negative control: a hand-written file without forge's header is NOT deleted when Codex is off
    custom_body = '# custom user rules\nprefix_rule(pattern=["rm"], decision="forbidden", justification="mine")\n'
    seed(rules_path, custom_body)
    set_forge_json(codex=False, harness=False)
    codex.off_project(p_obj)
    check("deny rules: hand-written forge.rules without forge header is left alone when off",
          os.path.isfile(rules_path) and read(rules_path) == custom_body, "")

    # SF3a: hand-written forge.rules without forge header is REFUSED (never overwritten) when Codex is ON
    set_forge_json(codex=True, harness=True)
    refused_lines = codex.sync_project(p_obj)
    check("deny rules (SF3): hand-written unowned forge.rules is NOT overwritten when Codex is on",
          any(l.lstrip().startswith("!") and "forge.rules" in l for l in refused_lines)
          and read(rules_path) == custom_body,
          (refused_lines, read(rules_path)))

    # SF3b: rendered rules cover forward-slash, Windows backslash, and relative credential paths
    win_rules = codex.render_rules(root="C:\\src\\forge", windows=True)
    check("deny rules (SF3): Windows rules emit forward-slash, backslash, and relative credential paths",
          "C:/src/forge/credentials/secrets.json" in win_rules
          and "C:\\\\src\\\\forge\\\\credentials\\\\secrets.json" in win_rules
          and '"credentials/secrets.json"' in win_rules
          and '"credentials\\\\secrets.json"' in win_rules,
          win_rules[:900])

    # Council of Part 7 (Seat 2 SF3 + Seat 1 SF4): the agy MCP config files and Hindsight's concrete secret files are forbidden
    # by name. Red before the fix: "deny rules (council SF3/SF4): concrete secret files named: missing ['.agents/mcp_config.json',
    # '~/.gemini/config/mcp_config.json', '~/.hindsight/coding-agent.json', '~/.hindsight/control.token',
    # '~/.hindsight/profiles/coding-agent.env']" (only the glob-stripped parent `~/.hindsight` was named, which `cat <file>` does not match).
    CONCRETE = [".agents/mcp_config.json", "~/.gemini/config/mcp_config.json", "~/.hindsight/coding-agent.json",
                "~/.hindsight/control.token", "~/.hindsight/profiles/coding-agent.env"]
    got_paths = codex._secret_rule_paths(root="/srv/toy/forge", windows=False)
    check("deny rules (council SF3/SF4): concrete secret files named: missing %s" % [x for x in CONCRETE if x not in got_paths],
          all(x in got_paths for x in CONCRETE), got_paths)
    check("deny rules (council SF3/SF4): .mcp.json and .codex/config.toml are named too", all(x in got_paths for x in (".mcp.json", ".codex/config.toml")), got_paths)

    # SF3c: live offline verification with `codex execpolicy check` when a runnable codex is on PATH
    codex_bin = shutil.which("codex")
    if codex_bin:
        probe_help = subprocess.run([codex_bin, "execpolicy", "check", "--help"],
                                    capture_output=True, text=True, timeout=15)
        if probe_help.returncode == 0:
            probe_rules = os.path.join(TOY, "probe-execpolicy.rules")
            seed(probe_rules, codex.render_rules(root=sandbox.FORGE, windows=sysutil.WINDOWS))
            r_npm = subprocess.run([codex_bin, "execpolicy", "check", "--pretty", "--rules", probe_rules, "--", "cat", "~/.npmrc"],
                                   capture_output=True, text=True, timeout=20)
            r_rel = subprocess.run([codex_bin, "execpolicy", "check", "--pretty", "--rules", probe_rules, "--", "cat", "credentials/secrets.json"],
                                   capture_output=True, text=True, timeout=20)
            for concrete in CONCRETE:
                r_c = subprocess.run([codex_bin, "execpolicy", "check", "--pretty", "--rules", probe_rules, "--", "cat", concrete],
                                     capture_output=True, text=True, timeout=20)
                check("deny rules (council SF3/SF4 codex execpolicy): cat %s is forbidden" % concrete,
                      r_c.returncode == 0 and '"forbidden"' in r_c.stdout, (r_c.returncode, r_c.stdout, r_c.stderr))
            check("deny rules (SF3 codex execpolicy): cat ~/.npmrc and cat credentials/secrets.json evaluate as forbidden",
                  r_npm.returncode == 0 and '"forbidden"' in r_npm.stdout
                  and r_rel.returncode == 0 and '"forbidden"' in r_rel.stdout,
                  (r_npm.returncode, r_npm.stdout, r_npm.stderr, r_rel.returncode, r_rel.stdout))
        else:
            print("NOT RUN, NOT ARMED: codex execpolicy check (codex on PATH is not runnable on this OS)")

    # SF5: uppercase .CODEX/RULES directory casing on Windows must not spuriously refuse
    if sysutil.WINDOWS:
        proj_case = os.path.join(TOY, "proj-rules-case")
        git_repo(proj_case)
        os.makedirs(os.path.join(proj_case, ".CODEX", "RULES"), exist_ok=True)
        prof_case = {"project": "proj-rules-case", "project_path": proj_case, "servers": []}
        line_case = codex.write_codex_rules(lib.Ctx(True, None, True), prof_case, [])
        check("deny rules (SF5): uppercase .CODEX/RULES casing on Windows succeeds",
              isinstance(line_case, str) and not line_case.lstrip().startswith("!")
              and os.path.isfile(os.path.join(proj_case, ".CODEX", "RULES", "forge.rules")),
              line_case)
        drop_case = codex.drop_codex_rules(lib.Ctx(True, None, True), prof_case)
        check("deny rules (SF5): drop_codex_rules removes forge.rules under uppercase .CODEX/RULES on Windows",
              isinstance(drop_case, str) and "removed" in drop_case
              and not os.path.exists(os.path.join(proj_case, ".CODEX", "RULES", "forge.rules")),
              drop_case)


# ---------------------------------------------------------------------------------------- 4. Trust Gate
def test_trust_gate():
    """Codex `codex trust` doctor row: PASS when trusted, FAIL naming project & fix when missing/untrusted,
    SKIP when Codex is off."""
    codex = adapters.get("codex")
    rows = dict((name, fn) for name, fn, _ in codex.doctor_rows())
    trust_fn = rows.get("codex trust")
    check("trust gate: `codex trust` row registered in codex.doctor_rows()", callable(trust_fn), list(rows))
    if not callable(trust_fn):
        return

    proj_a = os.path.join(TOY, "alpha-app")
    proj_b = os.path.join(TOY, "beta-app")
    os.makedirs(proj_a, exist_ok=True)
    os.makedirs(proj_b, exist_ok=True)
    # Clean lib.PROJECTS and register only our two test projects
    for fn in os.listdir(lib.PROJECTS):
        os.remove(os.path.join(lib.PROJECTS, fn))
    seed(os.path.join(lib.PROJECTS, "alpha-app.claude.json"),
         json.dumps({"project": "alpha-app", "project_path": proj_a}))
    seed(os.path.join(lib.PROJECTS, "beta-app.claude.json"),
         json.dumps({"project": "beta-app", "project_path": proj_b}))

    user_toml = os.path.join(CODEX_HOME, "config.toml")

    # Case 1: Codex off -> SKIP
    set_forge_json(codex=False, harness=False)
    res_skip = trust_fn()
    check("trust gate: SKIP when Codex is off",
          res_skip.level == "SKIP" and "NOT RUN, NOT ARMED" in res_skip.detail, res_skip)

    # Case 1b (SF2): Codex on, codex_harness false -> SKIP (forge writes nothing under .codex/)
    set_forge_json(codex=True, harness=False)
    res_skip_h = trust_fn()
    check("trust gate (SF2): SKIP when codex_harness is false",
          res_skip_h.level == "SKIP" and "NOT RUN, NOT ARMED" in res_skip_h.detail and "codex_harness" in res_skip_h.detail,
          res_skip_h)

    # Case 2 (SF2): Codex + codex_harness on, missing ~/.codex/config.toml -> WARN (not FAIL), naming how to trust
    set_forge_json(codex=True, harness=True)
    if os.path.exists(user_toml):
        os.remove(user_toml)
    res_missing = trust_fn()
    check("trust gate (SF2): WARN (not FAIL) when ~/.codex/config.toml does not exist yet, naming projects & how to trust",
          res_missing.level == "WARN"
          and "alpha-app" in res_missing.detail and "beta-app" in res_missing.detail
          and 'trust_level' in res_missing.detail,
          res_missing)

    # Case 3: Negative control — ~/.codex/config.toml exists with one trusted, one untrusted -> FAIL naming only beta-app
    seed(user_toml,
         '[projects.%s]\ntrust_level = "trusted"\n\n[projects.%s]\ntrust_level = "untrusted"\n'
         % (mcp.toml_str(proj_a), mcp.toml_str(proj_b)))
    res_partial = trust_fn()
    check("trust gate: FAIL when a managed project is untrusted (negative control)",
          res_partial.level == "FAIL"
          and "beta-app" in res_partial.detail
          and "alpha-app" not in res_partial.detail
          and "trust_level" in res_partial.detail,
          res_partial)

    # Case 3b: Negative control — ~/.codex/config.toml exists with other project only, omitting managed projects -> FAIL
    seed(user_toml, '[projects."/somewhere/else"]\ntrust_level = "trusted"\n')
    res_omitted = trust_fn()
    check("trust gate: FAIL when ~/.codex/config.toml exists and omits managed projects",
          res_omitted.level == "FAIL"
          and "alpha-app" in res_omitted.detail and "beta-app" in res_omitted.detail
          and "trust_level" in res_omitted.detail,
          res_omitted)

    # Case 4: Both trusted -> PASS (test forward-slash spelling on Windows too!)
    seed(user_toml,
         '[projects.%s]\ntrust_level = "trusted"\n\n[projects.%s]\ntrust_level = "trusted"\n'
         % (mcp.toml_str(proj_a.replace("\\", "/")), mcp.toml_str(proj_b)))
    res_pass = trust_fn()
    check("trust gate: PASS when all managed projects are trusted",
          res_pass.level == "PASS" and "2" in res_pass.detail, res_pass)


# -------------------------------------------------------------------------------------- 5. Capabilities
def test_capabilities():
    """codex.CAPABILITIES uses skills.SHARED_SKILL_GAP, accurately reports deny rules and names AGENTS.local.md,
    common_opt_out, and common_exclude; `codex skill gaps` doctor row wires skills.skill_trim_gaps()."""
    codex = adapters.get("codex")
    set_forge_json(codex=True, harness=True)
    gaps = adapters.gaps()
    gap_text = "\n".join(r.detail for r in gaps if "Codex" in r.detail)
    check("capabilities: harness gaps names AGENTS.local.md, common_opt_out, and common_exclude",
          all(tok in gap_text for tok in ("AGENTS.local.md", "common_opt_out", "common_exclude")),
          gap_text)
    check("capabilities (SF4): codex.CAPABILITIES['skills'] matches skills.SHARED_SKILL_GAP",
          codex.CAPABILITIES.get("skills") == skills.SHARED_SKILL_GAP
          and "common_skills" in codex.CAPABILITIES.get("skills", "")
          and ".agents/skills" in codex.CAPABILITIES.get("skills", ""),
          (codex.CAPABILITIES.get("skills"), skills.SHARED_SKILL_GAP))
    check("capabilities: deny describes .codex/rules/forge.rules (no longer says 'no native deny rules')",
          "forge.rules" in str(codex.CAPABILITIES.get("deny", "")),
          codex.CAPABILITIES.get("deny"))

    # SF4: skill_trim_gaps() wired into codex doctor_rows()
    rows = dict((name, fn) for name, fn, _ in codex.doctor_rows())
    gaps_fn = rows.get("codex skill gaps")
    check("capabilities (SF4): `codex skill gaps` doctor row registered in codex.doctor_rows()",
          callable(gaps_fn), list(rows))
    if callable(gaps_fn):
        set_forge_json(codex=True, harness=True, skill_keep={
            "common_skills": ["s1"], "common_opt_out": {"app.claude.json": ["s1"]}, "common_exclude": ["other.claude.json"],
        })
        res_g = gaps_fn()
        check("capabilities (SF4): `codex skill gaps` names opted-out and excluded projects",
              res_g.level == "SKIP" and "app.claude.json" in res_g.detail and "other.claude.json" in res_g.detail,
              res_g)
        set_forge_json(codex=True, harness=True, skill_keep={"common_skills": ["s1"], "common_opt_out": {}, "common_exclude": []})
        res_ok = gaps_fn()
        check("capabilities (SF4): `codex skill gaps` PASS when no project opts out or excludes common_skills",
              res_ok.level == "PASS", res_ok)


def main():
    test_hooks()
    test_mcp_merge()
    test_deny_rules()
    test_trust_gate()
    test_capabilities()
    sandbox.cleanup(failed=bool(failures))


if __name__ == "__main__":
    main()
    for f in failures:
        print("FAIL", f)
    print("%s: %d checks, %d failures" % ("FAIL" if failures else "ok", looked[0], len(failures)))
    sys.exit(1 if failures else 0)
