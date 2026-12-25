#!/usr/bin/env python3
"""docs/agent-guide.md (14.5/T3): plasma's agent guide has a section for every command and every doctor row, every
`plasma doctor` FAIL line points at its section, and the guide states the write-deny boundary honestly.

Checks:
  1. Parity (a count above zero each side, AGENTS.md rule 4): every subcommand of `cli.build_parser()` has a `### plasma <cmd>`
     section and every row `plasma doctor` can print (CHECKS, the adapters' rows, the rows `plasma doctor NAME` adds) a
     `### doctor: <row>` one; no heading names a command or row that is gone; no section is empty.
  2. The write-deny section says what 14.4-hardening shipped: `Edit` covers the built-in file tools only, K4 covers Bash while
     `command_guard` is on (default for new projects, `--no-command-guard` opts out), a shell needs an OS sandbox, which Claude Code
     runs on Linux and macOS and not on native Windows, and a session of the plasma project writes `~/stack` and `~/.plasma` with
     the file tools only (D56).
  3. A real `cmd_doctor` over a toy world: each FAIL line ends `| doc: docs/agent-guide.md#doctor-<slug>`, the slug (the GFM anchor of
     the heading, computed here on its own) names a heading of the guide and the row's section; a PASS, SKIP or WARN line carries none.
  4. `AGENTS.md` and `examples/AGENT-SYSTEM.md` link the guide, and git does not ignore the guide (the engine's `.gitignore` is a
     plain ignore file: it lists the credential, generated and cache paths, so a guide under docs/ is tracked).
  5. The guide has one section on a folder of agents (a bots file), and it names the example to copy, examples/bots.claude.json.

Each check below has a negative control that proves it can fail, and it was seen failing first, on the base of 14.5/T3:
  no guide: "FAIL: docs/agent-guide.md is not there"; the guide with `### doctor: pr guard` deleted: "FAIL: doctor row pr guard has no
  section"; the guide without the D56 sentence: "FAIL: the write-deny section does not say how the plasma project writes the two homes";
  today's doctor: "FAIL: the FAIL line has no | doc: pointer: FAIL  skill names ..."; and `git check-ignore --no-index -v docs/agent-guide.md`
  prints `.gitignore:80:/docs/*`.
"""
import argparse
import contextlib
import io
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("agent-guide-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "XDG_CONFIG_HOME", "CODEX_HOME"):
    os.environ.pop(var, None)

sys.path.insert(0, sandbox.PLASMA)
from plasma import adapters, cli, lib  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)

GUIDE = os.path.join(sandbox.PLASMA, "docs", "agent-guide.md")
failures, n_checks = [], [0]


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append(label)
        print("FAIL:", label, ("-- " + str(detail)[:700]) if detail else "")


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


def anchor(heading):
    """GitHub's anchor of a heading: raw HTML tags outside backticks stripped, lower case, anything but a letter, digit, space,
    `_` or `-` dropped, spaces to `-`."""
    stripped = re.sub(r"`[^`]*`|<[^>]+>", lambda m: m.group(0) if m.group(0).startswith("`") else "", heading)
    return re.sub(r"[^a-z0-9_ -]", "", stripped.lower().replace("`", "")).replace(" ", "-")


def sections(text):
    """[(level, title, body)] of the markdown headings outside code fences, the body being the lines up to the next heading."""
    out, fence = [], False
    for line in text.splitlines():
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
        m = None if fence else re.match(r"^(#{1,6})\s+(.*?)\s*$", line)
        if m:
            out.append([len(m.group(1)), m.group(2).replace("`", ""), []])
        elif out:
            out[-1][2].append(line)
    return [(lv, title, "\n".join(body)) for lv, title, body in out]


def parser_commands():
    """Every subcommand of the parser, nested ones as `project add`."""
    names = []

    def walk(parser, prefix):
        for act in parser._actions:
            if isinstance(act, argparse._SubParsersAction):
                for name, sub in act.choices.items():
                    names.append(prefix + name)
                    walk(sub, prefix + name + " ")
    walk(cli.build_parser(), "")
    return names


def doctor_rows():
    """Every row name `plasma doctor` and `plasma doctor NAME` can print: the full set's, the adapters' and the project set's."""
    names = [n for n, _, _ in cli.CHECKS] + [n for n, _, _ in adapters.doctor_rows()]
    names += [n for n, _, _ in cli.project_checks("x", {"project_path": TOY}, None)]
    names += [n for n, _, _ in cli.project_checks("x", None, "why")]
    names += [n for n, _, _ in cli.project_checks("x", {"project_path": TOY, "frozen": True}, None)]
    return sorted(set(names))


def parity_problems(text, commands, rows):
    """What is wrong with the guide `text` against the commands and rows: a missing, stale, repeated or empty section."""
    found, problems = {}, []
    for _, title, body in sections(text):
        for kind, prefix in (("command", "plasma "), ("doctor row", "doctor: ")):
            if title.startswith(prefix):
                key = (kind, title[len(prefix):])
                if key in found:
                    problems.append("%s %s has two sections" % key)
                found[key] = body
    for kind, names in (("command", commands), ("doctor row", rows)):
        for name in names:
            if (kind, name) not in found:
                problems.append("%s %s has no section" % (kind, name))
            elif len(found[(kind, name)].split()) < 8:
                problems.append("%s %s has an empty section" % (kind, name))
    known = {("command", c) for c in commands} | {("doctor row", r) for r in rows}
    problems += ["a section is headed for %s %s, which is gone" % key for key in found if key not in known]
    return problems


DENY_STATEMENTS = (
    ("does not say that Edit covers the built-in file tools only", r"`Edit`.{0,120}built-in file tools.{0,40}only"),
    ("does not say K4 covers Bash while command_guard is on", r"K4.{0,240}`command_guard`"),
    ("does not say command_guard is the default for new projects and `--no-command-guard` opts out",
     r"default for new projects.{0,80}`--no-command-guard`"),
    ("does not say full shell containment needs an OS sandbox that runs on Linux and macOS and not on native Windows",
     r"OS sandbox.{0,200}Linux and macOS.{0,60}native Windows"),
    ("does not say how the plasma project writes the two homes", r"plasma project.{0,200}`~/stack`.{0,60}`~/\.plasma`.{0,100}file tools only"),
)


def deny_problems(text):
    """What the write-deny section lacks of the boundary 14.4-hardening shipped (plus the D56 sentence); every statement is its own message."""
    found = [body for _, title, body in sections(text) if "write-deny" in title.lower()]
    if len(found) != 1:
        return ["the guide has %d write-deny sections, want 1" % len(found)]
    flat = " ".join(found[0].split())
    return ["the write-deny section " + msg for msg, rx in DENY_STATEMENTS if not re.search(rx, flat)]


def pointer_problems(lines, anchors, rows):
    """What is wrong with the lines of a doctor run: a FAIL line with no pointer or one that resolves to no heading of the guide
    or to another row's, a PASS, SKIP or WARN line carrying one."""
    problems = []
    for line in lines:
        level = line.split(None, 1)[0] if line.strip() else ""
        m = re.search(r" \| doc: (\S+)$", line)
        if level == "FAIL":
            if not m:
                problems.append("the FAIL line has no | doc: pointer: " + line[:100])
                continue
            path, _, frag = m.group(1).partition("#")
            if path != "docs/agent-guide.md" or frag not in anchors:
                problems.append("the pointer of %r resolves to no heading of the guide" % line[:60])
            row = line[6:28].strip()
            if row in rows and frag != anchor("doctor: " + row):
                problems.append("the pointer of the %s row names %s" % (row, frag))
        elif level in ("PASS", "SKIP", "WARN") and m:
            problems.append("a %s line carries a pointer: %s" % (level, line[:100]))
    return problems


def run_doctor():
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.cmd_doctor(argparse.Namespace(project=None))
    return code, out.getvalue().splitlines()


def git_ignored(path):
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return subprocess.run(["git", "check-ignore", "--no-index", "-q", path], cwd=sandbox.PLASMA, env=env).returncode == 0


def main():
    if not os.path.isfile(GUIDE):
        check("docs/agent-guide.md is there", False, GUIDE)
        text = ""
    else:
        text = read(GUIDE)
    commands, rows = parser_commands(), doctor_rows()
    check("the parser has commands and the doctor has rows (looking at zero is a failure)",
          len(commands) >= 20 and len(rows) >= 40 and "project add" in commands and "plugin cli" in rows, (len(commands), len(rows)))
    check("the guide has sections to look at", len(sections(text)) >= len(commands) + len(rows), len(sections(text)))

    for problem in parity_problems(text, commands, rows):
        check(problem, False)

    # Controls of the parity check: it names each defect of a doctored copy of a good guide.
    good = "".join("### plasma %s\n%s\n\n" % (c, "text of the section " * 3) for c in ("sync", "project add")) + \
           "".join("### doctor: %s\n%s\n\n" % (r, "text of the section " * 3) for r in ("pr guard", "stale engine path"))
    cmds, rws = ["sync", "project add"], ["pr guard", "stale engine path"]
    check("control: a good guide has no problem", parity_problems(good, cmds, rws) == [], parity_problems(good, cmds, rws))
    cut = good.replace("### doctor: pr guard", "### note: pr guard")
    check("control: a deleted doctor section is named", parity_problems(cut, cmds, rws) == ["doctor row pr guard has no section"],
          parity_problems(cut, cmds, rws))
    cut = good.replace("### plasma project add", "### plasma project")
    check("control: a missing command and a stale heading are named",
          parity_problems(cut, cmds, rws) == ["command project add has no section", "a section is headed for command project, which is gone"],
          parity_problems(cut, cmds, rws))
    cut = good.replace("text of the section " * 3, "x", 1)
    check("control: an empty section is named", parity_problems(cut, cmds, rws) == ["command sync has an empty section"], parity_problems(cut, cmds, rws))
    check("control: a heading twice is named", "doctor row pr guard has two sections" in parity_problems(good + good[good.index("### doctor: pr guard"):], cmds, rws))

    # The write-deny boundary.
    for problem in deny_problems(text):
        check(problem, False)
    deny = "## 6. The write-deny boundary\n" + "".join(
        "%s\n" % s for s in (
            "`Edit` deny rules cover the built-in file tools only.",
            "K4 of `hooks/guard_tool_use.py` covers Bash while `command_guard` is on.",
            "It is the default for new projects, and `--no-command-guard` opts out.",
            "Full shell containment needs an OS sandbox, which Claude Code runs on Linux and macOS and not on native Windows.",
            "A session of the plasma project writes `~/stack` and `~/.plasma` with the file tools only.")) + "\n## 7. Next\nx\n"
    check("control: a complete write-deny section has no problem", deny_problems(deny) == [], deny_problems(deny))
    for i, (msg, _) in enumerate(DENY_STATEMENTS):
        lines = deny.splitlines()
        line = [l for l in lines[1:6]][i]
        cut = "\n".join(l for l in lines if l != line)
        check("control: without its sentence the section %s" % msg[:40], deny_problems(cut) == ["the write-deny section " + msg], deny_problems(cut))
    check("control: no write-deny section is named", deny_problems("## 1. x\ny\n") == ["the guide has 0 write-deny sections, want 1"])

    # Every doctor row's guide_pointer anchor matches GitHub's GFM anchor for `### doctor: <row>` (raw `<...>` is stripped as HTML).
    bad_anchors = [(r, cli.guide_pointer(r).partition("#")[2], anchor("doctor: " + r))
                   for r in rows if cli.guide_pointer(r).partition("#")[2] != anchor("doctor: " + r)]
    check("every doctor row's guide_pointer matches GitHub's anchor for its heading", not bad_anchors, bad_anchors)
    check("control: a raw <ROOT> heading differs from guide_pointer",
          cli.guide_pointer("stale <ROOT> path").partition("#")[2] != anchor("doctor: stale <ROOT> path"))

    # A real doctor run over a toy world: what each line ends with.
    sandbox.seed(TOY, stack=sandbox.stack_of(HOME))
    anchors = {anchor(title) for _, title, _ in sections(text)}
    code, lines = run_doctor()
    levels = [l.split(None, 1)[0] for l in lines if l.strip() and not l.startswith("SUMMARY")]
    n_fail = levels.count("FAIL")
    check("the toy doctor looked at FAIL, PASS and SKIP lines (a world with none proves nothing)",
          n_fail >= 3 and "PASS" in levels and "SKIP" in levels and code == 1, (levels, code))
    for problem in pointer_problems(lines, anchors, rows):
        check(problem, False)
    # Controls: the FAIL line of today's doctor, a PASS with a pointer and a dead anchor are each named.
    fail = next((l for l in lines if l.startswith("FAIL")), "FAIL  skill names  x")
    ok = fail if " | doc: " in fail else fail + " | doc: docs/agent-guide.md#doctor-skill-names"
    bare = re.sub(r" \| doc: \S+$", "", ok)
    check("control: a FAIL line with no pointer is named", len(pointer_problems([bare], anchors, rows)) == 1, pointer_problems([bare], anchors, rows))
    dead = re.sub(r"#\S+$", "#doctor-nothing-here", ok)
    check("control: a pointer to no heading is named", len(pointer_problems([dead], anchors, rows)) >= 1, pointer_problems([dead], anchors, rows))
    check("control: a PASS line with a pointer is named",
          len(pointer_problems(["PASS  skills  fine | doc: docs/agent-guide.md#doctor-skills"], anchors, rows)) == 1)

    # The bots file. Seen failing without the section: "FAIL: the guide names examples/bots.claude.json".
    bots = [body for _, title, body in sections(text) if "bots" in title.lower().split()]
    check("the guide names examples/bots.claude.json", len(bots) == 1 and "examples/bots.claude.json" in bots[0], "%d section(s) on bots" % len(bots))
    check("the file the guide names is there", os.path.isfile(os.path.join(sandbox.PLASMA, "examples", "bots.claude.json")))

    # The links, and git.
    for rel in ("AGENTS.md", "examples/AGENT-SYSTEM.md"):
        check("%s links docs/agent-guide.md" % rel, "docs/agent-guide.md" in read(os.path.join(sandbox.PLASMA, rel)))
    # `plasma init` copies the example to every new user, and `plasma new` makes only profiles: any other form of it exits 2. Seen failing:
    # "FAIL: examples/AGENT-SYSTEM.md names no `plasma new` that exits 2 -- ['plasma new <path>`,']".
    gone = re.findall(r"plasma new (?!@)\S+", read(os.path.join(sandbox.PLASMA, "examples", "AGENT-SYSTEM.md")))
    check("examples/AGENT-SYSTEM.md names no `plasma new` that exits 2", not gone, gone)
    check("git does not ignore docs/agent-guide.md", not git_ignored("docs/agent-guide.md"))
    check("control: git ignores credentials/token.json (git_ignored can say yes)", git_ignored("credentials/token.json"))

    print("%d checks, %d failed" % (n_checks[0], len(failures)))
    sandbox.cleanup(bool(failures))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
