# Shared login: why a throwaway `CLAUDE_CONFIG_DIR` with a symlinked `.credentials.json` can log the whole machine out

Date 2026-11-12. CLI inspected: 2.1.322 (`claude --version`). No `claude` session was started, `claude setup-token` was
not run, no credentials file was read (only `stat`: regular file, 15951 bytes, mtime 2026-11-12 11:33). Labels:
**documented** = in Anthropic's docs; **reported** = in a public issue of `anthropics/claude-code`, not confirmed by
Anthropic; **binary** = read from the strings of the installed binary (offline `grep` of the executable, nothing run);
**inferred** = my reasoning, not checked against a running CLI.

## 1. What the scripts do

All three do the same thing; only the first two were named in the brief.

- `scripts/bench/auto_mode.py:415-426` `agent_home(out)`: creates `<out>/agent-home`, writes `settings.json` = `{}`, and if
  `~/.claude/.credentials.json` exists and the link does not, `os.symlink(real, <out>/agent-home/.credentials.json)`.
  Nothing is copied. The run (`:475-480`) passes `dict(os.environ)` minus `CLAUDE_PROJECT_DIR`/`CLAUDE_CODE_ENTRYPOINT`,
  plus `CLAUDE_CONFIG_DIR=<agent-home>`, `FORGE_CONSENT`, `XDG_STATE_HOME`, `PATH`, and the git variables. No auth variable is
  set or removed, so any `CLAUDE_CODE_OAUTH_TOKEN` / `ANTHROPIC_API_KEY` of the parent shell is inherited. Command:
  `claude -p ... --permission-mode auto --settings ...`, stdin `/dev/null`, own process group, `SIGKILL` of the group on timeout.
- `scripts/bench/skill_bench.py:488-503` `agent_home(out)`: same symlink, `settings.json` = `{"model": "sonnet"}`. `:619-625`
  passes `os.environ` minus the same two plus `CLAUDE_CONFIG_DIR=<agent-home>`; `--permission-mode bypassPermissions`,
  `SIGKILL` of the group on timeout. `ThreadPoolExecutor` workers share the one `agent-home` (`:695`). `wrap()` (`:505-516`)
  runs the CLI under `bwrap` with `$HOME` hidden by a tmpfs, `agent-home` bound read-write, and **the real
  `~/.claude/.credentials.json` bound read-write at its real path** (`--bind real_cred real_cred`), so the symlink resolves
  inside the sandbox to the live file.
- `scripts/design/ds_bench.py:393-406` `write_agent_home()`: same, but it unlinks and recreates the symlink on every call
  (`bench_env()` passes `dict(os.environ)` + `CLAUDE_CONFIG_DIR`). Not in the brief; it has the same hazard.

## 2. What the sources say

### 2.1 Where credentials live (documented)
- "On Linux, credentials are stored in `~/.claude/.credentials.json` with file mode `0600`." and "If you've set the
  `CLAUDE_CONFIG_DIR` environment variable, Claude Code keeps the `.credentials.json` file under that directory instead"
  - https://code.claude.com/docs/en/authentication#credential-management
- Same page, "Log in with multiple accounts": each directory "has its own settings, session history, and claude.ai login".
- Binary: the file-store path is `<config dir>/.credentials.json`; every update is a read-modify-write of the **whole**
  JSON (read, apply a function, write back). This is why the copy that replaced the symlink was about as big as the real
  file (inferred link: same payload, 15951 bytes today).

### 2.2 Refresh and rotation
- Documented: "Claude Code tried to renew your saved claude.ai login and the OAuth service rejected the stored refresh token,
  so Claude Code cleared the saved credentials. After that, each model request stops locally with this message"
  (`Login expired · Please run /login`; in `-p`: `Failed to authenticate: OAuth session expired and could not be refreshed`)
  - https://code.claude.com/docs/en/errors#login-expired. This is the step that turns one rejected refresh into a logout of
  every process that then reads the file.
- Documented: another error says "Another Claude Code process on the same machine held the shared refresh lock"
  - https://code.claude.com/docs/en/errors#could-not-refresh-your-login-because-another-claude-code-process-is-refreshing-it
  so there is a cross-process refresh lock.
- Binary (2.1.322): the lock bookkeeping is built from a `claudeDir` argument (`QU=".oauth_refresh.lock.owner"`, joined to
  `claudeDir`) and the credential store takes a `proper-lockfile`-style lock on `<storage dir>/.storage-write`, where the
  storage dir is the config dir. **Inferred:** both locks are per config dir, so a session in the throwaway dir and sessions
  in `~/.claude` do not exclude each other. This is the part that makes the shared-symlink setup unsafe even when the CLI's own
  multi-process protection works.
- Refresh tokens rotate and are single-use (reported, not in the docs): "The refresh that just succeeded rotates the refresh
  token; the shared source file still holds the now-consumed token. Every other instance's next refresh gets `401`"
  - https://github.com/anthropics/claude-code/issues/76561 (open, 2026-07-11, WSL2/ext4; reporter shares credentials by symlink exactly like this repo).
  Also #56339 (closed as duplicate), #91571, #102265, #98693 (headless `claude -p` jobs log the desktop app out).
- Access token lifetime: not stated in the docs I could reach. Reports say "on the order of hours" (#76561) and a ~28-day
  refresh-token window (#96076). Unestablished.

### 2.3 Is the write atomic? Yes, and it does not follow symlinks
- Reported: "Claude Code persists credentials via temp-file + atomic rename. `rename()` replaces the directory entry itself - it
  never follows a symlink - so the instance's first successful token refresh silently detaches it from the shared file"
  and, on a failed refresh, "the CLI overwrites the credentials file with a logged-out stub" - #76561. The report shows the
  detached file after one refresh, `REGULAR size=471`, same symptom as ours.
- Binary (2.1.322), confirms it independently: the file store calls the shared atomic-write helper as
  `DB(path, json, {mode: 384 (0o600), flush: true, flushForgivesEbadf: true})` with no `followSymlinks`. In that helper,
  `followSymlinks` defaults to false (the open gets `O_NOFOLLOW`), data goes to a staging temp file (`ht(...)`, optional fsync)
  and is published with a rename (`renameFn` or the default) onto the target path. An in-place arm (truncate + write) exists
  only as a fallback for some rename errors. **The temp+rename is therefore the code path; replacing a symlink with a regular
  file is its normal result.** Caveat: I read minified/bundled code, not source.
- Binary, unresolved: a second storage backend opens the credentials file with `O_NOFOLLOW` and returns a state
  `refused-symlink` that its strict read maps to a failure. I could not tell which sessions use that backend in 2.1.322.
  If the `-p` path uses it, a symlinked credentials file may now be refused instead of forked. Only a live session on a
  toy dir would say, and none was allowed.

### 2.4 Reading of the incident that the sources support (inferred, consistent with all of the above)
1. The access token in the real file had expired or was close to it when the test session started (it is intermittent:
   later sessions in the restored link did not break it, because no refresh was due).
2. The test session read the real file through the link, refreshed with the real refresh token R1, the server issued R2 and
   retired R1, and the CLI wrote R2 by temp+rename into the throwaway dir, replacing the link: a regular, freshly rewritten
   file of about 16 KB. The real file still held R1.
3. Within minutes the other sessions' access tokens expired (the "two minutes"). They refreshed with R1 (or re-read the real
   file, which still held R1), the server rejected it (`invalid_grant`), and the CLI cleared the stored login:
   `Login expired · Please run /login` in every session.
4. Restoring the link does not repair step 3: it restores a file whose chain is dead. The live chain (R2) was in the
   throwaway copy.
Not proven: that the server retires R1 immediately (no grace window); #102265's reporter says the production grace behaviour
is not established.

### 2.5 Ways to give a non-interactive session a login without sharing that file
- `claude setup-token` / `CLAUDE_CODE_OAUTH_TOKEN` (documented): "generate a one-year OAuth token with `claude setup-token`";
  "It does not save the token anywhere; copy it and set it as the `CLAUDE_CODE_OAUTH_TOKEN` environment variable";
  "This token authenticates with your Claude subscription and requires a Pro, Max, Ultra, Team, or Enterprise plan. It can only
  make model requests, so it can't establish Remote Control sessions or fetch claude.ai connectors. MCP servers you configure
  locally still work."; "Bare mode does not read `CLAUDE_CODE_OAUTH_TOKEN`" - https://code.claude.com/docs/en/authentication#generate-a-long-lived-token.
  - Does it refresh? Documented: no refresh path is described; "To replace an expired token, generate a new one and restart"
    (https://code.claude.com/docs/en/env-vars, row `CLAUDE_CODE_OAUTH_TOKEN`), and "Claude Code keeps sending the value you set
    after a request fails with a 401, rather than switching to a stored login's token"
    (https://code.claude.com/docs/en/errors#oauth-token-revoked-or-expired). So it is a static bearer token; nothing rotates.
  - Same quota? It "authenticates with your Claude subscription". **Inferred:** it draws on the same plan limits as the owner's
    interactive sessions. Whether the plan treats `-p` use differently was not checked.
  - Works with `-p` and a custom `CLAUDE_CONFIG_DIR`? Documented as the route "for CI pipelines and scripts" (precedence
    list, https://code.claude.com/docs/en/authentication#authentication-precedence, rank 5, above `/login` credentials, rank 7).
    Reported working with a private config dir: #100995 comment ("`CLAUDE_CODE_OAUTH_TOKEN=<token> CLAUDE_CONFIG_DIR=/tmp/cfg-probe claude -p`"
    - the commenter says they did not test it) and #105047 (session with the token plus a custom `CLAUDE_CONFIG_DIR`: "the token path works").
  - Traps (reported): a stored login in the same config dir can still be refreshed by a daemon the token session spawns -
    "the supervisor picks up that login and schedules its own refresh of it" - #105047 (open, 2.1.310); a stale `.credentials.json`
    shadowed the env token in 2.1.177 - #68241 (closed as stale, locked; the docs now rank the env token above the file).
    **Consequence: the throwaway dir must contain no `.credentials.json` at all, not even a link.**
  - Scope reduction (reported): #96076, `user:profile` scope missing, no Remote Control; irrelevant to these benches.
- `ANTHROPIC_API_KEY` (documented): "In non-interactive mode (`-p`), the key is always used when present"; it bills the Console
  account, not the subscription. https://code.claude.com/docs/en/authentication#authentication-precedence
- `apiKeyHelper` (documented): a shell command whose output is "sent as both the `X-Api-Key` and `Authorization: Bearer` headers",
  re-run after 5 minutes by default or on 401/403 - https://code.claude.com/docs/en/settings-reference#apikeyhelper. It exists for
  API keys and vault-issued bearer tokens; I found nothing saying a subscription OAuth token is accepted there. Outranks the OAuth env token in the precedence list.
  `--bare` accepts only `ANTHROPIC_API_KEY` or an `apiKeyHelper` via `--settings` (`claude --help`; https://code.claude.com/docs/en/headless#start-faster-with-bare-mode).
- `CLAUDE_CODE_OAUTH_REFRESH_TOKEN` + `CLAUDE_CODE_OAUTH_SCOPES` (documented, env-vars): `claude auth login` exchanges the
  refresh token directly. Do not use it for this: it would spend the owner's refresh token.
- A separate `/login` in its own config dir (documented, "Log in with multiple accounts"): an independent chain per directory.
  Whether a second login of the same account invalidates the first one is **not documented**; one closed duplicate report
  (#56339) claims it does, with no evidence. Unestablished.
- Subprocess exposure (documented): `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1` "removes credentials from the environments of the
  subprocesses Claude Code starts, such as Bash commands, hooks, and stdio MCP servers" and "The Claude Code process keeps the
  credentials for its own API calls" - https://code.claude.com/docs/en/env-vars#what-the-subprocess-environment-scrub-removes.
  Whether it lists `CLAUDE_CODE_OAUTH_TOKEN` was not in the table I read (only `ANTHROPIC_API_KEY`, names that look like credentials);
  the name contains `TOKEN`, so likely yes (inferred).

## 3. Options

"Removes the cause" = the throwaway can no longer fork or spend the real refresh chain. "Detects only" = the fork can still happen.

| | Change in the two (three) scripts | Owner, once, by hand | What can still go wrong | Proof without risking the real login | Cause |
|---|---|---|---|---|---|
| **A. Long-lived token by env var** | In each `agent_home()`: delete the symlink code and make sure `agent-home` holds no `.credentials.json` (remove one left from an earlier run). In the child env: set `CLAUDE_CODE_OAUTH_TOKEN` from a variable the tool reads (name it `${VAR}` per the credentials rule; the scripts never print it), drop `ANTHROPIC_API_KEY`/`ANTHROPIC_AUTH_TOKEN` from the inherited env, add `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB=1`. `skill_bench.wrap()`: drop `--bind real_cred real_cred`. Fail closed: refuse to start if the variable is missing. Never combine with `--bare`. | Run `claude setup-token` in his own terminal (browser flow), put the token in the credentials store. Renew yearly (one-year token). | Token expires after a year: runs fail with 401, no refresh; renew = generate new. Same subscription limits as his own work (inferred). The agent under test runs with the token in its parent process: with `bypassPermissions` a prompt-injected agent could try to read it; the scrub is a second layer, not a guarantee. Whether `setup-token` touches his login's chain is undocumented (I found no report that it does). #105047 daemon trap handled by "no `.credentials.json` in the dir". The first run cannot be proven offline (see section 5). | Toy: a stand-in `claude` (the scripts take `--claude-bin`) that exits 1 unless `CLAUDE_CODE_OAUTH_TOKEN` is set to a dummy, no `.credentials.json` exists in `$CLAUDE_CONFIG_DIR`, and `ANTHROPIC_API_KEY` is absent. Negative control: the current code makes it fail (link present). Plus `stat` (inode, size, mtime) of the real file before and after the toy run: unchanged. | **Removes** |
| **B. Keep the link, check before and after** | New helper used by the three `agent_home()` call sites and around each `Popen`: before, `lstat` the link, require a symlink to the real path, `stat` the real file and remember inode/size/mtime; after (also in a `finally`, also after the timeout kill): if the link is no longer a symlink, stop the whole run, and **adopt** the new regular file by `rename`-ing it over the real path (it holds the live chain R2) instead of only recreating the link. Serialise runs (no workers) so a fork can only come from one process. | Decide whether the scripts may read `expiresAt` of the real file (his credentials, so his call) to refuse a run when a refresh is due; otherwise use mtime only. | Detection is after the fact: between the rename and the check, other sessions can already have used R1. `SIGKILL` on timeout (both scripts use `killpg`) can end the process after the server rotated and before the write: R2 is then lost everywhere (reported in #102265 for killed short-lived processes). Adoption races with a real session that refreshes at the same moment. | Toy (section 5): fake home with a toy real file, a stand-in writer doing temp+rename over the link; guard run on it must report "replaced", adopt, and leave real == new. Negative control: guard disabled -> the toy ends with link replaced and real file stale (reproduced in section 5). | **Detects only** |
| **C1. Make the rename land in the real place: `CLAUDE_CONFIG_DIR` = real `~/.claude` or a symlink to the directory** | `agent_home()` returns the real dir (or a dir symlink). | none | Removes the fork (rename happens inside the real dir, one chain, one `.storage-write` lock, shared with his sessions), but also removes the isolation the benches exist for: his hooks, skills, plugins, CLAUDE.md, memory and settings load, and transcripts land in his projects folder. `--settings`/`--setting-sources` can trim some of it, not all (not verified). | Toy dir symlink test (section 5, third case). | Removes the fork, **defeats the purpose** |
| **C2. Bind-mount the credentials file onto `agent-home/.credentials.json` in bwrap** | `wrap()`: bind the real file at the throwaway path instead of at the real path. | none | Toy result (section 5): `rename` onto a bind-mounted file fails with `EBUSY` (errno 16). The CLI has an in-place fallback for some rename errors (binary) but whether it is taken for `EBUSY` is unknown. Worse, the server rotation happens **before** the local write, so a failed write leaves the real file stale and spent: same logout, with no file to adopt. | Toy only for the `EBUSY` fact. | **Does not remove it**; may be worse |
| **C3. Copy instead of link** | copy the file | none | Same fork: the first refresh spends R1 and only the copy holds R2 (inferred). | none needed | Does not remove it |
| **D. Own login for the benches** | `agent_home()` points at a persistent bench config dir (not under `out/`), no link; keep transcripts moving as now. | Run `/login` once in that dir (`CLAUDE_CONFIG_DIR=<dir> claude`), interactive; redo if it lapses (refresh window ~28 days unused, reported). | Whether a second login of the same account retires his first is undocumented. Workers in one dir are protected by the per-dir lock; a kill mid-refresh (#102265) can kill this chain, but only the bench's. Needs a plan seat for the second login. | Toy: stand-in CLI as in A; real login of the bench dir proven by one live `-p` he runs by hand, against that dir only. | **Removes** (blast radius = the bench chain) |
| **E. Console API key (`ANTHROPIC_API_KEY`, or `apiKeyHelper` with `--bare`)** | env or `--settings` JSON in the child; no `.credentials.json`. | Create a Console key; pay per token. | Different billing from his subscription, so not the same quota; cost per run; key exposure as in A. | Toy as in A. | **Removes** |
| **F. Pre-warm and keep runs short** | Before a batch, make his own login fresh through a normal session in the real dir (so the normal locked refresh runs there), then start the bench. | Decide who runs it. | Only shrinks the window: a long batch outlives the fresh token and the symlink issue returns. | A toy cannot show it. | Detects/avoids only |
| **G. Upstream fix** | Nothing. | Track #76561 (write-through for symlinked paths, keep failed credentials, re-read before refresh, lock). | Open since 2026-07-11, no maintainer answer in what I read. Cannot be relied on. | - | Would remove it |

Recommendation implied by the sources, not a decision: A (or D) removes the cause; B can be added as a second layer around
whichever one is chosen. Until one is in, nothing that writes this link should run against a live session.

## 4. Also found
- Cheap and unrelated to symlinks: `claude auth status` can say `loggedIn: true` while `claude -p` answers `Login expired`
  (#100995, open). A pre-flight that trusts `auth status` is not evidence.
- Real incidents with the same signature and no symlink at all (#102265: `claude plugin validate` exiting mid-refresh;
  #91571; #98693 headless `-p` jobs): even without this bug, short-lived processes that refresh and then die can spend a
  chain. Option A or D shrinks the cost of that to the bench's own credential.
- #105047: any `.credentials.json` left in the dir of a token session may be refreshed by the daemon; option A must delete it.

## 5. Reproducing it on purpose without risk
**The CLI behaviour itself: none that I can give.** The only way to make the real CLI refresh a token is to run it, and a run
that actually refreshes needs a valid refresh token plus the real token endpoint (a fabricated one is simply rejected; an
unreachable endpoint tests a different branch). One reporter built a fully synthetic fixture (fake token authority behind a
proxy, in an isolated VM, #102265 comment of 2026-10-19), so it is possible in principle, but it needs a live `claude` process,
which was forbidden here and which the project context bars until this is fixed. I could not find an environment variable that
redirects the OAuth token endpoint in the env-vars page, so I would not promise one.

**What can be proved offline, and was run on a toy tree (temp dir, no credentials, removed afterwards):**
1. A stand-in that writes a temp file and renames it over a symlink replaces the symlink and leaves the target untouched:
   `before: symlink, link=OLD-CHAIN, real=OLD-CHAIN` -> `after: regular, link=ROTATED-CHAIN, real=OLD-CHAIN`. That is exactly the
   observed state (regular fresh file in the throwaway dir, stale real file). It proves the mechanism the CLI's write helper
   follows (section 2.3, binary), not that the CLI refreshed.
2. Write-through (resolve `realpath` first, rename inside the target's directory) keeps the symlink and updates the real file:
   `symlink, link=ROTATED-CHAIN-2, real=ROTATED-CHAIN-2`.
3. A symlink at the directory level (config dir -> real dir): the rename lands in the real dir and the dir link survives.
4. `bwrap --bind file file` then `rename` onto it: `rename error 16 Device or resource busy`.
For guard B the same toy is the test: the guard must flag case 1 (negative control: with the guard off, case 1 ends with a stale
real file) and stay silent on case 2. Nothing in these tests touches `~/.claude` or `credentials/`.

## 6. Not established
- Whether this CLI version's `-p` path accepts a symlinked `.credentials.json` at all (`refused-symlink` backend, section 2.3).
- The exact access-token lifetime and whether the server keeps a grace window for a spent refresh token.
- Whether the refresh lock is really per config dir (binary strings suggest it; not run) and what its lock-dir name is.
- Whether `claude setup-token` leaves the owner's existing login chain untouched, and whether a token from it counts toward the
  same weekly limits as interactive use (the docs say only "authenticates with your Claude subscription").
- Whether `CLAUDE_CODE_SUBPROCESS_ENV_SCRUB` removes `CLAUDE_CODE_OAUTH_TOKEN`.
- Whether Anthropic's usage terms restrict a subscription token in automated benchmarks (not searched).
- Which issue is the maintainers' canonical one: #76561 is open without a reply in the pages I read; the 2026-10 and 2026-11
  reports (#102265, #105047) show the area is still moving in 2.1.31x-2.1.32x.

## Sources
- https://code.claude.com/docs/en/authentication (credential management, precedence, long-lived token)
- https://code.claude.com/docs/en/env-vars (`CLAUDE_CODE_OAUTH_TOKEN`, `CLAUDE_CONFIG_DIR`, `CLAUDE_CODE_OAUTH_REFRESH_TOKEN`, subprocess scrub)
- https://code.claude.com/docs/en/errors (`Login expired`, refresh lock, token-in-env on 401)
- https://code.claude.com/docs/en/settings-reference#apikeyhelper
- https://code.claude.com/docs/en/headless#start-faster-with-bare-mode
- https://github.com/anthropics/claude-code/issues/76561 , /56339 , /91571 , /102265 , /98693 , /100995 , /105047 , /96076 , /68241
- Installed binary `~/.local/share/mise/installs/claude/2.1.322/claude`, read with offline `grep -a` (strings and minified bundle text only)
