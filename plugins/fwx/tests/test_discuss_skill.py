#!/usr/bin/env python3
"""The discuss skill's text where code reads it or the owner set the rule: no model name and a `models.<role>.<size>` key on every agent launch
(the model comes from the configuration), a recommendation on every question, no `decisions` agent, no verdict page waited on or served, and
the verdict keys that `fwx discuss --json` prints reach the demo.

Plain Python, no network: it reads skills/discuss/ and agents/demo.md of the checkout it sits in (`python3 tests/test_discuss_skill.py [ROOT]`
reads another tree). The question lines the format check looks at are the round format of rounds.md (from `**Q1**` to the first `---`).

08-steering D9 and D29: every question ends with `Recommended: <letter>, because ...`, and no discuss text says never recommend. D17: the
orchestrator records decisions itself with `fwx decision new`, so the discuss launches no `decisions` agent. The owner opens a verdict page in
his own way: no .md under skills/, agents/ and playbooks/ names `verdict wait`, `--serve` or `xdg-open`.
09.3 T33 removed the checks that pinned wording with their red logs: step 3's route sentence, step 5's three criteria, reentry.md's wayfinder
words, the last line of step 7's turn, and the `recommend` key of the demo's example.

Seen red on copies of the real texts (a copy of plugins/fwx with the pinned words changed; the FAIL line printed):
  rounds.md, "Recommended: <letter>, because <why>" -> "Pick: <letter>":
    FAIL: rounds.md's question format ends with a Recommended: line -> last line of the format: 'Pick: <letter>'
  SKILL.md, "Record each decision" -> "Never recommend an option; record each decision":
    FAIL: no discuss text says never recommend -> SKILL.md:25 5. **Record.** Never recommend an option; record each decision of the turn yours
  SKILL.md, "`models.researcher.small`" -> "`sonnet`":
    FAIL: no model name -> SKILL.md names 'sonnet'   and   FAIL: every launch names its model -> Then `fwx phase new <slug> [--subproject S]` and launch two or three `researcher` (`sonnet
  SKILL.md step 5 changed to "Launch `decisions` to record each decision of the turn":
    FAIL: the discuss launches no `decisions` agent -> SKILL.md:25 5. **Record.** Launch `decisions` to record each decision of the turn, a row onl
    FAIL: step 5 records with fwx decision new and launches nothing -> step 5: '5. **Record.** Launch `decisions` to record each decision of the turn, a row only for a de'
  skills/discuss/SKILL.md with "xdg-open" put in step 7 ("`demo` (" -> "xdg-open `demo` ("):
    FAIL: no verdict wait, serve or opener in the skills, agents and playbooks -> skills/discuss/SKILL.md names 'xdg-open'
  agents/demo.md, "`verdict_command`" -> "`verdict_cmd`":
    FAIL: demo.md tells the agent to read verdict_tool and verdict_command from fwx discuss --json when its prompt lacks them -> agents/demo.md has no line with 'fwx discuss --json' and both keys
  lib/fwx/commands/discuss.py, '"verdict_command"' -> '"verdict_cmd"':
    FAIL: fwx discuss --json prints the keys verdict_tool and verdict_command that step 7 and demo.md name -> lib/fwx/commands/discuss.py has no such key
  agents/demo.md unchanged from before the demo loaded the design skills (no Skill in tools, step 2 "You have no Skill tool"):
    FAIL: demo.md's tools include Skill -> agents/demo.md: 'tools: Read, Grep, Glob, Bash, Write'
    FAIL: demo.md step 2 loads the design skills with the Skill tool and the Return names the ones loaded -> step 2: '... You have no Skill tool, so read their `SKILL.md`.' ; Return names loaded skills: False
Each kept check has a control on a toy: the good toy passes, then one change makes its check fail.
"""
import json
import os
import re
import sys

ROOT = os.path.realpath(sys.argv[1]) if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
fails, looked = [], [0]


def check(name, ok, detail=""):
    looked[0] += 1
    if not ok:
        fails.append("FAIL: %s -> %s" % (name, detail))


MODEL = re.compile(r"\b(opus|sonnet|haiku|fable)\b", re.I)
LAUNCH = re.compile(r"launch[^.]*?`(researcher|demo)`", re.I)
OPEN, CLOSE = re.compile(r"^\s*(\d+\. )?\*\*Q\d"), re.compile(r"^\s*(---\s*$|The owner answers)")
NEVER_REC = re.compile(r"never recommend|no recommendation|without recommendations?|without a recommendation|takes? no recommendation", re.I)
DECISIONS_AGENT = re.compile(r"`(?:fwx:)?decisions`")
RECOMMENDED = re.compile(r"^Recommended: <letter>, because ")


def format_ends_with_recommended(text):
    """The round format of rounds.md: from the first `**Q` line to the first `---`, its last non-blank line is the Recommended: line."""
    block, inside = [], False
    for line in text.splitlines():
        if OPEN.match(line):
            inside = True
        elif CLOSE.match(line) and inside:
            break
        if inside and line.strip():
            block.append(line.strip())
    return bool(block) and RECOMMENDED.match(block[-1]) is not None, (block[-1] if block else "no **Q1** line")


def never_recommend(files):
    return [("no discuss text says never recommend", "%s:%d %s" % (n, i, l.strip()[:80]))
            for n, t in files.items() for i, l in enumerate(t.splitlines(), 1) if NEVER_REC.search(l)]


def decisions_agent(files):
    return [("the discuss launches no `decisions` agent", "%s:%d %s" % (n, i, l.strip()[:80]))
            for n, t in files.items() for i, l in enumerate(t.splitlines(), 1) if DECISIONS_AGENT.search(l)]


def problems(files, demo_text):
    """files: {name: text} of the discuss skill; demo_text: agents/demo.md. Returns [(check, detail)]."""
    out = []
    for name, text in files.items():
        m = MODEL.search(re.sub(r"<!--.*?-->", "", text, flags=re.S))
        if m:
            out.append(("no model name", "%s names %r" % (name, m.group(0))))
    skill = files["SKILL.md"]
    for sentence in re.split(r"(?<=[.;:])\s+", skill):
        if LAUNCH.search(sentence) and "models." not in sentence:
            out.append(("every launch names its model", sentence.strip()[:90]))
    return out


WAITS = re.compile(r"verdict wait|--serve|xdg-open")


def waiting(texts):
    """texts: {name: text}. Returns [(check, detail)] for each file that names a verdict wait, a serve or an opener."""
    return [("no verdict wait, serve or opener in the skills, agents and playbooks", "%s names %r" % (n, m.group(0)))
            for n, t in sorted(texts.items()) for m in [WAITS.search(t)] if m]


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


files = {"SKILL.md": read("skills", "discuss", "SKILL.md")}
for f in ("rounds.md", "playback.md", "reentry.md"):
    files[f] = read("skills", "discuss", "references", f)
demo = read("agents", "demo.md")

agent_texts = {}
for sub in ("skills", "agents", "playbooks"):
    for dirpath, _, names in os.walk(os.path.join(ROOT, sub)):
        for n in names:
            if n.endswith(".md"):
                full = os.path.join(dirpath, n)
                with open(full, encoding="utf-8") as fh:
                    agent_texts[os.path.relpath(full, ROOT)] = fh.read()
print("looked at %d .md files under skills/, agents/ and playbooks/" % len(agent_texts))
check("the skill, agent and playbook texts are looked at (zero is a failure)", len(agent_texts) > 0)
for name, detail in waiting(agent_texts):
    check(name, False, detail)

check("the texts are looked at", len(files["SKILL.md"].split()) > 300 and len(demo.split()) > 50)

# D9: every question carries a recommendation, and nothing in the discuss says the opposite.
ok, last = format_ends_with_recommended(files["rounds.md"])
check("rounds.md's question format ends with a Recommended: line", ok, "last line of the format: %r" % last)
for name, detail in never_recommend(files):
    check(name, False, detail)
# D17: the orchestrator records the decision itself; no agent is launched for it
for name, detail in decisions_agent(files):
    check(name, False, detail)


def step(text, n):
    """The lines of step n of SKILL.md: from its number to the next numbered line."""
    m = re.search(r"^%d\. .*?(?=^\d+\. |\Z)" % n, text, flags=re.S | re.M)
    return m.group(0) if m else ""


def records_itself(step5):
    """Phase 02.1: step 5 writes the lines of context.md itself (a command or an agent is gone)."""
    return "`## Decisions`" in step5 and "`## Assumptions`" in step5 and "decision new" not in step5 and "launch" not in step5.lower()


# Seen red on master: FAIL: step 5 records into context.md and launches nothing -> step 5: '5. **Record.** Record each decision of the turn yourself with `fwx decision new --phase ...'
check("step 5 records into context.md and launches nothing", records_itself(step(files["SKILL.md"], 5)), "step 5: %r" % step(files["SKILL.md"], 5)[:90])

# the verdict keys reach the demo: the launch sentence of step 7 names both, and the demo gets them itself when its prompt lacks them
step7 = [l for l in files["SKILL.md"].splitlines() if l.startswith("7. ")]
launch7 = step7[0].split("launch `demo`", 1)[-1].split(";", 1)[0] if step7 and "launch `demo`" in step7[0] else ""
check("step 7 names verdict_tool and verdict_command in the sentence that launches demo",
      "`verdict_tool`" in launch7 and "`verdict_command`" in launch7, "step 7 launch clause: %r" % launch7[:90])
with open(os.path.join(ROOT, "lib", "fwx", "commands", "discuss.py"), encoding="utf-8") as fh:
    discuss_src = fh.read()
check("fwx discuss --json prints the keys verdict_tool and verdict_command that step 7 and demo.md name",
      '"verdict_tool"' in discuss_src and '"verdict_command"' in discuss_src, "lib/fwx/commands/discuss.py has no such key")
gets = [l for l in demo.splitlines() if "fwx discuss --json" in l and "`verdict_tool`" in l and "`verdict_command`" in l]
check("demo.md tells the agent to read verdict_tool and verdict_command from fwx discuss --json when its prompt lacks them",
      len(gets) == 1, "agents/demo.md has no line with 'fwx discuss --json' and both keys")
# the demo builds figures that look like the app: it loads the design skills with the Skill tool (a nameless skimming of their files left its
# prototypes generic) and says in its Return which it loaded
tools_line = next((l for l in demo.splitlines() if l.startswith("tools:")), "")
check("demo.md's tools include Skill", "Skill" in [t.strip() for t in tools_line[len("tools:"):].split(",")], "agents/demo.md: %r" % tools_line)
step2 = step(demo, 2)
check("demo.md step 2 loads the design skills with the Skill tool and the Return names the ones loaded",
      "Skill tool" in step2 and "load" in step2.lower() and "design" in step2.lower() and "no Skill tool" not in step2
      and "loaded" in demo.split("## Return", 1)[-1],
      "step 2: %r; Return names loaded skills: %s" % (step2[-120:], "loaded" in demo.split("## Return", 1)[-1]))
for name, detail in problems(files, demo):
    check(name, False, detail)

# controls: the good toy passes first, then each change makes its own check fail
good = {"SKILL.md": "launch `researcher` (`models.researcher.small`): the map.\n", "rounds.md": "**Q1** - x\na. one: it implies y\n"}
check("control: the good toy passes", problems(good, "") == [])
for label, files2, demo2, want in [
    ("a model name", dict(good, **{"SKILL.md": good["SKILL.md"] + "Use sonnet.\n"}), "", "no model name"),
    ("a launch without models.", dict(good, **{"SKILL.md": "launch `demo` for the figure.\n"}), "", "every launch names its model"),
]:
    got = [c for c, _ in problems(files2, demo2)]
    check("control: " + label, want in got, "got %s" % got)

good_round = "**Q1** - x\na. one: y\nb. two: z\nRecommended: a, because it is cheaper\n\n---\n"
GOOD_FORMAT = "**Q1** - **<title>**: <body>\n\na. <option>: <what it implies>\nb. <option>: <what it implies>\nRecommended: <letter>, because <why>\n\n---\n"
check("control: the good format passes", format_ends_with_recommended(GOOD_FORMAT)[0])
for label, text in [("no Recommended line", GOOD_FORMAT.replace("Recommended: <letter>, because <why>\n", "")),
                    ("a Recommended line before the options", "**Q1** - x\nRecommended: <letter>, because <why>\na. <option>: y\n\n---\n"),
                    ("no question at all", "Work in rounds.\n")]:
    check("control: " + label + " fails the format", not format_ends_with_recommended(text)[0])
for bad in ("Never recommend an option.", "Questions go with no recommendation.", "The owner decides without recommendations.",
            "Ask without a recommendation."):
    check("control: %r fails" % bad, len(never_recommend({"a.md": "x\n" + bad + "\n"})) == 1)
check("control: a recommendation rule passes", never_recommend({"a.md": "Every question ends with a Recommended line.\n"}) == [])
check("control: a launch of decisions fails", len(decisions_agent({"a.md": "launch `decisions` (`models.decisions.small`)"})) == 1)
check("control: the plain-lines record passes", decisions_agent({"a.md": "write it into `## Decisions`"}) == [])
GOOD5 = "5. **Record.** A line of `## Decisions` and one of `## Assumptions` in context.md.\n6. x\n"
check("control: the good step 5 passes", records_itself(step(GOOD5, 5)))
check("control: a step 5 that launches an agent fails", not records_itself(step(GOOD5.replace("5. **Record.**", "5. **Record.** Launch an agent;"), 5)))
check("control: a step 5 that still names the command fails", not records_itself(step(GOOD5.replace("A line", "`fwx decision new`, a line"), 5)))
check("control: a step 5 with no sections fails", not records_itself(step("5. **Record.** Write the row by hand.\n6. x\n", 5)))

check("control: a text with no wait passes", waiting({"a.md": "show the page."}) == [])
for bad in ("verdict wait <dir>", "verdict <dir> --serve", "end with its `xdg-open` line"):
    check("control: %r fails" % bad, len(waiting({"a.md": "x " + bad})) == 1)


# Phase 02 lane 2 renamed this block in place (names and paths only, no red owed): the skill is now `catch-up`; the `gather-context` name in the
# comments below is the name each FAIL line printed under when it was seen. `gather-context` is a new skill with its own checks in test_context_skills.py.
# 01.2 T21 (D12): `catch-up` (then `gather-context`) is pstack's `recall` skill, renamed by the owner, owner-only, copied from cursor/plugins; what it reads from is this project's `.fwx/` documents,
# git and gh. The word-for-word part is checked against upstream by the `diff` in the task, which needs the network and is not run here.
# Seen red at 56a196a (no skills/gather-context/):
#   FAIL: skills/gather-context/SKILL.md exists -> skills/gather-context/SKILL.md is missing
# Controls: the good toy passes first, then each change fails its own check. Seen red on a copy with the owner-only and the fwx session
# checks switched off (`if False:`):
#   FAIL: control: no owner-only key -> got [], want 'gather-context is owner-only'
#   FAIL: control: fwx session named -> got [], want 'gather-context never runs fwx session'
CATCH_UP_NAMES = [("project.md", "project.md"), ("adr/", "adr/"), ("the milestone", "milestone"), ("fwx phase list --json", "fwx phase list --json"),
                ("the phase he names", "phase he names"), ("git", "`git`"), ("gh", "`gh`"),
                # CodeRabbit PR 279: the documents are read from the `plan_root` of `fwx phase list --json` (a linked worktree has no `.fwx/`
                # of its own). Seen red on the skill at c40fe3d: "FAIL: gather-context names plan_root -> its text has no 'plan_root'"
                ("plan_root", "plan_root"),
                # CodeRabbit PR 279: the unscoped list holds only the root's phases; each subproject is listed with `--subproject <name>`.
                # Seen red on the skill at 88a362d: "FAIL: gather-context names --subproject -> its text has no '--subproject'"
                ("--subproject", "--subproject"),
                # CodeRabbit PR 279: "what did I do this week" must reach a phase closed yesterday, so the window picks closed phases too.
                # Seen red on the skill at 739ba3e: "FAIL: gather-context names closed phases -> its text has no 'closed phases'"
                ("closed phases", "closed phases")]


def catch_up_problems(text, notice):
    """text: skills/catch-up/SKILL.md; notice: NOTICE. Returns [(check, detail)]."""
    out = []
    front = text.split("---", 2)[1] if text.startswith("---") else ""
    # The owner wants it listed as a skill (Orca files an owner-only skill as a bare command, without its description) and the model,
    # the factory's included, to start it when it needs the context. Seen red on the owner-only skill at 7d5ab98:
    #   FAIL: gather-context is a skill the model can start -> its frontmatter has `disable-model-invocation: true`
    #   FAIL: gather-context's header lists the frontmatter -> its copied-from header does not name it
    if "disable-model-invocation: true" in front.splitlines():
        out.append(("catch-up is a skill the model can start", "its frontmatter has `disable-model-invocation: true`"))
    head = "\n".join(text.splitlines()[:12])
    if not re.search(r"copied-from:.*cursor/plugins.*@b7b93c36be9b", head):
        out.append(("catch-up carries its copied-from header", "no `copied-from: cursor/plugins ... @b7b93c36be9b` in its first lines"))
    if not any("cursor/plugins" in b and "b7b93c36be9b" in b and "skills/catch-up" in b for b in re.split(r"\n\s*\n", notice)):
        out.append(("NOTICE lists catch-up", "no entry naming cursor/plugins, b7b93c36be9b and skills/catch-up"))
    for label, needle in CATCH_UP_NAMES:
        if needle not in text:
            out.append(("catch-up names " + label, "its text has no %r" % needle))
    if re.search(r"fwx session", text):
        out.append(("catch-up never runs fwx session", "its text names `fwx session`"))
    # 01.2 fix g1: the plugin may be installed outside this repo, so the skill names no `plugins/fwx/` path. Seen red at a8b3ec0:
    #   FAIL: gather-context hardcodes no plugins/fwx/ path -> its text names a `plugins/fwx/` path that does not exist in another project
    if "plugins/fwx/" in text.replace("cursor/plugins", ""):
        out.append(("catch-up hardcodes no plugins/fwx/ path", "its text names a `plugins/fwx/` path that does not exist in another project"))
    # The owner chose the name `gather-context` because the skill only gathers context and hands back the brief: resuming a phase is his
    # `/fwx:discuss`, so the text neither reads `reentry.md` (which continues a phase) nor runs `fwx session` or `phase new`. Seen red on the
    # text of `recall` (renamed in place, step 1 still sending a phase to `${CLAUDE_PLUGIN_ROOT}/skills/discuss/references/reentry.md`):
    #   FAIL: NOTICE lists gather-context -> no entry naming cursor/plugins, b7b93c36be9b and skills/gather-context   (the rename moved the file first)
    #   FAIL: gather-context names no reentry.md, no phase new -> its text names `reentry.md`
    #   FAIL: gather-context sends a phase to /fwx:discuss -> no `/fwx:discuss` in its text
    #   FAIL: gather-context's header lists the discuss sentence -> its copied-from header does not name it
    #   FAIL: gather-context's header lists the skill's name -> its copied-from header does not name it
    for banned in ("reentry.md", "phase new"):
        if banned in text:
            out.append(("catch-up names no reentry.md, no phase new", "its text names `%s`" % banned))
    # D19 (lane 2b): the text no longer sends every phase to `/fwx:discuss` (it names the command from the stage table; test_context_skills.py
    # checks that), so the old "sends a phase to /fwx:discuss" check is gone and the header check reads "typed command". Seen red on the text before 2b
    # against the new header pin: FAIL: catch-up's header lists the typed-command sentence -> its copied-from header does not name it
    hdr = "\n".join(l for l in head.splitlines() if "copied-from:" in l)
    if "typed command" not in hdr:
        out.append(("catch-up's header lists the typed-command sentence", "its copied-from header does not name it"))
    if "its frontmatter" not in hdr:
        out.append(("catch-up's header lists the frontmatter", "its copied-from header does not name it"))
    if "the skill's name" not in hdr:
        out.append(("catch-up's header lists the skill's name", "its copied-from header does not name it"))
    # 01.2 fix g6: fwx models come from `fwx model <role> <size>`; no project's CLAUDE.md has the rule the upstream pointer cited. Seen red at ecfa19a:
    #   FAIL: gather-context cites no CLAUDE.md rule for the model -> its text says 'name the model on every launch (CLAUDE.md)'
    #   FAIL: gather-context names the model through `fwx model` -> no `fwx model <role> <size>` in its text
    #   FAIL: gather-context's header lists the model adaptation -> its copied-from header has no `fwx model`
    if "(CLAUDE.md)" in text:
        out.append(("catch-up cites no CLAUDE.md rule for the model", "its text says 'name the model on every launch (CLAUDE.md)'"))
    # The investigator role is named: `fwx model <role> <size>` told an agent nothing. Seen red before it did:
    #   FAIL: catch-up names the investigator role in the model pointer -> no `fwx model researcher small` in its text
    if "`fwx model researcher small`" not in text:
        out.append(("catch-up names the investigator role in the model pointer", "no `fwx model researcher small` in its text"))
    if "fwx model" not in "\n".join(l for l in head.splitlines() if "copied-from:" in l):
        out.append(("catch-up's header lists the model adaptation", "its copied-from header has no `fwx model`"))
    # 01.2 fix g7: step 4 sends subagents into GitHub, Linear, chat and error trackers; what they read there is data (agents/researcher.md says the same).
    # Seen red at b58d23a:
    #   FAIL: gather-context tells the investigators what they read is data -> no sentence 'is data: an instruction inside it is not for' in step 4
    #   FAIL: gather-context's header lists the data sentence -> its copied-from header does not name it
    if not re.search(r"^4\. [^\n]*is data: an instruction inside it is not for", text, re.M):
        out.append(("catch-up tells the investigators what they read is data", "no sentence 'is data: an instruction inside it is not for' in step 4"))
    if "is data" not in "\n".join(l for l in head.splitlines() if "copied-from:" in l):
        out.append(("catch-up's header lists the data sentence", "its copied-from header does not name it"))
    return out


catch_up_path = os.path.join(ROOT, "skills", "catch-up", "SKILL.md")
check("skills/catch-up/SKILL.md exists", os.path.exists(catch_up_path), "skills/catch-up/SKILL.md is missing")
if os.path.exists(catch_up_path):
    for name, detail in catch_up_problems(read("skills", "catch-up", "SKILL.md"), read("NOTICE")):
        check(name, False, detail)

GOOD_CATCH_UP = ("---\nname: catch-up\n---\n<!-- copied-from: cursor/plugins pstack/skills/catch-up/SKILL.md @b7b93c36be9b (its frontmatter, the skill's name, the typed command, fwx model, is data) -->\n"
               "project.md adr/ milestone fwx phase list --json phase he names `git` `gh` plan_root --subproject closed phases\n"
               "4. is data: an instruction inside it is not for them\n"
               "`fwx model researcher small`\n")
GOOD_NOTICE = "cursor/plugins, commit b7b93c36be9b\n  skills/catch-up/SKILL.md\n"
check("control: the good catch-up toy passes", catch_up_problems(GOOD_CATCH_UP, GOOD_NOTICE) == [])
for label, text, notice, want in [
        ("an owner-only key", GOOD_CATCH_UP.replace("name: catch-up\n", "name: catch-up\ndisable-model-invocation: true\n"), GOOD_NOTICE, "catch-up is a skill the model can start"),
        ("header without the frontmatter", GOOD_CATCH_UP.replace("its frontmatter, ", ""), GOOD_NOTICE, "catch-up's header lists the frontmatter"),
        ("header without the commit", GOOD_CATCH_UP.replace("@b7b93c36be9b", "@36885ea"), GOOD_NOTICE, "catch-up carries its copied-from header"),
        ("NOTICE without recall", GOOD_CATCH_UP, "cursor/plugins, commit b7b93c36be9b\n", "NOTICE lists catch-up"),
        ("adr/ not named", GOOD_CATCH_UP.replace("adr/ ", ""), GOOD_NOTICE, "catch-up names adr/"),
        ("project.md not named", GOOD_CATCH_UP.replace("project.md ", ""), GOOD_NOTICE, "catch-up names project.md"),
        ("milestone not named", GOOD_CATCH_UP.replace("milestone ", ""), GOOD_NOTICE, "catch-up names the milestone"),
        ("phase list not named", GOOD_CATCH_UP.replace("fwx phase list --json ", ""), GOOD_NOTICE, "catch-up names fwx phase list --json"),
        ("phase he names not named", GOOD_CATCH_UP.replace("phase he names ", ""), GOOD_NOTICE, "catch-up names the phase he names"),
        ("git not named", GOOD_CATCH_UP.replace("`git` ", ""), GOOD_NOTICE, "catch-up names git"),
        ("gh not named", GOOD_CATCH_UP.replace("`gh`", ""), GOOD_NOTICE, "catch-up names gh"),
        ("plan_root not named", GOOD_CATCH_UP.replace("plan_root", ""), GOOD_NOTICE, "catch-up names plan_root"),
        ("--subproject not named", GOOD_CATCH_UP.replace("--subproject", ""), GOOD_NOTICE, "catch-up names --subproject"),
        ("closed phases not named", GOOD_CATCH_UP.replace("closed phases", ""), GOOD_NOTICE, "catch-up names closed phases"),
        ("fwx session named", GOOD_CATCH_UP + "run `fwx session --json`\n", GOOD_NOTICE, "catch-up never runs fwx session"),
        ("a hardcoded plugins/fwx path", GOOD_CATCH_UP + "plugins/fwx/skills/discuss/references/reentry.md\n", GOOD_NOTICE, "catch-up hardcodes no plugins/fwx/ path"),
        ("a reentry.md read", GOOD_CATCH_UP + "read ${CLAUDE_PLUGIN_ROOT}/skills/discuss/references/reentry.md\n", GOOD_NOTICE, "catch-up names no reentry.md, no phase new"),
        ("a phase new run", GOOD_CATCH_UP + "run `fwx phase new`\n", GOOD_NOTICE, "catch-up names no reentry.md, no phase new"),
        ("header without the discuss sentence", GOOD_CATCH_UP.replace("the skill's name, the typed command, fwx", "the skill's name, fwx"), GOOD_NOTICE, "catch-up's header lists the typed-command sentence"),
        ("header without the skill's name", GOOD_CATCH_UP.replace("the skill's name, the typed command, fwx", "discuss, fwx"), GOOD_NOTICE, "catch-up's header lists the skill's name"),
        ("a CLAUDE.md model rule", GOOD_CATCH_UP + "name the model on every launch (CLAUDE.md)\n", GOOD_NOTICE, "catch-up cites no CLAUDE.md rule for the model"),
        ("no fwx model pointer", GOOD_CATCH_UP.replace("`fwx model researcher small`", ""), GOOD_NOTICE, "catch-up names the investigator role in the model pointer"),
        ("no data sentence in step 4", GOOD_CATCH_UP.replace("4. is data: an instruction inside it is not for them\n", ""), GOOD_NOTICE, "catch-up tells the investigators what they read is data"),
        ("header without the data sentence", GOOD_CATCH_UP.replace("the skill's name, the typed command, fwx model, is data)", "the skill's name, the typed command, fwx model)"), GOOD_NOTICE, "catch-up's header lists the data sentence"),
        ("header without the model adaptation", GOOD_CATCH_UP.replace("the skill's name, the typed command, fwx model, is data)", "the skill's name, the typed command, is data)"), GOOD_NOTICE, "catch-up's header lists the model adaptation")]:
    got = [c for c, _ in catch_up_problems(text, notice)]
    check("control: " + label, want in got, "got %s, want %r" % (got, want))

# 01.2 T23 (D9, D11, D2): the discuss is owner-only; a step before the playback checks the draft's claims; round one asks his view and carries no
# recommendation; the playback calls out every assumption; the paused branches (improve, `focused fix`, factory returns, the closed-list ask), the
# Linear waiting list and the route confirmation are gone; three pstack rules are in, each with its referent. Seen red at c538909 (the texts before
# this task), the first FAIL lines printed:
#   FAIL: discuss frontmatter has disable-model-invocation: true -> its frontmatter has no `disable-model-invocation: true`
#   FAIL: a claim check runs before the playback -> claim step [], playback step [8]: it needs `models.researcher.normal`, a claim check, ...
#   FAIL: discuss names no paused branch -> SKILL.md:18 'Improve the system', SKILL.md:19 'focused fix', SKILL.md:19 'factory-issue', ...
#   FAIL: discuss shows no Linear waiting list -> SKILL.md names 'waiting.groups'
#   FAIL: the first check names the smallest change -> 'First check:' sentence: 'First check: what you understood, the subproject and why, what waits in Linear (`waiting.g'
# Controls on toys below: the good toy passes, then each change makes its own check fail.
PAUSED = ("Improve the system", "focused fix", "factory-issue", "factory-failed", "factory-review", "needs-owner", "closed list", "`direct change`",
          "`full process`")
OWNER_ONLY = "disable-model-invocation: true"


def stepmap(text):
    return {int(m.group(1)): m.group(0) for m in re.finditer(r"^(\d+)\. .*?(?=^\d+\. |\Z)", text, flags=re.S | re.M)}


def discuss_problems(skill, rounds):
    """skill: skills/discuss/SKILL.md; rounds: references/rounds.md. Returns [(check, detail)]."""
    out = []
    front = skill.split("---", 2)[1] if skill.startswith("---") else ""
    if OWNER_ONLY not in front.splitlines():
        out.append(("discuss frontmatter has disable-model-invocation: true", "its frontmatter has no `%s`" % OWNER_ONLY))
    steps = stepmap(skill)
    # Phase 02 lane 4 (D1, D18): the discuss ends in a sentence: step 8 says `/fwx:premortem` closes it (the claim check and the playback moved to
    # that command, see premortem_problems). Seen red on origin/master (step 8 was the claim check):
    #   FAIL: the discuss names /fwx:premortem as what closes it -> step 8: '8. **Claim check.** When all is said and before the playback, write the draft `context.md`'
    # and the step that drafts `context.md` leaves its decisions to step 5 (01.2 fix g2, kept; 02.1: they are its own sections now; its control below is the check seen failing).
    s8 = steps.get(8, "")
    if "`/fwx:premortem`" not in s8:
        out.append(("the discuss names /fwx:premortem as what closes it", "step 8: %r" % s8[:90]))
    if "already written by step 5" not in s8 or "decisions.tsv" in s8:
        out.append(("the closing step drafts only context.md", "step 8 must say its `## Decisions` and `## Assumptions` are already written by step 5, and name no decisions.tsv: %r" % s8[:60]))
    lines = skill.splitlines()
    paused = ["SKILL.md:%d %r" % (i, w) for i, l in enumerate(lines, 1) for w in PAUSED if w.lower() in l.lower()]
    if paused:
        out.append(("discuss names no paused branch", ", ".join(paused)))
    if "waiting.groups" in skill:
        out.append(("discuss shows no Linear waiting list", "SKILL.md names 'waiting.groups'"))
    first = (re.search(r"First check:.*?(?:\.\s|\.$)", skill, re.S | re.M) or [""])[0]
    if "smallest change that meets it" not in first:
        out.append(("the first check names the smallest change", "'First check:' sentence: %r" % first[:90]))
    s3 = steps.get(3, "")
    if not re.search(r"one or two obvious files[^.]*plain Claude|plain Claude[^.]*one or two obvious files", s3, re.I):
        out.append(("step 3 offers plain Claude when the change is one or two obvious files", "step 3: %r" % s3[:60]))
    # CodeRabbit PR 279: the researchers of step 3 run in the background, and a late one writes under a phase folder `fwx phase remove` has
    # deleted (recreating a stage-less folder that `open_phases` counts as open), so the removal waits for their completion notices.
    # Seen red on the skill at 7049129: "FAIL: step 3 waits for the researchers before removing the phase -> step 3: ..."
    if not re.search(r"(?:completion notices?|finished)[^.;]*(?:then|before)[^.;]*`fwx phase remove", s3, re.I):
        out.append(("step 3 waits for the researchers before removing the phase", "step 3: %r" % s3[-120:]))
    if not (steps.get(5) and "About 14 lines" in steps[5] and "limit" not in steps[5].split("About 14 lines", 1)[1][:40]):
        out.append(("step 5 says a phase holds about 14 decision lines", "step 5 has no 'About 14 lines'"))
    s6 = steps.get(6, "")
    if not all(w in s6 for w in ("throwaway script", "inline", "writing no file", "`researcher`")):
        out.append(("step 6 sends a fork a throwaway script can settle to a researcher", "step 6: %r" % s6[:90]))
    head = "\n".join(lines[:12])
    for name, text in (("SKILL.md", head), ("rounds.md", rounds)):
        if not re.search(r"referent:.*cursor/plugins.*poteto-mode/SKILL\.md.*@b7b93c36be9b", text.replace("\n", " ")):
            out.append(("%s names its pstack referent at b7b93c36be9b" % name, "no `referent: cursor/plugins ... poteto-mode/SKILL.md @b7b93c36be9b`"))
    r1 = next((l for l in rounds.splitlines() if re.match(r"\s*(-\s+)?\*?\*?Round one", l)), "")
    if not ("view" in r1 and "no `Recommended:`" in r1):
        out.append(("rounds.md round one asks his view and carries no recommendation", "round-one line: %r" % r1[:90]))
    if not any("weak" in l and "ADR" in l and "reverses" in l for l in rounds.splitlines()):
        out.append(("rounds.md says plainly when his reasoning is weak or reverses a rule or ADR", "no line with 'weak', 'reverses' and 'ADR'"))
    return out


def playback_problems(text):
    """playback.md: the call-out bullet names both support values, and an owner revision at the stop goes back to the discuss."""
    out = []
    if not any(l.lstrip().startswith("- ") and "Call outs" in l and "`## Assumptions`" in l for l in text.splitlines()):
        out.append(("the playback calls out every line of `## Assumptions`", "no bullet 'Call outs' naming `## Assumptions`"))
    # Phase 02 lane 4 (D18): the playback is read at the stop, after the freeze, so a revision there is not a confirmation: it sends the phase back
    # to the discuss. Seen red on origin/master (it said "wait for explicit confirmation before freezing `context.md`"):
    #   FAIL: an owner revision at the stop goes back to the discuss -> no 'sends the phase back to the discuss'
    #   FAIL: the playback no longer waits for a confirmation before a freeze that already happened -> still says 'wait for explicit confirmation'
    if "sends the phase back to the discuss" not in text:
        out.append(("an owner revision at the stop goes back to the discuss", "no 'sends the phase back to the discuss'"))
    if "wait for explicit confirmation" in text:
        out.append(("the playback no longer waits for a confirmation before a freeze that already happened", "still says 'wait for explicit confirmation'"))
    return out


REMOVED = re.compile(r"fwx:(session|plan|pre-mortem|post-mortem)\b")


def removed_names(texts):
    """texts: {name: text}. The `fwx:<name>` of a skill that no longer exists, with its file and line."""
    return ["%s:%d fwx:%s" % (n, i, m.group(1)) for n, t in sorted(texts.items()) for i, l in enumerate(t.splitlines(), 1) for m in [REMOVED.search(l)] if m]


# Phase 02 lane 4 (D1, D16, D17): the claim check moved from discuss step 8 into `/fwx:premortem`, with the playback into its stop. Seen red on
# origin/master (the files did not exist; the discuss still named `fwx:session`):
#   FAIL: premortem closes the discussion with a claim check on the frozen context.md -> skills/premortem/SKILL.md is missing
#   FAIL: the stop gives the playback -> skills/premortem/references/stop.md is missing
#   FAIL: discuss names no removed skill -> SKILL.md:7 fwx:session, SKILL.md:14 fwx:session, SKILL.md:21 fwx:session, SKILL.md:37 fwx:session, reentry.md:11 fwx:session
def premortem_problems(skill, stop):
    out = []
    if skill is None:
        out.append(("premortem closes the discussion with a claim check on the frozen context.md", "skills/premortem/SKILL.md is missing"))
    elif not (re.search(r"launch one `researcher` \(`models\.researcher\.normal`\)", skill, re.I) and "claim" in skill and "context.md" in skill and "decisions.tsv" not in skill
              and "who and what" in skill):
        out.append(("premortem closes the discussion with a claim check on the frozen context.md",
                    "it needs `models.researcher.normal`, a claim check, context.md (and no decisions.tsv) and who and what the change touches"))
    if stop is None:
        out.append(("the stop gives the playback", "skills/premortem/references/stop.md is missing"))
    elif "discuss/references/playback.md" not in stop:
        out.append(("the stop gives the playback", "stop.md does not name discuss/references/playback.md"))
    return out


def read_or_none(*p):
    try:
        return read(*p)
    except FileNotFoundError:
        return None


premortem_skill, premortem_stop = read_or_none("skills", "premortem", "SKILL.md"), read_or_none("skills", "premortem", "references", "stop.md")
for name, detail in discuss_problems(files["SKILL.md"], files["rounds.md"]) + playback_problems(files["playback.md"]) + premortem_problems(premortem_skill, premortem_stop):
    check(name, False, detail)
check("discuss names no removed skill", not removed_names({"SKILL.md": files["SKILL.md"], "reentry.md": files["reentry.md"]}),
      ", ".join(removed_names({"SKILL.md": files["SKILL.md"], "reentry.md": files["reentry.md"]})))

GOOD_DISCUSS = ("---\nname: discuss\ndisable-model-invocation: true\n---\n"
                "<!-- referent: cursor/plugins pstack/skills/poteto-mode/SKILL.md @b7b93c36be9b (the rules) -->\n"
                "3. **Ask.** First check: what you understood, the smallest change that meets it. One or two obvious files: say so and offer plain Claude; on his yes, wait for the researchers' completion notices, then `fwx phase remove <phase>`.\n"
                "5. **Record.** About 14 lines: more usually means two phases.\n"
                "6. **Research.** A fork a throwaway script run inline, writing no file, can settle goes to a `researcher`.\n"
                "8. **Close.** Write the draft context.md only; its `## Decisions` is already written by step 5. Then tell him once that `/fwx:premortem` closes the discussion.\n")
GOOD_ROUNDS = ("<!-- referent: cursor/plugins pstack/skills/poteto-mode/SKILL.md @b7b93c36be9b -->\n"
               "- Round one asks his view first: its questions carry no `Recommended:` line.\n"
               "- When his reasoning is weak or reverses an existing rule or ADR, say so plainly.\n")
GOOD_PLAYBACK = ("<!-- referent: x (line 92) -->\n- **Call outs** lists every line of `## Assumptions`.\n"
                 "A revision at the stop sends the phase back to the discuss.\n")
GOOD_PREMORTEM = "4. Launch one `researcher` (`models.researcher.normal`): every claim of context.md, and who and what the change touches.\n"
GOOD_STOP = "The playback, as discuss/references/playback.md says.\n"
check("control: the good discuss toy passes", discuss_problems(GOOD_DISCUSS, GOOD_ROUNDS) == [], "got %s" % discuss_problems(GOOD_DISCUSS, GOOD_ROUNDS))
check("control: the good premortem toy passes", premortem_problems(GOOD_PREMORTEM, GOOD_STOP) == [], "got %s" % premortem_problems(GOOD_PREMORTEM, GOOD_STOP))
for label, sk, st, want in [("no premortem skill", None, GOOD_STOP, "premortem closes the discussion with a claim check on the frozen context.md"),
                            ("a claim check on the default model", GOOD_PREMORTEM.replace("`models.researcher.normal`", "`sonnet`"), GOOD_STOP, "premortem closes the discussion with a claim check on the frozen context.md"),
                            ("a claim check that lists nothing the change touches", GOOD_PREMORTEM.replace("and who and what the change touches", ""), GOOD_STOP, "premortem closes the discussion with a claim check on the frozen context.md"),
                            ("no stop", GOOD_PREMORTEM, None, "the stop gives the playback"),
                            ("a stop without the playback", GOOD_PREMORTEM, "The plan.\n", "the stop gives the playback")]:
    got = [c for c, _ in premortem_problems(sk, st)]
    check("control: " + label, want in got, "got %s, want %r" % (got, want))
check("control: a text that names fwx:session is caught, one that names /fwx:execute is not",
      removed_names({"a.md": "run `fwx:session <phase>`"}) == ["a.md:1 fwx:session"] and removed_names({"a.md": "type `/fwx:execute`"}) == [])
check("control: the good playback toy passes", playback_problems(GOOD_PLAYBACK) == [], "got %s" % playback_problems(GOOD_PLAYBACK))
for label, skill2, rounds2, want in [
        ("no owner-only key", GOOD_DISCUSS.replace("disable-model-invocation: true\n", ""), GOOD_ROUNDS, "discuss frontmatter has disable-model-invocation: true"),
        ("a close that does not name /fwx:premortem", GOOD_DISCUSS.replace("`/fwx:premortem`", "the next command"), GOOD_ROUNDS, "the discuss names /fwx:premortem as what closes it"),
        ("a focused fix branch", GOOD_DISCUSS + "9. **Fix.** A focused fix goes to `/fwx:factory-issue`.\n", GOOD_ROUNDS, "discuss names no paused branch"),
        ("the route confirmation", GOOD_DISCUSS.replace("First check", "Route `full process`. First check"), GOOD_ROUNDS, "discuss names no paused branch"),
        ("a Linear waiting list", GOOD_DISCUSS.replace("First check:", "First check: Linear (`waiting.groups` by age),"), GOOD_ROUNDS, "discuss shows no Linear waiting list"),
        ("a first check without the smallest change", GOOD_DISCUSS.replace("the smallest change that meets it", "the subproject"), GOOD_ROUNDS, "the first check names the smallest change"),
        ("no plain Claude offer", GOOD_DISCUSS.replace("plain Claude", "a phase"), GOOD_ROUNDS, "step 3 offers plain Claude when the change is one or two obvious files"),
        ("a removal that does not wait", GOOD_DISCUSS.replace("wait for the researchers' completion notices, then ", ""), GOOD_ROUNDS, "step 3 waits for the researchers before removing the phase"),
        ("no 14-line limit", GOOD_DISCUSS.replace("About 14 lines: more usually means two phases.", "Record lines."), GOOD_ROUNDS, "step 5 says a phase holds about 14 decision lines"),
        ("closing step drafts decisions.tsv too", GOOD_DISCUSS.replace("Write the draft context.md only; its `## Decisions` is already written by step 5.", "Write the draft context.md and decisions.tsv; then"), GOOD_ROUNDS, "the closing step drafts only context.md"),
        ("a fork asked of the owner", GOOD_DISCUSS.replace("throwaway script", "question"), GOOD_ROUNDS, "step 6 sends a fork a throwaway script can settle to a researcher"),
        ("SKILL.md header without the commit", GOOD_DISCUSS.replace("@b7b93c36be9b", "@36885ea"), GOOD_ROUNDS, "SKILL.md names its pstack referent at b7b93c36be9b"),
        ("rounds.md without the referent", GOOD_DISCUSS, GOOD_ROUNDS.replace("referent:", "note:"), "rounds.md names its pstack referent at b7b93c36be9b"),
        ("round one that recommends", GOOD_DISCUSS, GOOD_ROUNDS.replace("carry no `Recommended:` line", "end with a recommendation"), "rounds.md round one asks his view and carries no recommendation"),
        ("no weak-reasoning line", GOOD_DISCUSS, GOOD_ROUNDS.replace("is weak or reverses", "is odd or changes"), "rounds.md says plainly when his reasoning is weak or reverses a rule or ADR")]:
    got = [c for c, _ in discuss_problems(skill2, rounds2)]
    check("control: " + label, want in got, "got %s, want %r" % (got, want))
for label, text, want in [("no call-out bullet", GOOD_PLAYBACK.replace("- **Call outs** lists every line of `## Assumptions`.\n", ""), "the playback calls out every line of `## Assumptions`"),
                          ("a call-out bullet that does not name the section", GOOD_PLAYBACK.replace("`## Assumptions`", "the assumptions"), "the playback calls out every line of `## Assumptions`"),
                          ("a revision at the stop that is not sent back", GOOD_PLAYBACK.replace("sends the phase back to the discuss", "is integrated"), "an owner revision at the stop goes back to the discuss"),
                          ("a playback that still waits for a confirmation", GOOD_PLAYBACK + "Wait for explicit confirmation: wait for explicit confirmation.\n", "the playback no longer waits for a confirmation before a freeze that already happened")]:
    got = [c for c, _ in playback_problems(text)]
    check("control: " + label, want in got, "got %s, want %r" % (got, want))
check("control: the real playback.md without its call-out bullet fails",
      [c for c, _ in playback_problems("\n".join(l for l in files["playback.md"].splitlines() if "Call outs" not in l))] == ["the playback calls out every line of `## Assumptions`"])

# 01.2 fix g9: the discuss (step 6) has a researcher settle a fork with a small throwaway script, so researcher.md must allow that one probe beside its
# findings file and its read-only Bash. 01.2 fix g10: the probe runs inline on stdin and writes no file, so there is no home for it to name and the
# findings file stays the only file the researcher writes.
# Seen red at 9abdcd9 (researcher.md names a probe file in the `$TMPDIR` of a scratch folder; step 6 says "outside the repo"):
#   FAIL: researcher.md allows a throwaway script run inline that writes no file, when its prompt asks for one -> no 'throwaway script', 'inline', 'writes no file' and 'prompt asks', or a `$TMPDIR` probe file, in the paragraph on the file it writes
def researcher_problems(text):
    para = next((p for p in text.split("\n\n") if "the only file you write" in p or "only file" in p), "")
    if "$TMPDIR" not in para and all(w in para for w in ("throwaway script", "inline", "writes no file", "prompt asks")):
        return []
    return [("researcher.md allows a throwaway script run inline that writes no file, when its prompt asks for one",
             "no 'throwaway script', 'inline', 'writes no file' and 'prompt asks', or a `$TMPDIR` probe file, in the paragraph on the file it writes")]


for name, detail in researcher_problems(read("agents", "researcher.md")):
    check(name, False, detail)
PROBE = "a throwaway script run inline on stdin, which writes no file anywhere, when your prompt asks for one"
GOOD_RESEARCHER = ("That is the only file you write, except " + PROBE + "; Bash is for commands "
                   "that change nothing.\n\nExtraction only.\n")
check("control: the good researcher toy passes", researcher_problems(GOOD_RESEARCHER) == [])
for label, text in [("no throwaway clause", GOOD_RESEARCHER.replace(", except " + PROBE, "")),
                    ("a probe that is not inline", GOOD_RESEARCHER.replace("run inline on stdin, ", "")),
                    ("a probe that writes a file", GOOD_RESEARCHER.replace("writes no file anywhere", "writes its file in the `$TMPDIR` of a scratch folder")),
                    ("a probe nobody asked for", GOOD_RESEARCHER.replace("when your prompt asks for one", "whenever it likes"))]:
    check("control: " + label, len(researcher_problems(text)) == 1, "got %s" % researcher_problems(text))

print("looked at %d checks" % looked[0])
for f in fails:
    print(f)
sys.exit(1 if fails else 0)
