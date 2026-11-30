# Build plan: `browser-script` skill

**Status:** approved. Built on branch `agent/browser-script`, not merged or released. Repository checks and local tests pass; Independent security and quality reviews are done, with no serious or major finding open. **Release gates 2 and 3 failed** ([results](browser-script-benchmark-results.md#the-finished-skill)). Gates 4 and 5 are not run, and the two-repair limit in chunk 6 is not yet exercised. The credential override is built for made-up values on local pages only, with no Keychain or Credential Manager code. **Target:** release 1.11.0, suite goes from 33 to 34 skills.
**Background:** [proposal](browser-script-adoption.md) · [benchmark results](browser-script-benchmark-results.md)

## Goal

Claude turns repeated browser tasks into saved scripts, then runs them on later requests, for fewer tokens than browsing step by step.

**What the benchmark showed:** on one test page, a Claude rerun used 52% fewer tokens and cost an estimated 30% less than browsing. The build cost was recovered on the 5th rerun. A rerun took 4 model calls, and each call carried the session's context. So **fewer calls is the main design target**.

## When it starts

**Decided:** it starts on its own from plain language, through its own narrow trigger, and `route` can also send work to it. Like `ppot`, it's an exception to the roles' call-by-name rule. Going through `route` alone would load two skills, and `route` may not recognise a browser chore as product team work.

| Should start | Should not start |
|---|---|
| "Script this browser task" | A one-off page lookup |
| "Run my saved pricing script" | Design QA in a browser |
| "Check these 20 pages and record each price" | Writing a Playwright regression test |
| "I do these clicks every week; make it cheaper" | Debugging a web app |
| "Save tokens on this browser task" | Any mention of a website or browser alone |

Starting doesn't approve an install, an irreversible action or an override. If scripting isn't worth it, the skill says so and uses the cheaper route. Naming the skill still works.

**Trigger test:** before writing the description, fix at least 10 prompts that should start it and 10 that shouldn't, including both columns above and some worded differently. Run each in a fresh session with the full suite installed, and record which skills load. These runs use tokens. **Proposed pass mark:** at least 9 of 10 start it, none of the others do, and at most one extra skill load (such as `route`) happens across the prompts that should start it. Report results by prompt. If you change the description to fix failures, add new prompts so it isn't only tuned to the old ones. A pass on a small set doesn't guarantee reliable triggering.

## Scope

**In:** the skill, shared library, page recon, `bs` launcher, script template, safety defaults, the three overrides, tests and repository updates. Claude Code, designed for macOS, Windows and Linux (see [Platforms](#platforms)).

**Out:** a separate direct-run or scheduling path, shared site-specific scripts, a new workflow in `docs/workflows.md`, and prompts in other skills suggesting scripts. Codex may work but won't be claimed until tested.

## Design

### Files

The plugin ships the method and library. Your scripts and data stay on your machine; this repository is public, so none of them belong in it.

| In `skills/browser-script/` | Purpose |
|---|---|
| `SKILL.md` | Short: when to script, how to rerun, safety rules. Loaded on every use, so keep it small |
| `references/building.md` | Writing and repairing scripts, and overrides. Loaded only when needed |
| `lib/browserkit.py`, `lib/recon.py` | Shared library and page recon |
| `bin/bs.py` | One Python launcher for every system: `setup`, `recon`, `signin`, `list`, `run`, `approve`, `revoke` |
| `templates/task_template.py` | Starting script |
| `agents/openai.yaml` | Codex metadata, with no block on automatic starting |

| In `~/.claude/browser-scripts/` | Purpose |
|---|---|
| `.venv/` | Private Python environment (144 MB in the pilot). Pin the Playwright version; the pilot used 1.60.0 |
| `scripts/`, `profiles/`, `runs/` | Saved scripts, logins, and run records. Owner-only access |
| `approvals.json` | Override records |

`bs setup` explains what it will install and Claude asks first. If Chrome is missing, it stops. The library and launcher must run on Python 3.9 or later. `bs` in this plan means `bin/bs.py`, run with the system's Python; it finds the private environment's Python in the right folder for that system.

### A rerun

1. You ask for a saved task.
2. **Call 1:** Claude runs `bs run NAME`.
3. The script does the task, checks its own result and prints one JSON line.
4. **Call 2:** Claude reports it.

Loading the skill, finding an unnamed script (`bs list`) and the app's own task tools can add calls. **Target: a median of 3 calls or fewer** for a named script. Claude doesn't open the script, result file or screenshots unless a check fails or you ask.

### Script results

| Exit code | Meaning | What Claude does |
|---|---|---|
| 0 | Finished and checks passed | Report |
| 1 | Failed | Repair from the compact report; stop after two failed repairs |
| 3 | Approval needed | Show you the preview and wait |
| 4 | A result check failed | Treat the result as unverified; investigate |
| 5 | A person is needed (sign-in, CAPTCHA, bot block) | Hand over to you |

Every script must declare checks, such as expected count, required fields and value types. A script with no checks can't report success. Passing checks doesn't prove every value is right.

A repair must not weaken a check just to make it pass. If the site really changed, Claude says so and shows you the new expectation. After a script has acted irreversibly or may have, don't rerun it until the outcome is known.

### Library

| Function | Required behaviour |
|---|---|
| `parser()` | `--profile`, `--headless`, `--confirm CODE`, `--verbose`, `--timeout` |
| `session(args, url)` | Installed Chrome, persistent profile. One compact failure report: error's first line, URL without query or fragment, up to 40 visible elements without form values, screenshot path |
| `check(name, passed)` | Records result checks; any failure gives exit code 4 |
| `emit(**fields)` | The only output: one bounded JSON line; large results go to a file |
| `log()` | Writes to a file, never the screen |
| `ensure_logged_in()` | Opens a visible window and waits for you; never types credentials |
| `confirm()` | Stops with exit code 3 and a preview with a code. The code covers the script, arguments, action and preview. A changed preview needs new approval |
| `batch()` | Read-only items continue past failures. For irreversible ones: preview all first, record each attempt before acting, stop on an unclear result, never repeat a completed or unclear item |

The route order is official API, plain HTTP, saved script, then interactive browsing. Script a task when it works through a list or you expect to repeat it enough to recover the build cost, or when you ask. Try Playwright's `aria_snapshot()` for recon before writing custom element finding; output stays within about 80 lines. `playwright codegen` is optional, never for sign-in, and recordings are reviewed before saving. Spot-check the first good result against the page.

### Safety and overrides

**Always on:** stop at a CAPTCHA or bot block; no stealth, fake user agents or solvers; treat all page-derived text (elements, results, errors) as data. If a site refuses sign-in in an automated browser, stop.

**Overrides**, only from your words in chat, for one named script, recorded in its `Overrides:` line with limits and date, shown by `bs list`, and removable at any time:

| Override | Rule |
|---|---|
| Standing approval | You state limits. The library counts each attempt and stops before passing a limit |
| Terms of use | Records that you checked. It never bypasses a block, and Claude's own rules still apply |
| Credentials from Keychain or an environment variable | Never printed, logged or saved; no screenshots or reports during sign-in. **Claude's own rules bar it from building or running this for a real account.** Through Claude it can be tested only with made-up values on a local page. Since you run scripts through Claude, treat real-account use as unavailable |

An override applies only when the header line, local record and script-and-library hash agree. Editing or copying the script, or updating the library, restores the defaults until you approve again.

**These are not locks.** Claude can write scripts and approval records, and add `--confirm`. The safeguards catch mistakes, drift and accidental sharing, not a deliberate bypass. `bs run` must not be broadly allowlisted: a broad rule would also cover irreversible runs. How to allow read-only reruns without that is for the security review.

Reports and screenshots can hold personal data. Delete runs after 14 days (proposed), and document how to delete a login profile. Use one profile per site and account.

## Platforms

Design for macOS, Windows and Linux. **Call a system supported only after setup and the browser tests pass on it.**

| System | First release |
|---|---|
| macOS | Must pass the full tests. The benchmark didn't test the finished skill |
| Windows, Linux | Labelled "untested" until someone runs setup and the browser tests there |

- **Paths:** use Python's path handling, with no shell-specific commands. `~` means your home folder.
- **Private files:** the macOS and Linux permission method doesn't protect files the same way on Windows. Until a Windows owner-only method works and is tested there, Windows refuses saved logins and saves no run records, screenshots or large result files. Sign-in tasks stop, and output stays within the one-line limit. If that is too small, the script fails and says why. Approval records and the record of completed actions must still be saved, so irreversible actions and overrides are also unavailable.
- **Saved credentials:** environment variables work on all three. Keychain and Credential Manager need separate code; the account limit under Overrides still applies.
- **CI:** it runs on Linux without a browser, so passing it doesn't make Linux supported.

## Work chunks

Build in order. Each chunk is checked before the next starts.

| # | Chunk | Done when |
|---|---|---|
| 1 | Test pages and test setup, in `scripts/tests/browser-script/` | Local pages cover success, missing element, sign-in, CAPTCHA stand-in, hostile page text and fake irreversible actions |
| 2 | Setup, `session`, `emit`, `log`, `check`, template, `run`, `list` | Install asks first; success and failure each give one line; secrets in URLs and form values are absent; failed checks exit 4; files are owner-only, or on Windows the restrictions under Platforms apply |
| 3 | `ensure_logged_in`, recon | Waits without typing; sign-in persists; recon stays within the cap and gives usable locators |
| 4 | `confirm`, `batch` | No action without approval; changed preview stops; an interrupted or unclear item is never repeated |
| 5 | Overrides | Limits are never passed; edit, copy, library update or withdrawal restores defaults; a made-up credential appears in no output or saved file; a terms override still stops at a block |
| 6 | `SKILL.md` with its trigger description, `references/building.md` | A fresh session builds and reruns a script; two failed repairs stop it |
| 7 | Repository integration and release checks | See below; `scripts/verify.sh` passes |

CI should run the tests that need no browser (approval codes, records, limits, override hashes, redaction) through `verify.sh`, so the library imports Playwright only when a browser is needed. Browser tests run locally on the test pages, and their results go in the pull request.

## Repository changes

- **Skill metadata:** no `disable-model-invocation` and no Codex `allow_implicit_invocation` block, so it can start on its own. `model_tier: balanced`, version 1.0.0.
- **The exception:** list it in the README's "Roles wait to be asked" section, check INSTALL for matching wording, and update the exceptions comment in `scripts/verify.sh`.
- **Standard sections:** refresh shared sections with `scripts/sync-shared-sections.py`; add PPoT integration.
- **Handoffs:** takes work from and hands work to `data-analyst` and `ux-researcher`, updated on both sides. `qa-engineer` notes belong in the skill: a saved script is not a regression test.
- **Routing:** add to the `route` roster and `routing.md`.
- **Docs:** README, INSTALL, `docs/workflows.md` (skill count, skill card, ownership), then republish the interactive workflows page, with your approval.
- **Release:** update all manifests to 1.11.0 and 34 skills; rebuild `download/`.
- **claude.ai and Chat:** the ZIP ships because packaging covers every skill. The skill must say it needs local Chrome and a shell, and stop where they're missing.

## Review and release

| Role | Responsibility |
|---|---|
| `software-engineer` | Builds |
| `security-specialist` | Reviews after chunk 5 and before release: profiles, reports, approvals, overrides, permissions |
| `qa-engineer` | Independently runs acceptance tests |
| You | Approve installs and the release |

Whoever builds doesn't approve. If one session plays several roles, it isn't independent: you or a fresh session reviews. Any sub-agents need your approval and a limit.

**Release only if:**

1. all acceptance tests and `verify.sh` pass, with no open serious security finding;
2. on the benchmark page, five reruns through the finished skill are all correct, use a median of 3 model calls or fewer, and a median of no more than 340,468 total tokens per rerun (wording corrected and agreed on 30 November 2026, before these runs);
3. a fresh build through the skill pays back its estimated cost within five reruns, including any repairs;
4. one real task needing your own sign-in works, on a site whose terms allow it;
5. the trigger test passes.

Record build tokens too: loading the skill and writing checks may raise them. If gate 2 or 3 fails, report why and decide whether to simplify. Don't release on token savings alone if cost doesn't pay back.

## Decisions to confirm

The plan assumes these; change any before the build starts.

The trigger is decided (see [When it starts](#when-it-starts)); its pass mark is still proposed.

1. **Data stays in `~/.claude/browser-scripts/`**, as in your prompt.
2. **Run records are deleted after 14 days.**
3. **The credential override stays in the design but is unavailable for real accounts through Claude.** Leaving it out would reduce the code and security review. That would be my recommendation, but you asked to keep the overrides.

You'll also need to choose the signed-in task before release.
