"""Synthetic session fixtures only. No account or running app-server required."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from codex_ccm.planner import recent_masks

from codex_ccm.usage import calculate, describe_call, recent


class SessionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        tid = str(uuid4())
        self.env = dict(os.environ, CODEX_HOME=str(home), CODEX_THREAD_ID=tid)
        for key in ["CCM_REVISION", "CCM_LAST_TAG"]:
            self.env.pop(key, None)
        (home / "ccm").mkdir()
        (home / "config.toml").write_text("model_auto_compact_token_limit=350000")
        self.state = home / "ccm" / f"{tid}.json"
        self.state.write_text("[]")
        self.log = home / "sessions/2026/01/01" / f"rollout-demo-{tid}.jsonl"
        self.log.parent.mkdir(parents=True)
        self.index = self.state.with_suffix(".index")

    def record(self, kind, **payload):
        with self.log.open("a", encoding="utf-8") as file:
            print(
                json.dumps(
                    dict(timestamp="2026-01-01T10:00:00Z", type=kind, payload=payload)
                ),
                file=file,
            )

    def usage(self, rid, size, cached, output):
        self.record(
            "token_usage_record",
            response_id=rid,
            model="gpt-6.3-astra",
            usage=dict(
                input_tokens=size, cached_input_tokens=cached, output_tokens=output
            ),
        )

    def control(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "codex_ccm.blocks", *args],
            env=self.env,
            cwd=Path(__file__).resolve().parents[1],
            capture_output=True,
            encoding="utf-8",
            timeout=30,
        )

    def test_retire_checks_cache_horizon_and_protects_recent_and_failed_reads(self):
        rows = []
        for key in ("old", "failed", "late", "nested", "x", "y", "z"):
            output = (
                "Exit code: 1\n" if key == "failed" else "Exit code: 0\n"
            ) + " data" * 4000
            if key == "late":
                output += "\nProcess exited with code -9"
            if key == "nested":
                output += '\n{"exit_code":0,"sub":{"exit_code":7}}'
            self.record(
                "response_item",
                type="function_call",
                name="exec_command",
                arguments=json.dumps({"cmd": f"cat {key}.txt"}),
                call_id=key,
            )
            self.record(
                "response_item", type="function_call_output", output=output, call_id=key
            )
            rows.append([key, len(output), False, 5500])
        self.usage("one", 230000, 225000, 10)
        self.index.write_text(
            json.dumps(
                dict(version=11, rows=rows, input=230000, used=230000, cached=225000)
            )
        )
        for key in ("failed", "z"):
            self.assertNotEqual(self.control("retire", key).returncode, 0)
        for key in ("late", "nested"):
            self.assertIn("Keep approvals", self.control("hide", key).stderr)
        self.assertIn(
            "Keep the cache", self.control("hide", "old", "--steps", "47").stderr
        )
        self.assertIn("Keep cache", self.control("plan", "--steps", "47").stdout)
        dry = self.control("retire", "old", "--steps", "47", "--dry-run")
        self.assertEqual(dry.returncode, 0, dry.stderr)
        self.assertTrue(json.loads(dry.stdout)["defer"])
        refused = self.control("retire", "old", "--steps", "47")
        self.assertNotEqual(refused.returncode, 0)
        self.assertIn("Keep the cache", refused.stderr)
        self.assertEqual(json.loads(self.state.read_bytes()), [])
        accepted = self.control("retire", "old", "--steps", "1500")
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertEqual(json.loads(self.state.read_bytes()), ["old"])

    def test_adaptive_batch_respects_recall_cache_and_recent_reads(self):
        rows = []
        output = "Exit code: 0\n" + " data" * 1100
        for n in range(100):
            key = f"b{n}"
            if n in (63, 64):
                code = 'text((await tools.exec_command({cmd:"ccm-blocks.exe read a.py@1-80 b.py"})).output)'
                self.record(
                    "response_item",
                    type="custom_tool_call",
                    name="exec",
                    input=code if n == 63 else code + ";text(42)",
                    call_id=key,
                )
                self.record(
                    "response_item",
                    type="custom_tool_call_output",
                    output=[dict(type="input_text", text=output)],
                    call_id=key,
                )
            else:
                self.record(
                    "response_item",
                    type="function_call",
                    name="exec_command",
                    arguments=json.dumps({"cmd": f"cat b{1 if n == 99 else n}.txt"}),
                    call_id=key,
                )
                self.record(
                    "response_item",
                    type="function_call_output",
                    output=output,
                    call_id=key,
                )
            rows.append([key, len(output), False, 112000 - 1100 * n])
        self.record(
            "response_item",
            type="function_call_output",
            name="ccm_recall",
            output="Historical tool data only.\n[b65] match",
        )
        self.record(
            "response_item",
            type="function_call",
            name="exec_command",
            arguments=json.dumps({"cmd": "ccm-blocks.exe recall b66"}),
            call_id="lookup",
        )
        self.usage("one", 125000, 122000, 10)
        report = dict(version=12, rows=rows, input=125000, used=125000, cached=122000)
        self.index.write_text(json.dumps(report))
        plan = self.control("plan", "--steps", "120", "--all")
        self.assertEqual(plan.returncode, 0, plan.stderr)
        ids = next(
            line.split()[1:]
            for line in plan.stdout.splitlines()
            if line.startswith("Candidates ")
        )
        self.assertEqual(ids[-1], "b67")
        self.assertIn("b63", ids)
        self.assertFalse({"b64", "b65", "b66", "b68"} & set(ids))
        self.assertIn(
            "older, completed",
            self.control("retire", "b1", *ids, "--steps", "120").stderr,
        )
        for args in [(ids[:5], "120"), (ids, "2")]:
            result = self.control("retire", *args[0], "--steps", args[1], "--dry-run")
            self.assertTrue(json.loads(result.stdout)["defer"])
        self.assertEqual(json.loads(self.state.read_bytes()), [])
        action = self.control("retire", *ids, "--steps", "120")
        self.assertEqual(action.returncode, 0, action.stderr)
        self.assertEqual(set(json.loads(self.state.read_bytes())), set(ids))

    def test_short_plan_and_batched_ranges(self):
        self.index.write_text(
            json.dumps(dict(version=12, rows=[], input=35000, used=40000, cached=34000))
        )
        self.log.write_text("invalid history should not be scanned\n")
        self.assertIn("No review needed", self.control("plan").stdout)
        result = self.control(
            "read", "codex_ccm/blocks.py@3-4", "codex_ccm/planner.py@3-4"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count("--- "), 2)
        self.assertIn("3 import argparse", result.stdout)
        self.assertNotIn("5 import", result.stdout)
        self.assertNotEqual(self.control("read", str(self.log)).returncode, 0)

    def test_last_masks_span_chunks_and_ignore_a_partial_write(self):
        ledger = self.state.with_suffix(".usage.jsonl")
        with ledger.open("wb") as stream:
            for n in range(6):
                row = {
                    "hidden": [[str(n), 42]],
                    "padding": "x" * (80000 if n == 4 else 20),
                }
                stream.write(json.dumps(row).encode() + b"\n")
            stream.write(b'{"id":"\xd0')
        self.assertEqual(recent_masks(ledger), [{"5"}, {"4"}, {"3"}, {"2"}])

    def test_old_large_thread_is_listed_by_activity(self):
        for i in range(81):
            p = self.log.with_name(f"rollout-z{i}.jsonl")
            p.write_text('{"payload":{}}\n')
            os.utime(p, (1, 1))
        self.record("session_meta")
        with self.log.open("r+b") as f:
            f.truncate(129 * 1024**2)
        with (
            patch("codex_ccm.usage.HOME", self.state.parents[1]),
            patch.dict(os.environ, CODEX_THREAD_ID=""),
        ):
            self.assertEqual(recent()[0][1], self.log)

    def test_usage_deduplicates_requests_and_keeps_compaction_boundaries(self):
        self.record(
            "response_item",
            type="message",
            role="user",
            content=[{"type": "input_text", "text": "private fixture"}],
        )
        self.usage("one", 10000, 9200, 10)
        self.usage("one", 10000, 9200, 10)
        self.record("compacted")
        self.usage("two", 2000, 0, 20)
        result = calculate(self.log)
        self.assertEqual(result["total"]["cost"], 682000)
        self.assertEqual(
            (len(result["rows"]), result["compacts"], result["longest"]), (2, 1, 1)
        )
        self.assertIsNone(result["net"])
        self.assertNotIn("private fixture", json.dumps(result))

    def test_packaged_control_invocations_count_towards_overhead(self):
        for cmd in ("python -I -m codex_ccm.blocks plan", "ccm-blocks.exe plan"):
            self.assertEqual(
                describe_call({"name": "exec_command", "arguments": cmd}), "ccm"
            )
