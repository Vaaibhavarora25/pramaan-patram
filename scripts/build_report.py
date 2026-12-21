"""Generate a publication-grade 2-page A4 technical PDF report for Pramaan v2.

Usage:
    python scripts/build_report.py --report results/eval_report.json [--cord results/patram15_cord_cache.json] --out docs/Pramaan_Technical_Report.pdf [--allow-draft]
"""

from __future__ import annotations

import argparse
import html
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

ABLATION_ORDER = [
    ("B0_naive_patram", "B0 · Naive Patram 1.5"),
    ("B1_prompt_only_abstain", "B1 · Prompt-Only Abstain"),
    ("B2_pramaan_pass1_gate", "B2 · Pramaan Pass-1 Gate"),
    ("B3_pramaan_full", "B3 · Pramaan Full (Pass-2)"),
]

TIER_LABELS = {
    "clean": "Clean Invoices",
    "skewed": "Skewed (±4°–6°)",
    "blurred_low_dpi": "Blurred / Low DPI",
    "smudged_total": "Smudged / Occluded",
    "dense_table": "Dense Line Table",
    "corrupted_source": "Corrupted Source Math",
}


def find_chrome_executable() -> str | None:
    env_chrome = os.environ.get("CHROME_PATH")
    if env_chrome and Path(env_chrome).exists():
        return env_chrome
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ]
    for path in candidates:
        if Path(path).exists():
            return path
    for name in ("google-chrome", "chromium", "chromium-browser", "chrome", "msedge"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _svg_ablation_chart(ablations: dict[str, dict[str, Any]]) -> str:
    width, height = 660, 198
    left, right, top, bottom = 52, 22, 26, 46
    plot_w = width - left - right
    plot_h = height - top - bottom
    group_w = plot_w / max(len(ABLATION_ORDER), 1)
    bar_w = 34
    gap = 8

    grid_lines = []
    for tick in (0, 25, 50, 75, 100):
        y = top + plot_h * (1 - tick / 100.0)
        grid_lines.append(
            f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" y2="{y:.1f}" '
            f'stroke="#d8d1c2" stroke-width="0.9" stroke-dasharray="{"none" if tick == 0 else "3,3"}"/>'
            f'<text x="{left - 8}" y="{y + 3.5:.1f}" text-anchor="end" '
            f'font-size="9.5" fill="#5c564a" font-family="Segoe UI, Arial, sans-serif">{tick}%</text>'
        )

    bars = []
    short_labels = ["B0 Naive", "B1 Prompt Abst.", "B2 Pass-1 Gate", "B3 Pramaan Full"]
    for idx, (key, _) in enumerate(ABLATION_ORDER):
        m = ablations.get(key, {})
        err = float(m.get("critical_silent_error_rate_pct", 0.0))
        cov = float(m.get("coverage_pct", 0.0))
        gx = left + idx * group_w + group_w / 2.0

        err_h = plot_h * max(0.0, min(100.0, err)) / 100.0
        cov_h = plot_h * max(0.0, min(100.0, cov)) / 100.0
        x_err = gx - bar_w - gap / 2.0
        x_cov = gx + gap / 2.0
        y_err = top + plot_h - err_h
        y_cov = top + plot_h - cov_h

        err_color = "#1f6f50" if err == 0.0 else "#a63429"
        bars.append(
            f'<rect x="{x_err:.1f}" y="{y_err:.1f}" width="{bar_w}" height="{max(err_h, 1.5):.1f}" '
            f'rx="2" fill="{err_color}"/>'
            f'<text x="{x_err + bar_w / 2:.1f}" y="{y_err - 4:.1f}" text-anchor="middle" '
            f'font-size="9.5" font-weight="700" fill="{err_color}" font-family="Segoe UI, Arial, sans-serif">{err:.1f}%</text>'
            f'<rect x="{x_cov:.1f}" y="{y_cov:.1f}" width="{bar_w}" height="{max(cov_h, 1.5):.1f}" '
            f'rx="2" fill="#2c4a6e"/>'
            f'<text x="{x_cov + bar_w / 2:.1f}" y="{y_cov - 4:.1f}" text-anchor="middle" '
            f'font-size="9.5" font-weight="700" fill="#2c4a6e" font-family="Segoe UI, Arial, sans-serif">{cov:.1f}%</text>'
            f'<text x="{gx:.1f}" y="{height - 20}" text-anchor="middle" '
            f'font-size="10" font-weight="600" fill="#231f1a" font-family="Segoe UI, Arial, sans-serif">{html.escape(short_labels[idx])}</text>'
        )

    legend = (
        f'<rect x="{left}" y="5" width="10" height="10" rx="2" fill="#a63429"/>'
        f'<text x="{left + 14}" y="13.5" font-size="9.5" fill="#231f1a" font-family="Segoe UI, Arial, sans-serif">Critical Silent Error Rate (lower = safer; green = 0.0%)</text>'
        f'<rect x="{left + 306}" y="5" width="10" height="10" rx="2" fill="#2c4a6e"/>'
        f'<text x="{left + 320}" y="13.5" font-size="9.5" fill="#231f1a" font-family="Segoe UI, Arial, sans-serif">Trusted Auto-Pass Coverage</text>'
    )
    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" aria-label="4-step ablation chart">'
        + legend
        + "".join(grid_lines)
        + "".join(bars)
        + "</svg>"
    )


def _svg_architecture() -> str:
    return """<svg viewBox="0 0 700 112" width="100%" role="img" aria-label="Pramaan v2 verification architecture">
  <defs>
    <marker id="arrow" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto">
      <polygon points="0 0, 7 3.5, 0 7" fill="#524a3e"/>
    </marker>
    <marker id="arrowWarn" markerWidth="7" markerHeight="7" refX="6" refY="3.5" orient="auto">
      <polygon points="0 0, 7 3.5, 0 7" fill="#a63429"/>
    </marker>
  </defs>
  <rect x="4" y="18" width="112" height="58" rx="6" fill="#f7f3ea" stroke="#2c4a6e" stroke-width="1.3"/>
  <text x="60" y="39" text-anchor="middle" font-size="9.5" font-weight="700" fill="#1e293b">Pass 1 · OCR 3.0</text>
  <text x="60" y="53" text-anchor="middle" font-size="8.3" fill="#4f483d">bharatgenai/</text>
  <text x="60" y="64" text-anchor="middle" font-size="8.3" fill="#4f483d">Patram1.5-7B</text>

  <line x1="116" y1="47" x2="146" y2="47" stroke="#524a3e" stroke-width="1.3" marker-end="url(#arrow)"/>

  <rect x="148" y="18" width="136" height="58" rx="6" fill="#f7f3ea" stroke="#231f1a" stroke-width="1.3"/>
  <text x="216" y="38" text-anchor="middle" font-size="9.5" font-weight="700" fill="#1e293b">Deterministic Verifier</text>
  <text x="216" y="52" text-anchor="middle" font-size="8.2" fill="#4f483d">Mod-36 GSTIN · State↔Tax</text>
  <text x="216" y="63" text-anchor="middle" font-size="8.2" fill="#4f483d">Line/GST/Round-off Math</text>

  <line x1="284" y1="36" x2="492" y2="36" stroke="#1f6f50" stroke-width="1.3" marker-end="url(#arrow)"/>
  <text x="388" y="30" text-anchor="middle" font-size="7.9" font-weight="600" fill="#1f6f50">All invariants pass → fast path</text>

  <path d="M 216 76 L 216 97 L 368 97 L 368 78" fill="none" stroke="#a63429" stroke-width="1.3" marker-end="url(#arrowWarn)"/>
  <text x="292" y="108" text-anchor="middle" font-size="7.9" font-weight="600" fill="#a63429">Fail / UNCLEAR → manifest-free crop</text>

  <rect x="304" y="42" width="144" height="36" rx="5" fill="#fff8f1" stroke="#a63429" stroke-width="1.2"/>
  <text x="376" y="57" text-anchor="middle" font-size="8.9" font-weight="700" fill="#7c2d12">Pass 2 · Regional Zoom</text>
  <text x="376" y="69" text-anchor="middle" font-size="7.8" fill="#5c564a">2–2.5× header/table/totals crop</text>

  <line x1="448" y1="60" x2="492" y2="60" stroke="#524a3e" stroke-width="1.3" marker-end="url(#arrow)"/>

  <rect x="494" y="10" width="202" height="90" rx="6" fill="#eef4f0" stroke="#1f6f50" stroke-width="1.3"/>
  <text x="595" y="27" text-anchor="middle" font-size="9.5" font-weight="700" fill="#143c2c">Tri-State Audit Gate</text>
  <rect x="506" y="34" width="178" height="17" rx="3" fill="#d8efe3"/>
  <text x="595" y="45.5" text-anchor="middle" font-size="8.1" font-weight="700" fill="#14532d">VERIFIED · Emit Ledger + Proof</text>
  <rect x="506" y="55" width="178" height="17" rx="3" fill="#e0ecfa"/>
  <text x="595" y="66.5" text-anchor="middle" font-size="8.1" font-weight="700" fill="#1e3a8a">AUTO-REPAIRED · Crop Fixed &amp; Logged</text>
  <rect x="506" y="76" width="178" height="17" rx="3" fill="#f9dedb"/>
  <text x="595" y="87.5" text-anchor="middle" font-size="8.1" font-weight="700" fill="#7f1d1d">QUARANTINED · Block + Human Review</text>
</svg>"""


def render_html(report: dict[str, Any], cord: dict[str, Any] | None = None) -> str:
    authentic = bool(report.get("benchmark_authentic", False))
    data_label = html.escape(str(report.get("data_label", "UNKNOWN")))
    metrics = report.get("metrics", {})
    ablations = metrics.get("ablations", {})
    per_tier = metrics.get("per_tier_b3", {})
    total_docs = int(metrics.get("total_docs", 0))

    b0 = ablations.get("B0_naive_patram", {})
    b3 = ablations.get("B3_pramaan_full", {})

    ablation_rows = []
    for key, label in ABLATION_ORDER:
        m = ablations.get(key, {})
        highlight = ' class="row-highlight"' if key == "B3_pramaan_full" else ""
        ablation_rows.append(
            f"<tr{highlight}>"
            f"<td>{html.escape(label)}</td>"
            f"<td class='num'>{m.get('critical_silent_error_rate_pct', 0):.1f}%</td>"
            f"<td class='num'>{m.get('strict_all_field_silent_error_rate_pct', 0):.1f}%</td>"
            f"<td class='num'>{m.get('selective_precision_pct', 0):.1f}%</td>"
            f"<td class='num'>{m.get('coverage_pct', 0):.1f}%</td>"
            f"<td class='num'>{m.get('smudge_quarantine_recall_pct', 0):.1f}%</td>"
            f"<td class='num'>{m.get('corrupted_source_detection_pct', 0):.1f}%</td>"
            f"<td class='num'>{m.get('pass2_trigger_rate_pct', 0):.1f}%</td>"
            f"</tr>"
        )

    tier_rows = []
    for tier, ts in per_tier.items():
        tier_rows.append(
            "<tr>"
            f"<td>{html.escape(TIER_LABELS.get(tier, tier))}</td>"
            f"<td class='num'>{ts.get('total', 0)}</td>"
            f"<td class='num'>{ts.get('b0_err', 0)}</td>"
            f"<td class='num'>{ts.get('b3_err', 0)}</td>"
            f"<td class='num'>{ts.get('verified', 0)}</td>"
            f"<td class='num'>{ts.get('auto_repaired', 0)}</td>"
            f"<td class='num'>{ts.get('quarantined', 0)}</td>"
            "</tr>"
        )

    failure_cases = metrics.get("failure_and_quarantine_cases", [])
    escapes = [c for c in failure_cases if c.get("type") == "SILENT_ERROR_ESCAPE"]
    src_flags = [c for c in failure_cases if c.get("type") == "POSSIBLE_SOURCE_ERROR"]
    quar_only = [c for c in failure_cases if c.get("type") == "QUARANTINED_FOR_REVIEW"]

    cord_block = ""
    if cord and cord.get("summary"):
        cs = cord["summary"]
        cord_block = f"""
        <div class="callout">
          <strong>Real-World Generalisation Check — <code>naver-clova-ix/cord-v2</code> ({cs.get('total_docs', 0)} camera receipts):</strong>
          Clean receipts auto-verified/repaired: <strong>{cs.get('clean_verified_or_repaired', 0)}/{cs.get('clean_total', 0)} ({cs.get('clean_trusted_pct', 0):.1f}%)</strong> &nbsp;|&nbsp;
          Smudged receipts quarantined: <strong>{cs.get('smudged_quarantined', 0)}/{cs.get('smudged_total', 0)} ({cs.get('smudged_quarantine_recall_pct', 0):.1f}%)</strong>.
          Uses the <code>generic_receipt</code> profile automatically with zero GST assumptions.
        </div>"""

    draft_watermark = ""
    draft_badge = '<span class="pill pill-real">VERIFIED MODEL RUN</span>'
    if not authentic:
        draft_watermark = '<div class="watermark">DRAFT — CI FIXTURE PREVIEW ONLY</div>'
        draft_badge = '<span class="pill pill-draft">DRAFT · CI FIXTURE</span>'

    b0_err = float(b0.get("critical_silent_error_rate_pct", 0.0))
    b3_err = float(b3.get("critical_silent_error_rate_pct", 0.0))
    b3_cov = float(b3.get("coverage_pct", 0.0))
    b3_prec = float(b3.get("selective_precision_pct", 0.0))
    b3_src = float(b3.get("corrupted_source_detection_pct", 0.0))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Pramaan v2 — Technical Report</title>
<style>
  @page {{ size: A4; margin: 9mm 11mm 9mm 11mm; }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Arial, sans-serif;
    color: #201c17;
    background: #fcfaf5;
    margin: 0;
    font-size: 8.75pt;
    line-height: 1.34;
  }}
  .page {{ position: relative; page-break-after: always; }}
  .page:last-child {{ page-break-after: auto; }}
  .watermark {{
    position: fixed; top: 44%; left: 50%;
    transform: translate(-50%, -50%) rotate(-30deg);
    font-size: 26pt; font-weight: 800; letter-spacing: 2px;
    color: rgba(166, 52, 41, 0.12);
    white-space: nowrap; pointer-events: none; z-index: 99;
  }}
  header {{
    border-bottom: 2px solid #231f1a;
    padding-bottom: 8px;
    margin-bottom: 11px;
    display: flex;
    justify-content: space-between;
    align-items: flex-end;
    gap: 12px;
  }}
  .eyebrow {{
    font-size: 7.4pt; font-weight: 700; letter-spacing: 1.1px;
    text-transform: uppercase; color: #8c4a27; margin-bottom: 2px;
  }}
  h1 {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 18.5pt; margin: 0 0 2px 0; line-height: 1.12; color: #191612;
  }}
  .subtitle {{ font-size: 8.8pt; color: #524a3e; margin: 0; }}
  .meta-right {{ text-align: right; font-size: 7.8pt; color: #4f483d; white-space: nowrap; }}
  .pill {{
    display: inline-block; padding: 2px 7px; border-radius: 999px;
    font-size: 6.8pt; font-weight: 700; letter-spacing: 0.6px; margin-bottom: 3px;
  }}
  .pill-real {{ background: #d8efe3; color: #14532d; border: 1px solid #9bd1b5; }}
  .pill-draft {{ background: #f9dedb; color: #7f1d1d; border: 1px solid #e2a49c; }}
  h2 {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 11pt; color: #191612;
    border-bottom: 1px solid #d5cebf;
    padding-bottom: 2px; margin: 8.5px 0 4.5px 0;
  }}
  p {{ margin: 0 0 4.5px 0; }}
  .kpi-row {{
    display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin: 9px 0 11px 0;
  }}
  .kpi {{
    background: #f5f0e4; border: 1px solid #d8d1c2; border-radius: 6px; padding: 7px 9px;
  }}
  .kpi .label {{ font-size: 7pt; text-transform: uppercase; letter-spacing: 0.5px; color: #645c4f; font-weight: 700; }}
  .kpi .value {{ font-size: 15pt; font-weight: 800; color: #191612; line-height: 1.2; margin-top: 2px; }}
  .kpi .value.good {{ color: #1f6f50; }}
  .kpi .note {{ font-size: 7pt; color: #5c564a; margin-top: 1px; }}
  .card {{
    background: #ffffff; border: 1px solid #dcd5c6; border-radius: 6px; padding: 8px 10px; margin-bottom: 9px;
  }}
  table {{ width: 100%; border-collapse: collapse; font-size: 7.9pt; margin: 3px 0 6px 0; }}
  th, td {{ border: 1px solid #d8d1c2; padding: 3.6px 5.5px; text-align: left; }}
  th {{ background: #efe9dc; font-weight: 700; color: #201c17; font-size: 7.4pt; }}
  td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  tr.row-highlight {{ background: #eef6f1; font-weight: 700; }}
  .two-col {{ display: grid; grid-template-columns: 1.05fr 0.95fr; gap: 9px; }}
  ul {{ margin: 2px 0 4px 0; padding-left: 15px; }}
  li {{ margin-bottom: 2px; }}
  .callout {{
    background: #f2f5f9; border-left: 3.5px solid #2c4a6e;
    padding: 7px 10px; font-size: 8.2pt; border-radius: 0 5px 5px 0; margin: 8px 0;
  }}
  code {{
    font-family: Consolas, "Courier New", monospace;
    background: #f1ece1; padding: 1px 4px; border-radius: 3px; font-size: 7.7pt;
  }}
  pre {{
    font-family: Consolas, "Courier New", monospace;
    background: #201d19; color: #f4efe6;
    padding: 8px 10px; border-radius: 5px; font-size: 7.6pt; line-height: 1.45; margin: 4px 0 0 0;
    overflow: hidden;
  }}
  footer {{
    border-top: 1px solid #d5cebf; margin-top: 8px; padding-top: 4px;
    font-size: 7.2pt; color: #6c6558; display: flex; justify-content: space-between;
  }}
</style>
</head>
<body>
{draft_watermark}

<section class="page">
  <header>
    <div>
      <div class="eyebrow">Patram Innovision Hackathon · BharatGen Track 3: Zero Silent Errors</div>
      <h1>Pramaan v2</h1>
      <p class="subtitle">Deterministic Verification &amp; Manifest-Free Recovery Ledger for <code>bharatgenai/Patram1.5-7B</code></p>
    </div>
    <div class="meta-right">
      {draft_badge}<br/>
      <strong>Vaaibhav Arora</strong> (Solo)<br/>
      github.com/Vaaibhavarora25/pramaan-patram<br/>
      Backend: <code>{data_label}</code>
    </div>
  </header>

  <p>
    <strong>Problem &amp; Core Insight:</strong> Prompting a document VLM to output JSON turns smudges, skew, and OCR misreads into
    <em>silent numerical errors</em>—invoices that pass straight into accounting systems with wrong GSTINs or grand totals.
    <strong>Pramaan v2</strong> pairs <code>bharatgenai/Patram1.5-7B</code>'s native OCR 3.0 reading and abstention with a
    zero-hallucination verification ledger: every extracted document passes deterministic Indian GST / arithmetic invariants before
    release, triggering <strong>manifest-free high-DPI regional crop re-reads</strong> on failures and quarantining unresolved fields
    with full rupee-exposure diffs for human review.
  </p>

  <div class="kpi-row">
    <div class="kpi">
      <div class="label">Critical Silent Error Rate</div>
      <div class="value good">{b0_err:.1f}% → {b3_err:.1f}%</div>
      <div class="note">B0 naive vs. B3 Pramaan Full</div>
    </div>
    <div class="kpi">
      <div class="label">Selective Precision</div>
      <div class="value good">{b3_prec:.1f}%</div>
      <div class="note">Exact accuracy on trusted docs</div>
    </div>
    <div class="kpi">
      <div class="label">Trusted Coverage (B3)</div>
      <div class="value">{b3_cov:.1f}%</div>
      <div class="note">Recovered via Pass-2 crop zoom</div>
    </div>
    <div class="kpi">
      <div class="label">Corrupted Source Caught</div>
      <div class="value good">{b3_src:.1f}%</div>
      <div class="note">Flagged POSSIBLE SOURCE ERROR</div>
    </div>
  </div>

  <h2>1. System Architecture (Zero External OCR · Manifest-Free Inference)</h2>
  <div class="card">{_svg_architecture()}</div>
  <ul>
    <li><strong>Dual Verification Profiles:</strong> <code>indian_gst</code> checks Mod-36 GSTIN checksums, <strong>state-code ↔ INTRA/INTER tax consistency</strong>, HSN format, discounts, round-off, line-item math (<code>qty × rate == amount</code>), and tax slab totals. <code>generic_receipt</code> validates arbitrary non-GST receipts (e.g., CORD-v2 camera photos).</li>
    <li><strong>Manifest-Free Pass-2 Recovery:</strong> Failing fields map strictly to normalized page layout bands (<code>header</code>, <code>table</code>, <code>totals</code>, <code>totals_tight</code>) upscaled 2.0–2.5× with autocontrast—<strong>zero oracle bounding-box leakage</strong>.</li>
    <li><strong>Safe Data Guarantee:</strong> Evaluation uses <strong>{total_docs} bilingual synthetic GST invoices</strong> (3 layouts: <code>classic_tally</code>, <code>modern_two_col</code>, <code>compact_pos</code>; crisp Devanagari headers) with zero real PII, plus optional public <code>CORD-v2</code> receipts.</li>
  </ul>

  <h2>2. Four-Step Ablation Benchmark (B0 → B1 → B2 → B3)</h2>
  <div class="card">{_svg_ablation_chart(ablations)}</div>
  <table>
    <thead>
      <tr>
        <th>Configuration</th>
        <th class="num">Crit. Err%</th>
        <th class="num">Strict Err%</th>
        <th class="num">Precision%</th>
        <th class="num">Coverage%</th>
        <th class="num">Smudge Rec%</th>
        <th class="num">Src Err%</th>
        <th class="num">Pass-2%</th>
      </tr>
    </thead>
    <tbody>
      {"".join(ablation_rows)}
    </tbody>
  </table>
  {cord_block}

  <footer>
    <span>Pramaan v2 · MIT License · Zero-PII Evaluation Harness</span>
    <span>Page 1 of 2</span>
  </footer>
</section>

<section class="page">
  <header>
    <div>
      <div class="eyebrow">Pramaan v2 · Evaluation Detail &amp; Reproducibility</div>
      <h1 style="font-size:15pt;">Per-Tier Behaviour, Failure Analysis &amp; Auditability</h1>
    </div>
    <div class="meta-right">
      {draft_badge}<br/>
      Dataset: {total_docs} docs · 6 tiers
    </div>
  </header>

  <h2>3. Per-Tier Breakdown (B0 Naive Errors vs. B3 Pramaan Full Outcomes)</h2>
  <table>
    <thead>
      <tr>
        <th>Document Tier</th>
        <th class="num">Docs</th>
        <th class="num">B0 Silent Err</th>
        <th class="num">B3 Silent Err</th>
        <th class="num">Verified</th>
        <th class="num">Auto-Repaired</th>
        <th class="num">Quarantined</th>
      </tr>
    </thead>
    <tbody>
      {"".join(tier_rows)}
    </tbody>
  </table>

  <div class="two-col">
    <div>
      <h2>4. Why Pass-2 Regional Zoom Matters</h2>
      <ul>
        <li><strong>Prompting alone (B1) is insufficient:</strong> asking a 7B VLM to output <code>"UNCLEAR"</code> still allows confident hallucinations on partially occluded totals and skewed checksum digits.</li>
        <li><strong>Deterministic gating (B2) stops silent errors</strong> immediately by blocking any failed invariant, but drops auto-pass coverage on recoverable blur/skew/dense-table defects.</li>
        <li><strong>Targeted re-reading (B3) restores coverage</strong> without sacrificing precision: only failing documents trigger Pass-2 zoom crops, keeping clean invoices on the single-pass fast path.</li>
        <li><strong>Source vs. OCR distinction:</strong> when Pass 1 and zoomed Pass 2 agree on mathematically inconsistent printed totals, Pramaan flags <code>POSSIBLE SOURCE ERROR</code> instead of retrying endlessly.</li>
      </ul>
    </div>
    <div>
      <h2>5. Honest Failure Modes &amp; Limitations</h2>
      <ul>
        <li><strong>Silent escapes observed:</strong> <strong>{len(escapes)}</strong> in this run ({len(src_flags)} source-error quarantines, {len(quar_only)} unreadable/occluded quarantines).</li>
        <li><strong>Unchecked non-math fields:</strong> vendor names or free-text item descriptions without a mathematical or checksum invariant cannot be deterministically verified against the image alone.</li>
        <li><strong>Layout-band assumption:</strong> manifest-free crops cover standard vertical invoice bands (<code>header</code>/<code>table</code>/<code>totals</code>); exotic landscape or rotated-90° forms need orientation pre-normalization.</li>
        <li><strong>Compensating digit errors:</strong> two equal-and-opposite errors in separate line items could theoretically preserve the sum; line-level <code>qty × rate == amount</code> catches most such pairs.</li>
      </ul>
    </div>
  </div>

  <h2>6. Operator Workbench &amp; Real-World Integration</h2>
  <p>
    The included FastAPI editorial workbench (<code>src/pramaan/app.py</code>) gives auditors a zero-clutter split view: annotated invoice and zoomed Pass-2 crop proof on the left, deterministic invariant ledger and <strong>₹ Silent Exposure Blocked</strong> diff card on the right. It supports:
  </p>
  <ul>
    <li><strong>Live unseen uploads (<code>POST /api/verify/upload</code>):</strong> judge-supplied PNG/JPG invoices run through the exact same manifest-free verification pipeline with automatic <code>indian_gst</code> / <code>generic_receipt</code> profile selection.</li>
    <li><strong>Re-verified human overrides:</strong> reviewers cannot force a broken total past the gate; entering a corrected value re-runs every deterministic invariant before promoting a document to <code>HUMAN-VERIFIED</code>.</li>
    <li><strong>Tamper-evident export (<code>GET /api/documents/{{id}}/audit.json</code>):</strong> exports schema <code>pramaan.audit.v2</code> containing Pass-1 read, crop coordinates, Pass-2 repair diff, invariant proof trail, and final verdict for ERP/Tally ingestion.</li>
  </ul>

  <h2>7. One-Command Reproducibility</h2>
  <pre># 1. Install &amp; generate 48 bilingual synthetic GST invoices (3 layouts, 6 tiers, zero PII)
pip install -e ".[dev]"
python scripts/generate_dataset.py --out data/synthetic --per-tier 8 --seed 42

# 2. Run 4-step ablation (replay cached Kaggle 2xT4 Patram 1.5 outputs or live vLLM/Transformers)
python eval/run_eval.py --backend replay --cache results/patram15_real_cache.json --out results/eval_report.json

# 3. Rebuild this 2-page PDF report &amp; launch the operator workbench
python scripts/build_report.py --report results/eval_report.json --out docs/Pramaan_Technical_Report.pdf
uvicorn pramaan.app:app --reload --port 8080</pre>

  <h2>8. Roadmap &amp; Next Steps</h2>
  <ul>
    <li><strong>Page orientation normalization:</strong> add lightweight 90°/180°/270° angle classification prior to Pass-2 band cropping for mobile camera uploads.</li>
    <li><strong>Multi-page ledger chaining:</strong> carry forward page subtotals, PO numbers, and TDS rules across multi-page supplier bills and e-way bills.</li>
    <li><strong>Domain packs beyond GST:</strong> extend the declarative invariant profile registry to Indian purchase orders, utility bills, and hospital discharge summaries.</li>
  </ul>

  <footer>
    <span>Repository: https://github.com/Vaaibhavarora25/pramaan-patram · Model: bharatgenai/Patram1.5-7B</span>
    <span>Page 2 of 2</span>
  </footer>
</section>
</body>
</html>
"""


def compile_pdf(html_text: str, out_path: Path) -> None:
    chrome = find_chrome_executable()
    if not chrome:
        raise RuntimeError(
            "Chrome/Edge executable not found for PDF rendering. Set CHROME_PATH environment variable."
        )
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as tmp:
        tmp.write(html_text)
        tmp_html = Path(tmp.name)
    try:
        file_url = tmp_html.resolve().as_uri()
        cmd = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={out_path.resolve()}",
            file_url,
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if res.returncode != 0 or not out_path.exists() or out_path.stat().st_size == 0:
            raise RuntimeError(f"Headless Chrome PDF build failed (rc={res.returncode}): {res.stderr}")
    finally:
        if tmp_html.exists():
            tmp_html.unlink()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build 2-page A4 technical PDF report for Pramaan v2.")
    parser.add_argument("--report", required=True, help="Path to eval_report.json")
    parser.add_argument("--cord", default=None, help="Optional path to patram15_cord_cache.json")
    parser.add_argument("--out", default="docs/Pramaan_Technical_Report.pdf", help="Output PDF path")
    parser.add_argument(
        "--allow-draft",
        action="store_true",
        help="Allow rendering a watermarked DRAFT preview from non-authentic CI fixture reports.",
    )
    args = parser.parse_args(argv)

    report_path = Path(args.report)
    if not report_path.exists():
        print(f"ERROR: Report file not found: {report_path}", file=sys.stderr)
        return 1

    report = json.loads(report_path.read_text(encoding="utf-8"))
    if not report.get("benchmark_authentic", False) and not args.allow_draft:
        print(
            "REFUSING TO BUILD FINAL REPORT: benchmark_authentic is False "
            f"(data_label={report.get('data_label')}). Run real Patram 1.5 on Kaggle 2xT4 first, "
            "or pass --allow-draft strictly for a watermarked layout preview.",
            file=sys.stderr,
        )
        return 2

    cord = None
    if args.cord:
        cord_path = Path(args.cord)
        if cord_path.exists():
            cord = json.loads(cord_path.read_text(encoding="utf-8"))

    html_text = render_html(report, cord=cord)
    out_path = Path(args.out)
    compile_pdf(html_text, out_path)
    print(f"Built {'DRAFT ' if not report.get('benchmark_authentic') else ''}PDF report -> {out_path.resolve()} ({out_path.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
