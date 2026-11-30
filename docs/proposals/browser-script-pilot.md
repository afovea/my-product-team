# Pilot plan: `browser-script` token benchmark

**Status:** complete, 30 November 2026. See the [results](browser-script-benchmark-results.md). Background: [adoption proposal](browser-script-adoption.md).

## Question

For the same browser task, how many tokens does a script use compared with Claude working through the browser step by step?

## Test page

A made-up pricing page, served on this computer: four plans, a monthly/annual toggle, and a few details behind clicks. The data is invented, so the correct answer is known and no site's terms are involved.

**Task for both methods:** record every plan's name, price, currency and billing unit for both billing periods, plus the hidden details.

## Runs

Each run is a fresh session with the same model, effort setting and task wording.

| Method | Runs | What happens |
|---|---|---|
| Interactive | 3 | Claude does the task in the browser as it normally would |
| Script build | 1 | Claude writes a Playwright script and checks its first result |
| Script rerun | 5 | Claude is asked to run the saved script and report the result |

The sessions doing the task aren't given the answer file or the page's source. Interactive runs can't use the script.

## Record

Per run: input, cache-write, cache-read and output tokens, estimated cost, time, and whether the result matches the known answer. Count everything in the session, including its starting context, failed attempts and checks. Report a run with a wrong result as failed.

## Result

- **Saving per rerun:** median interactive cost − median rerun cost
- **Break-even:** build cost ÷ saving per rerun, rounded up. With no saving, it never pays back
- **Five-run comparison:** build + five reruns, against five times the median interactive cost

**Go** (proposed) if the script pays back within five reruns and all five reruns are correct. Show token counts beside cost, because cached tokens are priced differently.

## What gets built

The test page, its answer file and one script, kept outside the plugin. No skill, library or safety features yet. Installing Playwright in a private Python environment needs your approval. It uses installed Chrome.

## Limits

- This is one small, stable page. It doesn't measure repairs after real sites change, which would reduce the saving.
- Real pages differ in size and difficulty, so the figures won't carry over directly.
- Sign-in, `confirm()`, overrides and other safety behaviour are tested in Stage 2.
