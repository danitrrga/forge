#!/usr/bin/env python3
"""The settled prototype's plumbing and the words the brief points at (02 lane 6, D6 D20 D21): templates/settled-page.html (a manifest that parses, a
`frame=1` mode, a `hashchange` listener), the `## Settle` section of agents/demo.md, the `## A UI task` section of agents/executor.md, and the
`none:` waiver in templates/phase/context.md. The executor's brief itself is tested in test_wave_brief.py.

Plain Python, no network: reads the checkout it sits in (`python3 tests/test_prototype_text.py [ROOT]` reads another tree). Each pin has a control
on a copy of the text with the pinned thing changed.

Review fix (the old demo.md said "Check each state at each width yourself"):
  FAIL: demo.md has a Settle section naming the manifest, frame mode, the Orca capture and the chat folder -> 'each state at each width' in '## Settle'

Lane 6b (the discuss, the planner, the UI review and the close text), seen red on the tree before it:
  FAIL: discuss step 7 settles a UI screen by his yes in chat and shows small things inline -> no 'demo/settled' in step 7; no 'orca-visual' in step 7; no 'his yes' in step 7; no 'none:' in step 7; 'No UI choice is closed in chat' in step 7
  FAIL: planner.md sends a UI screen with no settled page back to the discuss, one criterion per settled page -> no 'back-to-discuss' in '## UI and review'; no 'pixel-level' in '## UI and review'; no 'none:' in '## UI and review'
  FAIL: ui-review.md updates the settled page when a drift fix is rejected -> no 'settled page' in ui-review.md; no 'a `redo` changes no page' in ui-review.md
  FAIL: premortem/SKILL.md carries the D14 sentence (no settled page, no close) -> no 'does not waive it' in premortem/SKILL.md (seen red by changing that phrase in premortem/SKILL.md to 'waives it'; the sentence is already there from PR 299, so the pin is green on the tree)

Seen red on the tree before the lane (no shell, no Settle, no UI section, no waiver):
  FAIL: templates/settled-page.html is there and has its manifest, frame mode and state listener -> templates/settled-page.html is missing
  FAIL: demo.md has a Settle section naming the manifest, frame mode, the Orca capture and the chat folder -> no '## Settle'
  FAIL: executor.md says what a UI task is held to -> no '## A UI task'
Lane 6b review (the texts taught `none: <his words>`, brief.py parses `none: <screen>: <his words>`), red on the tree before the fix:
  FAIL: the four texts teach the waiver in the form brief.py parses (none: <screen>: <his words>) -> discuss step 7 has a bare 'none:' near 'none: <his words>' ...; planner.md has a bare 'none:' ...; premortem/SKILL.md has a bare 'none:' ...; context.md has a bare 'none: <the owner'...

  FAIL: ui-review.md re-settles the page only after he answered 'revert it?' -> step 3 launches `demo` before step 4 asks 'revert it?'; no 'launch `demo`' with his keep in step 5

Seen red on the tree before the lane (continued):
  FAIL: the context.md template names the none: waiver -> no 'none:' under '## Approved UI'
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


def read(*p):
    try:
        with open(os.path.join(ROOT, *p), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def section(text, heading):
    m = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(heading), text, re.S | re.M)
    return m.group(1) if m else None


def shell_problems(html):
    """[detail]: what the shell lacks."""
    if html is None:
        return ["templates/settled-page.html is missing"]
    m = re.search(r'<script type="application/json" id="settled-manifest">(.*?)</script>', html, re.S)
    try:
        manifest = json.loads(m.group(1))
        ok = bool(manifest["states"][0]["id"]) and all(isinstance(w["w"], int) and isinstance(w["h"], int) for w in manifest["widths"]) and manifest["widths"]
    except (AttributeError, KeyError, IndexError, TypeError, ValueError):
        return ["no settled-manifest that parses as JSON with a state and widths {w, h}"]
    return ([] if ok else ["settled-manifest has no state or no width"]) + ["no '%s'" % w for w in ("frame", "hashchange", "settled:state") if w not in html]


def words_problems(text, heading, words, banned=()):
    body = section(text, heading) if text else None
    if body is None:
        return ["no '## %s'" % heading]
    return ["no '%s' in '## %s'" % (w, heading) for w in words if w not in body] + ["'%s' in '## %s'" % (w, heading) for w in banned if w in body]


DEMO = ("settled-manifest", "?frame=1", "orca screenshot", "ORCA_CHAT_SCRATCH_DIR", "orca-chat-visuals")
DEMO_BANNED = ("every state at every width", "each state at each width")  # captures are taken on demand, not n x m at settle (the ruling)
EXECUTOR = ("pixel-level", "assumptions", "could_not_run", "status: question", "not a pixel diff")


def context_problems(text):
    body = section(text, "Approved UI") if text else None
    return [] if body and "none:" in body else ["no 'none:' under '## Approved UI'"]


def step(text, n):
    m = re.search(r"^%d\. (.*?)(?=^\d+\. |\Z)" % n, text or "", re.S | re.M)
    return m.group(1) if m else None


def step_problems(text, n, words, banned=()):
    body = step(text, n)
    if body is None:
        return ["no step %d" % n]
    return ["no '%s' in step %d" % (w, n) for w in words if w not in body] + ["'%s' in step %d" % (w, n) for w in banned if w in body]


def plain_problems(text, label, words):
    if text is None:
        return ["%s is missing" % label]
    return ["no '%s' in %s" % (w, label) for w in words if w not in text]


STEP7 = ("demo/settled", "orca-visual", "his yes", "none: <screen>: <his words>")
STEP7_BANNED = ("No UI choice is closed in chat",)  # a settled page and a small thing are settled by his yes in chat (the ruling)
PLANNER = ("back-to-discuss", "pixel-level", "none: <screen>: <his words>")
D14 = ("settled page listed under `## Approved UI`", "does not waive it", "none: <screen>: <his words>")

def uireview_order_problems(text):
    """The page is re-settled only after he answered 'revert it?' (step 5, on his keep), never while recording (step 3): the asking comes first."""
    if text is None:
        return ["ui-review.md is missing"]
    return (["step 3 launches `demo` before step 4 asks 'revert it?'"] if "launch `demo`" in (step(text, 3) or "") else []) + \
           (["no 'launch `demo`' with his keep in step 5"] if not all(w in (step(text, 5) or "") for w in ("launch `demo`", "keep")) else [])


UIREVIEW = ("settled page", "not_defect", "`redo` changes no page")

sys.path.insert(0, os.path.join(ROOT, "lib"))
from fwx.execute.brief import WAIVER  # noqa: E402  the code that reads the waiver: the texts must teach what it parses

WAIVER_FORM = re.compile(r"none: <screen>: <[^>]+>")


def waiver_problems(text, label):
    """Every `none:` of the text is the full form `none: <screen>: <his words>`, and that form, filled in, is what brief.py's WAIVER accepts."""
    if text is None:
        return ["%s is missing" % label]
    bare = [m.start() for m in re.finditer("none:", text) if not WAIVER_FORM.match(text, m.start())]
    forms = WAIVER_FORM.findall(text)
    out = ["%s has a bare 'none:' near %r" % (label, text[i:i + 30]) for i in bare]
    if not forms:
        out.append("%s has no 'none: <screen>: <words>' form" % label)
    for f in forms:
        line = re.sub(r"<screen>", "home", f, count=1)
        line = re.sub(r"<[^>]+>$", "no prototype needed", line)
        if not WAIVER.match(line):
            out.append("%s: %r does not parse as a waiver (%r)" % (label, f, line))
    return out


for name, got in (("templates/settled-page.html is there and has its manifest, frame mode and state listener", shell_problems(read("templates", "settled-page.html"))),
                  ("demo.md has a Settle section naming the manifest, frame mode, the Orca capture and the chat folder", words_problems(read("agents", "demo.md"), "Settle", DEMO, DEMO_BANNED)),
                  ("executor.md says what a UI task is held to", words_problems(read("agents", "executor.md"), "A UI task", EXECUTOR)),
                  ("the context.md template names the none: waiver", context_problems(read("templates", "phase", "context.md"))),
                  ("discuss step 7 settles a UI screen by his yes in chat and shows small things inline", step_problems(read("skills", "discuss", "SKILL.md"), 7, STEP7, STEP7_BANNED)),
                  ("planner.md sends a UI screen with no settled page back to the discuss, one criterion per settled page", words_problems(read("agents", "planner.md"), "UI and review", PLANNER)),
                  ("ui-review.md updates the settled page when a drift fix is rejected", plain_problems(read("skills", "execute", "references", "ui-review.md"), "ui-review.md", UIREVIEW)),
                  ("the four texts teach the waiver in the form brief.py parses (none: <screen>: <his words>)",
                   waiver_problems(step(read("skills", "discuss", "SKILL.md"), 7), "discuss step 7") + waiver_problems(section(read("agents", "planner.md") or "", "UI and review"), "planner.md")
                   + waiver_problems(read("skills", "premortem", "SKILL.md"), "premortem/SKILL.md") + waiver_problems(section(read("templates", "phase", "context.md") or "", "Approved UI"), "context.md")),
                  ("ui-review.md re-settles the page only after he answered 'revert it?'", uireview_order_problems(read("skills", "execute", "references", "ui-review.md"))),
                  ("premortem/SKILL.md carries the D14 sentence (no settled page, no close)", plain_problems(read("skills", "premortem", "SKILL.md"), "premortem/SKILL.md", D14))):
    check(name, not got, "; ".join(got))

# controls: a good toy passes, then each pinned thing changed makes its check fail
GOOD_SHELL = ('<script type="application/json" id="settled-manifest">{"states": [{"id": "a"}], "widths": [{"w": 1, "h": 2}]}</script>'
              '<script>frame; addEventListener("hashchange"); "settled:state"</script>')
check("control: the good shell passes", shell_problems(GOOD_SHELL) == [])
for label, html in (("a manifest that is not JSON", GOOD_SHELL.replace('"states"', "states")), ("no width", GOOD_SHELL.replace('[{"w": 1, "h": 2}]', "[]")),
                    ("no frame mode", GOOD_SHELL.replace("frame;", "")), ("no hashchange listener", GOOD_SHELL.replace("hashchange", "")),
                    ("no manifest at all", "<script></script>")):
    check("control: " + label + " fails the shell check", len(shell_problems(html)) >= 1, "got %s" % shell_problems(html))
GOOD_DEMO = "## Settle\n" + " ".join(DEMO) + "\n## Return\nx\n"
check("control: the good demo toy passes", words_problems(GOOD_DEMO, "Settle", DEMO) == [])
check("control: a demo with no Orca capture fails", words_problems(GOOD_DEMO.replace("orca screenshot", ""), "Settle", DEMO) != [])
check("control: a word that is only outside the section fails", words_problems(GOOD_DEMO.replace("## Return\nx", "## Return\norca screenshot").replace("orca screenshot ", "", 1), "Settle", DEMO) != [])
check("control: a demo that checks each state at each width fails", words_problems(GOOD_DEMO.replace("## Return", "Check each state at each width.\n## Return"), "Settle", DEMO, DEMO_BANNED) != [])
GOOD_EXEC = "## A UI task\n" + " ".join(EXECUTOR) + "\n## Fixing\nx\n"
check("control: the good executor toy passes", words_problems(GOOD_EXEC, "A UI task", EXECUTOR) == [])
check("control: an executor with no honesty clause fails", words_problems(GOOD_EXEC.replace("not a pixel diff", ""), "A UI task", EXECUTOR) != [])
check("control: the good context toy passes", context_problems("## Approved UI\nnone: <his words>\n## Research\nx") == [])
check("control: a context template with no waiver fails", context_problems("## Approved UI\npaths\n## Research\nnone: x") != [])

check("control: the full form passes", waiver_problems("a `none: <screen>: <his words>` line", "x") == [])
check("control: the bare form fails", waiver_problems("a `none: <his words>` line", "x") != [])
check("control: a bare none: next to a full one fails", waiver_problems("no `none:` line; `none: <screen>: <his words>`", "x") != [])
check("control: no waiver at all fails", waiver_problems("nothing", "x") != [])
GOOD_UIR = "3. record it.\n4. ask: revert it?\n5. on his keep, launch `demo` to settle.\n"
check("control: the good ui-review order passes", uireview_order_problems(GOOD_UIR) == [])
check("control: a re-settle in step 3 fails", uireview_order_problems(GOOD_UIR.replace("3. record it.", "3. record it, launch `demo` now.")) != [])
check("control: no re-settle on his keep in step 5 fails", uireview_order_problems(GOOD_UIR.replace("on his keep, ", "")) != [])
GOOD_SKILL = "6. x\n7. **UI.** " + " ".join(STEP7) + "\n8. **Close.** y\n"
check("control: the good discuss toy passes", step_problems(GOOD_SKILL, 7, STEP7, STEP7_BANNED) == [])
check("control: a step 7 with no settle path fails", step_problems(GOOD_SKILL.replace("demo/settled", ""), 7, STEP7, STEP7_BANNED) != [])
check("control: the old 'No UI choice is closed in chat' sentence fails", step_problems(GOOD_SKILL.replace("8.", "No UI choice is closed in chat.\n8."), 7, STEP7, STEP7_BANNED) != [])
check("control: a word that is only in step 8 fails", step_problems(GOOD_SKILL.replace("orca-visual", "").replace("8. **Close.** y", "8. **Close.** orca-visual"), 7, STEP7, STEP7_BANNED) != [])
GOOD_PLAN = "## UI and review\n" + " ".join(PLANNER) + "\n## Not built\nx\n"
check("control: the good planner toy passes", words_problems(GOOD_PLAN, "UI and review", PLANNER) == [])
check("control: a planner with no back-to-discuss fails", words_problems(GOOD_PLAN.replace("back-to-discuss", ""), "UI and review", PLANNER) != [])
check("control: the good ui-review toy passes", plain_problems(" ".join(UIREVIEW), "x", UIREVIEW) == [])
check("control: a ui-review with no settled page fails", plain_problems(" ".join(UIREVIEW).replace("settled page", ""), "x", UIREVIEW) != [])
check("control: a premortem without the waiver sentence fails", plain_problems(" ".join(D14).replace("does not waive it", ""), "x", D14) != [])

print("looked at %d checks" % looked[0])
for f in fails:
    print(f)
sys.exit(1 if fails else 0)
