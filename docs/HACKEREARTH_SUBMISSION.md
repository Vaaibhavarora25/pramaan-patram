# HackerEarth Submission Pack — Patram Innovision (Track 3)

**Portal:** https://www.hackerearth.com/community/challenges/hackathon/bharatgen-hackathon-2026/dashboard/8b5c2cb/submission/hackathon-1984/  
**Deadline:** Mon, Dec 28, 2026 (11:59 PM IST)

| Field | Exact Value |
|---|---|
| **Project Title** | `Pramaan — Zero-Silent-Errors Ledger for Patram 1.5` |
| **Track** | `Track 3: Zero Silent Errors` |
| **GitHub Repository** | `https://github.com/Vaaibhavarora25/pramaan-patram` |
| **Live Demo URL** | `https://vaaibhavarora25.github.io/pramaan-patram/` |
| **Presentation / Report PDF** | Upload `docs/Pramaan_Technical_Report.pdf` (2-page A4 verified report) |
| **Video URL** | Record 2m 30s screen video following `docs/DEMO_SCRIPT.md` and paste unlisted/public YouTube link |

## Short Summary (Copy-Paste)

Pramaan wraps `bharatgenai/Patram1.5-7B` with deterministic Indian GST and arithmetic invariants, a dual-read evidence gate (`evidence.py`), and manifest-free Pass-2 regional zoom crops to eliminate silent numerical errors without external OCR. On authentic Kaggle 2×T4 `Patram1.5-7B` evaluations (zero mock fixtures):
- **Holdout 36 (unseen seed, 3 layouts):** Critical silent errors dropped **72.2% → 0.0%** (`8/8` accepted exact, `100%` smudge/corrupted-source recall, `20/20` accepted subtotals & grand totals exact).
- **Dev 48 (seed 42):** Critical silent errors dropped **75.0% → 0.0%** (`7/7` accepted exact, deterministic 1-command local replay).
- **Layout Transfer 24 (unseen `buyer_first` layout):** Critical silent errors dropped **70.8% → 8.3%** (`0/16` escapes on degraded/adversarial tiers; 2 GSTIN escapes honestly documented).
- **Real `CORD-v2` (20 unseen camera receipts):** `2/2` accepted totals exact (`0` silent errors, `18` quarantined under `generic_receipt`).

All synthetic datasets contain zero PII, code is MIT-licensed, and the live zero-login GitHub Pages demo lets judges inspect every real Holdout 36 invoice, manifest-free Pass-2 crop band overlay, invariant check, and repair trace.

## Pre-Submission Checklist

- [ ] `git push` latest `main` commit so GitHub Pages updates with Signature Proof Jumps & Pass-2 `BANDS` overlay
- [ ] Verify https://vaaibhavarora25.github.io/pramaan-patram/ loads in incognito (`INSPECTOR (36)`, `BANDS` toggle, `BENCHMARKS (4 RUNS)`, `PDF REPORT ↗`)
- [ ] Verify GitHub repository is public and displays MIT `LICENSE`
- [ ] Record ≤2m 30s demo video following `docs/DEMO_SCRIPT.md`, upload as unlisted/public YouTube video, paste URL
- [ ] Upload `docs/Pramaan_Technical_Report.pdf` (2-page A4 verified report) on HackerEarth
- [ ] Submit on HackerEarth well before **Mon, Dec 28, 2026 (11:59 PM IST)**
