---
title: Add a skill
description: Write a skill in your Plasma stack, link it to Claude Code, and choose which projects receive it.
---

A *skill* is a folder with a `SKILL.md` file of instructions your coding agent loads when a task fits. Plasma ships no skills; putting yours in your *stack* at `~/stack/skills/` shares them across your projects.

Make a folder named after the skill in `~/stack/skills/`.

Write `SKILL.md` inside it:

`~/stack/skills/release-notes/SKILL.md`

```markdown
---
name: release-notes
description: Write the release notes of a version from its commits. Use when asked for release notes or a changelog entry.
---
Read the commits since the last tag. Group them as Added, Changed and Fixed.
Write one short line per change, in words a customer understands.
```

Create the *link* in `~/.claude/skills/` pointing to your folder so Claude Code can find it:

```sh
plasma skills --apply
```

```text
[...]
== plasma: skill links ==
relink_skills: 1 skills | 1 linked, 0 pruned
```

`1 linked, 0 pruned` confirms the new link:

- `~/.claude/skills/release-notes` -> `~/stack/skills/release-notes`

Starting a session does not create this link, so run `plasma skills --apply` after adding a skill. For the next skill you add, `plasma skills` without `--apply` shows what would be linked before writing anything. On Windows, links require Developer Mode.

New sessions see the skill right away: type `/skills` to list skills or `/release-notes` to run it. Running sessions watch `~/.claude/skills/`, and `/reload-skills` refreshes them.

## Other places and ways to write a skill

For a single-project skill, put it in `<project>/.claude/skills/<name>/SKILL.md`. Claude Code reads it directly and Plasma does not manage it. If it shares a name with a stack skill, `plasma doctor` warns you and Claude Code runs the stack one.

To let Claude Code write in `~/stack/skills/`, open a session in `~/.plasma/engine`. Other projects block writes to `~/stack`, though the agent can still run `plasma skills --apply` and `plasma config`.

To copy, import, or pin someone else's skill, see [Add someone else's skill](/docs/add-someone-elses-skill/).

## Keep a skill to some projects

Every linked skill reaches all projects by default. Claude Code lists every active skill name in every session and shares roughly 1% of the context window for descriptions, reading the body only when the skill runs. Past that limit, descriptions drop and skills trigger less reliably.

Without a `skills_keep` list in its *project file*, a project gets every linked skill. With `skills_keep`, it keeps only those names plus any common skills, and skills added later are switched off at the next sync or session start until you add them.

Suppose `blog` is a registered project that never ships releases, and `proofread` and `headline` are also linked. Add `skills_keep` to `blog`:

`~/stack/config/projects/blog.claude.json`

```json
  "skills_keep": [
    "proofread",
    "headline"
  ]
```

Apply the filter:

```sh
plasma sync blog --apply
```

```text
[...]
   overrides -> ~/code/blog/.claude/settings.local.json (plugins unchanged, skills off 1, kept-global 2, perms allow 0, command guard on)
[...]
```

`skills off 1, kept-global 2` shows one hidden and two kept. Plasma wrote this override:

`~/code/blog/.claude/settings.local.json`

```json
  "skillOverrides": {
    "release-notes": "off"
  }
```

`"off"` hides `release-notes` from the agent and `/` menu in `blog`, while `shop` and `api` keep it.

Once `skills_keep` exists, toggle skills from the terminal:

```sh
plasma config blog --on skill:release-notes --apply
```

```text
plasma config blog: 1 change(s)
  on  skill:release-notes          skills_keep in config/projects/blog.claude.json
command: plasma config blog --on skill:release-notes
undo:    plasma config blog --off skill:release-notes
written: ~/stack/config/projects/blog.claude.json
synced: agent config
```

`written:` and `synced:` confirm both the project file and `~/code/blog/.claude/settings.local.json` updated. Use `plasma config blog --names` for valid names.

On Linux and macOS, `plasma config blog` without flags opens a list in the terminal. Use the arrow keys to move, space to toggle an entry, Enter to confirm, and Esc to exit without making changes. On Windows this list is not available, so use `--on` and `--off` there.

A folder of skills is a *group*. Run `plasma config blog --on set:writing --apply` to keep the entire `writing` group; `set:` refers to a group on the command line. It writes `"@writing"` into `skills_keep`, or you can add that entry to the file yourself and sync. `--off set:writing` removes the group again. Both work for a [profile](/docs/make-a-profile/#change-or-remove-a-profile) as well. A project that keeps every skill already includes the group, so the command prints `already kept` and writes nothing.

You cannot turn off a single skill from a group. With `"@writing"` in `skills_keep`, `plasma config blog --off skill:proofread --apply` refuses the change and prints the two commands that work. The first removes the whole group. The second also names the other skills in the group so they stay on:

```sh
plasma config blog --off set:writing --on skill:headline --apply
```

Check the result with `plasma list blog`. Skills you add to the group later no longer reach `blog` on their own.

Check a project's Plasma skills:

```sh
plasma list blog
```

```text
blog  ~/code/blog
  servers    none
  skills     proofread (project), headline (project), release-notes (project)
[...]
```

`skills` lists each active Plasma skill and its source. It leaves out skills in the project's own `.claude/skills/` folder. Without a project name, `plasma list` prints `* (every global skill)` or a count.

Per-project hiding works fully in Claude Code; Codex and Antigravity cannot hide individual skills. If a team shares `skills_keep` in the repository, `plasma config` will not edit it; see [Coding agents](/docs/coding-agents/) and [Project settings](/docs/project-settings/).

To organize skills into groups or set common skills for filtered projects, see [Your stack](/docs/your-stack/).

## Change or remove a skill

Edit `SKILL.md` in `~/stack/skills/` to change a skill. Because `~/.claude/skills/` links straight to your folder, projects see the edit with no command.

To remove a skill, take it out of project lists first so you avoid warnings and keep the undo command working:

```sh
plasma config blog --off skill:headline --apply
```

Then delete `~/stack/skills/headline/` and run `plasma skills --apply`. Look for `pruned` on the `relink_skills` line.

## If something goes wrong

### Turning off one skill fails

```text
plasma config: project 'blog' keeps every global skill (it has no skills_keep list), so one cannot be switched off alone
```

`blog` has no `skills_keep` list yet, so there is no list to remove from. Add `"skills_keep"` in `~/stack/config/projects/blog.claude.json` listing the skills to keep (an empty list switches every skill off), then run `plasma sync blog --apply`.

### A new skill does not appear anywhere

```text
FAIL  skills                 1 skill(s) not linked, so no session has them: invoice -- run plasma skills --apply [...]
```

`plasma doctor` reports this when the folder exists in `~/stack/skills/` but has not been linked yet. Run `plasma skills --apply`.

### The agent never uses a linked skill

Check `plasma list <project>` first, and enable a missing skill with `plasma config <project> --on skill:<name> --apply`. If the project already keeps it, make sure `---` is on line 1 of `SKILL.md` and `description` states when to use it. Without `---` on line 1, Claude Code ignores the header and uses the first line instead.

### A typo in `skills_keep` hides a skill

```text
! skills_keep names no skill or group of this machine: 'relase-notes' (did you mean 'release-notes'?)
```

`plasma sync blog --apply` reports the typo with exit 1 and suggests the right name, and `plasma doctor` without a project name also warns on it. Fix the name in `~/stack/config/projects/blog.claude.json` and run `plasma sync blog --apply` again.

### A real folder blocks a link in `~/.claude/skills`

```text
relink_skills: 4 skills | 0 linked, 0 pruned | BLOCKED(real dir in mirror): ~/.claude/skills/changelog
```

A regular folder already sits at `~/.claude/skills/changelog` with the same name as `~/stack/skills/changelog/`, so Plasma will not overwrite it. Keep the version you want in `~/stack/skills/changelog/`, move `~/.claude/skills/changelog` outside `~/.claude/skills/`, and run `plasma skills --apply`.
