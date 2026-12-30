"""Read-only session accounting. Never serve transcripts or command strings."""

import heapq
import json
import os
import re
import sys
import tomllib
from collections import Counter
from datetime import datetime
from pathlib import Path

import tiktoken

from codex_ccm import macos

BASE = Path(__file__).resolve().parent
HOME = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))
ENC = tiktoken.get_encoding("o200k_base")


def tokens(text):
    return len(ENC.encode_ordinary(text))


def lines(path):
    if path.exists():
        with path.open("rb") as f:
            for line in f:
                try:
                    yield json.loads(line)
                except (json.JSONDecodeError, UnicodeDecodeError):
                    continue


def content(value):
    if isinstance(value, str):
        return value
    return "\n".join(x.get("text", "") for x in value or [] if isinstance(x, dict))


def header_delta(text):
    # The Code Mode header is losslessly reconstructible. Other reductions
    # are estimates based on the byte ratio reported by the engine.
    m = re.match(r"Script completed\nWall time ([0-9.]{1,16}) seconds\nOutput:\n", text)
    if m:
        short = f"[done {m[1]}s]\n" + text[m.end() :]
        return len(text) - len(short), tokens(short)
    return None


def describe_call(x):
    name = x.get("name", "")
    args = x.get("input") or x.get("arguments") or ""
    if re.search(
        r"\b(?:blocks\.py|codex_ccm\.blocks|ccm-blocks\.exe)\s+(plan|list|hide|retire|preview|restore|recall|search|stats)\b",
        args,
    ):
        return "ccm"
    if re.search(r"\b(?:blocks\.py|codex_ccm\.blocks|ccm-blocks\.exe)\s+read\b", args):
        return "files"
    if name in (
        "exec",
        "exec_command",
        "shell",
        "shell_command",
        "wait",
        "write_stdin",
    ):
        return (
            "files"
            if re.search(
                r"\b(rg(?:\.exe)?|cat\.exe|Get-Content|read_text|head\.exe|tail\.exe)\b",
                args,
                re.I,
            )
            else "terminal"
        )
    return "tools"


def threshold_for(home):
    cfg = home / "config.toml"
    if cfg.exists():
        return tomllib.loads(cfg.read_text(encoding="utf-8-sig")).get(
            "model_auto_compact_token_limit"
        )


def load_ledger(path):
    if path.parent.name == "ccm-macos":
        ledger = macos.Ledger(path)
        return ledger, ledger.short_ids
    # Each ledger row repeats every hidden result. Share consecutive
    # identical masks and estimate each marker just once per report.
    ledger = {}
    previous_mask = None
    mask_ids = {}
    for record in lines(path):
        mask = record.get("hidden", [])
        if mask != previous_mask:
            previous_mask = mask
            mask_ids = dict(mask)
        record["hidden"] = mask_ids
        ledger[record["id"]] = record
    return ledger, {k for row in ledger.values() for k in row.get("shortened", {})}


def calculate(path, home=None, *, include_limits=False):
    if home is None:
        home = path.parents[4]
    tid = path.stem[-36:]
    ledger, short_ids = load_ledger(macos.state_dir(home, tid) / (tid + ".usage.jsonl"))
    markers = {}
    last_mask = None
    deductions = Counter()
    cats = Counter()
    calls = {}
    sizes = {}
    headers = {}
    handling = set()
    rows = []
    seen = set()
    brief_seen = set()
    prior_brief = set()
    models = set()
    effort = "?"
    modes = {}
    windows = {}
    total = Counter()
    limit = 0
    prev = None
    overhead = 0
    compacts = 0
    streak = longest = 0
    threshold = threshold_for(home)
    projected = False
    beyond = False
    previous_overhead = 0
    control_output = 0
    events = []
    pending = []

    def track(x):
        nonlocal overhead, control_output, last_mask
        k = x.get("type", "")
        key = x.get("call_id")
        if k == "message":
            parts = x.get("content") or []
            for part in [parts] if isinstance(parts, str) else parts:
                t = part if isinstance(part, str) else part.get("text", "")
                if not t:
                    continue
                group = "chat"
                if "<skills_instructions>" in t:
                    group = "skills"
                elif t.startswith("# AGENTS.md") or "<INSTRUCTIONS>" in t:
                    group = "rules"
                elif x.get("role") == "developer" or t.startswith(
                    "<environment_context>"
                ):
                    group = "system"
                count = tokens(t)
                cats[group] += count
                if x.get("role") == "developer" and (
                    "<ccm>Context estimate" in t
                    or t.startswith("CCM: Context estimate ")
                ):
                    overhead += count
        elif k in ("function_call", "custom_tool_call"):
            t = x.get("arguments") or x.get("input") or ""
            x.get("name", "")
            group = describe_call(x)
            calls[key] = group
            cats["calls"] += tokens(t)
            if group == "ccm" and len(t) < 1100:
                handling.add(key)
                if re.search(
                    r"\b(?:blocks\.py|codex_ccm\.blocks|ccm-blocks\.exe)\s+recall\b", t
                ):
                    total["recalls"] += 1
                overhead += tokens(t)
                control_output += tokens(t)
        elif k in ("function_call_output", "custom_tool_call_output"):
            text = content(x.get("output"))
            count = tokens(text)
            if key is None and x.get("name") == "ccm_recall":
                cats["ccm"] += count
                overhead += count
                return
            if key in short_ids and (header := header_delta(text)):
                headers[key] = header
            if last_mask and key in last_mask:
                last_mask = None
            sizes[key] = count
            cats[calls.get(key, "tools")] += count
            if key in handling:
                overhead += count
        elif k == "additional_tools":
            cats["catalog"] += tokens(
                json.dumps(
                    x.get("tools", []), ensure_ascii=False, separators=(",", ":")
                )
            )

    lastcats = Counter()
    for d in lines(path):
        x = d.get("payload") or {}
        kind = d.get("type")
        if kind == "turn_context":
            effort = x.get("effort") or "?"
        elif kind == "compacted":
            cats.clear()
            calls.clear()
            sizes.clear()
            last_mask = None
            headers.clear()
            handling.clear()
            longest = max(longest, streak)
            streak = 0
            compacts += 1
            prev = None
            overhead = previous_overhead = control_output = 0
            beyond = False
            pending.clear()
            for item in x.get("replacement_history") or []:
                track(item)
        elif kind == "response_item":
            if (
                x.get("type") == "function_call_output"
                and x.get("name") == "ccm_recall"
                and x.get("call_id") is None
            ):
                snippet = content(x.get("output"))
                total.update(
                    autoRecalls=1,
                    recallTokens=tokens(snippet),
                    recallLines=max(0, len(snippet.splitlines()) - 1),
                )
            # The model's just-generated reply precedes its usage record in the log.
            if x.get("role") == "assistant" or x.get("type") in (
                "function_call",
                "custom_tool_call",
            ):
                pending.append(x)
            else:
                for item in pending:
                    track(item)
                pending.clear()
                track(x)
        elif kind == "event_msg" and x.get("type") == "token_count":
            limit = (x.get("info") or {}).get("model_context_window") or limit
            rates = x.get("rate_limits") or {}
            if include_limits and rates.get("limit_id") == "codex":
                for slot in ("primary", "secondary"):
                    r = rates.get(slot) or {}
                    if (
                        r.get("window_minutes")
                        and r.get("resets_at")
                        and r.get("used_percent") is not None
                    ):
                        windows[r["window_minutes"]] = dict(
                            minutes=r["window_minutes"],
                            reset=r["resets_at"],
                            used=r["used_percent"],
                            ts=datetime.fromisoformat(d["timestamp"]).timestamp(),
                        )
        elif kind == "token_usage_record":
            rid = x.get("response_id")
            if rid and rid in seen:
                continue
            if rid:
                seen.add(rid)
            u = x["usage"]
            i, c, o = (
                u[k] for k in ("input_tokens", "cached_input_tokens", "output_tokens")
            )
            model = x.get("model", "?")
            models.add(model)
            meta = ledger.get(rid)
            # Native compact usage has no CCM request entry. For other engines
            # use the observed count between compact events.
            if meta is not None or not ledger:
                streak += 1
            if meta and meta.get("ccmUs") is not None and meta["ccmUs"] > 0:
                total.update(ccmUs=meta["ccmUs"], timed=1)
            ids = meta["hidden"] if meta else {}
            # New visible results don't change the cost of already hidden ones.
            if ids is not last_mask:
                deductions.clear()
                for key, size in ids.items():
                    if key not in markers:
                        markers[key] = tokens(f"[CCM: output {key} hidden]")
                    diff = max(0, sizes.get(key, size // 4) - markers[key])
                    deductions[calls.get(key, "tools")] += diff
                last_mask = ids
            lastcats = cats.copy()
            lastcats.subtract(deductions)
            saved = sum(deductions.values())
            brief = meta.get("shortened", {}) if meta else {}
            fresh_brief = 0
            for key, (original, kept) in brief.items():
                # Ledger contains byte counts only. Estimate the token fraction
                # from the matching local original, without storing its contents.
                diff = round(
                    sizes.get(key, original // 4) * (original - kept) / max(original, 1)
                )
                if key in headers and headers[key][0] == original - kept:
                    diff = max(0, sizes[key] - headers[key][1])
                saved += diff
                lastcats[calls.get(key, "tools")] -= diff
                if key not in brief_seen:
                    if key in meta.get("focused", {}):
                        total["focused"] += 1
                    total.update(
                        shortened=1, briefBytes=original - kept, briefTokens=diff
                    )
                    if key in headers and headers[key][0] == original - kept:
                        total["headers"] += 1
                    else:
                        total["excerpts"] += 1
                    fresh_brief += diff
                    brief_seen.add(key)
            # Compare only adjacent requests with a known mask, in the same window and model.
            comparable = bool(meta and prev and prev[3] and model == prev[4])
            changed = comparable and (
                (prev[1] is not ids and prev[1] != ids)
                or bool(prior_brief - brief.keys())
            )
            if comparable:
                total.update(prefixInput=prev[0], prefixCovered=min(prev[0], c))
                added = 0 if ids is prev[1] else len(ids.keys() - prev[1].keys())
                if added:
                    total.update(hideBatches=1, hiddenOutputs=added, firstCold=i - c)
            prior_brief = set(brief)
            loss = (
                max(0, min(i, prev[0] + prev[2] - saved + fresh_brief) - c)
                if changed
                else 0
            )
            price = (i - c) * 200 + c * 10 + o * 1000
            total.update(
                input=i,
                cached=c,
                output=o,
                reasoning=u.get("reasoning_output_tokens", 0),
                cost=price,
            )
            mode = modes.setdefault(
                (model, effort),
                dict(
                    model=model,
                    effort=effort,
                    n=0,
                    i=0,
                    k=0,
                    o=0,
                    cost=0,
                    minutes=set(),
                ),
            )
            mode["minutes"].add(d["timestamp"][:16])
            for name, value in [
                ("n", 1),
                ("i", i),
                ("k", c),
                ("o", o),
                ("cost", price),
            ]:
                mode[name] += value
            if meta and meta.get("tier") not in (None, "default", "standard", "auto"):
                models.add("nonstandard")
            # Stop comparing once the counterfactual would reach native compaction.
            if (
                meta
                and threshold
                and i + saved - overhead >= threshold
                and saved > overhead
            ):
                beyond = projected = True
            included = bool(meta and not beyond and (comparable or not ids))
            if meta and not included:
                total["excluded"] += 1
            if included:
                fresh = min(max(0, overhead - previous_overhead), max(0, i - c - loss))
                service = overhead * 10 + fresh * 190 + control_output * 1000
                total.update(
                    tracked=1,
                    removed=saved,
                    firstPass=fresh_brief,
                    loss=loss,
                    base=price,
                    changes=int(changed),
                    overhead=overhead,
                    service=service,
                )
            if changed:
                delta = saved - prev[2] - fresh_brief
                events.append(
                    dict(
                        request=len(rows) + 1,
                        delta=delta,
                        loss=loss,
                        cold=i - c,
                        added=len(ids.keys() - prev[1].keys()),
                        restored=len(prev[1].keys() - ids.keys()),
                        warmPayback=(19 * (i - c) + delta - 1) // delta
                        if delta > 0
                        else None,
                    )
                )
            net = (
                total["removed"] * 10
                + total["firstPass"] * 190
                - total["service"]
                - total["loss"] * 190
            )
            rows.append(
                [
                    i,
                    c,
                    o,
                    saved,
                    loss,
                    round(price / 1e6, 5),
                    d["timestamp"][:19],
                    net / 1e6 if included else None,
                ]
            )
            prev = (i, ids, saved, meta is not None, model)
            previous_overhead = overhead
            control_output = 0
            for item in pending:
                track(item)
            pending.clear()
    if not rows:
        raise ValueError("Нет завершённых запросов")
    actual = rows[-1][0]
    groups = {k: v for k, v in lastcats.items() if v > 0}
    # Item text is approximate. Never attribute residual tokens to private reasoning.
    if sum(groups.values()) > actual:
        scale = actual / sum(groups.values())
        groups = {k: int(v * scale) for k, v in groups.items()}
    groups["other"] = actual - sum(groups.values())
    standard = models == {"gpt-6.3-astra"}
    # Upper scenario: unrelated misses would also occur without the filter.
    upper = (net + total["loss"] * 190) / 1e6 if standard and total["tracked"] else None
    # Remaining calls to recover the observed deficit if the mask stays unchanged.
    recurring = rows[-1][3] - previous_overhead
    payback = None
    if standard and rows[-1][7] is not None and net < 0 and recurring > 0:
        payback = (-net + 10 * recurring - 1) // (10 * recurring)
    for mode in modes.values():
        mode["minutes"] = len(mode["minutes"])
        mode["cost"] = mode["cost"] / 1e6 if standard else None
    return dict(
        modes=list(modes.values()),
        windows=list(windows.values()),
        payback=payback,
        id=tid[:8] + "…" + tid[-4:],
        model=", ".join(sorted(models)),
        standard=standard,
        rows=rows,
        groups=groups,
        total=dict(total),
        limit=limit,
        threshold=threshold,
        compacts=compacts,
        streak=streak,
        longest=max(streak, longest),
        events=events,
        upper=upper,
        net=net / 1e6 if standard and total["tracked"] else None,
        projected=projected,
        updated=datetime.fromisoformat(rows[-1][6] + "+00:00")
        .astimezone()
        .strftime("%d.%m %H:%M"),
    )


def latest(path):
    with path.open("rb") as f:
        f.seek(max(0, path.stat().st_size - 65536))
        data = f.read()
    ts = re.findall(rb'"timestamp":"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)', data)
    return (
        datetime.fromisoformat(ts[-1].decode() + "+00:00").astimezone()
        if ts
        else datetime.fromtimestamp(path.stat().st_mtime).astimezone()
    )


def recent():
    def modified(p):
        try:
            return p.stat().st_mtime_ns
        except OSError:
            return 0

    paths = heapq.nlargest(
        80, (HOME / "sessions").glob("*/*/*/rollout-*.jsonl"), key=modified
    )
    tid = os.getenv("CODEX_THREAD_ID")
    if tid and not any(p.stem.endswith(tid) for p in paths):
        paths += list((HOME / "sessions").glob("*/*/*/*" + tid + ".jsonl"))
    items = []
    for p in paths:
        try:
            with p.open("rb") as f:
                meta = json.loads(f.readline())["payload"]
            timestamp = latest(p)
        except (OSError, ValueError, KeyError):
            continue
        if (
            meta.get("originator") == "ccm_test"
            or "subagent" in str(meta.get("source", "")).lower()
        ):
            continue
        items.append((timestamp, p))
    items.sort(
        key=lambda t: (bool(tid and t[1].stem.endswith(tid)), t[0]), reverse=True
    )
    return items[:24]


def serve(items):
    import http.server
    import secrets
    import time
    import webbrowser

    key = "/" + secrets.token_urlsafe(24) + "/"
    native = "--native" in sys.argv
    names = []
    for dt, p in items:
        with p.open("rb") as f:
            meta = json.loads(f.readline())["payload"]
        project = Path(meta.get("cwd") or "").name
        names.append(f"{project[:24]} · {dt:%d.%m %H:%M} · {p.stem[-6:]}")
    cache = {}

    class Panel(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_GET(self):
            if self.headers.get("Host") != self.server.server_address[0] + ":" + str(
                self.server.server_port
            ) or not self.path.startswith(key):
                self.send_error(404)
                return
            route = self.path[len(key) :]
            if native:
                match = re.fullmatch(r"([a-fA-F0-9-]{36})/(data/0)?", route)
                if not match:
                    self.send_error(404)
                    return
                thread = match[1]
                route = match[2] or ""
            if not route:
                body = (BASE / "usage.html").read_bytes()
                if native or "--panel" in sys.argv:
                    body = body.replace(
                        b'<html lang="ru">', b'<html lang="ru" data-panel>'
                    )
                mime = "text/html"
            elif re.fullmatch("data/[0-9]{1,2}", route) and (
                native or int(route[5:]) < len(items)
            ):
                idx = int(route[5:])
                if native:
                    idx = thread
                    p = next((HOME / "sessions").glob(f"*/*/*/*-{thread}.jsonl"), None)
                    if p is None:
                        self.send_error(404)
                        return
                else:
                    p = items[idx][1]
                try:
                    stat = p.stat()
                    tid = p.stem[-36:]
                    ledger = macos.state_dir(HOME, tid) / (tid + ".usage.jsonl")
                    tag = (
                        stat.st_size,
                        stat.st_mtime_ns,
                        ledger.stat().st_mtime_ns if ledger.exists() else None,
                    )
                    if idx not in cache or cache[idx][0] != tag:
                        cache[idx] = tag, calculate(p)
                    report = cache[idx][1]
                except (OSError, ValueError, KeyError):
                    report = {
                        "error": "Нет данных по завершённым запросам. Выберите другой чат."
                    }
                body = json.dumps(
                    dict(report, sessions=names), ensure_ascii=False
                ).encode()
                mime = "application/json"
            else:
                self.send_error(404)
                return
            self.server.last = time.monotonic()
            self.send_response(200)
            for k, v in [
                ("Content-Type", mime + "; charset=utf-8"),
                ("Cache-Control", "no-store"),
                ("Referrer-Policy", "no-referrer"),
                ("X-Frame-Options", "DENY"),
                ("Content-Length", str(len(body))),
            ]:
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

    with http.server.HTTPServer(("127.0.0.1", 0), Panel) as server:
        server.timeout = 5
        server.last = time.monotonic()
        url = "http://127.0.0.1:" + str(server.server_port) + key
        if native or "--test" in sys.argv or "--panel" in sys.argv:
            print(url, flush=True)
        else:
            webbrowser.open(url)
        while native or time.monotonic() - server.last < (
            900 if "--panel" in sys.argv else 180
        ):
            server.handle_request()


if __name__ == "__main__":
    if "--native" in sys.argv:
        serve([])
        sys.exit()
    if "--panel" in sys.argv or "--open-panel" in sys.argv:
        from uuid import UUID

        thread = str(UUID(os.environ["CODEX_THREAD_ID"]))
        path = next((HOME / "sessions").glob(f"*/*/*/*-{thread}.jsonl"), None)
        if not path:
            sys.exit("No persisted transcript for this chat")
        items = [(latest(path), path)]
    else:
        items = recent()
    if not items:
        sys.exit("Нет доступных сессий")
    if "--snapshot" in sys.argv:
        d = calculate(items[0][1])
        html = (BASE / "usage.html").read_text(encoding="utf-8")
        content = json.dumps(d, ensure_ascii=False).replace("<", "\\u003c")
        (Path.cwd() / "ccm-session.html").write_text(
            html.replace("<script>", f"<script>window.snapshot={content};", 1),
            encoding="utf-8",
        )
    elif "--open-panel" in sys.argv:
        import subprocess

        child = subprocess.Popen(
            [sys.executable, "-I", "-m", "codex_ccm.usage", "--panel"],
            stdout=subprocess.PIPE,
            stdin=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        url = child.stdout.readline().strip()
        if not url:
            sys.exit("No local panel available for this thread")
        print(url)
    else:
        serve(items)
