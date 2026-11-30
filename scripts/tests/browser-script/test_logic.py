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
        self.assertEqual(bk._run["acted"], True)
        again = self.send(["a", "b"], self.new_run("--confirm", code))
        self.assertEqual(self.sent, ["a", "b"])
        self.assertEqual([r["skipped"] for r in again], ["done", "done"])

    def test_changed_preview_alone_needs_new_approval(self):
        first = self.stopped(bk.confirm, self.new_run(), "pay", "5 to A").report["code"]
        args = self.new_run("--confirm", first)
        self.assertEqual(self.stopped(bk.confirm, args, "pay", "500 to A").code, bk.NEEDS_APPROVAL)

    def test_changed_arguments_or_script_need_new_approval(self):
        code = self.code_for(["a"])
        args = self.new_run("--other", "1", "--confirm", code)
        self.assertEqual(self.stopped(self.send, ["a"], args).code, bk.NEEDS_APPROVAL)
        self.script.write_text(SCRIPT + "y = 2\n")
        args = self.new_run("--confirm", code)
        self.assertEqual(self.stopped(self.send, ["a"], args).code, bk.NEEDS_APPROVAL)
        self.assertEqual(self.sent, [])

    def test_an_approval_code_works_once(self):
        first = self.stopped(bk.confirm, self.new_run(), "pay", "5 to A").report["code"]
        bk.confirm(self.new_run("--confirm", first), "pay", "5 to A")
        e = self.stopped(bk.confirm, self.new_run("--confirm", first), "pay", "5 to A")
        self.assertEqual((e.code, e.report["approved_before"]), (bk.NEEDS_APPROVAL, 1))
        self.assertNotEqual(e.report["code"], first)

    def test_preview_is_shown_in_full_or_not_approvable(self):
        items = ["item %d " % i + "x" * 100 for i in range(80)]
        e = self.stopped(bk.confirm, self.new_run(), "send", items)
        self.assertEqual(bk._clip_report(e.report)["preview"], items)
        long = "Pay " + "x" * 300 + " AMOUNT=9999 to B"
        self.assertEqual(self.stopped(bk.confirm, self.new_run(), "pay", long).report["preview"], long)
        for bad in (["x" * 30000], "delete https://x.test/item?id=1", {1, 2}):
            e = self.stopped(bk.confirm, self.new_run(), "send", bad)
            self.assertEqual((e.code, "code" in e.report), (bk.FAILED, False))

    def test_renaming_the_script_forgets_nothing(self):
        self.send(["a"], self.new_run("--confirm", self.code_for(["a"])))
        self.script = self.script.rename(self.script.with_name("send2.py"))
        result = self.send(["a"], self.new_run())
        self.assertEqual(self.sent, ["a"])
        # skipped, but never reported as success: it may be an unrelated script
        self.assertEqual((result[0]["ok"], result[0]["recorded_by"]), (False, "send"))
        bk.check("script's own check", True)
        bk.emit()
        self.assertEqual(bk._final()[1], bk.CHECK_FAILED)

    def test_attempt_is_recorded_before_acting_and_false_is_unclear(self):
        code = self.stopped(bk.batch, ["a"], None, args=self.new_run(), action="send", key=str,
                            preview=str).report["code"]
        seen = []
        ledger = bk.HOME / "ledger" / "actions.json"
        def act(item):
            seen.append(json.loads(ledger.read_text())["send"][item])
            return False
        self.stopped(bk.batch, ["a"], act, args=self.new_run("--confirm", code), action="send",
                     key=str, preview=str)
        self.assertEqual((seen[0]["state"], json.loads(ledger.read_text())["send"]["a"]["state"]),
                         ("attempting", "unclear"))

    def test_next_preview_names_unclear_and_other_action_records(self):
        code = self.code_for(["a", "b"])
        self.stopped(self.send, ["a", "b"], self.new_run("--confirm", code), fail="a")
        report = self.stopped(self.send, ["a", "b"], self.new_run()).report
        self.assertEqual(report["still_unclear"], ["a"])
        report = self.stopped(bk.batch, ["a"], None, args=self.new_run(), action="send digest",
                              key=str, preview=str).report
        self.assertEqual(report["recorded_under_another_action"], ["a"])

    def test_a_block_or_dead_page_during_a_batch_keeps_the_item(self):
        real = bk._guard_current
        self.addCleanup(setattr, bk, "_guard_current", real)
        for item, after, want in (("a", bk.Stop(bk.NEEDS_PERSON, error="block"), bk.NEEDS_PERSON),
                                  ("b", RuntimeError("page closed"), bk.FAILED)):
            code = self.code_for([item])
            calls = []
            def guard():
                calls.append(1)
                if len(calls) > 1:
                    raise after
            bk._guard_current = guard
            e = self.stopped(self.send, [item], self.new_run("--confirm", code))
            self.assertEqual((e.code, e.report["item"]), (want, item))
            bk._guard_current = real

    def test_a_real_library_change_ends_overrides(self):
        lib = Path(self.tmp.name) / "lib"
        lib.mkdir()
        (lib / "browserkit.py").write_text("one")
        self.addCleanup(setattr, bk, "__file__", bk.__file__)
        bk.__file__ = str(lib / "browserkit.py")
        bk.approve(self.script, {"send": 1})
        self.assertTrue(bk.active_override(self.script))
        (lib / "browserkit.py").write_text("two")
        self.assertFalse(bk.active_override(self.script))

    def test_same_name_copy_and_local_imports_get_no_override(self):
        bk.approve(self.script, {"send": 1})
        other = Path(self.tmp.name) / "elsewhere"
        other.mkdir()
        (other / "send.py").write_text(self.script.read_text())
        self.assertFalse(bk.active_override(other / "send.py"))
        # an import that becomes local later, with the script itself unchanged
        self.script.write_text(self.script.read_text() + "import helper\n")
        bk.approve(self.script, {"send": 1})
        self.assertTrue(bk.active_override(self.script))
        (self.script.parent / "helper.py").write_text("")
        self.assertFalse(bk.active_override(self.script))
        with self.assertRaises(ValueError):
            bk.approve(self.script, {"send": 1})
        self.assertFalse(bk.active_override(self.script))

    def test_unclear_result_stops_and_is_not_repeated(self):
        code = self.code_for(["a", "b", "c"])
        e = self.stopped(self.send, ["a", "b", "c"], self.new_run("--confirm", code), fail="b")
        self.assertEqual((e.code, self.sent), (bk.FAILED, ["a"]))
        rest = self.stopped(self.send, ["a", "b", "c"], self.new_run()).report
        self.assertEqual(rest["preview"], ["c"])

    def test_interrupted_item_is_not_repeated(self):
        bk.write_private(bk.HOME / "ledger" / "actions.json", json.dumps({"send": {"a": {"state": "attempting", "script": "send"}}}))
        result = self.send(["a"], self.new_run())
        self.assertEqual((self.sent, result[0]["ok"]), ([], False))

    def test_second_run_is_locked_out(self):
        bk.write_private(bk.HOME / "ledger" / "actions.lock", "")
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

    def test_listing_never_hides_an_override(self):
        import contextlib, io, bs
        scripts = bk.HOME / "scripts"
        scripts.mkdir(parents=True)
        long = scripts / "long.py"
        long.write_text(SCRIPT.replace("fake sender", "d" * 500).replace("sends fake", "s" * 500))
        bk.approve(long, {"send": 50})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            bs.listing()
        self.assertIn("overrides [active]: standing 'send' up to 50 per run", out.getvalue())

    def test_read_only_batch_carries_on_and_returns_full_data(self):
        result = bk.batch([1, 0, 2], lambda n: 1 / n)
        self.assertEqual([r["ok"] for r in result], [True, False, True])
        rows = ["https://x.test/a?id=%d" % i for i in range(120)] + ["y" * 500]
        self.assertEqual(bk.batch(["a"], lambda _: rows)[0]["result"], rows)

    def test_output_line_stays_bounded(self):
        for i in range(60):
            bk.check("long failed check %d " % i + "z" * 200, False)
        bk.emit(n=1)
        self.assertLessEqual(len(bk._line(bk._final()[0])), bk.MAX_LINE)

    def test_urls_and_secrets_are_scrubbed_everywhere(self):
        self.assertEqual(bk.scrub("at https://u:p@x.test/a?token=1#f now"),
                         "at https://x.test/a now")
        self.assertEqual(bk.scrub("HTTPS://x.test/a?t=1 wss://x.test/s?t=2"),
                         "https://x.test/a wss://x.test/s")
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
                    '- \'textbox "Card: last four"\': quoted-leak\n'
                    '- \'textbox "Note #1: key" [disabled]\': hash-leak\n'
                    '- \'combobox "Plan: choose"\':\n  - option "child-leak"\n'
                    '- button "Go"')
        out = "\n".join(recon.tidy(snapshot))
        self.assertIn('- textbox "Card: last four"', out)
        for private in ("private-typed-value", "private-note-text", "chosen-one", "link-secret",
                        "quoted-leak", "hash-leak", "child-leak"):
            self.assertNotIn(private, out)
        self.assertIn('- button "Go"', out)


if __name__ == "__main__":
    unittest.main()
