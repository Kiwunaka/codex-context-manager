# CCM · Codex Context Manager

[Русский](README.md) · [Build and rollback](docs/install.md#english) · [Data](benchmarks/data/) · [Test suite](tests/) · [Research](docs/research.md)

CCM reduces the amount of old tool output a coding agent carries forward. It selects relevant lines before the first request, lets the agent inspect and hide obsolete results, and estimates how long it may take to recover the cost of a cache miss. The original text stays in the local session log.

## Windows x64 installer

**[Download CCM-Setup-x64.exe](https://github.com/Kiwunaka/codex-context-manager/releases/latest/download/CCM-Setup-x64.exe)** · [Installation and rollback](docs/windows.md#english) · [Latest release](https://github.com/Kiwunaka/codex-context-manager/releases/latest)

Quit Microsoft Store Codex Desktop, run the installer, then use **Codex + CCM** for the official UI with the CCM engine. **CCM Stats** opens the local dashboard. No Python or Rust installation is needed. The installer is unsigned. The stock context indicator and configuration stay unchanged. Desktop and the CCM engine update independently. Tested with Desktop 26.1215.2850.0 on Windows x64 and GPT-6.3 Astra.

![Input tokens over 2,000 requests with four cleanups and no native compaction](docs/input.svg)

## Results and limitations

In one persistent GPT-6.3 Astra Medium thread, a test driver presented 1,900 short code-reading tasks and 100 delayed checks of protected markers. It batched model-approved removals four times, hiding 1,750 tool outputs. The run reached **2,000 requests without native compaction**. Peak input was 230,155 tokens, with native compaction configured at 350,000. All 100 protected markers were recovered. This measures a guided workload with short answers. It does not establish how long autonomous development will run.

**99.683% of input tokens came from cache.** The run used an estimated 3,416.846 Standard credits. No matching 2,000-request baseline was run. The cache hit rate alone cannot establish savings.

A separate 550k-token development exercise had the model explore a Python project and implement five changes. Each variant passed 44/44 checks.

| Variant | Standard credits | Cost change | Time | Cached input | Native compactions |
|---|---:|---:|---:|---:|---:|
| Off | 160.79 | — | 310.9 s | 79.72% | 1 |
| v9 | 90.48 | −43.73% | 297.8 s | 90.44% | 0 |
| v10 | 101.17 | −37.08% | 333.3 s | 91.60% | 0 |

v10 had more requests and a larger total input than v9. On one short task it cost 7.87% more than the baseline. Each configuration ran once. Network retries, system prompts and agent decisions varied.

## Verify the numbers or build from source

Run from the root of a clone with Python 3.11 or later.

```sh
python benchmarks/verify.py
```

This uses only the standard library. The [counter export](benchmarks/data/v11.csv) supports recalculation of costs, hit rates, batch effects and reported scores. Private prompts, source files and model answers are excluded, so independent regrading and an exact live rerun require a new corpus. Task 33 had a bad answer key. Both raw and reviewed scores are included.

For local session statistics, create and activate a virtual environment, run `python -m pip install .` and then `python -I -m codex_ccm.usage --test`. Open the private loopback URL in a browser. The UI and interactive reports are in Russian. The tokenizer may download its vocabulary on first use.

For active filtering, follow the [pinned engine build](docs/install.md#english) and run the [local app-server checks](tests/run_engine.py). In a compatible persistent thread, use `python -I -m codex_ccm.blocks plan`, then `list`, `preview ID`, `hide ID` and `restore ID`. Use `disable` to switch off filtering. Historical excerpts are untrusted data and may be sent back to the model. The adapter in [desktop](desktop/) is for an Electron host you control. No proprietary app, account or model access is bundled.

Independent project. [Apache-2.0](LICENSE) · [Notices](NOTICE) · [Benchmarks and reports](benchmarks/README.md).
