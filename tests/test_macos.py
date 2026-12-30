"""Round trips for Rust -> Python v1 deltas. Only synthetic identifiers."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from codex_ccm.macos import Ledger, read_index, recent_masks, state_dir


class JournalTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.root = self.home / "ccm-macos"
        self.root.mkdir()
        self.path = self.root / "thread.usage.jsonl"

    def test_select_per_thread_without_migrating_legacy_data(self):
        old = self.home / "ccm"
        old.mkdir()
        (old / "thread.json").write_text("[]")
        with patch("sys.platform", "darwin"):
            self.assertEqual(state_dir(self.home, "thread"), old)
            self.assertEqual(state_dir(self.home, "other"), self.root)
            (self.root / "thread.off").touch()
            self.assertEqual(state_dir(self.home, "thread"), self.root)
        with patch("sys.platform", "win32"):
            self.assertEqual(state_dir(self.home, "thread"), old)
        self.assertEqual(read_index(old / "thread.json"), [])

    def record(self, **data):
        with self.path.open("a") as f:
            print(
                json.dumps(
                    {"schema": 1, "reset": False, "remove": [], "put": {}, **data}
                ),
                file=f,
            )

    def test_incomplete_index_cannot_approve_a_stale_choice(self):
        self.record(keep=0, base=1, rows=[], version=13, used=2, input=2, cached=0)
        with self.path.open("ab") as stream:
            stream.write(b'{"schema":1,"keep":0}')
        with self.assertRaises(ValueError):
            read_index(self.path)

    def test_partial_tail_and_resume(self):
        self.record(id="a", reset=True, put={"read": [100, 40, 1]})
        self.record(id="b", put={"read": [100, None, None]})
        self.record(id="c")
        self.record(id="d", remove=["read"])
        self.record(id="e", put={"new": [100, 80, None]})
        with self.path.open("ab") as f:
            f.write(b'{"schema":1, "id":"partial"')
        self.assertEqual(recent_masks(self.path), [set(), set(), {"read"}, {"read"}])
        ledger = Ledger(self.path)
        self.assertEqual(ledger.get("a")["shortened"], {"read": (100, 40)})
        self.assertEqual(ledger.get("a")["focused"], {"read": 1})
        previous = ledger.get("b")["hidden"]
        self.assertIs(previous, ledger.get("c")["hidden"])
        self.assertEqual(ledger.get("e")["hidden"], {})
        self.assertEqual(previous, {"read": 100})
        self.assertEqual(ledger.get("a")["focused"], {"read": 1})
        self.assertEqual(ledger.get("d")["focused"], {})
        self.assertIsNone(ledger.get("partial"))

    def test_rotated_segment_and_recovery(self):
        self.record(id="old", reset=True, put={"a": [4, None, None]})
        self.path.rename(self.path.with_name("thread.previous.jsonl"))
        self.record(id="new", reset=True, put={"b": [19, None, None]})
        with self.path.open("ab") as f:
            f.write(b"bad\n")
        self.record(id="orphan", put={"c": [94, None, None]})
        self.record(id="repaired", reset=True)
        ledger = Ledger(self.path)
        self.assertEqual(ledger.get("old")["hidden"], {"a": 4})
        self.assertEqual(ledger.get("new")["hidden"], {"b": 19})
        self.assertIsNone(ledger.get("orphan"))
        self.assertEqual(ledger.get("repaired")["hidden"], {})

    def test_index_after_append_and_compaction(self):
        def step(keep, base, *rows):
            self.record(
                keep=keep,
                base=base,
                rows=rows,
                version=13,
                used=781,
                cached=23,
                input=99,
            )

        step(0, 200, ["one", 34, False, 0, None, None], ["two", 6000, False, 50, 40, 4])
        step(2, 240, ["three", 72, True, 190, None, None])
        v = read_index(self.path)
        self.assertEqual(
            v["rows"],
            [
                ["one", 34, False, 240],
                ["two", 6000, False, 190],
                ["three", 72, True, 50],
            ],
        )
        self.assertEqual(v["shortened"], {"two": [6000, 40]})
        self.assertEqual(v["focused"], {"two": 4})
        step(0, 40, ["four", 30, False, 0, None, None])
        self.assertEqual(read_index(self.path)["rows"], [["four", 30, False, 40]])
        step(3, 240)
        with self.assertRaises(ValueError):
            read_index(self.path)
