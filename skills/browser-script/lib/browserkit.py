"""browserkit: the helper every saved browser script imports. Python 3.9+.

Exit codes: 0 ok, 1 failed, 3 approval needed, 4 a result check failed, 5 a person is needed.
A script prints exactly one JSON line. Playwright is imported only when a browser is opened.

The approval and override safeguards catch mistakes, drift and sharing. They are not locks:
whoever can write the script can also go around them.
"""
import argparse
import ast
import contextlib
import hashlib
import json
import os
import re
import sys
import time
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

HOME = Path.home() / ".claude" / "browser-scripts"
# ponytail: no tested owner-only method on Windows, so nothing private is stored there.
PRIVATE = os.name != "nt"
KEEP_DAYS = 14
OK, FAILED, NEEDS_APPROVAL, CHECK_FAILED, NEEDS_PERSON = 0, 1, 3, 4, 5
MAX_LINE, MAX_TEXT, MAX_ITEMS = 2000, 200, 50

_run = {}


def _reset():
    _run.clear()
    _run.update(checks=[], result=None, secrets=[], used={}, confirmed=False, acted=False,
                args=None, log=None, script=None, quiet_report=False, verbose=False)


_reset()


class Stop(Exception):
    """Ends the run with one JSON line and a given exit code."""

    def __init__(self, exit_code, /, **report):
        super().__init__(report.get("error", ""))
        self.code, self.report = exit_code, report


# ---------------------------------------------------------------- output safety

_URL = re.compile(r"""\b(?:https?|wss?|file)://[^\s"'<>)\]]+""", re.I)


def scrub_url(url):
    """Drop user info, query and fragment: all three can carry tokens."""
    try:
        p = urlsplit(url)
        return urlunsplit((p.scheme, p.netloc.rsplit("@", 1)[-1], p.path, "", ""))
    except ValueError:
        return "(unreadable address)"


def scrub(text):
    text = _URL.sub(lambda m: scrub_url(m.group(0)), str(text))
    for secret in _run["secrets"]:
        text = text.replace(secret, "[secret]")
    return text


def _clean(value):
    """Scrub every string before it is turned into JSON, so escaping can't hide a secret."""
    if isinstance(value, dict):
        return {scrub(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return scrub(value)


def _clip(value, limit=MAX_TEXT):
    if isinstance(value, str):
        value = scrub(value)
        return value if len(value) <= limit else value[:limit] + "..."
    if isinstance(value, dict):
        return {scrub(k): _clip(v, limit) for k, v in list(value.items())[:MAX_ITEMS]}
    if isinstance(value, (list, tuple)):
        out = [_clip(v, limit) for v in value[:MAX_ITEMS]]
        return out + ["...%d more" % (len(value) - MAX_ITEMS)] if len(value) > MAX_ITEMS else out
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _clip(str(value), limit)


def _line(data):
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


# ---------------------------------------------------------------- files

def private_dir(path):
    path.mkdir(parents=True, exist_ok=True)
    if PRIVATE:
        for p in (HOME, path):
            os.chmod(p, 0o700)
    return path


def write_private(path, text):
    """Atomic, owner-only write."""
    private_dir(path.parent)
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(str(tmp), str(path))


def purge_runs(now=None):
    runs, cutoff = HOME / "runs", (now or time.time()) - KEEP_DAYS * 86400
    if runs.is_dir():
        for f in runs.iterdir():
            if f.is_file() and not f.is_symlink() and f.stat().st_mtime < cutoff:
                f.unlink()


def _run_file(suffix):
    name = "%s-%s-%d%s" % (script_path().stem, time.strftime("%Y%m%d-%H%M%S"), os.getpid(), suffix)
    return private_dir(HOME / "runs") / name


def log(message):
    """Progress goes to a file, never the screen. Nothing is kept where files aren't private."""
    if not PRIVATE:
        return
    if _run["log"] is None:
        _run["log"] = _run_file(".log")
    fd = os.open(str(_run["log"]), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as f:
        f.write("%s %s\n" % (time.strftime("%H:%M:%S"), scrub(message)))


# ---------------------------------------------------------------- script identity and overrides

def script_path():
    return Path(_run["script"] or sys.argv[0]).resolve()


def script_hash(path):
    """The script (minus its Overrides line) plus the library: any other edit changes it."""
    text = Path(path).read_text(encoding="utf-8")
    text = re.sub(r"(?m)^Overrides:.*\n?", "", text, count=1)
    h = hashlib.sha256(text.encode())
    for f in sorted(Path(__file__).resolve().parent.glob("*.py")):
        h.update(f.read_bytes())
    return h.hexdigest()


def header(path, field):
    try:
        doc = ast.get_docstring(ast.parse(Path(path).read_text(encoding="utf-8"))) or ""
    except SyntaxError:
        return ""
    m = re.search(r"(?m)^%s:[ \t]*(.*)$" % re.escape(field), doc)
    return m.group(1).strip() if m else ""


def local_imports(path):
    """Modules the script imports from its own folder. The hash can't cover them."""
    try:
        tree = ast.parse(Path(path).read_text(encoding="utf-8"))
    except SyntaxError:
        return []
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add((node.module or ".").split(".")[0] or ".")
    here = Path(path).resolve().parent
    return sorted(n for n in names
                  if n == "." or (here / (n + ".py")).exists() or (here / n).is_dir())


def _approvals():
    try:
        return json.loads((HOME / "approvals.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def active_override(path):
    """The approval record, only if header line, record and hash all agree. Otherwise {}."""
    if not PRIVATE:
        return {}
    record = _approvals().get(Path(path).stem)
    if (record and record.get("path") == str(Path(path).resolve())
            and record.get("line") == header(path, "Overrides")
            and record.get("hash") == script_hash(path) and not local_imports(path)):
        return record
    return {}


def _set_override_line(path, line):
    text = Path(path).read_text(encoding="utf-8")
    new, n = re.subn(r"(?m)^Overrides:.*$", lambda m: "Overrides: " + line, text, count=1)
    if not n:
        raise ValueError("the script's header has no 'Overrides:' line")
    Path(path).write_text(new, encoding="utf-8")


def approve(path, standing=None, terms=False, test_credentials=()):
    """Record an override the user gave in chat. `standing` maps an action name to a per-run limit."""
    if not PRIVATE:
        raise ValueError("overrides are unavailable on this system: records can't be stored privately")
    if local_imports(path):
        raise ValueError("a script with overrides can't import files from its own folder")
    standing = dict(standing or {})
    if any(not isinstance(v, int) or v < 1 for v in standing.values()):
        raise ValueError("each standing limit must be a whole number of 1 or more")
    parts = ["standing '%s' up to %d per run" % kv for kv in sorted(standing.items())]
    parts += ["terms checked by user"] if terms else []
    parts += ["test credential %s (local pages only)" % c for c in sorted(test_credentials)]
    if not parts:
        raise ValueError("nothing to approve")
    line = "%s (%s)" % ("; ".join(parts), date.today().isoformat())
    _set_override_line(path, line)
    data = _approvals()
    data[Path(path).stem] = {"line": line, "hash": script_hash(path), "standing": standing,
                             "path": str(Path(path).resolve()),
                             "terms": bool(terms), "test_credentials": sorted(test_credentials)}
    write_private(HOME / "approvals.json", json.dumps(data, indent=2))
    return line


def revoke(path):
    _set_override_line(path, "none")
    data = _approvals()
    if data.pop(Path(path).stem, None) is not None:
        write_private(HOME / "approvals.json", json.dumps(data, indent=2))


# ---------------------------------------------------------------- results and checks

def check(name, passed):
    """Declare a result check. Every script needs at least one."""
    if _run["result"] is not None:
        raise RuntimeError("check() must come before emit()")
    _run["checks"].append((name, bool(passed)))


def emit(**fields):
    """Set the script's result. It is printed once, when the session closes cleanly."""
    if _run["result"] is not None:
        raise RuntimeError("emit() may be called once")
    _run["result"] = fields


def _final():
    if _run["result"] is None:
        raise Stop(FAILED, error="the script finished without calling emit()")
    failed = [n for n, passed in _run["checks"] if not passed]
    if not _run["checks"]:
        failed = ["the script declares no checks"]
    body = _clip(_run["result"])
    if failed:
        head = {"ok": False, "unverified": True,
                "failed_checks": [_clip(n, 80) for n in failed[:10]]}
    else:
        head = {"ok": True}
    out = dict(body, **head)
    full = _clean(_run["result"])
    if len(_line(out)) > MAX_LINE or _line(_clip(full)) != _line(full):
        if not PRIVATE:
            raise Stop(FAILED, error="result too large for one line, and it can't be saved "
                                     "privately on this system")
        saved = _run_file(".json")
        write_private(saved, json.dumps(full, ensure_ascii=False, indent=2))
        if len(_line(out)) > MAX_LINE:
            out = dict(head, keys=[_clip(k, 40) for k in list(body)[:20]])
        out["saved"] = str(saved)
    return out, CHECK_FAILED if failed else OK


# ---------------------------------------------------------------- approval and batches

MAX_PREVIEW = 20000


def _showable(preview):
    """The user must be able to see exactly what they approve, so never clip or rewrite it."""
    try:
        raw = json.dumps(preview, ensure_ascii=False)
        shown = json.dumps(_clean(preview), ensure_ascii=False)
    except (TypeError, ValueError):
        raw, shown = None, ""
    if raw != shown:
        raise Stop(FAILED, error="the preview can't be shown exactly: use text, numbers, lists and "
                   "dicts, with no secrets or URL queries (name the target another way)")
    if len(raw) > MAX_PREVIEW:
        raise Stop(FAILED, error="the preview is too long to show in full: use smaller runs",
                   characters=len(raw), limit=MAX_PREVIEW)


def _fingerprint(action, preview):
    argv, skip = [], False
    for a in sys.argv[1:]:
        if skip:
            skip = False
        elif a == "--confirm":
            skip = True
        elif not a.startswith("--confirm="):
            argv.append(a)
    blob = json.dumps([script_hash(script_path()), argv, action, preview], sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def _read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


def confirm(args, action, preview, count=1, _extra=None):
    """Call BEFORE anything irreversible. Returns only if approved; otherwise exits 3.

    Each approval code works once. Without a standing approval, call this once per run with a
    preview of everything that will happen. For anything with an identity, use batch(), which
    also records each action so it can't be repeated.
    """
    if not PRIVATE:
        raise Stop(NEEDS_APPROVAL, error="irreversible actions are unavailable on this system")
    limit = active_override(script_path()).get("standing", {}).get(action)
    if limit is not None:
        used = _run["used"].get(action, 0)
        if count < 1 or used + count > limit:
            raise Stop(NEEDS_APPROVAL, error="standing limit would be passed", action=action,
                       limit=limit, already_used=used, requested=count)
        _run["used"][action] = used + count
        _run["acted"] = True
        return
    if _run["confirmed"]:
        raise Stop(FAILED, error="confirm() may be used once per run: preview every action together")
    _showable(preview)
    codes_file = HOME / "ledger" / "_codes.json"
    with _lock(codes_file.with_suffix(".lock")):
        spent = _read_json(codes_file)
        print_ = _fingerprint(action, preview)
        uses = spent.get(print_, 0)
        # the number of past uses is part of the code, so a spent code stops matching
        code = hashlib.sha256(("%s:%d" % (print_, uses)).encode()).hexdigest()[:10]
        if args.confirm != code:
            report = dict(_extra or {}, error="approval needed", action=action, count=count,
                          preview=preview, code=code)
            if args.confirm:
                report["error"] = ("that code doesn't match: it was used already, or the preview "
                                   "or script changed")
            if uses:
                report["approved_before"] = uses
                report["caution"] = ("this exact action was approved before; make sure it didn't "
                                     "already happen")
            raise Stop(NEEDS_APPROVAL, **report)
        spent[print_] = uses + 1
        write_private(codes_file, json.dumps(spent, indent=2))
    _run["confirmed"] = _run["acted"] = True


@contextlib.contextmanager
def _lock(path):
    private_dir(path.parent)
    try:
        fd = os.open(str(path), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        raise Stop(FAILED, error="another run holds %s; if none is running, ask the user before "
                                 "removing it" % path.name)
    os.close(fd)
    try:
        yield
    finally:
        path.unlink()


def batch(items, fn, args=None, action=None, key=None, preview=None):
    """Run fn on each item. Results are returned in full; only printed output is shortened.

    Read-only (no `action`): carries on past failures.
    Irreversible (`action` set; needs args, key and preview): previews everything first, records each
    attempt before acting, stops on an unclear result, and never repeats a recorded item. The record
    is shared by all scripts, so make `action` specific ("send weekly digest"), and make `key`
    identify the action itself (include a date for something sent again each week).
    """
    items = list(items)
    if action is None:
        results = []
        for item in items:
            try:
                results.append({"item": str(item), "ok": True, "result": fn(item)})
            except Stop:
                raise
            except Exception as e:
                results.append({"item": str(item), "ok": False, "error": _first_line(e)})
        return results
    if args is None or key is None or preview is None:
        raise ValueError("an irreversible batch needs args, key and preview")
    keys = [str(key(i)) for i in items]
    if len(set(keys)) != len(keys):
        raise ValueError("item keys must be unique")
    if not PRIVATE:
        raise Stop(NEEDS_APPROVAL, error="irreversible actions are unavailable on this system")
    ledger_file = HOME / "ledger" / "actions.json"
    with _lock(ledger_file.with_suffix(".lock")):
        ledger = _read_json(ledger_file)
        done = ledger.setdefault(action, {})
        pending = [(k, i) for k, i in zip(keys, items) if k not in done]
        me, results, foreign = script_path().stem, [], []
        for k in (k for k in keys if k in done):
            state, by = done[k]["state"], done[k]["script"]
            results.append({"item": k, "ok": state == "done" and by == me, "skipped": state,
                            "recorded_by": by})
            if by != me:
                foreign.append(k)
        if foreign:
            # can't tell a renamed script from an unrelated one: never repeat, never call it success
            check("batch: %d item(s) not done by this run, recorded by another script, e.g. %s. "
                  "Find out whether this is the same action" % (len(foreign), done[foreign[0]]["script"]),
                  False)
        if not pending:
            return results
        extra = {}
        unsettled = [k for k in keys if k in done and done[k]["state"] != "done"]
        if unsettled:
            extra["still_unclear"] = _clip(unsettled)
        if foreign:
            extra["recorded_by_another_script"] = _clip(foreign)
        elsewhere = [k for k, _ in pending
                     if any(k in items_ for name, items_ in ledger.items() if name != action)]
        if elsewhere:
            extra["recorded_under_another_action"] = _clip(elsewhere)
        confirm(args, action, [str(preview(i)) for _, i in pending], count=len(pending),
                _extra=extra)

        def record(k, state):
            done[k] = {"state": state, "script": me}
            write_private(ledger_file, json.dumps(ledger, indent=2))

        def completed():
            return [_clip(r["item"], 80) for r in results if r["ok"]]

        for k, item in pending:
            _guard_current()  # a block seen now means this item is never attempted
            record(k, "attempting")
            try:
                outcome = fn(item)
                if outcome is False:
                    raise RuntimeError("the step reported failure")
                _guard_current()
            except BaseException as e:
                record(k, "unclear")
                if not isinstance(e, Stop):
                    try:
                        _guard_current()
                    except Stop as blocked:
                        e = blocked
                    except Exception:
                        pass  # the page is gone: keep the item report
                if isinstance(e, Stop):
                    raise Stop(e.code, **dict(e.report, item=_clip(k, 80), completed=completed()))
                raise Stop(FAILED, error="stopped on an unclear result; check it by hand before "
                           "doing anything else", item=_clip(k, 80), cause=_first_line(e),
                           completed=completed())
            record(k, "done")
            results.append({"item": k, "ok": True, "result": outcome})
    return results


# ---------------------------------------------------------------- browser

# Never reads a field's value. Visible text is used only for plain controls: containers and
# custom widgets can hold someone's data or chosen value.
_ELEMENTS = r"""limit => [...document.querySelectorAll(
 'a[href],button,input,select,textarea,summary,[role],[contenteditable]')]
 .filter(e => e.getClientRects().length && getComputedStyle(e).visibility !== 'hidden')
 .slice(0, limit).map(e => {
  const tag = e.tagName.toLowerCase(), type = (e.getAttribute('type') || 'text').toLowerCase();
  const inputs = {checkbox: 'checkbox', radio: 'radio', button: 'button', submit: 'button',
    reset: 'button', search: 'searchbox', number: 'spinbutton', range: 'slider',
    text: 'textbox', email: 'textbox', tel: 'textbox', url: 'textbox'};
  const implicit = {a: 'link', button: 'button', summary: 'button', select: 'combobox',
    textarea: 'textbox', input: inputs[type] || 'input'};
  const role = e.getAttribute('role') || implicit[tag] || tag;
  const plain = ['button','link','tab','menuitem','menuitemcheckbox','menuitemradio','option',
    'checkbox','radio','switch'].includes(role) && !e.matches('input,select,textarea,[contenteditable]')
    && !e.querySelector('input,select,textarea,[contenteditable]');
  const wrap = e.labels && e.labels[0];
  const label = wrap && !wrap.querySelector('textarea,select,[contenteditable]') ? wrap.innerText : '';
  const caption = tag === 'input' && ['button','submit','reset'].includes(type) ? e.value : '';
  const text = e.getAttribute('aria-label') || label || caption || e.getAttribute('placeholder')
    || (plain ? e.innerText : '') || e.getAttribute('title') || '';
  const out = {role: role, label: text.trim().replace(/\s+/g, ' ')};
  for (const a of ['id', 'data-testid', 'name'])
    if (e.getAttribute(a)) out[a] = e.getAttribute(a).slice(0, 60);
  return out; })"""


# Text inside editable areas is someone's draft. Collected only so it can be removed from output;
# the page is never changed, because clearing a field could trigger an autosave.
_DRAFTS = """() => [...document.querySelectorAll('[contenteditable]:not([contenteditable=false])')]
 .flatMap(e => { const walk = document.createTreeWalker(e, NodeFilter.SHOW_TEXT), out = [e.innerText];
   while (walk.nextNode()) out.push(walk.currentNode.textContent); return out; })
 .flatMap(t => t.split('\\n')).map(t => t.trim().replace(/\\s+/g, ' '))"""


def drafts(page):
    # ponytail: fragments under 3 characters stay, or redaction would eat ordinary labels
    return sorted({t for t in page.evaluate(_DRAFTS) if len(t) >= 3}, key=len, reverse=True)


def redact(text, fragments):
    for fragment in fragments:
        text = text.replace(fragment, "[typed]")
    return text


def elements(page, limit=40):
    hidden = drafts(page)
    found = page.evaluate(_ELEMENTS, limit)
    for e in found:
        e["label"] = redact(e["label"], hidden)
    return _clip(found, 60)


_BLOCK_FRAMES = ("recaptcha/api2", "recaptcha/enterprise", "hcaptcha.com",
                 "challenges.cloudflare.com", "arkoselabs", "funcaptcha", "captcha-delivery",
                 "geetest", "px-captcha", "awswaf")
_BLOCK_TITLES = ("just a moment", "attention required", "verify you are human", "access denied",
                 "has been denied", "are you a robot", "are you human")


def guard(page):
    """Stop at a CAPTCHA or bot block. A heuristic: if a person would see one, stop regardless."""
    reason = None
    if any(t in page.title().lower() for t in _BLOCK_TITLES):
        reason = "bot-block page title"
    if page.locator("#px-captcha").count():
        reason = "challenge element"
    for frame in page.frames:  # includes nested frames
        url = frame.url.lower()
        if frame == page.main_frame or "size=invisible" in url:
            continue
        if any(s in url for s in _BLOCK_FRAMES) and frame.frame_element().is_visible():
            reason = "CAPTCHA frame"
    if reason:
        raise Stop(NEEDS_PERSON, error="CAPTCHA or bot block: a person must handle it",
                   reason=reason, url=scrub_url(page.url))


def _guard_current():
    page = _run.get("page")
    if page is not None:
        guard(page)


def parser(profile=None, **kwargs):
    p = argparse.ArgumentParser(**kwargs)
    p.add_argument("--profile", default=profile, help="saved login profile to use")
    p.add_argument("--headless", action="store_true")
    p.add_argument("--confirm", metavar="CODE", help="approval code from the preview")
    p.add_argument("--verbose", action="store_true", help="log more detail to the run log")
    p.add_argument("--timeout", type=float, default=15, help="seconds per browser step")
    return p


def _first_line(error):
    lines = str(error).strip().splitlines()
    return _clip(lines[0] if lines else type(error).__name__)


def _failure(page, error):
    report = {"ok": False, "error": _first_line(error)}
    if page is None:
        return report
    with contextlib.suppress(Exception):
        report["url"] = scrub_url(page.url)
    if _run["quiet_report"]:  # a credential was used: no page contents, no picture
        return report
    with contextlib.suppress(Exception):
        report["elements"] = elements(page)
    if PRIVATE:
        with contextlib.suppress(Exception):
            shot = _run_file(".png")
            page.screenshot(path=str(shot), timeout=5000)
            os.chmod(str(shot), 0o600)
            report["screenshot"] = str(shot)
    # keep the line short: drop elements from the end until it fits
    while len(_line(report)) > 4 * MAX_LINE and report.get("elements"):
        report["elements"].pop()
    return report


@contextlib.contextmanager
def session(args, url):
    """Open installed Chrome and yield a page. Always ends with exactly one JSON line."""
    _run.update(args=args, verbose=args.verbose)
    page = closer = pw = None
    out, code = {}, OK
    try:
        try:
            if PRIVATE:
                os.umask(0o077)
                purge_runs()
            if args.profile:
                if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.profile):
                    raise Stop(FAILED, error="invalid profile name")
                if not PRIVATE:
                    raise Stop(NEEDS_PERSON, error="saved logins are unavailable on this system")
            if urlsplit(url).scheme not in ("http", "https"):
                raise Stop(FAILED, error="only http and https addresses can be opened")
            from playwright.sync_api import sync_playwright
            pw = sync_playwright().start()
            if args.profile:
                context = pw.chromium.launch_persistent_context(
                    str(private_dir(HOME / "profiles" / args.profile)),
                    channel="chrome", headless=args.headless, chromium_sandbox=True)
                closer = context
                page = context.pages[0] if context.pages else context.new_page()
            else:
                closer = pw.chromium.launch(channel="chrome", headless=args.headless,
                                            chromium_sandbox=True)
                page = closer.new_page()
            _run["page"] = page
            page.set_default_timeout(args.timeout * 1000)
            log("open " + url)
            if args.verbose:
                page.on("framenavigated", lambda f: log("navigated " + f.url))
            response = page.goto(url)
            guard(page)
            if response is not None and response.status >= 400:
                kind = NEEDS_PERSON if response.status in (401, 403, 429) else FAILED
                raise Stop(kind, error="the page returned HTTP %d" % response.status,
                           url=scrub_url(page.url))
            yield page
            guard(page)
            out, code = _final()
        except Stop as e:
            out, code = _clip_report(dict(e.report, ok=False)), e.code
        except SystemExit:
            out, code = {"ok": False, "error": "the script called exit inside the session"}, FAILED
        except (Exception, KeyboardInterrupt) as e:
            code = FAILED
            if page is not None:
                try:
                    guard(page)
                except Stop as blocked:
                    out, code = dict(blocked.report, ok=False), blocked.code
                except Exception:
                    pass
            if code == FAILED:
                out = _failure(page, e)
    finally:
        for thing, method in ((closer, "close"), (pw, "stop")):
            if thing is not None:
                with contextlib.suppress(Exception):
                    getattr(thing, method)()
    if code != OK and _run["acted"]:
        out["warning"] = "an irreversible step may have happened; don't rerun until you know"
    print(_line(out), flush=True)
    _reset()
    # Exiting here also stops any code after the `with` block from printing or acting.
    sys.exit(code)


def _clip_report(report):
    # The preview must stay complete enough to approve, so it gets a larger bound.
    return {k: (_clean(v) if k in ("preview", "code") else _clip(v)) for k, v in report.items()}


def ensure_logged_in(page, args, locator, wait=100):
    """Return if `locator` (shown only when signed in) appears; otherwise wait for a PERSON.

    Never types anything. `wait` is seconds; keep it under the shell's time limit.
    """
    try:
        locator.first.wait_for(state="visible", timeout=3000)
        return
    except Exception:
        guard(page)
    if not args.profile:
        raise Stop(FAILED, error="a sign-in script needs a --profile")
    if args.headless:
        raise Stop(NEEDS_PERSON, error="sign-in needed: run again without --headless and sign in",
                   url=scrub_url(page.url))
    log("waiting for a person to sign in")
    page.bring_to_front()
    try:
        locator.first.wait_for(state="visible", timeout=wait * 1000)
        guard(page)
    except Stop:
        raise
    except Exception:
        raise Stop(NEEDS_PERSON, error="not signed in yet: run again and sign in in the window",
                   url=scrub_url(page.url))


_LOCAL = re.compile(r"^(localhost|127\.0\.0\.1|::1|.+\.localhost|.+\.test)$")


def test_credential(page, env_name):
    """A made-up value from an environment variable, for LOCAL TEST PAGES ONLY.

    Real-account credentials are deliberately unsupported: the user signs in themselves.
    """
    host = urlsplit(page.url).hostname or ""
    if not _LOCAL.match(host):
        raise Stop(NEEDS_PERSON, error="test credentials work on local test pages only")
    if env_name not in active_override(script_path()).get("test_credentials", []):
        raise Stop(NEEDS_APPROVAL, error="no active override for this test credential")
    value = os.environ.get(env_name)
    if not value:
        raise Stop(FAILED, error="environment variable %s is not set" % env_name)
    _run["secrets"].append(value)
    _run["quiet_report"] = True
    return value
