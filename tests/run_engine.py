import argparse
import http.server
import json
import os
import re
import subprocess as sp
import sys
import tempfile
import threading
from pathlib import Path

parser = argparse.ArgumentParser(
    description="Run isolated Codex app-server tests against a local provider."
)
parser.add_argument("binary", type=Path)
parser.add_argument(
    "--controller",
    type=Path,
    help="Packaged Windows controller to exercise instead of the local Python module",
)
cases = [
    "visibility",
    "limit250",
    "limit350",
    "limit500",
    "excerpt",
    "focus",
    "retrieval",
    "catalog",
]
parser.add_argument("--case", choices=cases)
args = parser.parse_args()
binary = args.binary.resolve(strict=True)
if not __debug__:
    raise RuntimeError("Assertions must be enabled.")
extra = []
controller = [sys.executable, "-m", "codex_ccm.blocks"]
if args.controller:
    controller = [str(args.controller.resolve(strict=True))]
    extra = ["--controller", controller[0]]
if not args.case:
    for case in cases:
        print("Testing", case, flush=True)
        sp.run(
            [sys.executable, __file__, str(binary), "--case", case, *extra], check=True
        )
    print(f"All {len(cases)} engine checks passed.")
    sys.exit(0)
os.chdir(Path(__file__).resolve().parents[1])
sys.path.insert(0, str(Path.cwd()))
from codex_ccm.macos import read_index, state_dir  # noqa: E402

limit = {"limit250": 250000, "limit500": 500000}.get(args.case, 350000)
counts = [149000, 151000, 155000, 201000, 211000, 231000, 115000, 201000]
if limit >= 350000:
    counts.extend([limit - 45000, limit - 19000])
counts.extend([limit - 1000, limit + 1])
counts.extend([45000] * 3)
requests = []


class Mock(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_POST(self):
        data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        requests.append(data["input"])
        n = str(len(requests))
        count = counts[len(requests) - 1] if args.case.startswith("limit") else 400
        events = [
            dict(type="response.created", response=dict(id="resp_" + n)),
            dict(
                type="response.output_item.done",
                item=dict(
                    type="message",
                    role="assistant",
                    id="msg_" + n,
                    content=[dict(type="output_text", text="OK")],
                ),
            ),
            dict(
                type="response.completed",
                response=dict(
                    id="resp_" + n,
                    usage=dict(
                        input_tokens=count,
                        input_tokens_details=dict(cached_tokens=count - 400),
                        output_tokens=1,
                        total_tokens=count + 1,
                    ),
                ),
            ),
        ]
        body = "".join("data: " + json.dumps(e) + "\n\n" for e in events).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Mock)
threading.Thread(target=server.serve_forever, daemon=True).start()
temp_home = tempfile.TemporaryDirectory(prefix="ccm-mock-", ignore_cleanup_errors=True)
home = Path(temp_home.name)
os.environ["CODEX_HOME"] = str(home)
for k in ["OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_THREAD_ID", "OPENAI_BASE_URL"]:
    os.environ.pop(k, None)
(home / "config.toml").write_text(f"""model_context_window={555556 if limit == 500000 else 500000}
model_auto_compact_token_limit={limit}
model_provider="fixture"
model="gpt-6.3-astra"
[model_providers.fixture]
name="fixture"
base_url="http://127.0.0.1:{server.server_port}/v1"
wire_api="responses"
requires_openai_auth=false
""")

if args.case == "catalog":
    for i in range(40):
        key = f"probe-{i:02}"
        directory = "unusual-folder" if i == 12 else key
        path = home / "skills" / directory / "SKILL.md"
        path.parent.mkdir(parents=True)
        path.write_text(
            f"---\nname: {key}\ndescription: Check entry {i}\n---\nTest {i}\n",
            encoding="utf-8",
        )
    with (home / "config.toml").open("a") as cfg:
        cfg.write(
            "\n[features]\nomit_skill_descriptions=true\ncompress_skill_paths=false\n"
        )

p = sp.Popen(
    [str(binary), "-c", "features.code_mode_host=true", "app-server"],
    stdin=sp.PIPE,
    stdout=sp.PIPE,
    stderr=sp.DEVNULL,
    cwd=home,
    encoding="utf-8",
)

timer = threading.Timer(100, p.kill)
timer.daemon = True
timer.start()


def send(m, id=None, **params):
    d = dict(method=m, params=params)
    if id:
        d["id"] = id
    print(json.dumps(d), file=p.stdin, flush=True)


def wait(id):
    for s in p.stdout:
        d = json.loads(s)
        if d.get("id") == id and id:
            if "error" in d:
                raise Exception(d["error"]["message"][:160])
            return d["result"]
        if "id" in d and "method" in d:
            print(
                json.dumps(
                    dict(id=d["id"], error=dict(code=-32601, message="disabled"))
                ),
                file=p.stdin,
                flush=True,
            )
        m = d.get("method")
        q = d.get("params", {})
        if m == "turn/completed":
            if q["turn"]["status"] != "completed":
                raise RuntimeError(q["turn"].get("error"))
            return
    raise Exception("app-server closed or timed out")


try:
    send(
        "initialize",
        1,
        clientInfo=dict(name="ccm_test", title="ccm", version="1"),
        capabilities=dict(experimentalApi=True),
    )
    wait(1)
    send("initialized")
    send(
        "thread/start",
        2,
        cwd=str(home),
        ephemeral=False,
        sandbox="read-only",
        approvalPolicy="never",
    )
    r = wait(2)
    tid = r["thread"]["id"]
    os.environ["CODEX_THREAD_ID"] = tid
    assert r["modelProvider"] == "fixture"

    def ctl(*args):
        sp.run([*controller, *args], check=True)

    if args.case == "catalog":

        def inventory(n):
            send("turn/start", n, threadId=tid, input=[dict(type="text", text="check")])
            wait(n)
            wait(None)
            return [
                part["text"]
                for item in requests[-1]
                if item.get("role") == "developer"
                for part in item.get("content", [])
                if "probe-00" in part.get("text", "")
            ]

        packed = inventory(3)[0]
        assert "Grouped files:" in packed, packed[:600]
        assert "unusual-folder/SKILL.md)" in packed
        assert inventory(4) == [packed]
        # Expand the displayed aliases, and compare with the native catalog
        # on a separate thread with CCM disabled before the first turn.
        send(
            "thread/start",
            5,
            cwd=str(home),
            ephemeral=False,
            sandbox="read-only",
            approvalPolicy="never",
        )
        tid = wait(5)["thread"]["id"]
        os.environ["CODEX_THREAD_ID"] = tid
        ctl("disable")
        original = inventory(6)[0]

        def expanded(body):
            rows = []
            for line in body.splitlines():
                if line.startswith("Grouped files:"):
                    continue
                group = re.fullmatch(
                    r"- \[(r\d+)(?: (app-[a-fA-F0-9]{32}:))?\] (.+)", line
                )
                if group:
                    root, prefix, names = group.groups()
                    for name in names.split(", "):
                        rows.append(
                            f"- {prefix or ''}{name}: (file: {root}/{name.split(':')[-1]}/SKILL.md)"
                        )
                else:
                    rows.append(line)
            return rows

        assert "Grouped files:" not in original
        assert expanded(packed) == original.splitlines()
        assert len(packed) < len(original)
        print(
            "Skill names, order, aliases and exceptions restored",
            len(original),
            len(packed),
        )
    elif args.case == "visibility":
        items = []
        for key in ["one", "two"]:
            items.extend(
                [
                    dict(
                        type="function_call",
                        name="exec_command",
                        arguments="{}",
                        call_id="call_" + key,
                    ),
                    dict(
                        type="function_call_output",
                        call_id="call_" + key,
                        output="unique_" + key + "!" * 5000,
                    ),
                ]
            )
        items.extend(
            [
                dict(
                    type="custom_tool_call",
                    name="apply_patch",
                    input="test",
                    call_id="call_three",
                ),
                dict(
                    type="custom_tool_call_output",
                    call_id="call_three",
                    output=[dict(type="input_text", text="unique_three")],
                ),
            ]
        )
        send("thread/inject_items", 3, threadId=tid, items=items)
        wait(3)

        def check(n, want):
            send(
                "turn/start",
                n,
                threadId=tid,
                input=[dict(type="text", text="user_marker")],
            )
            wait(n)
            wait(None)
            body = json.dumps(requests[-1])
            got = ["unique_" + key in body for key in ["one", "two", "three"]]
            print("visible", got, "user", "user_marker" in body, flush=True)
            assert (
                got == want
                and "user_marker" in body
                and all("call_" + key in body for key in ["one", "two", "three"])
            )

        ctl("enable")
        check(4, [True, True, True])
        ctl("list")
        found = sp.check_output(
            [*controller, "search", "unique_two"],
            text=True,
        ).strip()
        print("Search:", found)
        assert found == "call_two"
        ctl("hide", "call_two", "call_three")
        check(5, [True, False, False])
        ctl("restore", "call_two")
        check(6, [True, True, False])
        ctl("disable")
        check(7, [True, True, True])
        assert "unique_two" in json.dumps(
            requests[0]
        ) and "unique_two" not in json.dumps(requests[1])
        print("All checks passed")
    elif args.case.startswith("limit"):
        items = []
        for key in ["one", "two", "four", "five", "six"]:
            items.extend(
                [
                    dict(
                        type="function_call",
                        name="exec_command",
                        arguments="{}",
                        call_id="call_" + key,
                    ),
                    dict(
                        type="function_call_output",
                        call_id="call_" + key,
                        output="unique_" + key + "!" * 5000,
                    ),
                ]
            )
        items.extend(
            [
                dict(
                    type="custom_tool_call",
                    name="apply_patch",
                    input="test",
                    call_id="call_three",
                ),
                dict(
                    type="custom_tool_call_output",
                    call_id="call_three",
                    output=[dict(type="input_text", text="unique_three")],
                ),
            ]
        )
        send("thread/inject_items", 3, threadId=tid, items=items)
        wait(3)

        def run(n):
            send(
                "turn/start",
                n,
                threadId=tid,
                input=[dict(type="text", text="user_marker")],
            )
            wait(n)
            wait(None)
            body = json.dumps(requests[-1])
            stages = re.findall(r"band (\d+)k", body)
            print(n, stages, "masked", body.count("[CCM: output "), flush=True)
            return stages

        assert run(4) == []
        idx = state_dir(home, tid) / (tid + ".index")
        assert len(read_index(idx)["rows"]) == 6, (
            "The first request should be indexed without a reminder"
        )
        state = idx.with_suffix(".json")
        # Simulate a previous window whose hidden tool call no longer exists.
        state.write_text('["call_obsolete"]')
        ctl("hide", "call_two")
        assert json.loads(state.read_bytes()) == ["call_two"]
        ctl("cancel")
        assert json.loads(state.read_bytes()) == []
        assert run(5) == []
        assert run(6) == ["150"]
        assert run(7) == ["150"]
        assert run(8) == ["150", "200"]
        assert "plan --steps N" in json.dumps(requests[-1])
        ctl("plan")
        ctl("preview", "call_one", "call_two")
        ctl("hide", "call_one", "call_two")
        assert run(9) == ["150", "200"]
        assert json.dumps(requests[-1]).count("[CCM: output ") == 2
        assert run(10) == ["150", "200", "230"]
        assert run(11) == ["150", "200", "230"]
        assert run(12) == ["150", "200", "230", "200"]
        if limit >= 350000:
            assert run(13) == ["150", "200", "230", "200", "300"]
            assert run(14) == ["150", "200", "230", "200", "300", "330"]
        assert "<ccm>Context estimate" in json.dumps(requests[-1])
        ctl("disable")
        run(15)
        assert "[CCM: output " not in json.dumps(requests[-1])
        assert not idx.exists() and not state.exists()
        prior = 12 if limit >= 350000 else 10
        assert len(requests) == prior
        run(16)
        assert len(requests) > prior + 1, "No auto compact"
    elif args.case == "excerpt":
        body = "Script completed\nWall time 0.3 seconds\nOutput:\n"
        raw = (
            body
            + "Warning: truncated output (original token count: 4100)\n"
            + "".join(f"строка {i}, queue status {i + 777}\n" for i in range(250))
        )
        samples = {
            "preview": raw,
            "explicit": raw,
            "handler": raw.replace("строка 143,", "    except ImportError:\n"),
            "nested": raw + '{"exit_code":0,"inner":{"exit_code":-1}}\n',
            "localized": raw + "Ошибка: тест не прошёл\n",
            "raised": raw + "ImportError: package not found\n",
            "failed": raw + "Process exited with code 7\n",
            "error": raw + "warning: sync lost\n",
            "keep": raw + "Historical tool data only.",
            "web": raw,
        }
        items = []
        for key, out in samples.items():
            cmd = {
                "preview": "cat.exe preview.log",
                "explicit": "cat.exe a.log # CCM_FULL",
                "web": "tools.web__run({})",
            }.get(key, "rg.exe queue")
            items.extend(
                [
                    dict(
                        type="function_call",
                        name="exec_command",
                        arguments=json.dumps({"cmd": cmd}),
                        call_id=key,
                    ),
                    dict(type="function_call_output", call_id=key, output=out),
                ]
            )
        send("thread/inject_items", 3, threadId=tid, items=items)
        wait(3)

        def check(n):
            send(
                "turn/start",
                n,
                threadId=tid,
                input=[dict(type="text", text="user_marker")],
            )
            wait(n)
            wait(None)
            return {
                r["call_id"]: r["output"]
                for r in requests[-1]
                if r.get("type") == "function_call_output"
            }

        first = check(4)
        print("sizes", [(k, len(v), len(first[k])) for k, v in samples.items()])
        assert first["preview"].endswith("строка 249, queue status 1026\n")
        assert first["preview"].startswith(body)
        if args.controller:
            assert "ccm-blocks.exe recall" in first["preview"]
        elif state_dir(home, tid).name == "ccm-macos":
            assert "~/.local/share/codex-ccm/bin/python -I -m codex_ccm.blocks recall" in first["preview"]
        assert first["explicit"] == raw
        assert "bytes omitted." in first["handler"]
        for key in ("failed", "error", "keep", "web", "nested", "localized", "raised"):
            assert first[key].endswith(samples[key].split("Output:\n")[1])
        assert check(5) == first
        # A re-read expands only the new result. A changed file remains eligible
        # for selection as usual even when the command itself was identical.
        more = []
        for key, text in [("repeat", raw), ("changed", raw + "new data\n")]:
            more.extend(
                [dict(items[0], call_id=key), dict(items[1], call_id=key, output=text)]
            )
            samples[key] = text
        send("thread/inject_items", 8, threadId=tid, items=more)
        wait(8)
        second = check(9)
        assert second.pop("repeat") == raw
        assert "bytes omitted." in second.pop("changed")
        assert second == first
        off = int(re.search("--offset ([0-9]+)", first["preview"])[1])
        fragment = sp.check_output(
            [
                *controller,
                "recall",
                "preview",
                "--offset",
                str(off),
            ],
            encoding="utf-8",
        )
        assert (
            json.loads(fragment.splitlines()[1]) == raw.encode()[off:].decode()[:1200]
        )
        sp.run([*controller, "disable"], check=True)
        assert check(6) == samples
        sp.run([*controller, "enable"], check=True)
        assert check(7) == samples
        print(
            "Stable prefix, opt-out, failed output, UTF8 byte offsets and unabridged recovery OK"
        )
    elif args.case == "focus":
        body = "Script completed\nWall time 0.3 seconds\nOutput:\n"
        raw = (
            body
            + "Warning: truncated output (original token count: 4100)\n"
            + "".join(f"строка {i}, queue status {i + 777}\n" for i in range(250))
        )
        samples = {
            "phrase": raw,
            "symbol": raw.replace(
                "строка 42,", "old_recalculateInvoiceTotal_v1"
            ).replace(
                "строка 143,", "fn recalculateInvoiceTotal(id)  -> VerifiedTokenV2,"
            ),
            "search": raw.replace("строка 38,", "queue_backoff_delay_old").replace(
                "строка 112,", "return queue_backoff_delay; // "
            ),
            "opt": raw,
            "diag": raw + "warning: sync lost\n",
            "plain": raw,
        }
        items = []
        for key, out in samples.items():
            cmd = {
                "opt": "cat.exe a.log # CCM_FULL",
                "search": "rg.exe -n queue_backoff_delay app",
            }.get(key, "cat.exe a.log")
            if key != "phrase":
                out = out.replace("строка 125,", "другая строка,")
            samples[key] = out
            items.extend(
                [
                    dict(
                        type="function_call",
                        name="exec_command",
                        arguments=json.dumps({"cmd": cmd}),
                        call_id=key,
                    ),
                    dict(type="function_call_output", call_id=key, output=out),
                ]
            )
        send("thread/inject_items", 3, threadId=tid, items=items)
        wait(3)

        def check(n):
            send(
                "turn/start",
                n,
                threadId=tid,
                input=[
                    dict(
                        type="text",
                        text="Покажи «строка 125,» и функцию recalculateInvoiceTotal"
                        if n == 4
                        else 'Строка "строка 64," из другого задания',
                    )
                ],
            )
            wait(n)
            wait(None)
            return {
                r["call_id"]: r["output"]
                for r in requests[-1]
                if r.get("type") == "function_call_output"
            }

        first = check(4)
        print("focused", [(k, "[CCM: selected lines." in v) for k, v in first.items()])
        assert "строка 125, queue status 902" in first["phrase"]
        assert "recalculateInvoiceTotal(id)  -> VerifiedTokenV2" in first["symbol"]
        assert "return queue_backoff_delay;" in first["search"]
        for key in ("phrase", "symbol", "search"):
            assert (
                "[CCM: selected lines." in first[key]
                and len(first[key].encode()) < 1400
            )
            assert "строка 249" in first[key]
        assert "bytes omitted." in first["plain"]
        assert first["opt"] == samples["opt"]
        assert first["diag"].endswith(samples["diag"].split("Output:\n")[1])
        assert first == check(5)
        root = state_dir(home, tid)
        if root.name == "ccm-macos":
            focused = read_index(root / (tid + ".index"))["focused"]
        else:
            focused = json.loads((root / (tid + ".focus")).read_bytes())
        assert set(focused) == {
            "phrase",
            "symbol",
            "search",
        }
        assert "строка 64, queue status 841" in sp.check_output(
            [
                *controller,
                "recall",
                "phrase",
                "строка 64,",
            ],
            encoding="utf-8",
        )
        sp.run([*controller, "disable"], check=True)
        assert check(6) == samples
        print(
            "Search terms, Cyrillic quotes, code identifiers, stable prefix, opt-out and recall OK"
        )
    elif args.case == "retrieval":
        body = "Script completed\nWall time 0.3 seconds\nOutput:\n"
        data = (
            body
            + "x" * 1300
            + "\nhiddenInvoice = due\nредкий_индекс = 28\n"
            + "".join(f"commonFunction = {v}\n" for v in range(9))
            + "\nчужой_платёж = пример\nзаказ_23456_prev = stale\nзаказ_23456 = готов\nqueueBackoffDelay = 55\nqueueBackoffDelay = 72\nsuggestItem = secret-token\n"
            + "y" * 1300
        )

        def inject(key, text, cmd):
            return [
                dict(
                    type="function_call",
                    name="exec_command",
                    arguments=json.dumps({"cmd": cmd}),
                    call_id=key,
                ),
                dict(type="function_call_output", call_id=key, output=text),
            ]

        send(
            "thread/inject_items",
            3,
            threadId=tid,
            items=inject("a", data, "cat.exe a.log")
            + inject(
                "b",
                data.replace("заказ_23456", "request_33333")
                .replace("suggestItem", "somethingElse")
                .replace("hiddenInvoice", "clearInvoice")
                .replace("commonFunction", "openFunction")
                .replace("редкий_индекс", "иной_индекс"),
                "cat.exe b # CCM_FULL",
            ),
        )
        wait(3)

        def check(n, text):
            send("turn/start", n, threadId=tid, input=[dict(type="text", text=text)])
            wait(n)
            wait(None)
            return [
                r.get("output") for r in requests[-1] if r.get("name") == "ccm_recall"
            ]

        assert not check(4, "Посмотри")
        first = requests[-1]
        assert "заказ_23456" not in str([x for x in first if x.get("call_id") == "a"])
        saved = check(5, "Найди «заказ_23456» и queueBackoffDelay")
        print("history", saved)
        assert (
            len(saved) == 1
            and "заказ_23456 = готов" in saved[0]
            and "prev" not in saved[0]
            and "чужой" not in saved[0]
        )
        assert "queueBackoffDelay" not in saved[0]  # already in full b
        assert [x for x in first if x.get("call_id")] == [
            x for x in requests[-1] if x.get("call_id")
        ]
        assert saved == check(
            6, "Снова «заказ_23456», ещё suggestItem или «request_33333»?"
        )
        assert saved == check(9, "Найди commonFunction и missingHandle")
        assert len(check(10, "Найди «редкий_индекс»")) == 2
        (state_dir(home, tid) / (tid + ".json")).write_text('["a"]')
        assert len(check(7, "Найди hiddenInvoice")) == 2
        (state_dir(home, tid) / (tid + ".json")).write_text("[]")
        sp.run([*controller, "disable"], check=True)
        assert len(check(8, "Найди hiddenInvoice")) == 2
        print("Stable prefix, exact Cyrillic match, dedup and opt-out OK")
finally:
    timer.cancel()
    p.terminate()
    p.wait()
    server.shutdown()
    server.server_close()
    temp_home.cleanup()
