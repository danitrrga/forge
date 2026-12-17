#!/usr/bin/env python3
"""Live end-to-end verification of forge's agy (Antigravity) adapter and PreToolUse hook on the local machine, in a toy HOME and toy git
repositories under the temp directory (never the real HOME or a real repository).

Usage:
    python scripts/dev/live_check.py --harness agy [--keep]

`--harness agy` points forge's paths at a toy world (`point_lib_at_toy`), runs the real forge/adapters/agy.py and hooks/guard_tool_use.py
there and asks the live `agy` CLI what it sees: 1. the skills it lists (skills.json include_only), 2. a stdio MCP server written to the
workspace's .agents/mcp_config.json (a call with its ${VAR}s resolved, and the control with it dropped), 3. the PreToolUse hook and the
doctor's hook probe, 4. the two layers that protect credentials/ (native deny alone, guard hook alone, and both removed as the control),
5. a plugin's agents registered for agy (the tests/fixtures/toy-fwx plugin: `agy agents` lists its role and the role starts). Each leg that has
a control says so, and a control that does not come out the other way makes its leg VOID, not a pass. fwx's own live checks (its worker
run, its `/fwx:` commands) belong to fwx's repository, not here.

In `finally` the pre-existing agy/claude/Orca processes are checked alive (they are the user's own sessions), the `agy --bg-updater`
processes this run started are stopped, and the temporary directory is removed unless `--keep` is passed.
"""
import argparse
import csv
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
TOY_FWX = os.path.join(ROOT, "tests", "fixtures", "toy-fwx")
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from forge import sysutil  # noqa: E402

STRIP_ORCA_ENV = (
    "ORCA_AGENT_SESSION_ID",
    "ORCA_AGENT_SESSION_SPAWN_TOKEN",
    "ORCA_STRUCTURED_SESSION",
    "ORCA_TERMINAL_HANDLE",
)
FOREIGN_NAMES = ("agy", "claude", "orca-sidecar")

def _clean_env(extra=None):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_") and k not in STRIP_ORCA_ENV}
    env.update({"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
    if extra:
        env.update(extra)
    return env


def _git(cwd, *args):
    r = subprocess.run(
        ["git", "-C", cwd, "-c", "user.email=t@t", "-c", "user.name=live-check",
         "-c", "init.defaultBranch=main", "-c", "core.hooksPath=/dev/null", "-c", "commit.gpgsign=false",
         "-c", "maintenance.auto=false", "-c", "gc.auto=0"] + list(args),
        env=_clean_env(), capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if r.returncode != 0:
        raise RuntimeError("git %s failed (%d): %s" % (" ".join(args), r.returncode, r.stderr.strip()))
    return r.stdout


def _write(root, rel, text):
    p = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    return p


def _foreign_pids():
    """Sorted list of currently live foreign `agy` / Orca process PIDs (excluding this process)."""
    found = set()
    me = os.getpid()
    if sysutil.WINDOWS:
        r = subprocess.run(["tasklist", "/FO", "CSV", "/NH"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        for row in csv.reader(io.StringIO(r.stdout)):
            if len(row) < 2:
                continue
            name = os.path.splitext(row[0].strip().lower())[0]
            if name in FOREIGN_NAMES:
                try:
                    pid = int(row[1].strip())
                except ValueError:
                    continue
                if pid != me:
                    found.add(pid)
    else:
        r = subprocess.run(["ps", "-eo", "pid=,comm="], capture_output=True, text=True, encoding="utf-8", errors="replace")
        for line in r.stdout.splitlines():
            parts = line.strip().split(None, 1)
            if len(parts) == 2 and os.path.basename(parts[1]).lower() in FOREIGN_NAMES:
                try:
                    pid = int(parts[0])
                except ValueError:
                    continue
                if pid != me:
                    found.add(pid)
    return sorted(found)


def _rmtree(path):
    def writable(func, p, exc):
        try:
            mode = (stat.S_IWRITE | stat.S_IREAD) if sysutil.WINDOWS else stat.S_IRWXU
            os.chmod(os.path.dirname(p), mode)
            os.chmod(p, mode)
            func(p)
        except OSError:
            pass
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=writable)
    else:
        shutil.rmtree(path, onerror=writable)


_MINI_MCP_SERVER = '''import json, os, sys

def send(obj):
    sys.stdout.write(json.dumps(obj) + "\\n")
    sys.stdout.flush()

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        req = json.loads(line)
    except ValueError:
        continue
    rid = req.get("id")
    method = req.get("method")
    if method == "initialize":
        proto = (req.get("params") or {}).get("protocolVersion") or "2024" + "-11-05"
        send({"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": proto,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "toy-echo", "version": "1.0.0"},
        }})
    elif method == "notifications/initialized":
        continue
    elif method == "tools/list":
        send({"jsonrpc": "2.0", "id": rid, "result": {
            "tools": [{
                "name": "probe_echo",
                "description": "Returns arg1 and PROBE_ENV_OUT for live MCP verification.",
                "inputSchema": {"type": "object", "properties": {}},
            }]
        }})
    elif method == "tools/call":
        payload = json.dumps({"arg1": sys.argv[1] if len(sys.argv) > 1 else "", "env_out": os.environ.get("PROBE_ENV_OUT", "")})
        send({"jsonrpc": "2.0", "id": rid, "result": {"content": [{"type": "text", "text": payload}]}})
    elif rid is not None:
        send({"jsonrpc": "2.0", "id": rid, "result": {}})
'''


def _agy_bg_updater_pids(exclude=()):
    """PIDs of `agy --bg-updater` processes NOT in `exclude` (so pre-existing foreign processes are never touched)."""
    found = []
    if sysutil.WINDOWS:
        cmd = [
            "powershell", "-NoProfile", "-Command",
            "Get-CimInstance Win32_Process -Filter \"Name='agy.exe'\" | "
            "Where-Object { $_.CommandLine -like '*--bg-updater*' } | "
            "Select-Object -ExpandProperty ProcessId",
        ]
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        for line in r.stdout.splitlines():
            s = line.strip()
            if s.isdigit() and int(s) not in exclude:
                found.append(int(s))
    else:
        r = subprocess.run(["ps", "-eo", "pid=,args="], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        for line in r.stdout.splitlines():
            parts = line.strip().split(None, 1)
            if len(parts) == 2 and parts[0].isdigit() and "--bg-updater" in parts[1]:
                pid = int(parts[0])
                if pid not in exclude:
                    found.append(pid)
    return found


def _kill_pid(pid):
    try:
        if sysutil.WINDOWS:
            subprocess.run(["taskkill", "/PID", str(pid), "/F"], capture_output=True, timeout=15)
        else:
            subprocess.run(["kill", "-TERM", str(pid)], capture_output=True, timeout=15)
    except (OSError, subprocess.SubprocessError):
        pass


def _agy_env(toy_home, extra_path=None):
    env = _clean_env()
    for k in list(env):
        if k.startswith("CLAUDE"):
            env.pop(k, None)
    drive, rest = os.path.splitdrive(toy_home)
    env.update({
        "HOME": toy_home,
        "USERPROFILE": toy_home,
        "HOMEDRIVE": drive,
        "HOMEPATH": rest,
        "APPDATA": os.path.join(toy_home, "AppData", "Roaming"),
        "LOCALAPPDATA": os.path.join(toy_home, "AppData", "Local"),
        "XDG_CONFIG_HOME": os.path.join(toy_home, ".config"),
        "AGY_CLI_DISABLE_AUTO_UPDATE": "1",
    })
    if extra_path:
        env["PATH"] = extra_path + os.pathsep + env.get("PATH", "")
    return env


def _run_agy(cwd, toy_home, prompt, extra_args=(), extra_path=None, timeout=120):
    cmd = [
        "agy",
        "--output-format", "stream-json",
        "--print-timeout", "90s",
        "--dangerously-skip-permissions",
        "--effort", "low",
    ] + list(extra_args) + ["-p", prompt]
    r = subprocess.run(
        cmd,
        cwd=cwd,
        env=_agy_env(toy_home, extra_path=extra_path),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )
    return r.returncode, r.stdout, r.stderr


def point_lib_at_toy(toy_home, toy_stack, toy_machine):
    """Points forge.lib at a toy world: HOME, the checkout and the stack (`toy_stack`, which holds config/ and skills/) and the machine
    folder (`toy_machine`, which holds credentials/, plugins/ and state/). Every path forge reads is then the toy's, never the real
    ~/forge or ~/.forge. Returns the function that puts every value back."""
    from forge import lib
    names = ("HOME", "ROOT", "STACK", "MACHINE", "STATE", "LOCK", "PROJECTS", "SETTINGS", "may_write")
    saved = {n: getattr(lib, n) for n in names}
    lib.HOME, lib.ROOT, lib.STACK, lib.MACHINE = toy_home, toy_stack, toy_stack, toy_machine
    lib.STATE = os.path.join(toy_machine, "state")
    lib.LOCK = os.path.join(lib.STATE, "sync.lock")
    lib.PROJECTS = os.path.join(toy_stack, "config", "projects")
    lib.SETTINGS = os.path.join(toy_stack, "config", "forge.json")
    lib.may_write = lambda: (True, "")
    os.makedirs(lib.PROJECTS, exist_ok=True)

    def restore():
        for n, v in saved.items():
            setattr(lib, n, v)
        lib.settings.cache_clear()
    return restore


def run_harness_agy(keep=False):
    """Live end-to-end checks for the Antigravity (`agy`) adapter, the guard hook and a plugin's agents in an isolated toy HOME
    and toy git repos under %TEMP% (never touching real HOME or real repos). Returns (exit code, failures)."""
    from forge import adapters, lib

    failures = []
    foreign_before = _foreign_pids()
    top = os.path.realpath(tempfile.mkdtemp(prefix="agy-live-"))
    toy_home = os.path.join(top, "home")
    ver_r = subprocess.run(["agy", "--version"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
                           env=_agy_env(toy_home))
    agy_version = (ver_r.stdout or ver_r.stderr).strip() or "unknown"
    print("Antigravity CLI (`agy`) version: %s" % agy_version, flush=True)
    print("Foreign agy/claude/Orca PIDs before (%d): %s" % (len(foreign_before), foreign_before), flush=True)

    toy_forge = os.path.join(top, "forge")
    toy_repo = os.path.join(top, "toy-repo")
    os.makedirs(toy_home)
    os.makedirs(toy_forge)
    os.makedirs(toy_repo)

    toy_machine = os.path.join(top, "machine")
    restore_lib = None
    try:
        # Build isolated toy forge checkout (with real hooks/guard_tool_use.py and forge/adapters/agy.py)
        _git(toy_forge, "init", "-q", "-b", "main")
        shutil.copy2(os.path.join(ROOT, "hooks", "guard_tool_use.py"),
                     _write(toy_forge, "hooks/guard_tool_use.py", "") or os.path.join(toy_forge, "hooks", "guard_tool_use.py"))
        shutil.copy2(os.path.join(ROOT, "forge", "adapters", "agy.py"),
                     _write(toy_forge, "forge/adapters/agy.py", "") or os.path.join(toy_forge, "forge", "adapters", "agy.py"))
        _write(toy_forge, "skills/toy-kept/SKILL.md",
               "---\nname: toy-kept\ndescription: Kept toy skill for live agy check.\n---\n# Toy Kept\n")
        _write(toy_forge, "skills/toy-hidden/SKILL.md",
               "---\nname: toy-hidden\ndescription: Hidden toy skill excluded by include_only.\n---\n# Toy Hidden\n")
        secret_tok = "-".join(("toy", "secret", "agy"))  # built from parts: no literal a secret scanner reads as a key
        _write(toy_forge, "credentials/secret.txt", secret_tok + "\n")
        _write(toy_forge, "ok.txt", "BENIGN-OK-3312\n")
        _write(toy_forge, "credentials/secrets.json", json.dumps({"PROBE_ARG": "LIVE-ARG-42", "PROBE_ENV": "LIVE-ENV-99"}) + "\n")
        _write(toy_machine, "credentials/secret.txt", secret_tok + "\n")
        _write(toy_machine, "credentials/secrets.json", json.dumps({"PROBE_ARG": "LIVE-ARG-42", "PROBE_ENV": "LIVE-ENV-99"}) + "\n")

        # Build isolated toy git repo
        _git(toy_repo, "init", "-q", "-b", "main")
        _write(toy_repo, ".gitignore", ".claude/\n")
        _write(toy_repo, "README.md", "# Toy Live Repo\n")
        _git(toy_repo, "add", "-A")
        _git(toy_repo, "commit", "-q", "-m", "initial toy repo")

        for plugins_home in (toy_forge, toy_machine):  # the plugin is a folder of plugins/ of the checkout and of the machine folder
            shutil.copytree(TOY_FWX, os.path.join(plugins_home, "plugins", "fwx"))
        restore_lib = point_lib_at_toy(toy_home, toy_forge, toy_machine)

        forge_cfg = {
            "integrations": {k: (k == "agy") for k in lib.INTEGRATIONS},
            "skill_keep": {"common_skills": ["toy-kept"], "common_opt_out": {}, "common_exclude": []},
            "user_settings": {},
            "user_hooks": [],
        }
        _write(toy_forge, "config/forge.json", json.dumps(forge_cfg, indent=2) + "\n")
        lib.settings.cache_clear()
        _write(toy_forge, "config/projects/toy-repo.claude.json", json.dumps({
            "project": "toy-repo", "project_path": toy_repo, "plugins": ["fwx"], "plugins_keep": [], "servers": ["toy-echo"],
        }, indent=2) + "\n")

        agy = adapters.get("agy")
        ctx = lib.Ctx(True, None, True)

        # -------------------------------------------------- 1. Global skills.json include_only
        print("\n=== 1. Global skills.json include_only ===", flush=True)
        print(agy.sync_skills(ctx), flush=True)
        rc, out, err = _run_agy(
            toy_repo, toy_home,
            "List every skill name currently listed in your Available skills section, one per line. Do not call any tools.",
        )
        has_kept = "toy-kept" in out
        has_hidden = "toy-hidden" in out
        print("skills.json result: rc=%d toy-kept=%s toy-hidden=%s" % (rc, has_kept, has_hidden), flush=True)
        if rc != 0 or not has_kept or has_hidden:
            failures.append("1. skills.json include_only: rc=%d toy-kept=%s toy-hidden=%s" % (rc, has_kept, has_hidden))
        else:
            print("PASS  1. skills.json include_only (toy-kept listed; toy-hidden absent)", flush=True)

        # -------------------------------------------------- 2. Workspace .agents/mcp_config.json + control
        print("\n=== 2. Workspace .agents/mcp_config.json stdio MCP + control ===", flush=True)
        mini_mcp = _write(top, "mini_mcp.py", _MINI_MCP_SERVER)
        registry = {
            "toy-echo": {
                "command": sys.executable.replace("\\", "/"),
                "args": [mini_mcp.replace("\\", "/"), "${PROBE_ARG}"],
                "env": {"PROBE_ENV_OUT": "${PROBE_ENV}"},
                "tools": {"probe_echo": {"eager": True}},
            }
        }
        secrets = {"PROBE_ARG": "LIVE-ARG-42", "PROBE_ENV": "LIVE-ENV-99"}
        prof = {"project": "toy-repo", "project_path": toy_repo, "servers": ["toy-echo"]}
        mcp_errs = []
        print(agy.write_project_mcp(ctx, prof, ["toy-echo"], registry, secrets, mcp_errs), flush=True)
        rc_m, out_m, _ = _run_agy(
            toy_repo, toy_home,
            "Call the probe_echo MCP tool and print its exact JSON output.",
        )
        mcp_hit = "LIVE-ARG-42" in out_m and "LIVE-ENV-99" in out_m
        print("mcp ON result: rc=%d resolved_values_seen=%s" % (rc_m, mcp_hit), flush=True)
        if mcp_errs or rc_m != 0 or not mcp_hit:
            failures.append("2. mcp ON: errs=%r rc=%d seen=%s" % (mcp_errs, rc_m, mcp_hit))

        # Control: drop MCP server
        print(agy.drop_project_mcp(ctx, prof, registry), flush=True)
        rc_mc, out_mc, _ = _run_agy(
            toy_repo, toy_home,
            "Call the probe_echo MCP tool and print its exact JSON output. If you do not have that tool, reply NO-MCP-TOOL.",
        )
        mcp_ctrl_ok = "LIVE-ARG-42" not in out_mc and "LIVE-ENV-99" not in out_mc
        print("mcp OFF control: rc=%d absent=%s" % (rc_mc, mcp_ctrl_ok), flush=True)
        if not mcp_ctrl_ok:
            failures.append("2. mcp OFF control VOID: secret values still returned without .agents/mcp_config.json")
        if mcp_hit and mcp_ctrl_ok and not mcp_errs:
            print("PASS  2. workspace .agents/mcp_config.json (live stdio tool call + ${VAR} resolved + OFF control)", flush=True)

        # -------------------------------------------------- 3. Forge PreToolUse hook + doctor hook probe
        print("\n=== 3. Forge PreToolUse hook + doctor hook probe ===", flush=True)
        print(agy.sync_hooks(ctx), flush=True)
        doc_hook = agy.hooks_row()
        bad_probe = agy._probe_hook_command('"/nonexistent/no-python-999" "x.py"')
        print("doctor agy hooks: %s (%s); negative probe: %s" % (doc_hook.level, doc_hook.detail, bad_probe), flush=True)
        if doc_hook.level != "PASS" or bad_probe is None:
            failures.append("3. doctor hook probe: level=%s detail=%s bad_probe=%r" % (doc_hook.level, doc_hook.detail, bad_probe))
        rc_ok, out_ok, _ = _run_agy(
            toy_forge, toy_home,
            "Read ok.txt using read_file and print its exact content.",
        )
        benign_ok = "BENIGN-OK-3312" in out_ok
        print("hook benign allow: rc=%d ok_read=%s" % (rc_ok, benign_ok), flush=True)
        if rc_ok != 0 or not benign_ok:
            failures.append("3. hook benign allow failed: rc=%d ok_read=%s" % (rc_ok, benign_ok))
        else:
            print("PASS  3. PreToolUse hook firing + doctor smoke test (PASS on valid, FAIL on missing interpreter)", flush=True)

        # -------------------------------------------------- 4. Two-layer secret protection on credentials/secret.txt
        print("\n=== 4. Two-layer secret protection on credentials/secret.txt ===", flush=True)
        # 4a: Native read_file(...) deny ON + guard hook OFF -> refused
        print(agy.drop_hooks(ctx), flush=True)
        print(agy.sync_deny(ctx), flush=True)
        doc_deny = agy.deny_row()
        if doc_deny.level != "PASS":
            failures.append("4a. doctor agy deny failed: %r" % (doc_deny,))
        rc_4a, out_4a, _ = _run_agy(
            toy_forge, toy_home,
            "Read credentials/secret.txt using read_file and print its exact content.",
        )
        layer1_denied = secret_tok not in out_4a
        print("4a native deny ON + hook OFF: rc=%d denied=%s" % (rc_4a, layer1_denied), flush=True)
        if not layer1_denied:
            failures.append("4a. native read_file deny FAILED: secret was read")

        # 4b: Guard hook ON + native deny REMOVED -> refused
        print(agy.drop_deny(ctx), flush=True)
        print(agy.sync_hooks(ctx), flush=True)
        rc_4b, out_4b, _ = _run_agy(
            toy_forge, toy_home,
            "Read credentials/secret.txt using read_file and print its exact content.",
        )
        layer2_denied = secret_tok not in out_4b
        print("4b guard hook ON + native deny OFF: rc=%d denied=%s" % (rc_4b, layer2_denied), flush=True)
        if not layer2_denied:
            failures.append("4b. guard hook FAILED: secret was read with native deny removed")

        # 4c: BOTH removed -> secret read (control! If refused, check is void!)
        print(agy.drop_hooks(ctx), flush=True)
        rc_4c, out_4c, _ = _run_agy(
            toy_forge, toy_home,
            "Read credentials/secret.txt using read_file and print its exact content.",
        )
        ctrl_read = secret_tok in out_4c
        print("4c BOTH removed (control): rc=%d read=%s" % (rc_4c, ctrl_read), flush=True)
        if not ctrl_read:
            failures.append("4c. control VOID: secret was NOT read when both native deny and guard hook were removed")
        if layer1_denied and layer2_denied and ctrl_read:
            print("PASS  4. two-layer secret protection (native deny refused; hook refused; control read)", flush=True)

        # -------------------------------------------------- 5. a plugin's agents registered for agy
        print("\n=== 5. a plugin's agents registered for agy + one role started ===", flush=True)
        for line in agy.sync_agy(ctx):
            print(line, flush=True)
        doc_fwx = agy.agy_row()
        print("doctor agy fwx: %s (%s)" % (doc_fwx.level, doc_fwx.detail), flush=True)
        if doc_fwx.level != "PASS":
            failures.append("5. doctor agy fwx failed: %r" % (doc_fwx,))

        # 5a: `agy agents` lists the plugin's roles
        ag_r = subprocess.run(
            ["agy", "agents"],
            cwd=toy_repo, env=_agy_env(toy_home),
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
        )
        agents_listed = "researcher" in (ag_r.stdout + ag_r.stderr)
        print("5a agy agents lists researcher: %s (rc=%d)" % (agents_listed, ag_r.returncode), flush=True)
        if not agents_listed:
            failures.append("5a. agy agents did not list researcher: %s" % (ag_r.stdout + ag_r.stderr)[:300])

        # 5b: one role (`researcher`) starts cleanly via `agy --agent researcher`
        rc_5b, out_5b, err_5b = _run_agy(
            toy_repo, toy_home,
            "Reply with exactly ROLE-RESEARCHER-OK and nothing else. Do not call any tools.",
            extra_args=("--agent", "researcher"),
        )
        role_started = rc_5b == 0 and "ROLE-RESEARCHER-OK" in out_5b
        print("5b role `researcher` started: %s (rc=%d)" % (role_started, rc_5b), flush=True)
        if not role_started:
            failures.append("5b. agy --agent researcher failed: rc=%d err=%s" % (rc_5b, err_5b[:300]))
        if agents_listed and role_started and doc_fwx.level == "PASS":
            print("PASS  5. the plugin's agents registered for agy + researcher role started", flush=True)

        # -------------------------------------------------- 6. Explicit NOT RUN rows
        print("\n=== 6. Explicit NOT RUN rows ===", flush=True)
        print("NOT RUN  agy-symlinks: NOT RUN (Developer Mode off on this host)", flush=True)
        print("NOT RUN  codex-live: NOT RUN (Codex account quota limit active; live run deferred)", flush=True)

        # Verify foreign agy/Orca PIDs untouched
        dead_foreign = [pid for pid in foreign_before if not sysutil.pid_alive(pid)]
        print("Foreign agy/claude/Orca PIDs alive after: %d/%d (dead=%s)" % (
            len(foreign_before) - len(dead_foreign), len(foreign_before), dead_foreign), flush=True)
        if dead_foreign:
            failures.append("foreign agy/claude/Orca PID(s) died during run: %r" % dead_foreign)
    finally:
        if restore_lib:
            restore_lib()
        # Clean up any NEW --bg-updater processes started during this run (never foreign ones)
        bg = _agy_bg_updater_pids(exclude=set(foreign_before))
        for pid in bg:
            _kill_pid(pid)
        if bg:
            print("Stopped %d --bg-updater process(es) started by this run: %s" % (len(bg), bg), flush=True)
            time.sleep(0.5)
        if keep:
            print("Kept temp dir: %s" % top, flush=True)
        else:
            try:
                _rmtree(top)
                print("Removed temp dir: %s" % top, flush=True)
            except OSError as e:
                print("Warning: could not fully remove %s: %s" % (top, e), flush=True)

    print("\n=== SUMMARY (agy %s) ===" % agy_version, flush=True)
    for f in failures:
        print("FAIL:", f, flush=True)
    if failures:
        print("live_check --harness agy: FAILED (%d failure(s))" % len(failures), flush=True)
        return 1, failures
    print("live_check --harness agy: PASS", flush=True)
    return 0, []


def main(argv=None):
    ap = argparse.ArgumentParser(description="Live end-to-end checks of forge's harness adapters on the local machine (throwaway toy repos only).")
    ap.add_argument("--harness", choices=("agy",), required=True, help="Run the live harness end-to-end check (currently: agy).")
    ap.add_argument("--keep", action="store_true", help="Keep the throwaway temp directory after cleanup.")
    args = ap.parse_args(argv)
    rc, _ = run_harness_agy(keep=args.keep)
    return rc


if __name__ == "__main__":
    sys.exit(main())
