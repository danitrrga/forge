---
title: Your stack
description: Where Plasma keeps your settings, skills, and secrets, which files you edit, and what belongs in git.
---

Copying skills, *tool servers* (also called MCP servers), and rules into each repository makes them drift, and keeping settings inside the program's folder risks losing them on updates.

Plasma splits your setup into two fixed folders in your home directory. Your *stack*, at `~/stack`, holds the settings and skills you write. Your *machine folder*, at `~/.plasma`, holds secrets, downloads, and state that belong to this computer alone. The program itself lives in `~/.plasma/engine` as a git clone, separate from your settings. Running `plasma init` creates both folders; the installer runs it for you.

`plasma update` updates Plasma itself without touching the settings and skills you wrote. It updates three things in your stack: the version numbers of your pinned tools and plugins, the version record in `config/plasma.lock.json`, and the files of online skills. See [Update](/docs/update/).

## Which files you edit

Besides `.gitignore`, everything in `~/stack` lives under `config/` or `skills/`:

- `config/plasma.json`: machine-wide settings, such as integrations and `projects_dir`.
- `config/projects/NAME.claude.json`: one file per project, such as `shop.claude.json`.
- `config/mcp-registry.json`: your *server list*, defining the tool servers projects can choose from.
- `config/AGENT-SYSTEM.md`: what your agents should know about this setup; see [below](#instructions-for-the-agents-of-every-project).
- `config/gateway.json`: rules for the Linux-only consent window, which is off by default; see [Stack settings](/docs/stack-settings/#integrationsconsent).
- `skills/NAME/SKILL.md` or `skills/GROUP/NAME/SKILL.md`: your skills.

`plasma init` creates all of these except your own project files and skills.

A folder in `~/stack/skills/` without a `SKILL.md` is a *group*. In `~/stack/skills/writing/proofread/SKILL.md`, `writing` is a group with the skill `proofread` in it; its links stay flat in `~/.claude/skills/`. Naming `"@writing"` in a project's `skills_keep` includes the whole folder and later additions. On the command line, a group is written `set:writing`. List common skills for filtered projects under `skill_keep.common_skills` in `~/stack/config/plasma.json`; see [Stack settings](/docs/stack-settings/).

Other files appear in `~/stack/config/` as you use those features. Either you create them yourself, or a command creates them and you can edit them:

- `profile-defs/NAME.json`: one file per [profile](/docs/profiles/).
- `toolchain.json`: your *pin list*, the exact versions of plugins, tools, and online skills; see [Pin a tool](#pin-a-tool).
- `guard/NAME.json`: extra rules for [the guard](/docs/the-guard/#extra-rules-for-one-project) in one project.
- `memory-known-empty.json`: projects intentionally left without [memory](/docs/keep-memory-between-chats/#check-memory-and-turn-it-off).
- `publish-deny.txt`: words that must not appear in a [problem report](/docs/when-something-breaks/#report-a-problem).

Two files are records managed only by Plasma: `imports.json` tracks where [imported skills](/docs/add-someone-elses-skill/#import-a-group-from-another-stack) came from, and `plasma.lock.json` records the versions that ran on your computer. Commit them with the rest.

Inside `~/.plasma`, you edit only `~/.plasma/credentials/secrets.json`, which starts as `{}` and holds real keys and tokens; Plasma commands manage the rest.

Files outside both folders, such as `~/.claude.json` and `.claude/settings.local.json`, are *generated files* Plasma writes from your stack. Edit `~/stack` yourself; managed projects block agents from writing there, so open a session in `~/.plasma/engine` to let an agent edit it.

## The project called `plasma`

`plasma list` shows a project you never registered: `plasma`. It points to Plasma's own folder, `~/.plasma/engine`, which `plasma init` registers in `config/projects/plasma.claude.json`. Health checks include it too, so `plasma doctor` prints lines such as `guard plasma`.

Keep it, because it is the only project where agents are allowed to edit your stack. Start Claude Code in `~/.plasma/engine` when you want help with a project file or a skill. Even there, the agent must use its file tools; shell commands that write to `~/stack` or `~/.plasma` are still refused.

Starting a session in that folder also writes the files that apply to every project, such as `~/.claude/settings.json`. A session in any other project writes only that project's files and leaves the others untouched. One exception applies across all projects: any session start removes tool servers that were added globally for all projects; see [Connect a tool server](/docs/connect-a-tool-server/#servers-you-added-with-claude-mcp-add).

## Instructions for the agents of every project

Without knowing about Plasma, an agent may edit a generated file only to lose that change on the next sync. `config/AGENT-SYSTEM.md` prevents that by telling agents which files are generated, what to edit instead, and which command to run afterward. `plasma init` creates this file, and you can edit it.

Whether a project's agent sees it depends on `writes_tracked_files` in the project file:

| `writes_tracked_files` | What a sync does |
|---|---|
| `false` (the default from `plasma project add`) | Leaves `AGENTS.md` and `.gitignore` untouched. Copies the file to `.claude/AGENT-SYSTEM.md` only if the repository already ignores that path. |
| `true` | Copies the file to `.claude/AGENT-SYSTEM.md`, adds it to `.gitignore`, and inserts a marked block in `AGENTS.md` pointing the agent to that copy. Creates `AGENTS.md` if it does not exist. |

With the default setup, the agent in `shop` does not receive these instructions. That is fine while you manage the setup yourself. If you want agents to see them, you have two options:

- Set `"writes_tracked_files": true` in the project file, run `plasma sync shop --apply`, and commit `AGENTS.md` and `.gitignore`.
- Keep `false`, add `.claude/AGENT-SYSTEM.md` to `.gitignore` yourself, sync, and reference the file in your own `AGENTS.md`.

Plasma replaces only the content between its two markers in `AGENTS.md`, leaving your own text around them intact. That same block also carries instructions from [Plasma plugins](/docs/plugins/) and lists the project's [profiles](/docs/profiles/), so those reach an agent only when `writes_tracked_files` is `true` as well.

After editing `config/AGENT-SYSTEM.md`, run `plasma sync --all --apply`.

## Pin a tool

A script or skill may need a tool such as `jq` at the same version on every computer. Add it to your pin list, and Plasma installs that exact version:

`~/stack/config/toolchain.json`

```json
{
  "tools": [
    {
      "name": "jq",
      "version": "1.8.0",
      "why": "the release script of shop reads JSON with it"
    }
  ],
  "pip": []
}
```

If the file already exists, for example because you added a plugin, add only the entry to `tools`. Otherwise, create the file. `why` is a required note for yourself.

Install what is missing:

```sh
plasma toolchain --fix
```

```text
[...]
PASS  jq                     1.8.0 (installed by --fix)
PASS  file:mise              ~/.config/mise/conf.d/plasma.toml current (written by --fix)
[...]
SUMMARY: 3 passed, 0 warnings, 0 failures
```

`PASS  jq` confirms the version. Plasma installs it through `mise` and writes the tool list to `~/.config/mise/conf.d/plasma.toml`; do not edit that file. Running [`plasma update`](/docs/update/) updates the pinned version.

For Python packages, OS-specific tools, and all other keys, see [Stack settings](/docs/stack-settings/#the-pin-list-toolchainjson).

### Use pinned tools in your own terminal

Plasma does not modify your shell config for this, so your own terminal may not find `jq` yet. On Linux and macOS, append the matching line to your shell's startup file and open a new terminal:

| Shell | File | Line |
|---|---|---|
| bash on Linux | `~/.bashrc` | `eval "$(~/.local/bin/mise activate bash)"` |
| bash on macOS | `~/.bash_profile` | `eval "$(~/.local/bin/mise activate bash)"` |
| zsh | `~/.zshrc` | `eval "$(~/.local/bin/mise activate zsh)"` |

If you already had `mise` installed before Plasma, use `mise` instead of `~/.local/bin/mise`. On Windows, add `%LOCALAPPDATA%\mise\shims` to your `PATH`.

Understand what this line does before adding it: `mise` will then select tool versions per folder. In a project that requests a Python older than 3.11.4, Claude Code will start Plasma's hooks with that older Python, causing them to fail, and the guard can then refuse every command. Leave this line out if you use Claude Code in such a project.

## What goes in git

Because secrets sit in `~/.plasma/credentials/secrets.json` and stack files use `~/...` paths, you can track `~/stack` in a private git repository. On a computer without a `~/stack`, `plasma init --yes --from REPO` clones it there, and you enter your secrets by hand.

| Folder or file | Safe in git? | Why |
|---|---|---|
| `~/stack/config/`, `~/stack/skills/` | Yes | Secret names only; keep the repo private |
| Secret files in `~/stack` | No | Ignored by `.gitignore` |
| `~/.plasma/` | Never | Machine secrets, downloads, and state |

Plasma makes no backups of `~/stack` or `secrets.json`, so keep your stack in git and your secret values in a password manager.

Plasma looks only at `~/stack` and `~/.plasma`; to keep your stack in another folder, move it, link `~/stack` to the new folder, and run `plasma sync --all --apply`.

## Next steps

Continue to [Projects and sync](/docs/projects-and-sync/) to see how one project file becomes Claude Code's setup, or read [Move to another computer](/docs/move-to-another-computer/) to share your stack across machines.
