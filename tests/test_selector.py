#!/usr/bin/env python3
"""plasma/selector.py and plasma/render.py: the key selector, a list moved with the arrows and toggled with space.
Tested on its own: `Selector.press` (a state machine fed key
names) and `run` refusing a stream that is not a terminal.

Written first and run against a tree without plasma/selector.py: "ImportError: cannot import name 'render' from 'plasma'"
(the whole file stops at its first import). Negative controls on the finished code, each mutation put back afterwards; the message each one made this
file print is in the commit message:
  (b) a cancel that returns what changed         -> "esc returned changes = ..."
plus a window of one row that loses the cursor, a run that does not refuse without a tty, and a render that paints."""
import contextlib
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from plasma import render  # noqa: E402
from plasma import selector  # noqa: E402

failures = []


def want(label, got, expected):
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def two_sections():
    return [("Skills", [("skill:a", "a", True), ("skill:b", "b", False)]),
            ("Servers", [("server:x", "x", False), ("server:y", "y", True)])]


def many(n=30):
    return [("Skills", [("skill:%02d" % i, "row%02d" % i, False) for i in range(n)])]


def feed(sel, names):
    for name in names:
        sel.press(name)
    return sel


def marked(lines):
    """The labels of the rows the drawing marks with the cursor."""
    return [l.split()[-1] for l in lines if l.startswith(render.CURSOR)]


# (a) the recorded keys over two sections: the two rows changed, nothing else.
RECORDED = ["down", "space", "down", "space", "enter"]
want("(a) run with recorded keys returns the two changed rows",
     selector.run(two_sections(), keys=RECORDED), {"skill:b": True, "server:x": True})
sel = feed(selector.Selector(two_sections()), RECORDED)
want("(a) press: finished and not cancelled", (sel.finished, sel.cancelled), (True, False))
want("(a) a row toggled twice is not a change",
     selector.run(two_sections(), keys=["space", "space", "enter"]), {})
want("(a) space on an on row turns it off",
     selector.run(two_sections(), keys=["space", "enter"]), {"skill:a": False})
want("(a) up at the first row and down at the last stay put",
     feed(selector.Selector(two_sections()), ["up", "up"]).cursor, 0)
want("(a) down past the end stays on the last row",
     feed(selector.Selector(two_sections()), ["down"] * 9).cursor, 3)
want("(a) an unknown key changes nothing and does not finish",
     (feed(selector.Selector(two_sections()), ["other", "x"]).finished,), (False,))
want("(a) keys that run out before Enter are a cancel",
     selector.run(two_sections(), keys=["down", "space"]), None)
want("(a) no rows: nothing to choose, no change", selector.run([("Empty", [])], keys=["enter"]), {})
try:
    selector.Selector([("A", [("k", "one", True)]), ("B", [("k", "two", False)])])
    failures.append("a duplicate row id was accepted")
except ValueError:
    pass

# (b) esc and ctrl-c return nothing, whatever was toggled before.
for name in ("esc", "ctrl-c"):
    got = selector.run(two_sections(), keys=["down", "space", name])
    want("%s returned changes" % name, got, None)
    sel = feed(selector.Selector(two_sections()), ["down", "space", name])
    want("%s: press finishes as a cancel" % name, (sel.finished, sel.cancelled, sel.result()), (True, True, None))
sel = feed(selector.Selector(two_sections()), ["esc", "down", "space", "enter"])
want("keys after the end are ignored", (sel.cancelled, sel.result()), (True, None))

# (e) a long list scrolls: 30 rows, a window of 10.
sel = selector.Selector(many(), window=10)
for _ in range(12):
    sel.press("down")
lines = render.lines(sel.visible())
want("rendered %d rows, window is 10" % len(lines), len(lines) <= 10, True)
want("(e) after twelve down, row 12 is the marked one", marked(lines), ["row12"])
sel = feed(sel, ["up"] * 12)
lines = render.lines(sel.visible())
want("(e) back at the top: the section's title and row 0 are shown", (lines[0], marked(lines)), ("Skills", ["row00"]))
want("(e) the end of the list: the last row marked, still 10 rows",
     (len(render.lines(feed(selector.Selector(many(), window=10), ["down"] * 40).visible())),
      marked(render.lines(feed(selector.Selector(many(), window=10), ["down"] * 40).visible()))), (10, ["row29"]))
want("(e) a list that fits is drawn whole: 2 titles and 4 rows",
     len(render.lines(selector.Selector(two_sections(), window=10).visible())), 6)

# A window smaller than three rows still shows the cursor's row, walking down the whole list and back up.
for window in (1, 2):
    sel = selector.Selector(two_sections(), window=window)
    for step, name in enumerate(["down"] * 3 + ["up"] * 3):
        lines = render.lines(sel.visible())
        want("window %d, step %d: cursor row shown, at most %d lines" % (window, step, window),
             (len(marked(lines)), len(lines) <= window), (1, True))
        sel.press(name)

# The default look: the terminal's own colours and plain marks, no escape sequence at all.
every = render.lines(selector.Selector(two_sections()).visible()) + [render.hint()]
want("render: no escape sequence in a drawing", [l for l in every if "\x1b" in l], [])
want("render: on and off marks",
     (any("[x] a" in l for l in every), any("[ ] b" in l for l in every)), (True, True))

# Not a terminal: one line, no change, no traceback. The stand-in lets a system without termios reach the check of the terminal.
had, selector.termios = selector.termios, selector.termios or True
r, w = os.pipe()
err = io.StringIO()
try:
    with os.fdopen(r, "rb", buffering=0) as pin, os.fdopen(w, "wb", buffering=0) as pout, contextlib.redirect_stderr(err):
        got = selector.run(two_sections(), stdin=pin, stdout=pout)
except Exception as e:  # noqa: BLE001
    got, err = "raised %r" % e, io.StringIO()
want("no tty: run returns no change instead of raising", got, None)
want("no tty: one line that points at the flags", (err.getvalue().count("\n"), "flags" in err.getvalue()), (1, True))
err = io.StringIO()
with contextlib.redirect_stderr(err):
    got = selector.run(two_sections(), stdin=io.StringIO(""), stdout=io.StringIO())
want("no tty: objects without a file descriptor are refused too", (got, err.getvalue().count("\n")), (None, 1))

# A system without termios (Windows): the terminal is not what is missing, and the line says so. Seen failing: "no termios: run
# raises the line that says the list is not made for this system, and prints nothing = (False, False, 'plasma: this list is not made ...')".
err, selector.termios = io.StringIO(), None
try:
    with contextlib.redirect_stderr(err):
        got = selector.run(two_sections(), stdin=io.StringIO(""), stdout=io.StringIO())
except Exception as e:  # noqa: BLE001
    got = "%s: %s" % (type(e).__name__, e)
finally:
    selector.termios = had
want("no termios: run raises the line that says the list is not made for this system, and prints nothing",
     (str(got).startswith("NotMade: "), "not made for Windows yet" in str(got), err.getvalue()), (True, True, ""))

for msg in failures:
    print("FAIL", msg)
print("%d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
