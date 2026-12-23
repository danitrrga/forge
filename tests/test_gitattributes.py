#!/usr/bin/env python3
"""A checkout on Windows gets the same bytes as one on Linux.

Git for Windows ships `core.autocrlf=true`, which turns every LF of a text file into CRLF at checkout unless
.gitattributes says otherwise: `bin/plasma` then starts with `#!/usr/bin/env python3\\r` and the githooks die in
bash. Every tracked text file must check out LF with autocrlf on, except a `.cmd` file, which cmd.exe reads
best as CRLF. A symbolic link is checked out as a small text file holding its target where links are off
(stock Windows), so the repository tracks none.

The files are checked out with `git checkout-index --prefix` into a temp dir, under `-c core.autocrlf=true`
(a one-command override, the repository's config is not touched). A file whose index blob already holds a
CR is the file's own content and is left out; a blob with a NUL byte is binary.

Red before .gitattributes, on the tree that had AGENTS.md as a link:
  FAIL tracked symbolic links = ['AGENTS.md'], want []
  FAIL text files that check out with the wrong line ending under core.autocrlf=true (LF, CRLF for .cmd) =
       ['.claude-plugin/marketplace.json', '.coderabbit.yaml', '.github/ISSUE_TEMPLATE/ticket.yml', ...], want []
"""
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
GIT_ENV = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
failures = []


def git(*args, **kw):
    return subprocess.run(["git", "-C", ROOT] + list(args), capture_output=True, env=GIT_ENV, check=True, **kw).stdout


def want(label, got, expected):
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def main():
    entries = [l.split(b"\t", 1) for l in git("ls-files", "-s", "-z").split(b"\0") if l]
    modes = {path.decode(): meta.split()[0].decode() for meta, path in entries}
    want("tracked symbolic links", sorted(p for p, m in modes.items() if m == "120000"), [])

    looked = []
    crlf_wrong = []
    with tempfile.TemporaryDirectory() as tmp:
        prefix = tmp.replace(os.sep, "/") + "/"
        subprocess.run(["git", "-C", ROOT, "-c", "core.autocrlf=true", "-c", "core.symlinks=false",
                        "checkout-index", "-a", "-f", "--prefix=" + prefix], env=GIT_ENV, check=True, capture_output=True)
        for path, mode in modes.items():
            if mode not in ("100644", "100755"):
                continue
            blob = git("cat-file", "blob", ":" + path)
            if b"\0" in blob or b"\r" in blob or b"\n" not in blob:
                continue
            with open(os.path.join(tmp, path), "rb") as fh:
                out = fh.read()
            looked.append(path)
            crlf = b"\r\n" in out
            if crlf != path.endswith(".cmd"):
                crlf_wrong.append(path)
    want("text files that check out with the wrong line ending under core.autocrlf=true (LF, CRLF for .cmd)",
         sorted(crlf_wrong), [])
    # Looking at zero is a failure: the engine tracks hundreds of text files.
    want("text files looked at > 100", len(looked) > 100, True)

    for f in failures:
        print("FAIL " + f)
    print("%d text file(s) looked at, %d failure(s)" % (len(looked), len(failures)))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
