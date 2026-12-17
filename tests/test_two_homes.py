#!/usr/bin/env python3
"""A person's setup lives in two homes (14.2): the stack `~/forge` (config/ and skills/) and the machine folder `~/.forge` (the engine,
plugins, credentials, data, logs and state). The engine is cloned at `~/.forge/engine`, the shape the install script and plugin zero make.

The world is a toy HOME beside a toy project, the engine a copy of this checkout's tracked files made a git repository, every run a real
`bin/forge` process with that HOME (a fake `claude` and `systemctl` on PATH, no real home read or written):
  1. `forge sync --all --apply` writes the project's servers (its entry in `~/.claude.json`) from the stack's registry and project file, and not from the engine's:
     a registry and a project file planted in `<engine>/config/` name a server that must never appear.
  2. `forge lock --apply` writes `~/forge/config/forge.lock.json`, reading the skills' NOTICE from the stack, and leaves the engine clean
     (`git status` of the engine clone prints nothing).
  3. The memory store and the state land under `~/.forge`: the sync lock is in `~/.forge/state`, and memory.LITE_ROOT and lib.STATE name
     the machine folder (the guards, T3, write the logs there).
  4. A linked worktree of the engine dry-runs against the real stack (it lists the project) and `--apply` from it writes nothing.

Seen failing against the code before the move (lib.ROOT read config/ and skills/), on a copy of the base commit:
  "FAIL the planted <engine>/config server appears in .mcp.json (the project's servers, in ~/.claude.json) = [], want ['toy-echo']"
  "FAIL forge lock --apply wrote ~/forge/config/forge.lock.json = (1, False), want (0, True)", "FAIL no lock in the engine = True,
  want False" (the engine tracked its own config/forge.lock.json)
  "FAIL memory.LITE_ROOT is under ~/.forge = '<home>/.forge/engine/data/memory-lite', want '<home>/.forge/data/memory-lite'",
  "FAIL lib.STATE is under ~/.forge = '<home>/.local/state/forge', want '<home>/.forge/state'"
  "FAIL the worktree's dry-run lists the stack's project = (1, False), want (0, True)".
"""
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402
from sandbox import git  # noqa: E402

failures = []
looked = [0]
FIXTURES = os.path.join(sandbox.FORGE, "tests", "fixtures", "config")


def want(label, got, expected):
    looked[0] += 1
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def forge(engine, env, *argv):
    r = subprocess.run([sys.executable, os.path.join(engine, "bin", "forge")] + list(argv), cwd=engine, env=env,
                       capture_output=True, text=True, timeout=300)
    return r.returncode, r.stdout + r.stderr


def main():
    tmp = sandbox.mkdtemp("two-homes-")
    world = os.path.join(tmp, "world")
    home = os.path.join(world, "home")
    stack, machine = os.path.join(home, "forge"), os.path.join(home, ".forge")
    engine = os.path.join(machine, "engine")
    app = os.path.join(world, "projects", "app")
    os.makedirs(app)
    sandbox.copy_engine(engine)
    git(engine, "init", "-q")
    git(engine, "add", "-A")
    git(engine, "commit", "-q", "-m", "engine")

    registry = {"servers": {"toy-echo": {"type": "stdio", "command": "git", "args": [], "env": {}},
                            "planted-engine": {"type": "stdio", "command": "git", "args": [], "env": {}}}}
    project = {"project": "app", "project_path": app, "enableAllProjectMcpServers": True, "servers": ["toy-echo"], "env": {},
               "plugins_keep": [], "skills_keep": ["toy-common"], "permissions": {}}
    forge_json = read_json(os.path.join(FIXTURES, "forge.json"))
    forge_json.update(codex_harness=False, integrations={})
    with open(os.path.join(FIXTURES, "AGENT-SYSTEM.md"), encoding="utf-8") as fh:
        system_doc = fh.read()
    put(os.path.join(stack, "config", "forge.json"), json.dumps(forge_json))
    put(os.path.join(stack, "config", "mcp-registry.json"), json.dumps({"servers": {"toy-echo": registry["servers"]["toy-echo"]}}))
    put(os.path.join(stack, "config", "projects", "app.claude.json"), json.dumps(project))
    put(os.path.join(stack, "config", "AGENT-SYSTEM.md"), system_doc)
    put(os.path.join(stack, "config", "toolchain.json"), json.dumps({"tools": [], "pip": []}))
    put(os.path.join(stack, "skills", "web", "defuddle", "SKILL.md"), "---\nname: defuddle\ndescription: toy\n---\n")
    put(os.path.join(stack, "skills", "web", "defuddle", "NOTICE.md"),
        "From https://github.com/o/r at commit %s, skills/defuddle.\n" % ("a" * 40))
    put(os.path.join(stack, "skills", "toy-common", "SKILL.md"), "---\nname: toy-common\ndescription: toy\n---\n")
    put(os.path.join(machine, "credentials", "secrets.json"), "{}")
    # Planted in the engine: a registry, a project file and a forge.json that name a server the stack does not.
    put(os.path.join(engine, "config", "mcp-registry.json"), json.dumps(registry))
    put(os.path.join(engine, "config", "forge.json"), json.dumps(dict(forge_json, user_settings={"model": "planted"})))
    put(os.path.join(engine, "config", "projects", "app.claude.json"), json.dumps(dict(project, servers=["toy-echo", "planted-engine"])))

    bin_dir = os.path.join(tmp, "bin")
    sandbox.stub_systemctl(bin_dir, os.path.join(tmp, "systemctl.log"))
    sandbox.stub_claude(bin_dir, os.path.join(tmp, "claude.log"))
    env = sandbox.bare_env(home, os.path.join(tmp, "tmp"), bin_dir)
    os.makedirs(env["TMPDIR"])
    code, out = forge(engine, env, "sync", "--all", "--apply")
    want("forge sync --apply exits 0 in the two-home toy world", code, 0)
    claude = (read_json(os.path.join(home, ".claude.json")) or {}).get("projects", {})
    entry = next((v for k, v in claude.items() if os.path.normcase(os.path.normpath(k)) == os.path.normcase(os.path.normpath(app))), {})
    want("the project's servers in ~/.claude.json are the stack's toy-echo alone, not the engine's planted-engine",
         sorted(entry.get("mcpServers", {})), ["toy-echo"])
    # The settings come from the stack's forge.json: the engine's planted user_settings model must not reach them.
    # Control: the planted file does hold it, so the check below can fail.
    want("control: the engine's planted config/forge.json holds model 'planted'",
         ((read_json(os.path.join(engine, "config", "forge.json")) or {}).get("user_settings") or {}).get("model"), "planted")
    settings = read_json(os.path.join(home, ".claude", "settings.json"))
    want("~/.claude/settings.json is written and holds no model 'planted'", (settings is not None, (settings or {}).get("model") != "planted"), (True, True))
    want("the sync lock file is in ~/.forge/state", os.path.isfile(os.path.join(machine, "state", "sync.lock")), True)
    if failures:
        print(out[-6000:])

    # 2: the lock is the stack's file; the engine gains nothing
    before = git(engine, "status", "--porcelain")
    code, out = forge(engine, env, "lock", "--apply")
    lock = read_json(os.path.join(stack, "config", "forge.lock.json"))
    want("forge lock --apply wrote ~/forge/config/forge.lock.json", (code, lock is not None), (0, True))
    want("the lock read the stack's skills", sorted((lock or {}).get("skills", {})), ["web/defuddle"])
    want("the engine clone's status is what it was before the lock", git(engine, "status", "--porcelain"), before)
    want("no lock in the engine", os.path.exists(os.path.join(engine, "config", "forge.lock.json")), False)

    # 3: memory, logs and state under ~/.forge
    probe = ("import json,sys;sys.path.insert(0,%r);from forge import lib, memory;"
             "print(json.dumps([memory.LITE_ROOT, lib.STATE]))" % engine)
    r = subprocess.run([sys.executable, "-c", probe], cwd=engine, env=env, capture_output=True, text=True)
    paths = json.loads(r.stdout) if r.returncode == 0 else [r.stderr[-300:]] * 2
    for label, got, rel in (("memory.LITE_ROOT", paths[0], os.path.join("data", "memory-lite")), ("lib.STATE", paths[1], "state")):
        want("%s is under ~/.forge" % label, os.path.normcase(got), os.path.normcase(os.path.join(machine, rel)))

    # 4: a linked worktree of the engine reads the real stack and writes nothing
    wt = os.path.join(world, "engine-wt")
    git(engine, "worktree", "add", "-q", wt, "-b", "wt")
    homes = sandbox.manifest(home, skip={os.path.join(machine, "engine", ".git")})
    app_before = sandbox.manifest(app)
    code, out = forge(wt, env, "sync", "--all")
    want("the worktree's dry-run lists the stack's project (its `== app.claude.json  (1 servers) ==` header)",
         (code, bool(re.search(r"^== app\.claude\.json\s+\(1 servers\) ==$", out, re.M))), (0, True))
    code, out = forge(wt, env, "sync", "--all", "--apply")
    want("the worktree's --apply is refused", "linked worktree" in out, True)
    want("the worktree wrote nothing in the homes", sandbox.manifest(home, skip={os.path.join(machine, "engine", ".git")}), homes)
    want("the worktree wrote nothing in the project", sandbox.manifest(app), app_before)

    for msg in failures:
        print("FAIL", msg)
    print("%d check(s), %d failure(s)" % (looked[0], len(failures)))
    sandbox.cleanup(failures)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
