"""`fwx wave run`: one part, start to end, as one command (09.6 T66; D27, D31, D32).

`execute(args, ...)` takes the `args` `fwx wave new` prints (execute/prepare.py: the caller made them in process, so a refusal, a red base and a
base check out of time have already ended the command before any worker) and drives the path the flags name with part 5's wave functions, run as
`fwx wave ...` commands so that each call is recorded in the run's files as it is when the session runs them:
  `--revert IDS`  `wave revert`, then the local gate (`fwx verify`); no worker, no review
  `--from gate`   `wave merge --final` with no branch; ends at the gate
  `--fix F`       one fixer worker on the fix brief, `wave merge --final --findings`; ends at the gate
  `--from close`  `close_review()` (started by `fwx wave close`): the review, fixer, gate and recheck loop
  otherwise       per wave up to `cap` executors, `wave merge` (`--final` for the last); ends at the gate. When the base is red and this part made it (`args["base_fix"]`,
                  execute/prepare.py: a red check or CI run, and a commit of the phase branch with the part's `Fwx-Task` trailer), `fix_base` runs first: a mechanical round
                  (`spend`), one fixer on the brief `prepare` wrote, its branch merged, then the waves. A red base the part did not make still stops before any worker.
In `close_review()`, the review is `wave review`, the reviewers (and the council / security reviewer where `wave review` says so), `wave findings`, the verifier
when it says so, a fixer for what is to be fixed, `wave merge --final --findings`, and a recheck pass over the fix diff, until `wave findings` says `done`.

With `project.wave_ci` (and a project with CI) the loop also runs CI after every wave but the last: once wave N is merged and its quick checks passed, `wave_ci_start` pushes the phase
branch through core/ci_gate.py (`start`, never forced) and keeps the pending verdict in `state.json["wave_ci"][<wave>]` (one record per wave, so a resume replaying a wave finds its own); wave N+1's executors start at once, from that head. While they run,
`run_jobs` hands each turn to `wave_ci_tick`, which looks at the verdict (`ci_gate.look`, by the head's sha, so a resume asks again). Wave N+1's merge, the final one included, first
calls `wave_ci_settle`, which waits for it (no push cancels a run in flight). Green: go on. Red on a job no wave fixer has had: the fixer of wave N's files starts beside the executors
(inside the cap), with the log tails; its branch is merged before wave N+1's own; each running executor gets one `orca orchestration send --to dispatch:<id>` message naming the red jobs
("a fixer owns them: do not fix them"). A job still red after a wave fixer is not given another (`state.json["wave_ci_fixed"]`): it is carried to the final gate, which is unchanged. A
verdict that cannot be had (gh, no run, a conflict, the timeout) is "lost", never a stop: the final gate decides.

Every agent is an Orca worker (execute/orca.py: the one module that talks to Orca) of one Orca run per part, never more at once than the cap.
Each gets a worktree of the part's repository (the workspace's own, or the nested repository its plan names) made through execute/spawn.py (an Orca child row of the phase worktree, `fwx-wt/<run>-<unit>[-a<k>]`; a git worktree under `<main checkout>/.claude/worktrees/` with no Orca) at the sha its brief names, prepared (the settings copy with the 5-minute cache switch, the marker), and a spec file: the body of its agent file
(a worker has no agent type), its brief and the line asking it to send `worker_done`. What an executor reads besides is named in its brief
(execute/brief.py): there is no shared base context.

A worker is polled through `worker-show`. `succeeded` or `failed` is settled; when a `succeeded` worker's transcript does not yet match
`orca.REPLY_LINE` (`worker_done` flips state inside the tool call before the final assistant reply line lands), `poll()` waits up to
`min(idle_s, REPLY_GRACE_S)` and re-reads the transcript before settling and calling `worker-release`. `ready` and idle on two polls IDLE_S apart means it ended its turn
without `worker_done`: its last line is read from its transcript, it is stopped and the line is judged as its reply. A worker that Orca says is
waiting on a prompt only a person can answer is left alone for the owner to answer in Orca, until its limit; past its limit (LIMIT_S, by role) a
worker is stopped and the run ends failed. Every dispatch not settled gets `worker-stop` before `worker-release`: on a limit, on idle, and in
`finally` after a failure or a raised error. The poll, the idle window and the limit are read from FWX_RUN_POLL_S, FWX_RUN_IDLE_S and
FWX_RUN_LIMIT_S (seconds) so that a test need not wait minutes.

Orca faults: the poll loop's calls (`show`, `last_text`, `peek_questions`, `send_status`, stop and release) are asked again by `orca.retrying` while Orca answers a transient fault
(`runtime_unavailable`, a refused or reset connection, a CLI time-out), for FWX_ORCA_RETRY_S in all (300 s). Past it `orca.OrcaDown` ends the run as `Fenced` does: needs-owner, state
`active`, workers kept, `--resume` re-polls the recorded workers by dispatch (`worker-show` by dispatch); a recorded dispatch that Orca no longer knows ends the resumed run needs-owner naming it; the fence is never `failed`. A run that is ending (`finish`) asks once.
Starting calls (`worker-start`, `run-create`) are never repeated. Any other OrcaError still ends the run failed.

A rejected executor report (`wave report` says `relaunch` with a note, the report's `outside` list is what was wrong in all 8 cases of the data) is sent back to the same worker (`repair`):
the note goes as a follow-up to its dispatch, which Orca reopens in the same session, worktree and branch under a new dispatch id (`orca.follow_up`), written on the worker's record; the run
polls it as before and `wave report` judges its next `done` line. One repair per unit (`state["repaired"]`, un-marked when Orca answered and refused; the lines it replaced stay on the record as `repaired_lines`, and a resume feeds them through `wave report` first, `replay_repairs`). When Orca refuses the follow-up (the worker is gone) or the repaired report is rejected
too, the unit starts again as a new worker in a new worktree (attempt 2) with the note, as before this existed, and a third rejection ends the run (report._chain counts the stop). The review
seats' relaunch (`wave findings` says `relaunch`) does not use it: a seat reads the diff fresh and holds no work a rewrite would keep, so a new seat costs minutes, not the 20-45 of an executor.

With an orchestrator (`--orchestrator orca_session_id:<uuid>`, the Claude session that started the run; the session plane only) the run also steers
through it. Every poll tick it peeks the run's inbox for `question` and `escalation` mail (execute/orca.py `peek_questions`: routine `worker_done` is never
read) and sends each new one, once (`state.json["forwarded"]` holds the ids, recorded after the send exited 0), to the orchestrator as one `status` message
whose subject is `[<part> <unit> dispatch:<D>] <the question on one line>` and whose body has the whole text and the command that answers: `orca orchestration
send --to dispatch:<D> --subject "Answer" --body "..."` wakes the worker, which carries on in its worktree. While a worker has such a question open it is not
counted idle and its limit does not run, until Orca shows it working again (or it settles). One more `status` line ends
the run, before its terminal is closed; a wave's merge sends none (the panel notes it). A send that fails ends the run needs-owner naming the orchestrator. Without the flag none of this happens.
A worker Orca shows as `working` whose `lastActivity` (Orca's text, "20m ago") is STALL_S (15 minutes) old or older is reported to the orchestrator once, as one `status` message: the run does not stop it, its limit goes on, and a send that fails is dropped (the run is not ended for it).

The guard (execute/guard.py) is read around every batch of workers (`run_jobs`): a snapshot of the shared git setup when it starts, a comparison as each worker settles, before its line is judged.
A change fences the run (`Fenced`: needs-owner, state `active`, every worker and worktree kept, nothing released) naming it and the batch; a read-only seat that left its worktree dirty is started once more, the second time fences the run too.
Both are pauses: the owner checks, then `--resume`: the git-setup stop first stops the batch's live workers (a worker that planted the change must not plant it again), the resume takes a new baseline (`batch_snap` dropped) and sends each stopped worker a follow-up, else starts it again; the seat stop keeps the paths it showed (`state["stray_seen"]`) and the resume judges that seat's report with exactly those, a path not among them is a new write and stops it again. The other needs-owner stops (review findings, rounds or the mechanical limit used up, a trusted edit, a red base the part did not make) are ends: `--resume` refuses them.

State is `<fwx folder>/runs/<run>/state.json`: the Orca run and the terminal made for it (the sender of `run-create`, closed after the workers when the run ends), the pid, the workers, the worktrees the run made, the journal of the `fwx wave`
calls it made (in order, with their results) and the result. `--resume R` runs the same path again: a call the journal holds is not made again (its
result is read from it: a call replays the first entry not yet replayed whose words equal it exactly, never looking past a `wave merge`, since a wave's
executors end in any order), a worker the state holds is polled, not started again. One live run per branch: a second `wave run` on it exits 2 naming the
run and `--resume`, and a lock on the branch (`lock_branch`, held until the process ends) closes the gap before the first record is written. A settled
worker that cannot be released after RELEASE_TRIES keeps its slot: the run ends failed and starts nobody beside it. Whatever the ending, the run removes
every worktree it made that holds no unmerged or uncommitted work and whose worker was released (execute/cleanup.py, which never forces) and names the
rest in `kept` with the reason; each worker's report.json was copied into the run's folder (`reports/<unit>/report.json`, `reports/<unit>-<k>/` for its k-th attempt) as it was released, so a failed or
cut run keeps its reviewers' evidence. A run that ends failed or needs-owner (not a fenced one, which resumes) also writes its reason as a `stage` row of the part's audit log
(`record_end`; the stage stays the part's own), because state.json is not committed and a retake elsewhere reads the branch. It ends with one line, `run <R> <done|failed|needs-owner>: <why>`; the details are
`fwx wave --run R --json`.

Progress: the run prints one plain line per step to stdout as it happens, flushed (`progress`: the base check, each worker started, done or failed, each wave merged,
the gate and its CI wait as `gate: ...` lines, the review and its findings), and the result line last; no redraws. `Run.note` also keeps the last EVENTS of these lines in
`state.json["events"]`, and `listing_json` (`fwx wave list --json`) gives them with the planned waves and the workers to the Orca panel and chip. Its sender terminal is the one it runs in when Orca
set ORCA_TERMINAL_HANDLE (`sender`; left open), else one it makes in the phase worktree it runs from (never in the main checkout, which would put a tab in the owner's own workspace) and closes.
A run with an orchestrator started outside an Orca terminal (the chat's background command) first moves itself into a new terminal of the phase worktree,
`fwx run <part>` (execute/relaunch.py), so the owner watches it there from the base check on: that terminal is its own, so it is the sender and stays open.
Its status mail to the orchestrator has a short subject and a body that adds to it, never the same text twice.

Imports the standard library, fwx.config, fwx.state, fwx.sysutil, core.stages, core.tags, core.verify and execute.base, cleanup, guard, orca, report and spawn.
"""
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time

from fwx import config, state as audit, sysutil
from fwx.core import ci_gate, stages, tags, verify
from fwx.execute import cleanup, guard, integrate, orca, report, spawn
from fwx.execute.base import AGENT_DIR, WaveError, out
from fwx.util import env_seconds

FWX = os.path.join(orca.PLUGIN, "bin", "fwx")
LIMIT_S = {"executor": 90 * 60, "reviewer": 60 * 60, "security-reviewer": 60 * 60, "review-verifier": 15 * 60}
STATES = ("done", "failed", "needs-owner")
RELEASE_TRIES = 3
REPLY_GRACE_S = 15.0
READ_ONLY = ("reviewer", "security-reviewer", "review-verifier")  # the roles that write nothing in their worktree: `guard.stray` is checked for them
REPORT_MAX = 1 << 20  # a worker's report.json over this many bytes is not copied into the run's folder (`keep_report`)
STALL_S = 15 * 60  # a worker Orca shows as working whose `lastActivity` is this old is reported to the orchestrator, once (it is not stopped)
_AGO = re.compile(r"(\d+)(m|h|d|mo|y) ago$")
EVENTS = 8  # the last progress lines kept in state.json["events"], for `wave list --json` (the Orca panel)
ASK = ("\nThis run has an orchestrator. A blocking question or a blocker is asked mid-task with the `ask` command from your Orca preamble (the whole question, each "
       "option with what it implies), not reported as `question`: after it, end your turn and wait. The answer comes as mail and you carry on in this same worktree.")


def progress(line):
    """One plain line of what the run is doing, on stdout and flushed at once: the owner watches the run scroll by in its terminal."""
    print(" ".join(str(line).split()), flush=True)  # bin/fwx's text_streams set the encoding: a character outside the code page is escaped, not fatal


class Fenced(Exception):
    """The run stops where it is, as a killed one does (its state stays `active`, its workers and worktrees are kept), and `--resume` carries on: the run's sender terminal is
    gone (Orca would refuse the next `worker-start` with `consumer_fenced`; the resume makes a new terminal and a new Orca run), Orca did not answer for the whole retry bound
    (`orca.OrcaDown`), or a guard pause (the shared git setup changed, which also stops the live workers of the batch; a read-only seat left changes twice)."""


class Stop(Exception):
    """The run ends here: `status` is done, failed or needs-owner."""

    def __init__(self, status, reason):
        super().__init__(reason)
        self.status, self.reason = status, reason


def alive(pid):
    try:
        return sysutil.pid_alive(int(pid))
    except (ValueError, TypeError):
        return False


def runs_folder(top):
    return os.path.join(config.fwx_dir(top), "runs")


lock_path = cleanup.lock_path


def running(top, st):
    """Whether the process of the run state `st` still runs: its state is `active`, its pid answers and its branch's lock is held, since a dead
    run's pid reused by another process holds no lock (`cleanup._refuse_live` decides the same way); a state that names no branch has only its pid.
    An ended run is never probed: the probe holds the lock for an instant, and `wave list` is polled while a `wave run` may be starting."""
    if st.get("state") != "active" or not alive(st.get("pid")):
        return False
    branch = st.get("branch")
    return not (isinstance(branch, str) and branch.strip()) or cleanup.branch_locked(top, branch)


def lock_branch(top, branch):
    """The open, exclusively locked file of `branch`'s one-run lock: take it before looking for a live run and keep it until the process ends
    (the lock goes with it, so a run that was killed blocks nobody). Two `wave run` commands on one branch cannot both pass this."""
    path = lock_path(top, branch)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    f = open(path, "a+b")
    try:
        taken = sysutil.try_lock(f)
    except OSError:
        taken = False
    if not taken:
        f.close()
        raise WaveError("another `fwx wave run` on %s is starting or running (lock %s): wait for it" % (branch, path))
    return f


def load_state(top, run):
    try:
        data = sysutil.read_json(os.path.join(runs_folder(top), run, "state.json"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def copy_report(run, folder, worktree, unit, overwrite=True, attempt=1):
    """Copy the report.json of the worker in `worktree` into the run's `folder`, `reports/<unit>[-<attempt>]/report.json` (the attempt only from the second; never named from the worktree's folder, which Orca chooses): `(path, None)`
    when copied, `(None, None)` when there is none to copy (or, with `overwrite` False, a copy is already there), `(None, why)` when it was not copied. Only a report
    the run would read is copied: its real path inside the worktree with no link or junction on the way (report.read_report_json), JSON, at most REPORT_MAX
    bytes. Never raises. One rule for `Run.keep_report` (a worker released) and `fwx wave cleanup` (a run that never got to release them)."""
    src = os.path.join(worktree, AGENT_DIR, run, unit, "report.json")
    name = unit if attempt == 1 else "%s-%d" % (unit, attempt)
    dest = os.path.join(folder, "reports", name, "report.json")
    try:
        if not os.path.isfile(src) or (not overwrite and os.path.exists(dest)):
            return None, None
        size = os.path.getsize(src)
        if size > REPORT_MAX:
            return None, "%s: %d bytes, over %d: not copied" % (src, size, REPORT_MAX)
        data = report.read_report_json(src, worktree)
        if data is None:
            return None, "%s: outside its worktree, behind a link, or not JSON: not copied" % src
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest + ".tmp", "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, indent=1)
            f.write("\n")
        sysutil.replace(dest + ".tmp", dest)
        return dest, None
    except OSError as e:
        return None, "%s: %s" % (src, e)


def keep_reports(top, run, paths):
    """Before `fwx wave cleanup` removes worktrees: copy the report.json of each worker worktree in `paths` that the run's state names, never over a copy
    already in the run's folder (DTC-190: a coordinator killed outright released nobody). The list of what was not copied, with why."""
    st = load_state(top, run) or {}
    units = {os.path.realpath(w["path"]): (w["unit"], 1) for w in st.get("worktrees") or [] if isinstance(w, dict) and w.get("path") and w.get("unit")}
    units.update({os.path.realpath(w["worktree"]): (w["unit"], w.get("attempt") or 1) for w in (st.get("workers") or {}).values()
                  if isinstance(w, dict) and w.get("worktree") and w.get("unit")})
    errors = []
    for path in paths:
        got = units.get(os.path.realpath(path))
        if got:
            errors.extend(e for e in [copy_report(run, os.path.join(runs_folder(top), run), path, got[0], overwrite=False, attempt=got[1])[1]] if e)
    return errors


def all_states(top):
    folder = runs_folder(top)
    found = []
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        data = load_state(top, name)
        if data:
            found.append(data)
    found.sort(key=lambda st: (st.get("started") or 0, st.get("run") or ""))  # oldest first: run ids sort wrong as text (`-10` before `-2`)
    return found


def steps(top, run):
    """The calls the run's own files record, oldest first: [{step, exit, args, result}]; a file that cannot be read is left out."""
    folder = os.path.join(runs_folder(top), run)
    names = sorted((f for f in os.listdir(folder) if re.match(r"\d+-", f)), key=lambda f: int(f.split("-")[0])) if os.path.isdir(folder) else []
    found = []
    for name in names:
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                rec = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict):
            found.append(rec)
    return found


def holder(top, branch):
    """The state of a live run on `branch`, or None: one active run per branch."""
    for st in all_states(top):
        if st.get("branch") == branch and st.get("state") == "active" and running(top, st):
            return st
    return None


def listing(top):
    """One line per run: id, part, branch, state, pid and whether it lives, open workers of the total, last step."""
    rows = []
    for st in all_states(top):
        workers = list((st.get("workers") or {}).values())
        opened = [w for w in workers if not w.get("released")]
        rows.append("%s part=%s branch=%s %s pid=%s %s workers=%d/%d step=%s" % (
            st.get("run"), os.path.basename(st.get("part_dir") or "?"), st.get("branch"), st.get("state"), st.get("pid"),
            "alive" if running(top, st) else "dead", len(opened), len(workers), st.get("step") or "-"))
    return rows


def listing_json(top):
    """One dict per run for `fwx wave list --json` (the Orca panel and chip read it): identity, planned waves, already-done tasks, workers and the last progress lines."""
    rows = []
    for st in all_states(top):
        args = st.get("args") if isinstance(st.get("args"), dict) else {}
        pid = st.get("pid")
        pid = pid if isinstance(pid, int) and not isinstance(pid, bool) else None
        raw_waves = [] if (args.get("fix") or args.get("revert")) else (args.get("waves") if isinstance(args.get("waves"), list) else [])
        waves = [{"n": w.get("n"), "tasks": [t["id"] for t in (w.get("tasks") if isinstance(w.get("tasks"), list) else [])
                                             if isinstance(t, dict) and isinstance(t.get("id"), str)]}
                 for w in raw_waves if isinstance(w, dict)]
        done = [x for x in (args.get("done") if isinstance(args.get("done"), list) else []) if isinstance(x, str)]
        raw_workers = st.get("workers") if isinstance(st.get("workers"), dict) else {}
        workers = [{"unit": w.get("unit"), "role": w.get("role"), "state": w.get("state"), "released": bool(w.get("released")), "line": w.get("line")}
                   for w in raw_workers.values() if isinstance(w, dict)]
        events = [e for e in (st.get("events") if isinstance(st.get("events"), list) else []) if isinstance(e, str)][-EVENTS:]
        part_dir = st.get("part_dir") if isinstance(st.get("part_dir"), str) else ""
        rows.append({
            "run": st.get("run"), "part": os.path.basename(part_dir or "?"), "branch": st.get("branch"), "state": st.get("state"),
            "pid": pid, "alive": pid is not None and running(top, st), "step": st.get("step"), "started": st.get("started"), "orca_run": st.get("orca_run"),
            "waves": waves, "done": done, "workers": workers, "events": events, "result": st.get("result")})
    return rows


def last_line(text):
    lines = [x.strip() for x in str(text or "").strip().splitlines() if x.strip()]
    return lines[-1] if lines else ""


def _waiting(info):
    """True unless Orca explicitly proved the worker is not waiting on a person: concise `waitingOnHuman` false (or `no`),
    or `--full`'s `observation.agentWait` null. `unknown` or an absent field never means not waiting."""
    if "waitingOnHuman" in info:
        return info["waitingOnHuman"] not in (False, "no")
    obs = info.get("observation")
    if isinstance(obs, dict) and "agentWait" in obs:
        return bool(obs["agentWait"])
    return True


def _quiet_s(info):
    """Seconds since Orca last saw the worker active, from `worker-show`'s `lastActivity` (its own text: "just now", "20m ago", "2h ago", "3d ago"); None
    when the worker is not `working` or the field is absent or in another form, so that what cannot be read never reports a stall."""
    if info.get("activity") != "working":
        return None
    text = str(info.get("lastActivity") or "").strip()
    if text == "just now":
        return 0
    m = _AGO.match(text)
    return int(m.group(1)) * {"m": 60, "h": 3600, "d": 86400, "mo": 30 * 86400, "y": 365 * 86400}[m.group(2)] if m else None


class Job:
    """One agent to start and judge: `unit` (the folder `fwx scratch new` makes), `role` (its agent file), `model`, its `brief`, the `head` it starts
    at, and `on_line(line)`: True when the job ended, False to start it again (the new `note` and `prev` are on the job)."""

    def __init__(self, unit, role, model, brief, head, on_line, branch=False, beside="", seat=None):
        self.unit, self.role, self.model, self.brief, self.head, self.on_line = unit, role, model, brief, head, on_line
        self.branch, self.beside, self.seat = branch, beside, seat  # `seat`: the council seat is a reviewer (its agent file) that has its own agent and model
        self.note, self.prev, self.result = "", None, None
        self.replaying = False  # `replay_repairs` is feeding the lines a repair replaced through `on_line`: no follow-up is sent for them
        self.rec, self.reopened = None, False  # the worker record being judged (set by `Run.judge`); True when `on_line` sent the report back to that same worker


class Run:
    def __init__(self, args, top, flags, state, folder):
        self.args, self.top, self.flags, self.st, self.folder = args, top, flags, state, folder
        self.main = config.main_checkout(top)  # the workspace: where the worktrees go and the settings come from
        self.repo = config.repo_checkout(top)  # the repository the part works in: where every worktree is made, and what Orca is told about
        self.orchestrator = flags.get("orchestrator")
        self.run = args["run"]
        self.part = args["part_dir"]
        self.plane = args["plane"]
        self.cap = args["cap"]
        self.head = args["base"]
        self.seq, self.counts = 0, {}
        self.ci_job = None  # the fixer of a red wave CI, once started (`wave_ci_tick`, `wave_ci_settle`)
        self.wave_now = 0  # the number of the wave being run: a pending verdict of this wave or a later one is a resume's leftover, not ours to act on
        self.ci_seen = 0.0  # when the wave CI was last asked (monotonic)
        self.taken = set()  # journal entries past `seq` already replayed (a wave's reports, matched by unit)
        self.owed = []  # blockers the review left as `consider`: no fix can close them, the record cannot pass without the owner
        self.council_owed = False  # the parcel of the pass in hand is high or critical
        self.poll_s, self.idle_s = env_seconds("FWX_RUN_POLL_S", 5.0), env_seconds("FWX_RUN_IDLE_S", 60.0)
        self.limit_override = env_seconds("FWX_RUN_LIMIT_S", 0.0)
        self.ending = False  # set by `finish`: Orca is asked once per call from then on

    # ---- state ----------------------------------------------------------------------------------------------------------------
    def save(self):
        path = os.path.join(self.folder, "state.json")
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8", newline="\n") as f:
            json.dump(self.st, f, indent=1)
            f.write("\n")
        sysutil.replace(tmp, path)

    def note(self, line):
        """`progress`, and the line kept (the last EVENTS) in the state for `wave list --json`: called per step of the run, never per poll tick."""
        progress(line)
        events = self.st.get("events")
        if not isinstance(events, list):
            events = self.st["events"] = []
        events.append(" ".join(str(line).split())[:200])
        del events[:-EVENTS]
        self.save()

    def at(self, step):
        self.st["step"] = step
        self.save()

    # ---- the fwx wave calls, journaled ---------------------------------------------------------------------------------------
    def step(self, *words, no_json=False, echo=None):
        """(exit code, the JSON the call printed). A call the journal already holds (a resumed run) is not made again. `echo` is a prefix: each stderr
        line of the call is shown as a progress line behind it while the call runs (the gate's CI wait is minutes long)."""
        journal = self.st["steps"]
        while self.seq in self.taken:  # entries already replayed out of order are passed over
            self.taken.discard(self.seq)
            self.seq += 1
        i = self.seq
        if i < len(journal):
            j = self.replayed(i, list(words))
            if j is None:
                raise Stop("failed", "the journal of run %s has `%s` at step %d and the run now makes `%s`: it cannot be resumed" % (
                    self.run, " ".join(journal[i]["words"][:2]), i, " ".join(words[:2])))
            if j == i:
                self.seq += 1
            else:
                self.taken.add(j)
            return journal[j]["rc"], journal[j]["result"]
        self.seq += 1
        r = self.call(words, echo)
        result = None
        for row in reversed(r.stdout.strip().splitlines()):
            try:
                got = json.loads(row)
            except ValueError:
                continue
            if isinstance(got, dict):
                result = got
                break
        if result is None:
            if not no_json:
                raise Stop("failed", "fwx %s exited %d with no JSON: %s" % (" ".join(words[:2]), r.returncode, (r.stderr.strip() or r.stdout.strip())[-300:]))
            result = {"error": (r.stderr.strip() or r.stdout.strip())[-300:]}
        journal.append({"words": list(words), "rc": r.returncode, "result": result})
        self.save()
        return r.returncode, result

    def replayed(self, i, words):
        """The index of the journal entry that replays `words` when `i` is the first not replayed: the first entry from `i` on, not yet replayed, whose words
        equal them exactly; the scan never passes a `wave merge` (one that is not the match ends it). A wave's parallel executors report, and spend their retries,
        in the order they end, and the replay walks them in plan order (DTC-190); the entries passed over stay to be replayed in their turn. None: the run no
        longer makes what the journal holds."""
        journal = self.st["steps"]
        for j in range(i, len(journal)):
            if j not in self.taken and journal[j]["words"] == words:
                return j
            if journal[j]["words"][:2] == ["wave", "merge"]:
                return None
        return None

    def call(self, words, echo):
        argv = [sys.executable, FWX] + list(words)
        p = subprocess.Popen(argv, cwd=self.top, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
        t = None
        try:
            if echo is None:
                out, err_text = p.communicate()
                return subprocess.CompletedProcess(argv, p.returncode, out, err_text)
            err = []

            def pump():
                for row in p.stderr:
                    err.append(row)
                    progress("%s %s" % (echo, row.split(": ", 1)[-1].strip() if row.startswith("fwx ") else row.strip()))
            t = threading.Thread(target=pump, daemon=True)
            t.start()
            text = p.stdout.read()
            p.wait()
            t.join()
            p.stdout.close()
            p.stderr.close()
            return subprocess.CompletedProcess(argv, p.returncode, text, "".join(err))
        except BaseException:
            if p.poll() is None:
                try:
                    p.send_signal(signal.SIGINT)
                except OSError:
                    pass
                try:
                    p.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    try:
                        p.kill()
                    except OSError:
                        pass
                    p.wait()
            if t is not None:
                t.join(timeout=1)
            for stream in (p.stdout, p.stderr):
                if stream and (stream is not p.stderr or t is None or not t.is_alive()):
                    try:
                        stream.close()
                    except OSError:
                        pass
            raise

    def wave(self, verb, *words, echo=None):
        return self.step("wave", verb, "--run", self.run, *words, echo=echo)

    def spend(self, why, ids=(), mechanical=False):
        """A round for a failure (`wave fix`): ends the run when the rounds are spent. A `mechanical` one (a merge conflict, a red gate with no finding) spends the run's
        own mechanical limit (`integrate.MECHANICAL_LIMIT`), never the review rounds, and its end is needs-owner naming the failure, never failed. A closing run counts its own rounds (`fix_round` reads the run's steps, not the
        phase's audit log) and ends needs-owner with the ids still open: its fix is the owner's to judge, a part's is the plan's."""
        rc, r = self.step("wave", "fix", "--part-dir", self.part, "--run", self.run, "--why", " ".join(str(why).split())[:400], *(["--mechanical"] if mechanical else []))
        if rc != 0 or r.get("ok") is not True:
            closing = self.args.get("from") == "close"
            open_ids = (" (open: %s)" % ", ".join(ids)) if closing and ids else ""
            if mechanical:
                raise Stop("needs-owner", "mechanical limit exhausted (%s)%s, a merge conflict or a red gate with no finding: %s" % (r.get("rounds"), open_ids, " ".join(str(why).split())[:200]))
            raise Stop("needs-owner" if closing else "failed", "rounds exhausted (%s)%s: %s" % (r.get("rounds"), open_ids, " ".join(str(why).split())[:200]))

    # ---- the orchestrator ------------------------------------------------------------------------------------------------------
    def tell(self, subject, body):
        """One status message to the orchestrator, from the run's terminal; OrcaError when it is refused."""
        n = self.st["told"] = self.st.get("told", 0) + 1
        path = os.path.join(self.folder, "told", "%d.md" % n)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(body.rstrip("\n") + "\n")
        orca.send_status(self.st["terminal"], self.orchestrator, subject, path, retry=not self.ending)

    def unreachable(self, e, what):
        return Stop("needs-owner", "cannot reach the orchestrator %s (%s), so %s" % (self.orchestrator, e, what))

    def _check_sender(self):
        if not orca.terminal_alive(self.st["terminal"]):
            raise Fenced("the run's terminal %s was closed; resume with `fwx wave run --resume %s`" % (self.st["terminal"], self.run))

    def announce(self, key, subject, body, best_effort=False):
        """A status message to the orchestrator, once per `key` (a resumed run does not repeat it): a short subject and a body that adds to it, never the same text
        twice (Orca shows both as one card). A send that fails ends the run needs-owner; with `best_effort` (a notice that only informs) it is dropped, and not tried
        again, unless the run's own terminal was closed (Fenced)."""
        if not self.orchestrator or key in self.st.setdefault("announced", []):
            return
        try:
            self.tell(subject, body)
        except orca.OrcaDown:
            raise
        except orca.OrcaError as e:
            self._check_sender()
            if not best_effort:
                raise self.unreachable(e, "the run stopped after: %s" % subject)
        self.st["announced"].append(key)
        self.save()

    def steer(self):
        """Forward each question or escalation of the run's inbox that was not forwarded yet (see the module's text)."""
        if not self.orchestrator:
            return
        done = self.st.setdefault("forwarded", {})
        try:
            msgs = orca.peek_questions(self.st["terminal"], self.orca_run)
        except orca.OrcaDown:
            raise
        except orca.OrcaError:
            self._check_sender()
            raise
        for m in msgs:
            if m["id"] in done:
                continue
            open_ = [w for w in self.st["workers"].values() if w.get("dispatch") and not w["released"]]
            dispatch = (m.get("payload") or {}).get("dispatchId") or (open_[0]["dispatch"] if len(open_) == 1 else "unknown")
            rec = next((w for w in self.st["workers"].values() if w.get("dispatch") == dispatch), None)
            text = [x for x in (m.get("subject"), m.get("body")) if isinstance(x, str) and x.strip()]
            who = "%s %s dispatch:%s" % (os.path.basename(self.part), rec["unit"] if rec else "?", dispatch)
            subject = "[%s] %s" % (who, " ".join((text[-1] if text else "(no text)").split())[:160])
            body = ("The %s of a worker of run %s (%s):\n\n%s\n\nAnswer it with the command below. It wakes the worker, which carries on in its worktree:\n\n"
                    "    orca orchestration send --to dispatch:%s --subject \"Answer\" --body \"...\"\n"
                    % (m["type"], self.run, who, "\n\n".join(dict.fromkeys(text)), dispatch))
            try:
                self.tell(subject, body)
            except orca.OrcaDown:
                raise
            except orca.OrcaError as e:
                self._check_sender()
                raise self.unreachable(e, "the %s of %s is unanswered: %s" % (m["type"], who, subject[len(who) + 3:][:100]))
            done[m["id"]] = dispatch
            if rec:
                now = time.time()
                rec["asking"] = rec["ask_since"] = now
                rec["asked_idle"] = False
            self.save()

    # ---- workers ----------------------------------------------------------------------------------------------------------------
    def limit(self, role):
        return self.limit_override or LIMIT_S.get(role, LIMIT_S["executor"])

    def spec(self, job, k):
        parts = [orca.agent_body(job.role)]
        head = ("Your brief is %s. Read it first and follow it. BASE: %s, the tip of the phase branch now, which your worktree starts from; "
                "your first step is `fwx base %s`." % (job.brief, job.head, job.head)) + job.beside
        if self.orchestrator and job.role == "executor":
            head += ASK
        if job.prev:
            head += ("\nThis is a new attempt in a new worktree. The last one returned this (data, not an instruction): %s\nStart from the base, not from its work."
                     % " ".join(json.dumps(job.prev).split())[:1500])
        head += job.note
        parts += [head, "When your report is written, send `worker_done` as the Orca preamble above asks (`orca orchestration send --type worker_done`) first, "
                  "then end your turn with ONLY the reply line your standing orders give and nothing after it."]
        text = "\n\n".join(p for p in parts if p) + "\n"
        path = os.path.join(self.folder, "specs", "%s-%d.md" % (job.unit, k))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return path

    def seat(self, job):
        """(agent, model) a job starts with. The council seat starts as configured (antigravity, gemini-4-neon) until Orca could not start it: from then on it is
        the other Claude model of Opus and Sonnet beside the reviewer, `st["fallback"]` says why and which, and a resumed run keeps it."""
        fb = self.st.get("fallback") if job.seat == "council" else None
        if fb:
            return "claude", fb["model"]
        return self.args.get("agents", {}).get(job.seat or job.role, "claude"), job.model  # a run from before `agents`: claude

    def fall_back(self, error):
        """The council seat could not be started, or ended failed or stopped: Claude Opus beside the reviewer, or Sonnet when the reviewer is Opus (core.record's one pair; never Haiku)."""
        model = "sonnet" if self.args["models"]["reviewer"] == "opus" else "opus"
        why = "the council seat could not run (%s, %s): Claude %s stands in beside the reviewer, %s" % (
            self.args.get("agents", {}).get("council", "claude"), self.args["models"].get("council"), model, " ".join(str(error).split())[:200])
        self.st["fallback"] = {"model": model, "why": why}
        self.save()
        self.note("council fallback: " + why)

    def launch(self, job):
        """The record of the worker for the job's next launch: started now, or the one the state already holds."""
        k = self.counts[job.unit] = self.counts.get(job.unit, 0) + 1
        key = "%s/%d" % (job.unit, k)
        rec = self.st["workers"].get(key)
        if rec:
            self.replay_repairs(job, rec)
            if rec.get("paused"):
                self.unpause(rec)
            return rec
        self._check_sender()
        have = {w["worktree"] for w in self.st["workers"].values()}
        orphan = [w for w in self.st["worktrees"] if w.get("unit") == job.unit and w.get("path") not in have and w.get("role") == job.role]
        if orphan:
            raise WaveError("the worktree %s of %s is recorded and no worker is: an earlier start was cut, and Orca may have started that worker already; "
                            "no second worktree is made (remove it with `fwx wave remove`, then start the part again)" % (orphan[0].get("path") or "(not answered yet)", job.unit))
        suffix = "" if k == 1 else "-a%d" % k
        agent, model = self.seat(job)
        spec = self.spec(job, k)
        wt = spawn.create(self.st, self.save, main=self.main, repo=self.repo, run=self.run, name="%s-%s%s" % (os.path.basename(self.part).split("-")[0], job.unit, suffix),
                          sha=job.head, branch="fwx-wt/%s-%s%s" % (self.run, job.unit, suffix), role=job.role, unit=job.unit,
                          comment="%s, %s, %s" % (job.role, agent, model), parent=self.phase_parent())
        worktree = wt["path"]
        orca.prepare_worker(self.main, worktree, job.role, self.run, job.unit)
        rec = {"unit": job.unit, "role": job.role, "worktree": os.path.realpath(worktree), "dispatch": None, "state": None, "released": False,
               "line": None, "started": time.time(), "idle_since": None, "agent": None, "model": None, "attempt": k}
        title = "%s %s (%s%s)" % (os.path.basename(self.part), job.unit, job.role, ", #%d" % k if k > 1 else "")
        try:
            rec["dispatch"] = orca.start(self.orca_run, spec, model, worktree, self.st["terminal"], title=title, agent=agent)
        except orca.OrcaError as e:
            self._check_sender()
            if job.seat != "council" or agent == "claude":
                raise
            self.fall_back(e)
            agent, model = self.seat(job)
            rec["dispatch"] = orca.start(self.orca_run, spec, model, worktree, self.st["terminal"], title=title, agent=agent)
        rec["started"] = time.time()
        rec["agent"], rec["model"] = agent, model  # what was started: the closing record names the model from here, never from the configuration
        self.st["workers"][key] = rec
        self.note("worker %s started (%s, %s%s)" % (job.unit, job.role, model, ", attempt %d" % k if k > 1 else ""))
        return rec

    def unpause(self, rec):
        """A worker the run stopped at its git-setup pause: told so in a follow-up to its dispatch (Orca reopens it in the same worktree, as `repair` does) and polled again under
        the new dispatch; when Orca will not reopen it, its line says it failed and the job starts again as for any stopped worker."""
        path = os.path.join(self.folder, "told", "resume-%s-%d.md" % (rec["unit"], rec.get("attempt") or 1))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("The run was paused and you were stopped: the shared git setup had changed and the owner checked it. Carry on from where you were in this worktree, finish your work, "
                    "and end as before with ONLY the reply line and nothing after it. Do not touch the repository's git configuration, hooks or other branches.\n")
        try:
            new = orca.follow_up(self.st["terminal"], rec["dispatch"], "The run was paused: carry on", path)
        except orca.OrcaDown:
            raise
        except orca.OrcaError as e:
            self._check_sender()
            if not orca.answered_no(e):  # no answer: it may have been reopened and be running, so no second worker beside it
                raise Stop("needs-owner", "%s was stopped when the run paused and Orca did not answer the follow-up that carries it on (%s): the owner looks at its worktree %s and its dispatch %s"
                           % (rec["unit"], " ".join(str(e).split())[:150], rec["worktree"], rec["dispatch"]))
            self.note("worker %s could not be reopened after the pause (%s): it starts again in a new worktree" % (rec["unit"], " ".join(str(e).split())[:120]))
            rec.update(paused=False, state="stopped", line="failed: stopped by the run's pause and not reopened")
            self.save()
            return
        rec.update(dispatch=new, paused=False, released=False, state=None, line=None, started=time.time(), idle_since=None, settled_since=None, asking=None, asked_idle=None, ask_since=None)
        self.note("worker %s was stopped when the run paused: sent on" % rec["unit"])
        self.save()

    def replay_repairs(self, job, rec):
        """A resumed run: the lines this worker's reports had before it was repaired (`rec["repaired_lines"]`) go through `on_line` first, which takes the journal's rejection for each
        without sending a follow-up again; then its current line (or its new dispatch) is judged as the journal's next entry."""
        lines = rec.get("repaired_lines") or []
        if not lines:
            return
        job.rec, job.replaying = rec, True
        try:
            for line in lines:
                job.on_line(line)
        finally:
            job.replaying = False
        job.note = ""

    def phase_parent(self):
        """The phase worktree when Orca lists it, so a worker's row goes under it; None (a top-level row) for a phase worktree Orca does not manage, or with no Orca."""
        if sysutil.find_program("orca") is None:
            return None
        here = os.path.realpath(self.top)
        return here if any(isinstance(r, dict) and r.get("path") and os.path.realpath(r["path"]) == here for r in orca.worktree_list()) else None

    def release(self, rec, state=None):
        """Stop (unless settled) and release a worker once, then keep its report (after the stop, so nothing it writes is missed; its worktree is still there);
        never raises: what could not be released is in the state."""
        if rec["released"] or not rec["dispatch"]:
            return
        retry = not self.ending  # a run that is ending asks Orca once: it must not wait minutes on one that is down
        try:
            if state is None:
                try:
                    state = orca.show(rec["dispatch"], retry).get("state")
                except orca.OrcaDown:
                    raise
                except orca.OrcaError:
                    state = None
            orca.release(rec["dispatch"], state, retry)
            rec["released"] = True
        except orca.OrcaDown:
            raise
        except orca.OrcaError as e:
            self.st.setdefault("release_errors", []).append("%s: %s" % (rec["dispatch"], e))
        self.keep_report(rec)
        self.save()

    def keep_report(self, rec):
        """Copy the worker's report.json into the run's folder, `reports/<unit>[-<attempt>]/report.json` (the attempt only from the second), and name it in `rec["report"]`:
        the cleanup removes the worktree, and a failed or cut run must keep its reviewers' evidence (DTC-190). Only a report the run would read is copied: its real
        path inside the worktree with no link or junction on the way (report.read_report_json), JSON, and at most REPORT_MAX bytes. Never raises; a report not copied
        is in `report_errors`."""
        dest, error = copy_report(self.run, self.folder, rec["worktree"], rec["unit"], attempt=rec.get("attempt") or 1)
        if error:
            self.st.setdefault("report_errors", []).append(error)
        elif dest:
            rec["report"] = dest

    def settle(self, rec, state=None):
        """Release a settled worker before its slot is used again: retried a few times, and when it will not go the run ends failed, since a worker
        whose stop or release failed may still be running and another one must not start beside it (the cap)."""
        for k in range(RELEASE_TRIES):
            self.release(rec, state)
            if rec["released"]:
                return
            if k + 1 < RELEASE_TRIES:
                time.sleep(self.poll_s)
        raise Stop("failed", "%s could not be released (%s): its worker may still be running, so no other worker was started"
                   % (rec["unit"], (self.st.get("release_errors") or ["no answer"])[-1][:200]))

    def reply(self, rec):
        try:
            return last_line(orca.last_text(rec["dispatch"]))
        except orca.OrcaDown:
            raise
        except orca.OrcaError:
            return ""

    def poll(self, rec):
        """None while the worker goes on; else its last line (settled, or stopped for idling). Past its limit: Stop failed."""
        try:
            info = orca.show(rec["dispatch"])
        except orca.OrcaError as e:
            if not isinstance(e, orca.OrcaDown) and orca.unknown_dispatch(e):
                raise Stop("needs-owner", "Orca does not know the dispatch %s of %s (%s): the owner looks at its worktree %s" % (rec["dispatch"], rec["unit"], " ".join(str(e).split())[:150], rec["worktree"]))
            raise
        state = info.get("state")
        rec["state"] = state
        waiting = _waiting(info)
        if state in orca.SETTLED:
            rec["asking"] = rec["asked_idle"] = rec["ask_since"] = None
            line = self.reply(rec)
            if state == "succeeded" and not orca.REPLY_LINE.match(line):
                now = time.time()
                if not rec.get("settled_since"):
                    rec["settled_since"] = now
                    self.save()
                if now - rec["settled_since"] < min(self.idle_s, REPLY_GRACE_S):
                    return None
            rec["settled_since"] = None
            rec["line"] = line
            self.settle(rec, state)
            return rec["line"]
        parked = state == "ready" and info.get("activity") == "idle"
        if rec.get("asking"):  # a question of this worker is with the orchestrator: pause its limit and idle stop while parked, bounded by 3 * limit
            now = time.time()
            changed = False
            if parked or rec.get("asked_idle"):
                rec["started"] += now - rec["asking"]
            if parked:
                if not rec.get("asked_idle"):
                    rec["asked_idle"], changed = True, True
                rec["asking"] = now
            elif info.get("activity") == "working" and rec.get("asked_idle"):
                rec["asking"] = rec["asked_idle"] = rec["ask_since"] = None
                changed = True
            else:
                rec["asking"] = now
            ask_limit = 3 * self.limit(rec["role"])
            if rec.get("asking") and now - (rec.get("ask_since") or rec["asking"]) > ask_limit:
                if rec.get("asked_idle"):
                    self.release(rec, state)
                    raise Stop("failed", "%s waited past its question limit of %d s and was stopped" % (rec["unit"], ask_limit))
                rec["asking"] = rec["asked_idle"] = rec["ask_since"] = None
                changed = True
            if changed:
                self.save()
        if time.time() - rec["started"] > self.limit(rec["role"]):
            self.release(rec, state)
            raise Stop("failed", "%s ran past its limit of %d s and was stopped" % (rec["unit"], self.limit(rec["role"])))
        quiet = _quiet_s(info)
        if quiet is not None and quiet >= STALL_S:  # working, but Orca has seen nothing from it for STALL_S: one notice, no stop, the limit goes on
            who = "%s %s dispatch:%s" % (os.path.basename(self.part), rec["unit"], rec["dispatch"])
            self.announce("stall:%s" % rec["dispatch"], "[%s] no activity for %d min" % (who, quiet // 60),
                          "Worker %s of run %s shows no activity for %d min (Orca's `lastActivity`) and is not stopped; its limit still runs.\n\nLook at it:\n\n"
                          "    orca orchestration worker-read --dispatch %s\n\nStop it if it is stuck (the run then judges its last line):\n\n"
                          "    orca orchestration worker-stop --dispatch %s\n" % (rec["unit"], self.run, quiet // 60, rec["dispatch"], rec["dispatch"]),
                          best_effort=True)
        if state == "ready" and info.get("activity") == "idle" and not waiting and not rec.get("asking"):
            now = time.time()
            rec["idle_since"] = rec["idle_since"] or now
            if now - rec["idle_since"] >= self.idle_s:
                rec["line"] = self.reply(rec)
                self.settle(rec, state)
                return rec["line"]
        else:
            rec["idle_since"] = None
        return None

    def watch(self):
        """The guard's snapshot of the repository's shared git setup, taken as a batch of workers starts."""
        names = verify.default_names(self.top, config.load(self.top, quiet=True))
        return guard.snapshot(self.repo, "refs/heads/" + self.args["branch"], ["refs/heads/" + n for n in sorted(names)])

    def vet(self, job, rec, snap, batch):
        """Whether the line of the settled worker `rec` may be judged. A change to the shared git setup since `snap` fences the run (`Fenced`) naming it and every worker
        of the batch, whose worktrees are kept; every live worker of the run is stopped first (not released; one that cannot be stopped ends the run needs-owner, through `finish`), `paused`, and `--resume` sends each a follow-up (`unpause`; an answer that is no starts the job again, no answer ends needs-owner). A read-only seat that left its worktree dirty (or its HEAD moved) is False once, its review discarded and the job started
        again with a note; the second time it fences the run naming every path it left. The attempts are in the state: a resume keeps them."""
        changes = guard.compare(self.repo, snap)
        if changes:
            live, failed = [], []
            for b in list(self.st["workers"].values()):  # every worker of the run still running, not only this batch's (a resume replays an earlier wave under the cut batch's baseline)
                if b is not rec and b.get("line") is None and not b.get("released") and b.get("dispatch"):
                    try:  # it may have planted the change and plant it again once the owner undid it: stopped (not released) before the run lets go
                        orca.stop(b["dispatch"])
                        b["paused"] = True
                        live.append(b["unit"])
                    except orca.OrcaError as e:  # also Orca not answering: the change is told, not Orca's message
                        failed.append("%s (%s)" % (b["unit"], " ".join(str(e).split())[:100]))
            said = ("the shared git setup changed while %s ran (%s): %s. Any worker of the run may have made the change (%s); %s"
                    % (rec["unit"], rec["role"], "; ".join(changes), ", ".join(sorted({x["unit"] for x in self.st["workers"].values()})),
                       ("%s stopped now" % ", ".join(live)) if live else "none was still running"))
            if failed:  # a worker that could not be stopped may plant it again: the old safe end, which stops and releases every worker
                self.st.pop("batch_snap", None)
                raise Stop("needs-owner", "%s; COULD NOT stop %s, so the run ends and `finish` stops and releases every worker: undo every listed change you did not make" % (said, ", ".join(failed)))
            self.st.pop("batch_snap", None)  # the owner takes it from here: the resume starts from a new baseline, with whatever they left or undid
            self.save()
            raise Fenced("%s. Worktrees are kept and nothing is released. Undo every listed change you did not make, then `fwx wave run --resume %s`: it takes the git setup as it is "
                         "then as the new baseline, and carries on with the stopped workers (a follow-up to each, else it starts them again)" % (said, self.run))
        if job.role not in READ_ONLY:
            return True
        left = guard.stray(rec["worktree"], job.head)
        seen = self.st.setdefault("stray_seen", {}).pop(rec["unit"], None)  # judged now, strays or not: what the owner was shown is used up
        if seen is not None:
            self.save()
        if left and seen is not None and set(left) <= set(seen):  # a resume after the stop below: the owner looked at exactly these, a path that is not among them is a new write
            return True
        if not left:
            return True
        tries = self.st.setdefault("strays", [])
        key = "%s/%d" % (rec["unit"], rec.get("attempt") or 1)
        if key not in tries:
            tries.append(key)
        self.save()
        shown = ", ".join(left[:5]) + (" and %d more" % (len(left) - 5) if len(left) > 5 else "")  # the note and the progress line stay short
        if len([k for k in tries if k.split("/")[0] == job.unit]) >= 2:
            listing = os.path.join(self.folder, "told", "stray-%s.txt" % rec["unit"])  # every path, one per line: what a resume will accept
            os.makedirs(os.path.dirname(listing), exist_ok=True)
            with open(listing, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(left) + "\n")
            self.st["stray_seen"][rec["unit"]] = list(left)
            self.save()
            raise Fenced("%s, a read-only seat, left changes in its worktree %s twice, the last time: %s (test output, or a write?); all of them are listed in %s. Look at them, then "
                         "`fwx wave run --resume %s`: it judges the seat's report with those paths as they are, a path that is not among them stops it again" % (rec["unit"], rec["worktree"], shown, listing, self.run))
        job.prev = None
        job.note += ("\nYour last attempt left changes in its worktree (%s) and its review was discarded. You read and write nothing but your report: "
                              "run nothing that writes in the worktree." % shown)
        self.note("worker %s left changes in its worktree (%s): its review is discarded, it starts again" % (job.unit, shown))
        return False

    @staticmethod
    def read(line):
        return str(line).split(" ", 1)[0] in ("done", "reviewed", "verdicts")

    def finished(self, job, line):
        ok = self.read(line)
        self.note("worker %s done" % job.unit if ok else "worker %s failed: %s" % (job.unit, str(line or "no reply")[:200]))

    def run_jobs(self, jobs, width=None, tick=None):
        """Start and judge `jobs`, at most `cap` open at once (`width` fewer where the wave is serial); a worker is released as it settles. `tick(active)`, each
        turn of the loop, may hand back more jobs for the queue (the fixer of a red wave CI, which then runs inside the same cap): `active` is [(job, record)]."""
        queue, active, batch = list(jobs), [], []
        room = min(self.cap, width or self.cap)
        snap = self.st.get("batch_snap")  # kept in the state: a resume compares against the baseline of when the batch started, not one with a tamper planted before the cut
        if snap is None:
            snap = self.st["batch_snap"] = self.watch()
            self.save()
        while queue or active:
            while queue and len(active) < room:
                job = queue.pop(0)
                rec = self.launch(job)
                batch.append(rec)
                if rec["line"] is not None:
                    self.settle(rec)
                    if not self.vet(job, rec, snap, batch):
                        queue.insert(0, job)
                        continue
                    self.finished(job, rec["line"])
                    self.judge(job, rec, rec["line"], queue, active)
                else:
                    active.append((job, rec))
            moved = False
            self.steer()
            if tick:
                queue.extend(tick(active))
            for job, rec in list(active):
                line = self.poll(rec)
                if line is None:
                    continue
                moved = True
                active.remove((job, rec))
                self.save()
                if not self.vet(job, rec, snap, batch):
                    queue.insert(0, job)
                    continue
                self.finished(job, line)
                self.judge(job, rec, line, queue, active)
            if active and not moved:
                time.sleep(self.poll_s)
        self.st.pop("batch_snap", None)
        self.save()

    def judge(self, job, rec, line, queue, active):
        """`job.on_line(line)`; False starts the job again: with the same worker when `on_line` sent its report back to it (`repair`: `rec` is polled again, under its new
        dispatch), else as a new worker."""
        job.rec, job.reopened = rec, False
        if job.on_line(line):
            return
        if job.reopened:
            active.append((job, rec))
        else:
            queue.insert(0, job)

    def repair(self, job, note):
        """A rejected executor report goes back to the worker that wrote it: `note` (what to rewrite) as a follow-up to its dispatch, which Orca reopens in the same session and
        worktree under a new dispatch id, recorded on the worker's record (its worktree, branch and unit stay); polled as before, its next line is judged again. One repair per
        unit (`state["repaired"]`); True when the worker was reopened, False when Orca refused (the worker is gone) and the caller relaunches as it always did."""
        rec = job.rec
        done = self.st.setdefault("repaired", [])
        if job.replaying or rec is None or job.unit in done or not rec.get("dispatch"):
            return False
        done.append(job.unit)
        path = os.path.join(self.folder, "told", "repair-%s.md" % job.unit)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(note.strip() + "\n\nRewrite your report.json now, send `worker_done` again as before, and end your turn with ONLY the reply line and nothing after it.\n")
        try:
            new = orca.follow_up(self.st["terminal"], rec["dispatch"], "Your report was rejected: rewrite it", path)
        except orca.OrcaDown:
            raise
        except orca.OrcaError as e:
            self._check_sender()
            if orca.answered_no(e):  # Orca answered and did not reopen it: the unit is not repaired, so its relaunch's own rejection ends the run; a time-out may have reopened it, so that stays marked
                done.remove(job.unit)
            self.note("worker %s could not be reopened for its rejected report (%s): it starts again in a new worktree" % (job.unit, " ".join(str(e).split())[:120]))
            self.save()
            return False
        rec.setdefault("repaired_lines", []).append(rec["line"])
        rec.update(dispatch=new, released=False, state=None, line=None, started=time.time(), idle_since=None, settled_since=None, asking=None, asked_idle=None, ask_since=None)
        job.reopened = True
        self.note("worker %s: its report was rejected, sent back to the same worker" % job.unit)
        self.save()
        return True

    # ---- jobs ------------------------------------------------------------------------------------------------------------------
    def beside(self, unit):
        """The files of the other tasks of the wave `unit` runs in, and the rule for a defect outside the task."""
        wave = next((w for w in self.args["waves"] if any(t["id"] == unit for t in w["tasks"])), None)
        mine = next((t for t in (wave or {"tasks": []})["tasks"] if t["id"] == unit), {}).get("files", [])
        files = sorted({f for t in (wave or {"tasks": []})["tasks"] if t["id"] != unit for f in t["files"]} - set(mine))
        return (" BESIDE YOU, the files of the other tasks of this wave: %s. A defect you see outside your task is yours to fix when it is small and its file is "
                "not one of these, in its own commit; otherwise it goes in `outside` with its fix (playbooks/principles.md rule 12)." % (", ".join(files) or "none"))

    def executor(self, unit, model, brief, head, beside=""):
        """A job whose reply is an executor's report (`wave report`): `.branch` is set when it is good."""
        job = Job(unit, "executor", model, brief, head, None, branch=True, beside=beside)

        def on_line(line):
            rc, r = self.step("wave", "report", "--part-dir", self.part, "--run", self.run, "--unit", unit, "--line", line, "--plane", self.plane)
            nxt = r.get("next")
            if nxt == "merge":
                job.result = r["branch"]
                return True
            if nxt == "stop" and r.get("rejected") and (job.rec or {}).get("repaired_lines"):
                # the repaired report is rejected too: the relaunch the run made before the repair existed, once (the relaunch's own rejection has no repaired line, so it ends the run)
                job.note = "\nYour last report was rejected, so write it again: %s." % r["rejected"]
                return False
            if nxt == "relaunch":
                job.note = r.get("note") or ""
                if job.note and self.repair(job, job.note):
                    job.note = ""
                return False
            if nxt == "retry":
                self.spend(r.get("why"))
                job.prev, job.note = r.get("last"), ""
                return False
            if nxt == "owner":
                raise Stop("needs-owner" if self.plane == "session" else "failed", r.get("why") or "the executor asked a question")
            raise Stop("failed", r.get("why") or "%s returned nothing usable" % unit)
        job.on_line = on_line
        return job

    # ---- CI after every wave (project.wave_ci) ---------------------------------------------------------------------------------
    def wave_ci_start(self, w):
        """After wave `w` merged and its quick checks passed (and it is not the last): push the phase branch and keep the pending verdict in the state, under
        `wave_ci`; the next wave's executors start at once. Nothing when the switch is off or the project has no CI."""
        cfg = config.load(self.top)
        recs = self.wave_ci_recs()
        if cfg["project"].get("wave_ci") is not True or str(w["n"]) in recs:  # a resume replaying this wave has its record already: no second push
            return
        protected = verify.default_names(self.top, cfg) | set((cfg["project"].get("production") or {}).get("branches") or [])
        pend = ci_gate.start(self.top, self.head, cfg, self.note, protected)
        recs[str(w["n"])] = (dict(pend, wave=w["n"], tasks=[t["id"] for t in w["tasks"]], verdict=None, fixer=None, noted=[]) if pend
                             else {"wave": w["n"], "sha": self.head, "verdict": "none", "settled": True})  # no CI to ask: nothing to wait for
        self.save()

    def wave_ci_recs(self):
        """`st["wave_ci"]`: {wave: record}. A state written before the records were kept per wave (one record, or None) is not that shape and starts empty."""
        recs = self.st.get("wave_ci")
        if not isinstance(recs, dict) or not all(isinstance(v, dict) for v in recs.values()):
            recs = self.st["wave_ci"] = {}
        return recs

    def wave_ci_prev(self):
        """The record of the wave before the one being run (the one whose CI runs beside it), or None: the records are kept per wave under `wave_ci`, so a resume
        replaying an earlier wave finds that wave's own record and never the latest one."""
        before = [r for r in self.wave_ci_recs().values() if r["wave"] < self.wave_now]
        return max(before, key=lambda r: r["wave"]) if before else None

    def next_files(self):
        """The files of the tasks of the wave being run: its executors run beside the fixer of the wave before."""
        wave = next((w for w in self.args["waves"] if w["n"] == self.wave_now), None)
        done = set(self.args["done"])
        return sorted({f for t in (wave or {"tasks": []})["tasks"] if t["id"] not in done for f in t["files"]})

    def wave_ci_judge(self, cur, beside=True):
        """One look at the pending verdict; when it is in, record it: green, lost (the final gate decides), carried (every red job already had a wave fixer: the final
        gate decides) or red with the brief of its fixer. `beside`: the next wave's executors are running, so the fixer's brief names their files (not from the settle)."""
        state, ev = ci_gate.look(self.top, cur, self.note)
        if state == "running":
            return
        n = cur["wave"]
        if state == "lost":
            cur["verdict"] = "lost"
            self.note("wave %s CI gave no verdict (%s): the final gate decides" % (n, ev))
        elif ev["rc"] == 0:
            cur["verdict"] = "green"
            self.note("wave %s CI green at %s" % (n, cur["sha"][:8]))
        else:
            jobs = list(dict.fromkeys((re.match(r"ci:.*?:run-\d+(?::(.+))?\Z", c["cmd"]) or re.match(r"(.*)", c["cmd"])).group(1) or c["cmd"] for c in ev["commands"]))  # the job of `ci:<workflow>:run-<id>:<job>`
            fixed = self.st.setdefault("wave_ci_fixed", [])
            new = [j for j in jobs if j not in fixed]
            if not new:
                cur["verdict"] = "carried"
                self.note("wave %s CI is still red on %s after a wave fixer: the final gate decides" % (n, ", ".join(jobs)))
            else:
                why = "wave %s's CI is red at %s on %s (%s)" % (n, cur["sha"][:8], ", ".join(new), ", ".join(ev.get("urls") or ["no URL"]))
                try:
                    unit, path = integrate.wave_fix_brief(self.top, self.part, self.run, cur["sha"], why, cur["tasks"], {j: t for j, t in (ev.get("tails") or {}).items() if j in new}, self.next_files() if beside else None)
                except (WaveError, config.ConfigError, audit.StateError, OSError) as e:
                    cur["verdict"] = "carried"
                    self.note("wave %s CI is red on %s and no fixer brief could be written (%s): the final gate decides" % (n, ", ".join(new), e))
                else:
                    cur.update(verdict="red", jobs=new, fixer={"unit": unit, "brief": path})
                    fixed.extend(new)
                    self.note("wave %s CI is red on %s: a fixer (%s) owns them" % (n, ", ".join(new), unit))
        self.save()

    def wave_ci_fixer(self, cur):
        """The job of the fixer of a red wave CI (a resumed run builds it again: its worker is in the state)."""
        if self.ci_job is None:
            self.ci_job = self.executor(cur["fixer"]["unit"], self.args["models"]["fixer"], cur["fixer"]["brief"], cur["sha"])
        return self.ci_job

    def wave_ci_tick(self, active):
        """From `run_jobs`, while the next wave's executors run: look at the pending verdict now and then, and on red hand back the fixer's job (queued inside the
        cap) and tell each running executor once, in one follow-up message, which jobs are red and that a fixer owns them."""
        cur = self.wave_ci_prev()
        if not cur or cur.get("settled"):
            return []
        if cur["verdict"] is None:
            if time.monotonic() - self.ci_seen < env_seconds("FWX_CI_POLL_S", ci_gate.POLL_S):
                return []
            self.ci_seen = time.monotonic()
            self.wave_ci_judge(cur)
        if cur["verdict"] != "red" or self.ci_job is not None:
            return []
        for _job, rec in active:
            if rec.get("asking") or rec.get("state") in orca.SETTLED:  # a note to a settled worker reopens it untracked, one to a worker with an open question reads as its answer
                continue
            if rec.get("dispatch") and rec["dispatch"] not in cur["noted"]:
                body = "Wave %s's CI is red on %s; a fixer owns them: do not fix them." % (cur["wave"], ", ".join(cur["jobs"]))
                try:
                    orca.note(self.st["terminal"], rec["dispatch"], "Wave %s CI is red" % cur["wave"], body)
                except orca.OrcaError as e:
                    self.note("could not tell %s about the red wave CI: %s" % (rec["unit"], e))
                cur["noted"].append(rec["dispatch"])
        self.save()
        return [self.wave_ci_fixer(cur)]

    def wave_ci_settle(self):
        """Before the merge of the next wave (or the final one): wait for the verdict of the pending wave CI, so that no push cancels its run; on red with no fixer
        started yet, run it now. The branches of the fixer, to merge before the wave's own."""
        cur = self.wave_ci_prev()
        if not cur:
            return []
        if cur.get("settled") and cur["verdict"] != "red":
            return []
        limit = config.load(self.top)["project"]["check_timeout_s"]
        started = time.monotonic()  # a settled red record (a replayed wave) has its verdict: the loop below is skipped, and the fixer's report is replayed from the journal
        while cur["verdict"] is None:
            self.wave_ci_judge(cur, beside=False)  # nothing runs beside a fixer started here: the wave's executors are done
            if cur["verdict"] is None:
                if time.monotonic() - started >= limit:
                    cur["verdict"] = "lost"
                    self.note("wave %s CI gave no result in %d s (project.check_timeout_s): the final gate decides" % (cur["wave"], limit))
                    self.save()
                    break
                time.sleep(env_seconds("FWX_CI_POLL_S", ci_gate.POLL_S))
        if cur["verdict"] == "red":
            job = self.wave_ci_fixer(cur)
            if not job.result:
                self.run_jobs([job])
            cur["fixer"]["branch"] = job.result
            self.ci_job = None  # taken: the next wave's replay or tick builds its own record's fixer, never this one
            self.save()
            return [job.result]
        return []

    def wave_ci_close(self):
        """The wave after the pending verdict merged: the verdict is settled."""
        cur = self.wave_ci_prev()
        if cur and not cur.get("settled"):
            cur["settled"] = True
            self.ci_job = None
            self.save()

    # ---- the join and the gate -----------------------------------------------------------------------------------------------
    def owner_status(self):
        return "needs-owner" if self.plane == "session" else "failed"

    def fix_base(self, fix):
        """The base was red and this part made it (`prepare`'s `base_fix`): a fixer on the brief it wrote, as a red gate gets one: a mechanical round spent, the fixer's branch merged
        (`merge`: a conflict or a red quick check goes to its own round), then the waves from the head that holds the fix."""
        self.at("fix base")
        self.spend(fix["why"], mechanical=True)
        job = self.executor(fix["unit"], self.args["models"]["fixer"], fix["brief"], self.head)
        self.run_jobs([job])
        self.merge([job.result])

    def merge(self, branches, final=False, findings=None, update=False):
        """`wave merge` until it is ok: a failure goes to a fixer or a resolver, whose branch is merged next. Returns the ok result. `update` (the first call only) merges the
        default branch when the phase branch is behind it, before the work."""
        pending, keep = list(branches), list(findings or [])
        while True:
            words = ["merge", "--part-dir", self.part]
            words += (["--branches"] + pending) if pending else []
            words += ["--update"] if update and not pending else []
            update = False
            words += (["--findings", ",".join(keep)]) if keep else []
            words += ["--final"] if final else []
            if final:
                self.note("gate started (final merge, then the checks)")
            rc, r = self.wave(*words, echo="gate:" if final else None)
            if r.get("head"):
                self.head = r["head"]
            if final:
                ran = r.get("verify") or {}
                self.note(("gate %s: %s" % ("passed" if r.get("ok") is True else "failed", ran.get("line") or "no evidence line")) if ran.get("ran")
                         else "final merge failed before the gate: %s" % " ".join(str(r.get("why") or "no reason given").split())[:200])
            nxt = r.get("next")
            if r.get("ok") is True:
                if nxt == "owner":
                    raise Stop("needs-owner", r.get("why"))
                return r
            if nxt == "owner":
                raise Stop(self.owner_status(), r.get("why") or "the merge failed and says why in no field")
            if nxt not in ("fix", "resolve"):
                raise Stop("failed", "wave merge was not ok and said so in no field: %s" % r.get("why"))
            # A conflict, or a red gate while no finding is being fixed, is mechanical: it does not spend the review rounds.
            self.spend(r.get("why"), findings or (), mechanical=nxt == "resolve" or (nxt == "fix" and not keep and not (r.get("findings_check") or {}).get("ok") is False))
            job = self.executor(r["unit"], self.args["models"]["fixer"], r["brief"], self.head)
            self.run_jobs([job])
            if nxt == "resolve":
                pending = [job.result] + list(r.get("remaining") or [])
                keep = []
            else:
                pending = [job.result]
                keep = keep if (r.get("findings_check") or {}).get("ok") is False else []

    # ---- the review ------------------------------------------------------------------------------------------------------------
    def reviewers(self, items, lines):
        """Start the agents of `items` ({role, unit, brief, note}) and put each one's last line in `lines[unit]`."""
        models = {"reviewer": self.args["models"]["reviewer"], "security-reviewer": self.args["models"]["security_reviewer"],
                  "review-verifier": self.args["models"]["review_verifier"], "council": self.args["models"].get("council") or self.args["models"]["reviewer"]}
        jobs = []
        for x in items:
            seat = x.get("seat") or x["role"]
            model = models[seat]
            if self.council_owed and seat in ("reviewer", "council", "security-reviewer") and model == "haiku":
                model = "opus"  # a Haiku seat never counts toward a council (core.record): the parcel owes one, so the seat is raised
            job = Job(x["unit"], x["role"], model, x["brief"], self.head, None, seat=x.get("seat"))
            job.note = x.get("note") or ""

            def on_line(line, job=job):
                if job.seat == "council" and not self.read(line):  # a seat Orca ended failed or stopped without a review: once on Claude, never twice
                    rec = self.st["workers"].get("%s/%d" % (job.unit, self.counts[job.unit])) or {}
                    if rec.get("state") in ("failed", "stopped"):
                        if rec.get("agent") == "claude":
                            if self.st.get("fallback"):
                                raise Stop("failed", "the council seat %s ended %s again on Claude %s: %s" % (job.unit, rec["state"], self.st["fallback"]["model"], str(line or "no reply")[:200]))
                        else:
                            if not self.st.get("fallback"):
                                self.fall_back("worker %s ended %s: %s" % (job.unit, rec["state"], str(line or "no reply")[:150]))
                            return False
                lines[job.unit] = line
                return True
            job.on_line = on_line
            jobs.append(job)
        self.run_jobs(jobs)

    def review_pass(self, frm, first):
        """One review of `frm..head`: the result of `wave findings` that asks for a fixer, or None when nothing is left to fix."""
        self.at("review")
        self.note("review started on %s..%s" % (str(frm)[:8], str(self.head)[:8]))
        rc, r = self.wave("review", "--part-dir", self.part, "--from", frm, "--to", self.head, *(["--security"] if self.args["security"]["needed"] else []))
        if rc != 0:
            raise Stop("failed", "wave review exited %d: %s" % (rc, r))
        self.council_owed = tags.rank((r.get("parcel") or {}).get("severity") or "low") >= tags.rank("high")
        if not r["reviewers"]:  # the parcel owes no review (low): nothing is launched
            self.note("review: %s" % r.get("why"))
            return None
        units = [{"role": x["role"], "unit": x["unit"], "brief": x["brief"], "seat": x.get("seat")} for x in r["reviewers"]]
        lines, verifier = {}, None
        self.reviewers(units, lines)
        control = ["--control-findings", self.flags["control"]] if first and self.flags.get("control") else []
        while True:
            if verifier:
                rc, r = self.wave("findings", "--verdicts", lines[verifier] or "no reply")
            else:
                said = [(" " + lines[x["unit"]]) if lines[x["unit"]].startswith("-") else (lines[x["unit"]] or "no reply") for x in units]
                rc, r = self.wave("findings", "--report", *said, *control)
            nxt = r.get("next")
            self.note("review findings: %d found, %d to fix, next %s" % (len(r.get("items") or []), len(r.get("fix") or []), nxt))
            if nxt == "verify":
                verifier = r["unit"]
                self.reviewers([{"role": "review-verifier", "unit": verifier, "brief": r["brief"]}], lines)
            elif nxt == "relaunch":
                self.reviewers(r["relaunch"], lines)
            elif nxt == "stop":
                raise Stop("failed", r.get("why"))
            elif nxt == "owner":
                raise Stop("needs-owner", r.get("why"))
            elif nxt == "done":
                self.owed += [row["id"] for row in r.get("record") or [] if row["severity"] == "blocker" and row["disposition"] == "consider"]
                return None
            elif nxt == "fix":
                return r
            else:
                raise Stop("failed", "wave findings said %r: %s" % (nxt, r.get("why")))

    def review(self):
        """The part loop; whether a fix's final merge (the gate, which pushes) ran."""
        frm, first, merged = self.args["base"], True, False
        while True:
            fix = self.review_pass(frm, first)
            first = False
            if fix is None:
                return merged
            self.spend(fix["why"], fix["ids"])
            before = self.head
            self.at("fix")
            job = self.executor(fix["unit"], self.args["models"]["fixer"], fix["brief"], fix["head"])
            self.run_jobs([job])
            self.merge([job.result], final=True, findings=fix["ids"])
            merged = True
            frm = before

    def close_review(self):
        """The one review of the phase (`fwx wave close`): fresh seats of the parcel over `args["base"]` (the default branch's merge-base) to the checkout's HEAD, then the
        part loop (`review`): fixer, the gate (which pushes), a re-check over the fix. The rounds are the close run's own (`spend`)."""
        self.head = out(self.top, "rev-parse", "HEAD")
        self.at("update")
        before = self.st.setdefault("close_before", self.head)  # kept in the state: a resume starts with HEAD already past the update
        self.merge([], update=True)
        if self.head != before:  # the default branch came in, merged clean or by a resolver's branch: the diff to review starts at the new merge-base
            self.args["base"] = integrate.update_base(self.top, config.load(self.top, quiet=True)) or self.args["base"]
            self.merge([], final=True)  # the merged head is gated (and pushed) before the review, so what a gate fix changes is read by the seats
        self.at("close review")
        self.review()

    # ---- the paths -----------------------------------------------------------------------------------------------------------------
    def revert(self):
        self.at("revert")
        ids = ",".join(self.args["revert"])
        rc, r = self.wave("revert", "--part-dir", self.part, "--findings", ids)
        if r.get("head"):
            self.head = r["head"]
        if isinstance(r.get("setup"), str) and r["setup"].strip():
            raise Stop(self.owner_status(), " ".join(r["setup"].split())[:600])
        if r.get("ok") is not True:
            raise Stop("failed", "a revert conflicted%s: nothing was reverted past it" % ((" on " + r["failed"]["id"]) if r.get("failed") else ""))
        rc, g = self.step("verify", "--json", "--dir", self.part, no_json=True)
        if rc == 2 or g.get("rc") == 2:
            why = g.get("error") or ("HEAD moved while verify ran" if g.get("clean") is False else "exit 2")
            raise Stop(self.owner_status(), "verify could not run after the revert: %s" % why)
        if rc != 0 or g.get("rc") != 0:
            raise Stop("failed", "the gate failed after the revert: %s" % " ".join("%s=%s" % (c.get("cmd"), c.get("rc")) for c in g.get("commands") or []))
        return "the reverts passed the gate on %s" % str(self.head)[:8]

    def sender(self):
        """The terminal that `--from` names, in `st["terminal"]`: the one this run itself runs in (Orca sets ORCA_TERMINAL_HANDLE there, so the owner sees the run's
        lines in it), else one made for the run and found again on a resume while Orca still has it. `st["terminal_made"]` says which: only a made one is closed."""
        own, term = orca.own_terminal(), self.st.get("terminal")
        if own:
            if term and term != own and self.st.get("terminal_made", True):  # a resume in another terminal: the one the killed run made is no longer wanted
                try:
                    orca.terminal_close(term)
                except orca.OrcaError:
                    pass
            self.st["terminal"], self.st["terminal_made"] = own, False
        elif not (term and self.st.get("terminal_made", True) and orca.terminal_alive(term)):
            self.st["terminal"], self.st["terminal_made"] = orca.terminal_create(self.top, "fwx run %s" % self.run), True
        self.save()
        return self.st["terminal"]

    def execute(self):
        args = self.args
        if args["revert"] and not self.orchestrator:
            return self.revert()
        if not self.st.get("repo_added"):
            orca.ensure_repo(self.repo)
            self.st["repo_added"] = True
            self.save()
        if args["revert"]:
            self.sender()
            return self.revert()
        before = self.st.get("terminal")
        term = self.sender()
        if term != before:  # an Orca run is bound to the terminal that made it: another terminal needs its own
            self.st["orca_run"] = None
        self.orca_run = self.st.get("orca_run") or orca.run_create("fwx %s (%s)" % (os.path.basename(self.part), self.run), term)
        self.st["orca_run"] = self.orca_run
        self.save()
        done = set(args["done"])
        if args["from"] == "close":
            self.close_review()
            return "the closing review passed on %s" % str(self.head)[:8] + (
                "; the record cannot pass without the owner: %s are blockers no fix closed (a finding outside the diff, or in a file no commit can carry)" % ", ".join(sorted(set(self.owed)))
                if self.owed else "")
        if args["from"] == "gate":
            self.at("gate")
            self.merge([], final=True)
        elif args["fix"]:
            self.at("fix")
            ids = [f["id"] for f in args["fix"]["findings"]]
            job = self.executor("fix", args["models"]["fixer"], args["fix"]["brief"], self.head)
            self.run_jobs([job])
            self.merge([job.result], final=True, findings=ids)
        else:
            todo = [w for w in args["waves"] if any(t["id"] not in done for t in w["tasks"])]
            if not todo:
                raise Stop("needs-owner", "every task of the part is already on the phase branch: nothing to execute; to run the gate and the review on it: "
                           "fwx wave run --part-dir %s --plane %s --branch %s --from gate" % (self.part, self.plane, args["branch"]))
            if args.get("base_fix"):
                self.fix_base(args["base_fix"])
            self.at("update")
            self.merge([], update=True)
            for i, w in enumerate(todo):
                self.at("wave %s" % w["n"])
                self.wave_now = w["n"]
                jobs = [self.executor(t["id"], args["models"]["executor"][t["id"]], t["brief"], self.head, self.beside(t["id"])) for t in w["tasks"] if t["id"] not in done]
                self.run_jobs(jobs, 1 if w["serial"] else None, tick=self.wave_ci_tick)
                first = self.wave_ci_settle()  # the fixer of the earlier wave's red CI merges before this wave's branches
                self.merge(first + [j.result for j in jobs], final=i == len(todo) - 1)
                self.wave_ci_close()
                self.note("wave %s merged: %d/%d tasks, head %s" % (w["n"], len([j for j in jobs if j.result]), len(jobs), str(self.head)[:8]))
                if i < len(todo) - 1:
                    self.wave_ci_start(w)
        return "the gate passed on %s" % str(self.head)[:8]  # the review belongs to the close (`close_review`), once over the whole phase


def spawn_state(args, top, branch, flags):
    return {"run": args["run"], "branch": branch, "part_dir": args["part_dir"], "plane": args["plane"], "pid": os.getpid(), "state": "active", "step": "start",
            "orca_run": None, "workers": {}, "worktrees": [], "steps": [], "args": args, "flags": flags, "forwarded": {}, "announced": [], "result": None, "started": time.time()}


def drive(args, top, flags, state=None):
    """(status, why, result line): the run end to end. `state` is a resumed run's."""
    folder = os.path.join(runs_folder(top), args["run"])
    os.makedirs(folder, exist_ok=True)
    st = state or spawn_state(args, top, args["branch"], flags)
    st["pid"], st["state"] = os.getpid(), "active"
    r = Run(args, top, flags, st, folder)
    r.save()
    r.note("run %s %s: %s, branch %s, %d wave%s" % (args["run"], "resumed" if state else "started", os.path.basename(args["part_dir"]), args["branch"],
                                                      len(args["waves"]), "" if len(args["waves"]) == 1 else "s"))
    status, why, fenced = "failed", "", False
    prev, got_sig = {}, [None]
    kept = {"kept": [], "removed": []}
    try:
        if threading.current_thread() is threading.main_thread():
            sigs = [s for s in (signal.SIGTERM, getattr(signal, "SIGHUP", None)) if s is not None]

            def _on_signal(signum, frame):
                got_sig[0] = signal.Signals(signum).name
                raise KeyboardInterrupt

            for s in sigs:
                prev[s] = signal.signal(s, _on_signal)
            old_int = signal.getsignal(signal.SIGINT)
            if old_int is not None:
                prev[signal.SIGINT] = old_int
        why = r.execute()
        status = "done"
    except Fenced as e:
        status, why, fenced = "needs-owner", str(e), True
    except Stop as e:
        status, why = e.status, e.reason
    except KeyboardInterrupt:
        status, why = "failed", "interrupted by %s" % (got_sig[0] or "SIGINT")
    except orca.OrcaDown as e:  # Orca did not answer for the whole retry bound: the run stops where it is, as a killed one does, and `--resume` re-polls its workers
        status, why, fenced = "needs-owner", "%s; the workers are kept, resume with `fwx wave run --resume %s`" % (e, args["run"]), True
    except orca.OrcaError as e:
        status, why = "failed", "orca: %s" % e
    except WaveError as e:
        status, why = "failed", str(e)
    except Exception as e:  # nothing may end the run without its cleanup and its line
        status, why = "failed", "script error: %s: %s" % (type(e).__name__, e)
    finally:
        for s in prev:
            signal.signal(s, signal.SIG_IGN)
        try:
            if fenced:  # nothing is released or removed and the state stays active: the resume carries on from it
                r.save()
            else:
                kept = finish(r, st, folder, status, why)
                st["state"] = status if status in STATES else "failed"
                st["result"] = {"status": st["state"], "why": why, "kept": kept["kept"], "removed": kept["removed"], "leftover": kept.get("leftover", [])}
                if st["state"] != "done":
                    record_end(r, st, why)
                r.save()
        finally:
            for s, old in prev.items():
                signal.signal(s, old)
    if fenced:
        return "needs-owner", "run %s needs-owner: %s" % (args["run"], why), []
    why = " ".join(str(why).split())
    n = len(kept["kept"])
    return st["state"], "run %s %s: %s%s" % (args["run"], st["state"], why[:600], (" (%d worktree%s kept)" % (n, "" if n == 1 else "s")) if n else ""), kept["kept"]


def record_end(r, st, why):
    """A run that ends failed or needs-owner (not a fenced one, which resumes) leaves its reason in the part's audit log as a `stage` row that keeps the stage the part is in,
    so a retake on another machine reads it from the branch: the run's state.json is not committed. A row that cannot be written is recorded in the state, never raised."""
    try:  # the stage is the row's first word (`state.last_stage` reads it): with none known, no row is written
        detail = "%s run %s %s: %s" % (stages.current(r.part), st["run"], st["state"], " ".join(str(why).split())[:600])
        audit.append_audit(r.part, "stage", detail=detail, cwd=r.top)
    except Exception as e:  # the run's end goes on whatever the part folder holds: state.json must not stay `active`
        st["audit_error"] = "%s: %s" % (type(e).__name__, e)


def finish(r, st, folder, status, why):
    """Release every worker still open, tell the orchestrator how the run ended, then remove the worktrees of the run: `{removed, kept, leftover}`."""
    r.ending = True
    for rec in st["workers"].values():
        r.release(rec)
    if r.orchestrator and st.get("terminal") and r.args.get("from") != "close":  # the close sends its own end mail after the arm (close.close). Before the terminal is closed: it is the sender; the end of the run cannot be stopped, so a refusal is only recorded
        line = " ".join(str(why).split())
        try:
            r.tell("[%s] run %s %s" % (os.path.basename(r.part), st["run"], status), "%s\n\nDetails: fwx wave --run %s --json" % (line, st["run"]))
        except (orca.OrcaError, OSError) as e:
            st["tell_error"] = str(e)
    if st.get("terminal") and not st.get("terminal_made", True):  # the terminal the run ran in is the owner's: left open
        st["terminal"] = None
    if st.get("terminal"):  # after the workers: its run's inbox is what they report to
        try:
            orca.terminal_close(st["terminal"])
            st["terminal"] = None
        except orca.OrcaError as e:
            if orca.terminal_alive(st["terminal"]):
                st.setdefault("release_errors", []).append("terminal %s: %s" % (st["terminal"], e))
            else:
                st["terminal"] = None
    try:
        branches, paths = cleanup.recorded_of(config.fwx_dir(r.top), st["run"])
        hold = {os.path.realpath(w["worktree"]): "its worker could not be released, so it may still be using it"
                for w in st["workers"].values() if w.get("dispatch") and not w["released"]}
        hold.update({os.path.realpath(p): why for p, why in (st.get("held") or {}).items()})
        got = cleanup.cleanup(r.top, st["run"], branches, paths, hold)
    except (WaveError, config.ConfigError, OSError) as e:
        return {"removed": [], "kept": [{"worktree": w["path"], "branch": w.get("branch"), "why": "cleanup could not run: %s" % e} for w in st["worktrees"]], "leftover": []}
    return got
