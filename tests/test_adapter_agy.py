#!/usr/bin/env python3
"""Antigravity (`agy`) adapter (forge/adapters/agy.py):

  registry    registered in ADAPTERS with OPTIONAL = True; detect() checks `agy` on PATH (PASS/SKIP)
  skills      ~/.gemini/config/skills.json merges forge's skills/ entry with `include_only` from
              skill_keep.common_skills, preserving foreign entries; removes only forge's entry when off/uninstalled
  hooks       ~/.gemini/config/hooks.json renders forge's PreToolUse guard hook with quoted interpreter and
              script path (safe with spaces), preserving foreign hooks; removes only forge's hook when off/uninstalled
  mcp         <project>/.agents/mcp_config.json resolves `${VAR}` fail-closed from credentials/secrets.json
              (env, headers, and args), merges by exact server key preserving foreign keys (Orca coexistence),
              enforces git-ignore-first, realpath-check against symlinks/junctions, and user-only permissions;
              removes only forge-owned keys when off/uninstalled
  deny        ~/.gemini/antigravity-cli/settings.json writes `permissions.deny` `read_file(<path>)` rules with
              NO trailing `/**` and WITH native drive letter on Windows (never drive-stripped `/Users/...`),
              merging without clobbering user settings; removes only forge-owned rules when off/uninstalled
  doctor      `agy hooks` (actually executes the rendered hook command with a benign allow payload and FAILS on
              missing interpreter / non-zero exit / invalid JSON) and `agy deny` (FAILS when rules are removed);
              both SKIP when agy is off
  capabilities accurately names common_opt_out, common_exclude, agy-symlinks status, AGENTS.local.md, and
              tool-restriction gaps for docs/harness-support.md
  off-state   with agy off in a clean world, writes nothing and prints nothing (byte-identical Linux dry-run)

Everything runs in-process against a toy HOME and toy checkout paths (including paths with spaces); nothing real
is read or written.
"""
import importlib
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("adapter-agy-test-")
HOME = os.path.join(TOY, "my home")
os.makedirs(HOME)
sandbox.set_home(HOME)  # before forge import: HOME-derived constants are computed there
for var in ("CLAUDE_PROJECT_DIR", "FORGE_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME",
            "MISE_CONFIG_DIR", "MISE_PYTHON_DEFAULT_PACKAGES_FILE"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.FORGE)
from forge import lib, sysutil  # noqa: E402

lib.SETTINGS = os.path.join(TOY, "forge-0.json")
with open(lib.SETTINGS, "w", encoding="utf-8", newline="\n") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)

from forge import adapters, owned, uninstall  # noqa: E402

assert lib.HOME == HOME, "forge/lib.py saw the real HOME"
lib.may_write = lambda: (True, "")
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


def set_forge_json(agy_on=True, common_skills=None, **extra):
    _cfg_n[0] += 1
    ints = {k: False for k in lib.INTEGRATIONS}
    ints["agy"] = agy_on
    doc = {
        "integrations": ints,
        "skill_keep": {
            "common_skills": ["toy-common", "toy-shared"] if common_skills is None else list(common_skills),
            "common_opt_out": {},
            "common_exclude": [],
        },
        "user_settings": {},
        "user_hooks": [],
    }
    doc.update(extra)
    path = os.path.join(TOY, "forge-%d.json" % _cfg_n[0])
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh)
    lib.SETTINGS = path
    lib.settings.cache_clear()
    return doc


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


def _get_agy():
    try:
        return adapters.get("agy")
    except StopIteration:
        return None


# --------------------------------------------------------------------------------------------- 1. Registry & detect
def test_registry_and_detect():
    check("registry: 'agy' is in adapters.ADAPTERS", "agy" in adapters.ADAPTERS, adapters.ADAPTERS)
    agy = _get_agy()
    check("registry: adapters.get('agy') returns adapter module", agy is not None, adapters.ADAPTERS)
    if agy is None:
        return None
    check("registry: agy.OPTIONAL is True (off by default)", agy.OPTIONAL is True, agy.OPTIONAL)
    check("registry: 'agy' is in lib.INTEGRATIONS", "agy" in lib.INTEGRATIONS, lib.INTEGRATIONS)

    old_path = os.environ.get("PATH", "")
    fake_bin = os.path.join(TOY, "fake-bin")
    empty_bin = os.path.join(TOY, "empty-bin")
    os.makedirs(empty_bin, exist_ok=True)
    try:
        os.environ["PATH"] = empty_bin
        r_miss = agy.detect()
        check("detect: SKIP when agy not on PATH", r_miss.level == "SKIP" and r_miss.name == "agy", r_miss)
        sandbox.fake_tool(fake_bin, "agy")
        os.environ["PATH"] = fake_bin
        r_hit = agy.detect()
        check("detect: PASS when agy is on PATH", r_hit.level == "PASS" and r_hit.name == "agy", r_hit)
    finally:
        os.environ["PATH"] = old_path
    return agy


# --------------------------------------------------------------------------------------------- 2. Off-state control
def test_off_state_control(agy):
    """When agy is off in a clean world, off_project and off_user write nothing and emit no lines."""
    set_forge_json(agy_on=False)
    proj = os.path.join(TOY, "proj-off")
    git_repo(proj)
    prof = {"project": "proj-off", "project_path": proj, "servers": ["srv-a"]}
    reg = {"srv-a": {"command": "node", "args": ["a.js"]}}
    p_obj = adapters.base.Project(lib.Ctx(True, None, True), "proj-off",
                                  os.path.join(lib.PROJECTS, "proj-off.claude.json"),
                                  prof, ["srv-a"], reg, {}, [])
    plines = agy.off_project(p_obj)
    ulines = agy.off_user(lib.Ctx(True, None, True))
    check("off-state control: off_project writes nothing and returns []",
          plines == [] and not os.path.exists(os.path.join(proj, ".agents")), plines)
    check("off-state control: off_user writes nothing and returns []",
          ulines == [] and not os.path.exists(os.path.join(HOME, ".gemini")), ulines)


# --------------------------------------------------------------------------------------------- 3. Skills JSON
def test_skills_json(agy):
    """~/.gemini/config/skills.json writes forge's skills/ with include_only from common_skills, preserves
    foreign entries, and removes only forge's entry when off."""
    skills_path = os.path.join(HOME, ".gemini", "config", "skills.json")
    foreign_entry = {"path": "/foreign/team/skills", "exclude": ["wip-.*"]}
    seed(skills_path, json.dumps({"entries": [foreign_entry], "inherits": [{"path": "/other/skills.json"}]}, indent=2) + "\n")

    set_forge_json(agy_on=True, common_skills=["alpha-skill", "beta-skill"])
    lines = agy.sync_user(lib.Ctx(True, None, True))
    doc = json.loads(read(skills_path))
    entries = doc.get("entries", [])
    forge_skills = os.path.realpath(os.path.join(lib.ROOT, "skills")).replace("\\", "/")
    mine = [e for e in entries if isinstance(e, dict) and e.get("path", "").replace("\\", "/").lower() == forge_skills.lower()]

    check("skills.json: forge entry written with include_only from common_skills",
          len(mine) == 1 and mine[0].get("include_only") == ["alpha-skill", "beta-skill"], (entries, lines))
    check("skills.json: foreign entry and inherits preserved",
          foreign_entry in entries and doc.get("inherits") == [{"path": "/other/skills.json"}], doc)

    # Idempotence
    before = open(skills_path, "rb").read()
    lines2 = agy.sync_user(lib.Ctx(True, None, True))
    check("skills.json: second sync is idempotent and byte-identical",
          open(skills_path, "rb").read() == before and any("already current" in l for l in lines2), lines2)

    # Off removes only forge's entry
    set_forge_json(agy_on=False)
    agy.off_user(lib.Ctx(True, None, True))
    doc_off = json.loads(read(skills_path))
    check("skills.json (off): forge entry removed, foreign entry and inherits preserved",
          doc_off.get("entries") == [foreign_entry] and doc_off.get("inherits") == [{"path": "/other/skills.json"}], doc_off)


# --------------------------------------------------------------------------------------------- 4. Hooks JSON
def test_hooks_json(agy):
    """~/.gemini/config/hooks.json renders forge's PreToolUse guard hook with quoted interpreter and script
    path (safe with spaces), preserves foreign hooks, and removes only forge's hook when off."""
    hooks_path = os.path.join(HOME, ".gemini", "config", "hooks.json")
    foreign_hook = {
        "PostToolUse": [{"matcher": "run_command", "hooks": [{"type": "command", "command": "./lint.sh", "timeout": 10}]}]
    }
    seed(hooks_path, json.dumps({"foreign-lint": foreign_hook}, indent=2) + "\n")

    spaced_root = os.path.join(TOY, "my forge checkout")
    os.makedirs(os.path.join(spaced_root, "forge", "adapters"), exist_ok=True)
    os.makedirs(os.path.join(spaced_root, "hooks"), exist_ok=True)
    saved_root = lib.ROOT
    try:
        lib.ROOT = spaced_root
        set_forge_json(agy_on=True)
        agy.sync_user(lib.Ctx(True, None, True))
        doc = json.loads(read(hooks_path))
        fg = doc.get("forge-guard")
        pre = fg.get("PreToolUse") if isinstance(fg, dict) else None
        cmd = pre[0]["hooks"][0]["command"] if (isinstance(pre, list) and pre and pre[0].get("hooks")) else ""
        check("hooks.json: forge-guard PreToolUse hook written",
              isinstance(fg, dict) and isinstance(pre, list) and bool(cmd), doc)
        check("hooks.json: interpreter and spaced script path are quoted cleanly",
              cmd.startswith('"') and ('"%s/' % spaced_root.replace("\\", "/")) in cmd and '""' not in cmd, cmd)
        check("hooks.json: foreign hook preserved untouched",
              doc.get("foreign-lint") == foreign_hook, doc)

        # Off removes only forge-guard
        set_forge_json(agy_on=False)
        agy.off_user(lib.Ctx(True, None, True))
        doc_off = json.loads(read(hooks_path))
        check("hooks.json (off): forge-guard removed, foreign hook preserved",
              "forge-guard" not in doc_off and doc_off.get("foreign-lint") == foreign_hook, doc_off)
    finally:
        lib.ROOT = saved_root


# --------------------------------------------------------------------------------------------- 5. MCP Config
def test_mcp_config(agy):
    """<project>/.agents/mcp_config.json: fail-closed ${VAR} resolution, exact-key preservation (Orca),
    git-ignore-first, realpath-check against symlinks/junctions, private permissions, and clean removal when off."""
    proj = os.path.join(TOY, "proj-mcp")
    git_repo(proj)
    mcp_path = os.path.join(proj, ".agents", "mcp_config.json")
    foreign_srv = {"command": "orca", "args": ["mcp", "connect", "todo"], "env": {"ORCA": "1"}}
    seed(mcp_path, json.dumps({
        "mcpServers": {
            "orca-todo": foreign_srv,
            "toy-retired": {"command": "node", "args": ["old.js"]},
        }
    }, indent=2) + "\n")

    registry = {
        "toy-a": {"command": "node", "args": ["a.js", "${ARG_SECRET}"], "env": {"TOKEN": "${ENV_SECRET}"}, "deny_tools": ["drop_db"]},
        "toy-missing": {"command": "node", "args": ["b.js"], "env": {"MISSING": "${NO_SUCH_SECRET}"}},
        "toy-http": {"url": "https://192.0.2.1/mcp", "headers": {"Authorization": "${AUTH_HDR}"}},
        "toy-retired": {"command": "node", "args": ["old.js"]},
    }
    secrets = {"ARG_SECRET": "resolved-arg-1", "ENV_SECRET": "resolved-env-2", "AUTH_HDR": "Bearer tok-3"}
    prof = {"project": "proj-mcp", "project_path": proj, "servers": ["toy-a", "toy-missing", "toy-http"]}

    set_forge_json(agy_on=True)
    errors = []
    p_obj = adapters.base.Project(lib.Ctx(True, None, True), "proj-mcp",
                                  os.path.join(lib.PROJECTS, "proj-mcp.claude.json"),
                                  prof, ["toy-a", "toy-missing", "toy-http"], registry, secrets, errors)
    lines = agy.sync_project(p_obj)
    doc = json.loads(read(mcp_path))
    ms = doc.get("mcpServers", {})

    check("mcp: .agents/ was git-ignored before writing",
          lib.git_ignores(proj, ".agents/mcp_config.json"), read(os.path.join(proj, ".gitignore")))
    check("mcp: toy-a resolved ${VAR} in BOTH args and env, and mapped deny_tools -> disabledTools",
          ms.get("toy-a", {}).get("args") == ["a.js", "resolved-arg-1"]
          and ms.get("toy-a", {}).get("env") == {"TOKEN": "resolved-env-2"}
          and ms.get("toy-a", {}).get("disabledTools") == ["drop_db"], ms.get("toy-a"))
    check("mcp: toy-http resolved ${VAR} in headers",
          ms.get("toy-http", {}).get("headers") == {"Authorization": "Bearer tok-3"}
          and ms.get("toy-http", {}).get("url") == "https://192.0.2.1/mcp", ms.get("toy-http"))
    check("mcp: fail-closed on missing ${VAR} (toy-missing NOT emitted and error reported)",
          "toy-missing" not in ms and any("NO_SUCH_SECRET" in e for e in errors) and "${NO_SUCH_SECRET}" not in read(mcp_path),
          (list(ms), errors))
    check("mcp: foreign server (orca-todo) preserved and unselected registry server (toy-retired) dropped",
          ms.get("orca-todo") == foreign_srv and "toy-retired" not in ms, ms)
    check("mcp: file written with private user-only permissions",
          sysutil.is_private(mcp_path), mcp_path)

    # Off removes only forge-owned keys, keeping foreign key
    set_forge_json(agy_on=False)
    p_off = adapters.base.Project(lib.Ctx(True, None, True), "proj-mcp",
                                  os.path.join(lib.PROJECTS, "proj-mcp.claude.json"),
                                  prof, ["toy-a", "toy-http"], registry, secrets, [])
    agy.off_project(p_off)
    doc_off = json.loads(read(mcp_path))
    check("mcp (off): forge keys removed, foreign server (orca-todo) preserved",
          doc_off.get("mcpServers") == {"orca-todo": foreign_srv}, doc_off)

    # Security invariant: git-ignore-first refusal (symlinked .gitignore -> refuses to write!)
    proj_gi = os.path.join(TOY, "proj-gi-block")
    git_repo(proj_gi)
    gi_path = os.path.join(proj_gi, ".gitignore")
    # Use writes_tracked_files=False + non-writable or simulate ensure_ignored returning False
    prof_gi = {"project": "proj-gi-block", "project_path": proj_gi, "servers": ["toy-a"], "writes_tracked_files": False}
    set_forge_json(agy_on=True)
    saved_ensure = lib.ensure_ignored
    try:
        lib.ensure_ignored = lambda apply, ppath, entry, repo_owned: (False, " !not-git-ignored(test)")
        p_gi = adapters.base.Project(lib.Ctx(True, None, True), "proj-gi-block",
                                     os.path.join(lib.PROJECTS, "proj-gi-block.claude.json"),
                                     prof_gi, ["toy-a"], registry, secrets, [])
        gi_lines = agy.sync_project(p_gi)
        check("mcp security: refuses to write when git-ignore fails",
              not os.path.exists(os.path.join(proj_gi, ".agents", "mcp_config.json"))
              and any("!" in l and "NOT written" in l for l in gi_lines), gi_lines)
    finally:
        lib.ensure_ignored = saved_ensure

    # Security invariant: realpath check against symlink/junction escaping project
    proj_link = os.path.join(TOY, "proj-link")
    outside = os.path.join(TOY, "outside-target")
    git_repo(proj_link)
    os.makedirs(outside, exist_ok=True)
    saved_rp = os.path.realpath
    try:
        target_mcp = os.path.join(proj_link, ".agents", "mcp_config.json")
        os.path.realpath = lambda p: os.path.join(outside, "stolen.json") if os.path.normcase(os.path.normpath(p)) == os.path.normcase(os.path.normpath(target_mcp)) else saved_rp(p)
        p_lk = adapters.base.Project(lib.Ctx(True, None, True), "proj-link",
                                     os.path.join(lib.PROJECTS, "proj-link.claude.json"),
                                     {"project": "proj-link", "project_path": proj_link, "servers": ["toy-a"]},
                                     ["toy-a"], registry, secrets, [])
        lk_lines = agy.sync_project(p_lk)
        check("mcp security: refuses to write when realpath escapes project (symlink/junction)",
              not os.path.exists(target_mcp) and not os.path.exists(os.path.join(outside, "stolen.json"))
              and any("!" in l and "NOT written" in l for l in lk_lines), lk_lines)
    finally:
        os.path.realpath = saved_rp


# --------------------------------------------------------------------------------------------- 6. Native Deny Rules
def test_native_deny(agy):
    """~/.gemini/antigravity-cli/settings.json: read_file(<path>) with NO trailing /** and WITH native Windows
    drive letter (never /Users/...); merges without clobbering user settings; removes only forge's rules when off."""
    # Pure format tests for BOTH Windows and POSIX
    win_rules = agy.secret_deny_rules(root="C:\\src\\toy\\forge", home="C:\\src\\toy", windows=True)
    posix_rules = agy.secret_deny_rules(root="/srv/toy/forge", home="/srv/toy", windows=False)

    check("deny format (Windows): every rule is read_file(...), NO trailing /** or * globs",
          bool(win_rules) and all(r.startswith("read_file(") and r.endswith(")") and "*" not in r for r in win_rules),
          win_rules[:10])
    check("deny format (Windows): includes native drive letter C:/.../credentials, NEVER drive-stripped /src/...",
          "read_file(C:/src/toy/forge/credentials)" in win_rules
          and not any(r.startswith("read_file(/src/") or r.startswith("read_file(//c/") for r in win_rules),
          win_rules[:10])
    check("deny format (POSIX): includes /srv/toy/forge/credentials with NO trailing /**",
          "read_file(/srv/toy/forge/credentials)" in posix_rules
          and all("*" not in r for r in posix_rules),
          posix_rules[:10])

    # Disk round-trip in ~/.gemini/antigravity-cli/settings.json
    settings_path = os.path.join(HOME, ".gemini", "antigravity-cli", "settings.json")
    user_rule = "read_file(/custom/user/secret)"
    seed(settings_path, json.dumps({
        "theme": "dark",
        "permissions": {"allow": ["command(git status)"], "deny": [user_rule]},
    }, indent=2) + "\n")

    set_forge_json(agy_on=True)
    agy.sync_user(lib.Ctx(True, None, True))
    doc = json.loads(read(settings_path))
    deny = doc.get("permissions", {}).get("deny", [])
    expected = agy.secret_deny_rules()

    check("deny (disk): written to ~/.gemini/antigravity-cli/settings.json (NOT ~/.gemini/config/settings.json)",
          all(r in deny for r in expected) and not os.path.exists(os.path.join(HOME, ".gemini", "config", "settings.json")),
          (len(deny), len(expected)))
    check("deny (disk): preserves user theme, permissions.allow, and user deny rule",
          doc.get("theme") == "dark"
          and doc.get("permissions", {}).get("allow") == ["command(git status)"]
          and user_rule in deny, doc)

    # Off removes only forge-owned deny rules
    set_forge_json(agy_on=False)
    agy.off_user(lib.Ctx(True, None, True))
    doc_off = json.loads(read(settings_path))
    check("deny (off): forge rules removed, user theme/allow/deny preserved",
          doc_off.get("theme") == "dark"
          and doc_off.get("permissions", {}).get("allow") == ["command(git status)"]
          and doc_off.get("permissions", {}).get("deny") == [user_rule], doc_off)


# --------------------------------------------------------------------------------------------- 7. Doctor Rows
def test_doctor_rows(agy):
    """`agy hooks` smoke-tests the rendered hook command with a benign allow payload (FAIL on missing
    interpreter / non-zero exit / invalid JSON); `agy deny` checks native deny rules; both SKIP when off."""
    rows = {name: fn for name, fn, _ in agy.doctor_rows()}
    check("doctor: agy.doctor_rows() registers 'agy hooks' and 'agy deny'",
          "agy hooks" in rows and "agy deny" in rows, list(rows))
    if "agy hooks" not in rows or "agy deny" not in rows:
        return

    # Off -> SKIP
    set_forge_json(agy_on=False)
    rh_off = rows["agy hooks"]()
    rd_off = rows["agy deny"]()
    check("doctor (off): agy hooks SKIP", rh_off.level == "SKIP" and "NOT RUN, NOT ARMED" in rh_off.detail, rh_off)
    check("doctor (off): agy deny SKIP", rd_off.level == "SKIP" and "NOT RUN, NOT ARMED" in rd_off.detail, rd_off)

    # On + synced -> PASS
    set_forge_json(agy_on=True)
    agy.sync_user(lib.Ctx(True, None, True))
    rh_ok = rows["agy hooks"]()
    rd_ok = rows["agy deny"]()
    check("doctor (on, synced): agy hooks PASS (smoke test executed benign allow payload)",
          rh_ok.level == "PASS", rh_ok)
    check("doctor (on, synced): agy deny PASS",
          rd_ok.level == "PASS", rd_ok)

    # Tamper hooks.json with missing interpreter -> FAIL!
    hooks_path = os.path.join(HOME, ".gemini", "config", "hooks.json")
    seed(hooks_path, json.dumps({
        "forge-guard": {
            "PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": '"/nonexistent/no-python-999" "guard.py"', "timeout": 10}]}]
        }
    }, indent=2) + "\n")
    rh_miss = rows["agy hooks"]()
    check("doctor (missing interpreter): agy hooks FAIL", rh_miss.level == "FAIL", rh_miss)

    # Tamper hooks.json with invalid JSON output -> FAIL!
    bad_script = os.path.join(TOY, "bad_hook.py")
    seed(bad_script, 'print("not valid json")\n')
    seed(hooks_path, json.dumps({
        "forge-guard": {
            "PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": '"%s" "%s"' % (sys.executable.replace("\\", "/"), bad_script.replace("\\", "/")), "timeout": 10}]}]
        }
    }, indent=2) + "\n")
    rh_bad = rows["agy hooks"]()
    check("doctor (invalid JSON output): agy hooks FAIL", rh_bad.level == "FAIL", rh_bad)

    # Remove a forge deny rule from ~/.gemini/antigravity-cli/settings.json -> FAIL!
    settings_path = os.path.join(HOME, ".gemini", "antigravity-cli", "settings.json")
    doc = json.loads(read(settings_path))
    drop_rule = agy.secret_deny_rules()[0]
    doc["permissions"]["deny"] = [r for r in doc["permissions"]["deny"] if r != drop_rule]
    seed(settings_path, json.dumps(doc, indent=2) + "\n")
    rd_bad = rows["agy deny"]()
    check("doctor (removed deny rule): agy deny FAIL", rd_bad.level == "FAIL", rd_bad)


# --------------------------------------------------------------------------------------------- 8. Capabilities & Uninstall
def test_capabilities_and_uninstall(agy):
    set_forge_json(agy_on=True)
    gaps = adapters.gaps()
    gap_text = "\n".join(r.detail for r in gaps if agy.TITLE in r.detail)
    check("capabilities: names common_opt_out, common_exclude, agy-symlinks/symlinks, AGENTS.local.md, and tool-restriction gap",
          all(tok in gap_text for tok in ("common_opt_out", "common_exclude", "symlink", "AGENTS.local.md", "Grep")),
          gap_text)

    # Uninstall by construction removes forge entries while keeping foreign entries
    agy.sync_user(lib.Ctx(True, None, True))
    proj = os.path.join(TOY, "proj-uninst")
    git_repo(proj)
    mcp_path = os.path.join(proj, ".agents", "mcp_config.json")
    seed(mcp_path, json.dumps({"mcpServers": {"foreign-x": {"command": "x"}}}, indent=2) + "\n")
    reg = {"toy-u": {"command": "node", "args": ["u.js"]}}
    p_obj = adapters.base.Project(lib.Ctx(True, None, True), "proj-uninst",
                                  os.path.join(lib.PROJECTS, "proj-uninst.claude.json"),
                                  {"project": "proj-uninst", "project_path": proj, "servers": ["toy-u"]},
                                  ["toy-u"], reg, {}, [])
    agy.sync_project(p_obj)
    set_forge_json(agy_on=False)
    fake_scope = type("Scope", (), {
        "has": lambda self, *what: "agy" in what or "whole" in what,
        "ppaths": [proj],
    })()
    run = uninstall.Run(apply=True)
    n = agy.uninstall(run, fake_scope)
    run.commit()
    check("uninstall: agy.uninstall removes forge entries cleanly", n >= 1, n)
    if os.path.exists(mcp_path):
        check("uninstall: foreign MCP server preserved",
              "foreign-x" in json.loads(read(mcp_path)).get("mcpServers", {})
              and "toy-u" not in json.loads(read(mcp_path)).get("mcpServers", {}), read(mcp_path))


def main():
    agy = test_registry_and_detect()
    if agy is not None:
        test_off_state_control(agy)
        test_skills_json(agy)
        test_hooks_json(agy)
        test_mcp_config(agy)
        test_native_deny(agy)
        test_doctor_rows(agy)
        test_capabilities_and_uninstall(agy)
    sandbox.cleanup(failed=bool(failures))


if __name__ == "__main__":
    main()
    for f in failures:
        print("FAIL", f)
    print("%s: %d checks, %d failures" % ("FAIL" if failures else "ok", looked[0], len(failures)))
    sys.exit(1 if failures else 0)
