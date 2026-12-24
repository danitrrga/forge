# Heal: 04-cache-tax-asks

## Purpose
cache-tax should ask before every prompt of a person that pays to write a large context again, and it often stays silent. Owner: "improving the
logic and making sure that our cache tax works nicely okey? and it prompts me first before sending a prompt always. (i feel like it doesnt ask
always when the cache is decent, lets also fine tune it)."

## Extent
- In: the guard of the cache-tax repository (`hooks/register.ts`), its tests and its README.
- Out: how keepwarm warms, the look of the card, the prices, and in which projects plasma switches the plugin on.
- If it grows past this, stop and say so.

## What was measured
Transcripts from 8 to 23 December 2026: times, token counts and ids only.
- 57 prompts of a person came more than an hour after the last answer, on 50,000 tokens or more, and wrote the context again. At least 45 went
  out with no question; at most 12 can have had one (the wait between the prompt and its request was 1.5 s or longer).
- 55 of the 57 followed a restart of the chat's process: Orca ends the process of an idle chat and resumes it at the next prompt.
- 8 more rewrites came from a change of model within the hour; 7 had no question.
- No chat of a person had a five-minute cache.
- Limits: 20,000 tokens is 4.0 questions a day, 50,000 is 3.9, 100,000 is 2.7, with $4.40, $4.38 and $3.89 a day at stake at list price.

## Causes
1. After a restart the guard learns the age of the cache from `classic.SessionStart` alone. Where a built-in plugin passes that event by, the guard
   has no time, prints the price and sends.
2. A cache belongs to one model. The guard looks at the clock only, so a change of model counts as warm.
3. A slash command that runs a skill is never asked about.
4. The other way round: a `claude -p` prompt on a cold chat is dropped and lost, and agent mail that a host delivers as an `sdk` prompt would wait
   for an answer nobody gives. Fixing 1 alone would stop workers.

## Changes, one pull request in the cache-tax repository
1. Remember per chat, in the plugin's store, when each model last answered and how large the context was; read it after a restart.
2. Cold means: the model the prompt goes to has no answer in the last hour. When nothing says how old the cache is, ask.
3. Ask for a slash command that runs a skill or a prompt, as for text; built-in commands stay free.
4. A prompt nobody can answer for goes through with its price in the log: `claude -p`, Orca's agent mail, its restart notice, its dispatch text,
   its bracketed notes and its bot chats.

## Decisions
- The guard asks from 50,000 tokens on. Owner: "50,000 tokens, as today". Rejected: 20,000 and 100,000.

## Assumptions
- "Always" means each time a prompt would pay a large rewrite, not before every prompt on a warm cache (the coordinator's reading).
- A question that was dismissed lets the same prompt through when it is sent again: its text says so, and a host that can show no question would
  otherwise be locked out.
- The five-minute cache is left out: it did not happen once to a person.

## Growth
What would grow the system beyond the problem (a new capability nobody needs for the fix, or something big) is not done here: it becomes a new phase, or a milestone if it is big enough, and this heal never takes more work for it.
