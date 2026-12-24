---
title: Your stack
description: Where Plasma keeps your settings, skills, and secrets, which files you edit, and what belongs in git.
---

Copying skills, *tool servers* (also called MCP servers), and rules into each repository makes them drift, and keeping settings inside the program's folder risks losing them on updates.

Plasma splits your setup into two fixed folders in your home directory. Your *stack*, at `~/stack`, holds the settings and skills you write. Your *machine folder*, at `~/.plasma`, holds secrets, downloads, and state that belong to this computer alone. The program itself lives in `~/.plasma/engine` as a git clone, apart from your settings. Running `plasma init` creates both folders; the installer runs it for you.

`plasma update` brings a newer program and leaves the settings and skills you wrote as they are. It writes three things into your stack: the version numbers of the tools and plugins you pinned, the record of versions in `config/plasma.lock.json`, and the newer files of online skills. See [Update](/docs/update/).

## Which files you edit

Beside a `.gitignore`, everything in `~/stack` sits under `config/` or `skills/`:

- `config/plasma.json`: switches for the whole computer, such as integrations and `projects_dir`.
- `config/projects/NAME.claude.json`: one file per project, such as `shop.claude.json`.
- `config/mcp-registry.json`: your *server list*, the tool servers projects may pick from.
- `config/AGENT-SYSTEM.md`: what your agents should know about this setup; see [below](#instructions-for-the-agents-of-every-project).
- `config/gateway.json`: the rules of the consent window, a prompt for Linux that is off by default; see [Stack settings](/docs/stack-settings/#integrationsconsent).
- `skills/NAME/SKILL.md` or `skills/GROUP/NAME/SKILL.md`: your skills.

`plasma init` creates all of them except your own project files and skills.

A folder in `~/stack/skills/` without a `SKILL.md` is a *group*. In `~/stack/skills/writing/proofread/SKILL.md`, `writing` is a group with the skill `proofread` in it; its links stay flat in `~/.claude/skills/`. Naming `"@writing"` in a project's `skills_keep` includes the whole folder and later additions. On the command line a group is written `set:writing`. List common skills for filtered projects under `skill_keep.common_skills` in `~/stack/config/plasma.json`; see [Stack settings](/docs/stack-settings/).

Other files appear in `~/stack/config/` later, as you use those features. You write these yourself, or a command writes them and you may edit them:

- `profile-defs/NAME.json`: one file per [profile](/docs/profiles/).
- `toolchain.json`: your *pin list*, the exact versions of plugins, tools, and online skills; see [Pin a tool](#pin-a-tool).
- `guard/NAME.json`: extra rules of [the guard](/docs/the-guard/#extra-rules-for-one-project) for one project.
- `memory-known-empty.json`: projects that have no [memory](/docs/keep-memory-between-chats/#check-memory-and-turn-it-off) on purpose.
- `publish-deny.txt`: words that must not appear in a [problem report](/docs/when-something-breaks/#report-a-problem).

Two files are records that only Plasma writes: `imports.json` says where [imported skills](/docs/add-someone-elses-skill/#import-a-group-from-another-stack) came from, and `plasma.lock.json` notes the versions that ran on your computer. Commit them with the rest.

Inside `~/.plasma`, you edit only `~/.plasma/credentials/secrets.json`, which starts as `{}` and holds real keys and tokens; Plasma commands manage the rest.

Files outside both folders, such as `~/.claude.json` and `.claude/settings.local.json`, are *generated files* Plasma writes from your stack. Edit `~/stack` yourself; managed projects block agents from writing there, so open a session in `~/.plasma/engine` to let an agent edit it.

## The project called `plasma`

`plasma list` shows a project you never registered, `plasma`. It is the program's own folder, `~/.plasma/engine`, and `plasma init` registers it in `config/projects/plasma.claude.json`. Checks count it too, so `plasma doctor` prints lines such as `guard plasma`.

Keep it, because it is the one project whose agents may edit your stack. Start Claude Code in `~/.plasma/engine` when you want help with a project file or a skill. The agent has to use its file tools there; a shell command that writes into `~/stack` or `~/.plasma` is refused in this project as well.

When a session starts in that folder, it also writes the files that hold for every project, such as `~/.claude/settings.json`. A session in any other project writes the files of that project and leaves the other projects alone. One thing it does for all of them: it takes out tool servers that were added for every project; see [Connect a tool server](/docs/connect-a-tool-server/#servers-you-added-with-claude-mcp-add).

## Instructions for the agents of every project

An agent that does not know about Plasma edits a generated file, and its change is gone at the next sync. `config/AGENT-SYSTEM.md` prevents that. It tells agents which files are generated, what to edit instead, and which command to run afterwards. `plasma init` writes it, and you can change it.

Whether the agent of a project gets to read it depends on `writes_tracked_files` in the project file:

| `writes_tracked_files` | What a sync does |
|---|---|
| `false`, as `plasma project add` sets it | Leaves `AGENTS.md` and `.gitignore` alone. Copies the text to `.claude/AGENT-SYSTEM.md` only if the repository already ignores that path. |
| `true` | Copies the text to `.claude/AGENT-SYSTEM.md`, adds a line for it to `.gitignore`, and puts a marked block into `AGENTS.md` that sends the agent to the copy. A missing `AGENTS.md` is created. |

So with the usual setup, the agent in `shop` gets no such text. That is fine while you change the setup yourself. If agents should know it, you have two ways:

- Set `"writes_tracked_files": true` in the project file, run `plasma sync shop --apply`, and commit `AGENTS.md` and `.gitignore`.
- Keep `false`, add the line `.claude/AGENT-SYSTEM.md` to `.gitignore` yourself, sync, and mention the file in your own `AGENTS.md`.

Plasma replaces only what stands between its two markers in `AGENTS.md`; your own text around them stays. The same block also carries the instruction text of [Plasma plugins](/docs/plugins/) and tells agents about the [profiles](/docs/profiles/) of the project, so those texts reach an agent only with `true` as well.

After you edit `config/AGENT-SYSTEM.md`, run `plasma sync --all --apply`.

## Pin a tool

A script or a skill may need a program such as `jq`, in the same version on each of your computers. Write it into your pin list, and Plasma installs exactly that version:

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

If the file exists already, for example because you added a plugin, add only the entry to its `tools`. If it does not exist, create it. `why` is a note for you, and it is required.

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

`PASS  jq` confirms the version. The program that installs it is `mise`, and Plasma writes the list for it to `~/.config/mise/conf.d/plasma.toml`; do not edit that file. An update moves the version when you run [`plasma update`](/docs/update/).

Python packages, tools for one system only, and every other key are in [Stack settings](/docs/stack-settings/#the-pin-list-toolchainjson).

### Use pinned tools in your own terminal

Plasma does not change your shell for this, so your own terminal may not find `jq` yet. On Linux and macOS, add the line of your shell to the end of its startup file and open a new terminal:

| Shell | File | Line |
|---|---|---|
| bash on Linux | `~/.bashrc` | `eval "$(~/.local/bin/mise activate bash)"` |
| bash on macOS | `~/.bash_profile` | `eval "$(~/.local/bin/mise activate bash)"` |
| zsh | `~/.zshrc` | `eval "$(~/.local/bin/mise activate zsh)"` |

If you had `mise` before Plasma, write `mise` in place of `~/.local/bin/mise`. On Windows, add the folder `%LOCALAPPDATA%\mise\shims` to your `PATH`.

Know what the line does before you add it: `mise` then picks versions by folder. In a project that asks for a Python older than 3.11.4, Claude Code would start Plasma's hooks with that old Python. They fail there, and the guard can refuse every command. Leave the line out if you work with Claude Code in such a project.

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
