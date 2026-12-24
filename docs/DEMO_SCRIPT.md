# Pramaan — 2m 30s Demo Video Script (Patram Innovision Track 3)

Open **https://vaaibhavarora25.github.io/pramaan-patram/** in a clean incognito tab before pressing record.

---

### 0:00 – 0:20 · Hook & Headline Result
- **On screen:** Top KPI tiles of `https://vaaibhavarora25.github.io/pramaan-patram/`.
- **Say:** *"When a document VLM misreads one digit on an invoice, a silent wrong total goes straight into accounting. Pramaan wraps BharatGen's Patram 1.5-7B with deterministic GST and arithmetic checks, dual-read evidence gating, and manifest-free zoom crops. On our unseen 36-invoice holdout run on Kaggle 2×T4, critical silent errors dropped from 72.2% down to 0.0% — with 100% selective precision and 20/20 accepted subtotals and totals exact."*

### 0:20 – 0:50 · Auto-Repair via Pass-2 Zoom (`INV-002`)
- **On screen:** Click preset **Auto-Repaired (INV-002)**, zoom into the invoice image briefly, then scroll to **Pass-2 Repair & Evidence Trace**.
- **Say:** *"Here's a real Patram 1.5 repair from our unseen holdout. The first pass missed an invariant check; Pramaan cropped the suspect vertical band with zero ground-truth coordinates, re-read it at high DPI, verified every GST and line-item check, and logged both readings before accepting."*

### 0:50 – 1:15 · Smudged Total Refuses to Guess (`INV-019`)
- **On screen:** Click preset **Smudged Total (INV-019)**.
- **Say:** *"When a total is smudged and unreadable, Pramaan never guesses from surrounding numbers. It blocks the rupee exposure, marks the field for review, and quarantines the document."*

### 1:15 – 1:40 · Corrupted Source Detection (`INV-031`)
- **On screen:** Click preset **Corrupted Source (INV-031)**.
- **Say:** *"This invoice is actually printed with inconsistent math. When Pass 1 and zoomed Pass 2 agree on contradictory totals, Pramaan flags POSSIBLE SOURCE ERROR instead of retrying endlessly — catching 100% of corrupted source documents across all three benchmarks."*

### 1:40 – 2:15 · Honest Multi-Benchmark Evidence
- **On screen:** Click across the 4 benchmark tabs: **Holdout 36**, **Dev 48**, **Layout Transfer 24 (`buyer_first`)**, and **Real CORD-v2 (20 Receipts)**.
- **Say:** *"We kept every real Patram 1.5-7B run strictly separate: 0.0% silent errors on Dev 48 and Holdout 36, 2/2 accepted totals exact on real CORD-v2 receipts with 18 routed to review, and on a completely unseen buyer-first layout, 0/16 escapes across all degraded tiers — with 2 honest GSTIN escapes on clean and skewed docs that we document clearly in the 2-page PDF report."*

### 2:15 – 2:30 · Close
- **On screen:** Show `Pramaan_Technical_Report.pdf` briefly, then GitHub repo link.
- **Say:** *"Everything is MIT-licensed, zero-PII, and replays locally in one command without a GPU. Thanks for watching!"*
