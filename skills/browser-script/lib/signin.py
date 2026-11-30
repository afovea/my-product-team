"""Open a window on a saved profile so the user can sign in (or clear a CAPTCHA) themselves.

Usage: signin.py URL --profile NAME [--wait SECONDS]
It types nothing and reads nothing from the page. It ends when the user closes the window.
"""
import json
import sys
import time

import browserkit as bk


def main():
    p = bk.parser(description=__doc__)
    p.add_argument("url")
    p.add_argument("--wait", type=int, default=100, help="seconds to leave the window open")
    args = p.parse_args()
    if not bk.PRIVATE or args.headless or not args.profile \
            or not bk.re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", args.profile) \
            or bk.urlsplit(args.url).scheme not in ("http", "https"):
        print(json.dumps({"ok": False, "error": "needs a web address, a valid --profile, a visible "
                          "window and a system with private files (not Windows)"}))
        return bk.FAILED
    from playwright.sync_api import sync_playwright
    bk.os.umask(0o077)
    closed_by_user = False
    try:
        with sync_playwright() as pw:
            context = pw.chromium.launch_persistent_context(
                str(bk.private_dir(bk.HOME / "profiles" / args.profile)),
                channel="chrome", headless=False, chromium_sandbox=True)
            page = context.pages[0] if context.pages else context.new_page()
            page.goto(args.url)
            end = time.time() + args.wait
            while time.time() < end and not closed_by_user:
                try:
                    context.pages[0].wait_for_timeout(500)
                except Exception:
                    closed_by_user = True
            if not closed_by_user:
                context.close()
    except Exception as e:
        print(json.dumps({"ok": False, "error": bk._first_line(e)}))
        return bk.FAILED
    print(json.dumps({"ok": closed_by_user, "closed_by": "user" if closed_by_user else "time limit",
                      "note": "sign-in isn't verified: run the script to check"}))
    return bk.OK if closed_by_user else bk.NEEDS_PERSON


if __name__ == "__main__":
    sys.exit(main())
