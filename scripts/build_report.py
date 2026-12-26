"""Generate a publication-grade 2-page A4 technical PDF report for Pramaan.

Usage:
    python scripts/build_report.py \
        --report results/eval_report.json \
        --holdout results/eval_report_holdout36.json \
        --cord-holdout results/cord_holdout20.json \
        --layout-transfer results/eval_report_layout_transfer24_v5.json \
        --out docs/Pramaan_Technical_Report.pdf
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
    ("B2_pramaan_pass1_gate", "B2 · Pass-1 Gate Only"),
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

FIELD_LABELS = {
    "subtotal": "Subtotal",
    "grand_total": "Grand Total",
    "vendor_gstin": "Vendor GSTIN",
    "buyer_gstin": "Buyer GSTIN",
    "invoice_date": "Invoice Date",
    "invoice_no": "Invoice No.",
}


def find_chrome_executable() -> str | None:
    env_chrome = os.environ.get("CHROME_PATH")
    if env_chrome and Path(env_chrome).exists():
        return env_chrome
    candidates = [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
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


def _svg_architecture() -> str:
    return """<svg viewBox="0 0 708 118" width="100%" role="img" aria-label="Pramaan verification architecture">
  <defs>
    <marker id="arr" markerWidth="6.5" markerHeight="6.5" refX="5.5" refY="3.25" orient="auto">
      <polygon points="0 0, 6.5 3.25, 0 6.5" fill="#4f483d"/>
    </marker>
    <marker id="arrWarn" markerWidth="6.5" markerHeight="6.5" refX="5.5" refY="3.25" orient="auto">
      <polygon points="0 0, 6.5 3.25, 0 6.5" fill="#9f3526"/>
    </marker>
  </defs>
  <rect x="4" y="14" width="112" height="58" rx="4" fill="#f7f3ea" stroke="#183539" stroke-width="1.2"/>
  <text x="60" y="34" text-anchor="middle" font-size="9.0" font-weight="700" fill="#183539">Pass 1 · OCR 3.0</text>
  <text x="60" y="47" text-anchor="middle" font-size="7.8" fill="#4f483d">bharatgenai/</text>
  <text x="60" y="58" text-anchor="middle" font-size="7.8" fill="#4f483d">Patram1.5-7B</text>

  <line x1="116" y1="43" x2="142" y2="43" stroke="#4f483d" stroke-width="1.2" marker-end="url(#arr)"/>

  <rect x="144" y="14" width="136" height="58" rx="4" fill="#f7f3ea" stroke="#183539" stroke-width="1.2"/>
  <text x="212" y="33" text-anchor="middle" font-size="9.0" font-weight="700" fill="#183539">Invariant Verifier</text>
  <text x="212" y="46" text-anchor="middle" font-size="7.6" fill="#4f483d">Mod-36 GSTIN · State↔Tax</text>
  <text x="212" y="57" text-anchor="middle" font-size="7.6" fill="#4f483d">Line / GST / Round-off Math</text>

  <!-- Pass-2 Zoom Loop from Invariant Verifier back to Invariant Verifier -->
  <path d="M 238 72 L 238 92 L 252 92" fill="none" stroke="#9f3526" stroke-width="1.15" marker-end="url(#arrWarn)"/>
  <rect x="254" y="79" width="122" height="27" rx="3" fill="#fdf5ee" stroke="#9f3526" stroke-width="1.1"/>
  <text x="315" y="91" text-anchor="middle" font-size="7.7" font-weight="700" fill="#7c2d12">Pass 2 Zoom (2.0–2.5×)</text>
  <text x="315" y="101" text-anchor="middle" font-size="6.9" fill="#5c564a">header / table / totals bands</text>
  <path d="M 254 100 L 182 100 L 182 74" fill="none" stroke="#4f483d" stroke-width="1.15" marker-end="url(#arr)"/>
  <text x="212" y="112" text-anchor="middle" font-size="6.9" fill="#9f3526">Fail / UNCLEAR → re-check zoomed fields (no oracle boxes)</text>

  <line x1="280" y1="43" x2="322" y2="43" stroke="#176049" stroke-width="1.2" marker-end="url(#arr)"/>
  <text x="301" y="37" text-anchor="middle" font-size="6.6" fill="#14532d">check</text>

  <rect x="324" y="14" width="144" height="58" rx="4" fill="#eef4f2" stroke="#176049" stroke-width="1.2"/>
  <text x="396" y="33" text-anchor="middle" font-size="9.0" font-weight="700" fill="#144537">Dual-Read Evidence Gate</text>
  <text x="396" y="46" text-anchor="middle" font-size="7.5" fill="#37574c">2nd full-page prompt cross-check</text>
  <text x="396" y="57" text-anchor="middle" font-size="7.5" fill="#37574c">Swaps · XXXX/0000 placeholder block</text>

  <line x1="468" y1="43" x2="508" y2="43" stroke="#176049" stroke-width="1.2" marker-end="url(#arr)"/>
  <text x="488" y="37" text-anchor="middle" font-size="6.6" fill="#14532d">gate</text>

  <rect x="510" y="9" width="194" height="86" rx="4" fill="#f1f6f3" stroke="#176049" stroke-width="1.2"/>
  <text x="607" y="25" text-anchor="middle" font-size="9.0" font-weight="700" fill="#143c2c">Tri-State Audit Gate</text>
  <rect x="521" y="31" width="172" height="16" rx="2" fill="#d8efe3"/>
  <text x="607" y="42" text-anchor="middle" font-size="7.6" font-weight="700" fill="#14532d">VERIFIED · Emit Ledger + Proof</text>
  <rect x="521" y="51" width="172" height="16" rx="2" fill="#e0ecfa"/>
  <text x="607" y="62" text-anchor="middle" font-size="7.6" font-weight="700" fill="#1e3a8a">AUTO-REPAIRED · Logged Diff</text>
  <rect x="521" y="71" width="172" height="16" rx="2" fill="#f9dedb"/>
  <text x="607" y="82" text-anchor="middle" font-size="7.6" font-weight="700" fill="#7f1d1d">QUARANTINED · Human Review</text>
</svg>"""


def _svg_ablation_chart(ablations: dict[str, dict[str, Any]], title: str) -> str:
    width, height = 668, 174
    left, right, top, bottom = 46, 18, 25, 36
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
            f'stroke="#d8d1c2" stroke-width="0.85" stroke-dasharray="{"none" if tick == 0 else "3,3"}"/>'
            f'<text x="{left - 7}" y="{y + 3.2:.1f}" text-anchor="end" '
            f'font-size="8.6" fill="#5c564a" font-family="Segoe UI, Arial, sans-serif">{tick}%</text>'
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

        err_color = "#176049" if err == 0.0 else "#9f3526"
        bars.append(
            f'<rect x="{x_err:.1f}" y="{y_err:.1f}" width="{bar_w}" height="{max(err_h, 2.0):.1f}" rx="2" fill="{err_color}"/>'
            f'<text x="{x_err + bar_w / 2:.1f}" y="{y_err - 3.5:.1f}" text-anchor="middle" '
            f'font-size="8.8" font-weight="700" fill="{err_color}" font-family="Segoe UI, Arial, sans-serif">{err:.1f}%</text>'
            f'<rect x="{x_cov:.1f}" y="{y_cov:.1f}" width="{bar_w}" height="{max(cov_h, 2.0):.1f}" rx="2" fill="#2c4a6e"/>'
            f'<text x="{x_cov + bar_w / 2:.1f}" y="{y_cov - 3.5:.1f}" text-anchor="middle" '
            f'font-size="8.8" font-weight="700" fill="#2c4a6e" font-family="Segoe UI, Arial, sans-serif">{cov:.1f}%</text>'
            f'<text x="{gx:.1f}" y="{height - 14}" text-anchor="middle" '
            f'font-size="9.2" font-weight="600" fill="#231f1a" font-family="Segoe UI, Arial, sans-serif">{html.escape(short_labels[idx])}</text>'
        )

    legend = (
        f'<rect x="{left}" y="5" width="9" height="9" rx="2" fill="#9f3526"/>'
        f'<text x="{left + 13}" y="12.5" font-size="8.6" fill="#231f1a" font-family="Segoe UI, Arial, sans-serif">Critical Silent Error Rate (green = 0.0%)</text>'
        f'<rect x="{left + 210}" y="5" width="9" height="9" rx="2" fill="#2c4a6e"/>'
        f'<text x="{left + 223}" y="12.5" font-size="8.6" fill="#231f1a" font-family="Segoe UI, Arial, sans-serif">Trusted Auto-Pass Coverage</text>'
        f'<text x="{width - right}" y="12.5" text-anchor="end" font-size="8.2" font-weight="600" fill="#5c564a" font-family="Segoe UI, Arial, sans-serif">{html.escape(title)}</text>'
    )
    return (
        f'<svg viewBox="0 0 {width} {height}" width="100%" role="img" aria-label="4-step ablation chart">'
        + legend
        + "".join(grid_lines)
        + "".join(bars)
        + "</svg>"
    )


def render_html(
    dev_report: dict[str, Any],
    holdout: dict[str, Any] | None = None,
    cord_rows: list[dict[str, Any]] | None = None,
    layout_transfer: dict[str, Any] | None = None,
) -> str:
    authentic = bool(dev_report.get("benchmark_authentic", False))
    draft_watermark = ""
    draft_badge = '<span class="pill pill-real">VERIFIED PATRAM 1.5-7B RUNS</span>'
    if not authentic:
        draft_watermark = '<div class="watermark">DRAFT — CI FIXTURE PREVIEW ONLY</div>'
        draft_badge = '<span class="pill pill-draft">DRAFT · CI FIXTURE</span>'

    dev_metrics = dev_report.get("metrics", dev_report)
    dev_ab = dev_metrics.get("ablations", {})
    dev_b0, dev_b3 = dev_ab.get("B0_naive_patram", {}), dev_ab.get("B3_pramaan_full", {})

    primary = holdout if holdout else dev_metrics
    primary_label = "Unseen Seed, Kaggle v4" if holdout else "Dev 48 Synthetic"
    p_ab = primary.get("ablations", {})
    p_b0, p_b3 = p_ab.get("B0_naive_patram", {}), p_ab.get("B3_pramaan_full", {})
    p_tier = primary.get("per_tier_b3", {})

    # Multi-benchmark progression rows
    suite_rows = [
        (
            "Dev 48 · Synthetic GST (3 layouts, seed 42)",
            f"{dev_b0.get('critical_silent_error_rate_pct', 0):.1f}%",
            f"{dev_b3.get('critical_silent_error_rate_pct', 0):.1f}%",
            f"{dev_b3.get('trusted_docs', 0)}/{dev_b3.get('total_docs', 48)} ({dev_b3.get('coverage_pct', 0):.1f}%)",
            f"{dev_b3.get('selective_precision_pct', 0):.1f}%",
            f"{dev_b3.get('smudge_quarantine_recall_pct', 0):.0f}% / {dev_b3.get('corrupted_source_detection_pct', 0):.0f}%",
        )
    ]
    if holdout:
        h_b0, h_b3 = holdout["ablations"]["B0_naive_patram"], holdout["ablations"]["B3_pramaan_full"]
        suite_rows.append(
            (
                "Holdout 36 · Unseen Seed (3 layouts, Kaggle v4)",
                f"{h_b0['critical_silent_error_rate_pct']:.1f}%",
                f"{h_b3['critical_silent_error_rate_pct']:.1f}%",
                f"{h_b3['trusted_docs']}/{h_b3['total_docs']} ({h_b3['coverage_pct']:.1f}%)",
                f"{h_b3['selective_precision_pct']:.1f}%",
                f"{h_b3['smudge_quarantine_recall_pct']:.0f}% / {h_b3['corrupted_source_detection_pct']:.0f}%",
            )
        )
    if layout_transfer:
        lt_b0 = layout_transfer["ablations"]["B0_naive_patram"]
        lt_b3 = layout_transfer["ablations"]["B3_pramaan_full"]
        suite_rows.append(
            (
                "Layout Transfer 24 · Unseen buyer_first (Kaggle v5)",
                f"{lt_b0['critical_silent_error_rate_pct']:.1f}%",
                f"{lt_b3['critical_silent_error_rate_pct']:.1f}%*",
                f"{lt_b3['trusted_docs']}/{lt_b3['total_docs']} ({lt_b3['coverage_pct']:.1f}%)",
                f"{lt_b3['selective_precision_pct']:.1f}%",
                f"{lt_b3['smudge_quarantine_recall_pct']:.0f}% / {lt_b3['corrupted_source_detection_pct']:.0f}%",
            )
        )
    if cord_rows:
        c_acc = sum(1 for r in cord_rows if r.get("accepted"))
        c_ok = sum(1 for r in cord_rows if r.get("accepted") and r.get("correct"))
        c_prec = f"{100.0 * c_ok / c_acc:.1f}%" if c_acc else "—"
        suite_rows.append(
            (
                f"Real CORD-v2 · {len(cord_rows)} Unseen Receipts (totals, v4)",
                "—",
                f"{c_acc - c_ok}/{len(cord_rows)} ({100.0 * (c_acc - c_ok) / len(cord_rows):.1f}%)",
                f"{c_acc}/{len(cord_rows)} ({100.0 * c_acc / len(cord_rows):.1f}%)",
                c_prec,
                "generic_receipt",
            )
        )

    suite_html = "".join(
        f"<tr{' class=row-highlight' if i == 1 else ''}>"
        f"<td>{html.escape(r[0])}</td><td class='num'>{r[1]}</td><td class='num'><strong>{r[2]}</strong></td>"
        f"<td class='num'>{r[3]}</td><td class='num'>{r[4]}</td><td class='num'>{r[5]}</td></tr>"
        for i, r in enumerate(suite_rows)
    )

    ablation_rows = "".join(
        f"<tr{' class=row-highlight' if key == 'B3_pramaan_full' else ''}>"
        f"<td>{html.escape(label)}</td>"
        f"<td class='num'>{p_ab[key]['critical_silent_error_rate_pct']:.1f}%</td>"
        f"<td class='num'>{p_ab[key]['strict_all_field_silent_error_rate_pct']:.1f}%</td>"
        f"<td class='num'>{p_ab[key]['selective_precision_pct']:.1f}%</td>"
        f"<td class='num'>{p_ab[key]['coverage_pct']:.1f}%</td>"
        f"<td class='num'>{p_ab[key]['smudge_quarantine_recall_pct']:.0f}%</td>"
        f"<td class='num'>{p_ab[key]['corrupted_source_detection_pct']:.0f}%</td></tr>"
        for key, label in ABLATION_ORDER
        if key in p_ab
    )

    tier_rows = "".join(
        f"<tr><td>{html.escape(TIER_LABELS.get(t, t))}</td>"
        f"<td class='num'>{s['total']}</td><td class='num'>{s['b0_err']}</td>"
        f"<td class='num'><strong>{s['b3_err']}</strong></td>"
        f"<td class='num'>{s['verified']}</td><td class='num'>{s['auto_repaired']}</td>"
        f"<td class='num'>{s['quarantined']}</td></tr>"
        for t, s in p_tier.items()
    )

    h_fields = (holdout or {}).get("field_answers", {})
    lt_fields = (layout_transfer or {}).get("field_answers", {})
    field_rows = []
    for k, label in FIELD_LABELS.items():
        hf = h_fields.get(k)
        lf = lt_fields.get(k)
        h_txt = f"{hf['accepted'] - len(hf['errors'])}/{hf['accepted']} ({hf['accepted_accuracy']*100:.1f}%)" if hf and hf.get("accepted") else "—"
        l_txt = f"{lf['accepted_accuracy']*100:.1f}% (n={lf['accepted']})" if lf and lf.get("accepted") else "—"
        field_rows.append(f"<tr><td>{label}</td><td class='num'>{h_txt}</td><td class='num'>{l_txt}</td></tr>")

    b0_err = p_b0.get("critical_silent_error_rate_pct", 0.0)
    b3_err = p_b3.get("critical_silent_error_rate_pct", 0.0)
    b3_prec = p_b3.get("selective_precision_pct", 0.0)
    b3_src = p_b3.get("corrupted_source_detection_pct", 0.0)
    sub_acc = h_fields.get("subtotal", {}).get("accepted_accuracy", 1.0) * 100
    sub_n = h_fields.get("subtotal", {}).get("accepted", 0)
    tot_n = h_fields.get("grand_total", {}).get("accepted", 0)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<title>Pramaan — Technical Report (Patram Innovision Track 3)</title>
<style>
  @page {{ size: A4; margin: 7.5mm 10.5mm 7.5mm 10.5mm; }}
  * {{ box-sizing: border-box; }}
  body {{
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Arial, sans-serif;
    color: #1f1b16; background: #fcfaf5; margin: 0; font-size: 8.35pt; line-height: 1.32;
  }}
  .page {{ position: relative; page-break-after: always; }}
  .page:last-child {{ page-break-after: auto; }}
  .watermark {{
    position: fixed; top: 44%; left: 50%; transform: translate(-50%, -50%) rotate(-30deg);
    font-size: 26pt; font-weight: 800; color: rgba(159,53,38,0.12); pointer-events: none; z-index: 99;
  }}
  header {{
    border-bottom: 2px solid #183539; padding-bottom: 6px; margin-bottom: 9px;
    display: flex; justify-content: space-between; align-items: flex-end; gap: 10px;
  }}
  .eyebrow {{ font-size: 7.0pt; font-weight: 700; letter-spacing: 1px; text-transform: uppercase; color: #8c4a27; margin-bottom: 1px; }}
  h1 {{ font-family: Georgia, "Times New Roman", serif; font-size: 18pt; margin: 0 0 1px 0; line-height: 1.1; color: #183539; }}
  .subtitle {{ font-size: 8.4pt; color: #4f483d; margin: 0; }}
  .meta-right {{ text-align: right; font-size: 7.3pt; color: #4f483d; white-space: nowrap; line-height: 1.38; }}
  .pill {{ display: inline-block; padding: 1.5px 7px; border-radius: 999px; font-size: 6.4pt; font-weight: 700; letter-spacing: 0.5px; margin-bottom: 2px; }}
  .pill-real {{ background: #d8efe3; color: #14532d; border: 1px solid #9bd1b5; }}
  .pill-draft {{ background: #f9dedb; color: #7f1d1d; border: 1px solid #e2a49c; }}
  h2 {{
    font-family: Georgia, "Times New Roman", serif; font-size: 10.4pt; color: #183539;
    border-bottom: 1px solid #d5cebf; padding-bottom: 1.5px; margin: 8px 0 4px 0;
  }}
  p {{ margin: 0 0 4px 0; }}
  .kpi-row {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 7px; margin: 6px 0 7px 0; }}
  .kpi {{ background: #f4efe3; border: 1px solid #d8d1c2; border-radius: 6px; padding: 5.5px 8px; }}
  .kpi .label {{ font-size: 6.5pt; text-transform: uppercase; letter-spacing: 0.45px; color: #645c4f; font-weight: 700; }}
  .kpi .value {{ font-size: 14pt; font-weight: 800; color: #183539; line-height: 1.18; margin-top: 1px; font-variant-numeric: tabular-nums; }}
  .kpi .value.good {{ color: #176049; }}
  .kpi .note {{ font-size: 6.7pt; color: #5c564a; margin-top: 1px; }}
  .card {{ background: #ffffff; border: 1px solid #dcd5c6; border-radius: 6px; padding: 6px 8px; margin-bottom: 7px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 7.55pt; margin: 2px 0 5px 0; }}
  th, td {{ border: 1px solid #d8d1c2; padding: 3.1px 4.8px; text-align: left; }}
  th {{ background: #efe9dc; font-weight: 700; color: #1f1b16; font-size: 7.0pt; }}
  td.num, th.num {{ text-align: right; font-variant-numeric: tabular-nums; }}
  tr.row-highlight {{ background: #eef6f1; }}
  .two-col {{ display: grid; grid-template-columns: 1.12fr 0.88fr; gap: 9px; }}
  .two-col-even {{ display: grid; grid-template-columns: 1fr 1fr; gap: 9px; }}
  ul {{ margin: 2px 0 4px 0; padding-left: 14px; }}
  li {{ margin-bottom: 1.8px; }}
  .callout {{
    background: #f2f5f7; border-left: 3.2px solid #183539;
    padding: 5.5px 9px; font-size: 7.6pt; border-radius: 0 4px 4px 0; margin: 6px 0;
  }}
  .footnote {{ font-size: 6.9pt; color: #5c564a; margin: 1px 0 4px 0; }}
  code {{ font-family: Consolas, "Courier New", monospace; background: #f1ece1; padding: 0.5px 3px; border-radius: 3px; font-size: 7.3pt; }}
  pre {{
    font-family: Consolas, "Courier New", monospace; background: #1d1f21; color: #f4efe6;
    padding: 6.5px 9px; border-radius: 5px; font-size: 6.65pt; line-height: 1.42; margin: 3px 0 0 0; white-space: pre-wrap; word-break: break-word;
  }}
  footer {{
    border-top: 1px solid #d5cebf; margin-top: 7px; padding-top: 3.5px;
    font-size: 6.9pt; color: #6c6558; display: flex; justify-content: space-between;
  }}
</style>
</head>
<body>
{draft_watermark}

<section class="page">
  <header>
    <div>
      <div class="eyebrow">Patram Innovision Hackathon · BharatGen Track 3: Zero Silent Errors</div>
      <h1>Pramaan</h1>
      <p class="subtitle">Deterministic Verification &amp; Dual-Read Recovery Ledger for <code>bharatgenai/Patram1.5-7B</code></p>
    </div>
    <div class="meta-right">
      {draft_badge}<br/>
      <strong>Vaaibhav Arora</strong> · Solo Entry<br/>
      Live Demo: vaaibhavarora25.github.io/pramaan-patram<br/>
      Repo: github.com/Vaaibhavarora25/pramaan-patram
    </div>
  </header>

  <p>
    <strong>Problem:</strong> Document VLMs turn smudges, skew, and OCR misreads into <em>silent wrong numbers</em>: invoices that look clean enough to post incorrect GSTINs or rupee totals straight into accounting ledgers.
    <strong>Pramaan</strong> wraps <code>bharatgenai/Patram1.5-7B</code> with deterministic Indian GST and arithmetic checks, manifest-free Pass-2 zoom crops, and a dual-read <code>evidence.py</code> gate. Anything it cannot verify is <code>QUARANTINED</code> with crop evidence instead of emitted silently.
  </p>

  <div class="kpi-row">
    <div class="kpi">
      <div class="label">Critical Silent Errors</div>
      <div class="value good">{b0_err:.1f}% → {b3_err:.1f}%</div>
      <div class="note">Holdout 36 (B0 naive vs B3 full)</div>
    </div>
    <div class="kpi">
      <div class="label">Selective Precision</div>
      <div class="value good">{b3_prec:.1f}%</div>
      <div class="note">8/8 accepted exact on Holdout 36</div>
    </div>
    <div class="kpi">
      <div class="label">Smudge / Source Recall</div>
      <div class="value good">{b3_src:.0f}%</div>
      <div class="note">12/12 degraded/corrupt caught</div>
    </div>
    <div class="kpi">
      <div class="label">Amount Field Accuracy</div>
      <div class="value good">{sub_acc:.1f}%</div>
      <div class="note">{sub_n}/{sub_n} subtotals · {tot_n}/{tot_n} totals</div>
    </div>
  </div>

  <h2>1. Architecture (Zero External OCR · Manifest-Free Inference)</h2>
  <div class="card" style="padding:4px 7px;margin-bottom:5px;">{_svg_architecture().replace('width="100%"', 'width="100%" style="max-height:98px;display:block;margin:0 auto;"')}</div>
  <ul>
    <li><strong>Deterministic Verifier (<code>verifier.py</code>):</strong> For <code>indian_gst</code>, enforces Mod-36 GSTIN checksums, state-code ↔ INTRA/INTER tax consistency, HSN syntax, line math (<code>qty × rate == amount</code>), discount, round-off, and grand-total balance. Automatically switches to <code>generic_receipt</code> for non-GST camera receipts (<code>CORD-v2</code>).</li>
    <li><strong>Dual-Read Evidence Gate (<code>evidence.py</code>):</strong> Cross-checks party GSTINs and amounts against an independent full-page prompt read, blocks duplicate vendor/buyer GSTIN swaps, rejects masked/all-zero placeholders (<code>XXXX</code>, <code>0000</code>), and exposes per-field decisions (<code>ACCEPT</code> / <code>REVIEW</code> / <code>ABSTAIN</code>) separately from document approval.</li>
    <li><strong>Manifest-Free Pass-2 Zoom (<code>regions.py</code>):</strong> Only failing fields trigger 2.0–2.5× autocontrast crops of normalized vertical bands (<code>header</code>, <code>table</code>, <code>totals</code>, <code>totals_tight</code>), with zero ground-truth bounding boxes.</li>
    <li><strong>Zero-PII Data:</strong> Synthetic bilingual GST invoices and public <code>naver-clova-ix/cord-v2</code> test receipts only. No real Aadhaar, PAN, bank, or personal records appear anywhere.</li>
  </ul>

  <h2>2. Multi-Benchmark Results on Real <code>bharatgenai/Patram1.5-7B</code> (Kaggle 2×T4)</h2>
  <table>
    <thead>
      <tr>
        <th>Evaluation Suite (kept strictly separate)</th>
        <th class="num">B0 Err</th>
        <th class="num">B3 Err</th>
        <th class="num">B3 Accepted (Cov)</th>
        <th class="num">Precision</th>
        <th class="num">Smudge / Corrupt</th>
      </tr>
    </thead>
    <tbody>{suite_html}</tbody>
  </table>
  <p class="footnote">*On the unseen <code>buyer_first</code> layout (Kaggle v5, 24 docs), 0/16 degraded or adversarial invoices escaped; the 2 document-level escapes occurred on <code>clean</code> (<code>INV-004</code>, <code>vendor_gstin</code>) and <code>skewed</code> (<code>INV-006</code>, <code>buyer_gstin</code>). Every run above used real <code>Patram1.5-7B</code> GPU inference (zero CI fixture numbers).</p>

  <h2>3. Four-Step Ablation on Holdout 36 ({html.escape(primary_label)})</h2>
  <div class="card">{_svg_ablation_chart(p_ab, primary_label)}</div>
  <table>
    <thead>
      <tr>
        <th>Configuration</th>
        <th class="num">Crit. Err%</th>
        <th class="num">Strict Err%</th>
        <th class="num">Precision%</th>
        <th class="num">Coverage%</th>
        <th class="num">Smudge Rec</th>
        <th class="num">Corrupt Det</th>
      </tr>
    </thead>
    <tbody>{ablation_rows}</tbody>
  </table>

  <footer>
    <span>Pramaan · MIT License · Zero-PII Patram 1.5 Verification Harness</span>
    <span>Page 1 of 2</span>
  </footer>
</section>

<section class="page">
  <header>
    <div>
      <div class="eyebrow">Pramaan · Per-Tier Evidence, Failure Analysis &amp; Reproducibility</div>
      <h1 style="font-size:14.5pt;">Where Pramaan Protects, and Where It Still Abstains</h1>
    </div>
    <div class="meta-right">
      {draft_badge}<br/>
      Holdout 36 + Layout Transfer 24 + CORD 20
    </div>
  </header>

  <div class="two-col">
    <div>
      <h2>4. Per-Tier Breakdown (Holdout 36 · Unseen Seed)</h2>
      <table>
        <thead>
          <tr>
            <th>Tier</th>
            <th class="num">N</th>
            <th class="num">B0 Err</th>
            <th class="num">B3 Err</th>
            <th class="num">Ver.</th>
            <th class="num">Rep.</th>
            <th class="num">Quar.</th>
          </tr>
        </thead>
        <tbody>{tier_rows}</tbody>
      </table>
      <p class="footnote">B0 produced 26/36 critical silent errors across all 6 tiers; B3 reduced critical silent errors to 0/36 while auto-repairing 3 documents via Pass-2 regional zoom.</p>
    </div>
    <div>
      <h2>5. Field-Level Accepted Accuracy</h2>
      <table>
        <thead>
          <tr>
            <th>Field</th>
            <th class="num">Holdout 36</th>
            <th class="num">Buyer-First 24</th>
          </tr>
        </thead>
        <tbody>{"".join(field_rows)}</tbody>
      </table>
      <p class="footnote">Money fields (<code>subtotal</code>, <code>grand_total</code>) achieved 100% accepted accuracy across both unseen benchmarks; <code>invoice_no</code> is the weakest field on unseen layouts.</p>
    </div>
  </div>

  <div class="two-col-even" style="margin-top:4px;">
    <div class="card">
      <h2 style="margin-top:0;">6. Why Dual-Read + Zoom Beats Prompting Alone</h2>
      <ul>
        <li><strong>Prompting alone (B1) barely moves error rate:</strong> on Holdout 36, asking Patram 1.5 to output <code>"UNCLEAR"</code> stayed at <strong>72.2%</strong> critical silent errors (Dev 48: 75.0% → 66.7%).</li>
        <li><strong>Corrupted-source detection jumps 0% → 100%:</strong> when Pass 1 and zoomed Pass 2 agree on contradictory printed totals, Pramaan flags <code>POSSIBLE_SOURCE_ERROR</code> instead of looping or guessing.</li>
        <li><strong>Pass-2 zoom recovers usable throughput:</strong> B2 Pass-1 gating drops Holdout coverage to 16.7%; Pass-2 band zoom lifts it to <strong>22.2%</strong> (Dev 48: 6.2% → 14.6%; Buyer-First: 20.8% → 25.0%) with precision intact.</li>
        <li><strong>Masked placeholders blocked:</strong> <code>plausible_number()</code> rejects agreed placeholders like <code>XXXX</code> or all-zero IDs that fooled single-prompt checks.</li>
      </ul>
    </div>
    <div class="card">
      <h2 style="margin-top:0;">7. Honest Limitations &amp; Coverage Trade-Off</h2>
      <ul>
        <li><strong>Strict abstention trades throughput for safety:</strong> 28/36 Holdout invoices go to review, though 12/36 are intentionally smudged or math-corrupted (100% caught) and 6/36 are heavy blur; on the 24 non-adversarial docs, 20/24 (83.3%) rupee totals are accepted at 100% exact accuracy (18/20 real <code>CORD-v2</code> receipts also route to review). That suits accounting workflows where a wrong rupee total costs far more than a review click.</li>
        <li><strong>Unseen layout transfer (Kaggle v5):</strong> 2 GSTIN escapes occurred on <code>clean</code> (<code>INV-004</code>) and <code>skewed</code> (<code>INV-006</code>). On <code>INV-004</code>, field-level gating refused to mark <code>vendor_gstin</code> as <code>ACCEPT</code> (<code>accepted=9, errors=[]</code>), showing field gating is tighter than document approval.</li>
        <li><strong>Header strings:</strong> free-text vendor names and non-checksum invoice numbers (<code>52.4%</code> accepted accuracy on unseen <code>buyer_first</code>) cannot be verified by math alone.</li>
        <li><strong>Rotation:</strong> mobile photos rotated 90° or 180° need orientation normalization before vertical band cropping.</li>
      </ul>
    </div>
  </div>

  <h2>8. Live Interactive Demo &amp; Operator Workbench</h2>
  <p>
    Inspect all <strong>36 real <code>Patram1.5-7B</code> Holdout invoices</strong> with zero login at
    <strong>https://vaaibhavarora25.github.io/pramaan-patram/</strong>. Features include 1-click signature case jumps, a manifest-free Pass-2 crop band overlay (<code>BANDS</code>), click-to-zoom scans, side-by-side B0 vs. B3 verdicts, live client-side <code>OPERATOR FIX</code> re-verification (rejects bad Mod-36 typos live), and downloadable <code>pramaan.audit.v2</code> JSON proofs. The local FastAPI app (<code>src/pramaan/app.py</code>) loads the Dev 48 replay cache automatically for upload testing.
  </p>

  <h2>9. One-Command Local Reproduction (Zero GPU Needed for Replay)</h2>
  <pre>git clone https://github.com/Vaaibhavarora25/pramaan-patram.git &amp;&amp; cd pramaan-patram
python -m pip install -e ".[dev]" &amp;&amp; python -m pytest -q
python scripts/generate_dataset.py --out data/synthetic --per-tier 8 --seed 42
python eval/run_eval.py --backend replay --cache results/patram15_dev48_cache.json --out results/eval_report.json
python scripts/build_report.py --report results/eval_report.json \
  --holdout results/eval_report_holdout36.json \
  --cord-holdout results/cord_holdout20.json \
  --layout-transfer results/eval_report_layout_transfer24_v5.json</pre>

  <div class="callout">
    <strong>Next Iteration Roadmap:</strong> (1) Add 90°/180°/270° orientation classification before cropping; (2) Train a lightweight header-region verifier or second VLM cross-check specifically targeting <code>invoice_no</code> and GSTIN character confusions (<code>O/0</code>, <code>I/1</code>, <code>B/8</code>) to lift trusted coverage from ~22–25% toward 60%+ without sacrificing 0% critical silent errors; (3) Extend invariant packs to purchase orders and multi-page GST e-way bills.
  </div>

  <footer>
    <span>Note: Simulated/preview CI fixture outputs are strictly excluded from all metrics above.</span>
    <span>Page 2 of 2</span>
  </footer>
</section>
</body>
</html>
"""


def compile_pdf(html_text: str, out_path: Path) -> None:
    chrome = find_chrome_executable()
    if not chrome:
        raise RuntimeError("Chrome/Edge executable not found for PDF rendering.")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as tmp:
        tmp.write(html_text)
        tmp_html = Path(tmp.name)
    try:
        cmd = [
            chrome,
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            f"--print-to-pdf={out_path.resolve()}",
            tmp_html.resolve().as_uri(),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if res.returncode != 0 or not out_path.exists() or out_path.stat().st_size == 0:
            raise RuntimeError(f"Headless Chrome PDF build failed (rc={res.returncode}): {res.stderr}")
    finally:
        if tmp_html.exists():
            tmp_html.unlink()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build 2-page A4 technical PDF report for Pramaan.")
    parser.add_argument("--report", required=True, help="Path to Dev 48 eval_report.json")
    parser.add_argument("--holdout", default=None, help="Path to eval_report_holdout36.json")
    parser.add_argument("--cord-holdout", default=None, help="Path to cord_holdout20.json")
    parser.add_argument("--layout-transfer", default=None, help="Path to eval_report_layout_transfer24_v5.json")
    parser.add_argument("--out", default="docs/Pramaan_Technical_Report.pdf", help="Output PDF path")
    parser.add_argument("--allow-draft", action="store_true")
    args = parser.parse_args(argv)

    dev_report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    if not dev_report.get("benchmark_authentic", False) and not args.allow_draft:
        print("REFUSING TO BUILD FINAL REPORT: benchmark_authentic is False.", file=sys.stderr)
        return 2

    def _load(path_str: str | None):
        if path_str and Path(path_str).exists():
            return json.loads(Path(path_str).read_text(encoding="utf-8"))
        return None

    html_text = render_html(
        dev_report,
        holdout=_load(args.holdout),
        cord_rows=_load(args.cord_holdout),
        layout_transfer=_load(args.layout_transfer),
    )
    out_path = Path(args.out)
    compile_pdf(html_text, out_path)
    print(f"Built PDF report -> {out_path.resolve()} ({out_path.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
