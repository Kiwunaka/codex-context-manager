<p align="center"><strong>English</strong> &nbsp; / &nbsp; <a href="README.md">Русский</a> &nbsp; · &nbsp; <a href="https://github.com/Kiwunaka/codex-context-manager/releases/tag/v13.0.0">Stable v13.0.0</a></p>

<p align="center"><img src="docs/ccm.svg" width="100%" alt="CCM — Codex Context Manager"></p>

**CCM reduces token use in Codex Desktop.** A modified open-source engine selects relevant lines from long tool results before the model sees them. The agent can retrieve the originals from local history.

<p align="center">
  <a href="https://github.com/Kiwunaka/codex-context-manager/releases/download/v13.0.0/CCM-Setup-x64.exe"><img src="docs/download-en.svg" width="290" alt="Download for Windows x64"></a>
</p>
<p align="center">
  <a href="docs/windows.md#english">Setup &amp; rollback</a> &nbsp; · &nbsp;
  <a href="docs/macos.md#english">macOS · Apple Silicon</a> &nbsp; · &nbsp;
  <a href="https://github.com/Kiwunaka/codex-context-manager/releases/download/v13.0.0/CCM-v13.html">Offline report</a> &nbsp; · &nbsp;
  <a href="https://github.com/Kiwunaka/codex-context-manager/releases/download/v13.0.0/SHA256SUMS.txt">SHA&#8209;256</a>
</p>

In our [Astra Medium tests](#results), v13 used **61% fewer estimated credits** on a long session and **19% fewer** on short tasks compared with CCM off. All three modes passed the same checks.

## Start with one thread

1. Open **Codex Desktop** from the Microsoft Store once. Finish your tasks and quit the app fully.
2. Run [CCM-Setup-x64.exe](https://github.com/Kiwunaka/codex-context-manager/releases/download/v13.0.0/CCM-Setup-x64.exe). It installs for your Windows account. No separate Rust or Python setup is required.
3. Launch **Codex + CCM**. Choose **GPT-6.3 Astra** and send a message in a new persistent local thread. After the first reply, ask the agent to run the check below.

> Run `ccm-blocks.exe plan`. Show the current context size and the share of input served from cache.

**CCM Stats** opens the local dashboard in your browser. The dashboard is in Russian. For a side panel, ask the agent to run `ccm-blocks.exe panel` and open the resulting URL in Codex on the right. The stock context indicator keeps its usual behavior.

**To switch back**, quit the app and use the original Codex shortcut. The installer leaves your account, model, history and context limits in place. The Store app and the CCM engine update independently.

> **Compatibility** · Windows x64, tested with Desktop 26.1215.2850.0. The installer is unsigned. Check its [SHA-256](https://github.com/Kiwunaka/codex-context-manager/releases/download/v13.0.0/SHA256SUMS.txt) before running it. Model access is separate. CCM is an independent project.

## What changed in v13

Codex selected 509 skills in our test environment. Repeating the folder and plugin name for each one took up much of the first request. CCM now writes shared paths once per group. Entries with unusual paths keep their full form.

| First request | v12 | v13 | Reduction |
|:--|--:|--:|--:|
| Skill catalog, estimated tokens | 14,370 | **6,298** | 56.2% |
| Mean input on short tasks, tokens | 35,079 | **27,012** | 23.0% |

Expanding the grouped catalog restored **509 of 509** names and paths in the same order. In separate live checks, Astra found **11 of 11** requested name and path pairs with each version. The first request had a cold cache. Smaller skill lists and warm threads can save less.

<a id="results"></a>
## Live benchmark · Astra Medium

<picture>
  <source media="(max-width: 600px)" srcset="docs/credits-en-small.svg">
  <img src="docs/credits-en.svg" alt="Estimated Standard credits per run. Long session, 163.75 to 63.68. Short tasks, 9.36 to 7.54." width="100%">
</picture>

**550k tokens of background code** · The agent explored a Python project, made five changes and ran its own tests. Each mode had one run. We graded snapshots independently.

| Mode | Credits¹ | Time | Cached input | Compactions | Checks |
|:--|--:|--:|--:|--:|--:|
| CCM off | 163.75 | 238.5 s | 81.11% | 1 | 44/44 |
| v12 | 67.18 | 215.8 s | 90.90% | 0 | 44/44 |
| **v13** | **63.68** | 226.0 s | 90.29% | 0 | 44/44 |

v13 used **61.11% fewer credits than the control** and 5.21% fewer than v12. It took 10.2 seconds longer than v12. One v13 test overlapped with independent grading on the same machine.

**Short tasks** · Latency validation and free capacity calculation, each run twice per mode in fresh threads. The table shows means and total checks across four runs.

| Mode | Credits¹ | Time | Cached input | Checks |
|:--|--:|--:|--:|--:|
| CCM off | 9.36 | 38.3 s | 79.51% | 30/30 |
| v12 | 9.71 | 47.6 s | 82.10% | 30/30 |
| **v13** | **7.54** | 40.7 s | 81.28% | 30/30 |

v13 used **19.38% fewer credits than the control** and 22.30% fewer than v12. The control was 2.4 seconds faster on average. These timings depend on test execution and service latency.

¹ Standard credits estimated from recorded token counts, including cached input, repeat requests, retrieved text and output. Subscription quota was not measured. The control used the v12 engine with CCM disabled. The benchmark used a 500k window with automatic compaction at 350k.

[Download the interactive report](https://github.com/Kiwunaka/codex-context-manager/releases/download/v13.0.0/CCM-v13.html) · [17 runs in CSV](benchmarks/data/v13-development.csv) · [Methodology in Russian](benchmarks/README.md#v13)

<details>
<summary>Earlier endurance test · 2,000 requests in one thread</summary>

In the [v11 experiment](benchmarks/README.md#v11), Astra completed 1,900 short coding tasks and 100 memory checks with four batches of hidden outputs and no automatic compactions. All 100 protected markers were found. There was no matched control for that run, so it cannot establish a savings percentage.

</details>

## How CCM handles context

| When | What CCM does |
|:--|:--|
| A tool returns a long result | Keeps relevant lines and boundaries. Use `# CCM_FULL` to skip CCM filtering for a command. Tool limits still apply. |
| The agent needs a missing detail | Searches the local session log and returns a short excerpt. Retrieved text counts toward input. |
| The thread approaches its limit | Estimates the cost of losing a cached prefix before hiding selected older results. Hidden entries in the current window can be restored. |

Original tool results stay in Codex logs. CCM keeps local indexes and usage data under `CODEX_HOME/ccm`. Recovered excerpts may be sent to the model. Keep logs, credentials and dashboard URLs private.

## Build and verify

Run `python benchmarks/verify.py` from the repository root to recalculate the published metrics without model calls. The public data contains counters and scores. The original private sessions stay local.

[Build from source](docs/install.md#english) · [Windows packaging](windows/) · [Rust patch](patches/ccm-v13.patch) · [Engine tests](tests/) · [Earlier benchmarks](benchmarks/README.md#reports)

[Contribute](CONTRIBUTING.md) · [Report a bug](https://github.com/Kiwunaka/codex-context-manager/issues/new/choose) · [Apache-2.0](LICENSE) · [Third-party notices](NOTICE)
