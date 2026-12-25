---
title: Apex
description: Use Apex with Plasma to turn multi-step coding tasks into planned and reviewed pull requests.
---

Plasma decides what an agent has in a project: skills, servers, rules, and the guard. *Apex* decides how a piece of work moves forward, setting which step comes next and what must be checked before it. You talk through the work; agents check the idea, plan it, build it, and review it, ending in a pull request.

Apex is a separate program with its own docs at [What Apex is](https://apex.danitrrga.com/docs/what-apex-is/). To Plasma, it is one plugin among others, and neither needs the other.

## Do you want it?

Use Apex for multi-step work where a wrong direction costs hours, or when several tasks run at once. Skip it for questions and small changes. With Apex on, you can still ask your agent directly because Apex starts nothing by itself.

Apex also needs the Orca app to build and `gh` for pull requests; see [Install Apex](https://apex.danitrrga.com/docs/install/).

## Turn it on for `shop`

1. Add the plugin once per computer; no project changes yet:

   ```sh
   plasma plugin add danitrrga/apex
   ```

2. Add `plugins` and `checks` to your project file. `checks` lists the commands that must succeed before work counts as good:

   `~/stack/config/projects/shop.claude.json`

   ```json
     "plugins": [
       "apex"
     ],
     "checks": [
       "npm test"
     ]
   ```

3. Write the settings to `shop`:

   ```sh
   plasma sync shop --apply
   ```

4. Start a new session in `~/code/shop`. Send this message to the agent:

   ```text
   /apex:discuss customers can save an address
   ```

Apex reads your code and asks questions without writing code until you say so. Follow the rest in [Your first piece of work](https://apex.danitrrga.com/docs/your-first-piece-of-work/).

## Register a project together with Apex

If Plasma does not manage the project yet, register it together with Apex instead. Preview the plan first; this command writes nothing:

```sh
plasma project add ~/code/shop --plugin apex
```

To leave the repository's GitHub settings untouched, add `--no-guard` to both this command and the next one.

**If `gh` is logged in as an admin of the repository and the folder has a GitHub `origin` remote, `--apply` changes that repository's settings on GitHub at once and opens a pull request.**

```sh
plasma project add ~/code/shop --plugin apex --apply
```

Along with the standard project files, this creates `.apex/` with a `README.md`; commit it. Then add `checks` as in step 2 and run `plasma sync shop --apply`.

### What the handover is for

The output ends with a long block of text starting like this:

```text
== handover: paste this into claude, started in ~/code/shop ==

# Finish setting up shop for the agent framework
[...]
```

Two Apex settings require knowledge of the project, so Plasma cannot fill them in. The handover lets your agent figure them out:

- `protected_paths`: files where a mistake is most costly, such as lock files, database changes, or deploy files. These receive the strictest review. For the GitHub check, a pattern takes effect only once a matching file exists in the repository; see [Protect a repository](/docs/protect-a-repository/#mark-your-own-paths-as-risky).
- `checks_quick`: fast commands that check the project in seconds, such as a type check.

Copy everything below that first line up to the line `open a session in the folder`, and paste it into a new session in `~/code/shop`. The agent inspects the project, may ask you a few questions, tests what it proposes, and returns both settings as a single JSON block. It does not write them itself.

Review the values, copy them into `~/stack/config/projects/shop.claude.json`, and run `plasma sync shop --apply`. In a team project, put them in `.claude/plasma-project.json` so everyone gets them.

You can also do this later. Apex works without those two settings, and `plasma doctor shop` reminds you on the `framework fields` line.

## What Plasma does for it

- Keeps the same version on each computer until you [update](/docs/update/).
- Turns Apex on only in projects that list it.
- Writes `.claude/apex.json` from your project file; edit settings there, never in `.claude/apex.json` ([Project settings](/docs/project-settings/)).
- Keeps generated files out of git, so you commit only the documents in `.apex/`.
- Checks it in `plasma doctor shop` ([Health checks](/docs/health-checks/)).
- Supports GitHub protection so a pull request merges only after its review ([Protect a repository](/docs/protect-a-repository/)).

## Turn it off

Remove `"apex"` from `plugins` in your project file. Run `plasma sync shop --apply`; your `.apex/` folder stays.

## If something goes wrong

### `/apex:discuss` is not known

Start a new session first. If it is still unknown, run `plasma doctor shop`: the `plugins` row shows whether `shop` lists Apex and whether Apex is installed on this computer. Install Apex with `plasma plugin add danitrrga/apex`.
