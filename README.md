# CampaignPilot AI

**A local AI assistant for choosing which ads to fund, where to run them and how much budget to hold back.**

Built by [Soumyadip Paria](https://github.com/SOUMYA3657) for HackerRank Orchestrate, December 2026. The challenge uses synthetic performance data across 30 client campaigns. This repository contains the Python implementation and documentation. The original dataset is distributed separately.

[Quick start](#quick-start) · [Full run](#full-model-assisted-run) · [Architecture](docs/architecture.md) · [Evaluation](#evaluation-and-results) · [Troubleshooting](#troubleshooting)

## A decision in practice

In the worked Starbucks example, a Boston video costs $6 per fulfilled order but has a 12% uninstall rate. The client allows at most 10%. The text ad costs $9 per order and has a 4% uninstall rate. The planner funds the text ad and respects its $55 cap. A Seattle video receives $110. The other Seattle ad has an unsettled uninstall report.

| Budget | Boston text | Seattle video | Held back |
|---:|---:|---:|---:|
| $180 | $55 | $110 | **$15** |

The planner can recommend a future test without spending the client's remaining money on it. It never books live advertising.

## How the agent works

![CampaignPilot data flow from campaign evidence and local models to checked plans](docs/diagrams/architecture.svg)

Python coordinates two local models through Ollama. Qwen 2.5 1.5B identifies useful evidence and drafts potential edits. Moondream describes sampled images and frames. Python computes performance, enforces supported constraints and checks the plan. The models do not directly set spending amounts.

- **Evidence** — Read the brief and original SQLite tables. Restrict deliveries and published reports to the request's decision date. Track future settlement separately.
- **Performance** — Calculate cost per outcome, confirmed outcomes or net contribution. Check the secondary metric with its specified inequality.
- **Creative** — Use ad copy, timestamped previews and unverified caption candidates. Segment clicks help identify an edit to test. They cannot establish a fulfilled-order lift.
- **Comparison** — Preserve both arms and point out potential assignment overlap. Avoid attributing the performance of a whole ad to one changed detail.
- **Allocation** — Rank eligible candidates, apply supported caps and retain the unallocated amount. A refinement step handles selected language-specific conditions such as placement terms and per-arm test prices.
- **Evaluation** — Record checks, review flags, evidence references and token usage alongside the predictions.

See [all five integration diagrams and the module map](docs/architecture.md).

## Quick start

Use Python 3.12, Git and the [official starter repository](https://github.com/interviewstreet/hackerrank-orchestrate-december26). The offline path uses the Python standard library. Full inference also needs OpenCV and [Ollama](https://ollama.com/download). Run commands from the directory containing this README and the code folder.

### 1. Prepare the dataset

Download or clone this project, then open its root in a terminal. Obtain the official starter only if you have access. On Windows PowerShell, run the following once when there is no existing dataset folder.

```powershell
git clone --depth 1 https://github.com/interviewstreet/hackerrank-orchestrate-december26.git ../orchestrate-starter
Copy-Item -Recurse ../orchestrate-starter/dataset ./dataset
Test-Path ./dataset/marketing_requests.csv
```

If you already have the official checkout, copy its dataset directory directly. Preserve the eight SQLite databases, CSVs, campaign_briefs and media folders. The template belongs at dataset/output.csv. The generated predictions belong at the project root.

### 2. Create an environment

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**macOS or Linux**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
```

### 3. Check the archive and run offline

```bash
python code/check_archive.py
python code/check_metrics.py
python code/check_optimizer.py
python code/main.py --offline
```

Open dry-run/output.csv and dry-run/evaluation/evaluation.md. The offline run skips model calls and uses fallback logic. It validates the pipeline and does not reproduce the model-assisted creative decisions.

## Full model-assisted run

### 1. Install dependencies and models

Install and start Ollama first. Make sure its API is reachable at 127.0.0.1 on port 11434. The default setup uses no external API key.

```bash
python -m pip install -r code/requirements.txt
ollama pull qwen2.5:1.5b
ollama pull moondream
ollama list
python code/check_model.py
```

The development laptop ran these models sequentially on a GTX 1650 with 4 GB VRAM. Actual memory use and latency depend on the machine. If memory is tight, run `ollama stop qwen2.5:1.5b` after the smoke test.

### 2. Prepare visual evidence

```bash
python code/media_scan.py
python code/vision.py
python code/vision.py --all
python code/recover_vision.py
ollama stop moondream
```

Inspect media-review/index.html for frames and media-review/vision-merged.html for captions. The live runner needs media-review/vision-merged.json even when the initial pass has no errors. The recovery command creates it. Inspect unresolved items in media-review/vision-remaining.json.

### 3. Run all requests

```bash
python code/main.py
```

The program writes the following local artifacts. Back up earlier outputs before running again.

| Path | Contents |
|---|---|
| output.csv | One row per request, including allocation, remaining dollars, decision metrics, creative suggestions, comparisons, evidence and rationale |
| code/evaluation/evaluation.md | Per-case verdicts and review reasons |
| code/evaluation/traces.jsonl | Structured campaign decisions and model usage |
| code/evaluation/usage_report.md | Recorded Qwen calls, token totals and local API fees |
| run-cache/ | Reusable intermediate results |
| code.zip | Local challenge package with run artifacts. Keep private. |

Rerun the same command to resume. The cache key includes Python sources and merged captions. It does **not** cover every dataset or model change. Move run-cache aside before changing data or models. Move dry-run/run-cache separately for offline reruns. Use normal Python execution because some checks use assertions.

## Evaluation and results

| Evidence from development | Observed result | Interpretation |
|---|---:|---|
| Worked metric pairs | 270 / 270 | Two-decimal agreement on sample metrics |
| Baseline allocations | 37 / 37 | Exact sample allocations and remaining balances |
| Initial full sample routing | 32 / 37 | Live routing before rule adjustments |
| Routing replay | 37 / 37 | Same saved responses after tuning on these examples |
| Usable caption records by unique preview | 260 / 266 | Coverage only. Six previews remained unresolved. |
| Revised campaign export | 500 rows | 324 rows flagged for review |

These are development checks on the supplied archive. They do not measure hidden-test accuracy. The revised export reused earlier model decisions. The recorded Qwen run used 745 successful calls and 176,171 tokens. Local API charges were $0. This excludes vision preprocessing, failed attempts, electricity and hardware. A fresh run may differ.

For deeper checks, run `python code/check_comparisons.py`, `python code/check_finance.py` and `python code/check_controller.py --all`. The controller check requires Ollama. Run `python code/replay_routes.py` afterward to evaluate saved responses.

## Limitations and safe use

- Greedy allocation assumes historical efficiency can guide incremental spend. Shared caps, discrete reservations and uncertain future response can require a different optimizer.
- A caption can miss the key detail in a frame. Check the original visual before making claims about a product, offer or timestamp.
- Automated checks cover selected evidence, numeric and structural constraints. Human review remains necessary for causal claims, placement clearance, overlapping cohorts, special pricing and delivery plus reporting deadlines.
- Treat ad copy and model suggestions as untrusted input. Review recommendations before acting on them. Keep generated logs, traces, client material and credentials out of version control.
- This is an independent hackathon project developed with AI coding assistance. HackerRank supplied the problem and dataset. No rights to redistribute third-party assets are implied.

## Troubleshooting

| Symptom | First check |
|---|---|
| Missing SQLite file or campaign brief | Confirm dataset is beside code and was copied in full. |
| PowerShell cannot activate the environment | Use .venv\Scripts\python.exe in place of python in the commands. |
| Local model unavailable | Start Ollama, run `ollama list` and confirm the two exact model names. |
| Caption generation fails | Keep the cache, rerun the full visual pass and run recovery. |
| CSV cannot be replaced on Windows | Close the file in Excel before resuming. |
| Unexpected review count | Inspect evaluation.md and the matching case ID in traces.jsonl. A review flag calls for inspection. |
