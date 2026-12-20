# CCM для Codex Desktop · Windows x64

[Скачать CCM-Setup-x64.exe](https://github.com/Kiwunaka/codex-context-manager/releases/latest/download/CCM-Setup-x64.exe) · [Релизы](https://github.com/Kiwunaka/codex-context-manager/releases) · [English](#english)

## Установка

1. Установите Codex Desktop из Microsoft Store и откройте его хотя бы один раз. Дождитесь окончания работы и полностью закройте Codex через «Выход».
2. Скачайте и запустите **CCM-Setup-x64.exe**. Установка в профиль пользователя проходит автоматически. Python, Rust и Node.js устанавливать не нужно.
3. В следующий раз открывайте **Codex + CCM**. Для запуска с обычным движком полностью закройте приложение и воспользуйтесь привычным ярлыком Codex.

Установщик не подписан сертификатом издателя. Windows может показать предупреждение. Используйте файлы из релизов этого репозитория и проверяйте контрольную сумму. Если политика компьютера блокирует запуск, не отключайте защиту.

## Как проверить

Выберите GPT-6.3 Astra, откройте обычный локальный чат, отправьте первое сообщение и дождитесь ответа. Следующим сообщением попросите агента выполнить команду.

```text
Выполни ccm-blocks.exe plan и покажи объём контекста и долю кэша.
```

Команда обращается к индексу текущего чата. Если индекса нет, проверьте, что открыли приложение через **Codex + CCM**, выбрали Astra и используете постоянный локальный чат. Автоматический режим протестирован для `gpt-6.3-astra`. Модель и доступ к ней в поставку не входят.

**CCM Stats** открывает локальную статистику последних чатов в браузере. Чтобы увидеть только текущий чат в правой панели Codex, если в нём доступен встроенный браузер, попросите агента выполнить следующее.

```text
Выполни ccm-blocks.exe panel и открой полученный локальный URL через open_in_codex как browser с placement right. Не открывай внешний браузер.
```

Адрес временный и предназначен только для этого компьютера. Не публикуйте его, свои настройки и журналы. Штатный круговой индикатор в этой версии сохраняет обычное поведение. Для управления через чат доступны [команды контроллера](design.md). В Windows замените префикс `python -I -m codex_ccm.blocks` на `ccm-blocks.exe`.

## Что меняется

- Программа устанавливается в `%LOCALAPPDATA%\Programs\CodexCCM`. Ярлыки появляются на рабочем столе и в меню «Пуск». Для отдельного запуска через CCM лаунчер задаёт путь к движку в `CODEX_CLI_PATH` и добавляет утилиты CCM в PATH процесса.
- Лаунчер использует уже установленный Desktop и копирует из него необходимые вспомогательные программы рядом с движком CCM. Интерфейс, аккаунт, история и настройки остаются штатными. Установщик не меняет `config.toml`, модель и пороги автосжатия. В экспериментах использовалось окно 500k и автосжатие 350k.
- Результаты команд остаются в стандартных журналах. Индексы и статистика CCM хранятся в `CODEX_HOME/ccm`. Локальный поиск может вернуть фрагмент истории модели. [Подробности](design.md)
- Проверена Windows x64 с пакетом Desktop `26.1215.2850.0`. Движок CCM основан на открытом Codex CLI `0.178.0-alpha.5`. Microsoft Store обновляет приложение по обычным правилам. Движок CCM обновляется отдельно новым установщиком. Если после обновления Desktop не удалось подтвердить запуск CCM, используйте обычный ярлык до выхода совместимого релиза.

## Удаление

Закройте Codex и вкладки статистики. В «Параметры → Приложения → Установленные приложения» удалите **Codex Context Manager**. Удаляются программа и её ярлыки. История, настройки и локальные индексы сохраняются. Чтобы просто перестать пользоваться CCM, достаточно закрыть приложение и открыть обычный Codex.

<a id="english"></a>
## Windows quick start

Install and open Microsoft Store Codex Desktop at least once on Windows x64. Quit it fully. Download [CCM-Setup-x64.exe](https://github.com/Kiwunaka/codex-context-manager/releases/latest/download/CCM-Setup-x64.exe) from this repository and run it. The installer is unsigned and installs for the current user. No Python or Rust installation is required.

Use **Codex + CCM** to start the official Desktop UI with the bundled CCM engine. **CCM Stats** opens a private loopback dashboard in your browser. The UI of the dashboard is in Russian. In a persistent local Astra thread, ask Codex to run `ccm-blocks.exe plan` after the first response. The stock context indicator is unchanged.

The Store app and the CCM engine update independently. Your model, settings and context limits stay as configured. If compatibility breaks, quit Codex and use the original shortcut. To uninstall, close Codex and remove **Codex Context Manager** through Windows Settings. Session data and CCM indices are retained.
