#!/usr/bin/env python3
"""relink_skills.py when a link cannot be made, repointed or pruned: each failure is named, the
other links and the other mirror still get done, the run exits 1, and a real directory in the
mirror is never deleted.

A copy of the script and forge/lib.py runs from a temp dir laid out like forge (forge/, home/
side by side, no projects), with a temp HOME whose ~/.claude/skills is read-only and holds one
skill to link, one stale link to repoint, one dangling link to prune, one real directory and
one correct link; ~/.codex/skills is writable and empty. It runs in an empty network namespace
as this uid, not as the namespace's root (`unshare -rn`), which would ignore the 0555.

Seen failing on 4a0f180: "read-only mirror: exit 1, Traceback True, codex links [],
named ['beta']: ... | PermissionError: [Errno 13] Permission denied: '<home>/.claude/skills/beta'"
-- the first failure (the repoint's unlink) ended the run, and ~/.codex/skills was never reached.
The writable control passed on the same commit. A BLOCKED real dir still exits 0: that is a
skill authored in the wrong place, reported every run, not a failed run.

With CODEX_HOME set, the Codex mirror goes to $CODEX_HOME/skills, where Codex reads skills and
the generator writes $CODEX_HOME/hooks.json. Seen failing on 32f2e47: "CODEX_HOME=
<tmp>/ch: exit 0, $CODEX_HOME/skills links None, ~/.codex created True" -- the path was hardcoded.

A dry-run (no flag) prints the counts the apply then makes, on the same world. A dangling link named after
a current skill is one repoint: the dry-run, which never repoints it, also counted it as pruned.
Seen failing on b6222aa: "dry-run vs apply, dangling link named alpha: dry (8, 2),
apply (8, 1)". On a fresh HOME, with neither mirror there, the dry-run skipped each missing mirror
before counting and printed nothing while the apply made every link; it must count them and create
no directory. Seen failing on f62e1b6: "dry-run vs apply, fresh HOME: dry (0, 0), apply
(8, 0)". A mirror path that is a regular file fails the apply's makedirs; the dry-run names the same
failure rather than counting links it could never make ("dry exit 0, (0, 0), apply exit 1, (4, 0)"
on f62e1b6, the dry-run silent).

A skill named gsd-* is linked like any other, whatever integrations.gsd says: skills/ holds gsd-a, gsd-b (both mirrors
already link them) and gsd-toy (linked in neither), plus the four plain skills, with the integration off and on. Red
against the script before this change, which excluded every gsd-* of skills/ with the integration off and pruned
their links: "gsd off: gsd-toy not linked, want linked (.claude)" (the same for .codex), "gsd off: dry (8, 4), apply
(8, 4), want both (10, 0); the dry-run left the links [['gsd-a', 'gsd-b'], ['gsd-a', 'gsd-b']]" (the dry-run counted
the 4 prunes and the 8 links of the plain skills only) and "gsd off: gsd-* links = [[], []], want both mirrors
[gsd-a, gsd-b, gsd-toy]" and "gsd off: the claude mirror links ['alpha', 'beta', 'delta', 'gamma']". The gsd on world passes on both; it is the control that the world itself is sound."""
import os
import json
import re
import shutil
import stat
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))), "tests"))
import sandbox  # noqa: E402
from sandbox import tail  # noqa: E402

sandbox.need_symlinks()  # every case is about links
WINDOWS = os.name == "nt"
NOT_RUN = []  # cases this system cannot arm, printed with why; they leave the exit code alone

SKILLS = ("alpha", "beta", "gamma", "delta")
# relink reads integrations.codex, and the cases need it on. The fixture's forge.json has it on, and is in
# every checkout; this machine's config/forge.json is not, and would turn the codex cases off with the
# integration. Red before, on a copy_engine copy in a toy HOME (M1): "FileNotFoundError: .../config/forge.json"
# from make_root's copy of this checkout's file.
FIXTURE_JSON = os.path.join(sandbox.FORGE, "tests", "fixtures", "config", "forge.json")
# Linux: every run in an empty network namespace as this uid. Elsewhere there is none: the runs are plain processes.
NS = ("unshare", "-n", "--map-user=%d" % os.getuid(), "--map-group=%d" % os.getgid()) if sys.platform == "linux" else ()


def _write_forge_json(root, common=SKILLS):
    """Copy FIXTURE_JSON into root/config/forge.json with `common` in skill_keep.common_skills so
    the Codex mirror (trimmed to common_skills) exercises the test's skills alongside Claude."""
    with open(FIXTURE_JSON, encoding="utf-8") as fh:
        doc = json.load(fh)
    doc.setdefault("skill_keep", {})["common_skills"] = list(common)
    with open(os.path.join(root, "config", "forge.json"), "w", encoding="utf-8", newline="\n") as fh:
        json.dump(doc, fh)


def skill_dir(path):
    """A skill folder: a folder without a SKILL.md is a group (forge/skills.py leaves), so the toy skills carry one."""
    os.makedirs(path)
    with open(os.path.join(path, "SKILL.md"), "w") as f:
        f.write("---\nname: %s\n---\n" % os.path.basename(path))


def bare_root():
    """forge/ with the four skills and an empty toy HOME: no ~/.claude, no ~/.codex."""
    tmp = sandbox.mkdtemp("relink-test-")
    root, stack = os.path.join(tmp, "forge"), os.path.join(tmp, "home", "forge")  # the checkout; the toy ~/forge (config/, skills/)
    os.makedirs(os.path.join(stack, "config", "projects"))
    sandbox.mini_root(root, os.path.join("scripts", "sync", "relink_skills.py"), stack=stack)
    _write_forge_json(stack)  # relink reads integrations.codex and skill_keep.common_skills
    for n in SKILLS:
        skill_dir(os.path.join(stack, "skills", n))
    os.makedirs(os.path.join(tmp, "home"), exist_ok=True)
    return tmp


def make_root(read_only, codex=True):
    tmp = sandbox.mkdtemp("relink-test-")
    root, stack = os.path.join(tmp, "forge"), os.path.join(tmp, "home", "forge")  # the checkout; the toy ~/forge (config/, skills/)
    os.makedirs(os.path.join(stack, "config", "projects"))
    sandbox.mini_root(root, os.path.join("scripts", "sync", "relink_skills.py"), stack=stack)
    _write_forge_json(stack)  # relink reads integrations.codex and skill_keep.common_skills
    for n in SKILLS:
        os.makedirs(os.path.join(stack, "skills", n))
        with open(os.path.join(stack, "skills", n, "SKILL.md"), "w") as f:
            f.write("---\nname: %s\n---\n" % n)
    os.makedirs(os.path.join(tmp, "elsewhere", "beta"))
    mirror = os.path.join(tmp, "home", ".claude", "skills")
    os.makedirs(mirror)
    if codex:
        os.makedirs(os.path.join(tmp, "home", ".codex", "skills"))
    sandbox.link(os.path.join(tmp, "elsewhere", "beta"), os.path.join(mirror, "beta"))  # stale: repoint
    sandbox.link(os.path.join(tmp, "nonexistent"), os.path.join(mirror, "gone"))  # dangling: prune
    os.makedirs(os.path.join(mirror, "gamma"))  # a real dir: blocked, never deleted
    with open(os.path.join(mirror, "gamma", "SKILL.md"), "w") as f:
        f.write("authored in the wrong place\n")
    sandbox.link(os.path.join(stack, "skills", "delta"), os.path.join(mirror, "delta"))  # already right
    if read_only:
        os.chmod(mirror, 0o555)
    return tmp


RULE = []  # runs that broke the exit rule, reported as failures by main()


def run(tmp, *args, **extra):
    """relink_skills.py on the toy world. Every run is held to forge/sync.py agent_config's exit
    rule, which this step keeps too: a line whose first non-space character is '!' means exit 1,
    and no other line does (forge/cli.py's CHANGED shows the FAILED summary by its '!' alone).
    Red on 2d539e7^'s relink_skills.py, before the summary's "! " prefix: "exit rule:
    exit 1, no '!' line: relink_skills: 4 skills | 4 linked, 0 pruned | BLOCKED(real dir in
    mirror): <t>/home/.claude/skills/gamma | FAILED: <t>/home/.claude/skills/beta (Permission
    denied), ..." for the read-only mirror, and "exit rule: exit 1, no '!' line: relink_skills: 4
    skills | 4 would be linked, 0 would be pruned | FAILED: <t>/home/.codex/skills (File exists)"
    with its apply for a mirror that is a file."""
    env = sandbox.bare_env(os.path.join(tmp, "home"), tmp, **extra)
    r = subprocess.run(list(NS) + [sys.executable, os.path.join(tmp, "forge", "scripts", "sync", "relink_skills.py")]
                       + list(args), cwd=tmp, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       timeout=60)
    bang = re.search(r"(?m)^\s*!", r.stdout)
    if bool(bang) != (r.returncode != 0):
        RULE.append("exit rule: exit %d, %s: %s" % (r.returncode, "a '!' line" if bang else "no '!' line",
                                                     tail(r.stdout.replace(tmp, "<t>"), 1)))
    return r.returncode, r.stdout


def counts(out):
    """(linked, pruned) from the summary line; no line is (0, 0), what a run with nothing to do prints."""
    m = re.search(r"(\d+) (?:would be )?linked, (\d+) (?:would be )?pruned", out)
    return (int(m.group(1)), int(m.group(2))) if m else (0, 0)


def parity(label, tmp, failures):
    """The dry-run's counts, then the apply's, on the same world: they must match."""
    rc_dry, dry = run(tmp)
    rc, out = run(tmp, "--apply")
    if rc_dry or rc or counts(dry) != counts(out):
        failures.append("dry-run vs apply, %s: dry %s, apply %s: %s | %s"
                        % (label, counts(dry), counts(out), tail(dry, 1), tail(out, 1)))
    return out


def links(tmp, mirror):
    """The skills correctly linked in <mirror>/skills. `mirror` is relative to the toy HOME, or
    absolute ($CODEX_HOME), which os.path.join lets replace the HOME prefix."""
    d = os.path.join(tmp, "home", mirror, "skills")
    src = os.path.join(tmp, "home", "forge", "skills")
    return sorted(n for n in os.listdir(d) if os.path.islink(os.path.join(d, n))
                  and os.path.realpath(os.path.join(d, n)) == os.path.join(src, n))


def gamma_intact(tmp):
    p = os.path.join(tmp, "home", ".claude", "skills", "gamma")
    return (not os.path.islink(p) and os.path.isfile(os.path.join(p, "SKILL.md")))


def main():
    ok, detail = sandbox.unshare_ok(NS) if NS else (True, "")
    if not ok:
        print("FAIL no empty network namespace (unshare -n --map-user): %s" % detail)
        sys.exit(1)
    failures, tmps = [], []

    if WINDOWS:
        NOT_RUN.append("read-only mirror: a Windows directory's read-only attribute does not stop links being made in it")
    else:
        tmp = make_root(read_only=True)
        tmps.append(tmp)
        rc, out = run(tmp, "--apply")
        mirror = os.path.join(tmp, "home", ".claude", "skills")
        named = [n for n in ("alpha", "beta", "gone") if os.path.join(mirror, n) in out.split("FAILED", 1)[-1]]
        codex = links(tmp, ".codex")
        if rc != 1 or "Traceback" in out or codex != sorted(SKILLS) or named != ["alpha", "beta", "gone"]:
            failures.append("read-only mirror: exit %d, Traceback %s, codex links %s, named %s: %s" % (
                rc, "Traceback" in out, codex, named, tail(out, 2)))
        if not gamma_intact(tmp):
            failures.append("read-only mirror: the real dir gamma was removed or replaced")

    # Control: the same layout, writable, is fully repaired and exits 0 -- the gamma block
    # alone is reported, not failed.
    tmp = make_root(read_only=False)
    tmps.append(tmp)
    rc, out = run(tmp, "--apply")
    got = links(tmp, ".claude")
    gone = os.path.lexists(os.path.join(tmp, "home", ".claude", "skills", "gone"))
    if rc or got != ["alpha", "beta", "delta"] or gone or "BLOCKED" not in out or not gamma_intact(tmp):
        failures.append("control: writable mirror: exit %d, links %s, dangling kept %s, gamma intact %s: %s"
                        % (rc, got, gone, gamma_intact(tmp), tail(out, 2)))

    # $CODEX_HOME relocates ~/.codex (Codex's own convention, lib.CODEX_HOME): the second mirror
    # goes there, and no ~/.codex is made.
    tmp = make_root(read_only=False, codex=False)
    tmps.append(tmp)
    ch = os.path.join(tmp, "ch")
    rc, out = run(tmp, "--apply", CODEX_HOME=ch)
    got = links(tmp, ch) if os.path.isdir(os.path.join(ch, "skills")) else None
    home_codex = os.path.lexists(os.path.join(tmp, "home", ".codex"))
    if rc or got != sorted(SKILLS) or home_codex:
        failures.append("CODEX_HOME=<tmp>/ch: exit %d, $CODEX_HOME/skills links %s, ~/.codex created %s: %s"
                        % (rc, got, home_codex, tail(out, 2)))

    # A dangling link whose name is a current skill, beside a dangling one that is not: the apply
    # repoints alpha and prunes gone, 4 + 4 linked and 1 pruned.
    tmp = bare_root()
    tmps.append(tmp)
    mirror = os.path.join(tmp, "home", ".claude", "skills")
    os.makedirs(mirror)
    os.makedirs(os.path.join(tmp, "home", ".codex", "skills"))
    sandbox.link(os.path.join(tmp, "nonexistent-alpha"), os.path.join(mirror, "alpha"))
    sandbox.link(os.path.join(tmp, "nonexistent"), os.path.join(mirror, "gone"))
    parity("dangling link named alpha", tmp, failures)
    if links(tmp, ".claude") != sorted(SKILLS) or os.path.lexists(os.path.join(mirror, "gone")):
        failures.append("dangling link named alpha: after the apply links %s, gone kept %s"
                        % (links(tmp, ".claude"), os.path.lexists(os.path.join(mirror, "gone"))))

    # A fresh HOME: the dry-run counts every link the apply makes, 4 per mirror, and creates nothing.
    tmp = bare_root()
    tmps.append(tmp)
    rc_dry, dry = run(tmp)
    made = [m for m in (".claude", ".codex") if os.path.lexists(os.path.join(tmp, "home", m))]
    rc, out = run(tmp, "--apply")
    if rc_dry or rc or counts(dry) != counts(out) or counts(out) != (8, 0) or made:
        failures.append("dry-run vs apply, fresh HOME: dry %s, apply %s, the dry-run created %s: %s | %s"
                        % (counts(dry), counts(out), made, tail(dry, 1), tail(out, 1)))

    # ~/.codex/skills is a regular file: the apply cannot make that mirror and says so, exit 1, and
    # the dry-run says the same instead of counting links under a file.
    tmp = bare_root()
    tmps.append(tmp)
    blocker = os.path.join(tmp, "home", ".codex", "skills")
    os.makedirs(os.path.dirname(blocker))
    with open(blocker, "w") as f:
        f.write("not a directory\n")
    rc_dry, dry = run(tmp)
    rc, out = run(tmp, "--apply")
    named = [blocker in o.split("FAILED", 1)[-1] and "FAILED" in o for o in (dry, out)]
    if (rc_dry, counts(dry), named[0]) != (rc, counts(out), named[1]) or rc != 1 or not named[1]:
        failures.append("dry-run vs apply, a mirror that is a file: dry exit %d, %s, named %s, apply exit %d, %s, "
                        "named %s: %s | %s" % (rc_dry, counts(dry), named[0], rc, counts(out), named[1],
                                               tail(dry, 1), tail(out, 1)))

    # A gsd-* skill is linked like any other, with integrations.gsd off or on. skills/ holds gsd-a, gsd-b (both mirrors
    # already link them), gsd-toy (linked in neither) and the four plain skills: 5 + 5 links to make, 0 to prune.
    def gsd_world(gsd_on):
        t = bare_root()
        tmps.append(t)
        skill_dir(os.path.join(t, "home", "forge", "skills", "gsd-toy"))
        for n in ("gsd-a", "gsd-b"):
            skill_dir(os.path.join(t, "home", "forge", "skills", n))
            for m in (".claude", ".codex"):
                d = os.path.join(t, "home", m, "skills")
                os.makedirs(d, exist_ok=True)
                sandbox.link(os.path.join(t, "home", "forge", "skills", n), os.path.join(d, n))
        cfg = os.path.join(t, "home", "forge", "config", "forge.json")
        with open(cfg) as f:
            doc = json.load(f)
        doc["integrations"]["gsd"] = gsd_on
        doc["skill_keep"]["common_skills"] = list(SKILLS) + ["gsd-a", "gsd-b", "gsd-toy"]
        with open(cfg, "w") as f:
            json.dump(doc, f)
        return t

    def gsd_links(t):
        return [[n for n in links(t, m) if n.startswith("gsd-")] for m in (".claude", ".codex")]

    want_gsd = [["gsd-a", "gsd-b", "gsd-toy"]] * 2
    for label, on in (("gsd off", False), ("gsd on (control)", True)):
        tmp = gsd_world(on)
        rc_dry, dry = run(tmp)
        left_dry = gsd_links(tmp)
        rc, out = run(tmp, "--apply")
        if (rc_dry, rc) != (0, 0) or counts(dry) != counts(out) or counts(out) != (10, 0) or left_dry != [["gsd-a", "gsd-b"]] * 2:
            failures.append("%s: dry %s, apply %s, want both (10, 0); the dry-run left the links %s: %s | %s"
                            % (label, counts(dry), counts(out), left_dry, tail(dry, 1), tail(out, 1)))
        for m, got in zip((".claude", ".codex"), gsd_links(tmp)):
            if "gsd-toy" not in got:
                failures.append("%s: gsd-toy not linked, want linked (%s)" % (label, m))
        if gsd_links(tmp) != want_gsd:
            failures.append("%s: gsd-* links = %s, want both mirrors [gsd-a, gsd-b, gsd-toy]" % (label, gsd_links(tmp)))
        if links(tmp, ".claude") != sorted(SKILLS + ("gsd-a", "gsd-b", "gsd-toy")):
            failures.append("%s: the claude mirror links %s" % (label, links(tmp, ".claude")))

    # No flag is a dry-run, like every generator; --apply writes. The script used to apply unless --dry-run was
    # given, which is why `forge skills` had to pass a flag only for its dry-run. Seen failing on master (2bbcdb2):
    #   FAIL no flag is a dry-run: exit 0, created ['.claude', '.codex'], summary (8, 0), want nothing made and 8 would be linked: relink_skills: 4 skills | 8 linked, 0 pruned
    tmp = bare_root()
    tmps.append(tmp)
    rc, out = run(tmp)
    made = [m for m in (".claude", ".codex") if os.path.lexists(os.path.join(tmp, "home", m))]
    if rc or made or counts(out) != (8, 0) or "would be linked" not in out:
        failures.append("no flag is a dry-run: exit %d, created %s, summary %s, want nothing made and 8 would be linked: %s"
                        % (rc, made, counts(out), tail(out, 1)))
    rc, out = run(tmp, "--apply")
    if rc or links(tmp, ".claude") != sorted(SKILLS) or links(tmp, ".codex") != sorted(SKILLS) or "would be" in out:
        failures.append("--apply links both mirrors: exit %d, links %s / %s: %s"
                        % (rc, links(tmp, ".claude"), links(tmp, ".codex"), tail(out, 1)))

    # relink_skip is no longer read: none of the six names it held exists in skills/, and a key nothing reads is a lie in
    # the file. A skill named there is linked like any other; so is one with a plugin's name (test-driven-development).
    # Seen failing on master (2bbcdb2):
    #   FAIL relink_skip is not read (.claude): links ['alpha', 'beta', 'delta', 'gamma', 'test-driven-development'], want ['alpha', 'beta', 'delta', 'gamma', 'skipped-skill', 'test-driven-development']
    #   (the same for .codex)
    tmp = bare_root()
    tmps.append(tmp)
    for n in ("skipped-skill", "test-driven-development"):
        skill_dir(os.path.join(tmp, "home", "forge", "skills", n))
    cfg = os.path.join(tmp, "home", "forge", "config", "forge.json")
    with open(cfg) as f:
        doc = json.load(f)
    doc["relink_skip"] = ["skipped-skill"]
    doc["skill_keep"]["common_skills"] = list(SKILLS) + ["skipped-skill", "test-driven-development"]
    with open(cfg, "w") as f:
        json.dump(doc, f)
    run(tmp, "--apply")
    want_all = sorted(SKILLS + ("skipped-skill", "test-driven-development"))
    for m in (".claude", ".codex"):
        if links(tmp, m) != want_all:
            failures.append("relink_skip is not read (%s): links %s, want %s" % (m, links(tmp, m), want_all))

    # The native-memory unlink is gone: a `memory` link under ~/.claude/projects/<forge key> that points at <root>/memories
    # is left alone by an apply (it ran there every apply, for a layout that no longer exists). Seen failing on master (2bbcdb2):
    #   FAIL a memory link into <root>/memories survives the apply: link kept False, output 'relink_skills: native memory unlinked (disabled — see CLAUDE.md) | relink_skills: 4 skills | 8 linked, 0 pruned'
    tmp = bare_root()
    tmps.append(tmp)
    root = os.path.join(tmp, "forge")
    os.makedirs(os.path.join(root, "memories"))
    mem = os.path.join(tmp, "home", ".claude", "projects", re.sub(r"[\\/:]", "-", root), "memory")  # Claude Code's key of the folder
    os.makedirs(os.path.dirname(mem))
    sandbox.link(os.path.join(root, "memories"), mem)
    rc, out = run(tmp, "--apply")
    if rc or not os.path.islink(mem) or "memory" in out:
        failures.append("a memory link into <root>/memories survives the apply: link kept %s, output %r"
                        % (os.path.islink(mem), tail(out, 2).replace("--", "-- ")))

    # Grouped skills (skills/<group>/<skill>/SKILL.md): the doctor's portable config row looks at them and says how many, and
    # verify_skill_refs.py does not report `@group` as a dangling skill while it still reports a group no folder answers to. Seen failing on
    # 647ffee: "portable config row: want 2 skill(s) read in skills/web/, got detail 'read 2 file(s), no absolute home path in a value'"
    # and "verify_skill_refs: @web reported dangling: '  ! app  2 dangling: @web, @nope' want only @nope".
    tmp = bare_root()
    tmps.append(tmp)
    root, stack = os.path.join(tmp, "forge"), os.path.join(tmp, "home", "forge")
    for n in SKILLS:
        shutil.rmtree(os.path.join(stack, "skills", n))
    _write_forge_json(stack, common=())  # the common layer is computed at load: no name here is a skill this world lacks
    for g, n in (("web", "defuddle"), ("web", "research")):
        skill_dir(os.path.join(stack, "skills", g, n))
    with open(os.path.join(stack, "skills", "web", "research", "SKILL.md"), "w") as f:
        f.write("---\nname: research\nallowed-tools: Read(/home/user/notes)\n---\n")
    with open(os.path.join(stack, "config", "projects", "site.claude.json"), "w") as f:
        json.dump({"skills_keep": ["@web", "@nope"], "project_path": "~/site"}, f)
    sandbox.mini_root(root, os.path.join("scripts", "sync", "verify_skill_refs.py"), stack=stack)
    run(tmp, "--apply")
    env = sandbox.bare_env(os.path.join(tmp, "home"), tmp)
    r = subprocess.run([sys.executable, os.path.join(root, "scripts", "sync", "verify_skill_refs.py")], cwd=tmp, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)
    if "dangling: @nope" not in r.stdout or "@web" in r.stdout.replace("dangling: @nope", ""):
        failures.append("verify_skill_refs: @web reported dangling, or @nope not: %s" % tail(r.stdout, 3))
    code = (
        "import sys; sys.path.insert(0, %r); from forge import lib, cli; lib.ROOT = %r; r = cli.portable_config_row(); print(r.level + '|' + r.detail)"
        % (sandbox.FORGE, root))
    r = subprocess.run([sys.executable, "-c", code], cwd=tmp, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)
    if not r.stdout.startswith("FAIL|") or "skills/web/research/SKILL.md:allowed-tools" not in r.stdout or "2 of them skills" not in r.stdout:
        failures.append("portable config row: want a FAIL naming skills/web/research/SKILL.md:allowed-tools after reading 2 skills, got %s" % tail(r.stdout, 2))

    # A forge plugin that Claude Code gets as <plugin>:<skill> (plugins.plans() wires it: a valid .claude-plugin/marketplace.json and a
    # harness that says claude) has its skills not linked flat as well, or each shows twice. One without it (design) keeps its flat links,
    # and so does one with a plugin.json but no marketplace, or a marketplace but no `claude` in its harness (nothing wires it into a session, so the flat link is its only way in).
    # Red before: "claude plugin skills: linked [], want ['dsk', 'hsk', 'nsk']" (the plugin.json alone skipped the links).
    tmp = bare_root()
    tmps.append(tmp)
    for plugin, claude, market in (("fwx", True, True), ("design", False, False), ("half", True, False), ("nocl", False, True)):
        pdir = os.path.join(tmp, "home", ".forge", "plugins", plugin)
        skill_dir(os.path.join(pdir, "skills", {"fwx": "fsk", "design": "dsk", "half": "hsk", "nocl": "nsk"}[plugin]))
        with open(os.path.join(pdir, "forge-plugin.json"), "w") as f:
            json.dump({"harness": ["claude"] if claude else []}, f)
        os.makedirs(os.path.join(pdir, ".claude-plugin"))
        with open(os.path.join(pdir, ".claude-plugin", "plugin.json"), "w") as f:
            json.dump({"name": plugin}, f)
        if market:
            with open(os.path.join(pdir, ".claude-plugin", "marketplace.json"), "w") as f:
                json.dump({"name": plugin, "plugins": [{"name": plugin, "source": "./"}]}, f)
    rc, out = run(tmp, "--apply")
    flat = sorted(n for n in os.listdir(os.path.join(tmp, "home", ".claude", "skills")) if n in ("fsk", "dsk", "hsk", "nsk"))
    if rc or flat != ["dsk", "hsk", "nsk"]:
        failures.append("claude plugin skills: exit %d, linked %s, want ['dsk', 'hsk', 'nsk']: %s" % (rc, flat, tail(out, 2)))

    failures += RULE
    for msg in failures:
        print("FAIL", msg)
    for why in NOT_RUN:
        print("NOT RUN, NOT ARMED on this system:", why)
    print("%d failure(s) over %d cases" % (len(failures), 11 - len(NOT_RUN)))
    for t in tmps:  # writable again, so a kept dir can be removed too
        m = os.path.join(t, "home", ".claude", "skills")
        if os.path.isdir(m):
            os.chmod(m, os.stat(m).st_mode | stat.S_IWUSR)
    sandbox.cleanup(failures)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
