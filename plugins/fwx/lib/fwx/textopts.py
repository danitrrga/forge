"""Free text for an option, from a file: `--why-file PATH` is `--why TEXT` with the text read from PATH, or from stdin when PATH is `-`.

Text that is pasted into a double-quoted argument is run by the shell when it holds a backtick or `$(...)`. A command whose option
carries free text (the owner's words, a reviewer's finding, a screen's text) names that option here, and its `-file` twin takes the
text from a file instead: no shell parses it. The one helper every such command calls first thing in its `main`:

    argv = textopts.expand(argv, ("why",), "fwx stage")
    if argv is None:
        return 2          # the reason is already on stderr, one line

The twin is replaced by the option itself (`--why TEXT`, or `--why=TEXT` with `eq=True` for a parser that must not take a text that
starts with `-` for an option), so the command's own parsing and checks run unchanged on the text. The text is used as written, except that
a leading BOM and one trailing newline (`\\n` or `\\r\\n`) are dropped (an editor and `echo` add them). Exactly one of `--NAME` and `--NAME-file` may be given, the
twin once, and stdin (`-`) for one option only. A text over 1 MiB is refused.
"""
import sys


MAX_BYTES = 1024 * 1024  # a text longer than this is not an option's text


class TextError(Exception):
    pass


def _read(path, used):
    if path == "-":
        if used:
            raise TextError("stdin is the text of one option only: give the other a file")
        used.append(path)
        data = sys.stdin.buffer.read(MAX_BYTES + 1)
    else:
        try:
            with open(path, "rb") as fh:
                data = fh.read(MAX_BYTES + 1)
        except OSError as e:
            raise TextError("cannot read %s: %s" % (path, e.strerror or e))
    if len(data) > MAX_BYTES:
        raise TextError("text over 1 MiB")
    try:
        text = data.decode("utf-8-sig")  # a BOM an editor put first is not text
    except UnicodeDecodeError:
        raise TextError("%s is not UTF-8 text" % ("stdin" if path == "-" else path))
    return text[:-2] if text.endswith("\r\n") else text[:-1] if text.endswith("\n") else text


def _expand(argv, names, eq):
    out, files, plain, i = [], {}, set(), 0
    while i < len(argv):
        a = argv[i]
        flag, has_eq, val = a.partition("=")
        name = flag[2:-5] if flag.startswith("--") and flag.endswith("-file") else None
        if name in names:  # `--NAME-file PATH` or `--NAME-file=PATH`
            if name in files:
                raise TextError("--%s-file is given twice" % name)
            if not has_eq:
                i += 1
                if i >= len(argv):
                    raise TextError("--%s-file needs a path (or - for stdin)" % name)
                val = argv[i]
            files[name] = val
            out.append((name,))
        elif flag.startswith("--") and flag[2:] in names:  # `--NAME TEXT` or `--NAME=TEXT`: its value is not looked at
            plain.add(flag[2:])
            out.append(a)
            if not has_eq and i + 1 < len(argv):
                i += 1
                out.append(argv[i])
        else:
            out.append(a)
        i += 1
    for name in sorted(files):
        if name in plain:
            raise TextError("--%s and --%s-file exclude each other: give one" % (name, name))
    result, used = [], []
    for item in out:
        if isinstance(item, tuple):
            text = _read(files[item[0]], used)
            result += ["--%s=%s" % (item[0], text)] if eq else ["--" + item[0], text]
        else:
            result.append(item)
    return result


def expand(argv, names, prog, eq=False):
    """argv with each `--NAME-file PATH` (NAME in `names`) replaced by `--NAME TEXT` (`--NAME=TEXT` with `eq`). None after one line
    on stderr, `<prog>: <reason>`, when the pair is given together, a twin is given twice or lacks its path, or a file cannot be read."""
    try:
        return _expand(list(argv), names, eq)
    except TextError as e:
        sys.stderr.write("%s: %s\n" % (prog, e))
        return None
