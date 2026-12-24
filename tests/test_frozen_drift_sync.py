#!/usr/bin/env python3
"""The `frozen drift` doctor row (cli.frozen_drift) compares a frozen project's settings.local.json with what `plasma sync` would
write there if the project were not frozen. Both must build that document the same way: a project that `plasma sync --apply`
wrote and that is then frozen, untouched since, is no drift.

The row once rebuilt the document with lib.write_json swapped for a recorder and skills.write_settings_local called without
what plasma/sync.py adds before that call (the memory store's CLAUDE_MEM_DIR, the secrets an `env` value names, the framework's
env and permissions, the `deny` rules on plasma), so a frozen project using any of them was reported as drift. Seen failing on
master 444f9ee, this file as it is:
  FAIL a synced project, then frozen: no drift = ('WARN', "fz: env (2 on disk, 0 from plasma), permissions (1 on disk, absent
  from plasma); compared 1 frozen project(s) -- plasma writes nothing there, [...]"), want ('PASS', ...)
The control below (a hand edit after the freeze) is a WARN on both versions, so the row can still fail; on master it named env
with "0 from plasma", so its second check was red there too.

Runs a copy of the engine in a toy HOME and toy projects (tests/sandbox.py); nothing real is read or written."""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

failures = []


def want(label, got, expected):
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


LITE_PLUGIN = "claude-mem-lite@sdsrss"  # plasma/memory.py's LITE_PLUGIN: a project that keeps it gets CLAUDE_MEM_DIR derived
PROJECT = {"servers": [], "plugins_keep": [LITE_PLUGIN], "skills_keep": ["*"], "env": {"TOK": "${TOY_SECRET}"}}


def world(tmp, project=PROJECT, registry=None):
    """(plasma copy, its env, the project's settings.local.json path), nothing synced yet."""
    root, home = os.path.join(tmp, "plasma"), os.path.join(tmp, "home")
    stack, machine = sandbox.stack_of(home), os.path.join(home, ".plasma")  # the toy <stack> and ~/.plasma
    sandbox.copy_engine(root)
    sandbox.seed(root, stack=stack)
    sandbox.git(root, "init", "-q")  # plasma_deny lists what the checkout tracks
    sandbox.git(root, "add", "-A")
    projects = os.path.join(stack, "config", "projects")
    for f in os.listdir(projects):
        os.remove(os.path.join(projects, f))
    path = os.path.join(tmp, "projects", "fz")
    os.makedirs(os.path.join(path, ".claude"))
    sandbox.git(path, "init", "-q")
    with open(os.path.join(projects, "fz.claude.json"), "w") as fh:
        json.dump(dict(project, project="fz", project_path=path), fh)
    if registry is not None:
        with open(os.path.join(stack, "config", "mcp-registry.json"), "w") as fh:
            json.dump(registry, fh)
    os.makedirs(os.path.join(machine, "credentials"))
    with open(os.path.join(machine, "credentials", "secrets.json"), "w") as fh:
        json.dump({"TOY_SECRET": "toy-value"}, fh)
    os.chmod(os.path.join(machine, "credentials", "secrets.json"), 0o600)
    sandbox.installed_settings(home, root)
    return root, sandbox.bare_env(home, tmp), os.path.join(path, ".claude", "settings.local.json")


def plasma(root, env, *args):
    r = subprocess.run([sys.executable, os.path.join(root, "bin", "plasma")] + list(args), cwd=root, env=env,
                       capture_output=True, text=True, timeout=300)
    return r.returncode, (r.stdout + r.stderr).splitlines()


def doctor_row(lines, name):
    rows = {l[6:28].strip(): (l[:4].strip(), l[29:]) for l in lines if len(l) > 29 and not l.startswith("SUMMARY")}
    return rows.get(name, ("", ""))


def drift_row(lines):
    return doctor_row(lines, "frozen drift")


tmp = sandbox.mkdtemp("frozen-drift-sync")
root, env, slp = world(tmp)
code, out = plasma(root, env, "sync", "--apply", "fz")
with open(slp, encoding="utf-8") as fh:
    doc = json.load(fh)
# What the generator wrote, before the row is asked about it: each of the steps the row once left out is there.
want("sync --apply exit code", code, 0)
want("the steps the row once left out are in the file",
     (doc.get("env", {}).get("TOK"), "CLAUDE_MEM_DIR" in doc.get("env", {}), bool(doc.get("permissions", {}).get("deny"))),
     ("toy-value", True, True))
home = os.path.join(tmp, "home")
pf = os.path.join(sandbox.stack_of(home), "config", "projects", "fz.claude.json")
with open(pf, "w") as fh:
    json.dump(dict(PROJECT, project="fz", project_path=os.path.dirname(os.path.dirname(slp)), frozen=True), fh)
before = sandbox.manifest(os.path.dirname(os.path.dirname(slp)))
store = os.path.join(home, ".plasma", "data", "memory-lite", "fz")
want("the sync made the project's memory store", os.path.isdir(store), True)
os.rmdir(store)
code, lines = plasma(root, env, "doctor", "fz")
row = drift_row(lines)
want("a synced project, then frozen: no drift", (row[0], row[1].startswith("compared 1 frozen project(s), each")), ("PASS", True))
want("the doctor writes nothing in the project", sandbox.manifest(os.path.dirname(os.path.dirname(slp))) == before, True)
# The doctor computes the store's env as a dry-run: it makes no directory. Seen failing with lib.Ctx(True, ...) in
# cli.settings_plasma_would_write: "the doctor makes no memory store = True, want False".
want("the doctor makes no memory store", os.path.isdir(store), False)

# Control: a hand edit after the freeze is drift, so the row above could have failed.
doc["env"]["TOK"] = "edited"
with open(slp, "w", encoding="utf-8") as fh:
    json.dump(doc, fh)
code, lines = plasma(root, env, "doctor", "fz")
want("a hand edit after the freeze is drift", drift_row(lines)[0], "WARN")
# the counts are the file's own: every key sync wrote (the memory store's, the secrets', the project's) is on disk and expected from plasma
n_env = len(doc["env"])
want("...named as env", drift_row(lines)[1].startswith("fz: env (%d on disk, %d from plasma)" % (n_env, n_env)), True)

# A healthy frozen project: its doctor exits 0, and the row that does not read it is a SKIP with no repair. Red before: "a healthy frozen project:
# exit and project roots = (1, 'FAIL', 'no project read -- git init in the nested project's directory ...')".
tmp3 = sandbox.mkdtemp("frozen-healthy")
root3, env3, slp3 = world(tmp3, {"servers": [], "skills_keep": ["*"]}, {"servers": {}})
code, out = plasma(root3, env3, "sync", "--apply", "fz")
want("healthy: sync --apply exit code", code, 0)
pf3 = os.path.join(sandbox.stack_of(os.path.join(tmp3, "home")), "config", "projects", "fz.claude.json")
with open(pf3, "w") as fh:
    json.dump({"servers": [], "skills_keep": ["*"], "project": "fz", "project_path": os.path.dirname(os.path.dirname(slp3)), "frozen": True}, fh)
code, lines = plasma(root3, env3, "doctor", "fz")
want("a healthy frozen project: exit and project roots", (code,) + doctor_row(lines, "project roots"),
     (0, "SKIP", "NOT RUN, NOT ARMED: fz is frozen, so plasma does not read it"))
want("a healthy frozen project: no row fails", [l for l in lines if l.startswith("FAIL")], [])

# A server whose secret is missing is left out by `plasma sync` (mcp.armed), and with it its deny_tools rules: the row must build the same
# document, else a frozen project is a false WARN. Seen failing before mcp.armed was applied in cli.settings_plasma_would_write:
# "a frozen project whose server lacks its secret: no drift = ('WARN', 'fz: permissions (2 on disk ...')", want PASS.
tmp2 = sandbox.mkdtemp("frozen-drift-unarmed")
REG = {"servers": {"needs-secret": {"command": sys.executable, "args": ["y"], "env": {"TOKEN": "${ABSENT_SECRET}"},
                                    "deny_tools": ["mcp__needs-secret__danger"]}}}
root2, env2, slp2 = world(tmp2, dict(PROJECT, servers=["needs-secret"]), REG)
code, out = plasma(root2, env2, "sync", "--apply", "fz")
want("unarmed: sync --apply exit code", code, 0)
with open(slp2, encoding="utf-8") as fh:
    deny = json.load(fh).get("permissions", {}).get("deny", [])
want("unarmed: the left-out server's deny rule is not written", "mcp__needs-secret__danger" in deny, False)
pf2 = os.path.join(sandbox.stack_of(os.path.join(tmp2, "home")), "config", "projects", "fz.claude.json")
with open(pf2, "w") as fh:
    json.dump(dict(PROJECT, servers=["needs-secret"], project="fz", project_path=os.path.dirname(os.path.dirname(slp2)), frozen=True), fh)
code, lines = plasma(root2, env2, "doctor", "fz")
row = drift_row(lines)
want("a frozen project whose server lacks its secret: no drift", (row[0], row[1].startswith("compared 1 frozen project(s), each")), ("PASS", True))
sandbox.cleanup(False)

sandbox.cleanup(bool(failures))
for f in failures:
    print("FAIL", f)
print("%d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
