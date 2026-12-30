# Сборка из исходников, проверка и откат

[Сборка для macOS на Apple Silicon](macos.md)

**[Для Windows x64 есть готовый установщик](windows.md)**. Инструкция ниже нужна для ручной сборки или установки отдельной панели на Python.

[Главная](../README.md) · [Команды CCM](design.md) · [English instructions](#english)

Проверено на Windows x64, Python 3.12 и открытом Codex CLI `rust-v0.178.0-alpha.5`. Команды ниже выполняются в PowerShell. Другие версии движка требуют проверки совместимости.

<a id="panel"></a>
## 1. Локальная панель

Установите Git и Python 3.11 или новее. Используйте отдельное окружение, чтобы команда `python -I -m codex_ccm.blocks` находила установленный пакет из любого проекта.

```powershell
git clone https://github.com/Kiwunaka/codex-context-manager.git
Set-Location codex-context-manager
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install .
python -I -m codex_ccm.usage --test
```

Откройте напечатанную ссылку в браузере на этом компьютере. Ссылка с временным ключом даёт доступ к статистике, не отправляйте её другим. Панель читает последние локальные чаты из `CODEX_HOME/sessions`, по умолчанию из `~/.codex/sessions`. При первом запуске `tiktoken` может загрузить словарь `o200k_base`. Остановить сервер можно через Ctrl+C.

В режиме просмотра панель не меняет сессии. Для расчёта расхода нужны записи `token_usage_record`. Если их нет, проверьте формат истории своей версии Codex. Если у вас новый профиль без чатов, для знакомства используйте [готовый отчёт](../benchmarks/reports/v11.html). На GitHub нажмите Download raw file и откройте файл локально.

<a id="engine"></a>
## 2. Отдельная сборка движка

Понадобятся rustup, указанный в `codex-rs/rust-toolchain.toml` Rust 1.99.1 и инструменты сборки Codex. На Windows подготовьте MSVC Build Tools для C++, Windows SDK, CMake и Ninja. Проверьте [инструкции подходящей версии Codex](https://github.com/openai/codex/tree/9776d3c2ab8e0f822058177ea4db70103e76fcd6/codex-rs). Сборка загружает зависимости и может занять десятки гигабайт.

Из корня CCM выполните следующие команды по порядку. При ошибке остановитесь и проверьте её причину.

```powershell
git clone --branch rust-v0.178.0-alpha.5 --depth 1 https://github.com/openai/codex.git ../codex-ccm-upstream
python scripts/apply_patch.py ../codex-ccm-upstream --check
python scripts/apply_patch.py ../codex-ccm-upstream
Push-Location ../codex-ccm-upstream/codex-rs
cargo +1.99.1 build --locked -p codex-cli --bin codex
Pop-Location
$engine = (Resolve-Path ../codex-ccm-upstream/codex-rs/target/debug/codex.exe).Path
& $engine --version
```

Скрипт сверяет commit `9776d3c2ab8e0f822058177ea4db70103e76fcd6` и требует чистое дерево для установки. Если у вас задан `CARGO_TARGET_DIR`, собранный файл находится в его подкаталоге `debug`. Для конфигурации с отдельным хостом Code Mode в каталоге `codex-rs` также соберите `cargo +1.99.1 build --locked -p codex-code-mode-host`. Для интерактивного запуска под Windows могут потребоваться штатные вспомогательные программы песочницы из той же версии Codex. Сохраняйте свои обычные настройки разрешений.

При проверке сборки на Windows использовались локальная копия зависимости Rusty V8 и кэш её артефактов. В патче нет изменений Cargo или адресов локальных зависимостей. Сборка со скачиванием всех зависимостей с нуля отдельно не проверялась.

<a id="tests"></a>
## 3. Проверка без платных запросов

```powershell
python benchmarks/verify.py
python -m unittest discover -s tests -v
python tests/run_engine.py "$engine"
```

Первый скрипт пересчитывает опубликованные метрики на чистом Python. Второй проверяет контроллер и учёт токенов. Третий запускает реальный `codex app-server` с отдельным временным профилем и тестовым поставщиком на `127.0.0.1`. Он проверяет содержимое запросов, которые получит модель. Для отдельного сценария добавьте `--case retrieval`, `focus`, `excerpt`, `visibility`, `limit250`, `limit350` или `catalog`. В режиме `catalog` проверяются имена, порядок и пути навыков после обратного разворачивания. Для установки зависимостей и первой загрузки словаря может понадобиться интернет.

## 4. Первый рабочий чат

Для начала используйте отдельное тестовое рабочее пространство и отдельный `CODEX_HOME`. В новом терминале активируйте то же окружение, определите `$engine` как выше и выберите новый путь для профиля. Обычная авторизация и доступ к модели требуются отдельно. Живые запросы расходуют квоту.

```powershell
$env:CODEX_HOME = Join-Path $HOME '.codex-ccm-demo'
New-Item -ItemType Directory -Path $env:CODEX_HOME -ErrorAction Stop
```

В новом файле `config.toml` этого профиля задайте проверенные параметры, если модель доступна вашему аккаунту.

```toml
model = "gpt-6.3-astra"
model_reasoning_effort = "medium"
model_context_window = 500000
model_auto_compact_token_limit = 350000
```

Запустите `& $engine` в нужной директории. Попросите агента выполнить `python -I -m codex_ccm.blocks plan` после первого завершённого запроса. Для активного управления нужен постоянный чат с `CODEX_THREAD_ID`. На Astra индекс создаётся автоматически. Если его нет, проверьте, какой процесс обслуживает этот чат, и видит ли он Python из вашего окружения. Само появление панели не подтверждает, что используется изменённый движок.

В собственной оболочке настройте запуск этого же файла с аргументом `app-server`. [Интеграция Electron](../desktop/README.md) описана отдельно.

## Откат и обновление

- Вернуть выбранные результаты в текущем окне можно командой `python -I -m codex_ccm.blocks restore ID`. Для отключения фильтра в чате выполните `python -I -m codex_ccm.blocks disable`.
- Чтобы вернуться на обычный движок, завершите тестовую сессию, закройте её терминал и запустите привычный Codex. В собственной оболочке верните прежний путь к движку.
- Чтобы снять патч в отдельном клоне, выполните `python scripts/apply_patch.py ../codex-ccm-upstream --reverse`. Уже собранный исполняемый файл от этого не изменится. История чатов останется на диске.
- Для новой базы нужен новый проверенный патч. Официальное приложение обновляется отдельно. Установка этого проекта не перезаписывает его файлы.

<a id="english"></a>
## English quick start

[Build on macOS (Apple Silicon)](macos.md#english)

From the repository root, activate a fresh Python 3.11+ virtual environment first. Run the following in a shell with Git, rustup and the native build dependencies of the pinned Codex revision. The example uses PowerShell on Windows.

```powershell
python -m pip install .
python benchmarks/verify.py
python -m unittest discover -s tests -v
git clone --branch rust-v0.178.0-alpha.5 --depth 1 https://github.com/openai/codex.git ../codex-ccm-upstream
python scripts/apply_patch.py ../codex-ccm-upstream --check
python scripts/apply_patch.py ../codex-ccm-upstream
Push-Location ../codex-ccm-upstream/codex-rs
cargo +1.99.1 build --locked -p codex-cli --bin codex
Pop-Location
python tests/run_engine.py ../codex-ccm-upstream/codex-rs/target/debug/codex.exe
```

The Windows validation used a local Rusty V8 dependency and cached artifacts. The public patch leaves Cargo dependencies unchanged. Only the pinned revision has been tested. Use a separate profile via `CODEX_HOME`. The tested Astra profile above used a 500k nominal window and a 350k auto-compaction threshold. A live run requires your own model access and consumes quota. The tests use a local mock model.

Run the new executable directly or point your own host at its `app-server` subcommand. Keep the virtual environment on PATH. The patch does not change stock Desktop. To roll back, switch to the original executable and profile. Run `python scripts/apply_patch.py ../codex-ccm-upstream --reverse` to undo the source changes in the clone.
