# Issues are in GitHub, beside the code

An issue of forge or fwx is a GitHub issue of its own repository. What is about one machine, a person, a credential, another project or a security weakness that is not fixed yet goes to the owner's private stack repository; in doubt, there too, because a private issue can be written again in public and never the other way round. fwx holds no tracker client: whoever reads or writes an issue runs `gh issue`.

Only the session that leads the work files, never a worker: a worker reports what it saw outside its task, and the session files what it judges real and worth doing. It lists the open issues first, and `forge lint --issue FILE` reads the text, title included, before it is public. An issue has no label; one that waits for a phase says so in its title, `[v2/14]` or `[to place]`. The orchestrator manages the issues without asking, and an issue is never deleted.

Another project keeps its issues where its own instructions say. fwx gives it the findings in the part's report and contacts no tracker.

Why: two trackers were in use at once, and the second one needed a key, a server and a client that nobody outside could see. Its two advantages have a plain replacement: a private repository for private issues, and `gh search issues --owner OWNER --state open` for one view across repositories.

Rejected: a `fwx issue` command over `gh`; a switch that keeps both trackers; a hook on `gh issue create`, until a text leaks although this rule exists.

Replaces: [0013](0013-issues-are-tracked-in-linear.md) (phase v2/20).
