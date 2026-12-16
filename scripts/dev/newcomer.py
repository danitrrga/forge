#!/usr/bin/env python3
"""A newcomer's first run, end to end, in the checkout this file is in (one with no data yet) and the HOME of the environment (a
toy one: CI's, or scripts/dev/live_check.py's):

    newcomer.py APP_DIR     exit 0 when every step passed and the control came out the other way, 1 otherwise

forge init --yes; a secret-free registry server; forge project add APP_DIR (made a git repository) with that server; forge sync --apply
--all; forge doctor, which must exit 0, and off Linux show the Linux-only rows (LINUX_ONLY_ROWS) as SKIPs. On Windows the probe of
the written ~/.claude/settings.json: the checkout's credentials deny rule in the //<drive>/ form Claude Code honours, and forge's
SessionStart hook, started from its exec form (command and args, no shell), exits 0. Then the control: the server's generated entry
deleted from ~/.claude.json, `forge doctor <app>` must no longer PASS its `generated` row, or the doctor step proved nothing. Each
command's output is printed.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
# The newcomer's stack, as forge init writes it (forge/lib.py STACK): config/ lives in ~/forge of this run's HOME, not in the engine.
STACK = os.path.join(os.path.expanduser("~"), "forge")
SERVER = "newcomer-echo"
LINUX_ONLY_ROWS = ("memory", "consent", "profiles")


def forge(*args):
    print("== forge %s" % " ".join(args), flush=True)
    r = subprocess.run([sys.executable, os.path.join(ROOT, "bin", "forge")] + list(args), cwd=ROOT, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    print(r.stdout, flush=True)
    return r.returncode, r.stdout


def edit_json(path, change):
    with open(path, encoding="utf-8") as fh:
        doc = json.load(fh)
    change(doc)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")


def settings_probe():
    """What the written ~/.claude/settings.json holds that a Windows session relies on; the failures, as lines."""
    sys.path.insert(0, ROOT)
    from forge import sysutil
    with open(os.path.join(os.path.expanduser("~"), ".claude", "settings.json"), encoding="utf-8") as fh:
        doc = json.load(fh)
    out = []
    rule = "Read(%s/credentials/**)" % sysutil.rule_path(os.path.realpath(ROOT)).rstrip("/")
    print("probe: deny rule %s %s" % (rule, "present" if rule in doc.get("permissions", {}).get("deny", []) else "MISSING"))
    if rule not in doc.get("permissions", {}).get("deny", []):
        out.append("~/.claude/settings.json lacks %s" % rule)
    starts = [h for g in doc.get("hooks", {}).get("SessionStart", []) for h in g.get("hooks", [])
              if (h.get("args") or [""])[-1] == "session-start"]
    if len(starts) != 1:
        return out + ["~/.claude/settings.json holds %d exec-form session-start entr(ies), want 1: %r" % (len(starts), starts)]
    r = subprocess.run([starts[0]["command"]] + starts[0]["args"], cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True,
                       text=True, timeout=starts[0].get("timeout", 120))
    print("probe: the SessionStart hook as Claude Code starts it exited %d: %s" % (r.returncode, (r.stdout + r.stderr).strip()[-300:]))
    if r.returncode:
        out.append("the SessionStart hook started from its exec form exited %d" % r.returncode)
    return out


def toy_home():
    """Whether this run may write the HOME it sees: a toy one (not the account's own, which sysutil.real_home reads from the
    system) or a CI runner's own fresh profile (GITHUB_ACTIONS, which checks.yml's Windows job relies on). Anywhere else the run
    would hand-edit the real ~/.claude.json and write the real ~/.claude/settings.json."""
    if os.environ.get("GITHUB_ACTIONS") == "true":
        return True
    sys.path.insert(0, ROOT)
    from forge import sysutil
    real = sysutil.real_home()
    return real is None or sysutil.canonical(os.path.realpath(os.path.expanduser("~"))) != sysutil.canonical(os.path.realpath(real))


def main(app):
    failed = []
    if not toy_home():
        print("newcomer: refused. HOME (%s) is this account's own home, and this run edits ~/.claude.json and writes "
              "~/.claude/settings.json there. Run it with a toy HOME (HOME=$(mktemp -d), and on Windows USERPROFILE too, see "
              "tests/sandbox.py set_home), or in CI." % os.path.expanduser("~"))
        return 1
    code, _ = forge("init", "--yes")
    if code:
        print("FAIL newcomer: forge init --yes exited %d, so nothing else can run" % code)
        return 1
    edit_json(os.path.join(STACK, "config", "mcp-registry.json"), lambda d: d["servers"].update(
        {SERVER: {"type": "stdio", "command": "echo", "args": ["newcomer"], "env": {}}}))
    os.makedirs(app, exist_ok=True)
    subprocess.run(["git", "init", "-q", app], check=True)
    with open(os.path.join(app, "AGENTS.md"), "w", encoding="utf-8", newline="\n") as fh:  # the project's own instructions: forge never writes in a tracked file
        fh.write("# newcomer-app\n\nA toy project for the newcomer run.\n")
    name = os.path.basename(os.path.normpath(app))
    code, _ = forge("project", "add", app, "--no-guard", "--no-guard-reason", "a toy checkout with no GitHub repository", "--apply")
    if code:
        failed.append("forge project add exited %d" % code)
    edit_json(os.path.join(STACK, "config", "projects", name + ".claude.json"), lambda d: d.update(servers=[SERVER]))
    code, _ = forge("sync", "--apply", "--all")
    if code:
        failed.append("forge sync --apply --all exited %d" % code)
    code, out = forge("doctor")
    if code:
        failed.append("forge doctor exited %d" % code)
    if not sys.platform.startswith("linux"):
        rows = {tuple(l.split()[:2]) for l in out.splitlines() if "Linux-only" in l}
        missing = [r for r in LINUX_ONLY_ROWS if ("SKIP", r) not in rows]
        if missing:
            failed.append("off Linux, doctor does not SKIP the Linux-only row(s) %s" % ", ".join(missing))
    if os.name == "nt":
        failed += settings_probe()
    cj = os.path.join(os.path.expanduser("~"), ".claude.json")
    with open(cj, encoding="utf-8") as fh:
        held = sum(SERVER in (p.get("mcpServers") or {}) for p in json.load(fh).get("projects", {}).values())
    if held != 1:
        failed.append("~/.claude.json holds the server in %d project(s), want 1" % held)
    edit_json(cj, lambda d: [p.get("mcpServers", {}).pop(SERVER, None) for p in d.get("projects", {}).values()])
    code, out = forge("doctor", name)
    if any(l.split()[:2] == ["PASS", "generated"] for l in out.splitlines()):
        failed.append("control: with the server entry deleted, forge doctor %s still PASSes its generated row" % name)
    for f in failed:
        print("FAIL newcomer: %s" % f)
    print("newcomer: %s" % ("FAIL" if failed else "ok: init, project add, sync, doctor exit 0; the control did not pass"))
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(os.path.abspath(sys.argv[1])))
