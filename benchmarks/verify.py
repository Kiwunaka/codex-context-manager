"""Recompute the reported metrics from public counters. No I/O outside data/."""

import csv
from collections import Counter
from decimal import Decimal
from math import ceil
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"


def read(name):
    with (DATA / name).open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def credits(total, cached, output):
    if not (0 <= cached <= total and output >= 0):
        raise ValueError("Invalid token usage")
    return Decimal(200 * (total - cached) + 10 * cached + 1000 * output) / 1_000_000


def verify_development(version, variants):
    rows = read(f"{version}-development.csv")
    if version == "v13":
        assert {int(r["skill_count"]) for r in rows} == {509}
        for r in rows:
            expected_size = 6298 if r["variant"] == "v13" else 14370
            assert int(r["skill_tokens"]) == expected_size
            assert int(r["first_input"]) >= expected_size
            assert credits(
                *(int(r[k]) for k in ("input", "cached", "output"))
            ) == Decimal(r["credits"])
        probes = [r for r in rows if r["task"] == "catalog"]
        assert sorted(r["variant"] for r in probes) == ["v12", "v13"]
        for r in probes:
            assert int(r["quality"]) == int(r["total"]) == 11
        print(f"v13 all runs: {sum(Decimal(r['credits']) for r in rows):.5f} credits")
    trial = [r for r in rows if r["task"] != "catalog"]
    expected = {"long": 44, "short1": 10, "short2": 5}
    assert len(trial) == 15
    for task, count in expected.items():
        for variant in variants:
            runs = [r for r in trial if r["task"] == task and r["variant"] == variant]
            assert sorted(r["run"] for r in runs) == (
                ["1"] if task == "long" else ["1", "2"]
            )
            for r in runs:
                i, c, o = (int(r[k]) for k in ("input", "cached", "output"))
                assert i >= c >= 0 and credits(i, c, o) == Decimal(r["credits"])
                assert int(r["quality"]) == int(r["total"]) == count
                assert int(r["compactions"]) == int(task == "long" and variant == "off")
    for group in ("long", "short"):
        for variant in variants:
            runs = [
                r
                for r in trial
                if r["task"].startswith(group) and r["variant"] == variant
            ]
            avg = sum(Decimal(r["credits"]) for r in runs) / len(runs)
            sec = sum(Decimal(r["seconds"]) for r in runs) / len(runs)
            hit = (
                100
                * sum(int(r["cached"]) for r in runs)
                / sum(int(r["input"]) for r in runs)
            )
            if variant == "off":
                control = avg
            print(
                f"{version} {group} {variant} (n={len(runs)}): {avg:.3f} credits ({100 * (avg / control - 1):+.2f}%), {hit:.2f}% cached, {sec:.2f} s"
            )


def verify():
    if not __debug__:
        raise RuntimeError("Run without -O so validation stays enabled.")
    rows = read("v11.csv")
    assert [int(r["request"]) for r in rows] == list(range(1, 2001))
    billed = sum(
        credits(int(r["input"]), int(r["cached"]), int(r["output"])) for r in rows
    )

    def total(field):
        return sum(int(r[field]) for r in rows)

    i, c, o = map(total, ("input", "cached", "output"))
    assert (i, c, o) == (320985079, 319969120, 13963)
    assert credits(i, c, o) == billed == Decimal("3416.846")
    assert total("raw_tokens") == 658244 and total("compactions") == 0
    assert (
        max(int(r["input"]) for r in rows) == 230155
        and int(rows[-1]["input"]) == 191067
    )
    probes = [r for r in rows if r["task"] == "memory"]
    assert Counter(int(r["lag"]) for r in probes) == Counter(
        {d: 20 for d in (20, 100, 400, 1000, 1500)}
    )
    assert all(r["raw_correct"] == "1" for r in probes)
    assert [r["request"] for r in rows if r["raw_correct"] != "1"] == ["33"]
    assert all(r["reviewed_correct"] == "1" for r in rows)
    print(
        f"v11: {len(rows):,} requests, {total('compactions')} compactions, {100 * c / i:.3f}% cached, {billed} Standard credits"
    )
    print(
        f"Fresh {i - c:,} / cached {c:,} / output {o:,}. Memory {len(probes)}/100. Code 1899/1900 raw, 1900/1900 reviewed."
    )
    batches = read("v11-batches.csv")
    assert (
        [int(r["request"]) for r in rows if int(r["hidden"])]
        == [724, 1270, 1666, 1954]
        == [int(b["request"]) for b in batches]
    )
    assert total("hidden") == 1750
    for b in batches:
        n = int(b["request"])
        before = int(rows[n - 2]["input"])
        after = int(rows[n - 1]["input"])
        fresh = after - int(rows[n - 1]["cached"])
        assert b["blocks"] == rows[n - 1]["hidden"]
        saved = int(b["estimatedTokens"])
        assert ceil(19 * int(b["estimatedCold"]) / saved) == int(b["payback"])
        cold = ceil(19 * (before - saved) / saved)
        observed = ceil(19 * fresh / (before - after))
        print(
            f"#{n}: {before:,} -> {after:,}, {fresh:,} fresh. Payback in calls: prefix {b['payback']}, cold {cold}, observed proxy {observed}, available {len(rows) - n + 1}"
        )
    current = read("v11-development.csv")
    assert [(r["variant"], r["run"]) for r in current] == [
        ("off", "1"),
        ("v11.1", "1"),
        ("v11.2", "1"),
        ("v11.2", "2"),
        ("v11.1", "2"),
    ]
    baseline = Decimal(current[0]["credits"])
    for variant in ("off", "v11.1", "v11.2"):
        runs = [r for r in current if r["variant"] == variant]
        for r in runs:
            amount = credits(int(r["input"]), int(r["cached"]), int(r["output"]))
            assert amount == Decimal(r["credits"]), (variant, r["run"], amount)
            assert int(r["quality"]) == int(r["total"]) == 44
        avg = sum(Decimal(r["credits"]) for r in runs) / len(runs)
        sec = sum(Decimal(r["seconds"]) for r in runs) / len(runs)
        hit = (
            100
            * sum(int(r["cached"]) for r in runs)
            / sum(int(r["input"]) for r in runs)
        )
        print(
            f"550k {variant} (n={len(runs)}): {avg:.2f} credits ({100 * (avg / baseline - 1):+.2f}%), {hit:.2f}% cached, {sec:.1f} s"
        )
    verify_development("v12", ("off", "v11.2", "v12"))
    verify_development("v13", ("off", "v12", "v13"))
    tests = read("v10.csv")
    by_case = {(r["task"], r["variant"]): r for r in tests}
    assert len(by_case) == len(tests) == 9
    for task in ("long", "short1", "short2"):
        baseline = Decimal(by_case[task, "baseline"]["credits"])
        for variant in ("baseline", "v9", "v10"):
            r = by_case[task, variant]
            i, c, o = (int(r[k]) for k in ("input", "cached", "output"))
            amount = credits(i, c, o)
            assert amount == Decimal(r["credits"]), (task, variant, amount)
            assert (
                int(r["quality"])
                == int(r["total"])
                == dict(long=44, short1=10, short2=5)[task]
            )
            print(
                f"{task} {variant}: {amount} credits ({100 * (amount / baseline - 1):+.2f}%), {100 * c / i:.2f}% cached, {r['seconds']} s, {r['quality']}/{r['total']} tests"
            )


if __name__ == "__main__":
    verify()
