---
{"verdict": "objections", "size_tag": "normal", "parts": 2, "round": 1}
---
## Verdict
objections: the corrected discuss answers the first reading, and the phase is right. What is new has gaps of its own: the guard trial can pass with a broken guard, the way out often leads nowhere, the stack still gets stuck when its pins are committed as told, and the move to two copies leaves the `plasma` command on the old folder.

## Failure reasons
1. **Misread intent: the phase can close without "never during a run".** The owner decided it, and success says that nothing is touched while an Apex run is open. Until the Apex half lands, "Plasma has nothing to ask and updates without asking". So this phase delivers a plain `plasma update` that writes at once, on the machines where runs happen, without the protection he said yes to. / evidence: the decision line and the third success line, against the end of "The Apex half is made in Apex's own project".
   Plan: open the issue for the Apex half in Apex's repository now. The close reports that success line as not met until it lands. Meanwhile, when a listed plugin has no `busy` key, the update says that it could not ask it whether work is running.
2. **Invented: "a command they must refuse" does not prove that a guard works.** Exit 2 is the refusal, and three broken cases give it too: Python exits 2 when the file is not there, the command guard turns any crash after its first lines into exit 2, and the worktree guard refuses inside a worktree when it cannot read its settings. A wrong path in the trial would pass every time, and a guard that crashes on every call would go in and refuse everything. / evidence: "Before the swap, the new guards are run"; `hooks/guard_tool_use.py:35-46`; the "missing" row in `research/update-trials.md`, section 6.
   Plan: do what `doctor` does (`guard_problem` and `worktree_probe` in `plasma/cli.py`): one command refused with the guard's own message, and a harmless one let through. Three things differ in the copy:
   - `<ROOT>` means the temporary folder there, so a project written `<ROOT>` looks like no repository;
   - the worktree guard needs a project and a toy worktree;
   - the consent guard may be off.

   A guard that this machine does not use is only loaded, and the update says so. "No refusal, no move" must not block a machine without projects.
3. **Invented: the way out for a plugin that does not answer often leads nowhere.** `plasma update NAME --apply` moves nothing when the plugin is linked to a person's own folder or is already at its newest commit. It also cannot help when the cause is a project: a broken `.claude/apex.json` makes the command fail whatever the plugin's version. In all three the full update stays blocked, the engine with it. / evidence: the "The message tells an open run" line; `move_pin` in `plasma/plugins.py`; `research/claim-check.md`, "Two more facts on the busy question".
   Plan: the message names the project and the command's own error, because that is what the person repairs. Give one way that always works: the person says on the command line to go on although that plugin did not answer. It never passes over an open run.
4. **Invented: "moves that plugin alone" and "`NAME` keeps its meaning" disagree.** Today `plasma update NAME --apply` also pulls the stack, by `git pull`, when NAME is a plugin. `plasma update plasma --apply` moves the engine by `git pull`, the way the trials showed to be unsafe. / evidence: the last line of `plugin_part` and `engine_step` in `plasma/update.py`, against those two lines of `## Assumptions`.
   Plan: every way that moves the engine uses the swap, the guard trial and the question about open runs. Say in the guide whether `NAME` still moves the stack; the way out must not.
5. **Invented: the stack still gets stuck, by following the update's own advice.** It says "which files to commit". A person who commits them, and whose other machine pushed first, has a stack that cannot be fast-forwarded, and the new rule covers only changes that are not committed. The rule is also too narrow: for an archive the update writes the version and its checksum, so "only versions" would refuse a stack that this command left behind. / evidence: the "The update writes pins into the stack" line; the last row of the table in `research/update-trials.md`, section 8; `write_manifest` in `plasma/update.py`.
   Plan: the rule names every field the update writes, and only in entries it may move: a `frozen` entry edited by hand is the person's own change. The advice is to commit and push. When local commits are in the way, the message gives the exact commands. Tests: pins not committed, pins committed but not pushed, and an archive with a new checksum.
6. **Invented: a pin that arrives and cannot be installed still undoes a good update.** The pins that arrived are installed before the check, but nothing says what happens when one fails: no build for this system, or a download that breaks. The `toolchain` row then goes from PASS to FAIL and everything goes back, at every run. Going back has a gap too: installing also rewrites mise's own file, so putting back the two stack files alone leaves that row on FAIL and the new tools in use. / evidence: "What the pins that arrived ask for is installed before the check" and "Going back restores those two files"; `plasma/toolchain.py:297`, `:325`, `:400-409`.
   Plan: a tool that does not install is named and undoes nothing, whether its pin arrived or was moved here. Going back ends with the tools step on the old pins. The row is one result for all tools, so an old FAIL there also hides a new one: compare its list of names, or judge the tools apart.
7. **Invented: after the move, typing `plasma` still runs the old folder.** The steps are to clone, to point the session-start row at the clean clone and to let that one write everything. No `plasma` command writes the launcher in `~/.local/bin`, and a launcher written by hand names the working folder. Then `plasma update` starts the copy that may no longer write, and is refused. / evidence: the "No minute without a guard" line; `research/two-copies.md`, sections 1 and 6.
   Plan: the script replaces the launcher and the undo puts the old one back. It also sets the clean clone's git hooks (`plasma init`), which the new text no longer names. The trial ends by typing `plasma update --dry-run` through the launcher, after the move and after the undo.
8. **Invented: the script does not ask about open runs.** It changes every project's guard entry and the plugin that a run is using, which is what the owner's "never during a run" is about. / evidence: the decision line, against the "Two copies" assumptions.
   Plan: it asks as the update does. Until the Apex half is there, its first lines tell the person to check for open runs, and how.
9. **Invented: which guard entry counts as "another Plasma folder's" is not said.** Today the code leaves a project's own copy of the guard alone on purpose. A match by file name would take away a guard that a project keeps for itself. / evidence: "`sync` learns to know the guard entry"; the docstring of `_runs_plasma_guard` in `plasma/skills.py`.
   Plan: replace only an entry with the exact form Plasma writes, for that same project, with a full path to another folder that is a Plasma checkout or is gone. A test keeps a project's own copy. Frozen projects are not written, so their entry goes on running the working folder's code: the script names them.

## Size
normal, 2 parts: the update command with the `busy` key, then the move to two copies.

The first part is about six tasks, which fills the band: `bin/plasma.cmd`; the swap with the guard trial and the going back; the stack's rule; the command itself (order, what decides, lock, dry-run); `busy` with its messages; the texts and the workflow line. If it grows, cut what the discuss already names: putting a tool's pin back.

Value: worth doing now; no open phase or issue repeats it.

## Unproven
- The owner's words were read only as `context.md` quotes them.
- Nothing was run that writes. The guards were not started from a temporary copy: the session's command guard refused the trial command, and it was not gone round. Reason 2 comes from the code and the earlier trials.
- The swap, the executable bit and links on Linux and macOS: no trial has shown them yet.
- The way of moving that is now chosen was not run either; the discuss makes that its first task.
- The list of rows that ask the network is not written down. `framework tags` is the only row found that runs a plugin's own code, so leaving it out would hide a broken plugin.
