#!/usr/bin/env python3
"""scripts/dev/dryrun_cmp.py, when the dry-run changed and the pull request does not quote the changed lines: the failure says how to fix it.

CI's "Linux dry-run unchanged" job used to print one `NOT NAMED in the pull request: <line>` per line and stop, so a part that changed the
dry-run on purpose went through a code round to learn that the fix is the pull request's body. Now the output says the fix is the body, names
the label (`dryrun-change`), prints the exact lines between two markers ready to copy, and says to push again (the job reads the
label and body from the event, a re-run sees the old ones).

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
ADDED = "would write <forge>/.mcp.json (new server example)"
GONE = "would write <forge>/.mcp.json (old server example)"


def fake(lines):
    """What dryrun_cmp.outputs returns: each step's text and `exit 0`, with `lines` in `forge sync`."""
    body = "\n".join(["== toy =="] + lines) + "\nexit 0\n"
    return {"forge sync": body.encode(), "forge skills": b"nothing to do\nexit 0\n"}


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


def check(label, rc, out, label_help):
    if rc != 1:
        failures.append("%s: exit %d, want 1" % (label, rc))
    if "dryrun-change" not in out or (label_help and "label" not in out):
        failures.append("%s: output says nothing about `dryrun-change`" % label)
    block = copy_block(out)
    if block is None or ADDED not in block or GONE not in block:
        failures.append("%s: the changed lines are not printed ready to copy between the markers: %r" % (label, block))
    elif any(l != l.strip() or not l for l in block):
        failures.append("%s: the copy block holds a blank or padded line: %r" % (label, block))
    if "pull request body" not in out and "pull request's body" not in out:
        failures.append("%s: output does not say the fix is the pull request body" % label)
    if "push again" not in out:
        failures.append("%s: output does not say to push again" % label)


base, head = fake(["   " + GONE]), fake(["   " + ADDED])
rc, out = run("a body that quotes nothing", base, head)
check("unquoted", rc, out, False)
if "NOT NAMED in the pull request: " + ADDED not in out:  # the per-line report stays
    failures.append("unquoted: the NOT NAMED line is gone")
rc, out = run(None, base, head)
check("no label", rc, out, True)

# Controls: nothing to fix, no help.
rc, out = run("quoted:\n%s\n%s\n" % (ADDED, GONE), base, head)
if rc != 0 or copy_block(out) is not None:
    failures.append("quoted body: exit %d with a copy block %r, want 0 and none" % (rc, copy_block(out)))
rc, out = run(None, base, base)
if rc != 0 or "dryrun-change" in out:
    failures.append("no difference: exit %d, output mentions dryrun-change, want 0 and silence" % rc)

for f in failures:
    print("FAIL " + f)
print("%d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
