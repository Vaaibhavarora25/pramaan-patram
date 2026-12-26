# Pramaan Demo Script (2m 30s, Patram Innovision Track 3)

Open **https://vaaibhavarora25.github.io/pramaan-patram/** in a clean incognito tab before recording.

---

### 0:00 – 0:20 | The problem & headline numbers
- **Show:** `INSPECTOR (36)` on default `INV-002`, then click `BENCHMARKS (4 RUNS)` for 5 seconds.
- **Say:** *"When a document VLM misreads one digit on an invoice, a wrong total goes quietly into accounting. Pramaan wraps BharatGen's Patram 1.5-7B with GST and arithmetic checks, dual-read gating, and manifest-free zoom crops. On 36 unseen holdout invoices run on Kaggle 2×T4, critical silent errors dropped from 72.2% to 0.0%, with 20/20 accepted subtotals and grand totals exact."*

### 0:20 – 0:48 | Pass-2 crop repair (`INV-002`)
- **Show:** Click `INSPECTOR (36)` → **`INV-002 REPAIR`**. Click **`BANDS (1)`** to reveal the dashed `header` 2.0× crop box, toggle **`ZOOM 1.8×`** briefly, then point at **Pass-2 Repair Diff**.
- **Say:** *"On this unseen holdout invoice, Pass 1 misread the vendor GSTIN and failed Mod-36 checksum verification. Pramaan cropped the normalized header band with no ground-truth boxes, re-read it at 2× zoom, verified every check, and stamped AUTO-REPAIRED with the diff logged."*

### 0:48 – 1:18 | Smudge quarantine + live operator fix (`INV-019`)
- **Show:** Click **`INV-019 SMUDGE`** and keep **`BANDS`** on. Point to **₹ Exposure Blocked** and `WITHHELD`. Click **`OPERATOR FIX`** → **`TRY BAD CHECKSUM`** → **`RE-VERIFY LEDGER`** (stays `QUARANTINED`, shows exact failing check), then **`LOAD VERIFIED VALUE`** → **`RE-VERIFY LEDGER`** (flips to `HUMAN-VERIFIED`). Click **`Audit JSON ↓`** once briefly.
- **Say:** *"When a total is smudged, Pramaan refuses to guess and quarantines the invoice. In Operator Fix, even a human typo gets blocked by the exact same Mod-36 and math checks. Once a reviewer enters a valid value, it flips to HUMAN-VERIFIED and exports a signed-schema audit JSON proof."*

### 1:18 – 1:40 | Printed math error (`INV-031`)
- **Show:** Click **`INV-031 CORRUPT`** (`totals_tight` band visible). Point at **`POSSIBLE SOURCE ERROR`**.
- **Say:** *"Here the source invoice itself has broken printed math. When Pass 1 and zoomed Pass 2 agree on contradictory totals, Pramaan flags POSSIBLE SOURCE ERROR instead of looping, catching 100% of corrupted-source documents across all three suites."*

### 1:40 – 2:15 | Separate benchmark runs & honest limits
- **Show:** Click **`BENCHMARKS (4 RUNS)`**, step through `Holdout 36`, `Dev 48`, `Layout Transfer 24 (buyer_first)`, and `Real CORD-v2 (20 Receipts)`.
- **Say:** *"Every real Patram 1.5-7B run stays separate: 0.0% silent errors on Dev 48 and Holdout 36, 2/2 accepted totals exact on real CORD-v2 receipts with 18 sent to review, and 0/16 escapes on degraded buyer-first invoices. Note that 12 of the 36 holdout invoices are intentionally smudged or math-corrupted and 100% caught, while 20 of 24 non-adversarial rupee totals are accepted at 100% exact accuracy. Two GSTIN escapes on clean and skewed buyer-first docs are documented openly in our 2-page report."*

### 2:15 – 2:30 | Wrap
- **Show:** Click **`PDF REPORT ↗`** in the masthead, then show the GitHub repo link.
- **Say:** *"MIT-licensed, zero PII, and replays locally in one command without a GPU. Thanks."*
