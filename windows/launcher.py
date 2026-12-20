"""Start the installed Codex Desktop with an override for this process only."""

import ctypes
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

import psutil

HELPERS = (
    "codex-code-mode-host.exe",
    "codex-command-runner.exe",
    "codex-windows-sandbox-service.exe",
    "codex-windows-sandbox-setup.exe",
    "rg.exe",
)


def desktop():
    powershell = (
        Path(os.environ["SystemRoot"])
        / "System32/WindowsPowerShell/v1.0/powershell.exe"
    )
    code = (
        "[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false);"
        "(Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1).InstallLocation"
    )
    result = subprocess.run(
        [powershell, "-NoLogo", "-NoProfile", "-NonInteractive", "-Command", code],
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        creationflags=subprocess.CREATE_NO_WINDOW,
        timeout=25,
    )
    folder = Path(result.stdout.strip())
    app = folder / "app/ChatGPT.exe"
    if result.returncode or not folder.is_absolute() or not app.is_file():
        raise RuntimeError(
            "Установите Codex Desktop из Microsoft Store и запустите его один раз.\nInstall Codex Desktop from Microsoft Store and run it once."
        )
    return app


def running(exe):
    for proc in psutil.process_iter(["name", "exe"]):
        if (
            (proc.info["name"] or "").lower() == exe.name.lower()
            and proc.info["exe"]
            and Path(proc.info["exe"]) == exe
        ):
            return True
    return False


def prepare(app, engine):
    if not engine.is_file():
        raise RuntimeError(
            "Не найден движок CCM. Повторите установку.\nCCM engine missing. Please reinstall."
        )
    # Some Windows helpers must be adjacent to codex.exe. Use the user's installed version.
    for name in HELPERS:
        src = app.parent / "resources" / name
        dst = engine.parent / name
        if not src.is_file():
            raise RuntimeError(
                f"Эта версия Desktop не поддерживается. Не найден {name}.\nUnsupported Desktop version. Missing {name}."
            )
        if dst.is_file() and (dst.stat().st_size, dst.stat().st_mtime_ns) == (
            src.stat().st_size,
            src.stat().st_mtime_ns,
        ):
            continue
        with tempfile.NamedTemporaryFile(dir=engine.parent, delete=False) as tmp:
            stage = Path(tmp.name)
        try:
            shutil.copy2(src, stage)
            os.replace(stage, dst)
        finally:
            stage.unlink(missing_ok=True)


def doctor(tools):
    app = desktop()
    engine = tools.parent / "engine/codex.exe"
    from codex_ccm.usage import tokens

    print(
        json.dumps(
            dict(
                desktop=app.parent.parent.name,
                engine=engine.is_file(),
                active=running(engine),
                tokenizer=bool(tokens("CCM")),
                helpers=all((app.parent / "resources" / h).is_file() for h in HELPERS),
            )
        )
    )


def launch(tools, *, test=False):
    app = desktop()
    engine = tools.parent / "engine/codex.exe"
    if not test:
        while running(app):
            answer = ctypes.windll.user32.MessageBoxW(
                None,
                "Codex уже открыт. Дождитесь завершения задач и выберите «Выход» в Codex, затем нажмите «Повторить».\n\nQuit Codex after your tasks finish, then choose Retry.",
                "Codex + CCM",
                0x35,
            )
            if answer != 4:
                return
    prepare(app, engine)
    env = dict(
        os.environ,
        CODEX_CLI_PATH=str(engine),
        PATH=str(tools) + os.pathsep + os.environ.get("PATH", ""),
    )
    env.pop("CODEX_THREAD_ID", None)
    args = [str(app)]
    output = subprocess.DEVNULL
    if test:
        # Automated release smoke test uses only an empty disposable profile.
        root = Path(tempfile.mkdtemp(prefix="CCM-Desktop-test-"))
        (root / "home").mkdir()
        env.update(
            CODEX_HOME=str(root / "home"),
            CODEX_ELECTRON_USER_DATA_PATH=str(root / "ui"),
        )
        args.append("--user-data-dir=" + str(root / "ui"))
        output = (root / "startup.log").open("wb")
    proc = subprocess.Popen(
        args, cwd=app.parent, env=env, stdout=output, stderr=subprocess.STDOUT
    )
    end = time.monotonic() + 40
    while time.monotonic() < end and proc.poll() is None:
        try:
            for child in psutil.Process(proc.pid).children(recursive=True):
                if (
                    child.name().lower() == "codex.exe"
                    and Path(child.exe()) == engine
                    and "app-server" in child.cmdline()
                ):
                    if test:
                        (root / "connected.json").write_text(
                            json.dumps(dict(desktop=proc.pid, worker=child.pid))
                        )
                    return
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
        time.sleep(0.5)
    raise RuntimeError(
        "Запуск CCM не подтверждён. Закройте Codex через «Выход» и повторите. Обычный ярлык запускает штатный движок.\nCCM was not detected. Quit Codex and try again. The original shortcut runs stock Codex."
    )
