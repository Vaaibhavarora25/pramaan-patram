# HackerEarth Submission Pack: Patram Innovision (Track 3)

**Portal:** https://www.hackerearth.com/community/challenges/hackathon/bharatgen-hackathon-2026/dashboard/8b5c2cb/submission/hackathon-1984/  
**Deadline:** Mon, Dec 28, 2026 (11:59 PM IST)

| Field | Exact Value |
|---|---|
| **Project Title** | `Pramaan: Zero-Silent-Errors Ledger for Patram 1.5` |
| **Track** | `Track 3: Zero Silent Errors` |
| **GitHub Repository** | `https://github.com/Vaaibhavarora25/pramaan-patram` |
| **Live Demo URL** | `https://vaaibhavarora25.github.io/pramaan-patram/` |
| **Presentation / Report PDF** | Upload `docs/Pramaan_Technical_Report.pdf` (2-page A4 verified report) |
| **Video URL** | Record 2m 30s walkthrough from `docs/DEMO_SCRIPT.md` and paste YouTube link |

## Short Summary (Copy-Paste)

Pramaan wraps `bharatgenai/Patram1.5-7B` with deterministic Indian GST and arithmetic checks, a dual-read evidence gate (`evidence.py`), and manifest-free Pass-2 zoom crops to stop silent numerical errors without external OCR. On authentic Kaggle 2×T4 `Patram1.5-7B` runs (zero mock fixtures):
- **Holdout 36 (unseen seed, 3 layouts):** Critical silent errors dropped **72.2% → 0.0%** (8/8 accepted exact, 100% smudge and corrupted-source recall, 20/20 accepted subtotals and grand totals exact; 12/36 are adversarial smudge/corrupt docs, 100% caught, and 20/24 non-adversarial subtotals and grand totals are accepted at 100% exact accuracy).
- **Dev 48 (seed 42):** Critical silent errors dropped **75.0% → 0.0%** (7/7 accepted exact, reproducible in one local command without a GPU).
- **Layout Transfer 24 (unseen `buyer_first` layout):** Critical silent errors dropped **70.8% → 8.3%** (0/16 escapes across degraded/adversarial tiers; 2 GSTIN escapes documented).
- **Real `CORD-v2` (20 unseen camera receipts):** 2/2 accepted totals exact (0 silent errors, 18 routed to review under `generic_receipt`).

All datasets are synthetic or public with zero PII. The live GitHub Pages audit desk lets judges inspect all 36 Holdout invoices, toggle Pass-2 crop bands, test live deterministic operator fixes (including bad-checksum rejection), and export per-invoice `audit.json` proofs.

## Pre-Submission Checklist

- [ ] `git push` latest `main` so GitHub Pages updates with Signature Proof Jumps, `BANDS` overlay, live `OPERATOR FIX`, and `Audit JSON ↓`
- [ ] Smoke-test https://vaaibhavarora25.github.io/pramaan-patram/ in incognito
- [ ] Confirm GitHub repository is public with MIT `LICENSE`
- [ ] Record 2m 30s video using `docs/DEMO_SCRIPT.md`, upload as unlisted/public YouTube video, paste link
- [ ] Attach `docs/Pramaan_Technical_Report.pdf` (2 pages A4) on HackerEarth
- [ ] Submit before **Mon, Dec 28, 2026 (11:59 PM IST)**
