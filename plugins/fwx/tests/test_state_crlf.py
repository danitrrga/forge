#!/usr/bin/env python3
r"""lib/fwx/state.py: an audit.tsv whose lines end in CRLF (a Windows checkout with autocrlf) reads and appends like an LF one.

Seen red on master before the fix (append_row compared the header with its trailing CR):
  FAIL: append_audit onto a CRLF audit.tsv: raised StateError: <tmp>/audit.tsv has the header 'date\tkind\tsha\tdetail\trc\r', not 'date\tkind\tsha\tdetail\trc'
Negative control: the same append onto a file with another header is still refused (the check can fail).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx import state  # noqa: E402

s = helpers.Suite()
tmp = helpers.mkdtemp("fwx-crlf-")
path = os.path.join(tmp, "audit.tsv")
HEADER = "\t".join(state.AUDIT_COLUMNS)
with open(path, "wb") as f:
    f.write((HEADER + "\r\n2026-01-01T00:00:00Z\tnote\t\tfirst\t\r\n").encode())

try:
    state.append_audit(tmp, "round", "second")
    s.ok("append_audit onto a CRLF audit.tsv", True)
except state.StateError as e:
    s.ok("append_audit onto a CRLF audit.tsv", False, "raised StateError: %s" % e)

with open(path, "rb") as f:
    data = f.read()
s.ok("the new row ends in LF alone", data.endswith(b"\n") and not data.endswith(b"\r\n"), "ends %r" % data[-12:])
rows = state.audit_rows(tmp)
s.eq("audit_rows reads the CRLF file: details", [r["detail"] for r in rows], ["first", "second"])
s.eq("audit_rows reads the CRLF file: no cell keeps a CR", [v for r in rows for v in r.values() if "\r" in v], [])
s.eq("read_rows: the last column of a CRLF row has no CR", state.read_rows(path)[0].get("rc"), "")

# negative control: another header is still refused
bad = os.path.join(tmp, "other.tsv")
with open(bad, "wb") as f:
    f.write(b"a\tb\r\n")
try:
    state.append_row(bad, ("a", "c"), ["1", "2"])
    s.ok("a CRLF file with another header is refused", False, "no error")
except state.StateError:
    s.ok("a CRLF file with another header is refused", True)

s.done()
