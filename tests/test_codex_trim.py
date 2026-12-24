#!/usr/bin/env python3
"""Codex skill trim (10.7 T3):
  1. $CODEX_HOME/skills holds ONLY skill_keep.common_skills (non-common skills are absent and
     stale plasma-owned links to non-common skills are pruned; unowned real dirs/files and
     foreign symlinks stay; Claude Code's ~/.claude/skills still links every skill in skills/).
  2. Each project's <project>/.agents/skills/ holds BOTH the project's own .claude/skills/ AND
     its skill_keep extras (selected skills beyond common_skills that live in plasma's skills/)
     as real symlinks made through sysutil.symlink on every OS.
  3. An unowned real directory or regular file in <project>/.agents/skills/ is NEVER replaced
     and is named in output.
  4. Removing an extra from skills_keep removes its stale symlink on the next sync (including
     when it was the only link in .agents/skills/).
  5. `plasma uninstall` (whole and `--integration codex`) removes BOTH own-skill links and
     extras' links from <project>/.agents/skills/ (and $CODEX_HOME/skills), leaving unowned
     real directories/files and foreign symlinks intact.
  6. `common_opt_out` and `common_exclude` gaps for harnesses without per-project global-skill
     hiding are surfaced via plasma/skills.py (SHARED_SKILL_GAP and skill_trim_gaps).
  7. On Windows without Developer Mode, sysutil.SymlinkError is reported cleanly with the
     Developer Mode instructions without crashing unrelated steps; pure logic and dry-run
     checks run everywhere, and real-symlink checks run wherever sysutil.can_symlink() is True.
"""
import copy
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOP = sandbox.mkdtemp("codex-trim-test-")
HOME = os.path.join(TOP, "inproc-home")
os.makedirs(HOME)
sandbox.set_home(HOME)  # before importing plasma: HOME-derived constants are computed at import
for _var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME"):
    os.environ.pop(_var, None)
os.environ.update(sandbox.GIT_ENV)
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib, skills, sysutil  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)

FIXTURE_JSON = os.path.join(sandbox.PLASMA, "tests", "fixtures", "config", "plasma.json")
RELINK = os.path.join("scripts", "sync", "relink_skills.py")
ALL_SKILLS = ("common-a", "extra-b", "extra-c", "other-d")

failures = []
n_checks = [0]
not_run = []


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:1000]))


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def write_json(path, doc):
    write(path, json.dumps(doc, indent=2) + "\n")


def read(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def make_skill(parent, name):
    write(os.path.join(parent, name, "SKILL.md"), "---\nname: %s\ndescription: toy\n---\n" % name)


def build_relink_world(tag, codex=True, common=("common-a",)):
    """A toy plasma checkout for relink_skills.py: four skills in skills/, toy plasma.json, empty HOME."""
    base = os.path.join(TOP, tag)
    root = os.path.join(base, "plasma")
    home = os.path.join(base, "home")
    codex_home = os.path.join(base, "codex-home")
    tmp = os.path.join(base, "tmp")
    for d in (home, tmp):
        os.makedirs(d, exist_ok=True)
    stack = sandbox.stack_of(home)  # the toy <stack>: config/ and skills/ are the stack's
    os.makedirs(os.path.join(stack, "config", "projects"), exist_ok=True)
    sandbox.mini_root(root, RELINK, stack=stack)
    with open(FIXTURE_JSON, encoding="utf-8") as fh:
        cfg = json.load(fh)
    cfg["integrations"]["codex"] = codex
    cfg["skill_keep"]["common_skills"] = list(common)
    write_json(os.path.join(stack, "config", "plasma.json"), cfg)
    for n in ALL_SKILLS:
        make_skill(os.path.join(stack, "skills"), n)
    return base, root, home, codex_home, tmp


def run_relink(root, home, codex_home, tmp, *args):
    env = sandbox.bare_env(home, tmp, CODEX_HOME=codex_home)
    r = subprocess.run([sys.executable, os.path.join(root, RELINK)] + list(args),
                       cwd=root, env=env, capture_output=True, text=True, timeout=60)
    return r.returncode, r.stdout + r.stderr


def counts(out):
    m = re.search(r"(\d+) (?:would be )?linked, (\d+) (?:would be )?pruned", out)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def build_full_world(tag, common=("common-a",)):
    """A self-contained engine copy with plasma/skills/, toy config/plasma.json, two projects, and a toy HOME."""
    base = os.path.join(TOP, tag)
    root = os.path.join(base, "plasma")
    home = os.path.join(base, "home")
    codex_home = os.path.join(base, "codex-home")
    app = os.path.join(base, "projects", "app")
    extras_only = os.path.join(base, "projects", "extras-only")
    tmp = os.path.join(base, "tmp")
    for d in (home, app, extras_only, tmp):
        os.makedirs(d, exist_ok=True)
    stack, machine = sandbox.stack_of(home), os.path.join(home, ".plasma")  # the toy <stack> and ~/.plasma
    sandbox.copy_engine(root)
    sandbox.seed(root, stack=stack)
    for n in ALL_SKILLS:
        make_skill(os.path.join(stack, "skills"), n)
    cfg_path = os.path.join(stack, "config", "plasma.json")
    with open(cfg_path, encoding="utf-8") as fh:
        cfg = json.load(fh)
    cfg["integrations"] = {"codex": True, "consent": False}
    cfg["codex_harness"] = False
    cfg["skill_keep"]["common_skills"] = list(common)
    cfg["skill_keep"]["extras"] = {}
    write_json(cfg_path, cfg)
    pdir = os.path.join(stack, "config", "projects")
    for fn in os.listdir(pdir):
        os.remove(os.path.join(pdir, fn))
    write_json(os.path.join(pdir, "app.claude.json"), {
        "project": "app", "project_path": app, "servers": [],
        "skills_keep": ["common-a", "extra-b"], "plugins_keep": [],
    })
    write_json(os.path.join(pdir, "extras-only.claude.json"), {
        "project": "extras-only", "project_path": extras_only, "servers": [],
        "skills_keep": ["common-a", "extra-b", "extra-c"], "plugins_keep": [],
    })
    write_json(os.path.join(machine, "credentials", "secrets.json"), {})
    make_skill(os.path.join(app, ".claude", "skills"), "own-s")
    write(os.path.join(app, "CLAUDE.md"), "# app\n")
    write(os.path.join(extras_only, "CLAUDE.md"), "# extras-only\n")
    sandbox.git(root, "init", "-q")
    sandbox.git(root, "add", "-A")
    sandbox.git(root, "commit", "-q", "-m", "world")
    for p in (app, extras_only):
        sandbox.git(p, "init", "-q")
    sandbox.installed_settings(home, root)
    env = sandbox.bare_env(home, tmp, CODEX_HOME=codex_home)
    return base, root, home, codex_home, app, extras_only, env


def run_plasma(root, env, *args):
    r = subprocess.run([sys.executable, os.path.join(root, "bin", "plasma")] + list(args),
                       cwd=root, env=env, capture_output=True, text=True, timeout=180)
    return r.returncode, r.stdout + r.stderr


# ==============================================================================
# Group A: pure logic, dry-run, and Developer Mode error handling (every OS)
# ==============================================================================
def run_pure_and_dryrun():
    # A1. Gap contract helpers in plasma/skills.py
    gap_text = getattr(skills, "SHARED_SKILL_GAP", "")
    check("SHARED_SKILL_GAP names common_opt_out and common_exclude",
          isinstance(gap_text, str) and "common_opt_out" in gap_text and "common_exclude" in gap_text,
          repr(gap_text))

    gap_fn = getattr(skills, "skill_trim_gaps", None)
    if callable(gap_fn):
        got = gap_fn({
            "common_skills": ["common-a", "common-b"],
            "common_opt_out": {
                "p1.claude.json": ["common-a", "SOME_ENV_VAR"],
                "p2.claude.json": ["SOME_ENV_VAR"],
            },
            "common_exclude": ["p3.claude.json"],
        })
        check("skill_trim_gaps surfaces common_opt_out (skills only) and common_exclude",
              got == {"common_opt_out": {"p1.claude.json": ["common-a"]}, "common_exclude": ["p3.claude.json"]},
              repr(got))
    else:
        check("skills.skill_trim_gaps exists", False, "missing plasma.skills.skill_trim_gaps")

    # A2. Pure project_extra_skills computation
    extra_fn = getattr(skills, "project_extra_skills", None)
    toy_plasma_skills = os.path.join(TOP, "pure-plasma-skills")
    for n in ALL_SKILLS:
        make_skill(toy_plasma_skills, n)
    toy_proj = os.path.join(TOP, "pure-proj")
    make_skill(os.path.join(toy_proj, ".claude", "skills"), "own-s")
    make_skill(os.path.join(toy_proj, ".claude", "skills"), "extra-c")  # own skill collides with plasma skill
    sk = {"common_skills": ["common-a"]}
    if callable(extra_fn):
        check("project_extra_skills: trimmed project gets only non-common plasma skills (own wins)",
              extra_fn({"project_path": toy_proj, "skills_keep": ["common-a", "extra-b", "extra-c", "missing-s"]},
                       sk, toy_plasma_skills) == ["extra-b"],
              extra_fn({"project_path": toy_proj, "skills_keep": ["common-a", "extra-b", "extra-c", "missing-s"]},
                       sk, toy_plasma_skills))
        check("project_extra_skills: wildcard '*' gets all non-common non-own plasma skills",
              extra_fn({"project_path": toy_proj, "skills_keep": ["*"]}, sk, toy_plasma_skills) == ["extra-b", "other-d"],
              extra_fn({"project_path": toy_proj, "skills_keep": ["*"]}, sk, toy_plasma_skills))
        check("project_extra_skills: untrimmed (no skills_keep) gets no extras",
              extra_fn({"project_path": toy_proj}, sk, toy_plasma_skills) == [],
              extra_fn({"project_path": toy_proj}, sk, toy_plasma_skills))
    else:
        check("skills.project_extra_skills exists", False, "missing plasma.skills.project_extra_skills")

    # A3. relink_skills.py dry-run counts ONLY common_skills for Codex (4 Claude + 1 Codex = 5, not 8)
    _, root, home, ch, tmp = build_relink_world("dry-relink", codex=True, common=("common-a",))
    rc, out = run_relink(root, home, ch, tmp)
    check("relink_skills dry-run: 4 Claude + 1 Codex common = 5 would be linked (not 8)",
          rc == 0 and counts(out) == (5, 0) and not os.path.exists(ch),
          "rc=%d counts=%r codex_created=%s out=%r" % (rc, counts(out), os.path.exists(ch), out))

    # A4. mirror_for_codex dry-run (own + extras, extras-only, and unowned real dir/file named)
    saved_root, saved_stack, saved_settings = lib.ROOT, lib.STACK, lib.SETTINGS
    try:
        inproc_plasma = os.path.join(TOP, "inproc-plasma")
        for n in ALL_SKILLS:
            make_skill(os.path.join(inproc_plasma, "skills"), n)
        cfg_file = os.path.join(inproc_plasma, "config", "plasma.json")
        write_json(cfg_file, {"integrations": {"codex": True}, "skill_keep": {"common_skills": ["common-a"]}})
        lib.ROOT = lib.STACK = inproc_plasma  # the toy stack is the folder holding config/ and skills/
        lib.SETTINGS = cfg_file
        lib.settings.cache_clear()

        dry_ctx = lib.Ctx(False, None, False)
        apply_ctx = lib.Ctx(True, None, False)

        # Own + extra
        p1 = os.path.join(TOP, "dry-own-extra")
        make_skill(os.path.join(p1, ".claude", "skills"), "own-s")
        sandbox.git(p1, "init", "-q")
        line = skills.mirror_for_codex(dry_ctx, {"project": "p1", "project_path": p1, "skills_keep": ["common-a", "extra-b"]})
        check("mirror_for_codex dry-run: counts own + extra (2 skill(s), +2) and writes nothing",
              "2 skill(s), +2" in line and "[dry-run]" in line and not os.path.exists(os.path.join(p1, ".agents")),
              repr(line))

        # Extras-only (no .claude/skills directory at all)
        p2 = os.path.join(TOP, "dry-extras-only")
        os.makedirs(p2)
        sandbox.git(p2, "init", "-q")
        line2 = skills.mirror_for_codex(dry_ctx, {"project": "p2", "project_path": p2, "skills_keep": ["common-a", "extra-b"]})
        check("mirror_for_codex dry-run: project with no .claude/skills still links extras (1 skill(s), +1)",
              "1 skill(s), +1" in line2 and "[dry-run]" in line2 and not os.path.exists(os.path.join(p2, ".agents")),
              repr(line2))

        # Unowned real dir and unowned regular file in .agents/skills/
        p3 = os.path.join(TOP, "dry-unowned")
        make_skill(os.path.join(p3, ".claude", "skills"), "own-s")
        sandbox.git(p3, "init", "-q")
        write(os.path.join(p3, ".gitignore"), ".agents/\n")
        write(os.path.join(p3, ".agents", "skills", "extra-b", "SENTINEL.txt"), "keep-dir\n")
        write(os.path.join(p3, ".agents", "skills", "own-s"), "keep-file\n")
        line3 = skills.mirror_for_codex(dry_ctx, {"project": "p3", "project_path": p3, "skills_keep": ["common-a", "extra-b"]})
        check("mirror_for_codex dry-run: names unowned real dir and regular file and does not count them as +created",
              "extra-b" in line3 and "own-s" in line3 and "+1" not in line3 and "+2" not in line3 and not line3.lstrip().startswith("!"),
              repr(line3))

        # A5. SymlinkError (Windows without Developer Mode) handled cleanly without traceback
        p4 = os.path.join(TOP, "devmode-err")
        make_skill(os.path.join(p4, ".claude", "skills"), "own-s")
        sandbox.git(p4, "init", "-q")
        write(os.path.join(p4, ".gitignore"), ".agents/\n")
        orig_symlink = sysutil.symlink

        def refuse_symlink(target, link):
            raise sysutil.SymlinkError(sysutil.DEV_MODE)

        sysutil.symlink = refuse_symlink
        try:
            err_line = skills.mirror_for_codex(apply_ctx, {"project": "p4", "project_path": p4, "skills_keep": ["common-a", "extra-b"]})
            check("mirror_for_codex on SymlinkError: returns '!' line naming Developer Mode without raising",
                  isinstance(err_line, str) and err_line.lstrip().startswith("!")
                  and "Developer Mode" in err_line and "Settings > System > For developers" in err_line,
                  repr(err_line))
        except Exception as e:
            check("mirror_for_codex on SymlinkError: did not crash", False, "%s: %s" % (type(e).__name__, e))
        finally:
            sysutil.symlink = orig_symlink
    finally:
        lib.ROOT, lib.STACK = saved_root, saved_stack
        lib.SETTINGS = saved_settings
        lib.settings.cache_clear()


# ==============================================================================
# Group B: real symlink tests (Linux, macOS, Windows with Developer Mode)
# ==============================================================================
def run_symlink_cases():
    if not sysutil.can_symlink():
        not_run.append("real-symlink cases (this system refuses symbolic links; Windows: turn on Developer Mode in Settings > System > For developers)")
        return

    # B1. $CODEX_HOME/skills holds ONLY common_skills; Claude holds ALL; stale non-common links pruned;
    #     unowned real dirs and foreign symlinks in $CODEX_HOME/skills stay untouched.
    base, root, home, ch, tmp = build_relink_world("sym-relink", codex=True, common=("common-a",))
    stack = sandbox.stack_of(home)
    codex_skills = os.path.join(ch, "skills")
    claude_skills = os.path.join(home, ".claude", "skills")
    os.makedirs(codex_skills, exist_ok=True)
    # Pre-seed stale plasma links to non-common skills, an unowned real dir, and a foreign symlink
    sandbox.link(os.path.join(stack, "skills", "extra-b"), os.path.join(codex_skills, "extra-b"))
    sandbox.link(os.path.join(stack, "skills", "other-d"), os.path.join(codex_skills, "other-d"))
    write(os.path.join(codex_skills, "user-dir", "SKILL.md"), "user owned\n")
    foreign_src = os.path.join(base, "elsewhere", "foreign-skill")
    make_skill(os.path.join(base, "elsewhere"), "foreign-skill")
    sandbox.link(foreign_src, os.path.join(codex_skills, "foreign-link"))

    rc_dry, out_dry = run_relink(root, home, ch, tmp)
    check("relink dry-run with stale non-common links: exit 0, counts (5, 2), leaves stale links until --apply",
          rc_dry == 0 and counts(out_dry) == (5, 2) and os.path.islink(os.path.join(codex_skills, "extra-b")),
          "rc=%d counts=%r out=%r" % (rc_dry, counts(out_dry), out_dry))

    rc, out = run_relink(root, home, ch, tmp, "--apply")
    codex_entries = sorted(os.listdir(codex_skills))
    claude_entries = sorted(os.listdir(claude_skills)) if os.path.isdir(claude_skills) else []
    check("relink --apply: exit 0 and counts match dry-run (5, 2)",
          rc == 0 and counts(out) == (5, 2), "rc=%d counts=%r out=%r" % (rc, counts(out), out))
    check("relink --apply: ~/.claude/skills still links ALL skills",
          claude_entries == sorted(ALL_SKILLS) and all(os.path.islink(os.path.join(claude_skills, n)) for n in ALL_SKILLS),
          repr(claude_entries))
    check("relink --apply: $CODEX_HOME/skills holds ONLY common-a (+ untouched user-dir & foreign-link), non-common absent",
          codex_entries == ["common-a", "foreign-link", "user-dir"]
          and os.path.islink(os.path.join(codex_skills, "common-a"))
          and sysutil.same(os.path.join(codex_skills, "common-a"), os.path.join(stack, "skills", "common-a"))
          and not os.path.lexists(os.path.join(codex_skills, "extra-b"))
          and not os.path.lexists(os.path.join(codex_skills, "other-d")),
          repr(codex_entries))
    check("relink --apply: unowned real dir and foreign symlink in $CODEX_HOME/skills stay intact",
          not os.path.islink(os.path.join(codex_skills, "user-dir"))
          and read(os.path.join(codex_skills, "user-dir", "SKILL.md")) == "user owned\n"
          and os.path.islink(os.path.join(codex_skills, "foreign-link"))
          and sysutil.same(os.path.join(codex_skills, "foreign-link"), foreign_src),
          repr(codex_entries))
    rc2, out2 = run_relink(root, home, ch, tmp, "--apply")
    check("relink --apply second run is idempotent (no output / 0 linked, 0 pruned)",
          rc2 == 0 and counts(out2) == (0, 0), "rc=%d out=%r" % (rc2, out2))

    # B1b. Codex switched off: plasma's links leave $CODEX_HOME/skills, a skill gone from skills/ included, and what is not plasma's stays.
    # Red before: "codex off, dry-run: one line names the links -- rc=0 lines=[]" and "codex off, --apply: plasma's links go, the rest stays --
    # ['common-a', 'foreign-link', 'gone-skill', 'user-dir']".
    cfg_path = os.path.join(stack, "config", "plasma.json")
    cfg = json.loads(read(cfg_path))
    cfg["integrations"]["codex"] = False
    write_json(cfg_path, cfg)
    sandbox.link(os.path.join(stack, "skills", "gone-skill"), os.path.join(codex_skills, "gone-skill"))
    rc, out = run_relink(root, home, ch, tmp)
    said = [l for l in out.splitlines() if "codex is off" in l]
    check("codex off, dry-run: one line names the links -- rc=%d lines=%r" % (rc, said),
          rc == 0 and len(said) == 1 and "would be removed" in said[0] and said[0].endswith(": common-a, gone-skill")
          and os.path.islink(os.path.join(codex_skills, "common-a")), out)
    rc, out = run_relink(root, home, ch, tmp, "--apply")
    check("codex off, --apply: plasma's links go, the rest stays -- %r" % sorted(os.listdir(codex_skills)),
          rc == 0 and sorted(os.listdir(codex_skills)) == ["foreign-link", "user-dir"] and sorted(os.listdir(claude_skills)) == sorted(ALL_SKILLS), out)
    rc, out = run_relink(root, home, ch, tmp, "--apply")
    check("codex off, a later run says nothing", rc == 0 and "codex is off" not in out, out)

    # B2. Full world sync: .agents/skills holds own skills AND skill_keep extras as real symlinks
    base, root, home, ch, app, extras_only, env = build_full_world("sym-full")
    stack = sandbox.stack_of(home)
    rc, out = run_plasma(root, env, "sync", "--all", "--apply")
    check("full world sync --all --apply exits 0", rc == 0, sandbox.tail(out, 8))
    rc_sk, out_sk = run_relink(root, home, ch, os.path.join(base, "tmp"), "--apply")
    check("full world relink --apply exits 0", rc_sk == 0, out_sk)

    app_agents = os.path.join(app, ".agents", "skills")
    eo_agents = os.path.join(extras_only, ".agents", "skills")
    check("app/.agents/skills holds own-s and extra-b as real symlinks (no common-a, no other-d)",
          os.path.isdir(app_agents) and sorted(os.listdir(app_agents)) == ["extra-b", "own-s"]
          and os.path.islink(os.path.join(app_agents, "own-s"))
          and os.path.islink(os.path.join(app_agents, "extra-b"))
          and sysutil.same(os.path.join(app_agents, "own-s"), os.path.join(app, ".claude", "skills", "own-s"))
          and sysutil.same(os.path.join(app_agents, "extra-b"), os.path.join(stack, "skills", "extra-b")),
          sorted(os.listdir(app_agents)) if os.path.isdir(app_agents) else "missing")
    check("extras-only/.agents/skills (no .claude/skills/) holds extra-b and extra-c as real symlinks",
          os.path.isdir(eo_agents) and sorted(os.listdir(eo_agents)) == ["extra-b", "extra-c"]
          and all(os.path.islink(os.path.join(eo_agents, n)) for n in ("extra-b", "extra-c"))
          and sysutil.same(os.path.join(eo_agents, "extra-b"), os.path.join(stack, "skills", "extra-b"))
          and sysutil.same(os.path.join(eo_agents, "extra-c"), os.path.join(stack, "skills", "extra-c")),
          sorted(os.listdir(eo_agents)) if os.path.isdir(eo_agents) else "missing")

    # B3. Unowned real directory and regular file in .agents/skills/ are NEVER replaced and ARE named
    #     Plant unowned real dir at app/.agents/skills/extra-c and regular file at app/.agents/skills/hand-file,
    #     and also test collision when extra-c is added to app's skills_keep!
    write(os.path.join(app_agents, "extra-c", "SENTINEL.txt"), "do-not-replace-dir\n")
    write(os.path.join(app_agents, "other-d"), "do-not-replace-file\n")
    app_cfg = os.path.join(stack, "config", "projects", "app.claude.json")
    doc = json.loads(read(app_cfg))
    doc["skills_keep"] = ["common-a", "extra-b", "extra-c", "other-d"]
    write_json(app_cfg, doc)
    rc, out = run_plasma(root, env, "sync", "app", "--apply")
    check("unowned real dir and regular file colliding with extras: exit 0, both named in output, neither replaced",
          rc == 0 and "extra-c" in out and "other-d" in out
          and not os.path.islink(os.path.join(app_agents, "extra-c"))
          and read(os.path.join(app_agents, "extra-c", "SENTINEL.txt")) == "do-not-replace-dir\n"
          and not os.path.islink(os.path.join(app_agents, "other-d"))
          and read(os.path.join(app_agents, "other-d")) == "do-not-replace-file\n",
          sandbox.tail(out, 10))
    # Restore app skills_keep and leave unowned dir/file as hand-dir/hand-file for uninstall check below
    doc["skills_keep"] = ["common-a", "extra-b"]
    write_json(app_cfg, doc)

    # B4. Removing an extra from skills_keep removes its stale symlink on next sync (even when last one!)
    eo_foreign_src = os.path.join(base, "elsewhere", "eo-foreign")
    make_skill(os.path.join(base, "elsewhere"), "eo-foreign")
    os.makedirs(eo_agents, exist_ok=True)
    sandbox.link(eo_foreign_src, os.path.join(eo_agents, "eo-foreign"))
    write(os.path.join(eo_agents, "eo-real-dir", "NOTE.txt"), "mine\n")

    eo_cfg = os.path.join(stack, "config", "projects", "extras-only.claude.json")
    eo_doc = json.loads(read(eo_cfg))
    eo_doc["skills_keep"] = ["common-a", "extra-c"]  # drop extra-b
    write_json(eo_cfg, eo_doc)
    rc_dry, out_dry = run_plasma(root, env, "sync", "extras-only")
    check("removing extra-b dry-run: reports -1 and leaves link until --apply",
          rc_dry == 0 and "-1" in out_dry and os.path.islink(os.path.join(eo_agents, "extra-b")),
          sandbox.tail(out_dry, 6))
    rc, out = run_plasma(root, env, "sync", "extras-only", "--apply")
    check("removing extra-b apply: extra-b gone, extra-c + foreign + real dir stay",
          rc == 0 and not os.path.lexists(os.path.join(eo_agents, "extra-b"))
          and os.path.islink(os.path.join(eo_agents, "extra-c"))
          and os.path.islink(os.path.join(eo_agents, "eo-foreign"))
          and read(os.path.join(eo_agents, "eo-real-dir", "NOTE.txt")) == "mine\n",
          sandbox.tail(out, 6))

    # Drop the LAST remaining extra (extra-c) on a project with NO .claude/skills/
    eo_doc["skills_keep"] = ["common-a"]
    write_json(eo_cfg, eo_doc)
    rc, out = run_plasma(root, env, "sync", "extras-only", "--apply")
    check("removing the LAST extra on an extras-only project: stale link pruned, foreign & real dir stay",
          rc == 0 and not os.path.lexists(os.path.join(eo_agents, "extra-c"))
          and os.path.islink(os.path.join(eo_agents, "eo-foreign"))
          and read(os.path.join(eo_agents, "eo-real-dir", "NOTE.txt")) == "mine\n",
          sandbox.tail(out, 6))

    # B5. plasma uninstall removes BOTH own-skill links AND extras' links, leaving unowned dirs/files & foreign links
    app_foreign_src = os.path.join(base, "elsewhere", "app-foreign")
    make_skill(os.path.join(base, "elsewhere"), "app-foreign")
    os.makedirs(app_agents, exist_ok=True)
    sandbox.link(app_foreign_src, os.path.join(app_agents, "app-foreign"))
    # Control before uninstall: own-s and extra-b are both present as symlinks
    check("control before uninstall: app/.agents/skills has own-s and extra-b symlinks",
          os.path.islink(os.path.join(app_agents, "own-s")) and os.path.islink(os.path.join(app_agents, "extra-b")),
          sorted(os.listdir(app_agents)))
    # Also ensure an extra-link into plasma's skills/ exists before uninstall so uninstall itself is tested even on base
    if not os.path.lexists(os.path.join(app_agents, "extra-b")):
        sandbox.link(os.path.join(stack, "skills", "extra-b"), os.path.join(app_agents, "extra-b"))

    rc_dry, out_dry = run_plasma(root, env, "uninstall")
    check("uninstall dry-run: exits 0 and leaves both own-s and extra-b intact",
          rc_dry == 0 and os.path.islink(os.path.join(app_agents, "own-s")) and os.path.islink(os.path.join(app_agents, "extra-b")),
          sandbox.tail(out_dry, 8))

    rc, out = run_plasma(root, env, "uninstall", "--apply")
    check("uninstall --apply: exits 0", rc == 0, sandbox.tail(out, 8))
    check("uninstall --apply: removes BOTH own-s AND extra-b from app/.agents/skills (and $CODEX_HOME/skills/common-a)",
          not os.path.lexists(os.path.join(app_agents, "own-s"))
          and not os.path.lexists(os.path.join(app_agents, "extra-b"))
          and not os.path.lexists(os.path.join(ch, "skills", "common-a"))
          and not os.path.lexists(os.path.join(home, ".claude", "skills", "common-a")),
          "app_agents=%r codex=%r" % (sorted(os.listdir(app_agents)),
                                      sorted(os.listdir(os.path.join(ch, "skills"))) if os.path.isdir(os.path.join(ch, "skills")) else []))
    check("uninstall --apply: leaves unowned real dir, regular file, foreign symlink, and plasma skill targets intact",
          not os.path.islink(os.path.join(app_agents, "extra-c"))
          and read(os.path.join(app_agents, "extra-c", "SENTINEL.txt")) == "do-not-replace-dir\n"
          and not os.path.islink(os.path.join(app_agents, "other-d"))
          and read(os.path.join(app_agents, "other-d")) == "do-not-replace-file\n"
          and os.path.islink(os.path.join(app_agents, "app-foreign"))
          and sysutil.same(os.path.join(app_agents, "app-foreign"), app_foreign_src)
          and os.path.isfile(os.path.join(stack, "skills", "extra-b", "SKILL.md")),
          sorted(os.listdir(app_agents)))

    # B6. Scoped `plasma uninstall --integration codex --apply` removes own + extra links + $CODEX_HOME/skills,
    #     leaving ~/.claude/skills/ intact!
    base2, root2, home2, ch2, app2, _, env2 = build_full_world("sym-uninstall-codex")
    stack2 = sandbox.stack_of(home2)
    run_plasma(root2, env2, "sync", "--all", "--apply")
    run_relink(root2, home2, ch2, os.path.join(base2, "tmp"), "--apply")
    cfg2_path = os.path.join(stack2, "config", "plasma.json")
    cfg2 = json.loads(read(cfg2_path))
    cfg2["integrations"]["codex"] = False
    write_json(cfg2_path, cfg2)
    app2_agents = os.path.join(app2, ".agents", "skills")
    os.makedirs(app2_agents, exist_ok=True)
    if not os.path.lexists(os.path.join(app2_agents, "extra-b")):
        sandbox.link(os.path.join(stack2, "skills", "extra-b"), os.path.join(app2_agents, "extra-b"))
    rc, out = run_plasma(root2, env2, "uninstall", "--integration", "codex", "--apply")
    check("uninstall --integration codex --apply: removes own-s, extra-b, and $CODEX_HOME/skills/common-a; keeps ~/.claude/skills",
          rc == 0
          and not os.path.lexists(os.path.join(app2_agents, "own-s"))
          and not os.path.lexists(os.path.join(app2_agents, "extra-b"))
          and not os.path.lexists(os.path.join(ch2, "skills", "common-a"))
          and os.path.islink(os.path.join(home2, ".claude", "skills", "common-a"))
          and os.path.islink(os.path.join(home2, ".claude", "skills", "extra-b")),
          sandbox.tail(out, 10))

    # B7 (B3 security): symlink escape on .agents and .agents/skills is refused by both mirror_for_codex and codex.uninstall
    from plasma import adapters
    codex = adapters.get("codex")
    saved_root, saved_stack, saved_settings = lib.ROOT, lib.STACK, lib.SETTINGS
    try:
        esc_plasma = os.path.join(TOP, "esc-plasma")
        for n in ALL_SKILLS:
            make_skill(os.path.join(esc_plasma, "skills"), n)
        esc_cfg = os.path.join(esc_plasma, "config", "plasma.json")
        write_json(esc_cfg, {"integrations": {"codex": True}, "skill_keep": {"common_skills": ["common-a"]}})
        lib.ROOT = lib.STACK = esc_plasma
        lib.SETTINGS = esc_cfg
        lib.settings.cache_clear()
        from plasma import uninstall

        for case_label, link_parent in ((".agents symlink escape", True), (".agents/skills symlink escape", False)):
            outside = os.path.join(TOP, "outside-" + ("parent" if link_parent else "skills"))
            outside_skills = os.path.join(outside, "skills") if link_parent else outside
            os.makedirs(outside_skills, exist_ok=True)
            # Plant a link inside outside_skills that looks like a plasma-owned link: uninstall MUST NOT delete it!
            sentinel_link = os.path.join(outside_skills, "own-s")
            sandbox.link(os.path.join("..", "..", ".claude", "skills", "own-s"), sentinel_link)

            proj_esc = os.path.join(TOP, "proj-esc-" + ("parent" if link_parent else "skills"))
            make_skill(os.path.join(proj_esc, ".claude", "skills"), "own-s")
            sandbox.git(proj_esc, "init", "-q")
            write(os.path.join(proj_esc, ".gitignore"), ".agents/\n")
            if link_parent:
                sandbox.link(outside, os.path.join(proj_esc, ".agents"))
            else:
                os.makedirs(os.path.join(proj_esc, ".agents"), exist_ok=True)
                sandbox.link(outside, os.path.join(proj_esc, ".agents", "skills"))

            prof_esc = {"project": "proj-esc", "project_path": proj_esc, "skills_keep": ["common-a", "extra-b"]}
            m_line = skills.mirror_for_codex(lib.Ctx(True, None, False), prof_esc)
            check("B3 %s: mirror_for_codex refuses with '!' and writes no link outside project" % case_label,
                  isinstance(m_line, str) and m_line.lstrip().startswith("!")
                  and not os.path.lexists(os.path.join(outside_skills, "extra-b")),
                  (m_line, os.listdir(outside_skills)))

            fake_scope = type("Scope", (), {
                "has": lambda self, *what: "codex" in what or "whole" in what,
                "ppaths": [proj_esc],
            })()
            run = uninstall.Run(apply=True)
            removed = codex.uninstall(run, fake_scope)
            run.commit()
            check("B3 %s: codex.uninstall refuses and leaves outside sentinel link intact" % case_label,
                  removed == 0 and os.path.islink(sentinel_link),
                  (removed, os.path.islink(sentinel_link)))
    finally:
        lib.ROOT, lib.STACK = saved_root, saved_stack
        lib.SETTINGS = saved_settings
        lib.settings.cache_clear()


def main():
    run_pure_and_dryrun()
    run_symlink_cases()
    for msg in failures:
        print("FAIL", msg)
    for why in not_run:
        print("NOT RUN, NOT ARMED:", why)
    print("test_codex_trim: %d checks, %d failures" % (n_checks[0], len(failures)))
    sandbox.cleanup(bool(failures))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
