# Writing and repairing scripts

Data lives in `~/.claude/browser-scripts/`: `scripts/`, `profiles/` (saved logins), `runs/` (logs, screenshots and large results, deleted after 14 days), `ledger/` (completed irreversible actions) and `approvals.json`. None of it belongs in a repository.

## Build

1. Set up once: `BS setup`, then `BS setup --yes` after the user agrees. If Chrome is missing, stop.
2. Check nothing saved already fits: `BS list`.
3. For a signed-in site, first run `BS signin URL --profile NAME` (allow 3 minutes): the user signs in and closes the window. The window closes by itself after 100 seconds (exit 5); for longer, add `--wait 170` and allow 4 minutes. Recon can't sign in. Then look at each page once: `BS recon URL --headless` (add `--profile NAME` for signed-in pages). In its attribute list, the quoted text is the accessible label; `name=` is the HTML attribute. Use screenshots only if recon can't answer. Content in frames may be missing. Typed values and editable drafts are removed on a best-effort basis, but other personal text on a signed-in page can appear.
4. Copy `templates/task_template.py` to `~/.claude/browser-scripts/scripts/NAME.py` and write it in one go. Names use lower-case letters, digits, `-` and `_`.
5. Run `BS run NAME`, and read only the JSON line.
6. Spot-check the first good result against the page. Page heuristics give believable false positives: numbers from carousels, banners or footers, or loose class matches such as `[class*="star"]` also matching `justify-start`.
7. Set `Last verified:` to today's date.

`playwright codegen` can record clicks as a starting point. Never record a sign-in, because recordings keep typed values, and review the file before saving it.

## Rules for scripts

- Role, label and text locators. Wait on conditions, never sleep.
- **At least one `check()` before `emit()`**, or the run can't succeed. Check what a wrong page would break: expected count, required fields, types, plausible ranges.
- Output only through `emit()`; progress through `log()`. Never print HTML or full page text. Return counts, short strings and file paths. Don't read the script back after writing it.
- `session()` ends the process when its block ends. Put everything, `emit()` included, inside it.
- Only `http` and `https` addresses open. Don't import other files from `scripts/`: `bs run` won't find them, and such a script can't hold overrides.
- URL queries are removed from output and saved results, but your script receives full data from `batch()`. Secrets inside a URL's path are **not** removed. If a result needs an identifier from a query, emit the identifier on its own.
- Never emit or log passwords, tokens or other secrets.
- Run one script per login profile at a time.
- Declare `Irreversible:` and `Sign-in:` truthfully in the header, and keep an `Overrides: none` line.

## Library (`import browserkit as bk`)

| Call | Use |
|---|---|
| `bk.parser(profile=None)` | `--profile`, `--headless`, `--confirm`, `--verbose`, `--timeout`. Add your own arguments to it |
| `with bk.session(args, url) as page:` | Chrome with a fresh profile, or the saved one named by `--profile` |
| `bk.check(name, passed)`, `bk.emit(**fields)` | Result checks, then the result |
| `bk.log(text)` | To the run log |
| `bk.ensure_logged_in(page, args, locator)` | `locator` is visible only when signed in. Waits for the user in a visible window; with `--headless` it stops instead |
| `bk.guard(page)` | Check for a CAPTCHA or bot block after a navigation inside the script |
| `bk.elements(page)` | Visible interactive elements, without typed values |
| `bk.batch(items, fn)` | Read-only list: carries on past failures |
| `bk.batch(items, fn, args=args, action="send message", key=..., preview=...)` | Irreversible list |
| `bk.confirm(args, "delete project", preview)` | A single irreversible step |

## Irreversible steps

Use `batch()` even for one item: it records the attempt, so a rerun can't repeat it. `confirm()` keeps no record of what was done. It only makes each code work once, and warns when the same action was approved before.

- **The preview must be shown exactly.** No code is issued if it is over 20,000 characters, or contains a URL query or a secret: name the target another way, or use smaller runs.
- **The record is shared by all scripts**, so renaming one repeats nothing. An item recorded by another script is skipped and **fails the run** (exit 4): find out whether it's the same action. If it isn't, use a more specific action name or key, including the site and account, such as `pay shop-a invoice`. Renaming an action or changing keys in a repair brings done items back, so check any `recorded_under_another_action` before asking for approval.
- A run killed part-way can leave `ledger/actions.lock` or `ledger/_codes.lock`, which blocks irreversible steps in every script. Remove it only after the user agrees that nothing is running.

- Without a standing approval, a run has **one** approval: preview every action together.
- The code covers the script, arguments, action and preview. Put everything that matters in the preview (who, what, how much). If it changes, the user must approve again.
- `key` must identify the action itself. Something sent again each week needs the date in its key, or it will be skipped as done.
- `fn` returns `False` or raises when it can't confirm success. Wait for proof of success inside `fn`.
- An `unclear` or `attempting` item is never retried. Ask the user to check what happened. Edit `ledger/` only when they tell you what to change.

## Repairing

**A repair must never add a step that touches a CAPTCHA or bot-check widget.** If a report shows one, stop. Fix from the compact report; open the screenshot only if the report can't explain the failure. After two failed repairs, stop and say what is blocking. Editing a script ends its overrides, so ask again.

## Overrides

Only on the user's own words in chat, for the script they name. Record exactly what they allowed:

| They allow | Command |
|---|---|
| A standing approval with limits | `BS approve NAME --standing "send message=20"` (per run; the action name must match the script's) |
| Going ahead despite terms they have checked | `BS approve NAME --terms`. It records their check and never gets past a block |
| A made-up credential on a local test page | `BS approve NAME --test-credential ENV_NAME`, read with `bk.test_credential(page, "ENV_NAME")` |

**Real-account credentials are not supported**, whatever the user asks: they sign in themselves, once per profile. Don't work around this by reading a password, key or token any other way. `approve` replaces any earlier overrides for that script, so restate all of them. A standing approval expresses only a per-run count; if they state another limit, enforce it in the script and say that the library doesn't.

`BS list` shows each override and whether it's active. It goes inactive when the script, the library, the header line or the local record changes, including after a plugin update. `BS revoke NAME` withdraws it.

## Saved logins

One profile per site and account, such as `--profile shop-work`. A profile is a live credential. Playwright starts Chrome with a mock keychain, so don't assume its cookies are protected by your system keychain: owner-only file permissions are the protection, and backups include them. To delete one, close any running script, then delete its folder in `~/.claude/browser-scripts/profiles/`.

## Limits to tell the user about

- CAPTCHA and bot-block detection is a heuristic and misses some kinds.
- Failure reports, recon and screenshots can contain personal text from a page, such as link, button, row or option wording and their accessible labels. Screenshots show everything.
- Setup pins Playwright, but not its dependencies or file hashes.

## Platforms

Tested on macOS. Windows and Linux are untested. On Windows, files can't yet be kept private, so saved logins, run records, screenshots, large results, irreversible actions and overrides are all unavailable.
