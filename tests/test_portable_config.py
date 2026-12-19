#!/usr/bin/env python3
"""One config for every machine: config/ names a path under the home folder `~/...` and one under the checkout `<ROOT>/...`,
the engine reads them as this machine's paths (lib.expand, lib.resolved) and never writes a resolved path back.

A desktop-shaped toy world (HOME its own, every project folder made empty at HOME/dev/Projects/<name>, the checkout beside
HOME as tests/sandbox.py's worlds keep it, the one shape lib.may_write lets a toy HOME write on Windows) is built twice at the
same place: once with its project files, MCP registry, forge.json and AGENT-SYSTEM.md in the portable form, once with the
absolute paths that form names. `forge sync --apply --all` must write the same bytes in both (every file under HOME and what it
writes into the checkout, whose config/ is left out) and print the same lines: the tokens expand to what was written before.
Then, in the portable world, the writers of config/ keep the tokens:
  * sync_skill_keep.py --apply leaves `~` (a common_env value, a project_path) and `<ROOT>` (a rule, forge's project_path) as
    written, in LF; a declared skill this machine lacks is a WARN line, exit 0, and stays; an undeclared one is still pruned;
  * `forge project add PATH` (a folder under HOME) and `forge project add NAME --template T` (projects_dir `~/dev/Projects`) write `~/dev/Projects/<name>`;
  * `forge init` writes `<ROOT>` as the forge project's project_path and no plugin_source (fwx is the folder plugins/fwx, 14.1/T6);
  * the framework table's paths read `<ROOT>` (E4);
  * the pointer block names a checkout under HOME `~/...`, and `<ROOT>` in AGENT-SYSTEM.md is the checkout in the copy (E10).

Red on 2bce86c, this file as it is: 14 of 25 checks on Linux, 15 on Windows (the LF check), first lines:
  FAIL sync --apply: the two worlds write the same files -- ... 'forge/~/dev/Projects/tool/.codex/config.toml', ...
  FAIL sync --apply: the two worlds print the same lines --    claude key: ~/dev/Projects/app
  FAIL unit: ran -- Traceback (most recent call last):
  FAIL E10: the pointer names the checkout as ~/<its folder> when it is under HOME -- <!-- BEGIN FORGE-SYSTEM-POINTER ...
  FAIL E10: <ROOT> in AGENT-SYSTEM.md is the checkout in the copy --
  FAIL E4: framework.plugin_source <ROOT> -- [None, 'framework.plugin_source.path <ROOT>/plugins/toyfw is not absolute (or ~/...)', ...
  FAIL E4: framework.paths <ROOT> -- {'verdict': '<ROOT>/scripts/design/design.py'}
  FAIL E4: local_plugins <ROOT> -- [[], ['local_plugins[0] <ROOT>/plugins/toyfw is not absolute (or ~/...)']]
  FAIL skill keep --apply: common_env `~` kept -- {..., 'MCPORTER_CONFIG': '<HOME>/.config/mcporter/mcporter.json'}
  FAIL skill keep --apply: the file is LF -- True                                          (Windows only)
  FAIL skill keep: a declared skill this machine lacks is a WARN, exit 0 -- exit 1: ! declared skill(s) not installed in ...
  FAIL forge new PATH writes ~/dev/Projects/newp -- '<HOME>/dev/Projects/newp'
  FAIL forge new NAME writes ~/dev/Projects/demo -- '<HOME>/dev/Projects/demo'
  FAIL forge init: forge's project_path is <ROOT> -- '<world>/init/forge'
  FAIL forge init: plugin_source is <ROOT>/plugins/fwx -- <world>/init/forge/plugins/fwx
The council's round (fix_cases, and the skill keep and forge config checks), red on 8cd6b94, 14 of 49 on Linux, first lines:
  FAIL H5: the worktree guard refuses a `~name/...` config path -- accepted
  FAIL H1: <ROOT> in a deny rule is refused, naming the absolute form -- None   (the same for ask, allow_read)
  FAIL H3: a ~ word beside <ROOT> is expanded -- python3 '~/x.py' '<world>/my forge/y'
  FAIL H2: the ponytail probe runs an exec form -- toy got no ruleset (exit 127: /bin/sh: 1: [/usr/bin/python3,: not found)
  FAIL H4: a missing program in a project hook refuses the project on Windows -- None
  FAIL skill keep --apply: a project's own skill not installed here is never pruned -- ['toy-common']
  FAIL forge config on a machine missing a declared skill: written and as predicted -- exit 1: forge config: written, but ...
  Their controls: agy without lib.expand, project_error without either refusal, kept() pruning, sets not warned: each red.
The last round (final_cases), red on 4a1928f, 9 of 56 on Linux and Windows:
  FAIL sync --apply: the two worlds write the same files -- ... differ: ['home/.claude.json']
  FAIL L1: a `~/...` relocation moved the key -- [... the old-app key still there ...]
  FAIL N3: a project_path not absolute after expansion is refused, ~/ok and <ROOT> are not -- [False, False, False, False, False]
  FAIL N4: <ROOT>-evil is left as written in a hook command -- python3 <world>/forge-evil/x.py
  FAIL L2: the hint is <ROOT> for this checkout's paths, mid-string too, and ~/ under HOME -- ['<world>/forge/scripts/x.py', ...]
  FAIL N5: another user's Temp is a home path, this machine's temp folder is not -- [0, 0]
  FAIL L6: a project whose folder is not here is one SKIP line naming it -- None   (and its PASS control)
Negative controls of the first round on the finished code, each mutation put back (FAILs it produced):
  sync_skill_keep reads lib.projects() resolved   -- 3: project_path `~` kept, a `<ROOT>` rule kept, forge's `<ROOT>` kept
  sync's loader without lib.resolved              -- 2: the two worlds write the same files / print the same lines
  resolved_server without lib.expand             -- 1: the two worlds write the same files (home/.claude.json)
  prune_dangling blind to declared names          -- 1: a declared skill this machine lacks stays
  system_doc.doc_text returning the text as is    -- 2: the same files (the AGENT-SYSTEM.md copies), <ROOT> in AGENT-SYSTEM.md
  ROOT_DOC absolute                               -- 1: the pointer names the checkout as ~/<its folder>
  skills._apply_common expanding common_env again -- 1: common_env `~` kept
  lib.portable returning its argument             -- 5: unit: portable, forge new PATH and NAME, forge init (both)
"""
import difflib
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

failures, looked = [], [0]
PROJECTS_REL = os.path.join("dev", "Projects")
EXTRA_DOC = "\nThe checkout's own settings: <ROOT>/config/forge.json.\n"


def check(label, ok, detail=""):
    looked[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[-1500:]))


def read_json(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


def write_json(p, doc):
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def run(engine, env, *args, cwd=None):
    r = subprocess.run([sys.executable] + list(args), cwd=cwd or engine, env=env, stdin=subprocess.DEVNULL,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=600)
    return r.returncode, r.stdout


def forge(engine, env, *args, cwd=None):
    return run(engine, env, os.path.join(engine, "bin", "forge"), *args, cwd=cwd)


def py(engine, env, code):
    return run(engine, env, "-c", "import sys; sys.path.insert(0, %r)\n%s" % (engine, code))


def stack_of(engine):
    """The toy `<stack>` of the world whose checkout is `engine` (lib.STACK: config/ and skills/)."""
    return sandbox.stack_of(os.path.join(os.path.dirname(engine), "home"))


def machine_of(engine):
    """The toy `~/.forge` of that world (lib.MACHINE: credentials/, data/, state/)."""
    return os.path.join(os.path.dirname(engine), "home", ".forge")


def world(top, portable):
    """The desktop-shaped world at `top`, emptied first: returns (engine, home, env). `portable` writes the tokens, else what
    they name here."""
    if os.path.exists(top):
        sandbox.rmtree(top)
    home, tmp = os.path.join(top, "home"), os.path.join(top, "tmp")
    projects = os.path.join(home, PROJECTS_REL)
    engine = os.path.join(top, "forge")
    stk = stack_of(engine)
    sandbox.copy_checkout(engine, skip=sandbox.ASSETS | {"benchmarks", "docs", "plugins", "tests"})
    os.makedirs(tmp)
    os.makedirs(projects)
    sandbox.seed(engine, stack=stk)
    home_t = "~" if portable else home.replace("\\", "/")
    root_t = "<ROOT>" if portable else engine.replace("\\", "/")
    pdir = os.path.join(stk, "config", "projects")
    for name in sorted(os.listdir(pdir)):
        p = os.path.join(pdir, name)
        doc = read_json(p)
        base = os.path.basename(doc["project_path"])
        if base == "forge":
            doc["project_path"] = root_t if portable else engine
        else:
            doc["project_path"] = ("~/dev/Projects/" + base) if portable else os.path.join(projects, base)
            os.makedirs(os.path.join(projects, base), exist_ok=True)
        if doc.get("project") == "app":
            doc["servers"] = ["toy-local"]
            doc["env"] = dict(doc.get("env") or {}, TOY_PATH=home_t + "/.config/toy/toy.json")
            doc["permissions"] = {"allow": ["Bash(python3 %s/scripts/design/design.py:*)" % root_t],
                                  "additionalDirectories": [root_t + "/design"]}
            if not portable:  # what expand gives a leading token: this system's separators
                doc["env"]["TOY_PATH"] = os.path.normpath(doc["env"]["TOY_PATH"])
                doc["permissions"]["additionalDirectories"] = [os.path.join(engine, "design")]
        if doc.get("hooks"):
            text = json.dumps(doc["hooks"]).replace("/opt/toy-forge", root_t)
            doc["hooks"] = json.loads(text)
            if os.name == "nt" and not portable:  # what `python3 <ROOT>/...` is on Windows: the exec form (lib.hook_command)
                for groups in doc["hooks"].values():
                    for g in groups:
                        g["hooks"] = [{"type": h["type"], "command": os.path.abspath(sys.executable).replace("\\", "/"),
                                       "args": [h["command"].split(" ", 1)[1]], "timeout": h["timeout"]} for h in g["hooks"]]
        write_json(p, doc)
    # a relocation in the portable form, and the old key it moves in ~/.claude.json (L1)
    write_json(os.path.join(stk, "config", "project-relocations.json"),
               {"relocations": [{"from": home_t + "/dev/Projects/old-app", "to": home_t + "/dev/Projects/app"}]})
    os.makedirs(home, exist_ok=True)
    write_json(os.path.join(home, ".claude.json"),
               {"projects": {os.path.join(projects, "old-app").replace("\\", "/"): {"mcpServers": {"old": {"command": "old"}}}}})
    reg_p = os.path.join(stk, "config", "mcp-registry.json")
    reg = read_json(reg_p)
    reg["servers"]["toy-local"] = {"type": "stdio", "command": root_t + "/scripts/tools/toy-mcp",
                                   "args": [home_t + "/.toy/server.js", "--flag"], "env": {}}
    if not portable:
        s = reg["servers"]["toy-local"]
        s["command"], s["args"][0] = os.path.normpath(s["command"]), os.path.normpath(s["args"][0])
    write_json(reg_p, reg)
    doc_p = os.path.join(stk, "config", "AGENT-SYSTEM.md")
    with open(doc_p, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(EXTRA_DOC.replace("<ROOT>", root_t))
    skill = os.path.join(stk, "skills", "toy-common")
    os.makedirs(skill)
    with open(os.path.join(skill, "SKILL.md"), "w", encoding="utf-8") as fh:
        fh.write("---\nname: toy-common\ndescription: stub\n---\n")
    os.makedirs(os.path.join(machine_of(engine), "credentials"))
    with open(os.path.join(machine_of(engine), "credentials", "secrets.json"), "w", encoding="utf-8") as fh:
        fh.write("{}\n")
    os.chmod(os.path.join(machine_of(engine), "credentials", "secrets.json"), 0o600)
    sandbox.installed_settings(home, engine)
    sandbox.git(engine, "init", "-q")
    sandbox.git(engine, "add", "-A")
    sandbox.git(engine, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-q", "-m", "world")
    return engine, home, sandbox.bare_env(home, tmp)


def tree(home, engine):
    """{path: bytes} of every file under HOME and of what sync writes into the checkout (the forge project's own files), less
    the stack's config/, the machine folder's credentials/ and .git (their own forms differ on purpose)."""
    out = {}
    top = os.path.dirname(engine)
    skip = {os.path.join(engine, ".git"), os.path.join(sandbox.stack_of(home), "config"), os.path.join(home, ".forge", "credentials")}
    for base in (home, engine):
        for d, dirs, files in os.walk(base):
            dirs[:] = [x for x in dirs if os.path.join(d, x) not in skip and x != ".git"]
            for n in files:
                p = os.path.join(d, n)
                with open(p, "rb") as fh:
                    out[os.path.relpath(p, top).replace("\\", "/")] = fh.read()
    return out


def project_files(engine):
    pdir = os.path.join(stack_of(engine), "config", "projects")
    out = {}
    for n in sorted(os.listdir(pdir)):
        with open(os.path.join(pdir, n), "rb") as fh:
            out[n] = fh.read()
    return out


def same_output(top):
    """Builds both worlds at `top` and runs `forge sync --apply --all` in each; returns the portable world (engine, home, env)."""
    seen = {}
    for portable in (False, True):
        engine, home, env = world(top, portable)
        before = project_files(engine)
        code, out = forge(engine, env, "sync", "--apply", "--all")
        seen[portable] = (code, out, tree(home, engine))
        if portable:
            check("sync --apply: the project files are not written", project_files(engine) == before,
                  [n for n in before if project_files(engine).get(n) != before[n]])
    (c0, o0, t0), (c1, o1, t1) = seen[False], seen[True]
    check("sync --apply: the portable world exits as the absolute one does", c1 == c0, (c1, o1))
    check("sync --apply: the absolute world wrote a project's settings (control)",
          "home/dev/Projects/app/.claude/settings.local.json" in t0, sorted(k for k in t0 if not k.startswith("forge/"))[:20])
    diff = sorted(k for k in set(t0) | set(t1) if t0.get(k) != t1.get(k))
    first = next((k for k in diff if k in t0 and k in t1), None)
    check("sync --apply: the two worlds write the same files",
          not diff, "only in absolute: %s; only in portable: %s; differ: %s%s" % (
              [k for k in diff if k not in t1], [k for k in diff if k not in t0], [k for k in diff if k in t0 and k in t1],
              "" if first is None else "\n" + "\n".join(difflib.unified_diff(
                  t0[first].decode(errors="replace").splitlines(), t1[first].decode(errors="replace").splitlines(), "absolute", "portable",
                  lineterm=""))))
    check("sync --apply: the two worlds print the same lines", o0 == o1,
          "\n".join(l for l in o1.splitlines() if l not in o0.splitlines())[:1500])
    slp = t0.get("home/dev/Projects/app/.claude/settings.local.json", b"").decode()
    check("sync --apply: the absolute world's settings hold the expanded rule (control)",
          "scripts/design/design.py:*)" in slp and "<ROOT>" not in slp and "~/" not in slp, slp[:600])
    return engine, home, env


def skill_keep_cases(engine, home, env):
    stack = stack_of(engine)
    script = os.path.join(engine, "scripts", "sync", "sync_skill_keep.py")
    app_p = os.path.join(stack, "config", "projects", "app.claude.json")
    cfg_p = os.path.join(stack, "config", "forge.json")
    sandbox.make_skill(os.path.join(home, ".claude", "skills"), "toy-common")
    # toy-gone: declared nowhere, installed nowhere here (on another machine only, or deleted: this one cannot tell), in tool, a
    # project with no extras row (an extras row replaces the list whole, which is no prune)
    tool_p = os.path.join(stack, "config", "projects", "tool.claude.json")
    tool = read_json(tool_p)
    tool["skills_keep"] = ["toy-common", "toy-gone"]
    write_json(tool_p, tool)
    code, out = run(engine, env, script, "--apply")
    check("skill keep --apply: runs", code == 0, "exit %d: %s" % (code, out))
    check("skill keep: a project's own skill not installed here is a WARN naming it", "WARN" in out and "toy-gone" in out, out)
    with open(app_p, "rb") as fh:
        raw = fh.read()
    app = json.loads(raw)
    check("skill keep --apply: common_env `~` kept", app.get("env", {}).get("MCPORTER_CONFIG") == "~/.config/mcporter/mcporter.json",
          app.get("env"))
    check("skill keep --apply: project_path `~` kept", app.get("project_path") == "~/dev/Projects/app", app.get("project_path"))
    check("skill keep --apply: a `<ROOT>` rule kept", "Bash(python3 <ROOT>/scripts/design/design.py:*)" in app["permissions"]["allow"],
          app["permissions"])
    check("skill keep --apply: the file is LF", b"\r\n" not in raw, b"\r\n" in raw)
    tool = read_json(tool_p)
    check("skill keep --apply: a project's own skill not installed here is never pruned", "toy-gone" in tool["skills_keep"],
          tool["skills_keep"])
    fj = read_json(os.path.join(stack, "config", "projects", "forge.claude.json"))
    check("skill keep --apply: forge's project_path `<ROOT>` kept", fj.get("project_path") == "<ROOT>", fj.get("project_path"))
    cfg = read_json(cfg_p)
    cfg["skill_keep"]["common_skills"] = ["toy-common", "toy-elsewhere"]  # declared, installed on another machine only
    # tool takes no common layer, so nothing adds the name back after a prune: what it holds is what the prune left
    cfg["skill_keep"]["common_exclude"] = ["tool.claude.json"]
    write_json(cfg_p, cfg)
    tool["skills_keep"] = ["toy-common", "toy-elsewhere"]
    write_json(tool_p, tool)
    code, out = run(engine, env, script, "--apply")
    check("skill keep: a declared skill this machine lacks is a WARN, exit 0",
          code == 0 and "WARN" in out and "toy-elsewhere" in out, "exit %d: %s" % (code, out))
    tool = read_json(tool_p)
    check("skill keep --apply: a declared skill this machine lacks stays", "toy-elsewhere" in tool["skills_keep"], tool["skills_keep"])
    # forge config predicts what sync_skill_keep.py leaves (configure.Plan.kept): a declared skill missing here stays in the list.
    sandbox.make_skill(os.path.join(home, ".claude", "skills"), "toy-extra")
    code, out = forge(engine, env, "config", "app", "--on", "skill:toy-extra", "--apply")
    check("forge config on a machine missing a declared skill: written and as predicted", code == 0 and "written, but" not in out,
          "exit %d: %s" % (code, out[-700:]))


def new_cases(engine, home, env):
    stack = stack_of(engine)
    folder = os.path.join(home, PROJECTS_REL, "newp")
    os.makedirs(folder)
    code, out = forge(engine, env, "project", "add", folder, "--no-guard", "--no-guard-reason", "a toy world", "--apply")
    p = os.path.join(stack, "config", "projects", "newp.claude.json")
    got = read_json(p).get("project_path") if os.path.exists(p) else None
    check("forge project add PATH writes ~/dev/Projects/newp", got == "~/dev/Projects/newp", "%r (exit %d: %s)" % (got, code, out[-600:]))
    cfg_p = os.path.join(stack, "config", "forge.json")
    cfg = read_json(cfg_p)
    cfg["projects_dir"] = "~/dev/Projects"
    write_json(cfg_p, cfg)
    cwd = os.path.join(os.path.dirname(home), "cwd")
    os.makedirs(cwd, exist_ok=True)
    genv = dict(env, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")
    code, out = forge(engine, genv, "project", "add", "demo", "--template", "generic", "--no-guard", "--no-guard-reason", "a toy world", "--apply", cwd=cwd)
    p = os.path.join(stack, "config", "projects", "demo.claude.json")
    got = read_json(p).get("project_path") if os.path.exists(p) else None
    check("forge project add NAME writes ~/dev/Projects/demo", got == "~/dev/Projects/demo", "%r (exit %d: %s)" % (got, code, out[-600:]))


def framework_cases(engine, env):
    plug = os.path.join(machine_of(engine), "plugins", "toyfw")
    os.makedirs(os.path.join(plug, ".claude-plugin"))
    write_json(os.path.join(plug, ".claude-plugin", "marketplace.json"), {"name": "toyfw", "plugins": [{"name": "toyfw"}]})
    cfg_p = os.path.join(stack_of(engine), "config", "forge.json")
    cfg = read_json(cfg_p)
    cfg.setdefault("framework", {})["paths"] = {"verdict": "<ROOT>/scripts/design/design.py"}
    write_json(cfg_p, cfg)
    code, out = py(engine, env, "import json\nfrom forge import plugins\n"
                   "doc = plugins.document({'project_path': %r}, 'toyfw', 'toy')\nprint(json.dumps(doc['paths']))" % engine)
    try:
        paths = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        paths = None
    check("E4: framework.paths <ROOT>", paths == {"verdict": os.path.join(engine, "scripts", "design", "design.py")}, [paths, out[-600:]])


def doc_cases(engine, home, env):
    """E10. The pointer block, read with HOME the checkout's parent (the desktop's shape: forge under HOME), names the checkout
    as `~/<its folder>`; `<ROOT>` in AGENT-SYSTEM.md is the checkout, in forward slashes, in the project copy sync wrote."""
    top = os.path.dirname(engine)
    code, out = py(engine, dict(env, HOME=top, USERPROFILE=top), "\n".join([
        "import json, os", "from forge import lib",
        "mod = lib.load_module('toy_sync_system_doc', os.path.join(lib.ROOT, 'scripts', 'sync', 'sync_system_doc.py'))",
        "print(json.dumps(mod.POINTER))"]))
    try:
        pointer = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        pointer = out
    check("E10: the pointer names the checkout as ~/<its folder> when it is under HOME",
          "(`~/%s`)" % os.path.basename(engine) in pointer and top.replace("\\", "/") not in pointer, pointer[:800])
    copy = os.path.join(home, PROJECTS_REL, "app", ".claude", "AGENT-SYSTEM.md")
    text = open(copy, encoding="utf-8").read() if os.path.exists(copy) else ""
    check("E10: <ROOT> in AGENT-SYSTEM.md is the checkout in the copy",
          EXTRA_DOC.replace("<ROOT>", engine.replace("\\", "/")) in text and "<ROOT>" not in text, text[-400:])


def init_case(top):
    """`forge init`'s writer alone (cli.init_write), in a toy HOME whose machine folder holds a plugins/fwx folder."""
    engine = os.path.join(top, "forge")
    stack = stack_of(engine)
    sandbox.copy_engine(engine)
    home, tmp = os.path.join(top, "home"), os.path.join(top, "tmp")
    for d in (home, tmp, os.path.join(home, ".forge", "plugins", "fwx")):
        os.makedirs(d, exist_ok=True)
    env = sandbox.bare_env(home, tmp)
    code, out = py(engine, env, "from forge import cli\ncli.init_write({})")
    cfg_p = os.path.join(stack, "config", "forge.json")
    fj_p = os.path.join(stack, "config", "projects", "forge.claude.json")
    src = read_json(cfg_p).get("framework", {}).get("plugin_source") if os.path.exists(cfg_p) else "no file"
    pp = read_json(fj_p).get("project_path") if os.path.exists(fj_p) else None
    check("forge init: forge's project_path is <ROOT>", pp == "<ROOT>", "%r (exit %d: %s)" % (pp, code, out[-600:]))
    check("forge init: no plugin_source is written (fwx is the folder plugins/fwx)", src is None or src == {"source": "git", "url": "https://example.org/fwx.git"}, src)


def unit_cases(engine, env):
    """lib.expand, lib.portable and lib.resolved in the world's engine, HOME the world's."""
    code, out = py(engine, env, "\n".join([
        "import json, os", "from forge import lib",
        "home, root = lib.HOME, lib.ROOT",
        "prof = {'project_path': '~/dev/Projects/app', 'env': {'A': '~/x', 'B': '${SECRET}', 'C': '/abs'},",
        "        'permissions': {'allow': ['Bash(python3 <ROOT>/x.py:*)'], 'additionalDirectories': ['<ROOT>/design'], 'deny': ['Read(~/y)']},",
        "        'hooks': {'Stop': [{'hooks': [{'type': 'command', 'command': 'python3 <ROOT>/hooks/x.py', 'timeout': 5}]}]}}",
        "r = lib.resolved(prof)",
        "print(json.dumps({'pp': r['project_path'], 'env': r['env'], 'perms': r['permissions'], 'hook': r['hooks']['Stop'][0]['hooks'][0],",
        "  'orig': prof['project_path'], 'portable': [lib.portable(os.path.join(home, 'dev', 'x')), lib.portable(os.path.join(root, 'y')),",
        "  lib.portable(root), lib.portable(home)], 'other': lib.expand('/srv/x'), 'tilde_user': lib.expand('~user/x'),",
        "  'home': home, 'root': root}))"]))
    try:
        got = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        check("unit: ran", False, out[-800:])
        return
    home, root = got["home"], got["root"]
    check("unit: project_path ~", got["pp"] == os.path.join(home, "dev", "Projects", "app"), got["pp"])
    check("unit: env ~ expanded, a secret and an absolute path as they are",
          got["env"] == {"A": os.path.join(home, "x"), "B": "${SECRET}", "C": "/abs"}, got["env"])
    check("unit: a <ROOT> rule, forward slashes", got["perms"]["allow"] == ["Bash(python3 %s/x.py:*)" % root.replace("\\", "/")], got["perms"])
    check("unit: additionalDirectories <ROOT>", got["perms"]["additionalDirectories"] == [os.path.join(root, "design")], got["perms"])
    check("unit: a deny rule is not touched", got["perms"]["deny"] == ["Read(~/y)"], got["perms"])
    hook = got["hook"]
    words = [hook["command"]] + hook.get("args", [])
    check("unit: a project hook's <ROOT> expanded", "<ROOT>" not in json.dumps(hook) and any(
        w.replace("\\", "/").endswith(root.replace("\\", "/") + "/hooks/x.py") for w in " ".join(words).split() + words), hook)
    check("unit: resolved never changes its argument", got["orig"] == "~/dev/Projects/app", got["orig"])
    check("unit: portable", got["portable"] == ["~/dev/x", "<ROOT>/y", "<ROOT>", "~"], got["portable"])
    check("unit: a path with no token as it is", (got["other"], got["tilde_user"]) == ("/srv/x", "~user/x"), (got["other"], got["tilde_user"]))


FINAL_PROBE = r"""
import json, os, shutil, sys, tempfile
from forge import lib, cli
out = {}
# N3: a project_path that is not absolute after lib.expand is refused, as the guards refuse it
out["n3"] = [lib.project_error({"project_path": v}) is not None for v in ("~bob/x", "<ROOT>x", "rel/x", "~/ok", "<ROOT>")]
# N4: a sibling of the checkout is no <ROOT> in a hook command either
out["n4"] = lib.expand_command("python3 <ROOT>-evil/x.py")
# N1 (Sonnet): a shell operator after <ROOT> ends the word, it is no sibling name
from forge import sysutil
out["n1"] = [lib.expand("Bash(cd <ROOT>&& ls)"), lib.expand("Bash(cd <ROOT>; ls)"),
             # on Windows a hook command is an exec form, whose program `cd` is no program: the POSIX shell line is what is asked
             "x" if sysutil.WINDOWS else lib.expand_command("cd <ROOT>&& ls")]
# S1 / P1 (both seats): a value that starts with <ROOT> names the checkout only before the end or a separator; <ROOT>;x is a
# sibling folder, left as written (and refused as a project_path), as the guards do
out["s1"] = [lib.expand(v) for v in ("<ROOT>;x", "<ROOT>&x", "<ROOT>|x", "<ROOT><x", "<ROOT>>x")] + [
    lib.project_error({"project": "s", "project_path": "<ROOT>;x"}) is not None]
# L2: a path in this checkout is <ROOT> wherever the checkout sits, mid-string too; one under HOME outside it is ~/...
R = lib.ROOT.replace("\\", "/")
out["l2"] = [cli._portable_form(R + "/scripts/x.py"), cli._portable_form("Bash(python3 " + R + "/x.py:*)"),
             cli._portable_form("python3 " + R + "/hooks/x.py"), cli._portable_form(os.path.join(lib.HOME, "dev", "x"))]
# N5: only this machine's temp folder is exempt, never another user's Temp
hits, mine = [], []
cli._absolute_homes("f:", "\\".join(["C:", "Users", "other", "AppData", "Local", "Temp", "x"]), hits)  # built from parts: forge lint
cli._absolute_homes("f:", os.path.join(os.path.realpath(tempfile.gettempdir()), "x"), mine)
out["n5"] = [len(hits), len(mine)]
# A toy HOME's world (the checkout's folder, lib.may_write's) is a test's scratch: its paths are no config's, wherever the world
# sits (on Windows in the account's temp folder, which the child's own TEMP, the world's tmp, does not name).
world = []
cli._absolute_homes("f:", os.path.join(os.path.dirname(os.path.realpath(lib.ROOT)), "projects", "x"), world)
out["n5_world"] = len(world)
# S5: a HOME overridden to a folder outside the checkout's parent (`HOME=/x forge doctor`) does not widen the exemption to it
parent = os.path.dirname(os.path.realpath(lib.ROOT))
real_lib_home = lib.HOME
lib.HOME = tempfile.mkdtemp(prefix="s5-home-", dir=os.path.dirname(parent))  # beside the world, not in it
try:
    outside = parent in cli._temp_prefixes()
finally:
    shutil.rmtree(lib.HOME, ignore_errors=True)
    lib.HOME = real_lib_home
out["s5_outside"] = outside
out["s5_beside"] = parent in cli._temp_prefixes()
# S5 round 2: a world holding the account's real home (or equal to it) is one lib.may_write refuses, so it is no exemption either
real_fn, held = sysutil.real_home, []
os.makedirs(os.path.join(parent, "s5-fake-home"), exist_ok=True)
try:
    for fake in (os.path.join(parent, "s5-fake-home"), parent):
        sysutil.real_home = lambda fake=fake: fake
        held.append(parent in cli._temp_prefixes())
finally:
    sysutil.real_home = real_fn
    shutil.rmtree(os.path.join(parent, "s5-fake-home"), ignore_errors=True)
out["s5_holds_home"] = held
# L6: one doctor line names the projects whose folder is not on this machine
ghost = os.path.join(lib.PROJECTS, "ghost.claude.json")
with open(ghost, "w") as fh:
    json.dump({"project": "ghost", "project_path": "~/dev/Projects/ghost"}, fh)
try:
    row = getattr(cli, "absent_projects_row", None)
    r = row() if row else None
    out["l6"] = [r.level, r.detail] if r else None
finally:
    os.remove(ghost)
r = row() if row else None
out["l6_none"] = r.level if r else None
# #370's `framework tags` row never asks a framework project whose folder is not on this machine (no plan, no git, no fwx there)
from forge import plugins
fwx_dir = plugins.folder("fwx")  # ~/.forge/plugins/fwx of the world (the engine copy has none): a plugin with a catalogue command, nothing more
os.makedirs(os.path.join(fwx_dir, "bin"), exist_ok=True)
with open(os.path.join(fwx_dir, "bin", "fwx"), "w") as fh:
    fh.write("")
with open(os.path.join(fwx_dir, "forge-plugin.json"), "w") as fh:
    json.dump({"harness": ["claude"], "catalogue": ["bin/fwx", "tags", "list", "--json"]}, fh)
ghostfw = os.path.join(lib.PROJECTS, "ghostfw.claude.json")
with open(ghostfw, "w") as fh:
    json.dump({"project": "ghostfw", "project_path": "~/dev/Projects/ghostfw", "plugins": ["fwx"], "plugins_keep": []}, fh)
asked, real_catalogue = [], plugins._catalogue
plugins._catalogue = lambda plugin, path: asked.append(path) or real_catalogue(plugin, path)
try:
    r = plugins.tags_row("ghostfw")
    out["tags"] = [asked, r.level, r.detail]
finally:
    plugins._catalogue = real_catalogue
    os.remove(ghostfw)
print(json.dumps(out))
"""


def final_cases(engine, env, home):
    """The last council round: L1 (relocations), L2, N3, N4, N5 and L6."""
    cj = read_json(os.path.join(home, ".claude.json"))
    keys = set(cj.get("projects") or {})
    old, new = (os.path.join(home, PROJECTS_REL, n).replace("\\", "/") for n in ("old-app", "app"))
    check("L1: a `~/...` relocation moved the key", old not in keys and new in keys, sorted(keys))
    code, out = py(engine, env, FINAL_PROBE)
    try:
        got = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        check("final: ran", False, out[-800:])
        return
    check("N3: a project_path not absolute after expansion is refused, ~/ok and <ROOT> are not",
          got["n3"] == [True, True, True, False, False], got["n3"])
    check("N4: <ROOT>-evil is left as written in a hook command", got["n4"] == "python3 <ROOT>-evil/x.py", got["n4"])
    # Red on 4d57a5c: "N1: <ROOT> before a shell operator is the checkout -- ['Bash(cd <ROOT>&& ls)', 'Bash(cd <ROOT>; ls)', 'x']"
    check("N1: <ROOT> before a shell operator is the checkout", all("<ROOT>" not in v for v in got["n1"]), got["n1"])
    check("S1: a value starting <ROOT> then ;&|<> is left as written and refused as a project_path",
          got["s1"] == ["<ROOT>;x", "<ROOT>&x", "<ROOT>|x", "<ROOT><x", "<ROOT>>x", True], got["s1"])
    check("L2: the hint is <ROOT> for this checkout's paths, mid-string too, and ~/ under HOME",
          got["l2"] == ["<ROOT>/scripts/x.py", "Bash(python3 <ROOT>/x.py:*)", "python3 <ROOT>/hooks/x.py", "~/dev/x"], got["l2"])
    check("N5: another user's Temp is a home path, this machine's temp folder is not", got["n5"] == [1, 0], got["n5"])
    # Red on 3c433c0 (Windows; Linux's temp is no home path): "N5: a toy HOME's world is not a home path -- 1", and
    # tests/test_fresh_install.py's "FAIL after the controls forge doctor exits 0 again -- ... portable config ... demo.claude.json".
    check("N5: a toy HOME's world is not a home path", got["n5_world"] == 0, got["n5_world"])
    # Red on 59049a5: "S5: a HOME outside the checkout's parent does not exempt that parent -- True"
    check("S5: a HOME outside the checkout's parent does not exempt that parent", got["s5_outside"] is False, got["s5_outside"])
    check("S5: a toy HOME beside the checkout exempts the checkout's folder", got["s5_beside"] is True, got["s5_beside"])
    # Red on b8090ad: "S5: a world holding the account's home is no exemption -- [True, True]"
    check("S5: a world holding the account's home (or equal to it) is no exemption", got["s5_holds_home"] == [False, False],
          got["s5_holds_home"])
    check("L6: a project whose folder is not here is one SKIP line naming it",
          bool(got["l6"]) and got["l6"][0] == "SKIP" and "ghost" in got["l6"][1], got["l6"])
    check("L6: with every folder here it passes", got["l6_none"] == "PASS", got["l6_none"])
    asked, level, detail = got["tags"]
    check("framework tags: a project not on this machine is not asked, and named so",
          asked == [] and level == "SKIP" and "ghostfw (not on this machine)" in detail, got["tags"])


FIX_PROBE = r"""
import json, os, sys
from forge import lib, sysutil, cli
from forge.adapters import agy
out = {}
def err(prof):
    return lib.project_error(prof)
# H1: <ROOT> in a deny or ask rule, or in a path rule anywhere, is refused; in a Bash allow rule it is expanded
out["deny"] = err({"permissions": {"deny": ["Edit(<ROOT>/hooks/**)"]}})
out["ask"] = err({"permissions": {"ask": ["Bash(<ROOT>/bin/forge:*)"]}})
out["allow_read"] = err({"permissions": {"allow": ["Read(<ROOT>/design/**)"]}})
out["allow_bash"] = err({"permissions": {"allow": ["Bash(python3 <ROOT>/x.py:*)"]}})
out["resolved_read"] = lib.resolved({"permissions": {"allow": ["Read(<ROOT>/design/**)"]}})["permissions"]["allow"]
# H5: <ROOT> not followed by a separator or the end is no checkout path
out["sibling"] = [lib.expand("<ROOT>xyz"), lib.expand("<ROOT>xyz/a"), lib.expand("Bash(<ROOT>xyz/a)"), lib.expand("~bob/x")]
# H3: a ~ word is expanded beside <ROOT> when the command is split (a root with a space)
out["h3"] = lib.expand_command("python3 ~/x.py <ROOT>/y", root=os.path.join(os.path.dirname(lib.ROOT), "my forge"))
# K4: agy's own resolver expands the program and its arguments
out["agy"] = agy._resolve_agy_server("toy", {"command": "<ROOT>/scripts/tools/toy-mcp", "args": ["~/.toy/s.js", "--flag"]}, {}, [])
# H2: the ponytail probe runs an exec-form identity without a shell
script = os.path.join(os.environ["TMPDIR"], "toy_ponytail.py")
with open(script, "w") as fh:
    fh.write("import json, sys\nev = json.load(sys.stdin)['hook_event_name']\n"
             "print(json.dumps({'hookSpecificOutput': {'hookEventName': ev, 'additionalContext': 'PONYTAIL MODE ACTIVE'}}))\n")
out["ponytail"] = cli.ponytail_probe(json.dumps([sys.executable, script]), {"hook_event_name": "SubagentStart"}, "toy", True)
# H5: the worktree guard reads a config path `~name/...` as no path, as lib.expand leaves it (`~root` names a user on POSIX)
wg = lib.load_module("toy_worktree_guard", os.path.join(lib.ROOT, "hooks", "worktree_guard.py"))
try:
    wg._absolute("~root/x", "toy")
    out["wg"] = "accepted"
except ValueError:
    out["wg"] = "refused"
# H4: on Windows a project hook's program is never a bare name: an exec form's is resolved, a missing one refuses the project
sysutil.WINDOWS = True
out["h4_missing"] = err({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "nosuchprog-toy <ROOT>/x.py"}]}]}})
out["h4_python"] = err({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python3 <ROOT>/x.py"}]}]}})
h = lib.resolved({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python3", "args": ["<ROOT>/x.py"]}]}]}})
out["h4_args"] = h["hooks"]["Stop"][0]["hooks"][0]
out["root"], out["home"] = lib.ROOT, lib.HOME
print(json.dumps(out))
"""


def fix_cases(engine, env):
    """The council's round: H1 (rules), H2 (ponytail probe), H3, H4, H5 and K4 (agy), in the world's engine."""
    code, out = py(engine, env, FIX_PROBE)
    try:
        got = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        check("fix: ran", False, out[-800:])
        return
    root, home = got["root"], got["home"]
    check("H5: the worktree guard refuses a `~name/...` config path", got["wg"] == "refused", got["wg"])
    for key in ("deny", "ask", "allow_read"):
        check("H1: <ROOT> in a %s rule is refused, naming the absolute form" % key,
              isinstance(got[key], str) and "<ROOT>" in got[key] and "absolute" in got[key], got[key])
    check("H1: <ROOT> in a Bash allow rule is fine (control)", got["allow_bash"] is None, got["allow_bash"])
    check("H1: a path rule is not expanded, so the refusal sees it", got["resolved_read"] == ["Read(<ROOT>/design/**)"], got["resolved_read"])
    check("H5: <ROOT> not followed by a separator, and ~name, are left as written",
          got["sibling"] == ["<ROOT>xyz", "<ROOT>xyz/a", "Bash(<ROOT>xyz/a)", "~bob/x"], got["sibling"])
    h3 = got["h3"]
    check("H3: a ~ word beside <ROOT> is expanded", "~/x.py" not in h3 and (home.replace("\\", "/") + "/x.py") in h3.replace("\\", "/"), h3)
    agy = got["agy"] or {}
    check("K4: agy expands <ROOT> and ~ in command and args",
          (agy.get("command"), agy.get("args")) == (os.path.join(root, "scripts", "tools", "toy-mcp"), [os.path.join(home, ".toy", "s.js"), "--flag"]),
          agy)
    check("H2: the ponytail probe runs an exec form", got["ponytail"] is None, got["ponytail"])
    check("H4: a missing program in a project hook refuses the project on Windows",
          isinstance(got["h4_missing"], str) and "nosuchprog-toy" in got["h4_missing"], got["h4_missing"])
    check("H4: python3 is the interpreter, never refused (control)", got["h4_python"] is None, got["h4_python"])
    a = got["h4_args"]
    check("H4: an exec form's bare python3 becomes the interpreter's path",
          os.path.isabs(a.get("command", "")) and "<ROOT>" not in json.dumps(a), a)


ABSENT_ROWS = ("skill names", "project roots", "instruction files", "agents md", "guard ghost", "worktree guard ghost",
               "framework ignore", "memory")


STACK_PROBE = r"""
import json, os
from forge import lib, cli, sysutil
out = {"stack": lib.STACK, "root": lib.ROOT}
out["expand"] = [lib.expand("<STACK>/config/hooks/x.py"), lib.expand("<STACK>"), lib.expand("Bash(python3 <STACK>/x.py:*)"),
                 lib.expand("<STACK>-evil/x"), lib.expand("<STACK>x"), lib.expand("<STACK>;x")]
out["command"] = ["x" if sysutil.WINDOWS else lib.expand_command("python3 <STACK>/config/hooks/x.py <ROOT>/y"),
                  lib.expand_command("python3 <STACK>-evil/x.py")]
prof = {"permissions": {"allow": ["Bash(python3 <STACK>/x.py:*)", "Read(<STACK>/skills/**)"], "deny": ["Read(<STACK>/y)"]},
        "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "python3 <STACK>/config/hooks/x.py", "timeout": 5}]}]}}
r = lib.resolved(prof)
out["resolved_allow"] = r["permissions"]["allow"]
out["resolved_hook"] = json.dumps(r["hooks"])
out["deny_error"] = lib.project_error(dict(prof, project="s"))
# the stale-reference row: <ROOT>/config/ and <ROOT>/skills/ moved to <STACK>
lib.settings = lambda: {"user_hooks": [{"event": "Stop", "command": "python3 <ROOT>/config/hooks/x.py", "timeout": 5, "marker": "x",
                                        "matcher": None, "agents": ["claude"]}], "doctor_extra": []}
lib.projects = lambda skipped=None, raw=False: {"p": {"permissions": {"allow": ["Bash(python3 <ROOT>/skills/a/run.py:*)"]}}}
row = cli.stale_root_row()
out["stale"] = [row.level, row.detail]
lib.settings = lambda: {"user_hooks": [{"command": "python3 <ROOT>/hooks/x.py <STACK>/config/y.py"}]}
lib.projects = lambda skipped=None, raw=False: {"p": {}}
row = cli.stale_root_row()
out["stale_ok"] = [row.level, row.detail]
print(json.dumps(out))
"""


def stack_cases(engine, env):
    """`<STACK>` (the person's <stack>) beside `<ROOT>` (the checkout): expanded wherever `<ROOT>` is, with its sibling-word guard,
    and a doctor row that names a `<ROOT>/config/` or `<ROOT>/skills/` reference as stale. Red before: "stack: ran -- AttributeError:
    module 'forge.cli' has no attribute 'stale_root_row'" and, with the row stubbed, "stack: <STACK> expands to the stack in a value
    -- ['<STACK>/config/hooks/x.py', '<STACK>', 'Bash(python3 <STACK>/x.py:*)', ...]"."""
    code, out = py(engine, env, STACK_PROBE)
    try:
        got = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        check("stack: ran", False, out[-800:])
        return
    stack, root = got["stack"], got["root"]
    fs = stack.replace("\\", "/")
    e = got["expand"]
    check("stack: <STACK> expands to the stack in a value, bare, mid-string",
          e[:3] == [os.path.normpath(stack + "/config/hooks/x.py"), os.path.normpath(stack), "Bash(python3 %s/x.py:*)" % fs], e)
    check("stack: <STACK>-evil, <STACK>x and <STACK>;x are left as written", e[3:] == ["<STACK>-evil/x", "<STACK>x", "<STACK>;x"], e)
    c = got["command"]
    check("stack: a hook command expands both tokens", "<STACK>" not in c[0] and "<ROOT>" not in c[0] and
          fs in c[0].replace("\\", "/") and root.replace("\\", "/") + "/y" in c[0].replace("\\", "/") or sysutil_windows(c[0]), c)
    check("stack: <STACK>-evil is left as written in a hook command", c[1] == "python3 <STACK>-evil/x.py", c)
    check("stack: a Bash allow rule and a project hook expand <STACK>, a path rule is left for the refusal",
          got["resolved_allow"] == ["Bash(python3 %s/x.py:*)" % fs, "Read(<STACK>/skills/**)"] and "<STACK>" not in got["resolved_hook"],
          (got["resolved_allow"], got["resolved_hook"]))
    check("stack: <STACK> in a deny rule is refused, naming the absolute form",
          isinstance(got["deny_error"], str) and "<STACK>" in got["deny_error"], got["deny_error"])
    lvl, detail = got["stale"]
    check("stale: a <ROOT>/config/ or <ROOT>/skills/ reference is a FAIL naming <STACK>",
          lvl == "FAIL" and "<ROOT>/config/hooks/x.py" in detail and "<ROOT>/skills/a/run.py" in detail and "<STACK>" in detail, got["stale"])
    check("stale: <ROOT>/hooks and <STACK> are no stale reference (control)", got["stale_ok"][0] == "PASS", got["stale_ok"])


def sysutil_windows(command):
    return os.name == "nt" and "<STACK>" not in command and "<ROOT>" not in command


def doctor_lines(out):
    """{row name: [(level, detail)]} of a `forge doctor` output (lib.report's `LEVEL  name  detail` lines)."""
    rows = {}
    for line in out.splitlines():
        level = line[:4].strip()
        if level in ("PASS", "WARN", "FAIL", "SKIP"):
            rest = line[6:]
            name, detail = rest[:22].strip(), rest[23:]
            rows.setdefault(name, []).append((level, detail))
    return rows


def absent_cases(engine, home, env):
    """L4: a registered project whose folder is not on this machine (the shared config's other machine's) is a SKIP saying so in
    every doctor row that reads inside its folder, in `forge doctor` and `forge doctor NAME`, never a FAIL; a project whose folder
    is here but whose settings.local.json is missing still FAILs its guard row (control).
    Red on 59049a5, 13 of 76 checks on Linux (`forge doctor ghost`, the full doctor's guard rows, memory_doctor.py), first lines:
      FAIL L4: forge doctor ghost has no FAIL -- ['skill names', 'project roots', 'instruction files', 'agents md', 'guard ghost',
           'worktree guard ghost', 'framework ignore', 'memory']
      FAIL L4: forge doctor: guard ghost is a SKIP saying it is not on this machine -- [('FAIL', '...ghost/.claude/settings.local.json
           cannot be read (FileNotFoundError) -- forge sync --apply NAME; ...')]"""
    pdir = os.path.join(stack_of(engine), "config", "projects")
    ghost, bare = os.path.join(pdir, "ghost.claude.json"), os.path.join(pdir, "bare.claude.json")
    common = {"command_guard": True, "worktree_guard": True, "plugins": ["toyfw"], "plugins_keep": ["claude-mem-lite@sdsrss"]}
    # a plugin with an ignore block (this world carries none in ~/.forge/plugins): the rows that read inside a project's folder are those the project's plugins ask for
    os.makedirs(os.path.join(machine_of(engine), "plugins", "toyfw"))
    write_json(os.path.join(machine_of(engine), "plugins", "toyfw", "forge-plugin.json"), {"harness": ["claude"], "ignore": True})
    write_json(ghost, dict(common, project="ghost", project_path="~/dev/Projects/ghost"))
    write_json(bare, {"project": "bare", "project_path": "~/dev/Projects/bare", "command_guard": True})
    bare_dir = os.path.join(home, PROJECTS_REL, "bare")
    os.makedirs(bare_dir, exist_ok=True)
    try:
        code, out = forge(engine, env, "doctor", "ghost")
        rows = doctor_lines(out)
        check("L4: forge doctor ghost ran its rows", "project" in rows, out[-1500:])
        check("L4: forge doctor ghost has no FAIL", not any(l == "FAIL" for rs in rows.values() for l, _ in rs),
              sorted(n for n, rs in rows.items() if any(l == "FAIL" for l, _ in rs)))
        # Off Linux the memory row is Linux-only (forge doctor's own SKIP); on Windows the powershell deny row reads the settings file.
        for name in ABSENT_ROWS + (("powershell deny",) if os.name == "nt" else ()):
            got = rows.get(name, [])
            linux_only = not sys.platform.startswith("linux") and name == "memory"
            check("L4: forge doctor ghost: %s is a SKIP saying it is not on this machine" % name,
                  bool(got) and all(l == "SKIP" and (linux_only or "ghost" in d and "not on this machine" in d) for l, d in got), got)
        code, out = forge(engine, env, "doctor")
        rows = doctor_lines(out)
        check("L4: forge doctor: no FAIL names ghost",
              not any(l == "FAIL" and "ghost" in n + d for n, rs in rows.items() for l, d in rs),
              [(n, l, d[:200]) for n, rs in rows.items() for l, d in rs if l == "FAIL" and "ghost" in n + d])
        for name in ("guard ghost", "worktree guard ghost"):
            got = rows.get(name, [])
            check("L4: forge doctor: %s is a SKIP saying it is not on this machine" % name,
                  bool(got) and all(l == "SKIP" and "not on this machine" in d for l, d in got), got)
        code, out = run(engine, env, os.path.join(engine, "scripts", "sync", "memory_doctor.py"), "--project", "ghost", "--verbose")
        # The toy world's machine checks fail on their own; only ghost's lines are this case's.
        ghost_fails = [l for l in out.splitlines() if l.lstrip().startswith("FAIL") and "ghost/" in l]
        check("L4: memory_doctor.py (the full doctor's memory row) has no FAIL of ghost, and says it is not on this machine",
              not ghost_fails and "ghost is not on this machine" in out, "exit %d: %s" % (code, ghost_fails or out[-800:]))
        # Control, green before and after: a folder that is here with no settings file is a real fault.
        got = rows.get("guard bare", [])
        check("L4 control: forge doctor: guard bare (folder here, no settings.local.json) still FAILs",
              bool(got) and all(l == "FAIL" and "cannot be read (FileNotFoundError)" in d for l, d in got), got)
        code, out = forge(engine, env, "doctor", "bare")
        got = doctor_lines(out).get("guard bare", [])
        check("L4 control: forge doctor bare: the guard row still FAILs, exit 1",
              code == 1 and bool(got) and all(l == "FAIL" and "cannot be read (FileNotFoundError)" in d for l, d in got), [code, got])
    finally:
        for p in (ghost, bare):
            os.remove(p)
        shutil.rmtree(bare_dir, ignore_errors=True)


def main():
    top = sandbox.mkdtemp("portable-config-")
    try:
        engine, home, env = same_output(os.path.join(top, "w"))
        unit_cases(engine, env)
        fix_cases(engine, env)
        stack_cases(engine, env)
        final_cases(engine, env, home)
        absent_cases(engine, home, env)
        doc_cases(engine, home, env)
        framework_cases(engine, env)
        skill_keep_cases(engine, home, env)
        new_cases(engine, home, env)
        init_case(os.path.join(top, "init"))
    finally:
        sandbox.cleanup()
    for f in failures:
        print("FAIL", f)
    print("%d checks, %d failed" % (looked[0], len(failures)))
    if looked[0] == 0:
        print("FAIL nothing looked at")
        return 1
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
