#!/usr/bin/env python3
"""guard_tool_use.py — PreToolUse security guard, the core every guarded project shares
(.apex/durable/command-guard-design.md). Exit 2 + one stderr line refuses the tool call.

Reads the PreToolUse payload on stdin as UTF-8: Claude Code's and Codex's (tool_name, tool_input, cwd), or agy's
(toolCall: {name, args}, cwd), which it answers on stdout ({"decision": "deny"}); a payload it cannot read, and a crash,
are refused. PROJECT is CLAUDE_PROJECT_DIR, which Claude Code sets for hooks; alerts land in ~/.plasma/logs, where
security_audit.py reads them. Handles the Claude tool names (Bash, PowerShell, Read, Write, Edit, ...), Codex's
apply_patch, agy's (run_command, view_file, write_to_file, ...) and the Gemini equivalents. plasma wires it for Claude
Code and agy only: it can read a Codex call, but a Codex session has no guard.

The rules, each one on the words of a command (one shlex tokenizer, no model of bash):
  K1  a credential store named in a shell command, the store directories included;
  K2  a file tool on a protected path, as given, joined to the cwd and through links;
  K3  a git-hook bypass, and every `git config` call that is not a plain read (the config is shared by every worktree);
  K4  a shell write to the guard's wiring or the git hooks, or into the engine checkout, ~/stack or ~/.plasma, judged by write
      intent (a `>` redirect or a write verb);
  K5  a stored credential printed to stdout: a keyring entry, a login token (`gh auth token`) or an MCP server's
      environment (`claude mcp get`); KEYRING lists the commands;
  K6  plasma's own commands that take a guard away, `plasma config --off option:command_guard` and `plasma uninstall`, when
      they write: with --apply or --yes. Switching a guard on, and a dry-run, pass.

This is an EXTRA layer that steers agents, not the boundary. The credential stores have real boundaries elsewhere:
Claude Code's native deny rules for the file tools (plasma/hooks.py SECRET_DENY) and, on Linux, a sandbox that hides
them. A name built at run time, a glob, a script written now and run later, and an unknown writer get past a word
rule; the suite lists them as KNOWN_GAPS. Every check always ENFORCES: the project turns the guard off, and a command
it refuses that the user wants run, the user runs himself.
"""
import importlib.util
import json
import os
import posixpath
import re
import shlex
import sys
import tempfile


def _crashed(kind, err, tb):
    # Claude Code and Codex run a call whose hook exits 1 (an uncaught exception) unchecked; exit 2 refuses it in both,
    # and agy refuses on any exit but 0. Set before the module's own top-level code runs, which can raise too.
    sys.stderr.write("guard_tool_use: BLOCKED - the guard crashed on this call (%s: %s), so it is refused. Instead of "
                     "retrying or going around it, tell the user what you wanted to run\n"
                     % (kind.__name__, " ".join(str(err).split())[:200]))
    sys.stderr.flush()
    os._exit(2)


if __name__ == "__main__":
    sys.excepthook = _crashed

# The engine: this file lives in <engine>/hooks/. The person's setup is the stack (~/stack) and the machine's
# data the machine folder (~/.plasma), whose logs/ holds the alert log.
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLASMA = os.path.realpath(ROOT)
# The repository this guard protects: CLAUDE_PROJECT_DIR, which Claude Code sets for hooks,
# else the directory the hook was started in. Never this file's location, which is plasma.
PROJECT = os.path.realpath(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
HOME = os.path.realpath(os.path.expanduser("~"))


def home_names(name):
    """~/NAME and, when it is a link or sits behind one, its real path: a tool may reach the folder by either."""
    own = os.path.join(HOME, name)
    return list(dict.fromkeys([own, os.path.realpath(own)]))


STACKS, MACHINES = home_names("stack"), home_names(".plasma")
# The directory the tool call runs in; set from the payload in main().
CWD = [PROJECT]


# The OS's own folders the environment names in a short spelling, as (short, long) pairs: set by os_prefixes() below.
OS_PREFIXES = []


def norm(text):
    """How every word and path is compared: lowercase, with `\\` as `/`, and a short spelling of the OS's own folders
    (OS_PREFIXES) in its long form, so every matcher sees the paths it knows."""
    t = text.lower().replace("\\", "/")
    return expand_os_prefixes(t) if OS_PREFIXES and "~" in t else t


_DEVICE = re.compile(r"^//[?.]/(unc/)?")
# MSYS's `/c/` and `//c/`, and WSL's `/mnt/c/`, are the drive `c:`.
_MSYS_DRIVE = re.compile(r"^/{1,2}(?:mnt/)?([a-z])(?=/|$)")


def _names(p):
    """p with each name's NTFS stream (`:$DATA`, `::$INDEX_ALLOCATION`, any `:name`; a drive's colon is not one) and its
    trailing dots and spaces dropped, and `.`, `..` and doubled separators resolved."""
    drive, p = (p[:2], p[2:]) if re.match(r"^[a-z]:", p) else ("", p)
    names = [n if n in (".", "..") else n.split(":", 1)[0].rstrip(" .") or n for n in p.split("/")]
    p = "/".join(names)
    return drive + (posixpath.normpath(p) if p else "")


def canon(path):
    """The one spelling of a path that every path matcher compares, after norm(); the guard's copy of the rules of
    plasma/sysutil.py canonical(): the guard imports nothing of plasma, since it runs before every tool call and an engine that does
    not import (mid-rebase) would make it refuse each one, the repair included. The device prefixes `\\\\?\\` and
    `\\\\.\\` and their UNC forms dropped, MSYS's `/c/` and `//c/` and WSL's `/mnt/c/` read as `c:/` (after `.` and `..`
    are resolved, so `/./c/` and `/tmp/../c/` are too), an NTFS stream (`::$DATA`, `:name`) and each name's trailing dots
    and spaces dropped (Windows drops them; a stream can follow a folder too, `.claude::$INDEX_ALLOCATION/x`), `.`, `..`
    and doubled separators resolved."""
    p = norm(path)
    m = _DEVICE.match(p)
    if m:
        return _names(("//" if m.group(1) else "") + p[m.end():])
    return _names(_MSYS_DRIVE.sub(lambda d: d.group(1) + ":", _names(p)))


# An 8.3 short name (`CLAUDE~1`, `MCP~1.JSO`) is another spelling of a long name on a Windows disk that makes them (C: does),
# and Git Bash and cmd open it. No matcher can see through it without the disk, and the disk cannot be asked about a word
# built at run time (`"$PWD/MCP~1.JSO"`), so on Windows the guard refuses the shape itself, in a shell command's words (redirect
# targets and the code in a word included) with no exemption: a path component of 1-6 characters, `~`, digits and optionally `.`
# and 1-3 characters, with or without an extension or a separator. A git command's arguments are no exception: a revision is
# written `HEAD~~`, `HEAD^` or as a hash (a `~` with no digit is not 8.3-shaped). The file
# tools keep the narrower rule (an extension or a separator), their paths being whole paths.
SHORT_NAME = re.compile(r"^[^/\\~]{1,6}~\d+(?:\.[^/\\.]{1,3})?$")
SHORT_NAME_ANY = re.compile(r"^[^~/\\\s]{1,6}~\d+(?:\.[^/\\\s]{1,3})?$")
SHORT_NAME_HINT = ("Instead, write the long name (`dir /x` or `ls -la` lists it): `.mcp.json`, `.claude`, `.git`, `credentials`, "
                   "not CLAUDE~1 or MCP~1.JSO. For a git revision, `HEAD~1` is written `HEAD~~` (one `~` per step back, no digit), `HEAD^` or a "
                   "commit hash.")


def get_long_path(path):
    """GetLongPathNameW of `path`, or None (not Windows, or no such path). Asked about the OS's own folders only (os_prefixes)."""
    if os.name != "nt":
        return None
    import ctypes
    buf = ctypes.create_unicode_buffer(32768)
    n = ctypes.windll.kernel32.GetLongPathNameW(path, buf, len(buf))
    return buf.value if 0 < n < len(buf) else None


def os_prefixes(env=None):
    """[(short form, long form)] of the OS's own folders that the environment names in a short spelling (a profile folder of a
    long or spaced user name is `D:/Accounts/RUNNER~1`, and so is its TEMP), each as `c:/...` and as MSYS's `/c/...`, lowercase, longest
    first. The OS sets those variables, the agent does not; GetLongPathNameW is asked about those values and nothing else. A folder
    that has no long form is left out: its short name stays refused."""
    env = os.environ if env is None else env
    vals = [env.get(k) for k in ("USERPROFILE", "TEMP", "TMP", "LOCALAPPDATA", "APPDATA")]
    vals.append((env.get("HOMEDRIVE") or "") + (env.get("HOMEPATH") or ""))
    out = {}
    for v in vals:
        if not v or "~" not in v or not re.match(r"^(?:[A-Za-z]:|/)", v):
            continue
        short, long = v.lower().replace("\\", "/").rstrip("/"), get_long_path(v)
        if not long or long.lower().replace("\\", "/").rstrip("/") == short:
            continue
        long = long.lower().replace("\\", "/").rstrip("/")
        out[short] = long
        if short[1:2] == ":":  # and MSYS's spelling of a drive
            out["/" + short[0] + short[2:]] = "/" + long[0] + long[2:]
    return sorted(out.items(), key=lambda kv: -len(kv[0]))


OS_PREFIXES = os_prefixes()


def expand_os_prefixes(word):
    """The word with a short spelling of one of the OS's own folders (OS_PREFIXES) written in its long form, so that only what
    follows it is judged: `D:/Accounts/RUNNER~1/AppData/Local/Temp/x.json` passes and `D:/Accounts/RUNNER~1/proj/CLAUDE~1/x` does not."""
    if not OS_PREFIXES or "~" not in word:
        return word
    w = word.replace("\\", "/")
    for short, long in OS_PREFIXES:
        w = re.sub(r"(?<![\w/~.:-])" + re.escape(short) + r"(?=/|$|[\s'\"),;])", lambda m: long, w, flags=re.I)
    return w


def short_name(word, anywhere=False):
    """The 8.3-shaped component of a word, or None. Code inside a word (`open("CLAUDE~1/x.json")`) is read by its pieces too.
    `anywhere`: any such component (a shell command's words); else only one with an extension, or in a word with a separator."""
    word = expand_os_prefixes(word)
    for piece in dict.fromkeys([word] + re.split(r"[\s'\"(),;=:^\[\]{}]+|\.\.+", word)):
        parts = re.split(r"[/\\]", piece)
        hit = next((c for c in parts if (SHORT_NAME_ANY if anywhere else SHORT_NAME).match(c)
                    and (anywhere or len(parts) > 1 or "." in c)), None)
        if hit:
            return hit
    return None


def is_plasma(project):
    """True when the project is plasma's checkout or a linked worktree of it (its `.git` is a file whose `gitdir:`
    points under plasma's .git/worktrees/). plasma's relative paths (`hooks/`, `credentials/`) count only there."""
    if os.path.realpath(project) == PLASMA:
        return True
    try:
        with open(os.path.join(project, ".git"), encoding="utf-8") as fh:
            line = fh.readline(4096).strip()
    except OSError:
        return False
    gitdir = line[len("gitdir:"):].strip() if line.startswith("gitdir:") else ""
    return bool(gitdir) and norm(os.path.realpath(gitdir)).startswith(norm(os.path.join(PLASMA, ".git", "worktrees")) + "/")


IN_PLASMA = is_plasma(PROJECT)


def set_project(path):
    """The project of a harness that names it only in its payload (agy)."""
    global PROJECT, IN_PLASMA
    PROJECT = os.path.realpath(path)
    IN_PLASMA = is_plasma(PROJECT)
    CWD[0] = PROJECT
_HOME = re.escape(norm(HOME))
# A home directory as a command writes it: `~/`, `$HOME/`, `${HOME}/`, HOME's absolute path, and Windows' forms.
HOME_WORD = r"(?<![\w.~-])(?:~|\$home|\$\{home\}|%userprofile%|\$env:userprofile|" + _HOME + r")"

# The last suffix of a tracked env template, which carries placeholder names only:
# `.env.example`, `.env.sample`, `.env.template` and `.env.dist`, after any other suffix
# (e.g. `.env.tunnel.sample`). Only the last suffix counts: `.env.sample.local` and
# `.env.example.local` are secrets and stay blocked.
ENV_TEMPLATE = r"(?:example|sample|template|dist)"
# plasma's credentials/, the real home of every token plasma hands out, whose files
# are not all named secrets.*. Matched by the checkout's own name, so `~/...`, `$HOME/...` and a
# relative `plasma/credentials` are seen as well as the absolute path.
_PLASMA_BASE = os.path.basename(PLASMA).lower()
_PLASMA_NAME = re.escape(_PLASMA_BASE)
PLASMA_CREDENTIALS_PATH = r"/" + _PLASMA_NAME + r"/credentials(?:/|$)"
PLASMA_CREDENTIALS = r"(?:^|[\s/'\"=])" + _PLASMA_NAME + r"/credentials\b"
# plasma's config/secrets*, which SECRET_DENY names with a `*`: secrets.json is a symlink into
# credentials/, but a `secrets.yaml` or a `secrets.json.bak` beside it is the same kind of file.
PLASMA_CONFIG_SECRETS_PATH = r"/" + _PLASMA_NAME + r"/config/secrets"
PLASMA_CONFIG_SECRETS = r"(?:^|[\s/'\"=])" + _PLASMA_NAME + r"/config/secrets"
# The same two stores in their homes: ~/.plasma/credentials (the machine folder) and ~/stack/config/secrets* (the
# stack), by their names and, behind a link, by the real path. The engine's own patterns above stay for a checkout
# that still holds them.
_WORD_START = r"(?:^|[\s/'\"=])"
MACHINE_CREDENTIALS_PATH = "|".join([r"/\.plasma/credentials(?:/|$)"] + [
    re.escape(norm(m)) + r"/credentials(?:/|$)" for m in MACHINES[1:]])
MACHINE_CREDENTIALS = "|".join([_WORD_START + r"\.plasma/credentials\b"] + [
    r"(?:^|[\s'\"=])" + re.escape(norm(m)) + r"/credentials\b" for m in MACHINES[1:]])
# The profile sessions' servers files (`<project>/<profile>.mcp.json`, resolved secrets) under the machine folder's state/.
MACHINE_PROFILE_SETTINGS_PATH = "|".join([r"/\.plasma/state/profile-settings(?:/|$)"] + [
    re.escape(norm(m)) + r"/state/profile-settings(?:/|$)" for m in MACHINES[1:]])
MACHINE_PROFILE_SETTINGS = "|".join([_WORD_START + r"\.plasma/state/profile-settings\b"] + [
    r"(?:^|[\s'\"=])" + re.escape(norm(m)) + r"/state/profile-settings\b" for m in MACHINES[1:]])
_STACK_NAME = re.escape(os.path.basename(STACKS[0]).lower())  # the folder's name as the stack's home spells it, `~/<name>`
STACK_CONFIG_SECRETS_PATH = "|".join([r"/" + _STACK_NAME + r"/config/secrets"] + [re.escape(norm(m)) + r"/config/secrets" for m in STACKS[1:]])
STACK_CONFIG_SECRETS = "|".join([_WORD_START + _STACK_NAME + r"/config/secrets"] + [
    r"(?:^|[\s'\"=])" + re.escape(norm(m)) + r"/config/secrets" for m in STACKS[1:]])
# The folders that hold agy's and Codex's MCP configs (the files are named above; `.codex/` itself is protected for the file tools, but
# not as the bare folder a Grep `path` names), and a glob over them (`.agents`, `.agents/*`, `.gemini/config/*`),
# which a recursive search reads through. `.agents/skills` stays readable.
AGY_STORES = r"/\.(?:agents|gemini/config|codex)/?$|/\.(?:agents|gemini/config|codex)/\*"
# Paths the Read/Write/Edit tools may not touch. An env template is not protected: editing
# it is how a new variable is added.
PROTECTED_FILES = [
    r"/\.mcp\.json", r"/\.gemini/settings\.json",
    # Antigravity's MCP configs, written with every ${VAR} resolved (per project, and the global one).
    r"/\.agents/mcp_config\.json", r"/\.gemini/config/mcp_config\.json",
    r"/\.bashrc", r"/\.bash_profile", r"/\.profile", r"/\.zshrc", r"/profile\.ps1",
    r"\.ssh/", r"\.env(?:\.(?!(?:[^/]*\.)?" + ENV_TEMPLATE + r"$)|$)", r"\.envrc\b", r"credentials\.json",
    # `.env_prod`, `.env2`, `.env-prod`: an env file with another separator, where the name starts.
    r"(?:^|/)\.env(?:[_-](?!(?:[^/]*[._-])?" + ENV_TEMPLATE + r"$)|\d)",
    r"id_rsa", r"id_ed25519", r"\.pem\b", r"\.key\b", r"/\.codex/",
    r"google/chrome/user data", r"mozilla/", r"microsoft/edge/user data",
    # The same stores SECRET_FILES blocks for Bash, also blocked for Read and Grep.
    # None ends in `$`, matching SECRET_FILES: a renamed backup copy (`claude-code.json.bak`,
    # `.npmrc.bak`) holds the same bearer token. `\b` matches the Bash rule so `.npmrc` does
    # not match `.npmrcx`.
    r"ovcli\.conf", r"/claude-code\.json", r"gate\.token", r"secrets\.(?:json|env)",
    r"/\.secrets\b", r"/\.config/gh/hosts\.yml\b", r"/\.npmrc\b",
    # Vercel's store folder (~/.local/share/com.vercel.cli, %APPDATA%\com.vercel.cli\Data) and the GitHub CLI's on
    # Windows (%APPDATA%\GitHub CLI\hosts.yml), the folders themselves too: a Grep over one reads every file in it.
    r"/com\.vercel\.cli(?:/|$)", r"/github cli(?:/|$)",
    # ~/.aws and ~/.kube themselves: a Grep over the folder reads its credentials.
    r"/\.(?:aws|kube)$",
    r"/\.git-credentials\b", r"/\.supabase/access-token\b", r"/\.vercel/auth\.json\b",
    r"supabase/\.temp/", r"/\.aws/credentials\b", r"/\.kube/config\b", r"/\.docker/config\.json\b",
    # Local test/dev credential files (e.g. `.dev-credentials.local`, `e2e-credentials.local`).
    r"credentials[^/]*\.local\b", r"/\.dev-credentials[^/]*$",
    # Additional stores plasma/hooks.py SECRET_DENY denies to Read:
    # ~/.claude.json carries every MCP server's resolved secrets, and its backups beside it.
    r"/\.claude\.json", r"/\.aws/config\b", r"/id_ecdsa", r"/id_dsa", PLASMA_CREDENTIALS_PATH,
    PLASMA_CONFIG_SECRETS_PATH, MACHINE_CREDENTIALS_PATH, STACK_CONFIG_SECRETS_PATH,
    MACHINE_PROFILE_SETTINGS_PATH,
    # agy's config folders as a Grep reaches them (`path`, `glob`).
    AGY_STORES,
]

# Credential stores whose CONTENT must never reach a transcript, matched against each word of a shell command
# (PROTECTED_FILES only reads a file tool's path). A redaction pipeline (`cat <store> | sed ...`) that fails to
# match leaks the raw secret into the transcript and long-term memory, so a read is refused outright.
# id_ecdsa and id_dsa are anchored so ordinary identifiers like `valid_dsa.py` are not matched.
SSH_KEYS = (r"id_rsa\b", r"id_ed25519\b", r"(?<!\w)id_ecdsa\b", r"(?<!\w)id_dsa\b")
# The store directories, the directory itself or anything under it: a recursive read (`grep -r . ~/.aws`,
# `tar -cf - ~/.ssh`) and a `cd` into one are refused at the word; the folders above them are not walked.
# `.ssh` and `.aws` count wherever they are a path segment (`D:\profile\.ssh\`); the others only under a home
# directory, since a project may hold a `.vercel/` or a `.docker/` of its own.
STORE_DIRS = r"(?:^|/)\.(?:ssh|aws)(?:/|$)"
HOME_STORE_DIRS = HOME_WORD + r"/\.(?:kube|docker|config/gh|supabase|vercel)(?:/|$)"
# The same CLIs' stores on Windows, under %APPDATA% as a command writes it.
APPDATA_STORE_DIRS = r"(?:/appdata/roaming|%appdata%|\$env:appdata|\$\{env:appdata\}|\$\{?appdata\}?)/(?:github cli|com\.vercel\.cli)(?:/|$)"
# The same, as a word of a shell command: relative (`.agents`, `.agents/mcp_config.json`) or not.
AGY_STORES_WORD = r"(?:^|[\s/'\"=])\.(?:agents|codex)/?$|(?:^|[\s/'\"=])\.(?:agents|codex)/\*|\.gemini/config/?$|\.gemini/config/\*"
SECRET_FILES = [
    # OpenViking's client config and other server/client configs carrying bearer tokens.
    r"ovcli\.conf", r"claude-code\.json", r"gate\.token", r"cp\.env", r"api\.env",
    r"secrets\.json", r"secrets\.env",
    # `process.env` and `import.meta.env` are JavaScript, not files, and searching source
    # for them is ordinary work. An env template carries placeholder names only and is tracked.
    # A backslash before it is the regex's escape (`process\.env\.X` in a sed or grep pattern), a `/` in the
    # Windows pass, which reads every `\` as `/`.
    r"(?<!process)(?<!process[\\/])(?<!meta)(?<!meta[\\/])\.env(?!(?:\.[\w-]+)*?\." + ENV_TEMPLATE + r"(?![\w.-]))\b",
    # `.env_prod`, `.env2`: the `\b` above lets a `_` or a digit after `env` pass, which keeps
    # `.environment` readable. Only where a name starts, so `cfg.env_file` in code is not one;
    # `.env_example` is a template (`_` as the separator), `.env_example.local` is not.
    r"(?:^|[\s/'\"=])\.env(?=[_\d])(?!(?:[\w-]*[._])?" + ENV_TEMPLATE + r"(?![\w.-]))",
    r"\.envrc\b", r"\.secrets\b",
    r"credentials\.json", *SSH_KEYS, r"\.pem\b",
    # .mcp.json, .codex/config.toml, and common user-level CLI credential stores carry live tokens.
    r"\.mcp\.json", r"\.codex[\\/]config\.toml", r"\.agents/mcp_config\.json", r"\.gemini/config/mcp_config\.json",
    r"\.config/gh/hosts\.yml", r"\.npmrc\b", r"com\.vercel\.cli/(?:data/)?auth\.json", r"github cli/hosts\.yml",
    r"\.git-credentials\b", r"\.supabase/access-token\b", r"\.vercel/auth\.json",
    r"supabase/\.temp/",
    # Cloud and container CLI credential stores.
    r"\.aws/credentials\b", r"\.kube/config\b", r"\.docker/config\.json\b",
    # A test login in a gitignored file, `.dev-credentials.local` or `e2e-credentials.local`.
    # Anchored on the prefix or the suffix, so `grep -rn credentials docs` is not a read.
    r"credentials[^/\s'\"]*\.local\b", r"\.dev-credentials\b",
    # `.claude.json` starts a path segment so project files named `<project>.claude.json` stay
    # readable. A quote before it does not count so code quoting the suffix (`.replace('.claude.json', '')`)
    # is not refused.
    r"(?:^|[\s/=])\.claude\.json", r"\.aws/config\b", PLASMA_CREDENTIALS,
    PLASMA_CONFIG_SECRETS, MACHINE_CREDENTIALS, MACHINE_PROFILE_SETTINGS, STACK_CONFIG_SECRETS, STORE_DIRS, HOME_STORE_DIRS, APPDATA_STORE_DIRS, AGY_STORES_WORD,
]
STORE_ANY = re.compile("|".join("(?:%s)" % p for p in SECRET_FILES))
# In plasma itself, its stores written relatively: `cat credentials/x`, `cd credentials`, `jq . config/secrets.json`.
PLASMA_RELATIVE_STORES = [r"^(?:\./)?credentials(?:/|$)", r"^(?:\./)?config/secrets"]
# Hint when ~/.claude.json is blocked so agents inspect the placeholder-only source configs instead.
HINTS = {p: " For MCP server definitions, read plasma's config/mcp-registry.json and "
            "config/projects/<project>.claude.json, which hold ${VAR} placeholders, not values."
         for p in SECRET_FILES if p.endswith(r"\.claude\.json")}

# ------------------------------------------------------------------ the tokenizer
#
# One shlex pass with comments off (`echo ${#HOME}; cat ~/.claude.json` would lose its second half) and whitespace
# splitting on (`HEAD:hooks/x` and `D:/data/x` stay one word). shlex joins a run of punctuation into one token
# (`);`, `|&`, `>|`, `&>`, `2>&1`'s `>&`), so a token of punctuation only is a redirect when it holds `<` or `>`, and a
# separator otherwise (an empty word, `""`, is neither). `$(cat .env)` comes out as `$ ( cat .env )`, so a
# substitution's command is a stage of its own; one inside double quotes, and a backtick body, is one word, and
# parse() takes its body from the text as written (substitutions()); a heredoc body is more words.
PUNCT = set(";&|()<>\n")
SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
MESSAGE_OPTS = {"--message", "--body", "--title", "--subject", "--notes"}
# Per program, when it is the stage's verb: the subcommands that carry a message (`gh pr create` is two words), its
# short options that take a value, and those of them that are a message.
MESSAGE_TABLE = {"git": ([{"commit", "tag", "notes"}], "mFCct", "m"),
                 "gh": ([{"pr", "issue"}, {"create", "comment", "edit"}], "btBFHRalmp", "bt"),
                 "orca": ([{"orchestration"}, {"send", "reply"}], "", "")}
# A grep's short options that take a value; its pattern operand is skipped, never a file it reads.
GREP_VALUES = {"grep": "ABCDdefm", "egrep": "ABCDdefm", "fgrep": "ABCDdefm", "rg": "ABCEMTdefgjmrt", "git": "ABCefm"}
SUBSTITUTION = re.compile(r"\$\(|`|<\(")
NESTING = 3


def lex(cmd, posix):
    lx = shlex.shlex(cmd, posix=posix, punctuation_chars=";&|()<>\n")
    lx.whitespace, lx.commenters, lx.whitespace_split = " \t\r", "", True
    out = list(lx)
    return out if posix else [t[1:-1] if len(t) > 1 and t[0] == t[-1] and t[0] in "'\"" else t for t in out]


def program(word):
    """A word's program name: its basename, lowercase, without `.exe`, `.cmd` or `.bat`."""
    base = norm(word).rstrip("/").rsplit("/", 1)[-1]
    return re.sub(r"\.(?:exe|cmd|bat)$", "", base)


def cluster(word, values):
    # A short option word as (flags, its first letter in `values`, the rest: that letter's value when not empty), or
    # None: `-nmx` is (n, m, x), `-an` is (an, '', '').
    m = values and re.match(r"^-([a-zA-Z]*?)([%s]|$)(.*)$" % values, word, re.S)
    return m.groups() if m else None


class Stage:
    """The run of tokens between two separators: `words` (redirects taken out), `redirects` as (operator, file
    descriptor or None, target or None), `messages` (the indexes of the words no rule reads: message values and a
    grep's pattern), and `raw` for the fail-closed fallback, where no exception applies."""

    def __init__(self, tokens, raw=False):
        self.words, self.redirects, self.raw = [], [], raw
        i = 0
        while i < len(tokens):
            t = tokens[i]
            if not raw and t and set(t) <= PUNCT and ("<" in t or ">" in t):
                fd = self.words.pop() if self.words and self.words[-1].isdigit() and tokens[i - 1].isdigit() else None
                nxt = tokens[i + 1] if i + 1 < len(tokens) else None
                # `<<`'s next token is a heredoc delimiter, and `>&1`/`>&-` only duplicates a descriptor: no file.
                target = None if nxt is None or t == "<<" or (t.endswith("&") and re.match(r"^(?:\d+|-)$", nxt)) else nxt
                self.redirects.append((t, fd, target))
                i += 2 if nxt is not None else 1
                continue
            self.words.append(t)
            i += 1
        self.messages = set() if raw else self.message_values() | self.grep_pattern()

    def find(self, names):
        """The index of the first word whose program is one of names (wrappers in front change nothing), or None."""
        return next((i for i, w in enumerate(self.words) if program(w) in names), None)

    def command(self):
        """The command word: the first word after leading NAME=value words."""
        i = 0
        while i < len(self.words) and re.match(r"^[A-Za-z_]\w*=", self.words[i]):
            i += 1
        return i

    def verb(self):  # (index, program) of the stage's verb
        w, at = self.words, verb_at(self)
        return at, program(w[at]) if at < len(w) else ""

    def message_values(self):
        # The message values of the verb's subcommands in MESSAGE_TABLE. One with a substitution is checked like any
        # word: the substitution runs.
        w, (at, name) = self.words, self.verb()
        subs, values, message = MESSAGE_TABLE.get(name, ([None], "", ""))
        rest = git_parts(w[at + 1:])[2] if name == "git" else w[at + 1:]
        if len(rest) < len(subs) or any(s is None or r.lower() not in s for r, s in zip(rest, subs)):
            return set()
        # `-m x`, `-am x` and `--body x` take the next word; `-mx` and `--body=x` are their own value.
        cs = {i: cluster(w[i], values) or ("", "", "") for i in range(len(w) - len(rest) + len(subs), len(w))}
        out = {i + (w[i] in MESSAGE_OPTS or (bool(c[1]) and not c[2])) for i, c in cs.items()
               if (c[1] and c[1] in message) or w[i].split("=", 1)[0] in MESSAGE_OPTS}
        return {i for i in out if i < len(w) and not SUBSTITUTION.search(w[i])}

    def grep_pattern(self):
        """A grep's pattern, a text to find and not a file to read: its -e values; with no -e or -f, its first operand
        when every option before it is a flag cluster that takes no value. None after `--` or with a substitution."""
        w, (at, name) = self.words, self.verb()
        if name == "git":
            rest = git_parts(w[at + 1:])[2]
            at = len(w) - len(rest) if rest[:1] == ["grep"] else len(w)
        if name not in GREP_VALUES or any(SUBSTITUTION.search(a) for a in w):
            return set()
        stop = w.index("--", at + 1) if "--" in w[at + 1:] else len(w)
        cs = [cluster(a, GREP_VALUES[name]) if at < i < stop else None for i, a in enumerate(w)]
        es = {i + (not c[2]) for i, c in enumerate(cs) if c and c[1] == "e"}
        if es or any(c and c[1] == "f" for c in cs) or any(a.startswith(("--regexp", "--file")) for a in w[at + 1:stop]):
            return es
        first = next((i for i in range(at + 1, stop) if not w[i].startswith("-")), stop)
        return {first} if first < stop and all(cs[j] and not cs[j][1] for j in range(at + 1, first)) else set()

    def checked(self):
        """The words the rules read: every word but a message value, and every redirect target."""
        return [w for i, w in enumerate(self.words) if i not in self.messages] + [t for _, _, t in self.redirects if t]


# A heredoc body whose delimiter is quoted (`<<'EOF'`) is literal text: bash runs no substitution in it.
QUOTED_HEREDOC = re.compile(r"<<-?[ \t]*(['\"])(\w+)\1[^\n]*\n(.*?)(?:^\t*\2[ \t]*$|\Z)", re.S | re.M)
# `$(cat <<'EOF' ... EOF)`, the message idiom, is that text: its body is dropped from the substitution's code.
CAT_HEREDOC = re.compile(r"\s*cat\s+<<-?[ \t]*(['\"])(\w+)\1[ \t]*\n.*?^\t*\2[ \t]*$", re.S | re.M)


def substitutions(text):
    # The bodies of the `$(...)` and backtick substitutions in a command's text, but for one after a backslash (`\$(`)
    # or in a quoted heredoc body. A quoted `)` does not close one; one left open runs to the end.
    lit = [m.span(3) for m in QUOTED_HEREDOC.finditer(text)]
    free = lambda p: not any(a <= p < b for a, b in lit)  # noqa: E731
    out, j = [m.group(1) for m in re.finditer(r"(?<!(?<!\\)\\)`((?:\\.|[^`\\])*)`?", text) if free(m.start())], 0
    for m in re.finditer(r"(?<!(?<!\\)\\)\$\(", text):
        if m.start() < j or not free(m.start()):
            continue  # inside the last one (parsed with its body), or literal text
        j, depth, quote = m.end(), 1, None
        while j < len(text) and depth:
            ch = text[j]
            quote = (None if ch == quote else quote) if quote else (ch if ch in "'\"" else None)
            depth += 0 if quote or ch in "'\"" else (ch == "(") - (ch == ")")
            j += 1
        body, cat = text[m.end():j - (depth == 0)], CAT_HEREDOC.match(text, m.end(), j)
        out.append(body[cat.end() - m.end():] if cat else body)
    return out


def nested(st):
    """The strings of a stage that a shell will run as code: `sh -c`, `eval`, ssh's remote command, `env -S`,
    `su -c`, `cmd /c`, `powershell -Command`. parse() adds the substitutions' bodies. Nothing else is tokenized again:
    a message never is (one with a substitution is not a message)."""
    w, out = st.words, []
    for i, word in enumerate(w):
        p, rest = program(word), w[i + 1:]
        if p in SHELLS:
            out += [rest[j + 1] for j, a in enumerate(rest[:-1]) if re.match(r"^-[a-z]*c[a-z]*$", a)]
        elif p == "eval" and rest:
            out.append(" ".join(rest))
        elif p == "ssh":
            j = 0
            while j < len(rest) and rest[j].startswith("-"):
                j += 2 if re.match(r"^-[bcDEeFIiJLlmOopQRSWw]$", rest[j]) else 1
            if j + 1 < len(rest):
                out.append(" ".join(rest[j + 1:]))
        elif p == "env":
            out += [rest[j + 1] for j, a in enumerate(rest[:-1]) if a in ("-S", "--split-string")]
            out += [a.split("=", 1)[1] for a in rest if a.startswith("--split-string=")]
        elif p == "su":
            out += [rest[j + 1] for j, a in enumerate(rest[:-1]) if a in ("-c", "--command")]
        elif p == "cmd":
            j = next((j for j, a in enumerate(rest) if a.lower() in ("/c", "/k")), None)
            if j is not None and j + 1 < len(rest):
                out.append(" ".join(rest[j + 1:]))
        elif p in ("powershell", "pwsh"):
            j = next((j for j, a in enumerate(rest) if len(a) > 1 and "-command".startswith(a.lower())), None)
            if j is not None and j + 1 < len(rest):
                out.append(" ".join(rest[j + 1:]))
    return out


def split_stages(tokens, raw=False):
    stages, cur = [], []
    for t in tokens + [";"]:
        if t and set(t) <= PUNCT and "<" not in t and ">" not in t:
            if cur:
                stages.append(Stage(cur, raw))
            cur = []
        else:
            cur.append(t)
    return stages


def parse(cmd, depth=0):
    """(stages, extra): the stages of the POSIX pass with those of every nested shell string, and the stages of the
    second, non-POSIX pass a command holding `\\` gets (Windows paths: the POSIX pass strips each backslash).
    When every pass raises, the command split on whitespace is one raw stage."""
    passes = []
    for posix in (True, False) if "\\" in cmd else (True,):
        try:
            passes.append(split_stages([t if posix else t.replace("\\", "/") for t in lex(cmd, posix)]))
        except ValueError:
            passes.append(None)
    good = [p for p in passes if p is not None]
    if not good:
        return [Stage(cmd.split(), raw=True)], []
    stages, extra = good[0], good[1] if len(good) > 1 else []
    if depth < NESTING:
        # A substitution inside double quotes or backticks is one word; its body is found in the text as written.
        for body in [b for st in stages for b in nested(st)] + substitutions(cmd):
            more, more_extra = parse(body, depth + 1)
            stages += more
            extra += more_extra
    return stages, extra


# ------------------------------------------------------------------ K1: a credential store named
#
# A stage refuses when one of its words (not a message value) matches a store pattern and its command word is not
# a metadata command. The exception reads only the command word, without stepping over wrappers (`sudo ls .env` is
# refused), and no exception is granted when the command holds a substitution. `cd` is not metadata, so a `cd` into
# a store directory is refused at the `cd`, with no cd tracking.
METADATA = {"ls", "stat", "test", "[", "du", "rm", "chmod", "mkdir"}
METADATA_GIT = {"check-ignore", "ls-files", "status", "rm"}


def metadata(st, cmd):
    if st.raw or SUBSTITUTION.search(cmd):
        return False
    i = st.command()
    if i >= len(st.words):
        return True  # a stage of redirects alone runs no command
    name = program(st.words[i])
    if name == "git":
        return git_parts(st.words[i + 1:])[2][:1] in [[g] for g in METADATA_GIT]
    return name in METADATA


def store_word(pat, words):
    """What a refusal shows for a store: the part of `words`, as the command spells it, that `pat` matches. Without spaces when one such
    part does (a word can be a whole script); else the word (`GitHub CLI/hosts.yml`); else all of it (cmd's `.e^nv`)."""
    text = " ".join(words)
    return _one_line(next((x for x in text.split() + words if re.search(pat, norm(x)) or re.search(pat, canon(x))), text), 200)


def store_named(stages, cmd, secrets):
    """(pattern, the word to show) of the first store a stage names outside the metadata exception, or None."""
    pats = SECRET_FILES + (PLASMA_RELATIVE_STORES if IN_PLASMA else []) + secrets
    for st in stages:
        words = [x for w in st.checked() for x in dict.fromkeys((norm(w), canon(w)))]
        # One combined search first (a 10,000-word command stays fast), then the pattern it was, for the message.
        # The project's patterns are searched one by one: a combined regex would renumber their groups.
        if len(pats) == len(SECRET_FILES) and not any(STORE_ANY.search(w) for w in words):
            continue
        hit = next((p for p in pats for w in words if re.search(p, w)), None)
        if hit and not metadata(st, cmd):
            return hit, store_word(hit, st.checked())
    return None


# ------------------------------------------------------------------ K3: git hooks bypassed, git config written
GIT_VALUE_OPTS = ("-c", "-C", "--git-dir", "--work-tree", "--namespace", "--config-env")
GIT_CONFIG_READ = {"--get", "--get-all", "--get-regexp", "--get-urlmatch", "--list", "-l", "get", "list"}
GIT_CONFIG_WRITE = {"--unset", "--unset-all", "--add", "--replace-all", "--remove-section", "--rename-section",
                    "-e", "--edit"}
NO_VERIFY = re.compile(r"^--no-v(?:e(?:r(?:i(?:f(?:y)?)?)?)?)?$")
# GIT_CONFIG_KEY_n only for core.hooksPath: `GIT_CONFIG_KEY_0=core.autocrlf` is how a worktree's checkout is fixed.
SWITCHES = re.compile(r"(?:^|[\s;&|(])(?:lefthook|husky)=(?:0|false|off)\b|lefthook_bin=|git_config_parameters"
                      r"|git_config_key_\d+=core\.hookspath\b")
FIX_THE_HOOK = "Instead, fix what the hook reports, or ask the user to run it themselves."


def git_parts(args):
    """(global config values, the -C folders, the rest from the subcommand on) of the words after `git`. The global options
    are stepped over; -c and --config-env without `=` take the next word, and their values are what K3 reads; the -C folders
    are what a relative operand of the subcommand is resolved against (K4)."""
    configs, dirs, i = [], [], 0
    while i < len(args) and args[i].startswith("-"):
        a = args[i]
        if a in GIT_VALUE_OPTS and i + 1 < len(args):
            if a in ("-c", "--config-env"):
                configs.append(args[i + 1])
            elif a == "-C":
                dirs.append(args[i + 1])
            i += 2
            continue
        if a.startswith("--config-env="):
            configs.append(a.split("=", 1)[1])
        elif a.startswith("-c") and not a.startswith("--"):
            configs.append(a[2:])
        i += 1
    return configs, dirs, args[i:]


def hook_bypass(st):
    words = [norm(w) for w in st.checked()]
    if any(NO_VERIFY.match(w) for w in words):
        return "--no-verify bypasses the git hooks (pre-commit, pre-push). " + FIX_THE_HOOK
    if any(SWITCHES.search(w) for w in words):
        return "this switches the git hooks off (LEFTHOOK, HUSKY, LEFTHOOK_BIN or GIT_CONFIG_*), so it bypasses the git hooks. " + FIX_THE_HOOK
    at = st.find({"git"})
    if at is None:
        return None
    configs, _, rest = git_parts(st.words[at + 1:])
    # An alias defined with -c (`-c alias.ci='commit --no-verify'`) carries the flag inside its value.
    if any(NO_VERIFY.match(p) for c in configs for p in norm(c).split()):
        return "--no-verify bypasses the git hooks (pre-commit, pre-push). " + FIX_THE_HOOK
    if any(norm(c).startswith("core.hookspath") for c in configs):
        return "overriding core.hooksPath bypasses the git hooks. " + FIX_THE_HOOK
    if rest[:1] == ["commit"]:
        skip = False  # the word is the value of the option before it
        for a in rest[1:]:
            c = cluster(a, "mFCct") or ("", "", "")  # -m, -F, -C, -c, -t take a value: `-Fn` reads n, `-nm"x"` is -n
            if a == "--":
                break
            if not skip and "n" in c[0]:
                return "git commit -n is --no-verify, so it bypasses the git hooks (pre-commit). " + FIX_THE_HOOK
            skip = not skip and (a in ("--message", "--file", "--author", "--date", "--template", "--reuse-message",
                                       "--reedit-message") or (bool(c[1]) and not c[2]))
    if rest[:1] == ["config"] and (not rest[1:2] or rest[1].lower() not in GIT_CONFIG_READ
                                   or any(a.lower() in GIT_CONFIG_WRITE for a in rest)):
        return ("this changes git config, or reads it in a form the guard does not take as a read; every worktree of "
                "the repository shares that config. Instead, to read a value, put the read flag first: `git config "
                "--get KEY` (or --list, --get-regexp). For a commit in a scratch repository, pass the identity inline, "
                "which writes no config: `git -c user.name=NAME -c user.email=EMAIL commit ...`. Any other change to "
                "git config is the user's to run.")
    return None


# ------------------------------------------------------------------ K4: shell writes to the harness
#
# Write intent: a redirect holding `>` to a harness path (whatever the command), or a write verb that names one.
# Every reading command needs no list. plasma's own paths count written relatively only in plasma (its checkout or a
# linked worktree), never `src/hooks/` elsewhere, and written absolutely from any project. The Edit and Write tools
# stay allowed, so the change is a diff in the transcript.
#
# The same intent into plasma's own folders, whatever the file: the engine checkout, the stack (~/stack) and the machine
# folder (~/.plasma) (plasma_refusal below). A project writes its own subtree only, and only when its folder is the protected
# one or lies inside it; the plasma session (IN_PLASMA) also writes the whole engine tree and, by git `rm` or `mv` (what git removes stays
# in history), the stack; the rest of the two homes it changes with the file tools.
HARNESS = re.compile(
    r"(?:^|/)\.claude/settings[^/]*\.json$|(?:^|/)\.claude/hooks(?:/|$)|(?:^|/)\.git/(?:hooks(?:/|$)|config$)"
    r"|(?:^|/)\.husky(?:/|$)|(?:^|/)\.?lefthook[^/]*\.ya?ml$|(?:^|/)\.(?:claude|git|husky)/?$|(?:^|/)\.codex/hooks\.json$"
    r"|(?:^|/)\.gemini/config/hooks\.json$|(?:^|/)\.gemini/antigravity-cli/settings\.json$")
PLASMA_HARNESS = r"(?:hooks|config/guard|scripts/consent)(?:/|$)|config/gateway\.json$"
PLASMA_RELATIVE = re.compile(r"^(?:\./)?(?:" + PLASMA_HARNESS + ")")
# The stack's gateway and guard files: the engine's own copies of them count too (PLASMA_HARNESS) until they are moved.
STACK_HARNESS = r"config/guard(?:/|$)|config/gateway\.json$"


def spellings(path):
    """A folder as a command writes it: its path, and `~`, `$HOME` and `${HOME}` for one under HOME."""
    n = norm(path)
    return [n] + ([pre + n[len(norm(HOME)):] for pre in ("~", "$home", "${home}")] if n.startswith(norm(HOME) + "/") else [])


PLASMA_ABSOLUTE = re.compile("|".join(
    [re.escape(p) + "/(?:" + PLASMA_HARNESS + ")" for p in spellings(PLASMA)]
    + [re.escape(p) + "/(?:" + STACK_HARNESS + ")" for st in STACKS for p in spellings(st)]))
# `/tmp/` as written too: on Windows its realpath is C:\tmp, while Git Bash's /tmp is the user's temp directory.
TEMP_DIRS = list(dict.fromkeys(["/tmp/"] + [norm(os.path.realpath(d)).rstrip("/") + "/" for d in
                                            ("/tmp", os.environ.get("TMPDIR") or "/tmp", tempfile.gettempdir())]))
WRAPPERS = {"env", "timeout", "nice", "sudo", "command", "exec", "xargs"}
WRAPPER_VALUES = {"nice": ("-n", "--adjustment"), "timeout": ("-s", "--signal", "-k", "--kill-after")}
WRITE_VERBS = {"cp", "mv", "rm", "unlink", "touch", "tee", "chmod", "ln", "install", "truncate", "dd", "set-content",
               "add-content", "out-file", "remove-item", "move-item", "copy-item", "new-item", "del", "copy", "move"}
LAST_OPERAND = {"cp", "install", "copy", "copy-item", "ln"}  # the written path is the last operand or the -t folder; a source is only read
INTERPRETERS = re.compile(r"^(?:python[\d.]*|node|perl|ruby)$")


def harness_word(word, harness):
    w = canon(word)
    if PLASMA_ABSOLUTE.search(w) or (IN_PLASMA and PLASMA_RELATIVE.match(w)):
        return True
    if w.startswith("/") or re.match(r"^[a-z]:/", w):
        under = tuple(canon(u) + "/" for u in [PROJECT, PLASMA] + ROOTS)
        if any(w.startswith(t) for t in TEMP_DIRS) and not any(w.startswith(u) for u in under):
            return False
    if HARNESS.search(w):
        return True
    # `SCRIPTS\x` is scripts/x on Windows and macOS, whose disks ignore case. canon() first: joined raw, `/c/x` or
    # `\\?\C:\x` would read as a folder under the cwd.
    path = canon(os.path.expanduser(word)) if word.startswith("~") else w
    if not (path.startswith("/") or re.match(r"^[a-z]:/", path)):
        path = canon(os.path.join(CWD[0], path))
    return any(path == h or path.startswith(h + "/") for h in map(canon, harness))


# Every folder an agy call names (its Cwd, cwd and workspace roots), set by read_call(): a project's harness_paths
# hold under each of them.
ROOTS = []
# What an agy call's own folder is and whether that is plasma: the allowances of plasma_refusal follow the call's own folder, while a
# workspace naming plasma only switches plasma's relative rules on (IN_PLASMA). The folder is a Cwd or the harness's cwd that lies inside a
# workspace root, OWN_ROOT being the innermost root that holds it: the model picks Cwd for each call, so a Cwd outside the workspace
# names no folder of the session's. Claude Code and Codex: PROJECT.
OWN = [None]
OWN_ROOT = [None]
OWN_PLASMA = [False]

HOME_FORMS = re.compile(r"^(?:~|\$home|\$\{home\}|%userprofile%|\$env:userprofile|\$\{env:userprofile\}|\$userprofile|\$\{userprofile\})(?=[/\\]|$)", re.I)


def within(path, folder):
    return path == folder or path.startswith(folder.rstrip("/") + "/")


def real_spellings(word):
    """(the path a word names, as canon() spells it; the same through its links; the path as the disk is asked): `~`, `$HOME`,
    `${HOME}`, `%USERPROFILE%`, `$USERPROFILE`, `${USERPROFILE}` and `$env:USERPROFILE` expanded, a relative path joined to the folder the call runs in."""
    m = HOME_FORMS.match(word)
    w = HOME + word[m.end():] if m else os.path.expanduser(word) if word.startswith("~") else word
    lexical = canon(w)
    if not (lexical.startswith("/") or re.match(r"^[a-z]:/", lexical)):
        w = os.path.join(CWD[0], w)
        lexical = canon(w)
    # off Windows a `C:/x` word is a relative name, in the folder the call runs in
    disk = lexical if os.name == "nt" else w if os.path.isabs(w) else os.path.join(CWD[0], w)
    try:
        return lexical, canon(os.path.realpath(disk)), disk
    except (OSError, ValueError):  # a name the disk refuses (a glob on Windows): the path as written
        return lexical, lexical, disk


def zone_of(path):
    """(kind, folder) of the innermost protected folder `path` is in, or None: the engine checkout, then the stack and the machine folder
    by each of their two spellings (the engine may lie in the machine folder, and is then judged as the engine)."""
    hits = [(k, f) for k, f in [("engine", canon(PLASMA))] + [("home", canon(h)) for h in STACKS + MACHINES] if within(path, f)]
    return max(hits, key=lambda h: len(h[1]), default=None)


def link_target(disk, folder):
    """The real folder of the first link met on the way down from the protected `folder` to `disk` (`~/.plasma/plugins/design`, a clone
    in the projects folder), or None."""
    chain, here = [], disk
    while within(canon(here), folder) and canon(here) != folder and os.path.dirname(here) != here:
        chain.append(here)
        here = os.path.dirname(here)
    return next((canon(os.path.realpath(c)) for c in reversed(chain) if canon(os.path.realpath(c)) != canon(c)), None)


def own_in_plasma():
    return OWN_PLASMA[0] if OWN[0] is not None else IN_PLASMA


def plasma_refusal(word, git_removal=False):
    """None, or the kind of protected folder ("engine", "home", "link") that a write to the path a word names is refused in. The file is
    judged by its real path; one that is not in a protected folder but is behind a link inside one (`~/.plasma/plugins/design`) by that
    link's target. A write passes inside the call's own folder when that folder is the protected one or lies inside it, never when it
    holds it (a project at `~/dev` or HOME). The plasma session also writes the engine tree, never a home, except that `git_removal` (a
    git `rm` or `mv` operand) lets it into the stack: git keeps what it removes in history. Never the machine folder."""
    lexical, real, disk = real_spellings(word)
    zone = zone_of(real)
    if not zone:
        zone = zone_of(lexical)
        target = zone and link_target(disk, zone[1])
        if not target:
            return None
        zone = ("link", target)
    kind, folder = zone
    own = canon(OWN[0] or PROJECT)
    if kind == "engine" and own_in_plasma():
        return None
    if git_removal and kind == "home" and folder in map(canon, STACKS) and own_in_plasma():
        return None
    if within(canon(OWN_ROOT[0] or own), folder) and within(real, own):
        return None
    return kind


def plasma_text(target, harness, what):
    """The refusal of a write to `target` (the `what` of the call: "this command", "this patch") when it is in a protected folder, else None."""
    kind = plasma_refusal(target)
    if not kind:
        return None
    file = "a harness file" if harness_word(target, harness) else "a file"
    if kind == "home" and own_in_plasma():
        return ("%s writes to %s (%s) in the stack or the machine folder, which a plasma session changes with the file tools only. Instead, "
                "use Claude Code's Edit or Write tool, so the change is a reviewable diff; plasma's own commands (plasma sync, plasma skills) "
                "write those folders as runs." % (what, file, target))
    return ("%s writes to %s (%s) in plasma's own folders (the engine checkout, ~/stack, ~/.plasma), which an agent of this project does "
            "not write. Instead, ask the user to run the command in their own terminal, or make the change from a session of the project that "
            "owns that folder with its file tools (a shell command that writes is refused there too)."
            % (what, file, target))


def verb_at(st):
    """The index of the stage's verb: after NAME=value words and the wrappers with their dash options (and the values
    of nice -n and timeout -s/-k), NAME=value words and timeout's duration."""
    w, i = st.words, st.command()
    while i < len(w) and program(w[i]) in WRAPPERS:
        was, i = program(w[i]), i + 1
        while i < len(w) and (w[i].startswith("-") or re.match(r"^[A-Za-z_]\w*=", w[i])
                              or (was == "timeout" and re.match(r"^\d+(?:\.\d+)?[smhd]?$", w[i]))):
            i += 2 if w[i] in WRAPPER_VALUES.get(was, ()) else 1
    return i


def operand_in(base, word):
    """A git operand as the folder it names: relative to the -C folder `base`, but a home spelling (`~/x`, `$HOME/x`) is the shell's to expand,
    so it stands alone."""
    return word if HOME_FORMS.match(word) else os.path.join(base, word) if base else word


def git_files(sub, ops, base):
    """The operands of a git `rm`, `mv`, `restore` or `checkout` that name files, each joined to the -C folder `base` (a relative one is
    relative to it): for checkout the words after `--` and those naming a path that exists (a branch name is not one), for the others
    every word that is not an option."""
    out, dashed = [], False
    for t in ops:
        if t == "--":
            dashed = True
        elif dashed or not t.startswith("-"):
            path = operand_in(base, t)
            if sub != ["checkout"] or dashed or os.path.exists(real_spellings(path)[2]):
                out.append(path)
    return out


def written(st, harness):
    """The word the stage writes that is a harness file or in plasma's own folders (plasma_refusal), or None."""
    for op, fd, target in st.redirects:
        if ">" in op and target and (harness_word(target, harness) or plasma_refusal(target)):
            return target
    if st.raw:
        return next((w for w in st.words if harness_word(w, harness) or plasma_refusal(w)), None)
    i = verb_at(st)
    if i >= len(st.words):
        return None
    verb, args = program(st.words[i]), [w for j, w in enumerate(st.words) if j > i and j not in st.messages]
    operands = [a for a in args if not a.startswith("-")]
    if verb in LAST_OPERAND:
        dest = [args[j + 1] for j, a in enumerate(args[:-1]) if a.lower() in ("-t", "--target-directory", "-destination")]
        dest += [a.split("=", 1)[1] for a in args if a.startswith("--target-directory=")]
        targets = dest or operands[-1:]
    elif verb == "dd":
        targets = [a[3:] for a in args if a.startswith("of=")]
    elif verb == "sed":
        targets = operands if any(re.match(r"^-[a-zA-Z]*i", a) or a.startswith("--in-place") for a in args) else []
    elif verb in WRITE_VERBS:
        targets = args
    elif INTERPRETERS.match(verb) and any(re.match(r"^-[a-zA-Z]*[ce]$", a) for a in args):
        # The paths in its code: `open('.claude/settings.json', 'w')`, not a bare name (`from plasma import hooks`).
        targets = [t for a in args for t in re.findall(r"[^\s'\"(),;=\[\]{}]+", a) if "/" in t or t.startswith(".")]
    else:
        at = st.find({"git"})
        _, dirs, rest = git_parts(st.words[at + 1:]) if at is not None else ([], [], [])
        ops = rest[1:] if rest[:1] and rest[0] in ("rm", "mv", "restore", "checkout") else []
        base = os.path.join(*dirs) if dirs else ""  # git joins each -C to the one before it
        targets = [operand_in(base, t) for t in ops]
        return (next((t for t in targets if harness_word(t, harness)), None)
                or next((f for f in git_files(rest[:1], ops, base) if plasma_refusal(f, rest[0] in ("rm", "mv"))), None))
    return (next((t for t in targets if harness_word(t, harness)), None)
            or next((t for t in targets if not t.startswith("-") and plasma_refusal(t)), None))


# ------------------------------------------------------------------ K5: a stored credential printed to stdout
# Per program, the commands whose documented purpose is to print a stored credential ("": any of its commands), and the `mcp`
# commands that print a server's environment in clear, where plasma writes resolved secrets.
KEYRING = {"secret-tool": ("search", "lookup"), "pass": ("show",), "security": ("find-generic-password", "find-internet-password"),
           "keyctl": ("print", "read", "pipe"), "kwallet-query": ("",), "kubectl": ("config view --raw",),
           "aws": ("configure export-credentials", "configure get aws_secret_access_key", "configure get aws_session_token"),
           "gh": ("auth token", "auth status --show-token", "auth git-credential get", "config get oauth_token"),
           "glab": ("auth status --show-token", "config get token"),
           "git": ("credential fill", "credential-* get"), "git-credential": ("fill",), "git-credential-*": ("get",),
           "gcloud": ("auth print-access-token", "auth print-identity-token", "auth application-default print-access-token",
                      "config config-helper"),
           "claude": ("mcp get",), "codex": ("mcp get --json", "mcp list --json")}
# Git runs whatever credential helper is installed, as its subcommand or as a program: `credential-*` in the table is any of them.
HELPER = re.compile(r"^(git-)?credential-.+")
# `-t`, alone or in a cluster, is `--show-token`; what follows an `h` or an `f` is that option's value.
SHOW_TOKEN = re.compile(r"^-[^-hf]*t", re.I)
KEYRING_TEXT = ("this would print a stored credential (a keyring entry, a login token or an MCP server's environment) into the "
                "transcript, and no path check can catch it. Instead, to see whether a login works, run `gh auth status`; gh, git and "
                "gcloud use their login by themselves, so no command needs the token. `claude mcp list` shows whether a server works. "
                "A value that another program must read goes straight into a file (secret-tool lookup ... > \"$T\"), and never to stdout.")


def runs(args, command):
    """Whether the words after a program are `command`: its words in order, any option and the value it may take between them,
    and its flag, when it has one, anywhere."""
    words, dashes, flag = command.partition("--")
    if flag and not any(a.lower().startswith(dashes + flag) or (flag == "show-token" and SHOW_TOKEN.match(a)) for a in args):
        return False
    want, value = words.split(), False
    for a in args:
        if want and HELPER.sub(r"\1credential-*", a.lower()) == want[0]:
            want, value = want[1:], False
        elif a.startswith("-"):
            value = "=" not in a
        elif value:
            value = False
        else:
            break
    return not want


def keyring_dump(st):
    if not any(runs(st.words[i + 1:], c) for i, w in enumerate(st.words)
               for c in KEYRING.get(HELPER.sub(r"\1credential-*", program(w)), ())):
        return False
    # Its stdout to a file is how a secret reaches a rotation tool; `2>` is not stdout, and /dev/ or /proc/ is no file.
    return not any(op in (">", ">>", ">|", "&>", "&>>") and fd in (None, "1") and target
                   and not re.match(r"^/(?:dev|proc)/", target) for op, fd, target in st.redirects)


# ------------------------------------------------------------------ K6: a guard switched off by plasma's own command
# As plasma's parser reads them: an option by any prefix that names no other, its value in the same word or in the next.
GUARD_OFF = re.compile(r"(?:^|\s)--off?[=\s]option:command_guard(?!\S)")
PLASMA_WRITES = re.compile(r"^--(?:a|ap|app|appl|apply|y|ye|yes)$")
SINGLE_DASH = re.compile(r"^-(?!-)")
# The program, or the module as python's -m names it, in a word of its own or in -m's (`-mplasma`, `-Pmplasma`). It is asked with the
# folder of a `__main__.py`, which is what that file starts.
PLASMA_STARTS = re.compile(r"^(?:-[a-z]*m)?plasma(?:\.__main__)?$")


def guard_off(st):
    """The refusal of a plasma command that takes a guard away and writes, or None. For a switch-off it holds the command a person types,
    without the single-dash words and their values, which are PowerShell's; for an uninstall none, since the home and the folder of the
    agent's call may not be the person's."""
    for i, w in enumerate(st.words):
        if not PLASMA_STARTS.match(program(re.sub(r"/__main__\.py$", "", canon(w)))):
            continue
        args = st.words[i + 1:]
        if not any(PLASMA_WRITES.match(a) for a in args):
            continue
        if runs(args, "uninstall"):
            return ("this command uninstalls plasma, which switches off a guard that watches agents: only a person does that, in their own "
                    "terminal. Instead, run it without --apply to see what it would remove, and ask the person: say what you wanted to "
                    "remove, and from which home.")
        if runs(args, "config") and GUARD_OFF.search(" ".join(args)):
            args = args[[a.lower() for a in args].index("config"):]
            args = [a for was, a in zip([""] + args, args) if a.startswith("--") or not (a.startswith("-") or SINGLE_DASH.match(was))]
            named = re.sub(r"--o\w*[=\s]\S+|--\S+|@\S+", "", " ".join(args)).split()[1:]  # what is left after `config`
            return ("this command switches off a guard that watches agents, which only a person does, in their own terminal: `%s`%s. "
                    "Instead, run it without --apply or --yes to see what it would change, and ask the person."
                    % (shlex.join(["plasma"] + args), "" if named else ", with the project's name added after `config`"))
    return None


# ------------------------------------------------------------------ evaluate: the rules, without the wiring
SHELL_TOOLS = {"Bash", "run_shell_command", "shell"}
# Claude Code's PowerShell tool is refused whatever it runs: the tokenizer models bash, and PowerShell's forms got past
# it round after round. Claude uses the Bash tool (Git Bash on Windows) instead; part 5 renders the native deny too.
POWERSHELL_TOOL = "PowerShell"

# ------------------------------------------------------------------ commands run by cmd or PowerShell
#
# What Codex and agy run on Windows goes to cmd or PowerShell, which no word rule models. Their commands get coarse
# rules over the whole text, any case, `\` as `/`, quotes and escapes dropped: a protected path or store named
# anywhere, another shell started, or a hook-bypass word refuses the call. Claude's Bash tool keeps the word rules.
# PLASMA_GUARD_WINDOWS=1 turns them on elsewhere (the suite does); nothing turns them off on Windows.
def windows_shells():
    return os.name == "nt" or os.environ.get("PLASMA_GUARD_WINDOWS") == "1"


ENV_VAR = re.compile(r"\$\{env:(\w+)\}|\$env:(\w+)|%(\w+)%")
COARSE_SHELL = re.compile(r"(?<![\w.-])(?:cmd|powershell|pwsh)(?:\.exe)?(?![\w-])|(?<![\w-])-(?:ec|enc\w*)(?![\w-])")
COARSE_BYPASS = re.compile(r"--no-v|core\.hookspath|(?:husky|lefthook)%?\s*=\s*(?:0|false|off)|lefthook_bin"
                           r"|git_config_parameters|git_config_key_\d|\bcommit\b[^;&|\n]*(?<![\w-])-[a-z]*n[a-z]*(?![\w-])"
                           # the hook switches and git's own variables, set in any shell's form
                           r"|set-item\s+(?:-path\s+)?env:(?:husky|lefthook|git_)|%(?:husky|lefthook|git_\w+)%\s*="
                           r"|(?<![\w-])set\s+(?:husky|lefthook|git_\w+)\s*=")
# git config by any git, after any global options, up to the end of its command.
COARSE_GIT_CONFIG = re.compile(r"(?<![\w-])git(?:\.exe)?((?:\s+-\S+)*?)\s+config(?![\w-])([^;&|\n]*)")


def coarse_git_config(text):
    """Whether the text runs git config other than a plain read (the read flag first, no write flag after it)."""
    for m in COARSE_GIT_CONFIG.finditer(text):
        args = m.group(2).split()
        if not args or args[0] not in GIT_CONFIG_READ or any(a in GIT_CONFIG_WRITE for a in args):
            return True
    return False
COARSE_HARNESS = re.compile(r"\.git/(?:hooks|config)(?![\w.-])|\.claude/(?:settings[^/\s]*\.json|hooks)|\.husky(?![\w-])"
                            r"|\.codex/hooks\.json|lefthook[^/\s]*\.ya?ml|(?:^|[\s/=:(,;])\.(?:git|claude)(?=[\s;|&),]|$)")
COARSE_PLASMA_HARNESS = re.compile(r"(?:^|[\s/=:(,;])(?:hooks|config/guard|scripts/consent)(?:/|(?=[\s;|&),]|$))"
                                  r"|config/gateway\.json")
COARSE_PLASMA_STORES = re.compile(r"(?:^|[\s/=:(,;])(?:credentials(?:/|(?=[\s;|&),]|$))|config/secrets)")
COARSE_WINDOWS_STORES = re.compile(r"github cli|com\.vercel\.cli")


def flat(cmd):
    """A command's text as the coarse rules read it."""
    text = re.sub(r"[\"'`^]", "", norm(cmd))
    text = ENV_VAR.sub(lambda m: "%" + next(g for g in m.groups() if g) + "%", text)
    return re.sub(r"/{2,}", "/", text)


def coarse_refusal(cmd, secrets, harness):
    text = flat(cmd)
    # Split where a path ends in cmd and PowerShell (`-Path:x`, `('x', '')`) before canon(), which reads a name's
    # colon as a stream.
    text += " " + " ".join(canon(t) for t in re.split(r"[\s(),;=:]+", text) if t)
    if coarse_git_config(text):
        return "windows_shell", ("this command runs under cmd or PowerShell, which the guard does not parse, and it "
                                 "changes git config, which every worktree shares. Instead, read a value with `git "
                                 "config --get KEY` from Claude Code's Bash tool, or ask the user to change it.")
    # K5 and K6 on each command of the flat text: a `=` or `,` ends a word (`$x=gh auth token`, `-ArgumentList auth,token`). Read again
    # with only the assignment in front cut off, for an option's value that holds a `=` (`$x=git -c a.b=c credential fill`). The `:` of a
    # PowerShell option ends a word too (`-FilePath:gh`).
    stages = [Stage(re.findall(r"[<>]+|[^\s,<>]+", re.sub(r"(?<!\S)(-\w+):", r"\1 ", t))) for c in re.split(r"[;&|(){}\n]+", flat(cmd))
              for t in (c.replace("=", " "), re.sub(r"^[^-]*=", "", c))]
    if any(map(keyring_dump, stages)):
        return "keyring_dump_blocked", KEYRING_TEXT
    off = next(filter(None, map(guard_off, stages)), None)
    if off:
        return "guard_off", off
    why = None
    m = COARSE_SHELL.search(text)
    if m:
        why = "starts another shell (%s)" % m.group(0)
    elif COARSE_BYPASS.search(text):
        why = "names a hook bypass (%s; --no-verify, commit -n, core.hooksPath, HUSKY=0 and LEFTHOOK=0 count)" \
              % COARSE_BYPASS.search(text).group(0)
    else:
        rels = [norm(os.path.relpath(h, PROJECT)) for h in harness if norm(h).startswith(norm(PROJECT) + "/")]
        hit = (COARSE_HARNESS.search(text) or PLASMA_ABSOLUTE.search(text)
               or (IN_PLASMA and COARSE_PLASMA_HARNESS.search(text))
               or next((h for h in [norm(h) for h in harness] + rels if h in text), None))
        if hit:
            why = "names a harness file (%s)" % (hit if isinstance(hit, str) else hit.group(0).strip())
        else:
            pats = SECRET_FILES + secrets + [COARSE_WINDOWS_STORES.pattern] \
                + ([COARSE_PLASMA_STORES.pattern] if IN_PLASMA else [])
            store = next((p for p in pats if re.search(p, text)), None)
            if store:
                why = "names a credential store (matched %s)" % store_word(store, [cmd])
    if why is None:
        return None
    return "windows_shell", ("this command runs under cmd or PowerShell, which the guard does not parse, and it %s. "
                             "Instead, run it from Claude Code's Bash tool, or ask the user to run it." % why)
FILE_TOOLS = {"Write", "Edit", "Read", "MultiEdit", "write_file", "replace", "read_file"}
FILE_PATH_KEYS = {"Grep": "path", "NotebookEdit": "notebook_path"}
# Codex's apply_patch names its files in the patch text.
PATCH_FILE = re.compile(r"^[ \t]*\*\*\*[ \t]*(?:(?:add|update|delete)[ \t]+file|move[ \t]+to)[ \t]*:[ \t]*(.+?)[ \t\r]*$",
                        re.M | re.I)
# agy's tools other than run_command, renamed `agy:<name>` by read_call(): every argument named like a path is one
# (view_file's AbsolutePath, write_to_file's TargetFile, grep_search's SearchPath, list_dir's DirectoryPath).
AGY = "agy:"
AGY_PATH_KEY = re.compile(r"(?:path|file|director(?:y|ies)|target|uri)s?$", re.I)


def agy_strings(value):
    """An agy argument as a list of strings (one string or a list of them), or None when it is anything else."""
    items = value if isinstance(value, list) else [value]
    return items if all(isinstance(v, str) for v in items) else None


def opened(tool, ti):
    """(path, glob) for each file a tool other than a shell opens."""
    if tool in FILE_TOOLS or tool in FILE_PATH_KEYS:
        path = str(ti.get(FILE_PATH_KEYS.get(tool, "file_path")) or "")
        if tool == "Grep":
            # With no path Grep searches the call's cwd, and its glob names the files it reads.
            glob = ti.get("glob")
            return [(path or ".", glob if isinstance(glob, str) else "")]
        return [(path, "")] if path else []
    if tool == "apply_patch":
        return [(p, "") for v in ti.values() if isinstance(v, str) for p in PATCH_FILE.findall(v)]
    if tool.startswith(AGY):
        # read_call() refused any of these that is not a string or a list of strings. grep_search's Includes are
        # globs, read like Grep's glob, under its SearchPath or the call's cwd.
        paths = [p for k, v in ti.items() if AGY_PATH_KEY.search(k) for p in agy_strings(v) if p]
        globs = [g for g in agy_strings(ti.get("Includes") or []) if g]
        return [(p, "") for p in paths] + [(p, g) for p in (paths or ["."]) for g in globs]
    return []


def file_tool_paths(path):
    """The spellings of the file a file tool opens, lowercase with `/`: as given, resolved against the
    call's cwd, and with its symlinks followed. Most PROTECTED_FILES entries start with `/`, so `.mcp.json`
    read from the project, `credentials` searched from plasma's root and a link into a store passed."""
    joined = os.path.join(CWD[0], os.path.expanduser(path))
    spellings = [norm(p) for p in (path, os.path.normpath(joined), os.path.realpath(joined))]
    spellings += [canon(p) for p in spellings]
    return list(dict.fromkeys(spellings))


def shell_refusal(cmd, secrets, harness):
    stages, extra = parse(cmd)
    # A heredoc body is more words, and one with an apostrophe makes the command unparseable (the raw fallback).
    heredoc = "" if "<<" not in cmd else (
        " If it is named in a heredoc body, write that text with the Write tool and pass the file (-F FILE, --body-file FILE).")
    # The Windows pass too: the POSIX pass reads `C:\Git\bin\git.exe` as one word, `C:Gitbingit.exe`.
    for st in stages + extra:
        reason = hook_bypass(st)
        if reason:
            return "hook_bypass", reason + heredoc
    for st in stages + extra:
        if keyring_dump(st):
            return "keyring_dump_blocked", KEYRING_TEXT + heredoc
    off = next(filter(None, map(guard_off, stages + extra)), None)
    if off:
        return "guard_off", off + heredoc
    if windows_shells():
        for st in stages + extra:
            words = [t for _, _, t in st.redirects if t] + [w for i, w in enumerate(st.words) if i not in st.messages]
            hit = next((short_name(x, True) for x in words if short_name(x, True)), None)
            if hit:
                return "short_name", ("this command names `%s`, shaped like a Windows 8.3 short name, which Windows opens as another "
                                      "spelling of a long name the guard cannot see (a protected file included). %s%s"
                                      % (hit, SHORT_NAME_HINT, heredoc))
    for st in stages + extra:
        target = written(st, harness)
        if target:
            return "harness_write", (plasma_text(target, harness, "this command") or (
                "this command writes to a harness file (%s). Instead, edit harness files with the Edit or Write tool, "
                "so the change is a reviewable diff; deleting or renaming one is the user's to run. To only read it "
                "(python -c code), use cat, git show or the Read tool; after a cd elsewhere, give the absolute path."
                % target)) + heredoc
    store = store_named(stages + extra, cmd, secrets)
    if store:
        pat, word = store
        return "secret_dump_blocked", (
            "this command names a credential store (matched %s), and its value would reach the transcript. Instead, "
            "to check that it exists or is ignored, use ls, stat or git check-ignore. To search code for the name, "
            "use the Grep tool; to read an ordinary file, use the Read tool. A value you need, ask the user for.%s%s"
            % (word, heredoc, HINTS.get(pat, "")))
    # Last, so a command another rule refuses keeps that rule's message.
    shell = next((st.words[st.verb()[0]] for st in stages + extra if nested_shell(st)), None)
    if shell:
        return "nested_shell", (
            "this command starts another shell (%s), which the guard does not parse, so it is refused in a "
            "plasma-managed project. Instead, run the command itself with the Bash tool." % shell)
    return None


# PowerShell, cmd and wsl as a stage's command (through wrappers, any path, with .exe), and cmd by %COMSPEC%.
NESTED_SHELLS = {"powershell", "pwsh", "cmd", "wsl"}
COMSPEC = re.compile(r"^(?:%comspec%|\$env:comspec|\$\{env:comspec\})$")


def nested_shell(st):
    at, name = st.verb()
    return at < len(st.words) and (name in NESTED_SHELLS or bool(COMSPEC.match(norm(st.words[at]))))


def evaluate(tool, tool_input, cwd, config):
    """None, or (reason, message) for a refusal. config is (secret patterns, harness paths) from project_config.
    Pure apart from the filesystem reads of the file-tool paths; the alert log and the exit are main()'s."""
    secrets, harness = config
    CWD[0] = cwd or PROJECT
    if tool == POWERSHELL_TOOL:
        return "powershell_tool", ("Claude Code's PowerShell tool is not used in a plasma-managed project: the guard "
                                   "reads bash, and PowerShell's forms get past it. Instead, run the command with the "
                                   "Bash tool (Git Bash on Windows).")
    if tool in SHELL_TOOLS:
        cmd = tool_input.get("command") or ""
        # Codex's older shell tool gives its command as an argv list (`["bash", "-lc", "..."]`).
        argv = cmd if isinstance(cmd, list) and all(isinstance(a, str) for a in cmd) else None
        cmd = shlex.join(argv) if argv is not None else str(cmd)
        # An argv's items are words with no exception: `["ls", ".env"]` is refused, as master's guard did.
        store = argv and store_named([Stage(argv, raw=True)], cmd, secrets)
        if store:
            return "secret_dump_blocked", ("this command names a credential store (matched %s). Instead, check it "
                                           "with ls or stat from Claude Code's Bash tool, or ask the user." % store[1])
        if cmd:
            refusal = (RUN_BY_OTHER_SHELL[0] and windows_shells() and coarse_refusal(cmd, secrets, harness)) \
                or shell_refusal(cmd, secrets, harness)
            if refusal:
                return refusal
    if tool == "apply_patch":
        target = next((p for p, _ in opened(tool, tool_input) if harness_word(p, harness) or plasma_refusal(p)), None)
        if target:
            return "harness_write", (plasma_text(target, harness, "this patch") or (
                "this patch writes to a harness file (%s). Instead, edit harness files with "
                "Claude Code's Edit or Write tool, or ask the user to make the change." % target))
    # For the file tools the native Read deny rules are the primary control and this is the extra layer.
    for path, glob in opened(tool, tool_input):
        hit = windows_shells() and (short_name(path) or short_name(glob))
        if hit:
            return "short_name", ("this path holds `%s`, shaped like a Windows 8.3 short name, which Windows opens as another "
                                  "spelling of a long name the guard cannot see. %s" % (hit, SHORT_NAME_HINT))
        spellings = file_tool_paths(path) + (file_tool_paths(os.path.join(path, glob)) if glob else [])
        for pat in PROTECTED_FILES + secrets:
            if any(re.search(pat, p) for p in spellings):
                return "protected_file", ("protected file or directory: %s. Instead, check it with ls or stat in "
                                          "Bash, or ask the user to read or change it themselves" % path)
    return None


# ------------------------------------------------------------------ per-project config
#
# `--project NAME` (the project's `command_guard` line) reads ~/stack/config/guard/NAME.json
# on each call; a project with no file runs the core alone. secret_paths join the Bash store
# check and the protected-file check; harness_paths join the paths a Bash call may not write
# (relative to the project root, or ~/...). Each entry carries its reason, which the next
# reader cannot derive. A file that does not parse, or carries an unknown key, refuses every
# call with its path in the message: a guard that silently drops its parameters looks
# exactly like one that applied them. .apex/durable/command-guard-design.md, "Parameters".
CONFIG_DIR = os.path.join(STACKS[0], "config", "guard")
CONFIG_KEYS = {"_doc", "secret_paths", "harness_paths"}
ENTRY_KEYS = {"secret_paths": ("pattern", "why"), "harness_paths": ("path", "why")}


def project_config(argv):
    """(secret patterns, harness paths) from the arguments; ValueError says what is wrong."""
    if not argv:
        return [], []
    if len(argv) != 2 or argv[0] != "--project":
        raise ValueError("unknown arguments %r; the only ones are --project NAME, or --consent alone" % argv)
    name = argv[1]
    if not re.match(r"^[A-Za-z0-9][A-Za-z0-9_.-]*$", name):
        raise ValueError("%r is not a project name" % name)
    path = os.path.join(CONFIG_DIR, name + ".json")
    if not os.path.exists(path):
        return [], []
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except Exception as e:
        raise ValueError("%s does not parse (%s)" % (path, e))
    if not isinstance(doc, dict):
        raise ValueError("%s is not a JSON object" % path)
    unknown = sorted(set(doc) - CONFIG_KEYS)
    if unknown:
        raise ValueError("%s has unknown key(s) %s; the keys are %s" % (path, unknown, sorted(CONFIG_KEYS)))
    out = {}
    for key, (field, _) in ENTRY_KEYS.items():
        entries = doc.get(key, [])
        if not isinstance(entries, list):
            raise ValueError("%s: %s is not a list" % (path, key))
        out[key] = []
        for e in entries:
            if (not isinstance(e, dict) or set(e) != set(ENTRY_KEYS[key])
                    or not all(isinstance(e[k], str) and e[k].strip() for k in e)):
                raise ValueError("%s: each %s entry is {%s} with non-empty strings, got %r"
                                 % (path, key, ", ".join('"%s"' % k for k in ENTRY_KEYS[key]), e))
            out[key].append(e[field])
    secrets = []
    for pat in out["secret_paths"]:
        # Case-insensitive: the command's words and the file path are lowercased before matching.
        try:
            re.compile("(?i)" + pat)
        except re.error as e:
            raise ValueError("%s: secret_paths pattern %r is not a regex (%s)" % (path, pat, e))
        secrets.append("(?i)" + pat)
    harness = [os.path.realpath(HOME + h[1:] if h.startswith("~") else os.path.join(root, h))
               for h in out["harness_paths"] for root in dict.fromkeys([PROJECT] + ROOTS)]
    return secrets, list(dict.fromkeys(harness))


# ------------------------------------------------------------------ the consent window
#
# `--consent` (the user-scope hook row, written when integrations.consent is on) runs only the consent rules, never
# the core. They live in consent_guard.py next to this file, loaded here by path and only for `--consent`, so an
# ordinary call never reads them. A consent_guard.py that cannot be loaded (missing, not Python, raising as it is read,
# without a callable consent_main) refuses the call with exit 2: a crash exits 1, and exit 1 does not block. A SystemExit raised
# by the module is not an Exception, so it passes through as it is.
def consent_main():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "consent_guard.py")
    try:
        spec = importlib.util.spec_from_file_location("consent_guard", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if not callable(mod.consent_main):  # checked here: entry() raising TypeError below would exit 1, which does not block
            raise TypeError("consent_main is a %s, not a function" % type(mod.consent_main).__name__)
        entry = mod.consent_main
    except Exception as e:
        sys.stderr.write("CONSENT_ERROR: hooks/consent_guard.py could not be loaded (%s: %s). Every call is refused until "
                         "it is fixed; instead of retrying or going around it, tell the user what you wanted to run. Fix: "
                         "restore hooks/consent_guard.py (git checkout hooks/consent_guard.py). To switch the window off: "
                         "set integrations.consent to false in config/plasma.json and run `plasma sync --apply --all`, which "
                         "removes the hook row.\n" % (type(e).__name__, _one_line(str(e), 200)))
        sys.exit(2)
    return entry()


def _one_line(text, cap=None):
    text = re.sub(r"\s+", " ", text)
    return text if cap is None else text[:cap]


# ------------------------------------------------------------------ the wiring: stdin, alert log, exit
# True while the call being judged is agy's, set by read_call().
FROM_AGY = [False]
# True while it is a command Codex or agy runs, which on Windows is cmd's or PowerShell's; set by read_call().
RUN_BY_OTHER_SHELL = [False]


def deny(reason):
    """Refuse in the caller's form: Claude Code and Codex read exit 2 and the stderr line, agy a decision on stdout
    (and it refuses on any exit but 0 too, so the exit stays 2)."""
    line = "guard_tool_use: BLOCKED - %s" % reason
    if FROM_AGY[0]:
        sys.stdout.write(json.dumps({"decision": "deny", "reason": line}) + "\n")
        sys.stdout.flush()
    sys.stderr.write(line + "\n")
    sys.exit(2)


def read_call(payload):
    """(tool, tool_input, cwd) of a PreToolUse payload, or None when it is not one the guard can read. agy's
    `toolCall: {name, args}` becomes Bash for run_command (CommandLine in its Cwd) and `agy:<name>` otherwise."""
    if not isinstance(payload, dict):
        return None
    cwd = payload.get("cwd") if isinstance(payload.get("cwd"), str) else ""
    if "toolCall" not in payload:
        tool, ti = payload.get("tool_name"), payload.get("tool_input", {})
        if not tool or not isinstance(tool, str) or not isinstance(ti, dict):
            return None
        if tool == "apply_patch" and not all(isinstance(v, str) for v in ti.values()):
            return None  # a patch the guard cannot read for its file headers
        # Codex (its payload carries a turn_id) runs a command in cmd or PowerShell on Windows.
        if "turn_id" in payload and (tool in SHELL_TOOLS or tool == "exec_command"):
            RUN_BY_OTHER_SHELL[0] = True
            if tool == "exec_command":
                tool, ti = "Bash", {"command": ti.get("cmd", ti.get("command"))}
        return tool, ti, cwd
    FROM_AGY[0] = True
    if "tool_name" in payload or "tool_input" in payload:
        return None  # both shapes: the two readers would judge different calls
    call = payload["toolCall"]
    name, args = (call.get("name"), call.get("args", {})) if isinstance(call, dict) else (None, None)
    if not name or not isinstance(name, str) or not isinstance(args, dict):
        return None
    run_in = args.get("Cwd") if name == "run_command" else None
    # agy sets no CLAUDE_PROJECT_DIR and starts the hook in the folder of its hooks.json. The project is read from
    # every path the call names; plasma's rules hold when any of them is in plasma, so a forged or missing
    # workspacePaths cannot switch them off.
    ws = payload.get("workspacePaths")
    places = [p for p in [run_in, cwd] + (ws if isinstance(ws, list) else [ws]) if isinstance(p, str) and p]
    if not places:
        return None
    ROOTS[:] = [os.path.realpath(p) for p in places]
    set_own(run_in, cwd, [p for p in (ws if isinstance(ws, list) else [ws]) if isinstance(p, str) and p])
    in_plasma = next((f for f in map(plasma_root_of, places) if f), None)
    if in_plasma or not os.environ.get("CLAUDE_PROJECT_DIR"):
        set_project(in_plasma or places[0])  # the call's own folder first (Cwd, then cwd), never a workspace's order
    if name == "run_command":
        RUN_BY_OTHER_SHELL[0] = True
        return "Bash", {"command": args.get("CommandLine") or ""}, run_in if run_in and isinstance(run_in, str) else cwd
    if any(agy_strings(v) is None for k, v in args.items() if AGY_PATH_KEY.search(k) or k == "Includes"):
        return None
    return AGY + name, args, cwd


def set_own(run_in, cwd, workspaces):
    """The call's own folder (OWN, OWN_ROOT, OWN_PLASMA): the first of Cwd and the harness's cwd that lies inside a workspace root, held by
    the innermost root; with no workspace, the cwd. It is plasma when both it and that root are (apex, nested in the engine, is not). When
    nothing qualifies the call has no folder of its own, and OWN is the root of the disk: it holds no protected folder and lies in none."""
    roots = [os.path.realpath(w) for w in workspaces]
    for path, harness in ((run_in, False), (cwd, True)):
        if not isinstance(path, str) or not path:
            continue
        real = os.path.realpath(path)
        held = [r for r in roots if within(canon(real), canon(r))]
        if held or (harness and not roots):
            root = max(held, key=len, default=real)
            OWN[0], OWN_ROOT[0], OWN_PLASMA[0] = real, root, bool(plasma_root_of(real) and plasma_root_of(root))
            return
    OWN[0] = OWN_ROOT[0] = os.path.abspath(os.sep)
    OWN_PLASMA[0] = False


def plasma_root_of(path):
    """The plasma checkout (or linked worktree) that path is in, or None. The walk up stops at the first folder holding its own `.git`:
    a repository nested in the engine (apex's clone) is its own project, not the engine."""
    here = os.path.realpath(path)
    for _ in range(64):
        if is_plasma(here):
            return here
        if os.path.exists(os.path.join(here, ".git")):
            return None
        up = os.path.dirname(here)
        if up == here:
            return None
        here = up
    return None


def log_alert(severity, reason, detail):
    from datetime import datetime
    alert = {
        "ts": datetime.now().astimezone().isoformat(timespec="milliseconds"),
        "severity": severity, "source": "guard", "reason": reason, "detail": detail,
    }
    # Every step of logging is inside the try: a log dir that cannot be made (an agent can
    # replace the logs dir with a plain file) must not raise and exit 1, because exit 1 is
    # not a block. The suite overrides the dir so its test artefacts
    # stay out of the real alert log.
    try:
        log_dir = os.environ.get("PLASMA_GUARD_LOG_DIR") or os.path.join(HOME, ".plasma", "logs")
        os.makedirs(log_dir, exist_ok=True)
        with open(os.path.join(log_dir, "alerts.jsonl"), "a", encoding="utf-8") as fh:
            fh.write(json.dumps(alert, separators=(",", ":")) + "\n")
    except Exception:
        pass


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if list(args) == ["--consent"]:
        return consent_main()
    # A crash exits 1, and exit 1 does not block: the call would run unchecked. deny() raises SystemExit,
    # which is not an Exception, so a refusal passes through as it is.
    try:
        guard_main(args)
    except Exception as e:
        deny("the guard crashed on this call (%s: %s), so it is refused. Instead of retrying or going around "
             "it, tell the user what you wanted to run" % (type(e).__name__, _one_line(str(e), 200)))


def guard_main(args):
    FROM_AGY[0] = RUN_BY_OTHER_SHELL[0] = False
    ROOTS[:] = []
    OWN[0], OWN_ROOT[0], OWN_PLASMA[0] = None, None, False
    # Bytes, decoded as UTF-8: on Windows sys.stdin.read() uses the locale's code page, and a non-ASCII payload
    # would raise and be refused.
    raw = sys.stdin.buffer.read().decode("utf-8", "replace")
    try:
        payload = json.loads(raw)
    except ValueError:
        payload = None
    # Read first: it says how to refuse (agy) and, for agy, which project the config's harness_paths are under.
    call = read_call(payload)
    try:
        config = project_config(args)
    except ValueError as e:
        deny("guard config: %s. Every call is refused until it is fixed; instead of retrying, "
             "fix that file in plasma or ask the user." % e)
    # A call the guard cannot read is a call it did not check.
    if call is None:
        deny("the guard could not read this call (%r), so it is refused. Instead of retrying, tell the user which "
             "tool you called; a harness that sends this payload needs the guard fixed" % _one_line(raw, 80))
    tool, ti, cwd = call
    refusal = evaluate(tool, ti, cwd, config)
    if refusal:
        reason, message = refusal
        if reason in ("secret_dump_blocked", "keyring_dump_blocked"):
            log_alert("critical", reason, "cmd=%s" % str(ti.get("command"))[:200])
        deny(message)


if __name__ == "__main__":
    main()
