# The UI walk, one real run

On Windows, against the design base's gallery (pull request 520 at 0f43ce67): four screens (inbox card, board, list, activity list), one
`breaker`, one `critic`, one verifier, all Sonnet. In a throwaway clone; nothing installed on the machine.

**Verdict: it stays.** It found five real defects in the components that two code reviews, the builders' own browser checks and the lead's
look had all missed.

| | |
|---|---|
| Time | 13 minutes from the first command to the verdicts: 1 to get it to start, 6 walking (two at once), 5 verifying |
| Tokens | about 385,000: breaker 76,000, critic 135,000, verifier 174,000 |
| Findings | 18 raw: 5 real defects (one found by both walkers), 2 contradicted, 10 dropped as the gallery's sample data or not reproduced |

The five
1. medium: on the board and the list, the keyboard position and the open item look the same, so it is unclear what Enter opens
   (`board-card.tsx:34`; marshal has it too).
2. low: at phone width the list cuts job titles while the status keeps its full text (`list.tsx:135`).
3. low: at phone width "Dismiss" becomes the widest button of the inbox card, above "Merge" (`inbox-card.tsx:164`).
4. low: at phone width the inbox card's choices and buttons are set larger than its title and question (`inbox-card.tsx:112`).
5. low: the inbox card's error starts left of everything else and close under the buttons (`inbox-card.tsx:168`).

What blocked it
- No project declares `app_run`, so there is nothing to start. Each project with a UI has to say how its app starts and stops.
- It takes agent-browser 0.43.0 only and, on Windows, only an `.exe`; npm gives a `.cmd`. The missing row in the stack's tool list
  (DTC-409) fixes both without code: forge then installs the `.exe` through mise.

What it did well: the start took 25 seconds, `walk stop` closed every session and noticed that the app had stayed up (a fault of the trial's
own stop script), and the verifier threw out what was only sample data.

What to know
- 60 commands did not cover four screens for the breaker: it used the inbox card well and barely touched the two lists. Two screens per
  breaker is a better size.
- `find text "..." click` says "not visible" for buttons that are on screen; `snapshot -i` and a click on the reference works.
- Not tried: the fix and recheck rounds, a real app with a login and data, and the walk's own Orca worktree.
