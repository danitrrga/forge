# Musk's five-step "algorithm": the primary words, the differences between versions, the critiques, the software uses

Researched 2026-11-01. Research only, no workflow design.

## How to read this

- **Isaacson text.** The book text was not read from the book itself. The passage below is copied from a reader's book-notes page that reproduces the book's passages
  (`fluidself.org/books/biographies/elon-musk`, scraped 2026-11-01). Four other sites quote the same numbered list
  word for word (Startup Archive, 2026-03-03; Corporate Rebels, 2023-11-12 with edits; DHH, 2023-09-25; Geek Way). Confidence is high that the wording is the published wording. It is not verified against print.
- **Musk's spoken words.** They come from YouTube auto-captions (`yt-dlp --write-auto-sub`, video `t705r8ICkRw`), so they contain speech-recognition errors. A word I corrected is in square brackets and labelled "reading". Timestamps are caption cue start times, accurate to a couple of seconds. The full cleaned captions are in `/tmp/musk-research/part1.txt` (temporary, not in the repo).
- **Not checked.** Part 2 of the tour hit HTTP 429 and was not retried. Part 3 was never fetched. The algorithm is spoken in Part 1; I did not check whether Parts 2 and 3 repeat or add to it.

---

## 1. The primary wording

### 1a. Isaacson, *Elon Musk* (Simon & Schuster, published 2023-09-12)

Location: chapter 46, "Fremont Factory Hell: Tesla, 2018". Pages 284 to 286 according to one secondary source (Nicolás Ibarra's essay, which cites those pages for the skip-level corollary). The page range is unverified against the print book. The automation lesson that feeds the algorithm sits one chapter earlier (ch. 45, "Descent into the Dark: 2017", per Sameer Bajaj's chapter notes).

Lead-in, as published:

> The algorithm At any given production meeting, whether at Tesla or SpaceX, there is a nontrivial chance that Musk will intone, like a mantra, what he calls "the algorithm." It was shaped by the lessons he learned during the production hell surges at the Nevada and Fremont factories. His executives sometimes move their lips and mouth the words, like they would chant the liturgy along with their priest. "I became a broken record on the algorithm," Musk says. "But I think it's helpful to say it to an annoying degree." It had five commandments:

The five steps, as published:

> 1. Question every requirement. Each should come with the name of the person who made it. You should never accept that a requirement came from a department, such as from "the legal department" or "the safety department." You need to know the name of the real person who made that requirement. Then you should question it, no matter how smart that person is. Requirements from smart people are the most dangerous, because people are less likely to question them. Always do so, even if the requirement came from me. Then make the requirements less dumb.
> 2. Delete any part or process you can. You may have to add them back later. In fact, if you do not end up adding back at least 10% of them, then you didn't delete enough.
> 3. Simplify and optimize. This should come after step two. A common mistake is to simplify and optimize a part or a process that should not exist.
> 4. Accelerate cycle time. Every process can be speeded up. But only do this after you have followed the first three steps. In the Tesla factory, I mistakenly spent a lot of time accelerating processes that I later realized should have been deleted.
> 5. Automate. That comes last. The big mistake in Nevada and at Fremont was that I began by trying to automate every step. We should have waited until all the requirements had been questioned, parts and processes deleted, and the bugs were shaken out.

Corollaries, as published:

> The algorithm was sometimes accompanied by a few corollaries, among them: All technical managers must have hands-on experience. For example, managers of software teams must spend at least 20% of their time coding. Solar roof managers must spend time on the roofs doing installations. Otherwise, they are like a cavalry leader who can't ride a horse or a general who can't use a sword. Comradery is dangerous. It makes it hard for people to challenge each other's work. There is a tendency to not want to throw a colleague under the bus. That needs to be avoided. It's OK to be wrong. Just don't be confident and wrong. Never ask your troops to do something you're not willing to do. Whenever there are problems to solve, don't just meet with your managers. Do a skip level, where you meet with the level right below your managers. When hiring, look for people with the right attitude. Skills can be taught. Attitude changes require a brain transplant. A maniacal sense of urgency is our operating principle. The only rules are the ones dictated by the laws of physics. Everything else is a recommendation.

("Comradery" is the published spelling.)

The lesson paragraph in the preceding chapter, the origin of step 5 (Nevada battery-pack factory):

> The experience became a lesson that would become part of Musk's production algorithm. Always wait until the end of designing a process—after you have questioned all the requirements and deleted unnecessary parts—before you introduce automation.

The responsibility rule elsewhere in the Tesla chapters, a further form of the name rule outside the list:

> Musk has a rule about responsibility: every part, every process, and every specification needs to have a name attached. He can be quick to personalize blame when something goes wrong.

Provenance caveat: the book does not say whether the numbered text is Musk's verbatim dictation or Isaacson's composition. Steps 4 and 5 are in Musk's first person ("I mistakenly...", "I began by..."), and the passage was written after Isaacson had followed Musk for about two years, so the book wording post-dates the 2021 tour.

### 1b. Musk on camera: Everyday Astronaut, "Starbase Tour with Elon Musk [PART 1 // Summer 2021]"

- Video: https://www.youtube.com/watch?v=t705r8ICkRw, uploaded 2021-08-03 (yt-dlp `upload_date`). Wikiquote dates the filming 2021-07-30; I did not verify that.
- Host: Tim Dodd. The passage is in the "High Bay" section, roughly 6:18 to 28:23 per the transcript site rosetta.to's chapter list.
- Startup Archive's clip of the same passage (2024-12-27, https://www.youtube.com/watch?v=tdf3luOCNks) points to this video as the "full video". It is the same footage, not a second source.
- Deep link: https://www.youtube.com/watch?v=t705r8ICkRw&t=813s

Each quote is verbatim auto-caption, line breaks joined. The ASR garbles are shown as heard, with a bracketed reading where I am confident.

**Introduction, 13:24 to 13:36**
> yeah so the the the what i'm trying to have a solo just uh implement rigorously is uh the sort of five-step process

(reading: "what I'm trying to have **everyone at SpaceX** implement rigorously", not certain; "solo" is an ASR error.)

**Step 1, requirements, 13:36 to 13:56**
> uh first make your requirements less done your requirements are definitely done uh does not matter who gave them to you it's particularly dangerous if a smart person gave you the requirements because you might not question them enough yeah you might take it as like gospel like i have to do this thing everyone's wrong no matter who you are everyone's wrong some of the time um so make your requirements less dumb

(reading: "done" = "dumb" both times. The phrase "make your requirements less dumb" is captioned correctly at 13:53 and 17:05. Startup Archive's cleaned transcript, 2026-03-03, reads: "First, make your requirements less dumb. Your requirements are definitely dumb… It's particularly dangerous if a smart person gave you the requirements because you might not question them enough.")

**The name-not-a-department rule, 16:00 to 16:38** (spoken after step 2, as an add-on to step 1)
> oh and also if uh whatever if you whatever requirement or constraint you have it must come with a name not a department because you can't ask their apartment you have to ask a person and that person who's putting forward the requirement or constraint must agree that they must take responsibility for that requirement otherwise you can have a requirement that basically an intern two years ago randomly came up with off the cuff and they're not even at the company anymore right … and it came from the let's say aeroloads department they're like uh actually there's no one in the air flows department actually it currently agrees with that this is now this is by the way happened several times

**Step 2, delete, 13:56 to 14:46**
> uh then uh try very hard to delete the part or process this is actually very important if you're not uh occasionally adding things back in you're not just leading enough right the bias tends to be very strongly towards let's add this part or process step in case we need it but you can you can basically make in case arguments for so many things … you've got to delete the power process step super important um and you can't like hedge your vets

(reading: "not just leading enough" = "not deleting enough"; "power process step" = "part or process step"; "hedge your vets" = "hedge your bets". Context he gives: a fully reusable rocket "has to run at tight margins because if you don't run tight margins you're going to get nothing to orbit".)

**The 10% rule, 17:03 to 17:16** (the recap)
> anyway so step one uh make your requirements less dumb step two delete the part or process step if you're not adding if you're not deleting a plot or processed step at least ten percent of the time it basically if you're not adding things back in ten per time you're clearly not deleting enough

(reading: "if you're not adding things back in 10% of the time, you're clearly not deleting enough". The ASR is garbled at "ten per time". The ModelThinkers page quotes it as "If you're not adding things back in at least 10% of the time, you're clearly not deleting enough." I could not hear the audio, so the exact words stay uncertain. The denominator, "10% of the time", differs from Isaacson's "10% of them"; see section 2.)

**Step 3, simplify or optimize, 17:16 to 18:02**
> and and then uh only the third step is simplify or optimize the third step not the first step um the reason is the third step is because it's very common possibly the most common error of a smart engineer is to optimize the thing that should not exist right … everyone's been trained in in uh high school and college to that you've got to answer the question convergent logic yeah so you can tell the professor your question is done but you'll get a bad grade you have to answer the question yeah uh so everyone's basically without knowing it they got like mental straight jacket on that is uh they'll work on optimizing the thing that should simply not exist

Startup Archive's cleaned transcript of the same sentence: "It's possibly the most common error of a smart engineer to optimize a thing that should not exist."

The example he gives (Falcon 1, 18:03 to 20:34): an upper stage on nitrogen tetroxide / monomethylhydrazine, "even if edison and nick and tesla had a baby and that baby was smarter than both of them combined and said your job is to optimize an [NTO/MMH] upper stage you're screwed". Conclusion: "don't uh you know don't optimize the thing that shouldn't exist".

**Step 4, accelerate cycle time, 21:23 to 21:53**
> and then finally you get to step four which is accelerate cycle time you're moving too slowly go faster but don't go faster until you have worked on the other three things first um you know … your grave don't dig it faster stop digging your grave

(The cue before "your grave" is missing from the captions; the sentence evidently begins "if you're digging your grave". The leading words are not in the captions.)

**Step 5, automate, 21:57 to 22:02**
> and then the final step is automate

**The ordering mistake, 22:02 to 24:40** (Model 3 battery pack)
> and uh now i have personally uh made the mistake of going backwards on all five steps multiple times so i have to repeat this yes multiple times on model three um where literally i automated accelerated simplified and then deleted

> one example i've talked about before is like the with these like fiberglass mats on top of the model 3 battery pack they were in between the full pan and the battery … and it was one point choking the battery pack production line and i was like basically living on the battery pack production line like trying to fix the line

> so the first mistake was uh we should not have i i like try to fix the automation like make the robot better uh make it make it like robot move faster a shorter path uh increase the torque uh delete the reverse 720 degrees on the the bolt … and instead of spackling glue on the entire battery pack just put little dabs of glue … so anyway so automating was a mistake then accelerating was a mistake then optimizing was a mistake and finally i said what the hell are these mats for

> they said oh these mats … they're for noise and vibration … then i asked an nba short and noise vibration harshness uh team what's it for they said fire safety so literally it was like being in a gilbert cartoon

(reading: "full pan" = "floor pan"; "nba short" = "NVH"; "gilbert" = "Dilbert".) Resolution at 24:22 to 24:44:
> let's try a car with the fiberglass mats and without and they put a microphone in both and if you can tell the difference you cannot … so we just deleted them and just bypassed this two million dollar robot robot cell it was just a complete pile of nonsense

Order in the Model 3 story as he tells it: automated, then accelerated, then optimized, then, at last, questioned the requirement and deleted.

**Corollaries in the same video**
- Everyone chief engineer, 38:21 to 38:40: "it's another important principle which is that um you really want uh everyone to be chief engineer so everyone as chief engineer means that people need to understand the the system at a high level to know uh what they uh when they are making a a bad optimization". He then says they have "put immense effort into reducing the engine mass but … hardly any effort into reducing … propellant residuals".
- In-process testing, 24:49 to 26:10: "another mistake that tends to happen in production is too much in-process testing … they will forget to take out the unprocessed testing steps" (so the in-process tester "will often choke the cycle time"). This is delete-step logic applied to checks.
- Reversibility, 15:20: about a deleted engine-authority feature, "in any case it's a thing we could add later right".
- The step names recur as a checklist: at 40:29 he calls the booster thruster deletion "a good example of running that algorithm i just mentioned … question the requirements, make requirements less dumb, delete the part", and at 45:04 "definitely question the requirements delete the part".

### 1c. Other statements by Musk himself

| Statement (verbatim) | Source, date |
|---|---|
| "I have this mantra. It's called, 'If a schedule is long, it's wrong. If it's tight, it's right.' … Over and over, the tendency is to complicate things. And I have another thing which is, the best part is no part. The best process is no process. It weighs nothing, costs nothing, can't go wrong. So, as obvious as that sounds, the best part is no part. The thing I'm most impressed with, when I have the design meetings at SpaceX, is 'What did you undesign?' Undesigning is the best thing. Just delete it. That's the best thing." | Starship Update Q&A, Boca Chica, 2019-09-28. Wikiquote transcription (video `sOpMrVnjYeY`, t=2303); Spaceflight Now, 2019-09-29, quotes the same lines with small edits |
| "Yes, excessive automation at Tesla was a mistake. To be precise, my mistake. Humans are underrated." | Musk on X, 2018-04-13, 7:54 PM, https://x.com/elonmusk/status/984882630947753984; CNBC and TechCrunch same day, replying to a CBS story on Model 3 production |
| "All designs are wrong, it's just a matter of how wrong." | Starbase tour, 2021 (Wikiquote; not located in the captions by me) |

I did not find Musk posting the five steps as a numbered list on X. Several aggregator posts present the list as a Musk post, but they quote Isaacson.

---

## 2. Where the versions differ

Spoken (S, 2021 captions) against book (B, 2023).

1. **Step 1, wording.** S: "make your requirements less dumb" is the first step; "does not matter who gave them to you"; "it's particularly dangerous if a smart person gave you the requirements because you might not question them enough"; "everyone's wrong some of the time". B: "Requirements from smart people are the most dangerous, because people are less likely to question them. Always do so, even if the requirement came from me." Only B has the "even if from me" clause. Only S has "everyone's wrong some of the time".
2. **Step 1, the name rule.** B puts it inside step 1 with the examples "the legal department" and "the safety department". S speaks it after step 2 as an aside, with the examples "aeroloads department / air flows department" and an invented-by-an-intern story, and adds that the named person "must agree that they must take responsibility".
3. **Step 2, the 10% rule.** S (as captioned): "if you're not adding things back in ten per[cent of the] time you're clearly not deleting enough". B: "if you do not end up adding back at least 10% of them, then you didn't delete enough". The two readings have different denominators: S reads as 10% of the time you are adding something back; B as 10% of the deleted things being added back. S also precedes the rule with "if you're not deleting a part or process step at least ten percent of the time", a third reading (frequency of deleting). The S audio is uncertain, so these may be one idea expressed loosely.
4. **Step 2, framing.** B: "You may have to add them back later." S: the bias is toward "in case" arguments, and "you can't like hedge your bets".
5. **Step 3.** S: "possibly the most common error of a smart engineer is to optimize the thing that should not exist" (captions) or "...to optimize a thing that should not exist" (Startup Archive's clean text). Wikiquote renders it "Possibly, the most common error of a smart engineer is to optimize something that should not exist." B: "A common mistake is to simplify and optimize a part or a process that should not exist." The "smart engineer" line is in S only. S uses "simplify or optimize", B "simplify and optimize".
6. **Step 4.** S: "you're moving too slowly go faster but don't go faster until you have worked on the other three things first" and the grave line. B: "Every process can be speeded up. But only do this after you have followed the first three steps." B's "In the Tesla factory, I mistakenly spent a lot of time accelerating processes that I later realized should have been deleted" has no spoken counterpart; S has the grave line instead.
7. **Step 5, where the mistake happened.** S: Model 3 battery pack line, fiberglass mats, a "two million dollar robot cell". B: "Nevada and at Fremont", automating "every step". Isaacson's earlier chapter adds the Nevada story in which robot arms were sawn out and thrown into the parking lot. Musk's 2018 tweet says "excessive automation at Tesla".
8. **Order of the mistake.** S: "automated accelerated simplified and then deleted". B (step 4 and step 5): accelerated before deleting, automated before questioning, no mention of simplifying.
9. **Second-hand copies drift.** Corporate Rebels (2023-11-12) presents edited versions as Musk quotes: step 5 becomes "[Automate] comes last. The big mistake in [my factories] was...", and in another heuristic block it prints "Attitude requires a brain transplant" where the book has "Attitude changes require a brain transplant". Use the Isaacson text above, not blog quotes.
10. **The book carries the name rule twice**: inside step 1, and as "every part, every process, and every specification needs to have a name attached" in the Tesla chapters.

---

## 3. Critiques and documented limits

Short result: I found no credible, dated critique aimed at the 10% add-back rule itself. What exists is below, ranked by credibility. Nothing here is a measured test of the rule.

1. **Musk's own scoping, in the primary source.** He states the conditions under which aggressive deletion pays: a rocket "trying to be the first fully reusable" must "run at tight margins"; a deleted item is "a thing we could add later" (15:20). So the rule presupposes that deletion is reversible and that the cost of a wrong deletion shows up. He also says "in case" arguments are available for "so many things", which is the bias the rule counters. (Same video, 2021-08-03.)
2. **Isaacson's book, same chapters.** It records the cost of the surrounding culture, not of the algorithm: Mueller on unrealistic schedules ("You've demoralized them. It's Elon's biggest weakness"), and former employees telling Isaacson that Musk "rarely knew as much as he claimed and that his interventions were usually unhelpful or outright problematic" (as published, with Bezos's view). The 10% rule is not discussed.
3. **Jon McNeill, former Tesla president, "as told to" Business Insider, 2026-03-24** (published the day his book *The Algorithm* appeared; he has a commercial interest): the algorithm "depends on commitment from the top. You need leadership that's thirsty for change"; for "a certain kind of person, this can bring an environment that's exhausting for sure"; recruits are told "this isn't a regular army. This is special forces"; it "isn't a tool to develop or discover your own leadership style"; he tried it at home and "it drove my family crazy". Limits of culture and fit, not of the rule.
4. **A US Navy-funded thesis, Naval Postgraduate School, report NPS-AM-24-091, December 2023** (https://www.dair.nps.edu/bitstream/123456789/5068/1/NPS-AM-24-091.pdf, pp. 55-56, the SpaceX discussion of May 12, 2023 with a SpaceX vice president, as relayed by the thesis author). Two qualifications to the algorithm in practice: (a) "when SpaceX does any launches that involve hardware or people, the company's risk tolerance is as close to zero as possible", so aggressive deletion belongs to development, not to flight acceptance; (b) on step 4, once a bottleneck is found, "repeat steps 1–3", and automation "should not be utilized if the output has reached high output production rates" unless precision is needed, e.g. welds or electronics placement. These are the thesis author's paraphrase of the executive, not the executive's own words.
5. **Reversals of deletions, documented but not tied to the algorithm by any source.** Tesla removed radar (May 2021) and then ultrasonic sensors (October 2022). NHTSA opened PE22002 on phantom braking on 2022-02-16. The BRAKE Report (trade press, 2026-07-01, drafted with AI assistance and edited, so weak) says NHTSA found complaint data "aligned with" the 2021 shift to vision-only and closed the probe after incidents fell from 45 in 2024 to three in 2026; Tesla's later high-resolution radar ("Phoenix") on the HW4 Model S/X is reported in a low-quality blog. No source in my set applies Musk's 10% rule to these decisions, and the NHTSA outcome is ambiguous. Included only as an open question: did the add-back signal arrive, and how late.
6. **Mindsera, a product-marketing page** (low credibility): "'delete aggressively and add back later' only works when mistakes are cheap and visible"; the rule "assumes you will notice when you delete the wrong thing". Reasoning only, no evidence.
7. **Hacker News threads** quoting "best part is no part" against Tesla sensor removals (2022-2025) are opinion, excluded as not credible.

---

## 4. Applications to software and to AI agent systems

None of these is a controlled result. Each is marked.

**Software practice**
- DHH, "The Musk Algorithm", HEY World, 2023-09-25. Praises the list, notes it "is not just a succinct distillation of a practical and powerful work method but one for a successful company culture too"; warns against imitating Musk wholesale. Does not apply it to software explicitly. Opinion.
- Marko Marinovic, "Applying Elon Musk's Algorithm to Software Engineering", LinkedIn (date not captured). Opinion essay. Not read in full.
- tmsvr.com, "Elon Musk's 'The Algorithm': 5 Steps to Better Code (With Java Examples)". Spring/Java examples, no outcomes. Not read in full.

**Agent and automation systems** (all 2026, all self-published, none with measured outcomes)
- Eric Forte, "Delete Before You Automate", 2026-06-26, with open-source Claude skill `johnericforte/claude-skill-five-step-algorithm` (created 2026-06-26, 0 stars). One client example: a GoHighLevel alert that fired twice; he removed one trigger plus a delay, a filter and a dedupe step, ending with "One source event, one alert, three fewer moving parts". No time, cost or error metrics. **Illustration, not evidence.**
- Matt Hopkins, "Musk's five-step algorithm and what AI changes about it", 2026-08-31. Argument that agents accept a bad process willingly, so they scale it. Cites a self-reported anecdote (Scott Purcell's "Otto OS" built with Claude Code in about a week, via TechRadar), a vendor claim of "ten times the output" and MIT NANDA's finding on enterprise pilots. **Opinion with one anecdote; the 10x is marketing.**
- GitHub: `jordanjoecooper/the-algorithm` (2026-04-09, 1 star, built on McNeill's book, works with ChatGPT/Claude/Gemini), `lancewillett/ai-plugins` (2026-06-13, 3 stars), `Soul-Brews-Studio/skills` (0 stars). Prompts and skills that run the order as a checklist. **No results published; stars show nobody has reported on them either way.**
- Hype to discount: the publisher blurb for McNeill's book, "revenue boomed from $2B to $20B in just 30 months", and the claim that SpaceX presented the algorithm in its IPO roadshow (one personal blog, 2026-07-17, not verified).

**One practitioner claim relevant to cadence.** McNeill, Business Insider 2026-03-24: at Tesla "we developed a five-step framework that established a systematic way to drive innovation with a weekly cadence", and "when we over-automated the Model 3 line, causing delays in production, that's when we decided automating has to be last". Self-report by an interested party. His publisher's copy says leaders use it "every week". Isaacson's text says Musk intones it "at any given production meeting".

**What I did not find:** a published before/after measurement of the algorithm on a software team or on an agent harness, or any test of the 10% rule (for example, what share of deleted items were actually added back).

---

## Source list

- Isaacson, *Elon Musk*, Simon & Schuster, 2023-09-12, ch. 45-46 (text via https://fluidself.org/books/biographies/elon-musk, scraped 2026-11-01; cross-checked against https://www.startuparchive.org/p/elon-musk-explains-his-5-step-algorithm-for-running-companies-1eae, 2026-03-03).
- Everyday Astronaut, "Starbase Tour with Elon Musk [PART 1 // Summer 2021]", https://www.youtube.com/watch?v=t705r8ICkRw, 2021-08-03 (captions in `/tmp/musk-research/part1.txt`).
- Startup Archive clip, https://www.youtube.com/watch?v=tdf3luOCNks, 2024-12-27.
- Spaceflight Now, "Elon Musk wants to move fast with SpaceX's Starship", 2019-09-29.
- Wikiquote, Elon Musk (Starship Update 2019 and Starbase tour 2021 entries).
- CNBC, "Elon Musk admits humans are sometimes superior to robots", 2018-04-13; Musk's X post 984882630947753984, 2018-04-13.
- Business Insider, McNeill as told to Lloyd Lee, 2026-03-24.
- Naval Postgraduate School, NPS-AM-24-091, December 2023.
- DHH, https://world.hey.com/dhh/the-musk-algorithm-977bf312, 2023-09-25.
- Corporate Rebels, 2023-11-12 (quoted only to show drift).
- Nicolás Ibarra, https://nicoibarra.com/essays/the-musk-method-one-bottleneck-a-week/ (page numbers only).
- Eric Forte, https://www.ericforte.com/blog/elon-musk-5-step-algorithm, 2026-06-26; Matt Hopkins, https://matthopkins.com/business/musks-algorithm-delete-before-you-automate/, 2026-08-31.
- GitHub repos named in section 4 (checked with `gh api`, 2026-11-01).
- The BRAKE Report, 2026-07-01; DVx Ventures, https://www.dvx.ventures/the-algorithm.
