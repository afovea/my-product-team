"""Safeguard logic. Standard library only: no browser, so CI can run it.

  python3 scripts/tests/browser-script/test_logic.py
"""
import json
import os
import sys
import tempfile
import time
import unittest
from argparse import Namespace
from pathlib import Path

SKILL = Path(__file__).resolve().parents[3] / "skills" / "browser-script"
sys.path[:0] = [str(SKILL / "lib"), str(SKILL / "bin")]
sys.dont_write_bytecode = True
import browserkit as bk  # noqa: E402
import recon  # noqa: E402

SCRIPT = '''"""
Description: fake sender
Irreversible: sends fake messages
Overrides: none
"""
x = 1
'''
SECRET = 'made-"up"\\secret'


@unittest.skipIf(os.name == "nt", "private records are disabled on Windows")
class Safeguards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        bk.HOME = Path(self.tmp.name) / "home"
        self.script = Path(self.tmp.name) / "send.py"
        self.script.write_text(SCRIPT)
        self.argv = sys.argv
        self.addCleanup(setattr, sys, "argv", self.argv)
        self.new_run()
        self.sent = []

    def new_run(self, *argv):
        bk._reset()
        bk._run["script"] = str(self.script)
        sys.argv = [str(self.script)] + list(argv)
        return Namespace(confirm=argv[argv.index("--confirm") + 1] if "--confirm" in argv else None)

    def send(self, items, args, fail=None):
        def act(item):
            if item == fail:
                raise TimeoutError("no response")
            self.sent.append(item)
        return bk.batch(items, act, args=args, action="send", key=str, preview=str)

    def stopped(self, fn, *a, **k):
        with self.assertRaises(bk.Stop) as c:
            fn(*a, **k)
        return c.exception

    def code_for(self, items):
        e = self.stopped(self.send, items, self.new_run())
        self.assertEqual(e.code, bk.NEEDS_APPROVAL)
        return e.report["code"]

    def test_nothing_happens_without_approval(self):
        self.code_for(["a", "b"])
        self.assertEqual(self.sent, [])

    def test_approved_code_runs_and_never_repeats(self):
        code = self.code_for(["a", "b"])
        self.send(["a", "b"], self.new_run("--confirm", code))
        again = self.send(["a", "b"], self.new_run("--confirm", code))
        self.assertEqual(self.sent, ["a", "b"])
        self.assertEqual([r["skipped"] for r in again], ["done", "done"])

    def test_changed_preview_arguments_or_script_need_new_approval(self):
        code = self.code_for(["a"])
        for args, items in ((self.new_run("--confirm", code), ["a", "z"]),
                            (self.new_run("--other", "1", "--confirm", code), ["a"])):
            self.assertEqual(self.stopped(self.send, items, args).code, bk.NEEDS_APPROVAL)
        self.script.write_text(SCRIPT + "y = 2\n")
        self.assertEqual(self.stopped(self.send, ["a"], self.new_run("--confirm", code)).code,
                         bk.NEEDS_APPROVAL)
        self.assertEqual(self.sent, [])

    def test_unclear_result_stops_and_is_not_repeated(self):
        code = self.code_for(["a", "b", "c"])
        e = self.stopped(self.send, ["a", "b", "c"], self.new_run("--confirm", code), fail="b")
        self.assertEqual((e.code, self.sent), (bk.FAILED, ["a"]))
        rest = self.stopped(self.send, ["a", "b", "c"], self.new_run()).report
        self.assertEqual(rest["preview"], ["c"])

    def test_interrupted_item_is_not_repeated(self):
        bk.write_private(bk.HOME / "ledger" / "send.json", json.dumps({"send": {"a": "attempting"}}))
        result = self.send(["a"], self.new_run())
        self.assertEqual((self.sent, result[0]["ok"]), ([], False))

    def test_second_run_is_locked_out(self):
        bk.write_private(bk.HOME / "ledger" / "send.lock", "")
        self.assertEqual(self.stopped(self.send, ["a"], self.new_run()).code, bk.FAILED)

    def test_one_confirm_per_run(self):
        first = self.stopped(bk.confirm, self.new_run(), "pay", "one").report["code"]
        args = self.new_run("--confirm", first)
        bk.confirm(args, "pay", "one")
        self.assertEqual(self.stopped(bk.confirm, args, "pay", "two").code, bk.FAILED)

    def test_standing_limit_is_never_passed(self):
        bk.approve(self.script, {"send": 3})
        self.stopped(self.send, list("abcd"), self.new_run())
        self.assertEqual(self.sent, [])  # count known up front: stops before any
        args = self.new_run()
        for _ in range(3):
            bk.confirm(args, "send", "x")
        self.assertEqual(self.stopped(bk.confirm, args, "send", "x").report["already_used"], 3)

    def test_standing_covers_only_its_action(self):
        bk.approve(self.script, {"send": 3})
        self.assertEqual(self.stopped(bk.confirm, self.new_run(), "delete", "x").code,
                         bk.NEEDS_APPROVAL)

    def test_edit_copy_library_header_or_revoke_restore_defaults(self):
        line = bk.approve(self.script, {"send": 3})
        approved = self.script.read_text()
        self.assertTrue(bk.active_override(self.script))
        copy = self.script.with_name("copy.py")
        copy.write_text(approved)
        self.assertFalse(bk.active_override(copy))
        for changed in (approved + "y = 2\n", approved.replace(line, line.replace("3", "300")),
                        approved.replace("Overrides: " + line, "Overrides: none")):
            self.script.write_text(changed)
            self.assertFalse(bk.active_override(self.script))
        self.script.write_text(approved)
        real = bk.script_hash
        bk.script_hash = lambda p: "library changed"
        self.addCleanup(setattr, bk, "script_hash", real)
        self.assertFalse(bk.active_override(self.script))
        bk.script_hash = real
        bk.revoke(self.script)
        self.assertFalse(bk.active_override(self.script))

    def test_windows_refuses_irreversible_actions_and_overrides(self):
        bk.PRIVATE = False
        self.addCleanup(setattr, bk, "PRIVATE", True)
        self.assertEqual(self.stopped(self.send, ["a"], self.new_run()).code, bk.NEEDS_APPROVAL)
        self.assertEqual(self.stopped(bk.confirm, self.new_run(), "send", "x").code,
                         bk.NEEDS_APPROVAL)
        with self.assertRaises(ValueError):
            bk.approve(self.script, {"send": 1})
        bk.log("nothing")
        bk.emit(big="x" * 5000)
        self.assertEqual(self.stopped(bk._final).code, bk.FAILED)
        self.assertFalse((bk.HOME / "runs").exists())

    def test_read_only_batch_carries_on(self):
        result = bk.batch([1, 0, 2], lambda n: 1 / n)
        self.assertEqual([r["ok"] for r in result], [True, False, True])

    def test_urls_and_secrets_are_scrubbed_everywhere(self):
        self.assertEqual(bk.scrub("at https://u:p@x.test/a?token=1#f now"),
                         "at https://x.test/a now")
        bk._run["secrets"].append(SECRET)
        bk.check("c", True)
        bk.emit(note="v " + SECRET, many=[SECRET] * 80)
        out, _ = bk._final()
        saved = json.loads(Path(out["saved"]).read_text())
        self.assertNotIn(SECRET, json.dumps([out["note"], saved["note"], saved["many"]]))
        self.assertEqual(saved["many"][0], "[secret]")
        bk.log("typed " + SECRET)
        self.assertNotIn(SECRET, bk._run["log"].read_text())

    def test_checks_decide_success(self):
        bk.emit(n=1)
        self.assertEqual(bk._final()[1], bk.CHECK_FAILED)  # no checks declared
        self.new_run()
        bk.check("four plans", False)
        bk.emit(n=1, ok=True)
        out, code = bk._final()
        self.assertEqual((out["ok"], out["failed_checks"], code), (False, ["four plans"], 4))
        self.new_run()
        bk.check("fine", True)
        bk.emit(n=1)
        self.assertEqual(bk._final(), ({"n": 1, "ok": True}, 0))

    def test_files_are_private_and_old_runs_purged(self):
        bk.log("hello")
        log = bk._run["log"]
        self.assertEqual((log.stat().st_mode & 0o777, log.parent.stat().st_mode & 0o777),
                         (0o600, 0o700))
        bk.write_private(bk.HOME / "ledger" / "keep.json", "{}")
        bk.purge_runs(now=time.time() + 15 * 86400)
        self.assertFalse(log.exists())
        self.assertTrue((bk.HOME / "ledger" / "keep.json").exists())

    def test_recon_drops_typed_values_and_queries(self):
        snapshot = ('- textbox "Search": private-typed-value\n'
                    '- textbox "Notes":\n  - text: private-note-text\n'
                    '- combobox [expanded]: chosen-one\n'
                    '- link "Next":\n  - /url: /next?token=link-secret\n'
                    '- button "Go"')
        out = "\n".join(recon.tidy(snapshot))
        for private in ("private-typed-value", "private-note-text", "chosen-one", "link-secret"):
            self.assertNotIn(private, out)
        self.assertIn('- button "Go"', out)


if __name__ == "__main__":
    unittest.main()
