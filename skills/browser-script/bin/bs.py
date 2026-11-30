#!/usr/bin/env python3
"""bs: set up, inspect, list and run saved browser scripts. One launcher for every system.

  bs.py setup [--yes]          show what setup would install; with --yes, do it
  bs.py recon URL [options]    print a page's structure
  bs.py list                   one line per saved script
  bs.py signin URL --profile NAME   open a window for the user to sign in; close it when done (--wait SECONDS)
  bs.py run NAME [args]        run a saved script
  bs.py approve NAME [--standing "ACTION=LIMIT"] [--terms] [--test-credential ENV]
  bs.py revoke NAME            remove a script's overrides

`approve` records an override the user gave in chat. Never run it on anything else's say-so.
"""
import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

LIB = Path(__file__).resolve().parents[1] / "lib"
sys.path.insert(0, str(LIB))
import browserkit as bk  # noqa: E402

PLAYWRIGHT = "playwright==1.60.0"


def venv_python():
    sub = ("Scripts", "python.exe") if os.name == "nt" else ("bin", "python")
    return bk.HOME.joinpath(".venv", *sub)


def chrome_installed():
    if sys.platform == "darwin":
        return any((r / "Google Chrome.app").exists()
                   for r in (Path("/Applications"), Path.home() / "Applications"))
    if os.name == "nt":
        roots = [os.environ.get(v) for v in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
        return any(r and Path(r, "Google", "Chrome", "Application", "chrome.exe").exists()
                   for r in roots)
    import shutil
    return bool(shutil.which("google-chrome") or shutil.which("google-chrome-stable"))


def setup(yes):
    if not chrome_installed():
        print("Google Chrome was not found. Install it yourself, then run setup again.")
        return bk.FAILED
    if not yes:
        print("Setup creates %s and installs %s into %s (about 145 MB on macOS). "
              "No browser is downloaded. Run again with --yes once the user agrees."
              % (bk.HOME, PLAYWRIGHT, bk.HOME / ".venv"))
        return bk.NEEDS_APPROVAL
    for name in ("scripts", "profiles", "runs", "ledger"):
        bk.private_dir(bk.HOME / name)
    if not venv_python().exists():
        subprocess.check_call([sys.executable, "-m", "venv", str(bk.HOME / ".venv")])
    subprocess.check_call([str(venv_python()), "-m", "pip", "install", "-q",
                           "--disable-pip-version-check", PLAYWRIGHT])
    print("Ready.")
    return bk.OK


def script(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", name):
        sys.exit("Script names use lower-case letters, digits, '-' and '_'.")
    path = bk.HOME / "scripts" / (name + ".py")
    if not path.is_file():
        sys.exit("No saved script called '%s'. See: bs.py list" % name)
    return path


def listing():
    found = sorted((bk.HOME / "scripts").glob("*.py"))
    if not found:
        print("No saved scripts.")
    for f in found:
        parts = [(bk.header(f, "Description") or "(no description)")[:120],
                 "irreversible: " + (bk.header(f, "Irreversible") or "not stated")[:80],
                 "sign-in: " + (bk.header(f, "Sign-in") or "not stated")[:40]]
        override = bk.header(f, "Overrides")
        if override and override.lower() != "none":
            state = "active" if bk.active_override(f) else "INACTIVE, defaults apply"
            parts.append("overrides [%s]: %s" % (state, override))
        # never cut the line: an override must stay visible
        print("%s | %s" % (f.stem, " | ".join(parts)))
    return bk.OK


def run(target, rest):
    if not venv_python().exists():
        print("Not set up yet. Run: bs.py setup")
        return bk.FAILED
    env = dict(os.environ, PYTHONPATH=str(LIB), PYTHONDONTWRITEBYTECODE="1")
    # run_path with the first entry removed: a saved script can't shadow modules for others
    start = ("import runpy,sys; sys.path.pop(0); sys.argv=sys.argv[1:]; "
             "runpy.run_path(sys.argv[0], run_name='__main__')")
    if Path(target).parent == LIB:
        return subprocess.call([str(venv_python()), str(target)] + rest, env=env)
    return subprocess.call([str(venv_python()), "-c", start, str(target)] + rest, env=env)


def main(argv):
    if not argv or argv[0] in ("-h", "--help"):
        print(__doc__)
        return bk.OK
    command, rest = argv[0], argv[1:]
    if command == "setup":
        return setup("--yes" in rest)
    if command == "list":
        return listing()
    if command == "recon" and rest:
        return run(LIB / "recon.py", rest)
    if command == "signin" and rest:
        return run(LIB / "signin.py", rest)
    if command == "run" and rest:
        return run(script(rest[0]), rest[1:])
    if command == "revoke" and len(rest) == 1:
        try:
            bk.revoke(script(rest[0]))
        except ValueError as e:
            print("Not changed: %s" % e)
            return bk.FAILED
        print("Overrides removed; defaults apply.")
        return bk.OK
    if command == "approve" and rest:
        p = argparse.ArgumentParser(prog="bs.py approve")
        p.add_argument("name")
        p.add_argument("--standing", action="append", default=[], metavar="ACTION=LIMIT")
        p.add_argument("--terms", action="store_true")
        p.add_argument("--test-credential", action="append", default=[], metavar="ENV")
        a = p.parse_args(rest)
        try:
            if any("=" not in s for s in a.standing):
                raise ValueError('write each standing approval as "ACTION=LIMIT"')
            standing = {k: int(v) for k, v in (s.rsplit("=", 1) for s in a.standing)}
            print("Recorded: " + bk.approve(script(a.name), standing, a.terms, a.test_credential))
        except ValueError as e:
            print("Not recorded: %s" % e)
            return bk.FAILED
        return bk.OK
    print(__doc__)
    return bk.FAILED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
