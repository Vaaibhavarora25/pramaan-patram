# Pramaan v2 — 2m 45s Demo Video Script & Shot List

> **Target:** Patram Innovision Hackathon (Track 3: Zero Silent Errors) · **Length:** ~2:45 (hard cap: 3:00)  
> **Rule:** Quote ONLY authentic numbers from `results/eval_report.json` produced by real `bharatgenai/Patram1.5-7B` on Kaggle 2×T4. Never record or read `CI_FIXTURE_NOT_FOR_BENCHMARK` numbers aloud!

---

## Pre-Recording Setup (1 min)
1. Confirm `results/eval_report.json` has `"benchmark_authentic": true`.
2. Start workbench pointing at the real cache:
   `uvicorn pramaan.app:app --port 8080`
3. Open `http://127.0.0.1:8080` at **1920×1080** (`100%` zoom, clean browser tab bar).
4. Have 1 fresh unseen invoice PNG ready on Desktop for the live drag-and-drop beat.

---

## Script & Shot List

### 0:00 – 0:25 | The Hook — Why Silent ₹ Errors Kill Automation
- **Visual:** Clean title card fading into a real smudged/skewed synthetic bilingual GST invoice (`कर बीजक` / `कुल योग`). Quick callout box highlights a plausible-looking wrong `grand_total` vs. the true printed total.
- **Voiceover:**  
  "Every finance team wants to automate invoice entry with a vision-language model. The problem isn't when the model says 'I can't read this.' The problem is when it looks at a smudged or skewed GST bill and confidently outputs a clean JSON with a wrong rupee total. One silent error poisons the ledger. I built **Pramaan v2** around **BharatGen Patram 1.5** so a bad number never slips through silently."

### 0:25 – 0:55 | Headline Result — 4-Step Ablation Strip
- **Visual:** Full workbench header + zoom onto the **4-bar ablation strip** (`B0 Naive → B1 Prompt-Only Abstain → B2 Pass-1 Gate → B3 Pramaan Full`). Briefly flash Page 1 of `Pramaan_Technical_Report.pdf`.
- **Voiceover:**  
  "I evaluated 48 bilingual synthetic GST invoices across three layouts and six defect tiers—zero real PII—running real **Patram 1.5 7B** on Kaggle 2×T4.  
  Read straight off the strip: naive Patram (**B0**) had **[X]%** critical silent errors. Simply telling it to say `UNCLEAR` (**B1**) cut that to **[Y]%**, proving prompting alone isn't enough. Adding Pramaan's deterministic gate (**B2**) dropped silent errors to **[Z]%**, and adding manifest-free regional crop recovery (**B3**) lifted trusted auto-pass coverage back up to **[W]%**—plus real `CORD-v2` camera receipts checked with our generic receipt profile."

### 0:55 – 1:35 | Live Auto-Repair — Manifest-Free Pass-2 Zoom
- **Visual:** Click a **skewed or blurred `AUTO-REPAIRED` invoice**. Show the left-pane annotated page, click the zoomed `header` / `totals_tight` crop proof, and point to the right-pane invariant proof ledger flipping from FAIL → PASS.
- **Voiceover:**  
  "Here's how it works on a skewed bill. On Pass 1, Patram 1.5 misreads one character in the GSTIN checksum. Instead of accepting it, Pramaan's deterministic verifier catches the Mod-36 checksum failure and state-code vs. INTRA/INTER mismatch. It crops the header band—no oracle bounding boxes, zero external OCR—upscales it 2.5×, and asks Patram 1.5 to re-read just that region. Pass 2 gets the exact digit right, every invariant turns green, and the invoice promotes to **AUTO-REPAIRED** with both reads logged as proof."

### 1:35 – 2:10 | Quarantine, Source Errors & ₹ Exposure Blocked
- **Visual:** Click a **smudged `QUARANTINED` invoice** (highlight the **₹ Silent Exposure Blocked** diff card). Then click a **`corrupted_source`** invoice showing the **`POSSIBLE SOURCE ERROR`** badge.
- **Voiceover:**  
  "When a bill is genuinely unreadable—like this smudged total—Pass 2 refuses to guess. Pramaan quarantines the document and shows the exact **rupee exposure blocked** for one-click human review. Even better, humans can't accidentally type another bad total: the override re-runs every math invariant before approving. And if the printed bill itself doesn't add up—both Pass 1 and zoomed Pass 2 read the same conflicting numbers—Pramaan flags **POSSIBLE SOURCE ERROR** instead of blaming OCR."

### 2:10 – 2:35 | Live Unseen Upload & Audit JSON Export
- **Visual:** Drag-and-drop an unseen invoice PNG into the upload button (`POST /api/verify/upload`), then click **Export `audit.json`** and briefly show the clean `pramaan.audit.v2` JSON structure.
- **Voiceover:**  
  "Judges can drop any unseen PNG or JPG straight into the workbench—Pramaan auto-selects `indian_gst` or `generic_receipt` with zero hardcoding. Every decision exports a tamper-evident `pramaan.audit.v2` JSON trail ready for ERP or Tally pipelines."

### 2:35 – 2:45 | Clean Close
- **Visual:** Clean slide showing GitHub repo URL, MIT License, `python eval/run_eval.py` one-command repro, and Track 3 badge.
- **Voiceover:**  
  "**Pramaan v2**: deterministic guarantees on top of sovereign **Patram 1.5**. Code, synthetic generator, Kaggle 2×T4 notebook, and reproducible eval are all MIT-licensed on GitHub. Thanks for watching."
