# The end-of-part gate runs on GitHub CI

The end-of-part gate runs on GitHub CI: it pushes the phase branch, opens or updates a draft PR, waits for the CI workflow's result on that head, and runs forge lint --all locally (about 2 seconds; CI lacks the private deny list). If offline or CI is unavailable it falls back to the local gate. CI runs every suite in about 6 minutes sharded, against 8-16 locally; local load causes false failures that cost 20-60 minute fix rounds.

Source: .apex/milestones/v1/phases/09-trim/decisions.tsv D26 (2026-11-24)

## Amendment: CI after every wave (heal v2/13-run-reliability, 2026-12-16)

With `project.wave_ci` on (off by default: CI minutes cost money on a private repository; forge, public, turns it on), the same CI also
runs after every wave, without making the run wait: after wave N merges and its quick checks pass, the gate pushes the phase branch (still
the one writer, never forced) and wave N+1 starts at once; wave N+1's merge waits for head N's verdict, so no push cancels a run in
flight. A red verdict starts a fixer scoped to wave N's files, with the failing steps' log tails, whose branch merges before wave N+1's;
a job still red after its wave fixer is left to the final gate. The final gate is unchanged. Why: in 14.1 the full suite first ran at the
final gate after 7 tasks and found about 7 causes in about 20 test files, one extra fix round of about an hour; the tasks' own tests
would not have caught them. A pre-push gitleaks in `checks_quick` (`{base}`, the head before the merge) keeps a leaked token out of the
pushed history. Sources: heal 13's research/run-data.md and council-gemini-round4.md.
