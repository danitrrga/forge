# Status: 04-cache-tax-asks

## Now
Pull request 3 of the cache-tax repository is ready to merge (head `c83c59b`). After the merge the installed checkout is updated and the worktree and
branch are removed.

## Done
- Measured when the guard stays silent, and reproduced its question in a chat driven the way Orca drives one.
- The guard asks after a restart, after a change of model, at an unknown age and before a skill typed as a slash command; a prompt nobody can
  answer for goes out with its price in the log; keepwarm pings no model without a cache.
- Reviewed by a second model; its two findings are fixed and re-checked. 297 tests pass.

## Known limits
- Claude Code's own skills typed as a slash command go out unasked: the engine lists them like `/clear`.
- A chat with no record yet (from before the update) can be asked about once while its cache is still warm.
- Declining an orchestrator command on a cold chat still marks the chat as an orchestrator, so its next turn starts 24 hours of pings.

## Blocked
Nothing.
