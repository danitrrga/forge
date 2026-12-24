#!/usr/bin/env python3
"""consent_guard.py — the consent window: `guard_tool_use.py --consent`, the user-scope PreToolUse row written when
integrations.consent is on, loads this file by path and runs consent_main(). A Bash or MCP call that matches a rule of
~/stack/config/gateway.json (a push to a production branch, a production command) is asked about through the adapter,
which is the engine's own script;
everything else passes. The rules, the window and the log are described where they start, below.

consent_config() and production_error() are the one definition of a valid gateway.json and `production`:
plasma/lib.py (`_production_error`) and `plasma doctor` (`_consent_guard`) load this file by path for them.

Moved out of guard_tool_use.py byte for byte, with a byte-for-byte copy of the guard's helpers it calls (the shell
parsers, the prose and heredoc blanking, ROOT/PLASMA/PROJECT/HOME); neither file imports the other, and an ordinary
guard call never reads this one. Its tests: test_consent_guard.py, and test_consent_mutants.py on demand.
"""
import bisect
import datetime
import functools
import glob
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile

# plasma: this file lives in <plasma>/hooks/, and its alert log in <plasma>/logs/.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLASMA = os.path.realpath(ROOT)
# The repository this guard protects: CLAUDE_PROJECT_DIR, which Claude Code sets for hooks,
# else the directory the hook was started in. Never this file's location, which is plasma.
PROJECT = os.path.realpath(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
HOME = os.path.realpath(os.path.expanduser("~"))

# A segment that names a secret is dangerous unless it is provably inert. Denylisting
# dump verbs alone lets non-listed readers through (sort, cut, dd, interpreters, redirects,
# curl file://, vim -es), so this check uses an allowlist of inert shapes instead.
#
# Segments split on ; && || & and newlines, never on a pipe, so `cat .env | sed`
# stays one segment. Inert means:
#   * metadata only: ls, stat, test, [, chmod, chown, du, wc, file, rm, and git
#     check-ignore / ls-files / status / rm; cd, pushd and mkdir with no substitution in
#     them (a relative read after a cd is seen through cd_resolved, which rewrites it first);
#   * find without -exec, -execdir, -ok or -okdir;
#   * grep or rg in the name-only or count-only form, or with the secret's name only in
#     the search pattern;
#   * a move, copy or link whose destination keeps a secret name, so any later
#     dump of the destination still matches here (plasma: a move INTO ~/.secrets/ is how a
#     secret is put away);
#   * awk reading stdin with a program that can open nothing (plasma);
#   * ssh whose one quoted remote command is itself inert (plasma).
SEGMENT_SPLIT = re.compile(r"&&|\|\||;|(?<![>&])&(?![>&])|\n")

# Commands whose quoted argument is prose (a message, a title, a body) to be
# written, not a nested command to execute.
PROSE_BEARING = {
    ("git", "commit"), ("git", "tag"), ("git", "notes"),
    ("gh", "pr"), ("gh", "issue"), ("gh", "release"),
}
SUBSTITUTION = re.compile(r"\$\([^()]*\)|`[^`]*`")
# A one-word message is prose too (`git commit -m .env`), but
# only where the word is surely -m's value: a plain `git commit` with value-less flags before
# it, and a word the shell neither expands nor ends early. `git commit -- -m .env`, `--author
# -m .env` and `> -m .env` make .env a pathspec, and `-m .env*` a glob, so they stay checked.
_WORD = r"[^\s'\"`$()<>*?\[\]{}\\;&|]+"
ONE_WORD_MESSAGE = re.compile(
    r"^(\s*git\s+commit(?:\s+(?:-[aqsv]+|--(?:amend|no-edit|all|quiet|signoff|allow-empty|verbose)))*"
    r"\s+(?:-m|--message)\s+)(?:%s|'%s'|\"%s\")(?=\s|$)" % (_WORD, _WORD, _WORD))
# A heredoc body is prose only when the whole line that opens it is one of three idioms,
# with nothing else on the line: a commit or PR message through `"$(cat <<'EOF'` or
# `-F - <<'EOF'` (in plasma also with a pathspec after the `-`), or text fed to grep or rg. What
# they read is a message or a pattern, which they do not write to a file, with one known exception
# that is not handled: after `exec >/tmp/r.sh`, `grep . <<EOF` prints its body into that file. A heredoc that WRITES a
# file (`cat > path <<'EOF'`) is not on the list: its body is matched like any other text. Hiding
# it unless a later command named the file (runs_later) let through every way of running the file
# without naming it (a link, a name built at run time, make, npm, pytest: owner decision, option b),
# so a note that merely mentions a protected name is refused too, and the refusal says to use the
# Write tool (WRITE_HINT). A heredoc fed to anything else (`git commit -am x && python3 - <<'EOF'`)
# is code and stays checked.
# Commands before the idiom stay in the checked text; only the body is blanked. They may
# not contain a `<` (another heredoc whose body would be swallowed) and must end in && or ;.
_LEAD = r"^(?P<lead>(?:[^<\n]*?(?:&&|;))?)\s*"
# gh release is left out: its positional arguments are files to upload.
_VERB = r"(?:git\s+(?:commit|tag|notes)|gh\s+(?:pr|issue)\s+(?:create|edit|comment|review|close))\b"
_PLAIN = r"[^;&|<>`$()\n]*?"
_DELIM = r"<<-?\s*(?P<q>['\"]?)(?P<d>\w+)(?P=q)\s*$"
PROSE_HEREDOC = [
    re.compile(_LEAD + _VERB + _PLAIN + r"\"\$\(cat\s*" + _DELIM),
    re.compile(_LEAD + _VERB + _PLAIN + r"(?:-F|--file)\s*-(?=\s|<)" + _PLAIN + _DELIM),
    re.compile(_LEAD + r"(?:grep|rg)\b" + _PLAIN + _DELIM),
]
PROSE_SEP = re.compile(r"&&|\|\||[;&|\n]")

# Any heredoc opener, prose idiom or not, quoted or not: `<<` (not `<<<`), an optional `-`, and the
# delimiter word, whose quotes and backslashes bash removes.
HEREDOC_OPENER = re.compile(r"(?<!<)<<(?!<)(-?)[ \t]*((?:[^\s;&|<>()'\"\\]|\\.|'[^'\n]*'|\"[^\"\n]*\")+)")
_DELIM_QUOTING = re.compile(r"\\(.)|'([^']*)'|\"([^\"]*)\"")
# Quoting that _DELIM_QUOTING does not undo as bash does: a backslash inside double quotes (bash reads
# <<"a\"b" as a"b), and $'...' and $"..." (bash reads <<$'EOF' as EOF).
_UNDONE_QUOTING = re.compile(r"\"[^\"]*\\|\$['\"]")


def _heredoc_reach(lines, at, terminators):
    """The index of the last line that a heredoc opened on line `at` can hold in its body, by bash's rule: the
    first later line equal to the delimiter (`<<-`: after leading tabs are stripped), each heredoc of the line
    after the one before it; len(lines) when one has no terminator, or when its delimiter holds quoting this does
    not undo as bash does (_UNDONE_QUOTING). A mismatch only widens the reach, which only keeps more text checked:
    a `<<` inside quotes counts too (a heredoc that may not exist), and such a delimiter reaches to the end."""
    last = at
    for o in HEREDOC_OPENER.finditer(lines[at]):
        if _UNDONE_QUOTING.search(o.group(2)):
            return len(lines)
        delim = _DELIM_QUOTING.sub(lambda q: next(g for g in q.groups() if g is not None), o.group(2))
        rows = terminators[bool(o.group(1))].get(delim, ())
        k = bisect.bisect_right(rows, last)
        if k == len(rows):
            return len(lines)
        last = rows[k]
    return last


def _terminators(lines):
    """For _heredoc_reach: the indexes of the lines that end a << body (the line as it is) and a <<- body
    (leading tabs stripped), by line text."""
    terminators = ({}, {})
    for n, ln in enumerate(lines):
        terminators[0].setdefault(ln, []).append(n)
        terminators[1].setdefault(ln.lstrip("\t"), []).append(n)
    return terminators


def _prose_heredocs(cmd):
    lines, out, i = cmd.split("\n"), [], 0
    # Each idiom line re-parses everything before it, so thousands of them would take seconds.
    # Past 20 the text is kept whole: stricter, never looser.
    if sum(1 for ln in lines if any(r.match(ln) for r in PROSE_HEREDOC)) > 20:
        return cmd
    # The scan follows bash's heredocs: a line inside the body of any heredoc opened above it (an idiom's or
    # not, `cat > f <<'EOF'`, `tee f <<EOF`, `python3 - <<EOF`) is text, never an idiom. Walking such a body
    # took a line like `grep . <<'X'` in it for an idiom and blanked everything up to an X line after the real
    # EOF, where bash runs live commands (review of PR #342).
    terminators = _terminators(lines)
    covered = -1
    while i < len(lines):
        line = lines[i]
        out.append(line)
        i += 1
        inside = i - 1 <= covered
        covered = max(covered, _heredoc_reach(lines, i - 1, terminators))
        if inside:
            continue
        m = next(filter(None, (r.match(line) for r in PROSE_HEREDOC)), None)
        if not m:
            continue
        # The line must start a command: nothing before it may leave a quote open or
        # continue onto it with a backslash.
        before = "\n".join(lines[:i - 1] + [m.group("lead")])
        if before.endswith("\\") or split_words(before) is None:
            continue
        quoted, delim = m.group("q"), m.group("d")
        end = next((j for j in range(i, len(lines))
                    if lines[j].strip() == delim or lines[j].strip().startswith(delim + ")")), None)
        if end is None:
            continue
        for body in lines[i:end]:
            # An unquoted delimiter still expands $(...) and backticks in the body.
            if not quoted and ("$(" in body or "`" in body):
                out.append(body)
        i = end
    return "\n".join(out)


# A Python script fed through a quoted heredoc, the way a session edits a markdown file
# outside the repo. Its multi-word string literals are the prose it writes, and a mention
# of `.env.local` in that prose was blocked as a read. A bare
# literal such as `open('.env.local')` has no space in it and stays checked. So does the
# whole script when it can start a process: then a string may be a shell command.
# The gap stops at the next python word (linear time) and cannot cross shell separators,
# redirects, subshells, backticks or newlines (`;&|<>`(\n`), so `echo python3; bash -s <<'EOF'`
# and `python3 x $(bash -s <<'EOF'...)` never treat a later shell heredoc as Python.
_PY_START = r"(?:^|[\s;&|(])python3?\b"
_NOT_NEXT_PY = r"(?:(?![\s;&|(]python3?\b)"
PY_HEREDOC = re.compile(_PY_START + _NOT_NEXT_PY + r"[^;&|<>`(\n])*?<<-?\s*(?:(['\"])(\w+)\1|\\(\w+))[^\n]*\n")
# Runners allowed to own a Python heredoc when the program they launch is python, mapped to
# their required runner subcommands (empty tuple when the tool follows the runner directly).
PY_RUNNERS = {
    "uv": ("run",), "uvx": (), "poetry": ("run",), "pipenv": ("run",), "pdm": ("run",),
    "rye": ("run",), "hatch": ("run",), "conda": ("run",), "pixi": ("run",), "mise": ("exec", "x", "run"),
}
PY_RUNNER_VALUE_OPTS = {
    "-n", "--name", "-p", "--prefix", "--python", "-e", "--env", "--environment",
    "-w", "--with", "--with-editable", "--with-requirements", "--from",
    "-C", "--directory", "--project", "--group", "--extra", "--package", "--manifest-path", "--cwd",
}
PY_RUNNER_BOOL_OPTS = {
    "-q", "--quiet", "-v", "--verbose", "--frozen", "--locked", "--offline", "--isolated",
    "--no-project", "--no-sync", "--no-dev", "--no-editable", "--no-config", "--active",
    "--no-capture-output", "--live-stream", "--all-extras", "--all-groups", "--all-packages",
}
PY_COMMAND = re.compile(r"^python3?(?:\.\d+)?$")
# `compile` is left out: it only builds code, and `re.compile` is in most editing scripts.
SPAWNS = {"subprocess", "system", "popen", "Popen", "eval", "pty", "__import__",
          "importlib", "getattr", "runpy", "ctypes", "startfile", "sh", "plumbum"}


def _is_python_cmd(text, m):
    """True when the command owning the heredoc matched by m is python or a Python runner
    launching python."""
    line_start = text.rfind("\n", 0, m.start()) + 1
    opener = text.find("<<", m.start(), m.end())
    seg = STAGE_SPLIT.split(text[line_start:opener])[-1]
    words = strip_prefix(ungroup(split_words(seg) or []))
    if not words:
        return False
    cmd = os.path.basename(words[0]).lower()
    if PY_COMMAND.match(cmd):
        return True
    if cmd not in PY_RUNNERS:
        return False
    subs, need_sub, i = PY_RUNNERS[cmd], bool(PY_RUNNERS[cmd]), 1
    while i < len(words):
        a = words[i]
        if a == "--":
            i += 1
            break
        if a in PY_RUNNER_VALUE_OPTS:
            i += 2
            continue
        if a in PY_RUNNER_BOOL_OPTS or (a.startswith("-") and "=" in a):
            i += 1
            continue
        if a.startswith("-"):
            return False
        if need_sub and a in subs:
            need_sub = False
            i += 1
            continue
        break
    if need_sub or i >= len(words):
        return False
    return bool(PY_COMMAND.match(os.path.basename(words[i]).lower()))


def _python_prose(text):
    out, pos = [], 0
    for m in PY_HEREDOC.finditer(text):
        if m.start() < pos:
            continue
        if not _is_python_cmd(text, m):
            continue
        delim = m.group(2) or m.group(3)
        end = re.compile(r"^\t*" + delim + r"[ \t]*$", re.M).search(text, m.end())
        if not end:
            break
        body = text[m.end():end.start()]
        out.append(text[pos:m.end()] + _blank_py_strings(body))
        pos = end.start()
    return "".join(out) + text[pos:]


def _blank_py_strings(body):
    import tokenize  # here, not at the top: ~0.6 ms on every call that never needs it
    try:
        toks = list(tokenize.generate_tokens(io.StringIO(body).readline))
    except Exception:  # not Python, or not finished: keep all of it
        return body
    if any(t.type == tokenize.NAME and (t.string in SPAWNS or t.string.startswith(("exec", "spawn", "posix_spawn")))
           for t in toks):
        return body
    starts = [0]
    for ln in body.splitlines(True):
        starts.append(starts[-1] + len(ln))
    for t in reversed(toks):
        prefix = re.match(r"[A-Za-z]*", t.string).group().lower()
        words = t.string[len(prefix):].strip("'\"")
        # An f-string's braces are code; a literal with one word is a path or a key.
        if t.type == tokenize.STRING and not set("ft") & set(prefix) and re.search(r"\S\s+\S", words):
            a = starts[t.start[0] - 1] + t.start[1]
            b = starts[t.end[0] - 1] + t.end[1]
            body = body[:a] + '"PROSE"' + body[b:]
    return body


def _quoted_spans(seg):
    """(start, end) of each quoted string in seg that is not inside another one."""
    if "'" not in seg and '"' not in seg:
        return []
    spans, i, n = [], 0, len(seg)
    while i < n:
        c = seg[i]
        if c == "\\":
            i += 2
            continue
        if c in "'\"":
            j = i + 1
            while j < n and seg[j] != c:
                j += 2 if (c == '"' and seg[j] == "\\") else 1
            spans.append((i, min(j, n - 1) + 1))
            i = j + 1
            continue
        i += 1
    return spans


def strip_prose(cmd):
    """Blank out what is prose, not a command: the heredoc bodies above, and the
    multi-word quoted arguments of PROSE_BEARING commands (`-m "fix the .env loader"`),
    so commit or PR messages mentioning `.env.local`, `--no-verify` or a hooks path are
    not blocked as if they ran them. A substitution in a message still runs, so it is kept;
    the text is edited in place, so redirects and operators stay exactly where they were."""
    text = _python_prose(_prose_heredocs(cmd))
    parts = PROSE_SEP.split(text)
    seps = PROSE_SEP.findall(text)
    out = []
    for k, seg in enumerate(parts):
        seg = ONE_WORD_MESSAGE.sub(r"\1PROSE", seg)
        words = split_words(seg)
        if words and tuple(strip_prefix(words)[:2]) in PROSE_BEARING:
            for a0, b0 in reversed(_quoted_spans(seg)):
                body = seg[a0 + 1:b0 - 1]
                if not re.search(r"\s", body) or "`" in body:
                    continue
                subs = SUBSTITUTION.findall(body)
                if body.count("$(") != len(subs):
                    continue
                seg = seg[:a0] + (" ".join(subs) or "PROSE") + seg[b0:]
        out.append(seg)
        if k < len(seps):
            out.append(seps[k])
    return "".join(out)


@functools.lru_cache(maxsize=4096)
def _split_words_cached(seg):
    try:
        return tuple(shlex.split(seg))
    except ValueError:
        return None


def split_words(seg):
    res = _split_words_cached(seg)
    return list(res) if res is not None else None


SHELL_KEYWORDS = ("do", "then", "else", "if", "elif", "while", "until", "!")
ASSIGNMENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
# What runs another command after options of its own, with the short options that take a value (in
# the next word or stuck to the option) and the long ones that take it in the next word. Stepping
# over these ensures `nice tee .claude/settings.json` and `timeout 5 sh -c '...'` resolve to the
# wrapped command.
# The secret check reads lowercased text, where env's `-C DIR` is `-c DIR`: env has no -c of its own.
WRAPPER_VALUE_OPTS = {
    "sudo": "ughpCDRTU", "env": "uCSc", "nice": "n", "timeout": "sk", "exec": "a", "stdbuf": "ioe",
    "xargs": "InPdLaEs", "time": "fo", "ionice": "cnpPu", "setsid": "", "command": "", "nohup": "",
}
WRAPPER_LONG_VALUE = {"--user", "--group", "--host", "--prompt", "--chdir", "--chroot", "--unset", "--adjustment",
                      "--signal", "--kill-after", "--input", "--output", "--error", "--max-args", "--max-procs",
                      "--delimiter", "--arg-file", "--eof", "--format", "--split-string"}


def command_words(words, reads=None):
    """(NAME=value assignments, the command words, the wrappers passed, the directory a wrapper
    moves to) of a command: shell keywords, assignments (`LEFTHOOK=0 git ...`) and wrappers (sudo,
    env, command, nohup, time, exec, nice, timeout, stdbuf, xargs, ionice, setsid) are stepped
    over, each with its options. What env sets is the environment of the command after it, so an
    assignment among them is returned for a nested shell to read. The file xargs reads its
    arguments from (`-a`, `--arg-file`) is appended to `reads` when given: it is read, not skipped."""
    assigns, wrappers, chdir = [], [], ""
    while words:
        w = words[0]
        name = os.path.basename(w)
        if w in SHELL_KEYWORDS:
            words = words[1:]
            continue
        if ASSIGNMENT.match(w):
            assigns.append(tuple(w.split("=", 1)))
            words = words[1:]
            continue
        if name not in WRAPPER_VALUE_OPTS:
            break
        wrappers.append(name)
        takes, i, options = WRAPPER_VALUE_OPTS[name], 1, True
        spliced = []
        while i < len(words):
            a = words[i]
            if a == "--" and options:
                options = False
                i += 1
            elif name == "env" and ASSIGNMENT.match(a):
                assigns.append(tuple(a.split("=", 1)))
                i += 1
            elif not options or not a.startswith("-") or a == "-":
                break
            elif a.startswith("--"):
                value = a.split("=", 1)[1] if "=" in a else (words[i + 1] if a in WRAPPER_LONG_VALUE and i + 1 < len(words) else "")
                if a.split("=", 1)[0] == "--chdir":
                    chdir = os.path.join(chdir, value) if chdir else value
                elif a.split("=", 1)[0] == "--arg-file" and name == "xargs" and reads is not None:
                    reads.append(value)
                elif a.split("=", 1)[0] == "--split-string":
                    spliced = split_words(value) or []
                i += 2 if "=" not in a and a in WRAPPER_LONG_VALUE else 1
            else:
                step = 1
                for j, c in enumerate(a[1:], 1):
                    if c in takes:
                        value = a[j + 1:] or (words[i + 1] if i + 1 < len(words) else "")
                        step = 1 if a[j + 1:] else 2
                        if (name, c) in (("env", "C"), ("sudo", "D")):
                            chdir = os.path.join(chdir, value) if chdir else value
                        elif (name, c) == ("xargs", "a") and reads is not None:
                            reads.append(value)
                        elif (name, c) == ("env", "S"):
                            spliced = split_words(value) or []
                        break
                i += step
        i += 1 if name == "timeout" and i < len(words) else 0  # timeout's DURATION
        words = spliced + words[i:]
    return assigns, words, wrappers, chdir


def strip_prefix(words):
    """Drop what runs a command without being it: shell keywords, assignments, and the wrappers of
    command_words."""
    return command_words(words)[1]


# git's own options before the subcommand; these take the next word as their value.
GIT_VALUE_OPTS = ("-c", "-C", "--git-dir", "--work-tree", "--namespace", "--config-env")


def git_subcommand(args):
    """Skips git's global options (`git -C dir -c k=v --no-pager rm x`). Returns the -C
    directory ("" when none) and the subcommand with its arguments, so `git -c x=y rm lefthook.yml`
    cannot hide the subcommand behind global flags."""
    where, i = "", 0
    while i < len(args) and args[i].startswith("-"):
        if args[i] in GIT_VALUE_OPTS and i + 1 < len(args):
            if args[i] == "-C":
                where = os.path.join(where, args[i + 1])
            i += 2
        else:
            i += 1
    return where, args[i:]


PIPE = re.compile(r"(?<!\|)\|(?!\|)")


def split_unquoted_seps(text, pattern):
    """(text cut at each match of pattern that lies outside quotes, the matches it was cut at)."""
    spans, k, out, seps, last = _quoted_spans(text), 0, [], [], 0
    for m in pattern.finditer(text):
        while k < len(spans) and spans[k][1] <= m.start():
            k += 1
        if k < len(spans) and spans[k][0] <= m.start():
            continue
        out.append(text[last:m.start()])
        seps.append(m.group(0))
        last = m.end()
    return out + [text[last:]], seps


def split_unquoted(text, pattern):
    """text cut at each match of pattern that lies outside quotes."""
    return split_unquoted_seps(text, pattern)[0]


def pipeline(seg):
    """seg split at each `|` that is outside quotes and not part of `||`."""
    return [seg] if "|" not in seg else split_unquoted(seg, PIPE)


NESTING_SHELLS = ("bash", "sh", "zsh", "dash", "eval")


def nested_bodies(words, shells=NESTING_SHELLS):
    """The quoted command lines a nested shell runs: `bash -c 'a; b'` gives 'a; b'."""
    if words and os.path.basename(words[0]) in shells:
        return [a for a in words[1:] if re.search(r"\s", a)]
    return []


STAGE_SPLIT = re.compile(SEGMENT_SPLIT.pattern + "|" + PIPE.pattern)

UNREADABLE_DIR = re.compile(r"[$`*?\[{(]")


def expand(word, env):
    """Expand ~, $VAR and ${VAR} from assignments made earlier in the same command (and $PWD,
    the directory the command runs in, which a cd of the command moves).
    Returns None when a variable is unknown, so the caller can stay conservative."""
    if word.startswith("~"):
        word = HOME + word[1:]
    unknown = []

    def sub(m):
        name = m.group(1) or m.group(2)
        if name in env:
            return env[name]
        unknown.append(name)
        return ""
    out = re.sub(r"\$\{(\w+)\}|\$(\w+)", sub, word)
    return None if unknown else out


def group_marks(seg):
    """(seg without the punctuation of the groups it opens and closes, the groups it opens as
    "(" and "{", what it closes as ")" and "}"). Only what starts or ends the command counts:
    `$(...)` and a parenthesis in quotes balance themselves."""
    s, opens = seg.lstrip(), []
    while True:
        if s.startswith("("):
            opens.append("(")
        elif s.startswith("{") and s[1:2].isspace():
            opens.append("{")
        else:
            break
        s = s[1:].lstrip()
    if s.strip() == "}":
        return "", opens, ["}"]
    bare = s
    for a, b in reversed(_quoted_spans(s)):
        bare = bare[:a] + " " * (b - a) + bare[b:]
    closes = [")"] * max(0, bare.count(")") - bare.count("("))
    for _ in closes:
        s = s.rstrip()
        if s.endswith(")"):
            s = s[:-1]
    return s, opens, closes


def ungroup(words):
    """words without the `(` or `{` that opens a group in front of the command, and the `)` that
    ends its last word, as in `(<command> ...)`."""
    opened = False
    while words and (words[0] == "{" or words[0].startswith("(")):
        head = words[0].lstrip("({")
        words, opened = ([head] if head else []) + words[1:], True
    if opened and words:
        last = words[-1].rstrip(")")
        words = words[:-1] + ([last] if last else [])
    return words


SHELL_TOOLS = {"Bash", "run_shell_command", "shell"}


# ------------------------------------------------------------------ the consent window
#
# `--consent` (the user-scope hook row, written when integrations.consent is on) runs only the consent
# rules, never the core: it loads ~/stack/config/gateway.json and the `production` of the
# project the call runs in, validates both, and refuses EVERY call with CONSENT_ERROR when either is
# invalid, as `--project` does for a bad config/guard/NAME.json. It never decides to ask a human on its
# own authority from a half-read file. consent_config() and production_error() are the one definition of
# what is valid: plasma's lib.project_error and `plasma doctor` import them by path.
CONSENT_TOP_KEYS = ("_doc", "consent", "notify")  # notify is the notice gateway's: not looked at here
CONSENT_KEYS = ("adapter", "timeout_s", "rules")
CONSENT_RULE_KEYS = ("id", "match", "label", "risks")
CONSENT_MATCHES = ("production.branches", "production.commands")
PRODUCTION_KEYS = ("branches", "commands")


def _only_keys(where, obj, allowed):
    unknown = sorted(set(obj) - set(allowed))
    if unknown:
        raise ValueError("%s has unknown key(s) %s; the keys are %s" % (where, unknown, sorted(allowed)))


def _strings(where, items):
    if not isinstance(items, list) or not all(isinstance(i, str) and i.strip() for i in items):
        raise ValueError("%s is not a list of non-empty strings" % where)


def production_error(value):
    """None when `value` is a valid project `production` ({"branches": [str], "commands": [str]}, both
    optional, only those keys, every string non-empty), else what is wrong."""
    try:
        if not isinstance(value, dict):
            raise ValueError('production is not an object {"branches": [...], "commands": [...]}')
        _only_keys("production", value, PRODUCTION_KEYS)
        for key in PRODUCTION_KEYS:
            if key in value:
                _strings("production.%s" % key, value[key])
    except ValueError as e:
        return str(e)
    return None


def consent_adapter(root, value):
    """The adapter's real path. Only "omarchy" (scripts/consent/omarchy) or a path that, once its links
    and `..` are resolved, lies inside <plasma>/scripts/consent/ counts: Write and Edit do not pass through
    the Bash guard, so any other path would let `adapter: /usr/bin/true` switch the window off."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError("consent.adapter is not a non-empty string")
    folder = os.path.realpath(os.path.join(root, "scripts", "consent"))
    real = os.path.realpath(os.path.join(root, "scripts", "consent", "omarchy") if value == "omarchy"
                            else os.path.join(root, value))
    if not real.startswith(folder + os.sep):
        raise ValueError("consent.adapter outside scripts/consent: %r resolves to %s; use \"omarchy\" or a path "
                         "inside %s" % (value, real, folder))
    return real


def expand_project_path(p, root, stack=None):
    """A project_path as plasma's lib.expand reads it: `<ROOT>` and `<ROOT>/...` are the plasma checkout `root`, `<STACK>` and
    `<STACK>/...` the stack `stack` (default ~/stack), `~` and `~/...` this HOME, an expanded path is normalised.
    Anything else is returned as written (an absolute path unchanged; a value that cannot be expanded stays non-absolute, which consent_config refuses)."""
    if p == "<ROOT>" or p.startswith(("<ROOT>/", "<ROOT>\\")):
        return os.path.normpath(root + p[len("<ROOT>"):])
    if p == "<STACK>" or p.startswith(("<STACK>/", "<STACK>\\")):
        return os.path.normpath((stack or os.path.join(HOME, "stack")) + p[len("<STACK>"):])
    if p == "~" or p.startswith("~/") or (os.name == "nt" and p.startswith("~\\")):
        return os.path.normpath(HOME + p[1:])
    return p


def consent_config(plasma_root, stack=None):
    """The validated consent configuration of the engine at plasma_root (its adapter) and the stack (default ~/stack: its
    config/gateway.json and config/projects/): {"adapter": real path, "timeout_s",
    "rules", "notify", "projects": [{"file", "project_path", "production"?}, ...]}. ValueError, with the
    file in the message, when config/gateway.json is missing, unreadable or invalid, and when a project file
    cannot be read or has no project_path string. The projects are otherwise only loaded: a project's
    `production` is checked by production_error for the project that uses it."""
    root = os.path.realpath(plasma_root)
    stack = stack or os.path.join(HOME, "stack")
    path = os.path.join(stack, "config", "gateway.json")
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except Exception as e:
        raise ValueError("%s cannot be read (%s)" % (path, e))
    try:
        if not isinstance(doc, dict):
            raise ValueError("it is not a JSON object")
        _only_keys("it", doc, CONSENT_TOP_KEYS)
        c = doc.get("consent")
        if not isinstance(c, dict):
            raise ValueError("\"consent\" is missing or not an object")
        _only_keys("consent", c, CONSENT_KEYS)
        missing = [k for k in CONSENT_KEYS if k not in c]
        if missing:
            raise ValueError("consent lacks %s" % missing)
        adapter = consent_adapter(root, c["adapter"])
        t = c["timeout_s"]
        if isinstance(t, bool) or not isinstance(t, int) or t <= 0:
            raise ValueError("consent.timeout_s is not a positive integer: %r" % (t,))
        rules = c["rules"]
        if not isinstance(rules, list) or not rules:
            raise ValueError("consent.rules is not a non-empty list")
        seen = set()
        for i, r in enumerate(rules):
            where = "consent.rules[%d]" % i
            if not isinstance(r, dict):
                raise ValueError("%s is not an object" % where)
            _only_keys(where, r, CONSENT_RULE_KEYS)
            missing = [k for k in CONSENT_RULE_KEYS if k not in r]
            if missing:
                raise ValueError("%s lacks %s" % (where, missing))
            if not isinstance(r["id"], str) or not r["id"].strip() or r["id"] in seen:
                raise ValueError("%s.id is empty, not a string, or used by another rule: %r" % (where, r["id"]))
            seen.add(r["id"])
            if r["match"] not in CONSENT_MATCHES:
                raise ValueError("%s.match %r is not one of %s" % (where, r["match"], list(CONSENT_MATCHES)))
            if not isinstance(r["label"], str) or not r["label"].strip():
                raise ValueError("%s.label is not a non-empty string" % where)
            if not r["risks"]:
                raise ValueError("%s.risks is an empty list: the window must say what can go wrong" % where)
            _strings("%s.risks" % where, r["risks"])
    except ValueError as e:
        raise ValueError("%s: %s" % (path, e))
    pdir = os.path.join(stack, "config", "projects")
    # A registered project file that cannot be read, or has no usable project_path, is refused, not skipped: skipped,
    # its production rules never applied, and the guard cannot tell which project, so which policy, covers a call.
    projects = []
    for f in sorted(glob.glob(os.path.join(pdir, "*.claude.json"))):
        try:
            with open(f, encoding="utf-8") as fh:
                prof = json.load(fh)
        except Exception as e:
            raise ValueError("%s cannot be read (%s: %s), so the guard cannot tell which production rules apply"
                             % (f, type(e).__name__, re.sub(r"\s+", " ", str(e))[:160]))
        if not (isinstance(prof, dict) and isinstance(prof.get("project_path"), str) and prof["project_path"]):
            raise ValueError("%s has no project_path string, so the guard cannot tell which project it covers or which "
                             "production rules apply" % f)
        pp = expand_project_path(prof["project_path"], root, stack)
        if not os.path.isabs(pp):
            raise ValueError("%s: project_path %r is neither absolute, ~/..., <ROOT>/... nor <STACK>/..., so the guard cannot tell which "
                             "project it covers or which production rules apply" % (f, prof["project_path"]))
        entry = {"file": f, "project_path": os.path.realpath(pp)}
        if "production" in prof:
            entry["production"] = prof["production"]
        projects.append(entry)
    return {"adapter": adapter, "timeout_s": t, "rules": rules, "notify": doc.get("notify"), "projects": projects}


def consent_project(projects, cwd):
    """The project `cwd` is in: the one with the deepest project_path that contains it."""
    cwd = os.path.realpath(cwd)
    inside = [p for p in projects if cwd == p["project_path"] or cwd.startswith(p["project_path"].rstrip("/") + "/")]
    return max(inside, key=lambda p: len(p["project_path"])) if inside else None


# ------------------------------------------------------------------ what matches a consent rule (1.1 U1b)
#
# A Bash call matches when one of its commands is a `git push` to a production branch, or starts with an
# entry of the project's `production.commands`; an MCP call matches when the tool is named by an entry.
# The project of a command is the deepest project that holds the directory it runs in (the payload's cwd,
# moved by `cd`, `git -C`, `env -C`), or, for a worktree kept elsewhere, the project of its main checkout.
# A directory the guard cannot read (`cd $X`) is unknown, and an unknown directory fails closed: every
# project with a `production` is looked at. The commands come from the guard's own parsers (segments in
# both cuts, prefixes, nested shells); only the directory walk is new, because the write check's walk
# answers a different question. Nothing here opens a window: U1c does.
# Not read, by design or for want of a parser (each one is a way past the window; none is asserted): a git alias
# (`git config alias.p push`, then `git p origin main`: the cheap exit needs the word `push`), `--git-dir` and
# `--work-tree` (the directory is the cwd's), a script that pushes inside (name it in production.commands, 1.1
# section 8), and a Bash call whose text hides `push` behind a variable or a substitution.
CONSENT_SHELLS = ("bash", "sh", "zsh", "dash", "ksh", "su")  # shells that run the body of a `-c`
CONSENT_RUNNERS = ("bash", "sh", "zsh", "dash", "ksh", "source", ".")  # `bash X` runs X
CONSENT_DEPTH = 6  # nested shells read; a body deeper than this is refused as unreadable
CONSENT_DIRS = 16  # places a command may run in, before they are all "unknown"
UNREADABLE_REFSPEC = re.compile(r"[$`*?\[]")
GIT_CAP_S = 5
CONSENT_GIT = {"dead": False}  # a git call that timed out: the rest of this hook call do not wait for git again
CONSENT_RESOLVED = {}


def consent_git(d, *args):
    """The stdout of `git ARGS` run in d, or None when it fails, when d is unknown or missing, or when it
    takes more than GIT_CAP_S seconds. After one timeout git is not called again during this hook call."""
    if d is None or CONSENT_GIT["dead"]:
        return None
    try:
        proc = subprocess.Popen(["git"] + list(args), cwd=d, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                stdin=subprocess.DEVNULL, text=True, start_new_session=True,
                                env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_OPTIONAL_LOCKS="0"))
    except (OSError, ValueError):
        return None
    try:
        out, _ = proc.communicate(timeout=GIT_CAP_S)
    except subprocess.TimeoutExpired:
        CONSENT_GIT["dead"] = True
        try:
            os.killpg(proc.pid, signal.SIGKILL)  # the group: a child of git would hold the pipe open
        except OSError:
            pass
        proc.kill()
        proc.communicate()
        return None
    return out.strip() if proc.returncode == 0 else None


def _consent_unique(dirs):
    out = list(dict.fromkeys(dirs))
    return out if len(out) <= CONSENT_DIRS else [None]


def _consent_dir(d, rel, env):
    """The directory a command is in after moving from d by rel (a cd argument, `git -C`, `env -C`);
    None when it cannot be read."""
    if not rel:
        return d
    x = expand(rel, env)
    if x is None or x == "-" or UNREADABLE_DIR.search(x):
        return None
    if os.path.isabs(x):
        return os.path.normpath(x)
    return os.path.normpath(os.path.join(d, x)) if d else None


def consent_bodies(words):
    """The command lines a shell in words runs: the argument of its `-c`, `eval`'s arguments joined, and
    the quoted lines nested_bodies finds."""
    name, out = os.path.basename(words[0]), []
    if name == "eval" and len(words) > 1:
        out.append(" ".join(words[1:]))
    if name in CONSENT_SHELLS:
        for i, a in enumerate(words[1:], 1):
            if a.startswith("-") and not a.startswith("--") and "c" in a[1:] and i + 1 < len(words):
                out.append(words[i + 1])
                break
    return out + [b for b in nested_bodies(words) if b not in out]


def consent_commands(text, dirs, env=None, depth=0):
    """Every command `text` runs, as (its words with the prefixes stripped, the directories it may run in,
    the variables it sees); (None, dirs, env) stands for a nested body deeper than CONSENT_DEPTH. The
    directories follow `cd` as the shell does: after `cd X &&` the command is in X, and after `cd X ;` it
    may be in X or where it was, because a cd that fails changes nothing."""
    text = re.sub(r"\\\r?\n", " ", text)
    items, seen = [], set()
    blind = (SEGMENT_SPLIT.split(text), SEGMENT_SPLIT.findall(text))
    for (segs, seps), split_pipes in ((split_unquoted_seps(text, SEGMENT_SPLIT), pipeline), (blind, PIPE.split)):
        _consent_walk(segs, seps, split_pipes, dirs, env or {"HOME": HOME}, depth, items, seen)
    return items


def _consent_walk(segs, seps, split_pipes, dirs, env, depth, items, seen):
    dirs, env, groups = list(dirs), dict(env), []
    for i, seg in enumerate(segs):
        seg, opens, closes = group_marks(seg)
        groups += [(kind, list(dirs), dict(env)) for kind in opens]
        words = ungroup(split_words(seg) or [])
        prev, nxt = (seps[i - 1].strip() if i else ""), (seps[i].strip() if i < len(seps) else "")
        if len(dirs) == 1 and dirs[0]:
            env["PWD"] = dirs[0]
        else:
            env.pop("PWD", None)
        if len(words) == 1 and ASSIGNMENT.match(words[0]):
            k, v = words[0].split("=", 1)
            v = expand(v, env)
            if v is not None:
                env[k] = v
        elif words and words[0] in ("cd", "pushd"):
            args = [w for w in words[1:] if not w.startswith("-") or w == "-"]
            moved = [_consent_dir(d, args[0] if args else "~", env) for d in dirs]
            dirs = _consent_unique(moved if nxt == "&&" and prev != "||" else dirs + moved)
        else:
            for part in split_pipes(seg):
                _consent_part(part, dirs, env, depth, items, seen)
        for closer in closes:
            if groups:
                kind, saved_dirs, saved_env = groups.pop()
                if kind == "(" and closer == ")":
                    dirs, env = saved_dirs, saved_env


def _consent_part(part, dirs, env, depth, items, seen):
    assigns, words, _, chdir = command_words(ungroup(split_words(part) or []))
    if not words:
        return
    inner = dict(env)
    for k, v in assigns:
        v = expand(v, env)
        if v is not None:
            inner[k] = v
    where = _consent_unique([_consent_dir(d, chdir, inner) for d in dirs])
    key = (tuple(words), tuple(where))
    if key not in seen:
        seen.add(key)
        items.append((words, where, inner))
    for body in consent_bodies(words):
        if depth >= CONSENT_DEPTH:
            items.append((None, where, inner))
        else:
            items.extend(consent_commands(body, where, inner, depth + 1))


def _consent_entries(p):
    """The strings of a project's production.commands (a project whose production is not valid has none:
    the project that is used is checked by production_error)."""
    prod = p.get("production")
    if isinstance(prod, dict) and isinstance(prod.get("commands"), list):
        return [c for c in prod["commands"] if isinstance(c, str)]
    return []


def _consent_name(p):
    return os.path.basename(p["file"])[:-len(".claude.json")]


def _consent_resolve(cfg, d):
    """The projects with a `production` that a command run in d belongs to: the one that holds d, else the
    one of the main checkout of the worktree d is in; with d unknown, all of them. ValueError when one of
    them has an invalid production."""
    if d in CONSENT_RESOLVED:
        return CONSENT_RESOLVED[d]
    if d is None:
        found = [p for p in cfg["projects"] if "production" in p]
    else:
        p = consent_project(cfg["projects"], d)
        if p is None:
            common = consent_git(d, "rev-parse", "--path-format=absolute", "--git-common-dir")
            if common:
                p = consent_project(cfg["projects"], os.path.dirname(common.rstrip("/")))
        found = [p] if p else []
    for p in found:
        err = production_error(p["production"]) if "production" in p else None
        if err:
            raise ValueError("%s: %s" % (p["file"], err))
    CONSENT_RESOLVED[d] = [p for p in found if "production" in p]
    return CONSENT_RESOLVED[d]


def consent_push_args(args):
    """(remote or None, refspecs, flags) of the words after `git push`. The flags are the names of the
    options that change what a push does: dry-run, all (also --mirror and --branches), tags, delete, force."""
    flags, positional, i, only_positional, repo = set(), [], 0, False, None
    while i < len(args):
        a, i = args[i], i + 1
        if only_positional or not a.startswith("-") or a == "-":
            positional.append(a)
        elif a == "--":
            only_positional = True
        elif a.startswith("--"):
            name, eq, value = a.partition("=")
            if name in ("--all", "--branches", "--mirror"):
                flags.add("all")
                if name == "--mirror":
                    flags.add("mirror")
            elif name == "--tags":
                flags.add("tags")
            elif name == "--delete":
                flags.add("delete")
            elif name == "--dry-run":
                flags.add("dry-run")
            elif name == "--force" or name.startswith("--force-with-lease") or name == "--force-if-includes":
                flags.add("force")
            elif name in ("--repo", "--receive-pack", "--exec", "--push-option", "--recurse-submodules"):
                if not eq and i < len(args):
                    value, i = args[i], i + 1
                if name == "--repo":
                    repo = value
        else:
            for j, c in enumerate(a[1:], 1):
                if c == "f":
                    flags.add("force")
                elif c == "d":
                    flags.add("delete")
                elif c == "n":
                    flags.add("dry-run")
                elif c == "o":
                    i += 0 if a[j + 1:] or i >= len(args) else 1
                    break
    if repo is None and positional:
        repo, positional = positional[0], positional[1:]
    specs, k = [], 0
    while k < len(positional):
        if positional[k] == "tag" and k + 1 < len(positional):  # `tag NAME` is refs/tags/NAME
            flags.add("tags")
            k += 2
            continue
        specs.append(positional[k])
        k += 1
    return repo, specs, flags


def consent_push_line(d, remote, src, dst):
    """What pushing src to remote/dst changes: the short sha of src and the commits the remote lacks."""
    where, src = "%s/%s" % (remote, dst), (src[len("refs/heads/"):] if src.startswith("refs/heads/") else src)
    ref = src if re.match(r"^[A-Za-z0-9_][A-Za-z0-9_./@^~{}-]*$", src or "") else None
    pattern = "--remotes=%s" % remote if re.match(r"^[A-Za-z0-9_.-]+$", remote) else "--remotes"
    sha = consent_git(d, "rev-parse", "--verify", "--short", ref) if ref else None
    count = consent_git(d, "rev-list", "--count", ref, "--not", pattern) if ref else None
    if sha is None or count is None or not count.isdigit():
        return "push to %s: could not read what is pushed (git failed or took more than %d s); asking anyway" % (
            where, GIT_CAP_S)
    n = int(count)
    if n == 0:
        return "push to %s: %s (%s), nothing that %s lacks" % (where, src, sha, remote)
    subjects = (consent_git(d, "log", "--format=%s", "-n", "5", ref, "--not", pattern) or "").splitlines()
    text = "; ".join('"%s"' % s[:80] for s in subjects)
    more = " and %d more" % (n - len(subjects)) if n > len(subjects) else ""
    return "push to %s: %s (%s), %d commit(s) that %s lacks: %s%s" % (where, src, sha, n, remote, text, more)


def consent_push(args, d, branches):
    """(matches, changes) of `git push ARGS` run in directory d (None when unknown) against the production
    `branches`. Not a match: --dry-run, a push of tags only, a push to any other branch. A match that cannot
    be read to the end (a refspec with `$`, a backtick or a glob; git failing or taking more than GIT_CAP_S
    seconds) is still a match, and says so."""
    remote, specs, flags = consent_push_args(args)
    if "dry-run" in flags:
        return False, []
    if "all" in flags:
        rem = remote or "origin"
        changes = ["%s pushes every local branch to %s, production branches included (%s)" % (
            "--mirror" if "mirror" in flags else "--all", rem, ", ".join(branches))]
        if "mirror" in flags:
            changes.append("--mirror also deletes on %s every branch no local one matches, and overwrites the rest" % rem)
        for b in branches:
            if consent_git(d, "rev-parse", "--verify", "--quiet", "refs/heads/" + b) is not None:
                changes.append(consent_push_line(d, rem, b, b))
        return True, changes
    if not specs:
        if "tags" in flags:
            return False, []
        if consent_git(d, "config", "--get", "push.default") == "matching":
            return True, ["push.default is matching: every branch the remote also has is pushed, %s included" % (
                ", ".join(branches))]
        up = consent_git(d, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{push}")
        if up:
            rem = remote or (up.split("/", 1)[0] if "/" in up else "origin")
            dst = up[len(rem) + 1:] if up.startswith(rem + "/") else up.split("/", 1)[-1]
        else:
            cur = consent_git(d, "rev-parse", "--abbrev-ref", "HEAD")
            if cur is None:
                return True, ["could not read which branch a plain `git push` updates (git failed or took more "
                              "than %d s); asking anyway" % GIT_CAP_S]
            rem, dst = remote or "origin", cur
        if dst not in branches:
            return False, []
        changes = [consent_push_line(d, rem, "HEAD", dst)]
        return True, changes + (["--force: rewrites %s/%s" % (rem, dst)] if "force" in flags else [])
    changes, rem = [], remote or "origin"
    for s in specs:
        plus, body = s.startswith("+"), s.lstrip("+")
        if UNREADABLE_REFSPEC.search(body):
            changes.append("refspec %r cannot be read before it runs; treated as a push to production (%s)" % (
                s, ", ".join(branches)))
            continue
        src, _, dst = body.partition(":") if ":" in body else (body, "", body)
        if "delete" in flags and ":" not in body:
            src = ""
        dst = dst or src
        if ":" not in body and body in ("HEAD", "@") and "delete" not in flags:
            cur = consent_git(d, "rev-parse", "--abbrev-ref", "HEAD")
            if cur == "HEAD":
                continue  # detached: git refuses the push
            if cur is None:
                changes.append("could not read the current branch for %r (git failed or took more than %d s); "
                               "treated as a push to production (%s)" % (s, GIT_CAP_S, ", ".join(branches)))
                continue
            src, dst = "HEAD", cur
        if dst.startswith("refs/heads/"):
            dst = dst[len("refs/heads/"):]
        if dst not in branches:
            continue
        if "delete" in flags or not src:
            changes.append("delete %s/%s: the branch is removed from the remote" % (rem, dst))
        else:
            changes.append(consent_push_line(d, rem, src, dst))
            if plus or "force" in flags:
                changes.append("--force: rewrites %s/%s" % (rem, dst))
    return bool(changes), changes


def consent_program(words, d):
    """(the command words with `bash X`/`source X` taken as X and a leading ./ dropped, the absolute path of
    the program word when it is a path, else None) of a command run in d."""
    w = list(words)
    if os.path.basename(w[0]) in CONSENT_RUNNERS and len(w) > 1 and not w[1].startswith("-"):
        w = w[1:]
    while w[0].startswith("./"):
        w[0] = w[0][2:]
    path = w[0] if os.path.isabs(w[0]) else (os.path.join(d, w[0]) if d and "/" in w[0] else None)
    return w, (os.path.normpath(path) if path else None)


def consent_command_hit(words, d, project_path, entry):
    """True when the words of entry begin the command `words` run in d: `bash X` and `source X` count as
    X, `./X` as X, a path inside the project as the path from its root, and the path of a program
    elsewhere (/usr/bin/gh) as its name."""
    ew = split_words(entry) or entry.split()
    if not ew or not words:
        return False
    w, path = consent_program(words, d)
    names = {w[0]}
    if d and "/" not in w[0] and not os.path.isabs(w[0]):
        path = os.path.normpath(os.path.join(d, w[0]))  # `bash deploy.sh` from the directory that holds it
    if path:
        if project_path and (path == project_path or path.startswith(project_path.rstrip("/") + "/")):
            names.add(os.path.relpath(path, project_path))
        elif os.path.isabs(w[0]):
            names.add(os.path.basename(w[0]))
    efirst = ew[0]
    while efirst.startswith("./"):
        efirst = efirst[2:]
    return efirst in names and ew[1:] == w[1:len(ew)]


def consent_match(cfg, payload):
    """The consent rules a tool call matches: a list of {"rule": the rule of gateway.json, "project": the
    project's name, "kind": push | command | mcp, "changes": [what it changes, one line each]}; [] when it
    matches none. ValueError when the production of a project it needs is invalid. The cheap exit comes first:
    a Bash call with no `push` and no program of a production command in it, an MCP tool no project names."""
    tool, ti, projects = payload.get("tool_name"), payload.get("tool_input"), cfg["projects"]
    ti = ti if isinstance(ti, dict) else {}
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) and payload.get("cwd") else PROJECT
    rule_of = {}
    for r in cfg["rules"]:
        rule_of.setdefault(r["match"], r)
    CONSENT_GIT["dead"] = False
    CONSENT_RESOLVED.clear()
    if not any("production" in p for p in projects) or not isinstance(tool, str):
        return []
    if tool.startswith("mcp__"):
        rule = rule_of.get("production.commands")
        named = [p for p in projects if tool in _consent_entries(p)]
        if not rule or not named:
            return []
        mine = consent_project(projects, cwd)
        prof = mine if mine in named else named[0]
        problem = production_error(prof["production"])
        if problem:
            raise ValueError("%s: %s" % (prof["file"], problem))
        changes = ["tool %s, project %s" % (tool, _consent_name(prof))]
        for key in ("sql", "query"):
            if isinstance(ti.get(key), str) and ti[key].strip():
                lines = ti[key].splitlines()
                changes += ["%s: %s" % (key, line) for line in lines[:10]]
                if len(lines) > 10:
                    changes.append("%s: ... and %d more lines" % (key, len(lines) - 10))
        return [{"rule": rule, "project": _consent_name(prof), "kind": "mcp", "changes": changes}]
    command = ti.get("command")
    if tool not in SHELL_TOOLS or not isinstance(command, str) or not command.strip():
        return []
    needles = ["push"]
    for p in projects:
        for e in _consent_entries(p):
            ew = [] if e.startswith("mcp__") else (split_words(e) or e.split())
            if ew:
                needles.append(os.path.basename(ew[0]))
    if not any(n in t for n in needles for t in (command, re.sub(r"['\"\\]", "", command))):
        return []
    push_rule, cmd_rule = rule_of.get("production.branches"), rule_of.get("production.commands")
    matches, seen = [], set()

    def add(rule, project, kind, changes):
        key = (kind, rule["id"], project, tuple(changes))
        if key not in seen:
            seen.add(key)
            matches.append({"rule": rule, "project": project, "kind": kind, "changes": changes})

    for words, dirs, env in consent_commands(strip_prose(command), [os.path.realpath(cwd)]):
        for d in dirs:
            profs = _consent_resolve(cfg, d)
            if words is None:
                rule = cmd_rule or push_rule
                if profs and rule:
                    add(rule, "+".join(_consent_name(p) for p in profs), "command",
                        ["the command nests shells more than %d deep, so it cannot be read; asking" % CONSENT_DEPTH])
                continue
            if os.path.basename(words[0]) == "git" and push_rule:
                args = []
                for a in words[1:]:
                    e = expand(a, env) if a.startswith("~") or "$" in a else a
                    args.append(a if e is None else e)  # a variable the guard cannot read stays `$X`: unreadable
                where, rest = git_subcommand(args)
                if rest and rest[0] == "push":
                    wd = _consent_dir(d, where, env)
                    pprofs = _consent_resolve(cfg, wd)
                    branches = sorted({b for p in pprofs for b in p["production"].get("branches", [])})
                    if branches:
                        hit, changes = consent_push(rest[1:], wd, branches)
                        if hit:
                            add(push_rule, "+".join(_consent_name(p) for p in pprofs), "push", changes)
            if cmd_rule:
                # A script named by its absolute path belongs to the project that holds it, wherever it runs from.
                script = consent_program(words, d)[1]
                holders = _consent_resolve(cfg, os.path.dirname(script)) if script else []
                for p in profs + [h for h in holders if h not in profs]:
                    for entry in _consent_entries(p):
                        if not entry.startswith("mcp__") and consent_command_hit(words, d, p["project_path"], entry):
                            add(cmd_rule, _consent_name(p), "command",
                                ["the command begins with `%s`, a production command of project %s" % (
                                    entry, _consent_name(p))])
    return matches


def consent_error(why):
    """Refuses the call: stderr starts with CONSENT_ERROR, on one line, with the way back."""
    sys.stderr.write("CONSENT_ERROR: %s. Every call is refused until it is fixed; instead of retrying or going "
                     "around it, tell the user what you wanted to run. Fix: edit that file in plasma (the Edit "
                     "tool is free). To switch the window off: set integrations.consent to false in "
                     "config/plasma.json and run `plasma sync --apply --all`, which removes the hook row.\n" % why)
    sys.exit(2)


def consent_main():
    try:
        cfg = consent_config(PLASMA)
    except ValueError as e:
        consent_error(str(e))
    raw = sys.stdin.read()
    # A tool event the hook cannot read is refused, never read as {} (which matched nothing and let the call through).
    try:
        payload = json.loads(raw)
    except ValueError as e:
        consent_error("the hook's stdin is not a JSON tool event (%s), so the call could not be looked at" % _one_line(str(e), 120))
    if not isinstance(payload, dict):
        consent_error("the hook's stdin is a JSON %s, not a tool event object, so the call could not be looked at"
                      % type(payload).__name__)
    cwd = payload.get("cwd")
    prof = consent_project(cfg["projects"], cwd if isinstance(cwd, str) and cwd else PROJECT)
    if prof and "production" in prof:
        err = production_error(prof["production"])
        if err:
            consent_error("%s: %s" % (prof["file"], err))
    try:
        matches = consent_match(cfg, payload)
    except ValueError as e:
        consent_error(str(e))
    except Exception as e:  # a parser that fails on a call must not wave it through: onFailure would block it anyway
        consent_error("the consent rules failed on this call (%s: %s)" % (type(e).__name__, e))
    if matches:
        consent_decide(cfg, payload, matches)


# ------------------------------------------------------------------ the window itself (1.1 U1c)
# A call that matches a rule is asked about: PLASMA_CONSENT=unattended blocks it with no window; otherwise
# the request is written, the adapter runs with a cap of consent.timeout_s and only its exit 0 lets the call
# through. Every decision, and every failure to get one, is one line of consent.log and one stderr line that
# says not to retry or go around it. The adapter is the only thing that talks to a person.
CONSENT_COMMAND_LOG = 200  # characters of the command in the log line
CONSENT_ARGS_CAP = 2000  # characters of an MCP tool's arguments in the request
CONSENT_TELL = "Do not retry it or work around it; tell the user what you wanted to run: %s"


def _one_line(text, cap=None):
    text = re.sub(r"\s+", " ", text)
    return text if cap is None else text[:cap]


def consent_request(payload, matches):
    """The request of section 4: {project, cwd, session_id, command, what, changes, risks, requested_at}."""
    tool, ti = payload.get("tool_name"), payload.get("tool_input")
    ti = ti if isinstance(ti, dict) else {}
    uniq = lambda seq: list(dict.fromkeys(seq))
    what = " + ".join(uniq(m["rule"]["label"] for m in matches))
    if tool.startswith("mcp__"):
        command = "%s %s" % (tool, json.dumps(ti, ensure_ascii=False, default=str)[:CONSENT_ARGS_CAP])
    else:
        command = ti["command"]
        if isinstance(ti.get("description"), str) and ti["description"].strip():
            what += ": " + ti["description"].strip()
    cwd, sid = payload.get("cwd"), payload.get("session_id")
    return {"project": " + ".join(uniq(m["project"] for m in matches)),
            "cwd": cwd if isinstance(cwd, str) and cwd else PROJECT,
            "session_id": sid if isinstance(sid, str) else "",
            "command": command, "what": what,
            "changes": uniq(c for m in matches for c in m["changes"]),
            "risks": uniq(r for m in matches for r in m["rule"]["risks"]),
            "requested_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


def consent_log(decision, digest, request, rule_ids):
    """One TSV line: date, decision, sha256[:12] of the request, project, rule ids, command[:200]. Returns None,
    or the reason it could not be written."""
    fields = [request["requested_at"], decision, digest, request["project"], rule_ids]
    line = "\t".join([_one_line(f) for f in fields] + [_one_line(request["command"], CONSENT_COMMAND_LOG)]) + "\n"
    try:
        os.makedirs(os.path.join(HOME, ".plasma", "state"), exist_ok=True)
        fd = os.open(os.path.join(HOME, ".plasma", "state", "consent.log"), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        try:
            os.write(fd, line.encode("utf-8"))
        finally:
            os.close(fd)
    except OSError as e:
        return "%s: %s" % (type(e).__name__, e)
    return None


def consent_ask(adapter, path, timeout_s, errpath):
    """Runs the adapter with the request's path as $1 and returns (answer, reason). Its exit says: 0 approved, 1
    declined, 4 timeout (nobody answered), anything else error, with the first line of its stderr (kept in
    errpath, 200 characters) as the reason. It may take no more than timeout_s: past that it and everything it
    started are killed and the answer is timeout. OSError when it cannot start."""
    with open(errpath, "wb") as errfile:
        proc = subprocess.Popen([adapter, path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=errfile, start_new_session=True)
        try:
            code = proc.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except OSError:
                proc.kill()
            proc.wait()
            return "timeout", ""
    with open(errpath, "rb") as fh:
        reason = _one_line(fh.read(4096).decode("utf-8", "replace").strip().split("\n")[0], CONSENT_COMMAND_LOG)
    return {0: "approved", 1: "declined", 4: "timeout"}.get(code, "error"), (
        "the adapter exited %s: %s" % (code, reason or "it gave no reason on stderr"))


def consent_decide(cfg, payload, matches):
    request = consent_request(payload, matches)
    text = json.dumps(request, ensure_ascii=False, indent=2) + "\n"
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]
    rule_ids = "+".join(dict.fromkeys(m["rule"]["id"] for m in matches))

    def finish(decision, prefix=None, why=""):
        failed = consent_log(decision, digest, request, rule_ids)
        if prefix:
            sys.stderr.write("%s %s. %s\n" % (prefix, why, CONSENT_TELL % _one_line(request["command"], CONSENT_COMMAND_LOG)))
        if failed:  # the answer stands: the user said it, and a full disk is not a reason to overrule them
            sys.stderr.write("consent.log could not be written (%s)\n" % failed)
        if prefix:
            sys.exit(2)

    if os.environ.get("PLASMA_CONSENT") == "unattended":
        finish("unattended", "CONSENT_UNATTENDED:", "%s needs the user's approval and nobody is here to give it" % request["what"])
    adapter, runtime = cfg["adapter"], os.environ.get("XDG_RUNTIME_DIR")
    if not (os.path.isfile(adapter) and os.access(adapter, os.X_OK)):
        finish("error", "CONSENT_ERROR:", "the adapter %s does not exist or is not executable; fix consent.adapter in "
               "config/gateway.json" % adapter)
    if not runtime or not os.path.isabs(runtime) or not os.path.isdir(runtime):
        finish("error", "CONSENT_ERROR:", "XDG_RUNTIME_DIR is not set to a directory (%r), so the request has nowhere "
               "private to go" % runtime)
    folder = answer = reason = None
    try:
        folder = tempfile.mkdtemp(prefix="plasma-consent-", dir=runtime)  # mode 700
        path = os.path.join(folder, "request.json")
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        answer, reason = consent_ask(adapter, path, cfg["timeout_s"], os.path.join(folder, "stderr"))
    except OSError as e:
        finish("error", "CONSENT_ERROR:", "the window could not be opened (%s: %s)" % (type(e).__name__, e))
    finally:
        if folder:
            shutil.rmtree(folder, ignore_errors=True)
    if answer == "timeout":
        finish("timeout", "CONSENT_TIMEOUT:", "no answer within %d s to %s" % (cfg["timeout_s"], request["what"]))
    if answer == "declined":
        finish("declined", "CONSENT_DECLINED:", "the user did not approve %s" % request["what"])
    if answer == "error":
        finish("error", "CONSENT_ERROR:", "the window could not ask: %s" % reason)
    finish("approved")


if __name__ == "__main__":
    consent_main()
