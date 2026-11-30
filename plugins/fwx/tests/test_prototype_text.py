#!/usr/bin/env python3
"""The settled prototype's plumbing and the words the brief points at (02 lane 6, D6 D20 D21): templates/settled-page.html (a manifest that parses, a
`frame=1` mode, a `hashchange` listener), the `## Settle` section of agents/demo.md, the `## A UI task` section of agents/executor.md, and the
`none:` waiver in templates/phase/context.md. The executor's brief itself is tested in test_wave_brief.py.

Plain Python, no network: reads the checkout it sits in (`python3 tests/test_prototype_text.py [ROOT]` reads another tree). Each pin has a control
on a copy of the text with the pinned thing changed.

Review fix (the old demo.md said "Check each state at each width yourself"):
  FAIL: demo.md has a Settle section naming the manifest, frame mode, the Orca capture and the chat folder -> 'each state at each width' in '## Settle'

Seen red on the tree before the lane (no shell, no Settle, no UI section, no waiver):
  FAIL: templates/settled-page.html is there and has its manifest, frame mode and state listener -> templates/settled-page.html is missing
  FAIL: demo.md has a Settle section naming the manifest, frame mode, the Orca capture and the chat folder -> no '## Settle'
  FAIL: executor.md says what a UI task is held to -> no '## A UI task'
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


for name, got in (("templates/settled-page.html is there and has its manifest, frame mode and state listener", shell_problems(read("templates", "settled-page.html"))),
                  ("demo.md has a Settle section naming the manifest, frame mode, the Orca capture and the chat folder", words_problems(read("agents", "demo.md"), "Settle", DEMO, DEMO_BANNED)),
                  ("executor.md says what a UI task is held to", words_problems(read("agents", "executor.md"), "A UI task", EXECUTOR)),
                  ("the context.md template names the none: waiver", context_problems(read("templates", "phase", "context.md")))):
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

print("looked at %d checks" % looked[0])
for f in fails:
    print(f)
sys.exit(1 if fails else 0)
