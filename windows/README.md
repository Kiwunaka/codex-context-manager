# Windows packaging

**[Готовый установщик Windows x64](https://github.com/Kiwunaka/codex-context-manager/releases/latest/download/CCM-Setup-x64.exe)** · [Как установить и удалить](../docs/windows.md)

These instructions are for maintainers. The installer contains the patched open-source Codex engine, the Python runtime, the CCM controller and the local statistics UI. It uses the official Microsoft Store app already present on the user's machine. No part of the installed Desktop package is uploaded with a release.

## Build from a clean workspace

Use Windows x64, PowerShell, Python 3.12, Rust 1.99.1, the [native Codex build prerequisites](../docs/install.md#engine), cargo-about 0.9.1 and Inno Setup 6 with Russian language support. Use a neutral build directory and toolchain paths. Rust embeds compiler, dependency and source paths in binaries. Check the release for personal paths before publishing.

Run from the root of CCM with a clean virtual environment. Set `CCM_BUILD` to a fresh absolute build directory outside the source tree. Use a separate Cargo home with no credentials. Check each command's exit status before continuing.

```powershell
$env:CCM_BUILD = 'C:\ccm-build'
$env:CARGO_HOME = Join-Path $env:CCM_BUILD 'cargo'
$env:CARGO_TARGET_DIR = Join-Path $env:CCM_BUILD 'target'
$env:CARGO_PROFILE_DEV_DEBUG = '0'
$env:CARGO_INCREMENTAL = '0'
$repo = (Get-Location).Path
python -m pip install pyinstaller==6.18.0 psutil==7.2.2 tiktoken==0.13.0 Pillow==12.3.0
git clone --branch rust-v0.178.0-alpha.5 --depth 1 https://github.com/openai/codex.git "$env:CCM_BUILD/upstream"
python scripts/apply_patch.py "$env:CCM_BUILD/upstream" --windows-installer
Push-Location "$env:CCM_BUILD/upstream/codex-rs"
cargo +1.99.1 build --locked -p codex-cli --bin codex
cargo-about generate --manifest-path cli/Cargo.toml -c "$repo/windows/about.toml" --locked --target x86_64-pc-windows-msvc -o "$env:CCM_BUILD/RUST-NOTICES.txt" "$repo/windows/notices.hbs"
Pop-Location
python windows/package.py
python tests/run_engine.py "$env:CCM_BUILD/target/debug/codex.exe" --controller "$env:CCM_BUILD/dist/tools/ccm-blocks.exe"
ISCC.exe windows/installer.iss
Get-FileHash "$env:CCM_BUILD/release/CCM-Setup-x64.exe" -Algorithm SHA256
```

The Windows patch option changes the agent-facing commands to `ccm-blocks.exe`. Use the same option with `--reverse` to revert it. The published Windows build used a local Rusty V8 checkout and cached V8 binaries. The commands above use upstream Cargo's pinned sources and require network access to populate a new cache. The Python build retrieves the vocabulary using tiktoken's built-in digest check and bundles it for offline use.

## Release checks

Install the artifact on a clean Windows profile with the Store app installed. Check both shortcuts and verify `ccm-blocks.exe doctor` from the installed tools directory. Run `CCM.exe --self-test` to start a separate empty Desktop profile under the temporary directory. Inspect its local `connected.json` for the child process IDs and confirm the local connection in the test startup log. Do not publish that profile. Close the test instance, uninstall and check that the app, chat data and user configuration are intact.

The normal launcher changes environment variables only for Desktop and its child processes. It checks for a running Store app before launching and waits for a descendant app-server using the expected executable. Local helpers are copied beside the CCM engine from the detected Desktop resources. The packaged statistics and controller executables share a private runtime. The optional Electron adapter from the source tree is not included.
