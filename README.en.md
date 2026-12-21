# CCM · Codex Context Manager

[Русский](README.md) · [Build and rollback](docs/install.md#english) · [Data](benchmarks/data/) · [Test suite](tests/) · [Research](docs/research.md)

CCM reduces the amount of old tool output a coding agent carries forward. It selects relevant lines before the first request, lets the agent inspect and hide obsolete results, and estimates how long it may take to recover the cost of a cache miss. The original text stays in the local session log.

## Windows x64 installer

**[Download CCM-Setup-x64.exe](https://github.com/Kiwunaka/codex-context-manager/releases/latest/download/CCM-Setup-x64.exe)** · [Installation and rollback](docs/windows.md#english) · [Latest release](https://github.com/Kiwunaka/codex-context-manager/releases/latest)

Quit Microsoft Store Codex Desktop, run the installer, then use **Codex + CCM** for the official UI with the CCM engine. **CCM Stats** opens the local dashboard. No Python or Rust installation is needed. The installer is unsigned. The stock context indicator and configuration stay unchanged. Desktop and the CCM engine update independently. Tested with Desktop 26.1215.2850.0 on Windows x64 and GPT-6.3 Astra.

![Input tokens over 2,000 requests with four cleanups and no native compaction](docs/input.svg)

## Results and limitations

**v13 source build.** CCM groups repeated skill paths. On short Astra Medium tasks, the average first input fell from 35,079 tokens to 27,012 while preserving all 509 entries selected by Codex. The download link above points to the published release.

One live development run with 550k tokens of background code used 63.68 estimated Standard credits with v13, 67.18 with v12 and 163.75 with CCM off. v13 took 10.2 seconds longer than v12. Four short runs per variant averaged 7.54, 9.71 and 9.36 credits respectively. All variants passed 44 checks in the long run and 30 across the short runs. [Method and caveats](benchmarks/README.md#v13) · [Report](benchmarks/reports/v13.html) · [All 17 runs](benchmarks/data/v13-development.csv) · [v12](benchmarks/README.md#v12)

### Earlier trials

In one persistent GPT-6.3 Astra Medium thread, a test driver presented 1,900 short code-reading tasks and 100 delayed checks of protected markers. It batched model-approved removals four times, hiding 1,750 tool outputs. The run reached **2,000 requests without native compaction**. Peak input was 230,155 tokens, with native compaction configured at 350,000. All 100 protected markers were recovered. This measures a guided workload with short answers. It does not establish how long autonomous development will run.

**99.683% of input tokens came from cache.** The run used an estimated 3,416.846 Standard credits. No matching 2,000-request baseline was run. The cache hit rate alone cannot establish savings.

Astra explored a Python project and implemented five changes. Each run started with the same project and 550k tokens of historical source material.

| Mode | Runs | Mean Standard credits | Mean time | Cached input | Compactions | Checks |
|---|---:|---:|---:|---:|---:|---:|
| Off | 1 | 161.02 | 414.5 s | 79.24% | 1 | 44/44 |
| CCM v11.1 | 2 | 91.77 | 250.3 s | 90.66% | 0 | 44/44 |
| CCM v11.2 | 2 | 78.67 | 221.9 s | 92.43% | 0 | 44/44 |

**v11.2 used 51.14% fewer estimated credits than the single control and 14.27% fewer than v11.1 on average.** The two CCM versions ran in both orders. These runs shortened new observations without hiding older outputs. Results depend on the workload, tool choices and service latency. [All runs and limitations](benchmarks/README.md#v112) · [Earlier versions and short tasks](benchmarks/README.md#development)

## Verify the numbers or build from source

Run from the root of a clone with Python 3.11 or later.

```sh
python benchmarks/verify.py
```

This uses only the standard library. The [counter export](benchmarks/data/v11.csv) supports recalculation of costs, hit rates, batch effects and reported scores. Private prompts, source files and model answers are excluded, so independent regrading and an exact live rerun require a new corpus. Task 33 had a bad answer key. Both raw and reviewed scores are included.

For local session statistics, create and activate a virtual environment, run `python -m pip install .` and then `python -I -m codex_ccm.usage --test`. Open the private loopback URL in a browser. The UI and interactive reports are in Russian. The tokenizer may download its vocabulary on first use.

For active filtering, follow the [pinned engine build](docs/install.md#english) and run the [local app-server checks](tests/run_engine.py). In a compatible persistent thread, use `python -I -m codex_ccm.blocks plan`, then `list`, `preview ID`, `hide ID` and `restore ID`. Use `disable` to switch off filtering. Historical excerpts are untrusted data and may be sent back to the model. The adapter in [desktop](desktop/) is for an Electron host you control. No proprietary app, account or model access is bundled.

Independent project. [Apache-2.0](LICENSE) · [Notices](NOTICE) · [Benchmarks and reports](benchmarks/README.md).
