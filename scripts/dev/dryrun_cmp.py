#!/usr/bin/env python3
"""Linux output cannot change unnoticed: the `plasma sync` and `plasma skills` dry-runs of two revisions, compared byte for byte.

    dryrun_cmp.py --base REV [--head REV] [--named-in FILE]
                                              exit 0 identical, 1 different (the diff is printed), 2 a revision could not run;
                                              with --named-in (a pull request labelled dryrun-change), a difference is 0
                                              when FILE, its body, quotes each changed line (as printed: <plasma>/...)
    dryrun_cmp.py --self-test                 the comparison can fail: HEAD against itself is identical, and HEAD against a copy
                                              with one character changed in a generated line is not

Each revision's tracked tree (`git archive`) is unpacked at the same path, so no path in the output differs between them, into
one toy world built from this checkout's tests/sandbox.py and tests/fixtures/config: the fixture projects under the world, a toy
HOME, an environment built from nothing and, where `unshare -rn` works, no network. Nothing of this machine is read but the two
trees. A part of the Windows and macOS phase that must not change Linux output keeps this at exit 0; one that changes it on purpose
names each changed line in its pull request.
"""
import argparse
import difflib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tests"))
import sandbox  # noqa: E402

STEPS = (("plasma sync", ["sync"]), ("plasma skills", ["skills"]))
# The plant of --self-test: one character of a generated line of `plasma sync` (the matcher of the read scanner's hook row,
# which the dry-run prints as `[Read]`).
PLANT = (os.path.join("plasma", "hooks.py"), '"hooks/read-injection-scanner.js", "Read",', '"hooks/read-injection-scanner.js", "Reaf",')


def die(message):
    """A revision or the world could not be built: exit 2, as the usage line says, never 1 (which means different)."""
    print(message, file=sys.stderr)
    sys.exit(2)


def unpack(rev, dst):
    """The tracked tree of `rev` at dst, which is emptied first."""
    if os.path.exists(dst):
        sandbox.rmtree(dst)
    os.makedirs(dst)
    r = subprocess.run(["git", "-C", ROOT, "archive", "--format=tar", rev], capture_output=True, env=dict(os.environ, **sandbox.GIT_ENV))
    if r.returncode:
        die("dryrun_cmp: git archive %s failed: %s" % (rev, r.stderr.decode(errors="replace").strip()))
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as t:
        t.extractall(dst, filter="tar") if hasattr(tarfile, "data_filter") else t.extractall(dst)


def world(top, rev, plant=False):
    """The toy world at `top` around `rev`'s engine: returns (engine dir, environment)."""
    if os.path.exists(top):
        sandbox.rmtree(top)
    engine, home, projects, tmp = (os.path.join(top, n) for n in ("plasma", "home", "projects", "tmp"))
    unpack(rev, engine)
    for d in (home, projects, tmp):
        os.makedirs(d)
    sandbox.seed(engine)  # this checkout's fixtures: the same world for both revisions
    pdir = os.path.join(engine, "config", "projects")
    for name in sorted(os.listdir(pdir)):
        p = os.path.join(pdir, name)
        with open(p, encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data.get("project_path"), str):
            data["project_path"] = os.path.join(projects, os.path.basename(data["project_path"]))
            os.makedirs(data["project_path"], exist_ok=True)
            with open(p, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2)
                fh.write("\n")
    skill = os.path.join(engine, "skills", "toy-common")
    os.makedirs(skill)
    with open(os.path.join(skill, "SKILL.md"), "w", encoding="utf-8") as fh:
        fh.write("---\nname: toy-common\ndescription: stub\n---\n")
    # A toy secret store (never the real one): without it the generator stops before every project.
    os.makedirs(os.path.join(engine, "credentials"))
    with open(os.path.join(engine, "credentials", "secrets.json"), "w", encoding="utf-8") as fh:
        fh.write("{}\n")
    os.chmod(os.path.join(engine, "credentials", "secrets.json"), 0o600)
    # The two homes (14.2): a revision from before them reads config/, skills/ and credentials/ in the checkout, one from after them in
    # the toy stack and machine folder (~/.plasma). The same files go to every place, so one world serves both revisions: the stack
    # sits under both its names, `plasma` (a revision from before the stack's rename reads it there) and `stack` (one from after it).
    for src, dst in [(s, os.path.join(home, name, s)) for name in ("plasma", "stack") for s in ("config", "skills")] + [
            ("credentials", os.path.join(home, ".plasma", "credentials"))]:
        shutil.copytree(os.path.join(engine, src), dst)  # copy2 keeps the secret store's 0600
    sandbox.installed_settings(home, engine)
    if plant:
        rel, old, new = PLANT
        p = os.path.join(engine, rel)
        with open(p, encoding="utf-8") as fh:
            text = fh.read()
        if text.count(old) != 1:
            die("dryrun_cmp: the plant's text %r is not in %s once" % (old, rel))
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text.replace(old, new))
    # A git repository, as a checkout is (plasma's write deny lists the checkout's tracked files).
    sandbox.git(engine, "init", "-q")
    sandbox.git(engine, "add", "-A")
    sandbox.git(engine, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-q", "-m", "world")
    return engine, sandbox.bare_env(home, tmp)


def outputs(top, rev, plant=False):
    """{step: its stdout and stderr and exit code} of each dry-run, for `rev` in the world at `top`."""
    engine, env = world(top, rev, plant)
    ns = list(sandbox.UNSHARE) if sandbox.unshare_ok()[0] else []  # (works, what the probe said)
    out = {}
    # The world's paths as names, so a line can be quoted in a pull request: <plasma>/AGENTS.md, not a temp folder.
    names = [(os.path.join(top, n).encode(), ("<%s>" % n).encode()) for n in ("plasma", "projects", "home")] + [
        (top.encode(), b"<world>")]
    for label, args in STEPS:
        r = subprocess.run(ns + [sys.executable, os.path.join(engine, "bin", "plasma")] + args, cwd=engine, env=env,
                           stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=600)
        text = r.stdout
        for path, name in names:
            text = text.replace(path, name)
        out[label] = text + b"exit %d\n" % r.returncode
    return out


def changed_lines(a, b):
    """Each line, stripped, that the diff of a step removes or adds. A line that only moved (to another project's section,
    or one place down a sorted list) is one of them: counting lines without their order would let a move pass unnamed."""
    out = set()
    for label, _ in STEPS:
        diff = difflib.unified_diff(a[label].decode(errors="replace").splitlines(), b[label].decode(errors="replace").splitlines(),
                                    lineterm="", n=0)
        out.update(l[1:].strip() for l in diff if l[:1] in "+-" and l[:3] not in ("+++", "---"))
    return sorted(l for l in out if l)


def unnamed(a, b, body):
    """The changed lines (changed_lines) that `body`, a pull request's text, does not quote."""
    return [l for l in changed_lines(a, b) if l not in body]


def compare(a, b, names=("base", "head")):
    """The lines of a unified diff of each step that differs; empty when every step is identical."""
    lines = []
    for label, _ in STEPS:
        if a[label] == b[label]:
            continue
        lines.append("DIFFERENT %s" % label)
        lines += difflib.unified_diff(a[label].decode(errors="replace").splitlines(), b[label].decode(errors="replace").splitlines(),
                                      "%s: %s" % (names[0], label), "%s: %s" % (names[1], label), lineterm="")
    return lines


def how_to_fix(lines, labelled):
    """What to print after the failure, and the lines to paste, ready to copy. `labelled`: the pull request already has the label
    (the job passes --named-in only then), so the label is not asked for again. Whether the change is on purpose is the author's
    to say, never assumed here: an unintended one is fixed in the code that changed these lines."""
    paste = "paste the %d line(s) between the markers below into the pull request body, each exactly as printed (a code block is fine):" % len(lines)
    again = ("push again (an empty commit does): the job reads the label and the body from the pull_request event of the push (`synchronize`), "
             "so editing the pull request alone, or re-running the job, still sees the old ones")
    if labelled:
        out = ["", "HOW TO FIX: the pull request is already labelled `dryrun-change`, but its body does not quote %d changed line(s) yet." % len(lines),
               "  Not on purpose: the fix is the code that changed these lines. On purpose: the fix is the pull request body, not a code change:",
               "  1. " + paste]
    else:
        out = ["", "HOW TO FIX: first say whether the change is on purpose.",
               "  Not on purpose (the Linux output must stay byte-identical): the fix is the code that changed these lines; change it back.",
               "  On purpose: the fix is the pull request body (and one label), not a code change:",
               "  1. give the pull request the label `dryrun-change` (it says the change is on purpose; without it the body is not read)",
               "  2. " + paste]
    out.append("----- copy from here -----")
    out += lines
    out += ["----- to here -----", "  %d. %s" % (2 if labelled else 3, again)]
    return out


def run(base, head, named_in=None):
    top = sandbox.mkdtemp("dryrun-cmp-")
    where = os.path.join(top, "w")
    a, b = outputs(where, base), outputs(where, head)
    diff = compare(a, b)
    for label, _ in STEPS:
        print("%s %s: %d byte(s), %d line(s)" % ("same" if a[label] == b[label] else "DIFFERENT", label, len(b[label]),
                                                 b[label].count(b"\n")))
    for line in diff:
        print(line)
    sandbox.cleanup()
    if any(b[label].count(b"\n") < 2 for label, _ in STEPS):  # looking at zero is a failure: more than the `exit N` line
        print("FAIL a dry-run printed nothing")
        return 1
    if not diff:
        return 0
    if named_in is None:
        print("FAIL the Linux output changed; a change on purpose is labelled dryrun-change and its body quotes each changed line")
        for line in how_to_fix(changed_lines(a, b), False):
            print(line)
        return 1
    with open(named_in, encoding="utf-8") as fh:
        missing = unnamed(a, b, fh.read())
    for line in missing:
        print("NOT NAMED in the pull request: %s" % line)
    if missing:
        for line in how_to_fix(missing, True):
            print(line)
        return 1
    print("changed on purpose: the pull request quotes each of the %d changed line(s)" % len(changed_lines(a, b)))
    return 0


def self_test():
    top = sandbox.mkdtemp("dryrun-cmp-self-")
    where = os.path.join(top, "w")
    head = outputs(where, "HEAD")
    again = outputs(where, "HEAD")
    planted = outputs(where, "HEAD", plant=True)
    failures = []
    same = compare(head, again)
    if same:
        failures.append("HEAD against itself differs (the dry-run is not deterministic):\n" + "\n".join(same[:20]))
    diff = compare(head, planted, ("HEAD", "planted"))
    if not diff:
        failures.append("a one-character change in a generated line (%s: %s -> %s) was not caught" % PLANT)
    # A pull request labelled dryrun-change passes only when its body names every changed line.
    changed = changed_lines(head, planted)
    if not changed or unnamed(head, planted, "\n".join(changed)):
        failures.append("a body naming every changed line does not pass: changed %r" % changed)
    if not unnamed(head, planted, "a body that names nothing\n" + "\n".join(changed[1:])):
        failures.append("a body missing a changed line passes")
    # A line moved from one project's section to another's: the same lines, in another place, is a change too.
    moved = dict(head)
    lines = head["plasma sync"].split(b"\n")
    sections = [i for i, l in enumerate(lines) if l.startswith(b"== ") and l.endswith(b"==")]
    first = next(i for i in range(sections[0] + 1, len(lines)) if lines[i].startswith(b"   "))
    line = lines.pop(first)
    lines.insert(sections[-1], line)
    moved["plasma sync"] = b"\n".join(lines)
    if not compare(head, moved):
        failures.append("the moved line made no difference: the case is wrong")
    elif not unnamed(head, moved, "a body that names nothing"):
        failures.append("a line moved between sections passes unnamed: %r" % line.strip())
    for label, _ in STEPS:
        print("%s: %d line(s) compared" % (label, head[label].count(b"\n")))
    if any(head[label].count(b"\n") < 2 for label, _ in STEPS):
        failures.append("a dry-run printed nothing to compare")
    print("the plant shows as:")
    for line in diff[:12]:
        print("  " + line)
    for f in failures:
        print("FAIL " + f)
    sandbox.cleanup()
    return 1 if failures else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--base")
    ap.add_argument("--head", default="HEAD")
    ap.add_argument("--self-test", action="store_true")
    ap.add_argument("--named-in", metavar="FILE", help="a pull request's body: a difference passes when it quotes each changed line")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    if not a.base:
        ap.error("--base REV, or --self-test")
    return run(a.base, a.head, a.named_in)


if __name__ == "__main__":
    sys.exit(main())
