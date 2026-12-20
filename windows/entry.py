"""Entrypoints shared by the two frozen Windows executables."""

import ctypes
import os
import runpy
import subprocess
import sys
from pathlib import Path

TOOLS = Path(sys.executable).resolve().parent


def message(text, *, error=False):
    ctypes.windll.user32.MessageBoxW(None, text, "Codex + CCM", 0x10 if error else 0x40)


def panel():
    # Keep the temporary private URL on stdout only. The caller opens it in Codex.
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    child = subprocess.Popen(
        [sys.executable, "--serve-thread"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        env=env,
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    url = child.stdout.readline().strip()
    if not url.startswith("http://127.0.0.1:"):
        raise SystemExit("No completed local session for this thread yet.")
    print(url, flush=True)


def main():
    os.environ["TIKTOKEN_CACHE_DIR"] = str(Path(sys._MEIPASS) / "tokens")
    if hasattr(sys, "frozen"):
        # Don't pass PyInstaller's DLL search directory to the official app.
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    action = sys.argv[1] if len(sys.argv) > 1 else ""
    if Path(sys.executable).stem.lower() == "ccm-blocks":
        if action == "panel":
            return panel()
        if action == "--serve-thread":
            sys.argv[1:] = ["--panel"]
            return runpy.run_module("codex_ccm.usage", run_name="__main__")
        if action == "doctor":
            from launcher import doctor

            return doctor(TOOLS)
        return runpy.run_module("codex_ccm.blocks", run_name="__main__")

    try:
        if action == "--stats":
            from codex_ccm.usage import recent, serve

            chats = recent()
            if not chats:
                message(
                    "Статистика появится после первого ответа в локальном чате Codex.\nStatistics will be available after the first local reply."
                )
                return
            return serve(chats)
        from launcher import launch

        launch(TOOLS, test=action == "--self-test")
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        message(str(exc), error=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
