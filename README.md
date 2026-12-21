# Pramaan v2 — Zero Silent Errors for BharatGen Patram 1.5

**Track 3 Submission (`Zero silent errors`) — Patram Innovision Hackathon by BharatGen (Dec 18–28, 2026)**

`Pramaan` wraps `bharatgenai/Patram1.5-7B` in a **manifest-free adaptive regional-zoom + deterministic dual-profile invariant verifier + tri-state abstain state machine** so document extraction pipelines **never silently emit wrong numbers** on Indian GST invoices or unseen receipts.

> **Zero Oracle Leakage & Zero External OCR:** Pass-2 zooming uses deterministic normalized layout bands (`header` / `table` / `totals_tight`) with mild autocontrast — **no ground-truth bounding boxes, no external OCR engine**, and full support for **any unseen document** uploaded live via `POST /api/verify/upload`.
>
> **Safe Data Guarantee:** All 48 synthetic specimens in `data/synthetic/` are 100% fictional (zero real Aadhaar, PAN, bank, or medical records). Real-world evaluation optionally pulls public `naver-clova-ix/cord-v2` receipts via `scripts/prepare_cord_slice.py`.

## Architecture

```
Any Invoice / Receipt Image (Unseen Upload, CORD-v2, or Multi-Layout Indian GST)
        │
        ▼
[Pass 1] Patram 1.5 (7B VLM) — OCR 3.0 prompt-controlled JSON + explicit UNCLEAR abstention
         (Crash-proof parser handles native text refusals like "I don't know" without crashing)
        │
        ▼
[Dual-Profile Deterministic Verifier] (pure Python, zero LLM calls)
   ├── indian_gst: Mod-36 GSTIN · State-code ↔ INTRA/INTER · Line math · HSN check
   │               Subtotal sum · Discount/Round-off/CGST/SGST/IGST slab · Date sanity
   └── generic_receipt: Total present · Line-item sum · Subtotal + tax - discount == total
        │
        ├── All hard invariants pass ──────────────────────► VERIFIED
        │
        └── ≥1 failure / UNCLEAR / unparseable
                 │
                 ▼
        [Pass 2] Manifest-Free Adaptive Regional Zoom (2.0–2.5× Bicubic + autocontrast)
                 Patram 1.5 OCR 3.0 targeted region re-read (header / table / totals_tight)
                 │
                 ├── Re-verified invariants pass ──────────► AUTO-REPAIRED (diff + ₹ exposure blocked)
                 ├── Pass-1 & zoomed Pass-2 agree bad ─────► QUARANTINED (POSSIBLE SOURCE ERROR)
                 └── Still failing / UNCLEAR ──────────────► QUARANTINED (never guessed silently)
```

## 4-Step Ablation Ladder (`eval/run_eval.py`)

| System | Description |
|---|---|
| `B0_naive_patram` | Single-pass Patram 1.5, naive JSON prompt (no abstention) |
| `B1_prompt_only_abstain` | Single-pass Patram 1.5 OCR 3.0 prompt with `"UNCLEAR"` abstention |
| `B2_pramaan_pass1_gate` | B1 + deterministic verifier gate (no Pass-2 regional zoom) |
| `B3_pramaan_full` | **B1 + verifier + manifest-free Pass-2 regional zoom + source-error detection** |

Reports both **Critical Financial Silent Error Rate** and **All-Field Strict Silent Error Rate**, **Selective Precision**, **Automation Coverage (%)**, **Smudge Quarantine Recall**, and **Corrupted-Source Detection (%)**.

## Quick Start (Local Preview / Tests)

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"

# 1. Generate 48 multi-layout synthetic bilingual GST invoices (3 layouts, 6 tiers, seed=42)
.venv\Scripts\python.exe scripts/generate_dataset.py --out data/synthetic --per-tier 8 --seed 42

# 2. Run test suite
.venv\Scripts\python.exe -m pytest -v

# 3. Run 4-step ablation preview (stamped CI_FIXTURE_NOT_FOR_BENCHMARK until real Kaggle run)
.venv\Scripts\python.exe eval/run_eval.py --backend ci_fixture --out results/eval_report_ci_preview.json

# 4. Launch editorial paper-and-ink verification workbench (with live unseen upload & audit.json export)
.venv\Scripts\python.exe -m uvicorn pramaan.app:app --reload --port 8010
```

## Reproducing Real `bharatgenai/Patram1.5-7B` Benchmarks (Free Kaggle 2×T4)

1. Accept the gated model terms at `https://huggingface.co/bharatgenai/Patram1.5-7B`.
2. Upload [`notebooks/patram15_kaggle_eval.ipynb`](notebooks/patram15_kaggle_eval.ipynb) to Kaggle with Secret **`HF_TOKEN`**, **Accelerator: GPU T4 ×2**, **Internet: ON**, and run all cells.
3. Re-verify offline anywhere:

```bash
python eval/run_eval.py --backend replay --cache results/patram15_real_cache.json --out results/eval_report.json
```

Optional real public receipt slice (`naver-clova-ix/cord-v2`):

```bash
pip install datasets
python scripts/prepare_cord_slice.py --out data/cord_v2 --count 30 --smudged 10 --seed 42
```

## License & Disclosure

- **License:** MIT (`LICENSE`).
- **AI Tools Disclosure:** Built with assistance from Antigravity for scaffolding, synthetic generator layout code, and UI wiring; verification invariants, manifest-free regional cropping, source-error detection, and ablation methodology authored and audited by Vaaibhav Arora.
