#!/usr/bin/env python3
"""lib/fwx/execute/run.py progress(): a line holding a character the stream cannot encode never raises.

A wave run started detached on Windows writes stdout in the locale code page (cp1252). A progress line with U+FFFD made the pump
thread die with UnicodeEncodeError, and that thread's progress lines were lost from then on (DTC-189).

Seen red on the unchanged progress() (sys.stdout.write of the plain line), with a cp1252 stdout:
  FAIL: progress() with a cp1252 stdout raised UnicodeEncodeError: 'charmap' codec can't encode character '\ufffd' in position 7: character maps to <undefined>
"""
import io
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx.execute import run  # noqa: E402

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

s.done()
