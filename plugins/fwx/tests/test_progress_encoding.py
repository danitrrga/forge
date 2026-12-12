#!/usr/bin/env python3
"""lib/fwx/execute/run.py progress() and `wave run`'s result line: a line holding a character the code page cannot encode never raises.
bin/fwx's text_streams is the one place that sets the encoding (the write_line helper that guarded two write sites is gone); each case
here runs it first on a cp1252 stdout, as the entry does at every start.

A wave run started detached on Windows writes stdout in the locale code page (cp1252). A progress line with U+FFFD made the pump
thread die with UnicodeEncodeError, and that thread's progress lines were lost from then on (DTC-189).

Seen red on the unchanged progress() (sys.stdout.write of the plain line), with a cp1252 stdout:
  FAIL: progress() with a cp1252 stdout raised UnicodeEncodeError: 'charmap' codec can't encode character '\ufffd' in position 7: character maps to <undefined>

Seen red after write_line was removed and nothing reconfigured the stream (progress() as a plain print on a cp1252 stdout):
  FAIL: progress() with a cp1252 stdout raised UnicodeEncodeError: 'charmap' codec can't encode character '\ufffd' in position 7: character maps to <undefined>

Also the run's result line in commands/wave.py do_run (it can embed a child's stderr tail decoded with errors="replace", so U+FFFD), found by
review of the same PR: with the result line as a plain print(line), on the same cp1252 stdout:
  FAIL: wave run: the result line raised UnicodeEncodeError: 'charmap' codec can't encode characters in position 22-23: character maps to <undefined>
"""
import importlib.machinery
import importlib.util
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx.commands import wave  # noqa: E402
from fwx.execute import base, run  # noqa: E402

s = helpers.Suite()
_spec = importlib.util.spec_from_loader("fwx_entry", importlib.machinery.SourceFileLoader("fwx_entry", os.path.join(helpers.ROOT, "bin", "fwx")))
entry = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(entry)


def wrap(encoding):
    raw = io.BytesIO()
    return raw, io.TextIOWrapper(raw, encoding=encoding, newline="\n")


def through(encoding, line, at_entry=True):
    """Call progress(line) with a text stdout of `encoding` and return (exception or None, the bytes written, flushed or not)."""
    raw, stream = wrap(encoding)
    real, sys.stdout = sys.stdout, stream
    real_err, sys.stderr = sys.stderr, wrap(encoding)[1]
    err = None
    try:
        if at_entry:
            entry.text_streams()
        run.progress(line)
        # a flush inside progress() is what puts the bytes in `raw` (the wrapper has not been flushed or closed by the test)
        got = raw.getvalue()
    except Exception as e:  # noqa: BLE001
        err, got = e, b""
    finally:
        sys.stdout, sys.stderr = real, real_err
    return err, got


err, got = through("cp1252", "worker � done 中文 ok")
s.ok("progress() with a cp1252 stdout raised %s: %s" % (type(err).__name__, err), err is None)
s.eq("the line arrived, flushed, in UTF-8 whatever the code page was", got, "worker � done 中文 ok\n".encode("utf-8"))
err, got = through("cp1252", "worker � done", at_entry=False)  # control: the same stream without the entry's setting does raise
s.ok("control: progress() on a bare cp1252 stdout raises UnicodeEncodeError (got %r)" % (err,), isinstance(err, UnicodeEncodeError))

err, got = through("cp1252", "plain  line\twith   spaces")
s.ok("a plain line raised %s" % (type(err).__name__,), err is None)
s.eq("a plain line is unchanged (whitespace collapsed as before)", got, b"plain line with spaces\n")

err, got = through("utf-8", "worker � 中")
s.ok("a utf-8 stdout raised %s" % (type(err).__name__,), err is None)
s.eq("a utf-8 stdout keeps the characters", got, "worker � 中\n".encode("utf-8"))

# the result line of `wave run`: printed as it is (no whitespace collapsing), the exit code kept
FAILED = "failed: worker 2 said ��  and   中"
raw, stream = wrap("cp1252")
real_out, sys.stdout = sys.stdout, stream
entry.text_streams()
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
s.eq("wave run: the result line arrived as it is, in UTF-8", got, (FAILED + "\n").encode("utf-8"))

s.done()
