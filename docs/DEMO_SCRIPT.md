# Pramaan — 2m 30s Demo Video Script (Patram Innovision Track 3)

Open **https://vaaibhavarora25.github.io/pramaan-patram/** in a clean incognito tab before pressing record.

---

### 0:00 – 0:20 · Hook & Headline Result
- **On screen:** Start on `INSPECTOR (36)` (default `INV-002`), then click `BENCHMARKS (4 RUNS)` to flash the master table for 5 seconds.
- **Say:** *"When a document VLM misreads one digit on an invoice, a silent wrong total goes straight into accounting. Pramaan wraps BharatGen's Patram 1.5-7B with deterministic GST and arithmetic checks, dual-read evidence gating, and manifest-free zoom crops. On our unseen 36-invoice holdout run on Kaggle 2×T4, critical silent errors dropped from 72.2% down to 0.0% — with 100% selective precision and 20/20 accepted subtotals and totals exact."*

### 0:20 – 0:50 · Auto-Repair via Pass-2 Zoom (`INV-002`)
- **On screen:** Click `INSPECTOR (36)` → click Signature Proof button **`INV-002 REPAIR`**. Click **`BANDS (1)`** to show the dashed manifest-free `header` 2.0× crop band directly over the scan, then click **`ZOOM 1.8×`** briefly. Scroll the right ledger to **Pass-2 Repair Diff** and **Deterministic Invariants**.
- **Say:** *"Here's a real Patram 1.5 repair from our unseen holdout. The first pass misread the vendor GSTIN, failing the Mod-36 checksum. Pramaan cropped the normalized header band with zero ground-truth bounding boxes, re-read it at 2× zoom, verified every GST and line-item check, and logged both readings before stamping AUTO-REPAIRED."*

### 0:50 – 1:15 · Smudged Total Refuses to Guess (`INV-019`)
- **On screen:** Click Signature Proof button **`INV-019 SMUDGE`**. Toggle **`BANDS`** to highlight both `header` and `totals_tight` bands queried. Point to **₹ Exposure Blocked** and **B0 Naive vs. B3 Pramaan Output** (`WITHHELD`).
- **Say:** *"When a total is smudged and unreadable, Pramaan never guesses from surrounding numbers. It queries both header and tight totals bands, still fails invariant verification, blocks the rupee exposure, and stamps QUARANTINED for one-click human review."*

### 1:15 – 1:40 · Corrupted Source Detection (`INV-031`)
- **On screen:** Click Signature Proof button **`INV-031 CORRUPT`** (keep **`BANDS`** on to show `totals_tight`). Point to the **`POSSIBLE SOURCE ERROR`** sub-stamp and compare strip.
- **Say:** *"This invoice is actually printed with inconsistent math. When Pass 1 and zoomed Pass 2 agree on contradictory totals, Pramaan flags POSSIBLE SOURCE ERROR instead of retrying endlessly — catching 100% of corrupted source documents across all three benchmarks."*

### 1:40 – 2:15 · Honest Multi-Benchmark Evidence
- **On screen:** Click **`BENCHMARKS (4 RUNS)`** and step across the 4 tabs: **`Holdout 36 (Kaggle v4)`**, **`Dev 48 (Seed 42)`**, **`Layout Transfer 24 (buyer_first)`**, and **`Real CORD-v2 (20 Receipts)`**.
- **Say:** *"We kept every real Patram 1.5-7B run strictly separate: 0.0% silent errors on Dev 48 and Holdout 36, 2/2 accepted totals exact on real CORD-v2 receipts with 18 routed to review, and on a completely unseen buyer-first layout, 0/16 escapes across all degraded tiers — with 2 honest GSTIN escapes on clean and skewed docs that we document clearly in the 2-page PDF report."*

### 2:15 – 2:30 · Close
- **On screen:** Click **`PDF REPORT ↗`** in the top masthead to show `Pramaan_Technical_Report.pdf`, then show the GitHub repo URL.
- **Say:** *"Everything is MIT-licensed, zero-PII, and replays locally in one command without a GPU. Thanks for watching!"*
