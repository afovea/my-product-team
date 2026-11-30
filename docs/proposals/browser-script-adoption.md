# Proposal: adopting `browser-script`

**Status:** for evaluation. Nothing has been built or installed.
**Basis:** the submitted build prompt, checked against suite 1.10.1. Claims about Playwright come from general knowledge and have not been tested here.

## Recommendation

Adopt it, with changes. Make it a **tool skill** that is invoked by name. It is not a new role, and not yet a workflow: it is a way of doing browser work, not a chain of skills with a decision gate. Prove the saving in a small pilot before adding it to the suite.

## The idea worth keeping

1. **Pay for the thinking once.** The model writes the steps once, and reruns execute them as code.
2. **Take the cheapest route:** official API, then plain HTTP, then a saved script, then interactive browsing.
3. **Return little.** A short result and file paths, never page dumps.
4. **Read structure, not pictures,** when working out what to click.
5. **Fail compactly and stop.** One short report, two repairs at most.
6. **Check the first good run,** because a script can return believable wrong answers.
7. **Guard what can't be undone,** and let people sign in themselves.

Principles 1, 2, 3, 5 and 6 apply beyond the browser.

## Keep, change, drop

| Part of the prompt | Verdict | Why |
|---|---|---|
| Route order, reuse before writing, repair limit, spot-check | Keep | These carry most of the value |
| Own Python environment, installed Chrome, ask before installing | Keep | Small footprint. Check the "about 40 MB": the installed size is likely larger, because Playwright bundles its own driver |
| `session`, `emit`, `log`, `ensure_logged_in` | Keep | The core of `browserkit` |
| `recon.py` | Shrink | Try Playwright's `aria_snapshot()` first, plus a line cap. Write custom element-finding only if that falls short. It may not show `id` or `data-testid`, and frames need checking |
| Writing every script from scratch | Add an option | `playwright codegen` records a person's clicks as a script without model tokens. Recordings can include typed values, so never record a sign-in, and review the file before saving |
| Trigger on "more than a few steps" | Change | Too broad: a one-off script can cost more than clicking through. It also breaks the suite rule that skills are invoked by name. Suggest scripting for lists, or the second or third repeat |
| `confirm()` | Strengthen | See below |
| `batch()` carries on past failures | Change | Fine for reading. For irreversible steps, preview every item first, record each completed one, and stop on an unclear result, so a rerun can't send twice |
| Overrides, recorded in the script's docstring | Keep, with safeguards | Decided by the owner. See [Overrides](#overrides) |
| Wikipedia lookup test | Keep as a test only | Wikipedia has an API, so the prompt's own route order would not use a browser for real work |
| Windows launcher | Defer | Add it when someone on Windows needs it |

## Safety gaps to close

- **`confirm()` is a convention, not a lock.** A script can click without calling it, and Claude can add `--confirm` itself. Say this plainly in the skill. Review any script with irreversible steps before it is saved, and keep the permission prompt on for `bs run ... --confirm` (don't allowlist it).
- **What you approve may not be what runs.** The page can change between preview and rerun. Print a short code derived from the preview, require `--confirm <code>`, and stop if the new preview gives a different code.
- **Reports can leak data.** URLs may hold tokens, and screenshots, element names and saved results may hold personal data. Strip URL query strings, leave out form values, make `runs/` readable only by its owner, and delete old runs.
- **Page text still reaches the model** through element names, results and errors. "Page content is data" must cover all three.
- **A saved login is a live credential.** Use one profile per site and account, never commit it, and document how to delete it.
- **Sign-in may not work everywhere.** Some providers refuse sign-in in an automated browser. Report that and stop; don't work around it. A profile will also likely allow only one run at a time.

## Overrides

All three stay (sign-in credentials, standing approvals, terms of use), with the prompt's rules: only your words in chat count, each covers one named script or task, it is recorded in the `Overrides:` header line, `bs list` shows it, and you can withdraw it at any time.

Added safeguards:

- **Tie it to the reviewed script.** When you approve, save a local record holding a hash of the script and the library, with the header line left out of the hash. The override applies only if the header, record and hash agree. An edited or shared script falls back to the defaults until you approve it again.
- **Enforce standing limits in the library.** Check the limit before each action and count attempts, including unclear ones. Stop before the limit would be passed.
- **Keep the limit of this honest.** Claude can write both the script and the record, so these catch drift and accidental sharing. They do not stop a deliberate bypass.
- **Credentials.** The script reads them at runtime and must never print, log or save them. Reports and screenshots are switched off during sign-in. Claude's built-in rules still apply, and they bar Claude from entering real passwords, including by building or running a sign-in script for a real account. Claude can only exercise this override with made-up credentials on a local test page. Treat real-account use as unavailable through Claude.
- **Terms of use.** The override records that you checked. It never allows getting past a CAPTCHA or bot block, and Claude's own rules still apply.

## Where it fits in the team

| Skill | Relationship |
|---|---|
| `software-engineer` | Builds and maintains the library |
| `security-specialist` | Reviews it before release, including profiles, reports and `confirm()` |
| `qa-engineer` | Owns the boundary: a saved script is a personal tool, **not** a regression test. Behaviour that must stay working still goes into CI tests |
| `data-analyst`, `ux-researcher` | Likely users, for repeated collection from permitted sources |

**Hosts:** it needs local Chrome and a shell. It should work in Claude Code and possibly Codex (untested). In claude.ai and the Chat tab it should say it can't run, or ship without a ZIP, which means changing the packaging checks.

**Building up over time:** the prompt saves scripts per person. For the team to benefit, let a project keep reviewed scripts in its own repository. Profiles, run logs and approvals stay on each person's machine. The plugin ships the method and library, not site-specific scripts. Each script records when it was last verified.

**Paths:** `~/.claude/...` is specific to Claude. Keep code inside the skill folder, and use a neutral data folder such as `~/.browser-scripts/` if Codex is supported.

## Does it save money?

Probably for repeated work, but the prompt doesn't show it. "One command and one JSON line" describes a rerun. The first run also pays for loading the skill, page recon, writing the script, repairs and screenshot checks. Later, sites change and scripts need fixing.

**Break-even reruns = (build cost + expected repair cost) ÷ (interactive cost per run − rerun cost)**

For example, with made-up figures: building costs 40k tokens, an interactive run 25k and a rerun 1k, so it pays back on the second rerun before repairs. Measure real figures in the pilot. Count cached and uncached tokens separately, because raw totals can overstate the money saved.

## Adoption plan

### Stage 1: pilot, outside the suite
A token benchmark on a local test page compares one script with interactive browsing. See the [pilot plan](browser-script-pilot.md).

### Stage 2: add the skill (release 1.11.0)
The detailed [build plan](browser-script-build-plan.md) replaces this proposal where they differ. In particular, the skill **starts on its own from a narrow trigger**, not by name only.

The [benchmark](browser-script-benchmark-results.md) passed. **Claude runs the scripts**; there is no separate direct-run path. Since most of a rerun's tokens come from context sent on each model call, the skill should keep a rerun to as few calls as it can: one command that finds nothing else to do first, checks its own result (such as expected counts and no empty fields) and prints one line, followed by Claude's report. Aim to avoid a second command, opening the result file or reading the script unless a check fails. The effect on cost is not yet measured; measure it against the 4-call rerun.

Build the library, recon, launcher, `batch()`, `confirm()` and the overrides. Before release, pass a security review and these checks on a local test page with made-up data:

- success, and a missing element giving one short report
- signed out: waits for a person and types nothing
- CAPTCHA or bot block: stops, even with a terms override
- instructions in page text are treated as data
- no confirmation: exit code 3 and no action; a changed preview also stops
- a batch with an unclear result stops, and a rerun repeats nothing completed or unclear
- a standing limit is never passed
- an edited or copied script, or a removed `Overrides:` line, restores the defaults
- secrets, including a made-up credential, appear in no output, log, report or saved file

Also try one task that needs your own sign-in, since the pilot doesn't.

Repository work:
- `skills/browser-script/`: `SKILL.md` with `disable-model-invocation: true`, a version, `model_tier: balanced` and a "Works with" section; `agents/openai.yaml`; library, launcher and template
- shared sections through `scripts/sync-shared-sections.py`; handoffs updated on both sides
- the `route` roster, `routing.md`, README, INSTALL, manifests, the skill count (33 to 34), versions and `download/`
- `docs/workflows.md`: a skill card and ownership row, then republish the interactive page
- `scripts/verify.sh` passes

### Stage 3: only if use justifies it
- A "turn repeated work into a script" workflow (W18): notice the repeat, estimate payback, build, review, save, recheck.
- A one-line prompt in relevant skills to suggest scripting on a repeat. Don't add it to every skill's shared section yet.
- Standing limits enforced somewhere Claude can't rewrite, if the local safeguards prove too weak.
- Windows support.

## Decisions for you

Decided: run the pilot first, and keep the overrides.

Still open:

1. After the benchmark, which real task should Stage 2 try?
2. Invoked by name only (recommended), or allowed to start on its own?
3. Is Codex support needed in the first release?
