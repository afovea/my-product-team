# Writing and repairing scripts

Data lives in `~/.claude/browser-scripts/`: `scripts/`, `profiles/` (saved logins), `runs/` (logs, screenshots and large results, deleted after 14 days), `ledger/` (completed irreversible actions) and `approvals.json`. None of it belongs in a repository.

## Build

1. Set up once: `BS setup`, then `BS setup --yes` after the user agrees. If Chrome is missing, stop.
2. Check nothing saved already fits: `BS list`.
3. Look at each page once: `BS recon URL` (`--profile NAME` for signed-in pages). Use screenshots only if recon can't answer. Content in frames may be missing. Typed values and editable drafts are removed on a best-effort basis, but other personal text on a signed-in page can appear.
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
- URL queries are removed from output and saved results. If a result needs an identifier from a query, emit the identifier on its own.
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

Prefer `batch()` even for one item: it records the attempt, so a rerun can't repeat it. `confirm()` alone records nothing.

- Without a standing approval, a run has **one** approval: preview every action together.
- The code covers the script, arguments, action and preview. Put everything that matters in the preview (who, what, how much). If it changes, the user must approve again.
- `key` must identify the action itself. Something sent again each week needs the date in its key, or it will be skipped as done.
- `fn` returns `False` or raises when it can't confirm success. Wait for proof of success inside `fn`.
- An `unclear` or `attempting` item is never retried. Ask the user to check what happened. Edit `ledger/` only when they tell you what to change.

## Repairing

Fix from the compact report; open the screenshot only if the report can't explain the failure. After two failed repairs, stop and say what is blocking. Editing a script ends its overrides, so ask again.

## Overrides

Only on the user's own words in chat, for the script they name. Record exactly what they allowed:

| They allow | Command |
|---|---|
| A standing approval with limits | `BS approve NAME --standing "send message=20"` (per run; the action name must match the script's) |
| Going ahead despite terms they have checked | `BS approve NAME --terms`. It records their check and never gets past a block |
| A made-up credential on a local test page | `BS approve NAME --test-credential ENV_NAME`, read with `bk.test_credential(page, "ENV_NAME")` |

**Real-account credentials are not supported**, whatever the user asks: they sign in themselves, once per profile. Don't work around this by reading a password, key or token any other way. A standing approval expresses only a per-run count; if they state another limit, enforce it in the script and say that the library doesn't.

`BS list` shows each override and whether it's active. It goes inactive when the script, the library, the header line or the local record changes, including after a plugin update. `BS revoke NAME` withdraws it.

## Saved logins

One profile per site and account, such as `--profile shop-work`. A profile is a live credential. To delete one, close any running script, then delete its folder in `~/.claude/browser-scripts/profiles/`.

## Platforms

Tested on macOS. Windows and Linux are untested. On Windows, files can't yet be kept private, so saved logins, run records, screenshots, large results, irreversible actions and overrides are all unavailable.
