# Codex Desktop · macOS (Apple Silicon)

[English](#english) · [Команды CCM](design.md)

Проверено на macOS 27.2.1, Desktop 26.1218.102019 (49173), Codex `0.180.0-alpha.5.1`. Нужны установленный ChatGPT, Command Line Tools, Git, Python 3.11+ и Rust 1.99.1 через rustup. На Intel и для других версий движка сборка не поддерживается.

Соберите лаунчер из корня репозитория по [инструкции ниже](#build). Для Codex нужен отдельный чистый клон. Первый запуск сборки загрузит зависимости и потребует несколько гигабайт свободного места. Путь к окружению Python используется в подсказках агента.

После сборки перенесите `dist/Codex + CCM.app` в папку «Программы» пользователя. Дождитесь окончания задач и полностью закройте ChatGPT через ⌘Q. Откройте **Codex + CCM**. Когда в строке меню появится **CCM ✓**, откройте постоянный локальный чат с GPT-6.3 Astra. После первого ответа попросите агента выполнить [команду проверки](#check). Пункт **CCM Stats** открывает локальную панель в браузере.

Чтобы вернуться к штатному движку, завершите ChatGPT через ⌘Q и откройте его обычным способом. В очень длинном чате перед переключением может понадобиться `/compact`, поскольку штатный движок снова увидит скрытые результаты. После обновления Desktop лаунчер проверит номер сборки приложения и манифест CLI. Если они изменились, используйте обычный ChatGPT до пересборки для совместимой версии.

<a id="english"></a>
## English

Tested on macOS 27.2.1 with Desktop 26.1218.102019 (49173) and Codex `0.180.0-alpha.5.1`. Install ChatGPT, Command Line Tools, Git, Python 3.11+ and Rust 1.99.1 via rustup. Only Apple Silicon and the pinned CLI revision are supported.

<a id="build"></a>
## Сборка / Build

Run from the CCM checkout. Use a fresh Codex clone and keep the virtual environment at the path shown below. The engine includes this path in agent hints. Allow several GB for the first Cargo build.

```sh
python3 -m venv ~/.local/share/codex-ccm
PY=~/.local/share/codex-ccm/bin/python
"$PY" -m pip install .
git clone --depth 1 --branch rust-v0.180.0-alpha.5.1 https://github.com/openai/codex.git ../codex-ccm-upstream
"$PY" scripts/apply_patch.py ../codex-ccm-upstream --macos
"$PY" macos/build.py ../codex-ccm-upstream
```

If ChatGPT is outside `/Applications`, pass `--desktop "/path/to/ChatGPT.app"` to the last command. The build reuses the installed Code Mode host, resources and ripgrep. The resulting app is signed locally and contains files specific to that installation. Keep it on this Mac.

Optional checks use a temporary profile and a local Responses server. They do not consume model quota.

```sh
ENGINE=$("dist/Codex + CCM.app/Contents/MacOS/Launcher" --check)
"$PY" tests/run_engine.py "$ENGINE"
```

<a id="check"></a>
## Проверка / Check

Move `dist/Codex + CCM.app` to `~/Applications`. Finish any running tasks, quit ChatGPT with ⌘Q and open **Codex + CCM**. The **CCM ✓** menu item confirms which app-server Desktop launched. Select GPT-6.3 Astra in a persistent local chat. After the first reply ask the agent to run

```sh
~/.local/share/codex-ccm/bin/python -I -m codex_ccm.blocks plan
```

Choose **CCM Stats** in the menu bar for the local dashboard. The Mac engine stores visibility and accounting metadata under `$CODEX_HOME/ccm-macos`. Original tool results stay in the Codex session logs. Keep logs and dashboard URLs private.

## Возврат / Rollback

Quit ChatGPT with ⌘Q and open the regular app. Both modes use the same profile. Consider `/compact` before switching a long chat back to the stock engine, which will see the hidden results again. If a Desktop update changes the build number or CLI manifest, use the regular app until you rebuild against a compatible version.

To uninstall, remove the launcher and its dedicated virtual environment. To undo the source patch in the separate Codex clone, run `python3 scripts/apply_patch.py ../codex-ccm-upstream --macos --reverse`.
