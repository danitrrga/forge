#!/usr/bin/env python3
"""scripts/dev/dryrun_cmp.py, when the dry-run changed and the pull request does not quote the changed lines: the failure says how to fix it.

CI's "Linux dry-run unchanged" job used to print one `NOT NAMED in the pull request: <line>` per line and stop, so a part that changed the
dry-run on purpose went through a code round to learn that the fix is the pull request's body. Now the output first asks whether the change is
on purpose (not on purpose: the fix is the code that changed the lines; on purpose: the pull request body), names the label
(`dryrun-change`, not asked again of a labelled pull request), prints the exact lines between two markers ready to copy, and says to push
again (the job reads the label and body from the event, a re-run sees the old ones).

The revisions are stood in for by two fake dry-run outputs (dryrun_cmp.outputs replaced), so the check runs in well under a second; the real
build of the toy world is dryrun_cmp.py --self-test. Red first, against the code before the change:
  FAIL unquoted: output says nothing about `dryrun-change`
  FAIL unquoted: the changed lines are not printed ready to copy between the markers: None
  FAIL unquoted: output does not say the fix is the pull request body
  FAIL unquoted: output does not say to push again
  FAIL no label: the changed lines are not printed ready to copy between the markers: None
  FAIL no label: output does not say the fix is the pull request body
  FAIL no label: output does not say to push again
  7 failure(s)
Round 1 review (S1/G1): the text must not say outright that the fix is not code (an unintended change is fixed in the code), must not ask a
labelled pull request for the label again, and names the event the job reads (`synchronize`). Red first, against the text of the first round:
  FAIL labelled, unquoted: output does not name the event the job reads (pull_request synchronize)
  FAIL labelled, unquoted: output says 'this is not a code change' unconditionally
  FAIL labelled, unquoted: tells a labelled pull request to add the label
  FAIL labelled, unquoted: does not say the pull request is already labelled
  FAIL no label: output does not name the event the job reads (pull_request synchronize)
  FAIL no label: output says 'this is not a code change' unconditionally
  FAIL no label: does not say that an unintended change is fixed in the code that changed these lines
  28 check(s), 7 failure(s)
Round 1 review (G2): the copy block is exactly the changed lines, and a partly quoted body gets only the missing ones. These cases passed
on the code at hand; their negative control is the mutation `how_to_fix(missing)` -> `how_to_fix(changed_lines(a, b))`, seen failing:
  FAIL partly quoted (the added line is in the body): exit 1, copy block [<both lines>], want 1 and only [<the old line>]
  FAIL partly quoted (the removed line is in the body): exit 1, copy block [<both lines>], want 1 and only [<the new line>]
Round 1 review (R1): the diff keeps its direction (the base's line is `-`, the head's `+`). Its negative control is the mutation that swaps
the two sides of the unified diff in `compare`, seen failing:
  FAIL the diff does not show the base's line as removed and the head's as added
Controls (must stay green: the help appears only when there is something to fix): a body that quotes every changed line exits 0 and prints no copy block.
"""
import contextlib
import importlib.util
import io
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
spec = importlib.util.spec_from_file_location("dryrun_cmp", os.path.join(os.path.dirname(HERE), "scripts", "dev", "dryrun_cmp.py"))
dryrun_cmp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dryrun_cmp)

failures = []
checks = [0]  # how many things this file looked at: zero would be a failure
ADDED = "would write <plasma>/.mcp.json (new server example)"
GONE = "would write <plasma>/.mcp.json (old server example)"


def fake(lines):
    """What dryrun_cmp.outputs returns: each step's text and `exit 0`, with `lines` in `plasma sync`."""
    body = "\n".join(["== toy =="] + lines) + "\nexit 0\n"
    return {"plasma sync": body.encode(), "plasma skills": b"nothing to do\nexit 0\n"}


def run(body, base, head):
    """(exit code, output) of dryrun_cmp.run with the fake outputs; `body` None is a pull request without the label."""
    outs = iter([base, head])
    real = dryrun_cmp.outputs
    dryrun_cmp.outputs = lambda *a, **k: next(outs)
    path = None
    try:
        if body is not None:
            fd, path = tempfile.mkstemp(suffix=".txt")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(body)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = dryrun_cmp.run("BASE", "HEAD", path)
        return rc, buf.getvalue()
    finally:
        dryrun_cmp.outputs = real
        if path:
            os.unlink(path)


def copy_block(out):
    """The lines printed between the two markers, or None when there are no markers."""
    lines = out.splitlines()
    try:
        a = next(i for i, l in enumerate(lines) if "copy from here" in l)
        b = next(i for i, l in enumerate(lines) if i > a and "to here" in l)
    except StopIteration:
        return None
    return lines[a + 1:b]


def expect(ok, message):
    checks[0] += 1
    if not ok:
        failures.append(message)


def check(label, rc, out, labelled):
    """The failure of a pull request that changed the dry-run and does not quote every changed line, in the words it must use."""
    expect(rc == 1, "%s: exit %d, want 1" % (label, rc))
    expect("dryrun-change" in out, "%s: output says nothing about `dryrun-change`" % label)
    block = copy_block(out)
    expect(block is not None and ADDED in block and GONE in block,
           "%s: the changed lines are not printed ready to copy between the markers: %r" % (label, block))
    expect(not block or all(l and l == l.strip() for l in block), "%s: the copy block holds a blank or padded line: %r" % (label, block))
    expect("pull request body" in out or "pull request's body" in out, "%s: output does not say the fix is the pull request body" % label)
    expect("push again" in out, "%s: output does not say to push again" % label)
    expect("synchronize" in out, "%s: output does not name the event the job reads (pull_request synchronize)" % label)
    # Round 1 review (S1/G1): the text never says outright that the change is not code, whatever caused it.
    expect("this is not a code change" not in out, "%s: output says 'this is not a code change' unconditionally" % label)
    if labelled:
        # The job passes --named-in only for a labelled pull request: do not tell the reader to add the label again.
        expect("give the pull request the label" not in out, "%s: tells a labelled pull request to add the label" % label)
        expect("already labelled" in out, "%s: does not say the pull request is already labelled" % label)
    else:
        expect("give the pull request the label" in out, "%s: does not say to add the label" % label)
        expect("not on purpose" in out.lower() and "the code that changed" in out,
               "%s: does not say that an unintended change is fixed in the code that changed these lines" % label)


base, head = fake(["   " + GONE]), fake(["   " + ADDED])
rc, out = run("a body that quotes nothing", base, head)
check("labelled, unquoted", rc, out, True)
expect("NOT NAMED in the pull request: " + ADDED in out, "labelled, unquoted: the NOT NAMED line is gone")  # the per-line report stays
rc, out = run(None, base, head)
check("no label", rc, out, False)

# The copy block is exactly the changed lines (a sorted list: no more, no fewer), and a body that quotes some of them gets only the rest.
rc, out = run("a body that quotes nothing", base, head)
expect(copy_block(out) == sorted([ADDED, GONE]), "unquoted: the copy block is %r, want exactly the changed lines %r" % (copy_block(out), sorted([ADDED, GONE])))
rc, out = run("quoted so far:\n%s\n" % ADDED, base, head)
expect(rc == 1 and copy_block(out) == [GONE],
       "partly quoted (the added line is in the body): exit %d, copy block %r, want 1 and only [%r]" % (rc, copy_block(out), GONE))
expect("NOT NAMED in the pull request: " + GONE in out and "NOT NAMED in the pull request: " + ADDED not in out,
       "partly quoted: the NOT NAMED lines are not exactly the missing one")
rc, out = run("quoted so far:\n%s\n" % GONE, base, head)
expect(rc == 1 and copy_block(out) == [ADDED],
       "partly quoted (the removed line is in the body): exit %d, copy block %r, want 1 and only [%r]" % (rc, copy_block(out), ADDED))
# The diff keeps its direction: the line the base printed is removed (`-`), the head's is added (`+`).
rc, out = run("a body that quotes nothing", base, head)
expect("-   " + GONE in out and "+   " + ADDED in out, "the diff does not show the base's line as removed and the head's as added")

# Controls: nothing to fix, no help.
rc, out = run("quoted:\n%s\n%s\n" % (ADDED, GONE), base, head)
expect(rc == 0 and copy_block(out) is None, "quoted body: exit %d with a copy block %r, want 0 and none" % (rc, copy_block(out)))
rc, out = run(None, base, base)
expect(rc == 0 and "dryrun-change" not in out, "no difference: exit %d, output mentions dryrun-change, want 0 and silence" % rc)

for f in failures:
    print("FAIL " + f)
print("%d check(s), %d failure(s)" % (checks[0], len(failures)))
sys.exit(1 if failures or not checks[0] else 0)
