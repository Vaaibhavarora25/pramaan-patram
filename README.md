# Pramaan: Zero-Silent-Errors Ledger for Patram 1.5

**Patram Innovision Hackathon · BharatGen Track 3: Zero Silent Errors**  
**Live Demo (no login):** https://vaaibhavarora25.github.io/pramaan-patram/  
**2-Page Report (PDF):** [`docs/Pramaan_Technical_Report.pdf`](docs/Pramaan_Technical_Report.pdf)

Document VLMs turn smudges, skew, and OCR misreads into silent wrong numbers that look confident enough to post straight into accounting ledgers. Pramaan wraps **`bharatgenai/Patram1.5-7B`** with deterministic Indian GST and arithmetic checks, a dual-read evidence gate (`evidence.py`), and manifest-free Pass-2 zoom crops. When a number cannot be verified, Pramaan quarantines the document with crop proof instead of guessing.

## Results on Real `bharatgenai/Patram1.5-7B` Inference (Kaggle 2×T4)

Every row below comes from authentic GPU inference. CI preview fixtures are excluded. Suites are reported separately so synthetic invoices and real receipts are never blended into one score.

| Evaluation Suite | B0 Naive Err% | B3 Pramaan Err% | B3 Accepted (Cov) | Precision | Smudge / Corrupt Recall |
|---|---:|---:|---:|---:|---:|
| **Dev 48 · Synthetic GST** *(3 layouts, seed 42)* | 75.0% | **0.0%** | 7/48 (14.6%) | **100.0%** | **100% / 100%** |
| **Holdout 36 · Unseen Seed** *(3 layouts, Kaggle v4)* | 72.2% | **0.0%** | 8/36 (22.2%) | **100.0%** | **100% / 100%** |
| **Layout Transfer 24 · Unseen `buyer_first`** *(Kaggle v5)* | 70.8% | **8.3%\*** | 6/24 (25.0%) | 66.7% | **100% / 100%** |
| **Real `CORD-v2` · 20 Unseen Receipts** *(totals only, v4)* | — | **0/20 (0.0%)** | 2/20 (10.0%) | **100.0%** | `generic_receipt` |

*\*On the unseen `buyer_first` layout (Kaggle v5), 0/16 degraded or adversarial invoices escaped. The two document-level escapes were GSTIN reads on `clean` (`INV-004`, `vendor_gstin`) and `skewed` (`INV-006`, `buyer_gstin`). Across Holdout 36 and Buyer-First 24, accepted `subtotal` and `grand_total` fields were 100% exact.*

## How It Works

1. **Pass 1 (`bharatgenai/Patram1.5-7B`):** Full-page extraction with zero external OCR.
2. **Deterministic Invariant Verifier (`src/pramaan/verifier.py`):** For `indian_gst`, checks Mod-36 GSTIN check digits, state-code vs. `INTRA`/`INTER` tax rules, HSN format, line math (`qty × rate == amount`), discount, round-off, and grand-total balance. Switches to `generic_receipt` for non-GST receipts such as `CORD-v2`.
3. **Manifest-Free Pass-2 Zoom (`src/pramaan/regions.py`):** Failing fields trigger 2.0× to 2.5× autocontrast crops of normalized vertical bands (`header`, `table`, `totals`, `totals_tight`), with no ground-truth bounding boxes.
4. **Dual-Read Evidence Gate (`src/pramaan/evidence.py`):** Cross-checks party GSTINs and amounts against a second full-page read, blocks buyer/seller swaps, filters masked placeholders (`XXXX`, `0000`), and emits per-field decisions (`ACCEPT` / `REVIEW` / `ABSTAIN`).
5. **Audit Gate:** Stamps each invoice `VERIFIED`, `AUTO-REPAIRED` (with logged diff), or `QUARANTINED` (adding `POSSIBLE_SOURCE_ERROR` when Pass 1 and zoomed Pass 2 agree on contradictory printed math).

## Interactive Demo & Local Replay (No GPU Needed)

The static audit desk at https://vaaibhavarora25.github.io/pramaan-patram/ lets you browse all 36 Holdout invoices, toggle the Pass-2 crop band overlay (`BANDS`), test live deterministic human overrides (`OPERATOR FIX` with typo rejection), and download per-invoice `pramaan.audit.v2` JSON proofs.

```bash
git clone https://github.com/Vaaibhavarora25/pramaan-patram.git && cd pramaan-patram
python -m pip install -e ".[dev]"
python -m pytest -q

# Reproduce Dev 48 exact metrics (75.0% -> 0.0% critical silent errors)
python eval/run_eval.py --backend replay --cache results/patram15_dev48_cache.json --out results/eval_report.json

# Rebuild the 2-page PDF report
python scripts/build_report.py \
  --report results/eval_report.json \
  --holdout results/eval_report_holdout36.json \
  --cord-holdout results/cord_holdout20.json \
  --layout-transfer results/eval_report_layout_transfer24_v5.json \
  --out docs/Pramaan_Technical_Report.pdf

# Launch the local FastAPI operator workbench (auto-loads Dev 48 authentic replay cache)
uvicorn pramaan.app:app --reload --port 8080
```

## Honest Limitations

- **Coverage vs. safety:** Tight gating sends 28/36 Holdout invoices and 18/20 real `CORD-v2` receipts to review. That fits accounting workflows where a silent wrong rupee total costs far more than one review click, not unattended high-STP processing.
- **Unseen layout header drift:** `invoice_no` dropped to 52.4% accepted accuracy on `buyer_first`, with two GSTIN escapes (`INV-004`, `INV-006`).
- **Orientation:** Photos rotated 90° or 180° need orientation normalization before vertical band cropping.

## Data Safety & License

Zero PII: evaluation uses synthetic bilingual GST invoices and public `naver-clova-ix/cord-v2` test receipts. Code is MIT-licensed (`LICENSE`).
