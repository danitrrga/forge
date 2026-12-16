"""The guard: what a worker may not change in the git setup it shares with the run, and what a read-only seat may not leave behind.

`snapshot(repo, phase_ref, default_refs)` reads, from the repository's git common dir, the config's entries (`git config --file <common>/config --list -z`, except the
`branch.<name>.base` lines Orca writes; the tracking lines of a push are kept and judged by `compare`), the resolved hooks path and the name and sha256 of each file under it and under
`<common>/hooks/`, and the shas of the phase branch and of the default branches that exist. `compare(repo, snap)` lists what differs now, one line each, naming the key, file
or ref: a config entry (a `branch.<name>.remote` or `.merge` line that a push adds or edits (a `.remote` only to a remote the snapshot had), or that vanishes with its deleted branch, is no change; the phase and default branches' are watched), a hooks path or a hook file that changed; the phase ref moved at all (fwx's own merges happen between batches, never inside one); a default ref
that is gone or whose new sha is not a descendant of the snapshot's, since the installed checkout fast-forwards the default branch by itself several times a day and a
fast-forward is not a worker's doing. `stray(worktree, head)` lists what a read-only seat left in its own worktree: its HEAD moved from `head`, or a path `git status`
shows, a file-mode difference alone not counted (what `.fwx-agent/` and the settings copy hold is ignored already).

Plain git and file reads, so it binds a Gemini or Codex worker as well as a Claude one: it detects a change, it cannot prevent one. A snapshot is JSON-safe.

Imports execute.base.
"""
import hashlib
import os

from fwx.execute.base import git, out


def _ours(key):
    """The `branch.<name>.base` keys, which Orca writes at every worktree."""
    return key.startswith("branch.") and key.count(".") >= 2 and key.endswith(".base")


def _tracking(repo, key, snap, old, new):
    """Whether `key` is a tracking line that is no worker's doing, on a branch other than the phase and default ones: one `git push -u` sets or edits (a `.remote`
    naming a remote the snapshot already had, or a `.merge`), or one gone because its branch was deleted."""
    if not key.startswith("branch."):
        return False
    name, _, leaf = key[len("branch."):].rpartition(".")
    if leaf not in ("remote", "merge") or name in {r[len("refs/heads/"):] for r in snap["refs"]}:
        return False
    if key not in new:
        return not _sha(repo, "refs/heads/" + name)
    if leaf == "merge":
        return True
    remotes = {k[len("remote."):-len(".url")] for k in old if k.startswith("remote.") and k.endswith(".url")}
    return leaf == "remote" and len(new[key]) == 1 and new[key][0] in remotes


def _config(common):
    """{key: [values]} of the shared config, the keys Orca writes aside; None when it cannot be read."""
    r = git(common, "config", "--file", os.path.join(common, "config"), "--list", "-z")
    if r.returncode:
        return None
    entries = {}
    for item in r.stdout.split("\0"):
        if item:
            key, _, value = item.partition("\n")
            if not _ours(key):
                entries.setdefault(key, []).append(value)
    return entries


def _hooks(repo, common):
    """{path: sha256} of every file under the hooks path git resolves and under `<common>/hooks/`, and the resolved hooks path."""
    path = out(repo, "rev-parse", "--path-format=absolute", "--git-path", "hooks")
    folders = {os.path.normpath(os.path.join(common, "hooks"))}
    if path:
        folders.add(os.path.normpath(path))
    found = {}
    for folder in sorted(folders):
        for here, _, names in os.walk(folder):
            for name in names:
                p = os.path.join(here, name)
                try:
                    with open(p, "rb") as f:
                        found[p] = hashlib.sha256(f.read()).hexdigest()
                except OSError:
                    found[p] = None
    return path, found


def _sha(repo, ref):
    return out(repo, "rev-parse", "--verify", "--quiet", ref + "^{commit}")


def snapshot(repo, phase_ref, default_refs):
    """What the guard watches in `repo`, now; `phase_ref` is the phase branch's full name, `default_refs` the full names of the default branch (the ones that exist are kept)."""
    common = out(repo, "rev-parse", "--path-format=absolute", "--git-common-dir")
    refs = {phase_ref: _sha(repo, phase_ref)}
    refs.update({r: _sha(repo, r) for r in default_refs if _sha(repo, r)})
    hooks_path, hooks = _hooks(repo, common)
    return {"common": common, "config": _config(common), "hooks_path": hooks_path, "hooks": hooks, "phase": phase_ref, "refs": refs}


def compare(repo, snap):
    """One line per change since `snap`, empty when nothing a worker may not touch has changed."""
    now, changes = snapshot(repo, snap["phase"], [r for r in snap["refs"] if r != snap["phase"]]), []
    old, new = snap["config"] or {}, now["config"] or {}
    for key in sorted(set(old) | set(new)):
        if old.get(key) != new.get(key) and not _tracking(repo, key, snap, old, new):
            changes.append("git config %s changed" % key)
    if snap["hooks_path"] != now["hooks_path"]:
        changes.append("the hooks path changed to %s" % now["hooks_path"])
    for p in sorted(set(snap["hooks"]) | set(now["hooks"])):
        if snap["hooks"].get(p, "absent") != now["hooks"].get(p, "absent"):
            changes.append("hook file %s %s" % (p, "added" if p not in snap["hooks"] else "removed" if p not in now["hooks"] else "changed"))
    for ref, was in snap["refs"].items():
        is_now = now["refs"].get(ref)
        if ref == snap["phase"]:
            if is_now != was:
                changes.append("the phase ref %s moved from %s to %s" % (ref, str(was)[:8], str(is_now)[:8]))
        elif is_now is None:
            changes.append("the default ref %s was deleted (it was %s)" % (ref, str(was)[:8]))
        elif is_now != was and git(repo, "merge-base", "--is-ancestor", was, is_now).returncode:
            changes.append("the default ref %s was rewritten from %s to %s, not a fast-forward" % (ref, str(was)[:8], is_now[:8]))
    return changes


def stray(worktree, head):
    """What a read-only seat left in `worktree`: a moved HEAD, and each path `git status` shows (a mode-only difference not counted)."""
    found = []
    here = out(worktree, "rev-parse", "HEAD")
    if here != head:
        found.append("HEAD moved from %s to %s" % (str(head)[:8], str(here)[:8]))
    # core.filemode=false: a checkout without an exec bit (Windows) shows every 100755 file as modified, which no seat wrote
    r = git(worktree, "-c", "core.filemode=false", "status", "--porcelain", "-uall", "-z")
    found += [item[3:] for item in r.stdout.split("\0") if len(item) > 3] if r.returncode == 0 else ["git status failed: %s" % r.stderr.strip()[:120]]
    return found
