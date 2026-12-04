#!/usr/bin/env python3
"""The two context skills of phase 02 lane 2 (D4, D11, D12, D13): `catch-up` (pstack's recall, the owner's "where did I leave off") and the new
`gather-context` (an investigation of the codebase and the whole project around a theme). The recall block that pins catch-up's copied text is
in test_discuss_skill.py (renamed in place); this file holds only the new behaviour.

Plain Python, no network: it reads the checkout it sits in (`python3 tests/test_context_skills.py [ROOT]` reads another tree).

Each check is a pattern the text must hold. Each has a control: the real text with that one pattern cut out must make the check fail
(`need` returns the problem); a control runs only when the real check passed, so a red run prints the real FAIL first.

Seen red on the tree before the change (origin/master 286d487: `skills/gather-context/` was still recall, no `skills/catch-up/`), the lines printed:
  FAIL: skills/catch-up/SKILL.md exists -> missing
  FAIL: skills/gather-context/SKILL.md is the investigation (research/context-) -> no match for 'research/context-'
  FAIL: gather-context always runs the whole-project angle -> no match for 'whole-project angle always runs'
  FAIL: gather-context's brief has a section on where the area sits in the whole project -> no match for 'Where the area sits'
  FAIL: researcher.md says what to do when its prompt names no file -> no match for 'names no file'
  FAIL: discuss step 3 calls fwx:gather-context -> no match for 'fwx:gather-context'
(the catch-up checks that read skills/catch-up/SKILL.md did not run: the file was missing; they were seen red on a copy of the renamed recall
text with the open-issues sentence cut out of step 4, the header and NOTICE:)
  FAIL: catch-up reads the open issues at every run -> no match for 'open issues at every run'
  FAIL: catch-up says what it saw of the tracker -> no match for 'labelled subset only'
  FAIL: catch-up reads GitHub issues and the labelled list when no tracker tool is there -> no match for '`fwx linear list`.*`gh issue list`'
  FAIL: catch-up says a project with no tracker gets no line -> no match for 'no tracker'
  FAIL: catch-up's header lists the open-issues sentence -> no match for 'open-issues sentence'
  FAIL: NOTICE lists the open-issues sentence -> no match for 'open-issues sentence'
"""
import os
import re
import sys

ROOT = os.path.realpath(sys.argv[1]) if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
fails, looked = [], [0]


def check(name, ok, detail=""):
    looked[0] += 1
    if not ok:
        fails.append("FAIL: %s -> %s" % (name, detail))


def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
        return f.read()


def exists(*p):
    return os.path.exists(os.path.join(ROOT, *p))


def need(text, pattern):
    """'' when `pattern` (a regex, case-insensitive) is in text, else the problem."""
    return "" if re.search(pattern, text, re.I | re.S) else "no match for %r" % pattern


def must(name, text, pattern):
    """The check, then its control: the text with the match cut out must fail it."""
    got = need(text, pattern)
    check(name, not got, got)
    if not got:
        check("control: " + name, need(re.sub(pattern, "", text, flags=re.I | re.S), pattern) != "", "the text with the match cut out still passes")


def must_not(name, text, pattern, sample):
    """The text must not match `pattern`; the control: the text plus `sample` (a word the pattern bans) must."""
    m = re.search(pattern, text, re.I)
    check(name, not m, "names %r" % (m.group(0) if m else ""))
    if not m:
        check("control: " + name, bool(re.search(pattern, text + "\n" + sample, re.I)), "the check does not see %r" % sample)


def step(text, n):
    m = re.search(r"^%d\. .*?(?=^\d+\. |\Z)" % n, text, flags=re.S | re.M)
    return m.group(0) if m else ""


def front(text):
    return text.split("---", 2)[1] if text.startswith("---") else ""


def description(text):
    m = re.search(r'^description:\s*"?(.*?)"?\s*$', front(text), re.M)
    return m.group(1) if m else ""


# catch-up: D11 (and the ruling: it says what it saw of the tracker)
check("skills/catch-up/SKILL.md exists", exists("skills", "catch-up", "SKILL.md"), "missing")
catch_up = read("skills", "catch-up", "SKILL.md") if exists("skills", "catch-up", "SKILL.md") else ""
notice = read("NOTICE")
if catch_up:
    head = "\n".join(l for l in catch_up.splitlines()[:12] if "copied-from:" in l)
    s4 = step(catch_up, 4)
    must("catch-up reads the open issues at every run", s4, r"open issues at every run")
    must("catch-up says what it saw of the tracker", s4, r"labelled subset only")
    must("catch-up reads GitHub issues and the labelled list when no tracker tool is there", s4, r"`fwx linear list[^`]*`.*`gh issue list`")
    # Every `fwx linear list` the skill tells an agent to run is one the CLI takes: `list` needs `--label L` or `--waiting`, bare it exits 2.
    # Seen red on master: FAIL: catch-up runs no bare `fwx linear list` (it exits 2): ['`fwx linear list`']
    bare = [c for c in re.findall(r"`fwx linear list[^`]*`", catch_up) if "--label" not in c and "--waiting" not in c]
    check("catch-up runs no bare `fwx linear list` (it exits 2)", re.search(r"`fwx linear list[^`]*`", catch_up) is not None and not bare, repr(bare))
    must("catch-up says a project with no tracker gets no line", s4, r"no tracker")
    must("catch-up's header lists the open-issues sentence", head, r"open-issues sentence")
    entry = next((b for b in re.split(r"\n\s*\n", notice) if "skills/catch-up" in b), "")
    must("NOTICE lists the open-issues sentence", entry, r"open-issues sentence")
    # Review of PR 341: `fwx phase list` lists phases only, so a heal session (work that is not a phase: its plan.md and status.md sit in
    # milestones/vN/heal/NN-slug/ of the milestone) was hidden from the brief. The paragraph naming the documents lists the heal folders, step 3 reads
    # their status.md, and the header and NOTICE declare the passage as adapted. Seen red on the text before (each, then the three declarations):
    #   FAIL: catch-up lists the heal folders among the documents -> no match for 'one folder per heal session[^.]*`plan\.md` and `status\.md`'
    #   FAIL: catch-up step 3 reads the status.md of each heal folder of the current milestone -> no match for ...
    #   FAIL: catch-up's header lists the heal-status sentence -> no match for 'heal-status sentence'
    must("catch-up lists the heal folders among the documents", catch_up, r"one folder per heal session[^.]*`plan\.md` and `status\.md`")
    must("catch-up step 3 reads the status.md of each heal folder of the current milestone", step(catch_up, 3),
         r"`status\.md` of each `heal/NN-slug/` folder.{0,80}current milestone")
    must("catch-up's header lists the heal-status sentence", head, r"heal-status sentence")
    must("NOTICE lists the heal-status sentence", entry, r"heal-status sentence")
    # Review of PR 293: the description is the one passage that decides what each skill is started for, so it names its source (`.fwx/` documents, not chat
    # history) and leaves "before starting or resuming work" to gather-context's trigger; the header and NOTICE declare it as adapted.
    desc = description(catch_up)
    must("catch-up's description reads the `.fwx/` documents", desc, r"`\.fwx/` documents")
    must_not("catch-up's description names no chat history", desc, r"chat history", "from your own chat history")
    must_not("catch-up's description does not claim 'before starting or resuming work'", desc, r"before starting or resuming work", "before starting or resuming work")
    must("catch-up's header lists the frontmatter description", head, r"frontmatter description")
    must("NOTICE lists the frontmatter description", entry, r"frontmatter description")

    # D19 (phase 02 lane 2b): catch-up ends by naming the command to type, read from the stage table, and never runs it. The table lives in
    # playbooks/stage-commands.md (it tells a phase waiting at the stop, stage `postmortem` done, from one still being checked), so catch-up holds no
    # copy: a copy named `/fwx:discuss` for every phase and a fresh session at a finished chain was sent to a command that refuses it. Seen red on the
    # text before (the sentence "Resuming one specific prior phase is the owner's `/fwx:discuss`" and no Next-move line):
    #   FAIL: catch-up's Next move names the command to type from the stage table -> no match for 'stage-commands\.md'
        #   FAIL: catch-up names the command and does not run it -> no match for 'name it and do not run it'
    #   FAIL: catch-up step 1 hands resuming to the owner's typed command -> no match for "owner's typed command"
    #   FAIL: catch-up's header lists the next-command sentence -> no match for 'next-command sentence'
    #   FAIL: NOTICE lists the next-command sentence -> no match for 'next-command sentence'
    nm = re.search(r"^- \*\*Next move\.\*\*.*?(?=^- \*\*|\Z)", catch_up, re.S | re.M)
    nxt = nm.group(0) if nm else ""
    must("catch-up's Next move names the command to type from the stage table", nxt, r"stage-commands\.md")
        # PR 305 review: `finished` alone matched any word; the pattern is the clause that sends a phase waiting at the stop away from the discuss. Seen red with
    # the clause cut from the text: FAIL: catch-up's Next move tells a finished chain (waiting at the stop) from one still being checked -> no match for 'chain is finished.*waiting at the stop'
    must("catch-up's Next move tells a finished chain (waiting at the stop) from one still being checked", nxt, r"chain is finished[^.]*waiting at the stop[^.]*still being checked")
    must("catch-up names the command and does not run it", nxt, r"name it and do not run it")
    must("catch-up step 1 hands resuming to the owner's typed command", step(catch_up, 1), r"owner's typed command")
    must_not("catch-up holds no stage table of its own", nxt, r"/fwx:(?:premortem|execute)", "`planning`: `/fwx:premortem`")
    must("catch-up's header lists the next-command sentence", head, r"next-command sentence")
    must("NOTICE lists the next-command sentence", entry, r"next-command sentence")

# gather-context: the new skill (D4, D12, D13 and the bird's-eye ruling)
check("skills/gather-context/SKILL.md exists", exists("skills", "gather-context", "SKILL.md"), "missing")
gather = read("skills", "gather-context", "SKILL.md") if exists("skills", "gather-context", "SKILL.md") else ""
if gather:
    must("skills/gather-context/SKILL.md is the investigation (research/context-)", gather, r"research/context-")
    for label, pattern in (("fwx model researcher", r"fwx model researcher"), ("Checked", r"\*\*Checked\*\*"), ("Not checked", r"\*\*Not checked\*\*"),
                           ("Forks", r"\*\*Forks\*\*")):
        must("gather-context names " + label, gather, pattern)
    check("gather-context is a skill the model can start", "disable-model-invocation: true" not in front(gather).splitlines(),
          "its frontmatter has `disable-model-invocation: true`")
    must("gather-context always runs the whole-project angle", gather, r"whole-project angle always runs")
    must("gather-context's brief has a section on where the area sits in the whole project", gather, r"Where the area sits")
    s2, s4g, s5 = step(gather, 2), step(gather, 4), step(gather, 5)
    must("gather-context says nothing is written when no phase is bound", s2, r"nothing is written")
    must("gather-context step 4 says what a researcher gets with no phase", s4g, r"no phase")
    must("gather-context step 5 says the brief is built from the replies with no phase", s5, r"no phase")
    for label, pattern in (("fwx session", r"fwx session"), ("phase new", r"phase new"), ("fwx stage", r"fwx stage")):
        must_not("gather-context binds and decides nothing (" + label + ")", gather, pattern, label)
    # D13: the council only through a skill named `council`; no fwx text names a forge path or a member's tool.
    s6 = step(gather, 6)
    # Review of PR 293: the council runs only on a fork the code cannot settle. A step 6 that says "Always call the `council` skill" with "No fork: no council."
    # cut passed every check above; seen red on that mutant of the real text (the fork clause and the no-fork sentence cut, "Always call" put in):
    #   FAIL: gather-context's council runs only on a fork the code cannot settle -> no match for 'fork the code cannot settle'
    #   FAIL: gather-context's council step says no fork, no council -> no match for 'No fork: no council'
    must("gather-context's council runs only on a fork the code cannot settle", s6, r"fork the code cannot settle")
    must("gather-context's council step says no fork, no council", s6, r"No fork: no council")
    must_not("gather-context's council step leaves the wait to the council skill", s6, r"wait idle|go on with the owner", "Do not wait idle")
    must("gather-context's brief lists the Council section", s5, r"\*\*Council\*\*")
    for label, pattern in (("the council skill", r"`council` skill"), ("once per run", r"once per run"), ("a member that did not run", r"did not run"),
                           ("no council skill available", r"not available")):
        must("gather-context's council step names " + label, s6, pattern)
    for word in ("forge", "gemini", "antigravity", "orca", "worker-start"):
        must_not("gather-context names no " + word, gather, r"\b" + word + r"\b", "uses " + word + " here")



def description_problems(d1, d2):
    """d1: catch-up's description; d2: gather-context's. They load into every session: under 700 characters together, and no trigger in both."""
    out = []
    if not (d1 and d2):
        out.append("a description is empty (catch-up %d chars, gather-context %d chars)" % (len(d1), len(d2)))
    if len(d1) + len(d2) >= 700:
        out.append("together %d + %d characters" % (len(d1), len(d2)))
    out += ["gather-context's description has %r" % w for w in ("catch me up", "where did i leave off", "recall", "resume") if w in d2.lower()]
    out += ["catch-up's description has %r" % w for w in ("investigate", "theme") if w in d1.lower()]
    return out


if catch_up and gather:
    got = description_problems(description(catch_up), description(gather))
    check("the two descriptions share no trigger and stay under 700 characters", not got, "; ".join(got))
check("control: the good descriptions toy passes", description_problems("Where did I leave off.", "Investigate a theme.") == [])
for label, d1, d2, want in (("a shared trigger", "Resume the work.", "Investigate; resume later.", "gather-context's description has 'resume'"),
                            ("a gather word in catch-up", "Investigate where I left off.", "Look at a theme.", "catch-up's description has 'investigate'"),
                            ("700 characters", "x" * 400, "y" * 300, "together 400 + 300 characters"),
                            ("an empty description", "", "Investigate.", "a description is empty (catch-up 0 chars, gather-context 12 chars)")):
    got = description_problems(d1, d2)
    check("control: " + label, want in got, "got %s, want %r" % (got, want))

# T5: with no phase bound the researcher has no file to write, so its reply is the report.
researcher = read("agents", "researcher.md")
ret = researcher.split("## Return", 1)[1] if "## Return" in researcher else ""
must("researcher.md says what to do when its prompt names no file", ret, r"names no file")

# T6 (D12): the discuss's step 3 calls the skill for the first pass, so the angle list lives in one place.
discuss = read("skills", "discuss", "SKILL.md")
s3 = step(discuss, 3)
must("discuss step 3 calls fwx:gather-context", s3, r"fwx:gather-context")
# The skill runs inline and waits for its own researchers (its step 4), so step 3 says it hands back its brief and does not say "Do not wait"; the
# removal of a cancelled phase still follows the researchers' end. Seen red on the text before (it said "Do not wait; read its brief after the completion notices"):
#   FAIL: discuss step 3 says gather-context runs inline and hands back its brief -> no match for 'runs inline.*hands back its brief'
must("discuss step 3 says gather-context runs inline and hands back its brief", s3, r"runs inline.*hands back its brief")
check("discuss step 3 does not tell the discuss not to wait for gather-context", "Do not wait" not in s3, "step 3 still says 'Do not wait'")
must("discuss step 3 still waits for the researchers before removing the phase", s3, r"(?:completion notices?|finished).*then.*`fwx phase remove")

print("looked at %d checks" % looked[0])
for f in fails:
    print(f)
sys.exit(1 if fails else 0)
