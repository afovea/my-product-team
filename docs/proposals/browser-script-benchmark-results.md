# Benchmark results: `browser-script`

**Run:** 30 November 2026. Claude Sonnet 5.5, medium effort. Method: [pilot plan](browser-script-pilot.md).

## Verdict

**Go, by the proposed rules.** The script paid for itself within five reruns, and all five were correct. The token saving is clear. The cost saving at five reruns is thin.

| | Total tokens | Estimated cost |
|---|---|---|
| Interactive run (median of 3) | 712,036 | $0.267 |
| Script rerun (median of 5) | 340,468 | $0.187 |
| **Saving per rerun** | **371,568 (52%)** | **$0.080 (30%)** |
| Script build (1 run) | 1,008,060 | $0.337 |
| **Pays back at rerun** | **3rd** | **5th** (4.2) |
| Build + 5 reruns | 2,709,747 | $1.274 |
| 5 interactive runs, at the median | 3,560,180 | $1.337 |
| **Saved after 5 reruns** | **850,433 (24%)** | **$0.063 (5%)** |

Cost is an estimate at API list prices per million tokens: input $2, 1-hour cache write $4, cache read $0.10, output $10. A subscription is not billed this way. Cost falls less than tokens because most of the tokens saved are cheap cache reads.

## The finished skill

**30 November 2026, same page, model and effort. All five reruns were correct, but release gates 2 and 3 failed.**

| | Browser step by step (median of 3) | Rerun with the skill (median of 5) | Target | Result |
|---|---|---|---|---|
| Correct | 3 of 3 | 5 of 5 | all 5 | Pass |
| Model calls | 8 | 4 | 3 or fewer | **Fail** |
| Total tokens | 712,036 | 349,803 | 340,468 or fewer | **Fail**, 2.7% over |
| Estimated cost | $0.267 | $0.203 | | 24% less |

| Build through the skill | |
|---|---|
| Total tokens, model calls, estimated cost | 1,439,690, 15 calls, $0.415 (the one-off script's: 1,008,060, 11, $0.337) |
| Build + 5 reruns | $1.428 against $1.337 for five browser runs: **$0.091 more** (gate 3: **Fail**) |
| Tokens, build + 5 reruns | 3,187,937 against 3,560,180: 10% fewer |
| Projected payback on cost | 7th rerun, if later reruns cost the same and nothing needs repair |

- Reruns took 348,674 to 350,037 tokens and $0.200 to $0.205. The script's fingerprint was unchanged, and each session loaded the skill from a request that didn't name it, though the request did say "browser script".
- Every model call was counted, including starting the test server, which a live site wouldn't need. A run without that step was not measured.
- Each rerun made calls to load the skill, start the server, run the script and report, with the app's task tools alongside.
- The build also clicked through the page in the browser, besides using recon, and its first command failed. What each added wasn't measured.
- Repair test: given a script with no honest fix, a session stopped without editing it or weakening its check. The two-repair limit itself wasn't exercised.
- Not run: the trigger test and a signed-in task.

## Cheaper reruns

**Owner's decision:** reruns happen through Claude, and running and Claude's handling stay together. **The planning figure is the Claude rerun above: 52% fewer tokens, 30% lower estimated cost, paying back on cost at the 5th rerun.** The direct runs below only show what the script costs without Claude. They are not part of the design.

### Direct runs, without Claude

The saved script was run five times by a small test runner that served the page and graded each result. **All five were correct**, each took 5–6 seconds, and the script's fingerprint was unchanged. The runs themselves used no model tokens.

| Compared with 5 interactive runs | Total tokens | Estimated cost |
|---|---|---|
| Build + 5 direct runs | 1,008,060 | $0.337 |
| Saved | 2,552,120 (72%) | $1.000 (75%) |
| Pays back at run | 2nd | 2nd |

- This applies when nobody needs Claude to start the script or read its result, for example a run you start yourself or a scheduled one.
- The tokens used to ask Claude to run this test and report it are not counted.
- The grader had the known answer. A real task has none, so a script needs its own sanity checks, such as the expected number of plans, no empty fields and a failure when the page changes shape. This script has not been tested for that, and a person or Claude still needs to look when a check fails.
- No scheduler was set up or tested.

### Slimmed Claude session

**Not measured.** The trial stopped with "Not logged in" and used no tokens: the command line is not signed in. The runner is ready (`private/cheaper.py lean 1 5`). It drops connectors, skills and every tool but Bash, and keeps the user's settings, deny rule and plugins. Its figures would come from the command line, not the desktop app, so compare them with care. That one failed trial's output was not used.

## Every run

| Run | Tokens | Cost | Model calls | Result |
|---|---|---|---|---|
| Interactive 1 | 707,888 | $0.265 | 8 | Correct |
| Interactive 2 | 713,632 | $0.274 | 8 | Correct after grading fix |
| Interactive 3 | 712,036 | $0.267 | 8 | Correct |
| Build | 1,008,060 | $0.337 | 11 | Correct |
| Rerun 1 | 339,936 | $0.187 | 4 | Correct |
| Rerun 2 | 340,104 | $0.187 | 4 | Correct |
| Rerun 3 | 340,547 | $0.188 | 4 | Correct |
| Rerun 4 | 340,632 | $0.188 | 4 | Correct |
| Rerun 5 | 340,468 | $0.187 | 4 | Correct |

## Where the tokens go

Each session's first model call already carried about 82,000–84,000 prompt tokens: the app's instructions, tools, skills and connectors, plus the task. Every later call sends that again, mostly from cache. A rerun's four calls therefore total about 340,000 tokens, even though the script prints one short line.

So in this test the saving came mainly from **making 4 model calls instead of 8**.

What this suggests, none of it measured:

- Run reruns in a session with fewer connectors and skills loaded, and fewer calls around the script.
- When nobody needs Claude to read the result, run the script directly or on a schedule. That uses no model tokens.
- A larger or longer task would likely need more interactive calls, while a rerun would stay about the same. That would increase the saving.
- Cheaper page inspection during the build could bring payback sooner.

## Checks

- **Accuracy:** a grader compared every result with the known answer. Reruns didn't check their own output.
- **Script:** its fingerprint was unchanged after all five reruns. No rerun's tool history shows it being read or edited.
- **Answers and source:** the tool histories show no read of the answer file or page source file. Nothing technically blocked one. The build session did read the displayed plan cards' HTML with JavaScript.
- **Repeated log entries:** the app can log one tool call twice, with the same call ID. An interim report that the build ran the script twice was wrong: it ran once.

## Changes from the plan

- **Grading:** interactive 2 first failed for giving Enterprise the currency GBP. The page says all prices are in GBP, so the rule was ambiguous. The grader now accepts GBP or blank for that field. This was changed after seeing the result.
- **Isolation:** after the first run, runs used separate folders and ports, except that the shared script folder stayed the same. The script took the page address as an input, which the original build prompt did not ask for.
- **Timing:** interactive 2 and 3 ran together, as did the five reruns.

## Limits

- One small, unchanging page, made for this test; three interactive runs, one build and five reruns.
- No repairs were needed. One repair could easily remove the $0.063 five-run cost saving.
- Runs were close together, so some of each session's starting prompt was already cached. Runs days apart may cost more, for both methods.
- No sign-in, real website or safety feature was tested.

## Raw data

In `~/.claude/browser-scripts/bench/`: `private/results/` (outputs and log), `private/report.py` (these calculations, read from local session logs) and `PROMPTS.md` (the original prompts). The script is `~/.claude/browser-scripts/scripts/pricing.py`.
