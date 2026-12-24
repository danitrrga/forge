#!/usr/bin/env python3
"""A new harness is one adapter file and one line in plasma/adapters/__init__.py: tests/toy_adapter.py, copied as plasma/adapters/toy.py
into a world's copy of this checkout, with `toy` added to that file's ADAPTERS, is seen by every place the core names a harness,
through the one registry:

  lib.INTEGRATIONS   holds `toy` (an optional harness is an integration of config/plasma.json)
  plasma sync         writes its project file and its user-scope file (--apply), says it would (dry-run)
  plasma skills       mirrors skills/ into its skill folder (relink_skills' targets)
  plasma doctor       lists its row
  init's preflight   prints its detect() line, and --with toy is refused while its program is not on PATH
  plasma uninstall    takes its files out

and an adapter that lacks one of the six names (CAPABILITIES, detect, sync_project, sync_user, doctor_rows, uninstall), or whose
CAPABILITIES miss a feature, is refused when plasma starts, by a message naming what it lacks (negative controls).

Everything runs in a toy world (a copy of this checkout, a toy HOME, the fixture projects), each command a child process.

Red before the registry (this file on the commit before it): the toy file changed nothing --
  FAIL plasma sync --apply wrote the toy project file -- False
  FAIL lib.INTEGRATIONS holds toy -- ('codex', 'hindsight', 'consent')
  FAIL plasma doctor lists the toy row -- ...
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

TOY_SRC = os.path.join(sandbox.PLASMA, "tests", "toy_adapter.py")
failures, looked = [], [0]


def check(label, ok, detail=""):
    looked[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[-1500:]))


_ENGINE_BASE = None


def _engine_base():
    global _ENGINE_BASE
    if _ENGINE_BASE is None or not os.path.isdir(_ENGINE_BASE):
        base = sandbox.mkdtemp("adapters-base-")
        sandbox.copy_checkout(base, skip=sandbox.ASSETS | {"benchmarks", "docs", "plugins", "tests"})
        sandbox.seed(base)
        _ENGINE_BASE = base
    return _ENGINE_BASE


def stack_of(engine):
    """The stack `<stack>` of the world whose engine is `engine` (world() puts the toy HOME beside it)."""
    return sandbox.stack_of(os.path.join(os.path.dirname(engine), "home"))


def world(top, adapter_text, edit=None):
    """A toy world at `top`: this checkout's engine with `adapter_text` as plasma/adapters/toy.py (none when None), the fixture
    config with toy on, the fixture projects under it, a toy HOME. `edit(engine)`, when given, changes the config before the
    world is committed (tests/test_adapter_claude.py). Returns (engine, env, project paths)."""
    engine, home, projects, tmp = (os.path.join(top, n) for n in ("plasma", "home", "projects", "tmp"))
    shutil.copytree(_engine_base(), engine)
    for d in (home, projects, tmp):
        os.makedirs(d)
    if adapter_text is not None:
        os.makedirs(os.path.join(engine, "plasma", "adapters"), exist_ok=True)  # absent before the registry: the file then changes nothing
        with open(os.path.join(engine, "plasma", "adapters", "toy.py"), "w", encoding="utf-8") as fh:
            fh.write(adapter_text)
        listed(engine, "toy")
    stack, machine = sandbox.homes(engine, home)
    pdir = os.path.join(stack, "config", "projects")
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
    cfg = os.path.join(stack, "config", "plasma.json")
    with open(cfg, encoding="utf-8") as fh:
        doc = json.load(fh)
    doc["integrations"]["toy"] = True
    with open(cfg, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
    skill = os.path.join(stack, "skills", "toy-common")
    os.makedirs(skill)
    with open(os.path.join(skill, "SKILL.md"), "w", encoding="utf-8") as fh:
        fh.write("---\nname: toy-common\ndescription: stub\n---\n")
    os.makedirs(os.path.join(machine, "credentials"), exist_ok=True)
    with open(os.path.join(machine, "credentials", "secrets.json"), "w", encoding="utf-8") as fh:
        fh.write("{}\n")
    os.chmod(os.path.join(machine, "credentials", "secrets.json"), 0o600)
    sandbox.installed_settings(home, engine)
    if edit:
        edit(engine)
    sandbox.git(engine, "init", "-q")
    sandbox.git(engine, "add", "-A")
    sandbox.git(engine, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-q", "-m", "world")
    return engine, sandbox.bare_env(home, tmp), paths


def plasma(engine, env, *args):
    r = subprocess.run([sys.executable, os.path.join(engine, "bin", "plasma")] + list(args), cwd=engine, env=env,
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=600)
    return r.returncode, r.stdout


def py(engine, env, code):
    r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, %r)\n%s" % (engine, code)], cwd=engine, env=env,
                       stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=120)
    return r.returncode, r.stdout


def main():
    with open(TOY_SRC, encoding="utf-8") as fh:
        toy = fh.read()
    # Red before: "the support table is what the adapters say -- (1, '! adapter agy (plasma/adapters/agy.py) lacks CAPABILITIES, ...')":
    # the script read the registry before plasma.lib, which agy.py imports, and the import went round in a circle.
    r = subprocess.run([sys.executable, os.path.join(sandbox.PLASMA, "scripts", "dev", "support_table.py"), "--check"], capture_output=True, text=True)
    check("the support table is what the adapters say", r.returncode == 0, (r.returncode, r.stdout + r.stderr))
    top = sandbox.mkdtemp("adapters-test-")
    engine, env, paths = world(os.path.join(top, "w"), toy)
    home = env["HOME"]
    user_file = os.path.join(home, ".toy", "settings.json")
    proj_files = [os.path.join(pp, ".toy", "servers.json") for pp in paths]
    check("the world has projects to write", len(paths) > 1, paths)

    code, out = py(engine, env, "from plasma import lib; print(lib.INTEGRATIONS)")
    check("lib.INTEGRATIONS holds toy", "'toy'" in out, out)

    code, out = plasma(engine, env, "sync", "--all")
    check("plasma sync (dry-run) says it would write the toy files", "toy settings ->" in out and "(would write)" in out, out)
    check("plasma sync (dry-run) writes none of them", not os.path.exists(user_file) and not any(map(os.path.exists, proj_files)))

    code, out = plasma(engine, env, "sync", "--apply", "--all")
    check("plasma sync --apply wrote the toy user file", os.path.isfile(user_file), out)
    check("sync started the toy, which is on (control)", os.path.isfile(os.path.join(home, "toy-started")), out)
    check("plasma sync --apply wrote the toy project file of each project", all(map(os.path.isfile, proj_files)),
          [p for p in proj_files if not os.path.isfile(p)])

    code, out = plasma(engine, env, "skills", "--apply")
    link = os.path.join(home, ".toy", "skills", "toy-common")
    if sandbox._sysutil().can_symlink():
        check("plasma skills --apply mirrors skills/ into the toy skill folder", os.path.islink(link), out)
    else:
        print("NOT RUN, NOT ARMED: the skill-link case (this system refuses symbolic links)")

    code, out = plasma(engine, env, "doctor")
    check("plasma doctor lists the toy row", any(l.startswith("PASS  toy files") for l in out.splitlines()), out)

    code, out = py(engine, env, "from plasma import cli\nhave, broken = cli.init_preflight()\n"
                   "print('HAVE', have)\nprint('CHOICE', cli.init_choices(False, ['toy'], [], have, lambda q: True))")
    check("init's preflight prints the toy's detect() line", any(l.startswith("SKIP  toy") for l in out.splitlines()), out)
    check("init refuses --with toy while its program is not on PATH", "--with toy needs toy-harness-cli on PATH" in out, out)

    code, out = plasma(engine, env, "uninstall", "--integration", "toy")
    check("uninstall --integration toy is refused while toy is on (control)", code == 1 and "toy is on" in out, out)
    code, out = plasma(engine, env, "uninstall")
    check("plasma uninstall (dry-run) names the toy files", "would remove" in out and ".toy" in out, out)
    code, out = plasma(engine, env, "uninstall", "--apply")
    check("plasma uninstall --apply takes the toy files out",
          not os.path.exists(user_file) and not any(map(os.path.exists, proj_files)), out)

    # Negative controls: an adapter that breaks the contract is refused by name, before anything is written.
    for label, text, named in (
            ("without doctor_rows", toy.replace("def doctor_rows():", "def _no_doctor_rows():"), "doctor_rows"),
            ("without a hooks capability", toy.replace('"hooks": "no: the toy harness runs no hooks", ', ""), "CAPABILITIES"),
            ("with an empty gap", toy.replace('"no: the toy harness has no deny rules"', '""'), "deny")):
        check("the broken toy (%s) differs from the toy" % label, text != toy)
        engine2, env2, _ = world(os.path.join(top, "w-" + named), text)
        code, out = plasma(engine2, env2, "sync", "--apply", "--all")
        check("an adapter %s is refused, naming it" % label, code == 1 and "adapter toy" in out and named in out, (code, out))
        check("an adapter %s writes nothing" % label, not os.path.exists(os.path.join(env2["HOME"], ".toy")), out)
    registry_cases(top, toy)
    sandbox.cleanup(failed=bool(failures))


def put(engine, name, text, listed_too=False):
    with open(os.path.join(engine, "plasma", "adapters", name), "w", encoding="utf-8") as fh:
        fh.write(text)
    if listed_too:
        listed(engine, name[:-3])


def registry_cases(top, toy):
    """The registry imports only the modules ADAPTERS lists, refuses a listed one whose NAME is another adapter's, and an optional
    adapter that is off gets nothing (10.5 council, security review item 2). Seen red, one mutation of plasma/adapters/__init__.py each:
      every plasma/adapters/*.py imported, not only ADAPTERS -> "FAIL a stray file in plasma/adapters/ never runs -- " and "FAIL a stray
        file in plasma/adapters/ is ignored: plasma --help exits 0 -- (1, '! adapter stray (plasma/adapters/stray.py) lacks CAPABILITIES, ..."
      the NAME check `if m.NAME in base.RESERVED or m.NAME in seen:` made `if False:` -> "FAIL a listed adapter named claude is
        refused cleanly, naming it -- (0, '...usage...')"
      active() returning every adapter, off ones too -> "FAIL an optional adapter that is off is never started -- """
    marker = os.path.join(top, "stray-ran")
    stray = "open(%r, 'w').close()\n" % marker + "".join("%s: object\n" % n for n in
                                                         ("CAPABILITIES", "detect", "sync_project", "sync_user", "doctor_rows", "uninstall"))
    eng, env, _ = world(os.path.join(top, "r-stray"), None, edit=lambda e: put(e, "stray.py", stray))
    code, out = plasma(eng, env, "--help")
    check("a stray file in plasma/adapters/ is ignored: plasma --help exits 0", code == 0 and "Traceback" not in out, (code, out[-800:]))
    check("a stray file in plasma/adapters/ never runs", not os.path.exists(marker))
    eng, env, _ = world(os.path.join(top, "r-shadow"), None, edit=lambda e: put(e, "shadow.py", toy + '\nNAME = "claude"\nORDER = -1\n', True))
    code, out = plasma(eng, env, "--help")
    check("a listed adapter named claude is refused cleanly, naming it", code == 1 and "'claude'" in out and "Traceback" not in out, (code, out[-800:]))

    def toy_off(e):
        cfg = os.path.join(stack_of(e), "config", "plasma.json")
        with open(cfg, encoding="utf-8") as fh:
            doc = json.load(fh)
        doc["integrations"]["toy"] = False
        with open(cfg, "w", encoding="utf-8") as fh:
            json.dump(doc, fh)
    eng, env, _ = world(os.path.join(top, "r-off"), toy, edit=toy_off)
    code, out = plasma(eng, env, "sync", "--apply", "--all")
    check("an optional adapter that is off writes nothing", not os.path.exists(os.path.join(env["HOME"], ".toy")) and "toy settings" not in out, out[-800:])
    check("an optional adapter that is off is never started", not os.path.exists(os.path.join(env["HOME"], "toy-started")))


def listed(engine, name):
    """The one line of a new harness: `name` added to ADAPTERS in the world's plasma/adapters/__init__.py."""
    p = os.path.join(engine, "plasma", "adapters", "__init__.py")
    with open(p, encoding="utf-8") as fh:
        text = fh.read()
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text.replace('ADAPTERS = ("claude", "codex", "agy")', 'ADAPTERS = ("claude", "codex", "agy", "%s")' % name))


if __name__ == "__main__":
    main()
    for f in failures:
        print("FAIL", f)
    print("%s: %d checks, %d failures" % ("FAIL" if failures else "ok", looked[0], len(failures)))
    sys.exit(1 if failures else 0)
