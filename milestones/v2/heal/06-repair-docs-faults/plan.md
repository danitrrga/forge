# Heal: 06-repair-docs-faults

## Purpose
Writing the docs meant trying every sentence in an empty test home. That found faults which are still there: a severity shown too low at the stop, advice that does nothing, a sync that accepts a file the guard then cannot use, "already off" for a skill that is on. This heal repairs them in Plasma and in Apex. The owner asked on 2026-12-23 to go over the open issues and advance as much as possible, and to keep it simple: "don't over-engineer everything".

## Extent
- In, Apex: issues 70, 69 and 67 of its repository.
- In, Plasma: issues 582, 581, 583, 584 and 578, what fits of 577, and the repository's own checks.
- Out: phases 06, 21 and 22, the pages of the docs (each sentence that becomes wrong is listed for whoever keeps them), anything a person sees as design.
- If it grows past this, stop and say so.

## Work
One pull request per group of files, so that no file is changed in two of them.
1. **Apex** (70, 69, 67): the forecast at the stop, `heal new`, `docs commit` in a team, the texts of three settings and two skills.
2. **Plasma, doctor and sync** (581, 578, 584 point 2, 583 point 1, 577 points 1 and 4).
3. **Plasma, config** (584 point 1, 583 points 2 to 5).
4. **Plasma, project file, guard and checks** (582 and the rest). Critical, so it waits for its second reviewer and for the owner.

## Assumptions
- The smallest repair wins, also when it is only a clearer message. "Won't do" with a reason is an answer.
- `project.app_run.login` stays a declaration that `up` signs the session in, and the guide says so: running a second command would change what working projects do.
- A limit for a role that nothing reads is said in the guide, not enforced.
- A list to choose from on Windows is a feature: the message says that there is none yet.
- A test of behaviour is seen failing first. A changed sentence gets a test only where one already reads that sentence.

## Growth
What would grow the system beyond the problem (a new capability nobody needs for the fix, or something big) is not done here: it becomes a new phase, or a milestone if it is big enough, and this heal never takes more work for it.
