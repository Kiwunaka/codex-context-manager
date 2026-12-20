"""Shared cache forecasts for the agent and the native CCM panel."""

import json
import math
import re
from collections import deque
from statistics import median

from codex_ccm.usage import (
    content,
    describe_call,
    header_delta,
    lines,
    threshold_for,
    tokens,
)


def action_label(item):
    # Only expose generic labels. No paths, prompts, command lines or excerpts.
    command = item.get("input") or item.get("arguments") or ""
    name = item.get("name", "")
    if name in ("wait", "write_stdin"):
        return "Ожидание"
    if name == "apply_patch":
        return "Правка файла"
    for pattern, label in (
        (r"\b(?:blocks\.py|codex_ccm\.blocks|ccm-blocks\.exe)\b", "Управление CCM"),
        (r"\b(?:web__run|search_query)\b", "Поиск в интернете"),
        (r"\b(?:view_image|emitImage)\b", "Просмотр изображения"),
        (r"\b(?:pytest|vitest|npm test|cargo test)\b", "Запуск тестов"),
        (r"\b(?:npm run build|cargo build|dotnet build)\b", "Сборка"),
        (r"\b(?:rg|grep)(?:\.exe)?\b", "Поиск по файлам"),
        (r"\b(?:cat\.exe|head\.exe|tail\.exe|Get-Content|read_text)\b", "Чтение файла"),
        (r"\b(?:git status|git diff|git log)\b", "Проверка Git"),
        (r"\b(?:Get-ChildItem|ls\.exe)\b", "Список файлов"),
    ):
        if re.search(pattern, command, re.I):
            return label


def analyze(home, tid, report):
    rows = report["rows"]
    shortened = report.get("shortened", {})
    current = {r[0] for r in rows}
    ledger = home / "ccm" / (tid + ".usage.jsonl")
    last_masks = deque(
        (set(k for k, _ in r["hidden"]) for r in lines(ledger)), maxlen=4
    )
    cooling = any(a != b for a, b in zip(last_masks, list(last_masks)[1:]))
    before, annotations = {}, {}
    seen = {}
    requests = 0
    progress = deque(maxlen=16)
    last = None
    last_cached = 0
    base = None
    first_batch = 0
    reset_samples = []
    compact_outputs = []
    after_compact = False
    last_output = 0
    log = next((home / "sessions").glob(f"*/*/*/*-{tid}.jsonl"), None)
    for entry in lines(log) if log else ():
        kind = entry["type"]
        item = entry.get("payload") or {}
        if kind == "compacted":
            if last is not None:
                compact_outputs.append(last_output)
            after_compact = True
            last = None
            progress.clear()
            before.clear()
            annotations.clear()
            seen.clear()
        elif kind == "token_usage_record":
            requests += 1
            now = item["usage"]["input_tokens"]
            last_cached = item["usage"]["cached_input_tokens"]
            last_output = item["usage"]["output_tokens"]
            if base is None:
                base = max(0, now - first_batch)
            if after_compact:
                reset_samples.append(now)
                after_compact = False
            if last is not None and now > last:
                progress.append(now - last)
            last = now
        elif kind == "response_item" and item.get("call_id") in current:
            key = item["call_id"]
            ann = annotations.setdefault(key, {})
            if item.get("type") in ("function_call", "custom_tool_call"):
                ann["kind"] = describe_call(item)
                if item.get("name") == "exec_command":
                    try:
                        cmd = json.loads(item.get("arguments", "{}")).get("cmd", "")
                    except (ValueError, AttributeError):
                        cmd = ""
                    # Only plain read-only commands can retire a clipped excerpt.
                    ann["read_only"] = bool(
                        isinstance(cmd, str)
                        and re.fullmatch(
                            r"(?:cat|head|tail)(?:\.exe)? (?:-n [0-9]+ )?[\w./:\\-]+",
                            cmd,
                        )
                    )
                ann["label"] = action_label(item)
                if item.get("name") in (
                    "request_user_input",
                    "request_user_input_async",
                    "send_message_to_user_async",
                ):
                    ann["protected"] = True
            elif item.get("type") in (
                "function_call_output",
                "custom_tool_call_output",
            ):
                out = item.get("output")
                text = content(out)
                if isinstance(out, list) and any(
                    p.get("type") not in ("input_text", "output_text", "text")
                    for p in out
                ):
                    ann["protected"] = True
                if re.search(
                    r"(?im)^(?:process exited with code|exit code:?)\s*-?[1-9]\d*|^Traceback \(most recent call last\)",
                    text[:1200],
                ):
                    ann["protected"] = True
                if text:
                    ann["finished_read"] = bool(
                        ann.get("read_only")
                        and text.startswith(
                            (
                                "Script completed\nWall time ",
                                "Exit code: 0\n",
                                "Process exited with code 0\n",
                            )
                        )
                        and not re.search(
                            r"(?im)^\s*(?:error:(?!\s+[a-zA-Z_]\w*(?:\.\w+)*,\s*$)|failed (?!\s*=)|warning:|traceback |permission denied|access denied|fatal:|approval required|process running|script running|exit code:?\s*[1-9]|process exited with code [1-9])",
                            text,
                        )
                    )
                    ann["request"] = requests
                    if len(text) > 256:
                        if text in seen:
                            annotations[seen[text]]["duplicate"] = key
                        seen[text] = key
                    ann["length"] = len(text.encode())
                    ann["tokens"] = tokens(text)
                    if key in shortened:
                        original, kept = shortened[key]
                        header = header_delta(text)
                        ann["header_only"] = bool(
                            header and header[0] == original - kept
                        )
                        ann["tokens"] = (
                            header[1]
                            if ann["header_only"]
                            else round(ann["tokens"] * kept / max(1, original))
                        )
                    if base is None:
                        first_batch += ann["tokens"]
                if last is not None:
                    before[key] = last
    blocks = []
    v5 = report.get("version") in (5, 6, 7, 8, 9, 10, 11)
    total = last if v5 and last is not None else report["input"]
    used = total if v5 and last is not None else report["used"]
    cached = last_cached if v5 and last is not None else report["cached"]
    masked = any(r[2] for r in rows)
    visible = {r[0] for r in rows if not r[2]}
    recent = set([r[0] for r in rows if not r[2]][-3:])
    for n, (key, size, hidden, suffix) in enumerate(rows, 1):
        a = annotations.get(key, {})
        clipped = key in shortened and not a.get("header_only")
        estimate = a.get("length") != size or clipped
        count = (
            shortened[key][1] // 4
            if clipped
            else size // 4
            if estimate
            else a["tokens"]
        )
        gain = max(0, count - tokens(f"[CCM: output {key} hidden]"))
        prefix = before.get(key)
        # When masks already exist, old absolute offsets can describe a larger window.
        tail = max(0, min(total, suffix - max(0, used - total)))
        if not masked and prefix is not None and 0 < prefix <= total:
            tail = total - prefix
        blocks.append(
            dict(
                id=key,
                number=n,
                size=size,
                hidden=hidden,
                recent=key in recent,
                kind=a.get("kind", "tools"),
                label=a.get("label"),
                age=requests - a.get("request", requests),
                duplicate=a.get("duplicate") in visible,
                shortened=clipped,
                retirable=bool(
                    report.get("version") == 11
                    and a.get("finished_read")
                    and not a.get("protected")
                    and a.get("length") == size
                    and a.get("request", requests) < requests
                ),
                focused=key in report.get("focused", {}),
                protected=bool(a.get("protected")) or clipped,
                gain=gain,
                tail=tail,
                estimated=estimate,
            )
        )
    threshold = threshold_for(home)
    growth = round(median(progress)) if len(progress) >= 4 else None
    room = max(0, threshold - used) if threshold else None
    # Codex estimates unsampled items by byte size. The next preflight can
    # trigger sooner than the provider's final token count suggests.
    pending = report["used"] - report["input"]
    reserve = (
        max(0, pending - growth)
        if v5 and growth and report["input"] and not cooling
        else 0
    )
    horizon = (
        max(1, math.ceil((room - reserve) / growth))
        if growth and room is not None
        else None
    )
    reset = round(median(reset_samples[-3:])) if reset_samples else base
    compact_output = round(median(compact_outputs[-3:])) if compact_outputs else 0
    return dict(
        blocks=blocks,
        used=used,
        cached=cached,
        input=total,
        v5=v5,
        reset=reset,
        reserve=reserve,
        observed_reset=bool(reset_samples),
        compact_output=compact_output,
        horizon=horizon,
        growth=growth,
        cooling=cooling,
        threshold=threshold,
    )


def project(
    used, growth, limit, reset, compact_output, reserve, count, saved=0, lost=0
):
    """Warm-prefix scenario in Standard credits. Same growth, answer length and tools."""
    x = max(0, used - saved)
    compact = ordinary = 0
    resets = 0
    first = None
    for j in range(1, count + 1):
        next_input = x + growth
        warm = max(0, x - lost) if j == 1 else x
        charge = 10 * warm + 200 * (next_input - warm)
        if next_input + reserve >= limit:
            first = first or j
            resets += 1
            compact += charge + 1000 * compact_output
            x = reset
            ordinary += x * 200
        else:
            ordinary += charge
            x = next_input
    return dict(
        cost=(compact + ordinary) / 1e6,
        compact=compact / 1e6,
        resets=resets,
        first=first,
    )


def forecast(plan, keys, remaining=None):
    keys = set(keys)
    batch = [
        b
        for b in plan["blocks"]
        if b["id"] in keys and not b["hidden"] and not b["protected"]
    ]
    if not keys or len(batch) != len(keys):
        raise ValueError("Select visible text outputs only.")
    saved = sum(b["gain"] for b in batch)
    lost = max(0, batch[0]["tail"] - saved)
    steps = max(1, math.ceil(19 * lost / saved)) if saved and plan["input"] else None
    horizon = plan["horizon"]
    left = max(0, plan["used"] - saved)
    cold_steps = math.ceil(19 * left / saved) if steps else None
    reply = dict(
        saved=saved,
        left=left,
        lost=lost,
        steps=steps,
        coldSteps=cold_steps,
        horizon=horizon,
        estimated=any(b["estimated"] for b in batch),
        net=(saved * horizon - 19 * lost) / 1e5 if horizon and steps else None,
    )
    if not plan.get("v5"):
        return reply
    reply["net"] = None
    if not (
        steps and plan["growth"] and plan["threshold"] and plan["reset"] is not None
    ):
        return reply
    count = remaining if remaining is not None else max(2, min(100, 2 * (horizon or 1)))
    params = [
        plan["used"],
        plan["growth"],
        plan["threshold"],
        plan["reset"],
        plan["compact_output"],
        plan["reserve"],
        count,
    ]
    fixed = project(*params)
    changed = project(*params, saved, lost)
    reply.update(
        horizon_calls=count,
        without=fixed,
        with_edit=changed,
        net=fixed["cost"] - changed["cost"],
        model=params[:6],
        observed=plan["observed_reset"],
    )
    return reply


def choose_batch(plan, eligible, remaining, *, protect_next=False):
    """Evaluate every eligible suffix against the no-edit future, not just the largest set."""
    if (
        plan["cooling"]
        or not plan.get("v5")
        or not plan["growth"]
        or not plan["threshold"]
        or not remaining
    ):
        return None
    allowed = set(eligible)
    keys = [
        b["id"]
        for b in plan["blocks"]
        if b["id"] in allowed
        and not (b["hidden"] or b["recent"] or b["protected"] or b["estimated"])
        and b["gain"] > 0
    ][-100:]
    best = None
    for i in range(len(keys)):
        f = forecast(plan, keys[i:], remaining)
        if f["net"] is None:
            continue
        urgent = (
            protect_next and f["without"]["first"] == 1 and f["with_edit"]["first"] != 1
        )
        if not urgent and (f["net"] <= 0 or plan["cooling"]):
            continue
        if best is None or f["net"] > best["net"]:
            best = dict(
                ids=keys[i:],
                reason="protect" if urgent and f["net"] <= 0 else "cost",
                **f,
            )
    return best


def batches(plan):
    # Return exactly the IDs used for each forecast, never a partial shortlist.
    candidates = [
        b
        for b in plan["blocks"]
        if not (b["hidden"] or b["recent"] or b["protected"])
        and b["gain"] >= 500
        and b["kind"] != "ccm"
        and not b["estimated"]
    ]
    candidates = candidates[-100:]
    if not candidates:
        return []
    wanted = min(max(8000, plan["used"] - 100000), sum(b["gain"] for b in candidates))
    options = []
    ids = []
    for b in reversed(candidates):
        ids.insert(0, b["id"])
        f = forecast(plan, ids)
        if f["saved"] >= min(8000, wanted):
            options.append(dict(ids=ids.copy(), **f))
        if f["saved"] >= wanted:
            break
    if plan.get("v5") and any(o["net"] is not None for o in options):
        short = max(
            options, key=lambda o: o["net"] if o["net"] is not None else -math.inf
        )
    else:
        short = min(options, key=lambda o: (o["steps"] or math.inf, -o["saved"]))
    return [short] if short == options[-1] else [short, options[-1]]
