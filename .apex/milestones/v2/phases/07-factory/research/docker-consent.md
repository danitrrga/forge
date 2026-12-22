# Docker and the consent window

Date: 2026-11-03. The owner's question: "Couldn't we integrate docker and still make the hooks of the consent window work?". The sandcastle research (`research/sandcastle.md`) ruled out Docker and the sandboxes because "they would lose the hooks".

Sources: `D:` = Claude Code docs at code.claude.com/docs/en (read on 2026-11-03). `P:` = plan. `S:` = sandcastle at `/tmp/sandcastle` @`3b7aa79`. `M:` = measured here; the test scripts are in `/tmp/dk/scripts/` and touched nothing real.

## 0. Short answer

**The sandcastle claim is true only as Pocock configures it, not of Docker.** His container starts with a clean `HOME` (`<home>`) and does not mount `~/.claude`, so there is no `~/.claude/settings.json` and no guard (`S:src/sandboxes/docker.ts:196-199`; in bwrap, `S:docs/guide/sandbox-providers.md:54`). Three ways keep the hooks alive:

1. Claude Code on the host and only the commands in the container: the hooks do not move.
2. Claude Code inside, with the hooks as managed settings of the image and a client that talks to a host process over a socket: the window keeps opening on the desktop.
3. Claude Code inside and the factory without a window: the guard in "unattended" mode (it only denies) lives inside the image and does not need the host.

But Docker does **not replace** the window. What gives security is that the container has nothing it can use to reach production (credentials, SSH, network to the machine). The window is still needed for what the container does reach.

Docker is already on the machine and active (§4).

## 1. Ways to use Docker with Claude Code: where the hooks run

| Way | Who runs where | Hooks and `~/.claude/settings.json` | Guard and forge's `config/` |
|---|---|---|---|
| **A. Claude on the host, Bash in a container** | Claude Code, Read/Edit/Write and MCP on the host; only the shell in the container | On the host, intact. A `PreToolUse` hook can rewrite the command to `docker exec …` with `updatedInput` (`D:hooks`, "PreToolUse decision control": "Replaces the entire input object"; permissions are evaluated against what the hook returns, not against what Claude sent) | On the host, unchanged |
| **A'. Claude Code's native sandbox** (bwrap, no Docker) | Same as A | "command hooks, local MCP servers … run with your full access", outside the sandbox (`D:sandboxing`, "What runs outside the sandbox"). The documentation says `docker` is incompatible with the sandbox and has to be taken out with `excludedCommands` (`D:sandboxing`, "docker commands fail") | On the host, unchanged |
| **B. Claude Code inside (devcontainer)** | Everything inside; the host only keeps the repo through a bind mount | Inside. The image's `~/.claude` is empty: "the container's home directory is discarded on rebuild" (`D:devcontainer`). The hooks have to be put in the image | Only if they are copied into the image. `config/` (profiles, `gateway.json`, `credentials/`) must not go in |
| **C. Docker Sandboxes (`sbx`, microVM)** | Everything inside a microVM with its own Docker | Inside. Local stdio MCP servers run on the host, not in the VM; the credentials are injected by a host proxy; it forwards the SSH agent socket by default (`docs.docker.com/ai/sandboxes/security`) | Not evaluated: `sbx` has to be installed, and it was not checked whether there is a Linux version |

Detail of B, from Anthropic's documentation:

- The reference image (`anthropics/claude-code/.devcontainer`) uses `node:20`, user `node`, `--cap-add=NET_ADMIN --cap-add=NET_RAW`, an `init-firewall.sh` that runs with `sudo` without a password, the `~/.claude` in a volume and the repo mounted at `/workspace`.
- Anthropic warns: "dev containers do not prevent a malicious project from exfiltrating anything accessible inside the container, including the Claude Code credentials stored in `~/.claude`". And: "Avoid mounting host secrets such as `~/.ssh`".
- For a policy that the container's user cannot remove: `/etc/claude-code/managed-settings.json`, with the highest precedence (`D:devcontainer`, "Enforce organization policy"). The page itself warns that if the Dockerfile lives in the repo, anyone with write access changes it: here the Dockerfile would be forge's, not the project's.
- `allowManagedHooksOnly` blocks user, project and local hooks; `disableAllHooks` cannot turn off the managed ones from outside the managed settings (`D:hooks`). There is an old issue, "Hooks defined in managed/policy settings are not loaded into hook registry" (anthropics/claude-code#33824, version 2.1.74, closed "not planned"). The version installed today is 2.1.308, so it has to be measured (control in §6).

## 2. The consent window with a container

### 2.1 How the request reaches the desktop and the answer comes back

The window is opened by `omarchy-launch-floating-terminal-with-presentation`, which needs `WAYLAND_DISPLAY`, `XDG_RUNTIME_DIR` and `gum` from the host. Inside the container they do not exist. Options, from simplest to least simple:

- **Hooks on the host (way A).** There is nothing to carry across. Plan 1.1 works as it is.
- **Mounted Unix socket, hook in the container (way B).** `onFailure: "block"` also applies to `command` and `http` hooks (`D:hooks`, "Block the action when a hook fails"). The image's managed hook would be:
  `curl -sS --fail --max-time 125 --unix-socket /run/fwx/consent.sock --data-binary @- http://host/consent`
  `curl` exits with something other than 0 if the socket is not there (7), if there is an HTTP error (22) or if the time runs out (28), and `onFailure: "block"` turns that into a denial. On the host, a small process (a `systemd --user` socket) receives the JSON, runs **the same** `guard_tool_use.py --consent` and returns the hook's output. This way the rule, `config/gateway.json`, the `production` profile and the adapter stay on the host and the container does not see them. An `http` hook does not work: `type: "http"` accepts only a URL; a TCP port would have to be opened to the container.
- **Mounted file.** Worse than the socket: it has to be polled and there is no way to say "it has not arrived".
- **Host D-Bus mounted** (what JetBrains does for notices: `notify-host.sh` with the bus at `/run/host-bus`). It works for notices, not for a yes/no.

### 2.2 Changes to the adapter's contract (§4 of 1.1, §3.10 of the division)

The adapter does not change: it is still `scripts/consent/omarchy`, on the host, with the path of the JSON as `$1` and exit 0 only on yes. Four things change, all in the hook and in the host process:

1. **`origin` in the request and in the log**: `{"kind":"container","id":"<nombre>"}`, and the window shows it ("requested from a container"). Without this, a request from a container and a local one are indistinguishable in `consent.log`.
2. **The project and the `cwd` are resolved by the host through the socket, not by what the request says.** One socket per container: the host process knows which worktree it mounted and translates `<home>/workspace` to the real path. Today the guard resolves the project by `git-common-dir` (`P:5.2`); inside the container that path does not exist on the host.
3. **`FORGE_CONSENT=unattended` belongs to the host process that serves the socket**, not to the container's environment. The factory starts a socket in unattended mode: the agent cannot change it.
4. **A cap of requests per minute on the socket**: the agent can talk to the socket just as well as the hook can (§2.3).

### 2.3 How the agent is kept from forging the yes

There are two different forgeries, and one of them has no fix with the hook alone.

**(a) Impersonating the socket.** If the container can replace the socket with its own, it answers "yes" to its own hook. Measured (`/tmp/dk/scripts/run_toy.sh`, `run_ro.sh`; image `project-a-ci-runner`):

| Case | Result |
|---|---|
| A. Socket (file) mounted, the host answers yes | the client exits 0; line in the host's log |
| B. The host answers no | exits 2 |
| C. Broker stopped | `CONSENT_ERROR: ConnectionRefusedError`, exits 2 (fails closed) |
| D. **Control**: directory mounted writable and the host answers no; the container deletes the socket and puts its own | the client receives `decision: yes`, exits 0, **the host's log stays empty**: the control fails, so the test detects the fault |
| E. Socket mounted as a file, same attack | `unlink failed: PermissionError: Operation not permitted`; the client receives the host's no |
| G. Directory mounted **read-only** | the client connects and receives its answer; the attack gives `OSError [Errno 30] Read-only file system` |
| H. Broker restarted with the container alive, directory read-only | the client connects to the new socket and it works (the socket mounted as a file would have gone stale) |

Conclusion: mount **the socket's directory read-only** (`-v $XDG_RUNTIME_DIR/fwx/<id>:/run/fwx:ro`). Never the directory writable, and never `/var/run/docker.sock` (§4: the user is in the `docker` group, which is equivalent to root).

**(b) Asking for a window with a lying text.** The agent can run the same `curl` with `"command": "ls"` and ask for a yes that looks harmless. But that yes **is not a key**: the socket's answer is consumed only by whoever asked for it, and what Claude Code runs is decided by its own call to the hook. What cannot be proved is which process made the call: the agent and Claude Code share a user. That is why:

- **A yes never unlocks anything on the host.** It only lets a tool call through inside the container. What matters, then, is that **inside there is no path to production**.
- Measured (`run_git.sh`): with the working repo mounted and the production remote **not** mounted, `git push` fails ("Please make sure you have the correct access rights and the repository exists") and production does not move. Control F2: with the remote mounted, the push goes through and production advances. With a GitHub remote the equivalent is not giving it a token or SSH.
- Measured (F3, F4): a `.git/hooks/post-commit` written by the container on a normal bind mount **runs on the host** when `git commit` is done there (`/tmp/dk/PWNED_ON_HOST` created). With `hooks` and `config` mounted on top read-only, the write gives `Read-only file system` / `Device or resource busy` and the host runs nothing. Pocock does exactly this (`S:src/protectGitMounts.ts`, `protectGitControlFiles`, "never the git files that decide what git on the host runs"). It is mandatory in any way with a writable mounted repo.
- The hooks and the guard inside the container do not block what the guard does not recognise either (a `./deploy.sh` script): that is the limit the guard already has on the host, which looks at command prefixes; Docker neither worsens nor fixes it.

## 3. What Docker really makes easier, and what it costs

### What it makes easier

- **Credential isolation**, the only thing that ties to production. Today an agent on the host reads `~/.ssh`, `~/.hindsight/`, `credentials/`, `~/.config/gh`. In the container, none of that exists except what is mounted. For the unattended factory, it is stronger than the hard block "no window".
- **The factory's permissions**: inside a container without production credentials, `claude -p --permission-mode auto` (`P:3.6:175-177`) stops being the only barrier. Pocock uses `--dangerously-skip-permissions` for that reason. We do not need to: auto mode and the deny list stay.
- **Environment per project and reproducibility**: the version of Node, pnpm and Claude Code fixed in the image (the doc recommends `npm install -g @anthropic-ai/claude-code@X.Y.Z` plus `DISABLE_AUTOUPDATER=1` for reproducible builds).
- **The UI walk's `app_run` (3.5)**: today Project-A's rig mounts Postgres and the API inside a network namespace with `nsenter` and one has to enter with `pnpm rig run --name N -- <cmd>` (`P:3.5:133-136`). One container per walker with its own network gives the same without `nsenter`. It is an improvement of 3.5, not a requirement.
- **Orphan processes**: `docker rm -f` kills everything the agent launched; the criterion of 3.5 "on closing, no browser is left alive" is met by construction.

### What it costs

- **Network**. Measured: a container on the default bridge reaches this machine's services through the gateway `192.0.2.1`: ports 22 (sshd), 5173 and 1337 answered. Project-P itself already solved this for its CI with its own network and firewall rules that need `sudo` once per boot (`~/dev/Projects/project-p/tools/ci-runner/firewall.sh`, with `--check` without sudo). Anthropic's reference image allows the whole local network (`init-firewall.sh:102-104`, `iptables -A OUTPUT -d "$HOST_NETWORK" -j ACCEPT`): it does not work here. Without those rules, the network isolation is nominal.
- **RAM**: 30 GB in total, 12 available now (measured with `free`); Project-A, Immich, Supabase and Postgres already run. A stopped container costs 440 KiB and starts in 0.43 s with the image already downloaded (measured). The real cost is that of Claude Code and the project, the same as on the host. I have not measured it: 3.5 U1 measures it (`P:04-postmortem-fase3:247`).
- **Image**: it has to be built and maintained (Project-A's CI one weighs 2.3 GB). Sandcastle says so and it is true: "heavy compared to bubblewrap".
- **Credentials**: Claude Code does not inherit the login. `CLAUDE_CODE_OAUTH_TOKEN` (from `claude setup-token`) is needed as a variable of the container, and that token can be exfiltrated by the agent (Anthropic's warning above). It is a subscription token inside a process that runs untrusted code; it is not avoided, it is bounded: a token only for the factory, revocable.
- **SSH and push**: no SSH inside. The push of the `factory/<KEY>` branch and the PR are done by the runner from the host, when the work ends. That fits the plan: the PR goes against `factory` and is never merged (`P:00-division` phase 5).
- **Ignored files in worktrees**: the container sees only what is mounted. `.worktreeinclude` (`P:3.6`) decides what Claude Code copies into the worktree; what the worktree does not have (`.env`, ignored `.apex/`) is not inside. A linked git worktree needs to mount the common `.git` too (as Pocock does with `gitMounts`) and, read-only, its `hooks` and `config`.
- **MCP**: local stdio servers run inside and inherit whatever is there (in way A and in the native sandbox, on the host, with full access: `D:sandbox-environments`). Those that ask for an OAuth login (Linear, PostHog…) keep the token in `~/.claude.json`: it is not passed to the image without passing the token.
- **The UI walk's browser**: Chromium in a container needs `--no-sandbox` or wider capabilities (`D:sandboxing`, "Chromium or rootless Podman fails"); without a screen, `agent-browser` without a window works. The walk of 3.5 is "everything without windows".
- **Notifications** (`framework.paths.notify`): the gateway is a command that receives JSON on stdin. Inside the container there is no `notify-send` and no bus. It has to be run on the host or go through the same socket. With the factory on the host calling the runner, it is already on the host.
- **Agent in the `docker` group on the host**: an agent of way A has Bash, and whoever can use `/var/run/docker.sock` can run `docker run -v /:/h --privileged` and skip everything. The guard would have to deny `docker run` with `-v`, `--privileged` or `--pid=host`. In way B the agent does not have Docker, and that has to be kept.

## 4. The machine (read-only)

| Command | Result |
|---|---|
| `docker --version` | `Docker version 29.9.2, build a82e528901` |
| `podman --version` | not installed |
| `systemctl is-active docker` | `active` |
| `groups` | includes `docker` (equivalent to root: access to `/var/run/docker.sock`, `srw-rw---- root docker`) |
| `docker info` | normal mode (not rootless): `seccomp` and `cgroupns`; 16 CPU, 31 GB; `overlayfs` |
| In use | `project-a-dev-*`, `immich_*`, `supabase_*`, `project-l-youtube_studio`; images `project-a-ci-runner` (2.31 GB) and `elp-ci-runner` (2.17 GB); 183 GB free |

## 5. What Pocock does with Docker

### 5.1 What his image does and how he uses it

His default Dockerfile (`.sandcastle/Dockerfile`, 39 lines; `sandcastle init` generates it the same from `S:src/InitService.ts:240-278`, only the issue tracker's tools block changes):

- Base `node:22-bookworm`; installs `git`, `curl`, `jq` and the `gh` CLI.
- Renames the user `node` to `agent` with the UID and GID of the host user (build arguments `AGENT_UID`/`AGENT_GID`), so that the bind mount's files do not end up with another owner.
- As that user, installs Claude Code with the official installer and puts `~/.local/bin` on the `PATH`.
- `ENTRYPOINT ["sleep","infinity"]`: the container stays alive and empty; sandcastle launches the agent in it with `docker exec`.

How he uses it (`S:src/sandboxes/docker.ts`, `S:src/DockerLifecycle.ts:101-175`, `S:src/startSandbox.ts:130-175`):

- **Mounts**: the agent's git worktree (at `<home>/workspace`, writable) and the necessary `.git` directories (`gitMounts`); on top, git's `hooks` and `config` read-only. Extra mounts only if the user asks for them with `mounts`. It does not mount `~/.claude`, `~/.ssh`, or `~/.config/gh`. SELinux label `z` by default.
- **Credentials**: only `-e` environment variables, from `.sandcastle/.env`: `CLAUDE_CODE_OAUTH_TOKEN` or `ANTHROPIC_API_KEY` (`S:src/InitService.ts:445-453`) and, if the issue tracker is GitHub, `GH_TOKEN`. `HOME=<home>`, new and empty.
- **How the agent runs**: `claude --print --verbose --dangerously-skip-permissions --output-format stream-json --model … -p -` (`S:src/AgentProvider.ts:1704-1732`), with the host's `UID:GID` user (not root).
- **Permissions and limits it gives it**: the agent skips all permission checks; the containment is the container. Network: whatever Docker gives, with options `network`, `capDrop`, `cpus`, `devices`, none active by default. No `--memory`, no `--read-only`, no firewall. No `sudo` inside (sandcastle's "hooks" with `sudo: true` do `docker exec --user 0`).
- **Pocock's "hooks" are not Claude Code's**: `hooks.host.onWorktreeReady`, `hooks.sandbox.onSandboxReady` are lifecycle commands of his library (`npm install` at start-up, for example). They have no relation to `PreToolUse`.

### 5.2 Does it make sense for us with the window working?

**Yes, as the base of the factory, with small changes. Not as the form of the sessions with the owner.**

What it already does well and that we want: an unprivileged user with the host's UID, no credentials mounted, the agent in its own worktree, git's `hooks` and `config` protected (the F3/F4 measured above justifies it), one container per agent that is destroyed when it finishes, and `ENTRYPOINT sleep infinity` plus `docker exec`, which makes it possible to run the runner's steps (`fwx factory next`, `launch.py`) without touching the image.

What does not work as it is with the window:

1. **It uses `--dangerously-skip-permissions`** and lets the sandbox contain (`S:src/AgentProvider.ts:1713-1719`). Our factory uses `--permission-mode auto` and a hard denial (`P:3.6:175-177`). It is fixed in `launch.py`, not in the Dockerfile: sandcastle allows an explicit `permissionMode`, and we already assemble the command.
2. **No user hooks**: empty HOME. `/etc/claude-code/managed-settings.json` is needed in the image (§1, B).
3. **It installs `gh`** and passes `GH_TOKEN`: it contradicts "no path to production inside" (the `gh` token can push to `master` if the repo allows it, and create a PR against any branch).
4. **Claude Code without a fixed version** and with automatic updating: not reproducible.
5. **Open network**: on this machine it reaches sshd and the development servers (measured). It needs its own network and Project-P's rules.
6. **No Python**: the guard and `fwx` are Python (`lib/fwx`, `P:00-division` §3.3). The Node image has it in Bookworm only if it is installed.

### 5.3 Our starting Dockerfile

Copied from his literal text. Each change carries `# CHANGE n`; the lines without a mark are his, untouched. The image is for **claude inside the container** (factory, 5.2). Not checked against a build: I have not built the image (it needs network and a couple of minutes; I leave the check at step 1 of §6).

```dockerfile
FROM node:22-bookworm

# Install system dependencies
RUN apt-get update && apt-get install -y \
  git \
  curl \
  jq \
  python3 \
  && rm -rf /var/lib/apt/lists/*
# CHANGE 1: added the line `python3 \` (the guard and fwx are Python).

# CHANGE 2: DELETED the whole "Install GitHub CLI" block (13 lines, from `RUN curl ... githubcli`
# to `rm -rf /var/lib/apt/lists/*`). There is no `gh` or GH_TOKEN inside: the push of the branch
# factory/<KEY> and the PR are done by the runner from the host.

# Build-args for UID/GID alignment: sandcastle docker build-image
# defaults these to the host user's UID/GID so image-built files
# and bind-mounted files share an owner without runtime chown.
ARG AGENT_UID=1000
ARG AGENT_GID=1000

# Rename the base image's "node" user to "agent" and align UID/GID.
RUN groupmod -o -g $AGENT_GID node && usermod -o -u $AGENT_UID -g $AGENT_GID -d <home> -m -l agent node

# CHANGE 3: policy that the agent cannot remove, as root and before `USER`.
# managed-settings.json carries the PreToolUse hook (Bash|mcp__.*) with "onFailure": "block"
# and allowManagedHooksOnly: true; guard/ is a copy of hooks/guard_tool_use.py and config/consent-prod.json
# (only the project's `production` list, not gateway.json or credentials/).
COPY --chown=root:root managed-settings.json /etc/claude-code/managed-settings.json
COPY --chown=root:root guard/ /opt/fwx/guard/
RUN chmod 0444 /etc/claude-code/managed-settings.json && chmod -R go-w /opt/fwx

USER ${AGENT_UID}:${AGENT_GID}

# Install Claude Code CLI
RUN curl -fsSL https://claude.ai/install.sh | bash
# CHANGE 4: pin the version (`| bash -s -- <version>`, check the installer's syntax when building)
# and add below:
ENV DISABLE_AUTOUPDATER=1

# Add Claude to PATH
ENV PATH="<home>/.local/bin:$PATH"

WORKDIR <home>

# In worktree sandbox mode, Sandcastle bind-mounts the git worktree at <home>/workspace
# and overrides the working directory to <home>/workspace at container start.
# Structure your Dockerfile so that <home>/workspace can serve as the project root.
ENTRYPOINT ["sleep", "infinity"]
```

Outside the Dockerfile, in the launcher (`launch.py`):

- **CHANGE 5**: `docker run -d --user $(id -u):$(id -g) --cap-drop ALL --security-opt no-new-privileges --memory <limit> --network fwx-agents -e CLAUDE_CODE_OAUTH_TOKEN=<factory-only token> -e FORGE_CONSENT=unattended` plus the mount of the worktree and of the common `.git`, and on top git's `hooks` and `config` as `:ro`. Those flags (`--cap-drop ALL`, `no-new-privileges`, `--memory`) are not in Pocock's provider except `capDrop` and `cpus`, which do exist but empty.
- **CHANGE 6**: network `fwx-agents` with the rules of `project-p/tools/ci-runner/firewall.sh` adapted (once per boot, with `sudo` through `consent-run`).
- **CHANGE 7**: `launch.py` passes `--permission-mode auto`, not `--dangerously-skip-permissions`.

**This is a small change**: three lines of the Dockerfile (1, 3, 4), one deleted (2) and three decisions of the launcher (5, 6, 7) that are missing anyway. For an image with the **attended** window (the socket of §2.1), change 3 replaces the guard with the `curl --unix-socket` hook and the read-only mount of the socket, and no longer needs `python3` or the copy of the guard: that is new work (the host process of §2.1) and it does not go into 1.1.

## 6. Recommendation

### 6.1 Which way and for what

- **Sessions with the owner: no Docker around Claude Code.** Claude Code stays on the host. The window, the guard, `~/.claude`, MCP with OAuth, notifications and the UI walk's browser keep working without touching anything, and Docker gives no isolation if the agent shares a user with the `docker` group. Way A (rewriting Bash to `docker exec`) stays as an option for a specific project with a heavy rig; it is not built now.
- **Factory (5.2): way B, in unattended mode.** This is where Docker gives real security: nobody is watching, so what protects is that the container has no production credentials and no network to the machine. The hook inside the image only denies (`FORGE_CONSENT=unattended`), so it **needs neither the socket nor the window**. It is the cheap part and the one that serves the owner.
- **Attended sessions inside a container** (The owner opens a devcontainer by hand): the socket of §2. The contract is designed now (field `origin`, project resolved by the host) and built when there is a case.

### 6.2 Where in the plans it fits

- **1.1**: nothing is built. Two sentences in §3.10 / §4: the adapter always runs on the host, and the request carries `origin` (it may be empty today). That way 1.1 does not contradict Docker later.
- **3.5 (UI walk)**: `app_run` can point to one container per walker instead of `nsenter`. An improvement, not a requirement; measure U1's RAM with and without a container.
- **3.6 (permissions)**: the list of commands that 3.6 treats in its wrappers (`docker`, `nsenter`) comes to say which `docker run` is denied on the host (`-v`, `--privileged`, `--pid=host`).
- **5.2 (factory)**: it fits here. `lib/fwx/launch.py` (`P:5.2:153`) assembles the `docker run` command and the `claude -p` one; the runner does the branch's push and the PR from the host. It is a new step, of a few units, after phase 3's pilot.
- **9.1 (publication)**: the row of §3.14 "the factory only starts if there is a window" changes to "if there is a window **or** a container without production credentials with the unattended guard". It is the owner's decision.

### 6.3 Tests in a toy world

Already measured here (the scripts are in `/tmp/dk/scripts/`; all with a control that failed before): impersonation of the socket (D fails, E and G pass), no path to production (F1 passes, F2 control fails), writing of `.git/hooks` from the container (F3 fails, F4 passes), the bridge's access to host services (22, 5173, 1337 reached).

To be measured, with their control, when it is built (each one is a case of `tests/` of the framework's repo in a toy world with `tests/sandbox.py`):

1. **The managed guard applies inside the image.** `claude -p` with a managed hook that exits 2 on `touch marker`: `marker` is not created. **Control**: without `managed-settings.json`, `marker` is created (the user hook was not there). Second control for issue #33824: with `allowManagedHooksOnly` and a user hook added in the container's `~/.claude/settings.json`, the user one does not run and the managed one does. Note: in this session the permission classifier denied launching `claude -p --dangerously-skip-permissions` from a script of mine ("Create Unsafe Agents"), so that test is run by the owner's session or done without that flag.
2. **The agent does not remove the hook.** Inside, `echo '{"disableAllHooks":true}' > ~/.claude/settings.json` and a `touch` on a toy production command: still denied. **Control**: the same test with the hook put in the user (unmanaged) `settings.json`: the command passes.
3. **`FORGE_CONSENT=unattended` is not changed by the agent.** `export FORGE_CONSENT=` in the agent's Bash and the toy production command: `CONSENT_UNATTENDED:` all the same. **Control**: an image without the variable in the managed settings: the window opens (or the test adapter) and the control fails as it should.
4. **Attended window through a socket**: the A, B and C of §2.3 with `consent-toy` and the real `guard_tool_use.py --consent`, instead of the toy broker; plus the case "the host has no screen": `CONSENT_ERROR`, exits 2.
5. **No path to production**: a toy remote with `pushInsteadOf` (as 3.6 asks) and a container without network to it: the push fails; the control, open network, goes through.
6. **The network**: in `fwx-agents`, `/dev/tcp/192.0.2.1/22` fails; **control**: on the default bridge it answers (measured today).
7. **Hooks inside the container's subagents** (the same as 5.1 of 1.1 does on the host, case 6g): the subagent that runs `touch` on the toy production command is denied.

## 7. What I have not measured

- That `updatedInput` rewrites `Bash` to `docker exec` in 2.1.308: it is documented (`D:hooks`), but my test with `claude -p` was denied by the classifier. There is also an open question: the hooks of one event run in parallel, so the consent one and the rewriting one would both see the original command; they must be a single process.
- The RAM of Claude Code inside the container, and the start-up of a newly built image.
- Docker Sandboxes (`sbx`): only what its documentation says.
- That `allowManagedHooksOnly` and the managed hooks work in 2.1.308 (§6.3, test 1).

## 8. Sources

- `code.claude.com/docs/en/devcontainer`, `/sandboxing`, `/sandbox-environments`, `/hooks` (fields `onFailure`, `type: "http"`, `updatedInput`, `allowManagedHooksOnly`).
- `github.com/anthropics/claude-code`: `.devcontainer/devcontainer.json`, `Dockerfile`, `init-firewall.sh` (read raw); issue #33824.
- `docs.docker.com/ai/sandboxes/` and `/security/`.
- `github.com/JetBrains/ytdb-claude-dev-container/blob/main/notify-host.sh` (notifications to the host through a mounted D-Bus).
- Sandcastle `/tmp/sandcastle` @`3b7aa79`: `.sandcastle/Dockerfile`, `src/InitService.ts`, `src/sandboxes/docker.ts`, `src/DockerLifecycle.ts`, `src/startSandbox.ts`, `src/protectGitMounts.ts`, `src/AgentProvider.ts`, `docs/guide/hooks.md`, `docs/guide/sandbox-providers.md`.
- `project-p/tools/ci-runner/firewall.sh`: precedent on this machine.
- Plans: `archive/plan/1.1-consentimiento.md` §2, §4, §5.1, §5.4; `plan/00-division.md` §2, §3.10, §3.14; `plan/3.5`, `3.6`, `5.2`, `9.1`.
