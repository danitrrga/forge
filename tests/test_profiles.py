#!/usr/bin/env python3
"""Profiles inside a project (plasma/profiles.py): a project file may declare `profiles`, plasma resolves one into its lists
without writing, `plasma list @` lists a project's profiles and `plasma list @NAME` shows one. A project without `profiles`
behaves as before, byte for byte.

The world is a toy (tests/sandbox.py): an engine copy, a toy HOME holding the skills `toy-common`, `toy-a`, `toy-b`, `toy-c`,
the project `multi` with two profiles (`toy-b` and `list`, a name that used to be reserved), `errs` with one profile per way
a resolution fails, `none` without `profiles`, `frozen-p`, and definitions under config/profile-defs/. Every command runs
the copy's bin/plasma from inside a project directory, with only the toy HOME's environment.

Cases (the plan's control list of 4.3 U3, `show` read as `list @NAME`):
  a  the generator ignores `profiles`: the dry-run of `plasma sync --all`, the files `plasma sync --apply` writes and `plasma
     doctor` are the same for projects with and without the field. (That a project without it is what the branch point gave
     is the cmp of the pull request's description, run once against master; history changes, so no test pins it.)
  b  a definition with an `@SET` and a project row resolves to the expected lists.
  c  an unknown `@SET`, a skill that is not installed, a server kind with no server, a server for a kind the definition does
     not list and a definition that does not exist are each exit 2 naming the profile and the cause.
  d  a malformed `profiles` makes lib.projects() leave the project out and name it.
  e  a profile called `list` is valid and `plasma list @list` shows it; `@x`, `-x`, `Big`, a repeated default are refused with
     the reason.
  f  `plasma list @`: exit 0 with the profiles, text and --json; no `profiles` is exit 1 saying `no profiles` and `[]`; frozen
     is exit 1; a linked worktree is its main checkout's project; a folder that is no project is exit 2.
  g  `plasma list @NAME`: the card and its difference with the default (--json says the same); an unknown name is exit 2 with
     the closest one and the list.
  h  `plasma list @ --names`: the names, one per line, no `@`.
  and: none of it writes a file in the world.

Written first, run against the code that had plasma/profiles.py and plasma/suggest.py but no `list` subcommand and no
`profiles` row in lib: 47 FAIL, among them "b: toy-b resolves to the expected lists -- got None (usage: plasma [-h] ... plasma:
error: argument cmd: invalid choice: 'list', maybe you meant 'lint'?", "d: a profiles that is not an object is refused --
accepted" and "e: profile named '@x' is refused with the reason -- ... accepted"; case a passed, as it should.
Review round (head 28d90f3), the three cases red before the fix: "FAIL c: perm-str is exit 2 -- exit 0, stderr ''", "FAIL c: perm-int
is exit 2 -- exit 1, stderr 'Traceback (most recent call last): ...", "FAIL c: err-registry is exit 2 -- exit 0, stderr ''" and
"FAIL e: an offered name with a trailing newline is refused -- accepted: the pattern's $ matches before a final newline".
Negative controls, each a mutation made by hand, run once and not kept (the first message each produced):
  a  the generator's loop (plasma/sync.py) adding a key to a project that has `profiles` -> "FAIL a: a project with `profiles`
     generates the same as one without -- output of doctor differs; projects/app/.claude/settings.local.json differs; ...".
     The case also carries its own control, a world with that mutation in its engine copy, which must differ from the plain one
     ("a: the control ... is seen"); aimed first at lib.projects(), which sync.py bypasses, it turned red with
     "projects/app/.claude/settings.local.json did not differ: the comparison cannot fail ([])".
  b  resolve() without the `@SET` expansion -> "FAIL b: toy-b resolves to the expected lists -- got None (plasma list: profile
     'toy-b' of project 'multi': unknown skill '@TOYSET' (no folder of that name in ~/.claude/skills)"
  c  the server-kind check taken out -> "FAIL c: err-kind is exit 2 -- exit 1, stderr 'Traceback (most recent call last): ..."
  d  project_error not asking profiles.shape_error -> "FAIL d: an offered that is a list is refused -- accepted"
  e  name_error keeping the old reserved words -> "FAIL e: a profile named 'list' is valid (and 'shim') -- profile named 'list'
     rejected: profiles.offered: 'list' is reserved"; accepting a name that starts with @ -> "FAIL e: profile named '@x' is
     refused with the reason -- profile named '@x' accepted or the reason is missing: None"
  f  _list() exiting 0 with no rows -> "FAIL f: no profiles is exit 1 -- list @ exits 0 with no profiles"
  g  suggest.message() without the suggestion -> "FAIL g: @toy- proposes @toy-b -- no suggestion in: plasma list: no profile
     '@toy-' in project 'multi'. There are: @code, @list, @toy-b"
  h  --names printing "@" + name -> "FAIL h: no @ in the --names output -- @ in --names output: '@code, @toy-b, @list, one per line'"
"""
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import fakebin  # noqa: E402
import sandbox  # noqa: E402
from plasma import lib, profiles, suggest, sysutil  # noqa: E402

failures = []
SKILLS = ("toy-common", "toy-a", "toy-b", "toy-c")


def check(name, ok, detail=""):
    if not ok:
        failures.append(name)
        print("FAIL %s -- %s" % (name, detail))


def write_json(p, doc):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")


def read_json(p):
    with open(p, encoding="utf-8") as fh:
        return json.load(fh)


DEFS = {
    "toy-b": {"description": "toy B", "color": "red", "skills": ["@TOYSET"], "plugins": ["p-def@m"], "server_kinds": ["analytics"],
              "permissions": {"allow": ["Read"]}, "env": {"TOY_B": "1", "TOY_ENV": "from-def"}},  # TOY_ENV is a common env key too: the definition wins
    "list": {"description": "named like the command", "color": "blue", "skills": ["toy-a"]},
    "err-set": {"skills": ["@NOPE"]},
    "err-skill": {"skills": ["toy-missing"]},
    "err-kind": {"server_kinds": ["analytics", "search"]},
    "err-extra": {"server_kinds": ["analytics"]},
    "perm-str": {"permissions": {"allow": "Read"}}, "perm-int": {"permissions": {"allow": 5}},
    "perm-mixed": {"permissions": {"allow": [1, {"a": 1}]}}, "perm-deny": {"permissions": {"deny": "x"}},
    "perm-dirs": {"permissions": {"additionalDirectories": 1}},
    "ins-only": {"description": "only instructions", "instructions": ["- a rule", "Tools: ~/t,~/u, **~/v**, x~/y, ~user/z"]},
    "ins-str": {"instructions": "one line"}, "ins-mixed": {"instructions": ["a", 1]},
    "err-registry": {"server_kinds": ["analytics"]},
}
DEFS["from-example"] = read_json(os.path.join(ROOT, "examples", "profile-def.json"))  # the shape a stranger copies
ERRS_ROWS = {"from-example": {}, "err-set": {}, "err-skill": {}, "err-kind": {"servers": {"analytics": "toy-echo"}},
             "err-extra": {"servers": {"analytics": "toy-echo", "search": "toy-echo"}}, "err-nodef": {},
             "perm-str": {}, "perm-int": {}, "perm-mixed": {}, "perm-deny": {}, "perm-dirs": {}, "ins-str": {}, "ins-mixed": {}, "err-registry": {"servers": {"analytics": "no-such-server"}}}
PROJECTS = {
    "multi": {"skills_keep": ["toy-common", "toy-a"], "plugins_keep": ["p-def@m", "p-only-default@m"], "servers": [], "env": {"TOY": "1"},
              "profiles": {"default": "code", "offered": {
                  "toy-b": {"skills": ["toy-c"], "plugins": ["toy-plugin@x"], "servers": {"analytics": "toy-echo"}},
                  "list": {}}}},
    "insp": {"profiles": {"default": "code", "offered": {"ins-only": {}}}},  # a profile of instructions only, in a project of its own
    "errs": {"profiles": {"default": "code", "offered": ERRS_ROWS}},
    "none": {"skills_keep": ["toy-common"]},
    "frozen-p": {"frozen": True, "profiles": {"default": "code", "offered": {"list": {}}}},
    "bad": {"profiles": 5},
}


class World:
    """An engine copy, a toy HOME and the projects `names`; `extra` is added to each project file, `mutate` is one text
    replacement (file, old, new) in the copy."""

    def __init__(self, names, extra=None, mutate=None, skills=SKILLS):
        self.root = sandbox.mkdtemp("plasma-prof-")
        self.plasma, self.home = os.path.join(self.root, "plasma"), os.path.join(self.root, "home")
        self.stack, self.machine = sandbox.stack_of(self.home), os.path.join(self.home, ".plasma")
        sandbox.copy_engine(self.plasma)
        sandbox.seed(self.plasma, stack=self.stack)
        if mutate:
            rel, old, new = mutate
            p = os.path.join(self.plasma, rel)
            with open(p, encoding="utf-8") as fh:
                text = fh.read()
            assert text.count(old) == 1, "the control's anchor is not in %s" % rel
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(text.replace(old, new))
        for s in skills:
            sandbox.make_skill(os.path.join(self.home, ".claude", "skills"), s)
        cfg = os.path.join(self.stack, "config")
        doc = read_json(os.path.join(cfg, "plasma.json"))
        doc["integrations"] = {}
        doc.pop("codex_harness", None)
        for n in ("toy-a", "toy-b"):  # a set is a group folder of skills/
            sandbox.make_skill(os.path.join(self.stack, "skills", "TOYSET"), n)
        write_json(os.path.join(cfg, "plasma.json"), doc)
        for f in os.listdir(os.path.join(cfg, "projects")):
            os.remove(os.path.join(cfg, "projects", f))
        for name in names:
            body = dict(PROJECTS.get(name, {"skills_keep": ["toy-common"]}), project=name, project_path=self.pp(name), **(extra or {}))
            write_json(os.path.join(cfg, "projects", name + ".claude.json"), body)
            os.makedirs(self.pp(name))
            sandbox.git(self.pp(name), "init", "-q")
        for name, d in DEFS.items():
            write_json(os.path.join(cfg, "profile-defs", name + ".json"), d)
        self.bin = os.path.join(self.root, "bin")  # first on PATH: no row depends on the claude of this machine
        fakebin.script(self.bin, "claude", "print('%d.%d.%d (Claude Code)')\n" % profiles.INSTRUCTIONS_FLOOR)
        os.makedirs(os.path.join(self.machine, "credentials"))
        write_json(os.path.join(self.machine, "credentials", "secrets.json"), {})
        sandbox.git(self.plasma, "init", "-q")
        sandbox.git(self.plasma, "add", "-A")
        sandbox.git(self.plasma, "commit", "-q", "-m", "sandbox")

    def pp(self, name):
        return os.path.join(self.root, "projects", name)

    def plasma_cmd(self, args, cwd=None):
        """(exit code, stdout, stderr) of bin/plasma `args` run from `cwd` (default: the plasma copy)."""
        r = subprocess.run([sys.executable, os.path.join(self.plasma, "bin", "plasma")] + list(args), cwd=cwd or self.plasma,
                           env=sandbox.bare_env(self.home, self.root, self.bin), capture_output=True, text=True,
                           stdin=subprocess.DEVNULL, timeout=120)
        return r.returncode, self.mask(r.stdout), self.mask(r.stderr)

    def mask(self, text):
        """`text` with this world's root named @S@ in every spelling plasma gives it: native, slashes, JSON-escaped, and the rule form of
        a deny rule (`//c/...` on Windows)."""
        for spelling in (json.dumps(self.root)[1:-1], self.root, self.root.replace(os.sep, "/"), sysutil.rule_path(self.root)):
            text = text.replace(spelling, "@S@")
        return text

    def files(self, sub):
        out = {}
        for d, _, names in os.walk(os.path.join(self.root, sub)):
            for n in names:
                p = os.path.join(d, n)
                if os.path.isfile(p) and not os.path.islink(p) and os.sep + ".git" + os.sep not in p:
                    with open(p, "rb") as fh:
                        out[os.path.relpath(p, self.root).replace(os.sep, "/")] = self.mask(fh.read().decode("utf-8")).encode("utf-8")
        return out


PARAGRAPH = re.compile(rb"\n\*\*To hand a task to another profile of this project\*\*[^\n]*\n")


def case_a():
    """The generator ignores `profiles`: the same projects, with and without the field, give the same dry-run, the same
    files and the same doctor. (That a project without it is what the branch point gave is the cmp of the pull request.)"""
    with_profiles = {"profiles": {"default": "code", "offered": {"list": {}}}}
    anchor = "        bad = lib.project_error(prof)\n"
    loader = "        if 'profiles' in prof:\n            prof.setdefault('env', {})['PROFILES_LOADED'] = '1'\n"
    out, rows, paragraph = {}, {}, {}
    for label, kw in (("plain", {}), ("profiles", {"extra": with_profiles}),
                      ("mutated", {"extra": with_profiles, "mutate": ("plasma/sync.py", anchor, loader + anchor)})):
        w = World(["app", "plain"], **kw)
        doc = w.plasma_cmd(["doctor"])
        # The doctor's `profiles` row is rightly different (SKIP without the field, PASS with it, tests/test_doctor_profiles.py), and so
        # is the summary count it moves: both are asserted below and left out of the comparison, so that nothing else may differ.
        # Control, a second row made to differ on purpose when a project declares profiles, run once and restored: "FAIL a: a project
        # with `profiles` generates the same as one without -- output of doctor differs".
        rows[label] = [l for l in doc[1].splitlines() if re.match(r"(PASS|FAIL|SKIP|WARN)\s+profiles\s", l)]
        # The `portable config` row quotes each config value that holds an absolute home path: under Windows' temp folder, which is
        # in the home, that is every world's own project_path, a name that differs from world to world. It is not compared.
        portable = [l for l in doc[1].splitlines() if re.match(r"(PASS|FAIL|SKIP|WARN)\s+portable config\s", l)]
        kept = "\n".join(l for l in doc[1].splitlines() if l not in rows[label] + portable and not l.startswith("SUMMARY"))
        out[label] = {"sync --all (dry-run)": w.plasma_cmd(["sync", "--all"]), "sync --apply app": w.plasma_cmd(["sync", "--apply", "app"]),
                      "doctor": (doc[0], kept, doc[2]), **w.files("projects")}
        # The one thing a project that declares `profiles` is meant to get that another does not: the paragraph of its AGENTS.md block
        # that says how to hand a task to another profile (scripts/sync/sync_system_doc.py, 4.3 U11; tests/test_system_doc.py checks
        # its text). It is cut out here, and its presence is asserted below, so that nothing else in that file may differ.
        md = out[label].get("projects/app/AGENTS.md", b"")
        paragraph[label] = PARAGRAPH.search(md) is not None
        out[label]["projects/app/AGENTS.md"] = PARAGRAPH.sub(b"", md)

    def differs(label):
        a, b = out["plain"], out[label]
        return [(k if k.startswith("projects/") else "output of " + k) for k in sorted(set(a) | set(b)) if a.get(k) != b.get(k)]
    check("a: a project with `profiles` generates the same as one without", not differs("profiles"),
          "; ".join("%s differs" % k for k in differs("profiles")))
    # Seen failing without the cut (the paragraph made a profiles project's CLAUDE.md differ): "FAIL a: a project with `profiles`
    # generates the same as one without -- projects/app/CLAUDE.md differs". Control for the cut: it must have found the paragraph in
    # the world with the field and not in the plain one, or it removed nothing and the comparison above looked at nothing.
    check("a: the CLAUDE.md block of a project with `profiles` holds the hand-over paragraph, and a plain one does not",
          paragraph == {"plain": False, "profiles": True, "mutated": True}, paragraph)
    # The row itself: one line in each doctor; without the field a SKIP saying it did not run, with it a PASS, by the world's own claude.
    check("a: the profiles row is the SKIP, NOT RUN, NOT ARMED where no project declares profiles",
          len(rows["plain"]) == 1 and rows["plain"][0].startswith("SKIP") and "NOT RUN, NOT ARMED" in rows["plain"][0], rows["plain"])
    # The row runs on every OS (it left cli.LINUX_ONLY): off Linux it looks at the two projects too, never the Linux-only SKIP.
    check("a: the profiles row looks at the two projects' profiles where they declare them",
          len(rows["profiles"]) == 1 and rows["profiles"][0].startswith("PASS") and "2 project(s)" in rows["profiles"][0], rows["profiles"])
    check("a: the world generated a settings.local.json to compare", "projects/app/.claude/settings.local.json" in out["plain"],
          sorted(out["plain"]))
    # The control: a loader that adds a key when the field is there must turn the comparison red.
    check("a: the control (a loader that adds a key to the generated settings) is seen",
          "projects/app/.claude/settings.local.json" in differs("mutated"),
          "projects/app/.claude/settings.local.json did not differ: the comparison cannot fail (%s)" % differs("mutated"))


def lists_of(w, profile, project="multi"):
    code, out, err = w.plasma_cmd(["list", "@" + profile, "--json"], cwd=w.pp(project))
    return code, (json.loads(out) if code == 0 else None), err


def main():
    w = World(["multi", "errs", "none", "frozen-p", "bad", "insp"])
    sandbox.git(w.pp("multi"), "commit", "-q", "--allow-empty", "-m", "c")
    tree = os.path.join(w.root, "linked")
    sandbox.git(w.pp("multi"), "worktree", "add", "-q", tree)
    world_before = w.files("")  # the reads below must not change any file of it

    # b: the expected lists.
    code, got, err = lists_of(w, "toy-b")
    mcporter = os.path.join(w.home, ".config", "mcporter", "mcporter.json").replace(w.root, "@S@").replace("\\", "/")

    def masked(v):  # a JSON-escaped path (backslashes doubled on Windows) is not found by replacing the plain one
        v = json.loads(json.dumps(v).replace(json.dumps(w.root)[1:-1], "@S@"))
        return json.loads(json.dumps(v).replace("\\\\", "/"))
    want = {"skills_keep": ["toy-a", "toy-b", "toy-c", "toy-common"], "plugins_keep": ["p-def@m", "toy-plugin@x"],
            "servers": ["toy-echo"], "permissions": {"allow": ["Read"]},
            "env": {"TOY_B": "1", "TOY_ENV": "from-def", "MCPORTER_CONFIG": mcporter}}
    check("b: toy-b resolves to the expected lists", code == 0 and all(
        masked(got.get(k)) == v for k, v in want.items()), "got %r (%s), want %r" % (got, err, want))
    check("b: the card says who it is", got and (got["project"], got["profile"], got["description"], got["color"]) == ("multi", "toy-b", "toy B", "red"), got)
    # The profile does not inherit from the default: `p-only-default@m` is a plugin only the default has. Mutant (resolve() unions
    # prof["plugins_keep"] into the profile's plugins), run once and restored: "FAIL b: the plugin only the default has is not in
    # the profile -- ['p-def@m', 'toy-plugin@x', 'p-only-default@m']".
    check("b: the plugin only the default has is not in the profile",
          got and "p-only-default@m" not in got["plugins_keep"], got and got["plugins_keep"])
    # The project's own lists now carry the common layer at load (computed, never written), so the default holds TOY_ENV=1 and MCPORTER_CONFIG
    # too: the profile differs by its own TOY_ENV, and MCPORTER_CONFIG is in both.
    # The definition's env wins over the common layer's (TOY_ENV is in both). Red on 720a93d: the want of case b above, "TOY_ENV": "1".
    # The project's settings.local.json still counts in the session, so TOY stays and only the value the definition replaces goes. Seen failing:
    # "FAIL b: the difference with the default -- {... 'env': {'added': ['TOY_B=1', 'TOY_ENV=from-def'], 'removed': ['TOY=1', 'TOY_ENV=1']}}".
    check("b: the difference with the default", got and masked(got["differs_from_default"]) == {
        "skills_keep": {"added": ["toy-b", "toy-c"], "removed": []}, "plugins_keep": {"added": ["toy-plugin@x"], "removed": ["p-only-default@m"]},
        "servers": {"added": ["toy-echo"], "removed": []}, "permissions": {"added": ["allow:Read"], "removed": []},
        "env": {"added": ["TOY_B=1", "TOY_ENV=from-def"], "removed": ["TOY_ENV=1"], "stays": ["TOY=1"]}}, got and got["differs_from_default"])

    # b: instructions (review of PR 419). Joined lines; a `~/` that starts a word (after a space, a comma, `*`) is the home, one inside
    # a word or `~user/` is not; they are a field of the difference with the default; the default's JSON has the key too.
    code, got, err = lists_of(w, "ins-only", "insp")
    h = "@S@" + os.sep + "home"  # plasma_cmd names the world's root @S@ in its output; the home under it is spelled natively (the `/t` after it is the text's)
    ins = "- a rule\nTools: %s/t,%s/u, **%s/v**, x~/y, ~user/z" % (h, h, h)
    check("b: ins-only: the instructions, joined, `~/` at a word start as the home",
          bool(got) and got.get("instructions") == ins, "got %r, want %r (%s)" % (got and got.get("instructions"), ins, err))
    diff = {"added": ins.split("\n"), "removed": []}
    check("b: ins-only: instructions are a field of the difference with the default",
          bool(got) and got["differs_from_default"].get("instructions") == diff, "got %r, want %r" % (got and got["differs_from_default"], diff))
    code, got, err = lists_of(w, "code", "insp")
    check("b: the default's JSON has instructions too, empty", bool(got) and got.get("instructions") == "", "got %r (%s)" % (got, err))
    code, out, err = w.plasma_cmd(["list", "@ins-only"], cwd=w.pp("insp"))
    check("b: ins-only: the card shows the instructions and their difference", code == 0 and "instructions  - a rule" in out
          and "+- a rule" in out, "exit %d %r" % (code, out))

    # c: each way a resolution fails is exit 2 naming the profile and the cause.
    for profile, cause in (("err-set", "unknown skill group '@NOPE'"), ("err-skill", "unknown skill 'toy-missing'"),
                           ("err-kind", "the server kind 'search' has no server assigned"),
                           ("err-extra", "the kind 'search', which the definition does not list"),
                           ("err-nodef", "no definition: config/profile-defs/err-nodef.json does not exist"),
                           # Review round: a bare string was split into letters (exit 0), the others were a TypeError traceback.
                           ("perm-str", "permissions.allow is not a list of strings"),
                           ("perm-int", "permissions.allow is not a list of strings"),
                           ("perm-mixed", "permissions.allow is not a list of strings"),
                           ("perm-deny", "permissions.deny is not a list of strings"),
                           ("perm-dirs", "permissions.additionalDirectories is not a list of strings"),
                           # instructions are lines joined for --append-system-prompt: a bare string or a number is refused, not joined.
                           ("ins-str", "instructions is not a list"),
                           ("ins-mixed", "instructions is not a list of strings"),
                           ("err-registry", "server 'no-such-server' (kind 'analytics') is not in config/mcp-registry.json")):
        code, out, err = w.plasma_cmd(["list", "@" + profile], cwd=w.pp("errs"))
        check("c: %s is exit 2" % profile, code == 2, "exit %d, stderr %r" % (code, err))
        check("c: %s names the profile and the cause" % profile, ("profile '%s' of project 'errs'" % profile) in err and cause in err.replace("\\", "/"),
              "stderr %r, want it to name the profile and %r" % (err, cause))

    ex = DEFS["from-example"]
    check("c: examples/profile-def.json has every key of a definition and no other", {k for k in ex if not k.startswith("_")} == set(profiles.DEFINITION),
          sorted(ex))
    code, got, err = lists_of(w, "from-example", "errs")
    check("c: the example, copied as it is, is a definition (its _doc is documentation)", code == 0 and got["skills_keep"] == ["toy-common"]
          and got["servers"] == [], (code, got, err))

    # A skill the common layer adds is checked too. Red on 720a93d: "FAIL c: a common skill that is not installed is exit 2 -- exit 0".
    w2 = World(["multi"], skills=("toy-a", "toy-b", "toy-c"))
    code, out, err = w2.plasma_cmd(["list", "@list"], cwd=w2.pp("multi"))
    check("c: a common skill that is not installed is exit 2", code == 2, "exit %d, stdout %r" % (code, out))
    check("c: and names the profile and the skill", "profile 'list' of project 'multi'" in err and "unknown skill 'toy-common'" in err, err)

    # d: a malformed `profiles` leaves the project out of lib.projects() and names it.
    r = subprocess.run([sys.executable, "-c", "import json; from plasma import lib; s = []; p = lib.projects(s); print(json.dumps([sorted(p), s]))"],
                       cwd=w.plasma, env=sandbox.bare_env(w.home, w.root), capture_output=True, text=True, timeout=60)
    names, skipped = json.loads(r.stdout) if r.returncode == 0 else (None, None)
    check("d: the project with `profiles: 5` is left out", names is not None and "bad" not in names and "multi" in names, (names, r.stderr))
    check("d: and named, with the field", skipped == [["bad.claude.json", "profiles is not a JSON object"]], skipped)
    for label, body in (("a profiles that is not an object", 5), ("an offered that is a list", {"default": "code", "offered": []}),
                        ("a row that is a string", {"default": "code", "offered": {"x": "s"}}),
                        ("a skills that is not a list of strings", {"default": "code", "offered": {"x": {"skills": [1]}}}),
                        ("servers that are not strings", {"default": "code", "offered": {"x": {"servers": {"k": 1}}}}),
                        ("no default", {"offered": {}}), ("an unknown key", {"default": "code", "offered": {}, "extra": 1})):
        check("d: %s is refused" % label, lib.project_error({"profiles": body}), "accepted")

    # e: the name rules.
    ok = {"default": "code", "offered": {"list": {}, "shim": {}, "a1-b2": {}}}
    check("e: a profile named 'list' is valid (and 'shim')", lib.project_error({"profiles": ok}) is None,
          "profile named 'list' rejected: %s" % lib.project_error({"profiles": ok}))
    for name, reason in (("@x", "starts with @"), ("-x", "starts with -"), ("Big", "not kebab-case"), ("a_b", "not kebab-case"), ("x-", "not kebab-case")):
        why = lib.project_error({"profiles": {"default": "code", "offered": {name: {}}}})
        check("e: profile named '%s' is refused with the reason" % name, why is not None and repr(name) in why and reason in why,
              "profile named '%s' accepted or the reason is missing: %r" % (name, why))
    why = lib.project_error({"profiles": {"default": "code", "offered": {"code": {}}}})
    check("e: the default label repeated in offered is refused with the reason", why is not None and "'code'" in why and "repeats the default" in why, why)
    for label, body in (("an offered name", {"default": "code", "offered": {"b\n": {}}}), ("the default label", {"default": "a\n", "offered": {}})):
        check("e: %s with a trailing newline is refused" % label, lib.project_error({"profiles": body}) is not None,
              "accepted: the pattern's $ matches before a final newline")
    why = lib.project_error({"profiles": {"default": "@d", "offered": {}}})
    check("e: a default label is a name too", why is not None and "starts with @" in why, why)
    code, out, err = w.plasma_cmd(["list", "@list"], cwd=w.pp("multi"))
    check("e: plasma list @list shows its card", code == 0 and "profile list of project multi" in out and "named like the command" in out,
          "exit %d, %r, %r" % (code, out, err))
    for arg in ("@@x", "@-x", "@Big"):
        code, out, err = w.plasma_cmd(["list", arg], cwd=w.pp("multi"))
        check("e: plasma list %s is exit 2 with the reason" % arg, code == 2 and out == "" and "plasma list:" in err and "@" in err, (code, out, err))

    # f: plasma list @.
    code, out, err = w.plasma_cmd(["list", "@"], cwd=w.pp("multi"))
    check("f: list @ exits 0", code == 0, "list @ exits %d with profiles: %r" % (code, err))
    check("f: the text has both profiles and the default", all(x in out for x in ("toy-b", "list", "code", "toy B", "red")), out)
    code, out, err = w.plasma_cmd(["list", "@", "--json"], cwd=w.pp("multi"))
    rows = json.loads(out) if code == 0 else None
    check("f: --json has the default and both profiles", rows is not None and [r["name"] for r in rows] == ["code", "toy-b", "list"]
          and rows[1] == {"name": "toy-b", "default": False, "description": "toy B", "color": "red"}, (code, out, err))
    code, out, err = w.plasma_cmd(["list", "@"], cwd=w.pp("none"))
    check("f: no profiles is exit 1", code == 1, "list @ exits %d with no profiles" % code)
    check("f: and says no profiles", "no profiles" in out + err, (out, err))
    code, out, err = w.plasma_cmd(["list", "@", "--json"], cwd=w.pp("none"))
    check("f: --json with no profiles is the empty list", (code, json.loads(out) if out.strip() else None) == (1, []), (code, out, err))
    code, out, err = w.plasma_cmd(["list", "@"], cwd=w.pp("frozen-p"))
    check("f: a frozen project is exit 1 and says so", code == 1 and "frozen" in out and "no profiles" in out, (code, out, err))
    code, out, err = w.plasma_cmd(["list", "@"], cwd=w.home)
    check("f: a folder that is no project is exit 2", code == 2 and "not inside a project" in err, (code, out, err))
    code, out, err = w.plasma_cmd(["list", "@", "--names"], cwd=tree)
    check("f: a linked worktree is its main checkout's project", code == 0 and out.split() == ["code", "toy-b", "list"], (code, out, err))
    # `plasma list` and `plasma list NAME` print the project cards since the first half of 4.4 U3b (tests/test_configure.py has the
    # cards); here only that they are not the profile forms: exit 0, a card for each project, the `@` forms untouched above.
    # Control (a deliberately wrong expectation, run once): `code == 2` in the first check gives "FAIL f: plasma list prints a card per
    # project, exit 0 -- (0, 'errs  @S@/projects/errs ...".
    code, out, err = w.plasma_cmd(["list"], cwd=w.pp("multi"))
    names = ("multi", "errs", "none", "frozen-p")
    check("f: plasma list prints a card per project, exit 0", code == 0 and all("%s  " % n in out for n in names), (code, out, err))
    code, out, err = w.plasma_cmd(["list", "multi"], cwd=w.pp("none"))
    check("f: plasma list multi prints that project's card, whatever the folder, exit 0",
          code == 0 and out.startswith("multi  ") and "profiles   code (default), toy-b, list" in out, (code, out, err))

    # g: plasma list @NAME.
    code, out, err = w.plasma_cmd(["list", "@toy-b"], cwd=w.pp("multi"))
    check("g: the card is printed", code == 0 and all(x in out for x in (
        "profile toy-b of project multi", "toy B", "red", "toy-a, toy-b, toy-c, toy-common", "p-def@m, toy-plugin@x", "toy-echo",
        "differs from the default", "skills_keep", "+toy-b +toy-c", "-TOY_ENV=1", "settings.local.json applies too: TOY=1")), (code, out, err))
    code, js, err = lists_of(w, "toy-b")
    code, text, err = w.plasma_cmd(["list", "@toy-b"], cwd=w.pp("multi"))
    strings = [x for k in ("skills_keep", "plugins_keep", "servers") for x in js[k]] + [js["description"], js["color"]] if js else []
    check("g: --json says what the text says", strings and all(s in text for s in strings), (strings, text))
    code, out, err = w.plasma_cmd(["list", "@toy-c"], cwd=w.pp("multi"))
    check("g: an unknown profile is exit 2 naming the closest", code == 2 and "toy-b" in err, (code, out, err))
    code, out, err = w.plasma_cmd(["list", "@toy-"], cwd=w.pp("multi"))
    check("g: @toy- proposes @toy-b", code == 2 and "did you mean '@toy-b'" in err, "no suggestion in: %s" % err.strip())
    code, out, err = w.plasma_cmd(["list", "@code"], cwd=w.pp("multi"))
    check("g: the default's card is the project file as it is", code == 0 and "the default" in out and "toy-common, toy-a" in out
          and "differs" not in out, (code, out, err))
    check("g: suggest.closest finds a typo and not a stranger", suggest.closest("marketng", ["marketing", "code"]) == "marketing"
          and suggest.closest("zzzz", ["marketing", "code"]) is None, "closest")

    # h: --names.
    code, out, err = w.plasma_cmd(["list", "@", "--names"], cwd=w.pp("multi"))
    check("h: --names is the names, one per line", code == 0 and out.split("\n") == ["code", "toy-b", "list", ""], (code, out, err))
    check("h: no @ in the --names output", "@" not in out, "@ in --names output: %r" % out)
    code, out, err = w.plasma_cmd(["list", "@toy-b", "--names"], cwd=w.pp("multi"))
    check("h: --names with a profile is exit 2", code == 2, (code, out, err))

    check("no command above wrote a file in the world", w.files("") == world_before,
          "changed: %s" % sorted(k for k in set(w.files("")) | set(world_before) if w.files("").get(k) != world_before.get(k)))

    case_a()
    sandbox.cleanup()
    if failures:
        print("%d FAIL" % len(failures))
        return 1
    print("test_profiles: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
