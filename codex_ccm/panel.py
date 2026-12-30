"""Per-chat native panel. Never send command text or tool contents to the renderer."""

import json
import os
import subprocess
import sys
from pathlib import Path
from uuid import UUID

from codex_ccm.macos import read_index, state_dir

HOME = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex"))


def stamp(path):
    try:
        s = path.stat()
        return f"{s.st_mtime_ns}.{s.st_size}"
    except FileNotFoundError:
        return "-"


def main():
    tid = str(UUID(os.environ["CODEX_THREAD_ID"]))
    op, *ids = sys.argv[1:]
    if op == "limits":
        from codex_ccm.meter import monitor

        return monitor(HOME)
    if op not in {
        "status",
        "preview",
        "hide",
        "restore",
        "enable",
        "disable",
        "cancel",
    }:
        return {"error": "Неизвестная команда."}
    root = state_dir(HOME, tid)
    state, index, off, ledger = [
        root / (tid + suffix) for suffix in (".json", ".index", ".off", ".usage.jsonl")
    ]
    revision = ",".join(map(stamp, (state, index, off)))
    stale = {"error": "Список изменился. Проверьте выбор заново."}
    if op != "status":
        if os.getenv("CCM_REVISION", revision) != revision:
            return stale
        if op == "preview":
            from codex_ccm.planner import analyze, forecast

            plan = analyze(HOME, tid, read_index(index))
            return {"forecast": forecast(plan, ids), "revision": revision}
        run = subprocess.run(
            [sys.executable, "-X", "utf8", "-I", "-m", "codex_ccm.blocks", op, *ids],
            capture_output=True,
            encoding="utf-8",
        )
        return stale if run.returncode else {"ok": True}
    log = next((HOME / "sessions").glob(f"*/*/*/*-{tid}.jsonl"), None)
    if not log:
        return {"error": "Нет локальной истории этого чата. Дождитесь первого ответа."}
    tag = revision + "," + ",".join(map(stamp, (log, ledger, HOME / "config.toml")))
    if os.getenv("CCM_LAST_TAG") == tag:
        return {"unchanged": True}
    from codex_ccm.planner import analyze, batches
    from codex_ccm.usage import calculate

    data = calculate(log, include_limits=True)
    data.update(
        enabled=state.exists() and not off.exists(),
        off=off.exists(),
        blocks=[],
        options=[],
        tag=tag,
        revision=revision,
    )
    if data["enabled"] and index.exists():
        wanted = set(json.loads(state.read_bytes()))
        plan = analyze(HOME, tid, read_index(index))
        for b in plan["blocks"]:
            b["pending"] = b["hidden"] != (b["id"] in wanted)
        data.update(
            blocks=plan["blocks"],
            options=batches(plan),
            cooling=plan["cooling"],
            horizon=plan["horizon"],
            growth=plan["growth"],
        )
    return data


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        result = main()
    except (ValueError, KeyError, FileNotFoundError):
        result = {"error": "Данные ещё не готовы. Жду следующего обновления."}
    print(json.dumps(result, ensure_ascii=False))
