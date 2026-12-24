# Pramaan — Zero-Silent-Errors Ledger for Patram 1.5

**Patram Innovision Hackathon · BharatGen Track 3: Zero Silent Errors**  
**Live Zero-Login Demo:** https://vaaibhavarora25.github.io/pramaan-patram/  
**2-Page Technical Report (PDF):** [`docs/Pramaan_Technical_Report.pdf`](docs/Pramaan_Technical_Report.pdf)

> **Core Idea:** Document VLMs turn smudges, skew, and OCR misreads into *silent wrong numbers* — invoices that look confident enough to post broken GSTINs or rupee totals straight into accounting ledgers. **Pramaan** wraps **`bharatgenai/Patram1.5-7B`** with deterministic Indian GST and arithmetic invariants, a dual-read consistency gate (`evidence.py`), and manifest-free Pass-2 regional zoom crops. Anything that cannot be verified is `QUARANTINED` with evidence instead of emitted silently.

---

## Verified `bharatgenai/Patram1.5-7B` Results (Kaggle 2×T4)

All benchmarks below use **authentic `Patram1.5-7B` GPU inference** (simulated/CI preview fixtures are strictly excluded). Each suite is kept separate:

| Evaluation Suite | B0 Naive Err% | B3 Pramaan Err% | B3 Accepted (Cov) | Precision | Smudge / Corrupt Recall |
|---|---:|---:|---:|---:|---:|
| **Dev 48 · Synthetic GST** *(3 layouts, seed 42)* | 75.0% | **0.0%** | 7/48 (14.6%) | **100.0%** | **100% / 100%** |
| **Holdout 36 · Unseen Seed** *(3 layouts, Kaggle v4)* | 72.2% | **0.0%** | 8/36 (22.2%) | **100.0%** | **100% / 100%** |
| **Layout Transfer 24 · Unseen `buyer_first`** *(Kaggle v5)* | 70.8% | **8.3%\*** | 6/24 (25.0%) | 66.7% | **100% / 100%** |
| **Real `CORD-v2` · 20 Unseen Receipts** *(totals only, v4)* | — | **0/20 (0.0%)** | 2/20 (10.0%) | **100.0%** | `generic_receipt` |

*\*On the unseen `buyer_first` layout (Kaggle v5), **0/16** degraded/adversarial invoices escaped; the 2 document-level escapes were GSTIN reads on `clean` (`INV-004`, `vendor_gstin`) and `skewed` (`INV-006`, `buyer_gstin`). Across Holdout 36 and Buyer-First 24, `subtotal` and `grand_total` achieved **100% accepted accuracy**.*

---

## How It Works

1. **Pass 1 (`bharatgenai/Patram1.5-7B`):** Reads the full page with OCR 3.0 prompt semantics (zero external OCR).
2. **Deterministic Invariant Verifier (`src/pramaan/verifier.py`):**
   - `indian_gst`: Mod-36 GSTIN checksum, state-code ↔ INTRA/INTER tax rule, HSN format, line-item math (`qty × rate == amount`), discount, round-off, grand-total balance.
   - `generic_receipt`: profile auto-selected for non-GST receipts like `CORD-v2`.
3. **Dual-Read Evidence Gate (`src/pramaan/evidence.py`):** Cross-checks party GSTINs and amounts against an independent full-page prompt read, blocks duplicate vendor/buyer swaps, rejects masked/all-zero placeholders (`XXXX`, `0000`), and exposes per-field decisions (`ACCEPT` / `REVIEW` / `ABSTAIN`).
4. **Manifest-Free Pass-2 Zoom (`src/pramaan/regions.py`):** Failing fields trigger 2.0–2.5× autocontrast crops of normalized vertical bands (`header`, `table`, `totals`) — zero oracle bounding-box leakage.
5. **Tri-State Audit Gate:** `VERIFIED` · `AUTO-REPAIRED` (logged diff) · `QUARANTINED` (or `POSSIBLE_SOURCE_ERROR` when both reads agree on mathematically contradictory printed math).

---

## One-Command Local Reproduction (Zero GPU Needed for Replay)

```bash
git clone https://github.com/Vaaibhavarora25/pramaan-patram.git && cd pramaan-patram
python -m pip install -e ".[dev]"
python -m pytest -q

# Reproduce Dev 48 exact metrics (75.0% -> 0.0% critical silent errors)
python eval/run_eval.py --backend replay --cache results/patram15_dev48_cache.json --out results/eval_report.json

# Rebuild the 2-page A4 technical PDF report
python scripts/build_report.py \
  --report results/eval_report.json \
  --holdout results/eval_report_holdout36.json \
  --cord-holdout results/cord_holdout20.json \
  --layout-transfer results/eval_report_layout_transfer24_v5.json \
  --out docs/Pramaan_Technical_Report.pdf

# Launch the local FastAPI operator workbench
uvicorn pramaan.app:app --reload --port 8080
```

---

## Honest Limitations

- **Coverage vs. safety trade-off:** Aggressive gating routes 28/36 Holdout invoices and 18/20 real `CORD-v2` receipts to review — optimal when a silent wrong ₹ total costs more than a review click, not yet high-STP automation.
- **Unseen layout GSTIN/header drift:** `invoice_no` dropped to 52.4% accepted accuracy on the unseen `buyer_first` layout, and 2 GSTIN escapes occurred (`INV-004`, `INV-006`).
- **Orientation:** Rotated 90°/180° camera photos require orientation normalization before vertical band cropping.

---

## Safe Data & License

- **Zero PII:** Evaluation uses strictly synthetic bilingual GST invoices and public `naver-clova-ix/cord-v2` test receipts. No Aadhaar, PAN, bank, or personal documents anywhere.
- **License:** MIT (`LICENSE`).
