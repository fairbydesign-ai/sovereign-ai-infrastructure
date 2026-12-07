<!-- SPDX-License-Identifier: CC-BY-4.0 -->
# Quickstart: Developer Preview v0.1.0

## What you need

| | |
|---|---|
| Software | Python 3.11 or newer. Nothing else: there are no third-party packages to install |
| Hardware | Any computer that runs Python 3.11. No GPU. Under 1 MB of code; the data directory grows by a few kilobytes per run |
| Network | Only to download the code. The demo itself runs offline and never calls an external service |
| Account | None |
| Port | 8765 on 127.0.0.1 (change it with `--port`) |

### Where it has been tested

| Platform | Python | How | Result |
|---|---|---|---|
| Windows 11 Pro | 3.11.9 and 3.14.4 | Maintainer, December 2026: tests, benchmark, headless demo, web UI | Passed |
| Docker 29 on Windows (Linux container, python:3.11.9-slim-bookworm) | 3.11.9 | Maintainer, December 2026: build, health check, UI, demo in container | Passed |
| Ubuntu, Windows and macOS on GitHub Actions | 3.11 and 3.13 | CI on every push and pull request | See the CI badge or the Actions tab. Not reported here until it has run |
| No network | Windows 11, Python 3.11.9 | Maintainer, 7 Dec 2026: headless demo run with a Python audit hook that refuses every socket connection and DNS lookup | Passed, zero connection attempts. Not tested with the network adapter physically disabled |

## Option A: plain Python (recommended)

```
git clone https://github.com/fairbydesign-ai/sovereign-ai-infrastructure.git
cd sovereign-ai-infrastructure
python -m sovereign_ai serve
```

On Windows, `py -3.11 -m sovereign_ai serve` also works. Then open **http://127.0.0.1:8765**.

Use a release download instead of `git clone` if you prefer: unpack the source archive from the
[Releases page](https://github.com/fairbydesign-ai/sovereign-ai-infrastructure/releases) and run the same command
inside it.

### The five-minute walkthrough

1. **Start**: choose *Start demo workflow*. The default agent is *Simulated agent A*, a fixed script.
2. **Run page**: click *Next agent step* five times.
   - Requests 1 and 2 are **allowed** (catalogue listing, draft).
   - Request 3 (publish) is **held for approval**.
   - Requests 4 (delete) and 5 (external email) are **blocked**.
3. **Pending human decisions**: pick an approver and click *Approve*. Try choosing a non-approver first:
   the refusal is recorded.
4. Click *Next agent step* again: the agent resubmits the identical action, which runs **once**.
   Click again to complete the run.
5. Optional: use **Stop all new actions**, then *Next agent step* on a new run. It is blocked. *Restart*.
6. Optional: **switch adapter** to *Simulated agent B*. Its last request tries to mark itself approved and
   is rejected.
7. **Evidence**: see every record, its hash, and the reconstructed timeline of one action.
8. **Export & verify**: *Issue checkpoint*, *Create export bundle*, *Verify* (PASS), then *Run tampering
   demonstration on copies* to see what is and is not detected.

### Headless (no browser)

```
python -m sovereign_ai demo
```

This runs the workflow, approves the held action as a fictional approver, issues a checkpoint, exports a
bundle and verifies it. It prints the command to verify the bundle again independently.

### Verify a bundle on another computer

Copy the bundle folder (or unzip the `.zip`) and the checkpoint file, then use the verifier from your own
copy of this repository:

```
python sovereign_ai/verify.py path/to/bundle-... --checkpoint path/to/checkpoint-....json
python -m sovereign_ai reconstruct path/to/bundle-... --correlation <id>
```

`verify.py` uses only the standard library and can be read in a few minutes.

## Option B: Docker / Compose (optional)

```
docker compose up --build
```

This builds from a Python base image pinned by digest, runs as a non-root user with a read-only root
filesystem and no capabilities, stores data in the `sovai-data` volume and publishes port 8765 on
**127.0.0.1 only**. Open http://127.0.0.1:8765. Keep the host port at 8765: the app only accepts requests
addressed to `127.0.0.1:8765` or `localhost:8765`.

## Data, backup and teardown

| | Plain Python | Docker |
|---|---|---|
| Data location | `./data` (change with `--data-dir`) | volume `sovai-data` |
| Evidence store | `data/evidence.sqlite3` (SQLite, WAL mode) | same, in the volume |
| Exports | `data/exports/` | same |
| Backup | Stop the server, copy the whole `data` folder. Export bundles are self-contained | `docker compose cp sovai:/data ./sovai-backup` while it runs |
| Restore | Put the folder back and start with the same `--data-dir` | not documented yet for the volume: export bundles are the supported way to move evidence |
| Teardown | Stop with Ctrl+C and delete `./data` | `docker compose down -v` |

Keep checkpoints **outside** the data folder.

## Upgrading

v0.1.0 is the first release. Future versions will document migrations in the changelog. Until then, export
a bundle, keep it, and start new versions with a fresh data directory.

## Troubleshooting

| Problem | Fix |
|---|---|
| `Address already in use` | Another program uses port 8765. Run `python -m sovereign_ai serve --port 8780` and open that port |
| *Unrecognised host* (HTTP 421) | Open the app at `http://127.0.0.1:<port>` or `http://localhost:<port>`, exactly the port it listens on |
| *Missing or invalid form token* | Reload the page. Cookies must be enabled for 127.0.0.1 |
| `Refusing to listen on a non-loopback address` | By design. The preview is for one computer |
| Python not found or too old | Install Python 3.11 or newer from python.org |

## Optional: a local model through Ollama (experimental)

If you already run [Ollama](https://ollama.com) on this computer with a model installed:

```
SOVAI_OLLAMA_MODEL=<model-name> SOVAI_OLLAMA_URL=http://127.0.0.1:11434 python -m sovereign_ai serve
```

On Windows PowerShell set `$env:SOVAI_OLLAMA_MODEL` and `$env:SOVAI_OLLAMA_URL` first. The adapter
*Local model via Ollama (experimental)* then appears. Only loopback addresses are accepted. The model's
proposals pass through the same validation and gate. Malformed output is blocked and recorded. This adapter
was smoke-tested once, by the maintainer, with one model (see the changelog). It is not part of the
automated tests, and nothing here measures how well any model behaves.
