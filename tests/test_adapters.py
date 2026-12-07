#!/usr/bin/env python3
"""A new harness is one adapter file and one line in forge/adapters/__init__.py: tests/toy_adapter.py, copied as forge/adapters/toy.py
into a world's copy of this checkout, with `toy` added to that file's ADAPTERS, is seen by every place the core names a harness,
through the one registry:

  lib.INTEGRATIONS   holds `toy` (an optional harness is an integration of config/forge.json)
  forge sync         writes its project file and its user-scope file (--apply), says it would (dry-run)
  forge skills       mirrors skills/ into its skill folder (relink_skills' targets)
  forge doctor       lists its row
  init's preflight   prints its detect() line, and --with toy is refused while its program is not on PATH
  forge uninstall    takes its files out

and an adapter that lacks one of the six names (CAPABILITIES, detect, sync_project, sync_user, doctor_rows, uninstall), or whose
CAPABILITIES miss a feature, is refused when forge starts, by a message naming what it lacks (negative controls).

Everything runs in a toy world (a copy of this checkout, a toy HOME, the fixture projects), each command a child process.

Red before the registry (this file on the commit before it): the toy file changed nothing --
  FAIL forge sync --apply wrote the toy project file -- False
  FAIL lib.INTEGRATIONS holds toy -- ('codex', 'hindsight', 'consent')
  FAIL forge doctor lists the toy row -- ...
  (and the preflight, skills, uninstall and refusal checks: 13 of 15 red; the two that pass there are the toy's
  own off-state controls)
"""
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY_SRC = os.path.join(sandbox.FORGE, "tests", "toy_adapter.py")
failures, looked = [], [0]


def check(label, ok, detail=""):
    looked[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[-1500:]))


def world(top, adapter_text, edit=None):
    """A toy world at `top`: this checkout's engine with `adapter_text` as forge/adapters/toy.py (none when None), the fixture
    config with toy on, the fixture projects under it, a toy HOME. `edit(engine)`, when given, changes the config before the
    world is committed (tests/test_adapter_claude.py). Returns (engine, env, project paths)."""
    engine, home, projects, tmp = (os.path.join(top, n) for n in ("forge", "home", "projects", "tmp"))
    sandbox.copy_checkout(engine, skip=sandbox.ASSETS | {"benchmarks", "docs", "plugins", "tests"})
    for d in (home, projects, tmp):
        os.makedirs(d)
    sandbox.seed(engine)
    if adapter_text is not None:
        os.makedirs(os.path.join(engine, "forge", "adapters"), exist_ok=True)  # absent before the registry: the file then changes nothing
        with open(os.path.join(engine, "forge", "adapters", "toy.py"), "w", encoding="utf-8") as fh:
            fh.write(adapter_text)
        listed(engine, "toy")
    pdir = os.path.join(engine, "config", "projects")
    paths = []
    for name in sorted(os.listdir(pdir)):
        p = os.path.join(pdir, name)
        with open(p, encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data.get("project_path"), str):
            data["project_path"] = os.path.join(projects, os.path.basename(data["project_path"]))
            os.makedirs(data["project_path"], exist_ok=True)
            if not data.get("frozen"):
                paths.append(data["project_path"])
            with open(p, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2)
    cfg = os.path.join(engine, "config", "forge.json")
    with open(cfg, encoding="utf-8") as fh:
        doc = json.load(fh)
    doc["integrations"]["toy"] = True
    with open(cfg, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
    skill = os.path.join(engine, "skills", "toy-common")
    os.makedirs(skill)
    with open(os.path.join(skill, "SKILL.md"), "w", encoding="utf-8") as fh:
        fh.write("---\nname: toy-common\ndescription: stub\n---\n")
    os.makedirs(os.path.join(engine, "credentials"))
    with open(os.path.join(engine, "credentials", "secrets.json"), "w", encoding="utf-8") as fh:
        fh.write("{}\n")
    os.chmod(os.path.join(engine, "credentials", "secrets.json"), 0o600)
    sandbox.installed_settings(home, engine)
    if edit:
        edit(engine)
    sandbox.git(engine, "init", "-q")
    sandbox.git(engine, "add", "-A")
    sandbox.git(engine, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-q", "-m", "world")
    return engine, sandbox.bare_env(home, tmp), paths


def forge(engine, env, *args):
    r = subprocess.run([sys.executable, os.path.join(engine, "bin", "forge")] + list(args), cwd=engine, env=env,
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=600)
    return r.returncode, r.stdout


def py(engine, env, code):
    r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, %r)\n%s" % (engine, code)], cwd=engine, env=env,
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=120)
    return r.returncode, r.stdout


def main():
    with open(TOY_SRC, encoding="utf-8") as fh:
        toy = fh.read()
    top = sandbox.mkdtemp("adapters-test-")
    engine, env, paths = world(os.path.join(top, "w"), toy)
    home = env["HOME"]
    user_file = os.path.join(home, ".toy", "settings.json")
    proj_files = [os.path.join(pp, ".toy", "servers.json") for pp in paths]
    check("the world has projects to write", len(paths) > 1, paths)

    code, out = py(engine, env, "from forge import lib; print(lib.INTEGRATIONS)")
    check("lib.INTEGRATIONS holds toy", "'toy'" in out, out)

    code, out = forge(engine, env, "sync", "--all")
    check("forge sync (dry-run) says it would write the toy files", "toy settings ->" in out and "(would write)" in out, out)
    check("forge sync (dry-run) writes none of them", not os.path.exists(user_file) and not any(map(os.path.exists, proj_files)))

    code, out = forge(engine, env, "sync", "--apply", "--all")
    check("forge sync --apply wrote the toy user file", os.path.isfile(user_file), out)
    check("sync started the toy, which is on (control)", os.path.isfile(os.path.join(home, "toy-started")), out)
    check("forge sync --apply wrote the toy project file of each project", all(map(os.path.isfile, proj_files)),
          [p for p in proj_files if not os.path.isfile(p)])

    code, out = forge(engine, env, "skills", "--apply")
    link = os.path.join(home, ".toy", "skills", "toy-common")
    if sandbox._sysutil().can_symlink():
        check("forge skills --apply mirrors skills/ into the toy skill folder", os.path.islink(link), out)
    else:
        print("NOT RUN, NOT ARMED: the skill-link case (this system refuses symbolic links)")

    code, out = py(engine, env, "sys.argv[1:] = []\nimport runpy\nrunpy.run_path('scripts/dev/support_table.py', run_name='__main__')")
    check("the support table (docs/harness-support.md's source) gains the toy's column",
          "| Claude Code | Codex | Antigravity | Toy |" in out and "no: the toy harness runs no hooks" in out, out)

    code, out = forge(engine, env, "doctor")
    check("forge doctor lists the toy row", any(l.startswith("PASS  toy files") for l in out.splitlines()), out)

    code, out = py(engine, env, "from forge import cli\nhave, broken = cli.init_preflight()\n"
                   "print('HAVE', have)\nprint('CHOICE', cli.init_choices(False, ['toy'], [], have, lambda q: True))")
    check("init's preflight prints the toy's detect() line", any(l.startswith("SKIP  toy") for l in out.splitlines()), out)
    check("init refuses --with toy while its program is not on PATH", "--with toy needs toy-harness-cli on PATH" in out, out)

    code, out = forge(engine, env, "uninstall", "--integration", "toy")
    check("uninstall --integration toy is refused while toy is on (control)", code == 1 and "toy is on" in out, out)
    code, out = forge(engine, env, "uninstall")
    check("forge uninstall (dry-run) names the toy files", "would remove" in out and ".toy" in out, out)
    code, out = forge(engine, env, "uninstall", "--apply")
    check("forge uninstall --apply takes the toy files out",
          not os.path.exists(user_file) and not any(map(os.path.exists, proj_files)), out)

    # Negative controls: an adapter that breaks the contract is refused by name, before anything is written.
    for label, text, named in (
            ("without doctor_rows", toy.replace("def doctor_rows():", "def _no_doctor_rows():"), "doctor_rows"),
            ("without a hooks capability", toy.replace('"hooks": "no: the toy harness runs no hooks", ', ""), "CAPABILITIES"),
            ("with an empty gap", toy.replace('"no: the toy harness has no deny rules"', '""'), "deny")):
        check("the broken toy (%s) differs from the toy" % label, text != toy)
        engine2, env2, _ = world(os.path.join(top, "w-" + named), text)
        code, out = forge(engine2, env2, "sync", "--apply", "--all")
        check("an adapter %s is refused, naming it" % label, code == 1 and "adapter toy" in out and named in out, (code, out))
        check("an adapter %s writes nothing" % label, not os.path.exists(os.path.join(env2["HOME"], ".toy")), out)
    registry_cases(top, toy)
    sandbox.cleanup(failed=bool(failures))


def listed(engine, name):
    """The one line of a new harness: `name` added to ADAPTERS in the world's forge/adapters/__init__.py."""
    p = os.path.join(engine, "forge", "adapters", "__init__.py")
    with open(p, encoding="utf-8") as fh:
        text = fh.read()
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text.replace('ADAPTERS = ("claude", "codex", "agy")', 'ADAPTERS = ("claude", "codex", "agy", "%s")' % name))


def put(engine, name, text, listed_too=False):
    with open(os.path.join(engine, "forge", "adapters", name), "w", encoding="utf-8") as fh:
        fh.write(text)
    if listed_too:
        listed(engine, name[:-3])


def registry_cases(top, toy):
    """The registry imports only the modules ADAPTERS lists (owner's decision), refuses a listed one whose NAME is another adapter's or
    an integration's, and an optional adapter that is off gets nothing (10.5 council, security review item 2). Red before the list
    (6dd0434, the AST pre-check): "a stray file in forge/adapters/ never runs = False": its value-less annotations
    (`CAPABILITIES: dict`, ...) passed the pre-check and its top level wrote the marker; "an optional adapter that is off writes
    nothing = False" before OPTIONAL defaulted to True."""
    marker = os.path.join(top, "stray-ran")
    stray = "open(%r, 'w').close()\n" % marker + "".join("%s: object\n" % n for n in
                                                         ("CAPABILITIES", "detect", "sync_project", "sync_user", "doctor_rows", "uninstall"))
    for label, fname in (("a stray file in forge/adapters/", "stray.py"), ("a stray file whose name is no identifier", "foo.bar.py")):
        eng, env, _ = world(os.path.join(top, "r-" + fname.replace(".", "-")), None, edit=lambda e, f=fname: put(e, f, stray))
        code, out = forge(eng, env, "--help")
        check("%s is ignored: forge --help exits 0" % label, code == 0 and "Traceback" not in out, (code, out[-800:]))
    check("a stray file in forge/adapters/ never runs", not os.path.exists(marker))
    for label, fname, text, named in (
            ("a listed adapter named claude", "shadow.py", toy + '\nNAME = "claude"\nORDER = -1\n', "'claude'"),
            ("a listed adapter named after an integration", "memo.py", toy + '\nNAME = "hindsight"\n', "'hindsight'")):
        eng, env, _ = world(os.path.join(top, "r-" + fname[:-3]), None, edit=lambda e, f=fname, t=text: put(e, f, t, True))
        code, out = forge(eng, env, "--help")
        check("%s is refused cleanly, naming it" % label, code == 1 and named in out and "Traceback" not in out, (code, out[-800:]))

    def toy_off(e):
        cfg = os.path.join(e, "config", "forge.json")
        with open(cfg, encoding="utf-8") as fh:
            doc = json.load(fh)
        doc["integrations"]["toy"] = False
        with open(cfg, "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
    eng, env, _ = world(os.path.join(top, "r-off"), toy, edit=toy_off)
    code, out = forge(eng, env, "sync", "--apply", "--all")
    check("an optional adapter that is off writes nothing (OPTIONAL defaults to True)",
          not os.path.exists(os.path.join(env["HOME"], ".toy")) and "toy settings" not in out, out[-800:])
    # Red before (6dd0434): sync started every adapter of the registry, the off ones too.
    check("an optional adapter that is off is never started", not os.path.exists(os.path.join(env["HOME"], "toy-started")))


if __name__ == "__main__":
    main()
    for f in failures:
        print("FAIL", f)
    print("%s: %d checks, %d failures" % ("FAIL" if failures else "ok", looked[0], len(failures)))
    sys.exit(1 if failures else 0)
