#!/usr/bin/env python3
"""A newcomer's first run, end to end, in the checkout this file is in (one with no data yet) and the HOME of the environment (a
toy one: CI's, or scripts/dev/live_check.py's):

    newcomer.py APP_DIR     exit 0 when every step passed and the control came out the other way, 1 otherwise

forge init --yes; a secret-free registry server; forge new APP_DIR (made a git repository) with that server; forge sync --apply
--all; forge doctor, which must exit 0. Then the control: the server's generated entry deleted from ~/.claude.json, `forge doctor
<app>` must no longer PASS its `generated` row, or the doctor step proved nothing. Each command's output is printed.
"""
import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
SERVER = "newcomer-echo"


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


def main(app):
    failed = []
    code, _ = forge("init", "--yes")
    if code:
        failed.append("forge init --yes exited %d" % code)
    edit_json(os.path.join(ROOT, "config", "mcp-registry.json"), lambda d: d["servers"].update(
        {SERVER: {"type": "stdio", "command": "echo", "args": ["newcomer"], "env": {}}}))
    os.makedirs(app, exist_ok=True)
    subprocess.run(["git", "init", "-q", app], check=True)
    name = os.path.basename(os.path.normpath(app))
    code, _ = forge("new", app)
    if code:
        failed.append("forge new exited %d" % code)
    edit_json(os.path.join(ROOT, "config", "projects", name + ".claude.json"), lambda d: d.update(servers=[SERVER]))
    code, _ = forge("sync", "--apply", "--all")
    if code:
        failed.append("forge sync --apply --all exited %d" % code)
    code, _ = forge("doctor")
    if code:
        failed.append("forge doctor exited %d" % code)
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
    print("newcomer: %s" % ("FAIL" if failed else "ok: init, new, sync, doctor exit 0; the control did not pass"))
    return 1 if failed else 0


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sys.exit(main(os.path.abspath(sys.argv[1])))
