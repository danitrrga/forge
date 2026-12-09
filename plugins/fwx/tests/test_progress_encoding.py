#!/usr/bin/env python3
"""lib/fwx/execute/run.py progress(): a line holding a character the stream cannot encode never raises.

A wave run started detached on Windows writes stdout in the locale code page (cp1252). A progress line with U+FFFD made the pump
thread die with UnicodeEncodeError, and that thread's progress lines were lost from then on (DTC-189).

Seen red on the unchanged progress() (sys.stdout.write of the plain line), with a cp1252 stdout:
  FAIL: progress() with a cp1252 stdout raised UnicodeEncodeError: 'charmap' codec can't encode character '\ufffd' in position 7: character maps to <undefined>

Also the run's result line in commands/wave.py do_run (it can embed a child's stderr tail decoded with errors="replace", so U+FFFD), found by
review of the same PR: with the result line as a plain print(line), on the same cp1252 stdout:
  FAIL: wave run: the result line raised UnicodeEncodeError: 'charmap' codec can't encode characters in position 22-23: character maps to <undefined>
"""
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx.commands import wave  # noqa: E402
from fwx.execute import base, run  # noqa: E402

s = helpers.Suite()


def through(encoding, line):
    """Call progress(line) with a text stdout of `encoding` and return (exception or None, the bytes written, flushed or not)."""
    raw = io.BytesIO()
    stream = io.TextIOWrapper(raw, encoding=encoding, newline="\n")
    real, sys.stdout = sys.stdout, stream
    err = None
    try:
        run.progress(line)
        # a flush inside progress() is what puts the bytes in `raw` (the wrapper has not been flushed or closed by the test)
        got = raw.getvalue()
    except Exception as e:  # noqa: BLE001
        err, got = e, b""
    finally:
        sys.stdout = real
    return err, got


err, got = through("cp1252", "worker � done 中文 ok")
s.ok("progress() with a cp1252 stdout raised %s: %s" % (type(err).__name__, err), err is None)
s.eq("the line arrived, flushed, the unencodable characters replaced", got, b"worker ? done ?? ok\n")

err, got = through("cp1252", "plain  line\twith   spaces")
s.ok("a plain line raised %s" % (type(err).__name__,), err is None)
s.eq("a plain line is unchanged (whitespace collapsed as before)", got, b"plain line with spaces\n")

err, got = through("utf-8", "worker � 中")
s.ok("a utf-8 stdout raised %s" % (type(err).__name__,), err is None)
s.eq("a utf-8 stdout keeps the characters", got, "worker � 中\n".encode("utf-8"))

# the result line of `wave run`: printed as it is (no whitespace collapsing), the exit code kept
FAILED = "failed: worker 2 said ��  and   中"
raw = io.BytesIO()
real_out, sys.stdout = sys.stdout, io.TextIOWrapper(raw, encoding="cp1252", newline="\n")
saved = (base.require_top, run.lock_branch, run.drive, wave.prepared)
base.require_top = lambda cwd: cwd
run.lock_branch = lambda top, branch: None
run.drive = lambda args, top, flags, saved_state: ("failed", FAILED, [])
wave.prepared = lambda got, say: (0, {"from": "x"})
code = err = None
try:
    code = wave.do_run(["--part-dir", "p", "--plane", "session", "--branch", "b"])
    got = raw.getvalue()
except Exception as e:  # noqa: BLE001
    err, got = e, b""
finally:
    sys.stdout = real_out
    base.require_top, run.lock_branch, run.drive, wave.prepared = saved
s.ok("wave run: the result line raised %s: %s" % (type(err).__name__, err), err is None)
s.eq("wave run: the exit code of a failed run is kept", code, 1)
s.eq("wave run: the result line arrived as it is, the unencodable characters replaced", got, b"failed: worker 2 said ??  and   ?\n")

s.done()
