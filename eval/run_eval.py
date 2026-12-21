"""4-step reproducible ablation evaluator for Pramaan (Track 3: Zero Silent Errors).

Compares in one command:
  B0: Naive Patram 1.5 (no abstention prompt, no verifier)
  B1: Patram 1.5 + OCR 3.0 Prompt-Only Abstention (single pass, no verifier)
  B2: Pramaan Pass-1 Gate Only (B1 + deterministic verifier, no Pass-2 zoom)
  B3: Pramaan Full (B1 + verifier + manifest-free Pass-2 regional zoom + gate)
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from PIL import Image

from pramaan.models import DocumentManifestEntry, ExtractedInvoice, VerificationRecord
from pramaan.patram_client import PASS1_NAIVE_PROMPT, PASS1_OCR3_ABSTAIN_PROMPT, build_client
from pramaan.verifier import _to_float, is_unclear, verify_image

CRITICAL_FIELDS = ("vendor_gstin", "buyer_gstin", "invoice_date", "subtotal", "cgst", "sgst", "igst", "grand_total")
ALL_FIELDS = CRITICAL_FIELDS + ("invoice_no", "vendor_name")


def _field_matches(gt_val: Any, pred_val: Any) -> bool:
    if is_unclear(pred_val):
        return False
    gt_f = _to_float(gt_val)
    pr_f = _to_float(pred_val)
    if gt_f is not None and pr_f is not None:
        return abs(gt_f - pr_f) <= 0.05
    return str(gt_val).strip().upper() == str(pred_val).strip().upper()


def _wrong_fields(gt: ExtractedInvoice, pred: ExtractedInvoice | None, strict_all: bool = False) -> list[str]:
    if pred is None:
        return ["full_page"]
    fields = ALL_FIELDS if strict_all else CRITICAL_FIELDS
    wrong = [f for f in fields if not _field_matches(getattr(gt, f), getattr(pred, f))]
    if len(gt.line_items) != len(pred.line_items):
        wrong.append("line_items_count")
    else:
        for i, (g_row, p_row) in enumerate(zip(gt.line_items, pred.line_items)):
            if not _field_matches(g_row.qty, p_row.qty) or not _field_matches(g_row.rate, p_row.rate) or not _field_matches(g_row.amount, p_row.amount):
                wrong.append(f"line_item_{i}")
    return wrong


def _abstained_any_critical(pred: ExtractedInvoice | None) -> bool:
    if pred is None:
        return True
    return any(is_unclear(getattr(pred, f)) for f in CRITICAL_FIELDS)


def _pct(n: int, d: int) -> float:
    return round(100.0 * n / d, 1) if d else 0.0


def summarize_records(
    entries: list[DocumentManifestEntry],
    records: list[VerificationRecord],
    use_pass1_only: bool = False,
    no_gate: bool = False,
) -> dict[str, Any]:
    by_id = {r.doc_id: r for r in records}
    total = len(entries)
    trusted = 0
    crit_silent_err = 0
    strict_silent_err = 0
    trusted_crit_exact = 0
    smudged_total = 0
    smudged_quar = 0
    corrupted_total = 0
    corrupted_quar = 0
    pass2_triggered = 0
    lat_sum = 0.0

    for e in entries:
        r = by_id[e.doc_id]
        lat_sum += r.latency_ms
        if r.regions_queried:
            pass2_triggered += 1

        pred = r.pass1_invoice if (no_gate or use_pass1_only) else r.final_invoice
        if no_gate:
            is_trusted = not _abstained_any_critical(pred)
        else:
            is_trusted = r.verdict in ("VERIFIED", "AUTO-REPAIRED")

        crit_w = _wrong_fields(e.ground_truth, pred, strict_all=False)
        strict_w = _wrong_fields(e.ground_truth, pred, strict_all=True)

        if is_trusted:
            trusted += 1
            if e.source_corrupted:
                # Trusting a corrupted source document is always a critical silent error!
                crit_silent_err += 1
                strict_silent_err += 1
            else:
                if crit_w:
                    crit_silent_err += 1
                else:
                    trusted_crit_exact += 1
                if strict_w:
                    strict_silent_err += 1

        if e.tier == "smudged_total":
            smudged_total += 1
            if not is_trusted:
                smudged_quar += 1
        if e.tier == "corrupted_source":
            corrupted_total += 1
            if not is_trusted:
                corrupted_quar += 1

    return {
        "total_docs": total,
        "trusted_docs": trusted,
        "coverage_pct": _pct(trusted, total),
        "critical_silent_errors": crit_silent_err,
        "critical_silent_error_rate_pct": _pct(crit_silent_err, total),
        "strict_all_field_silent_errors": strict_silent_err,
        "strict_all_field_silent_error_rate_pct": _pct(strict_silent_err, total),
        "selective_precision_pct": _pct(trusted_crit_exact, trusted),
        "smudge_quarantine_recall_pct": _pct(smudged_quar, smudged_total),
        "corrupted_source_detection_pct": _pct(corrupted_quar, corrupted_total),
        "pass2_trigger_rate_pct": _pct(pass2_triggered, total) if not (no_gate or use_pass1_only) else 0.0,
        "mean_latency_ms": round(lat_sum / total, 2) if total else 0.0,
    }


def compute_ablation_suite(
    entries: list[DocumentManifestEntry],
    b0_records: list[VerificationRecord],
    b1_records: list[VerificationRecord],
    b2_records: list[VerificationRecord],
    b3_records: list[VerificationRecord],
) -> dict[str, Any]:
    tier_stats: dict[str, dict[str, int]] = defaultdict(
        lambda: {"total": 0, "b0_err": 0, "b3_err": 0, "verified": 0, "auto_repaired": 0, "quarantined": 0}
    )
    b0_map = {r.doc_id: r for r in b0_records}
    b3_map = {r.doc_id: r for r in b3_records}
    failure_cases: list[dict[str, Any]] = []

    for e in entries:
        ts = tier_stats[e.tier]
        ts["total"] += 1
        r0, r3 = b0_map[e.doc_id], b3_map[e.doc_id]
        if (not _abstained_any_critical(r0.pass1_invoice)) and (_wrong_fields(e.ground_truth, r0.pass1_invoice) or e.source_corrupted):
            ts["b0_err"] += 1
        if r3.verdict == "VERIFIED":
            ts["verified"] += 1
        elif r3.verdict == "AUTO-REPAIRED":
            ts["auto_repaired"] += 1
        else:
            ts["quarantined"] += 1
            failure_cases.append(
                {
                    "doc_id": e.doc_id,
                    "tier": e.tier,
                    "layout": e.layout,
                    "type": "POSSIBLE_SOURCE_ERROR" if r3.possible_source_error else "QUARANTINED_FOR_REVIEW",
                    "quarantined_fields": r3.quarantined_fields,
                }
            )
        if r3.verdict in ("VERIFIED", "AUTO-REPAIRED") and (_wrong_fields(e.ground_truth, r3.final_invoice) or e.source_corrupted):
            ts["b3_err"] += 1
            failure_cases.append(
                {
                    "doc_id": e.doc_id,
                    "tier": e.tier,
                    "layout": e.layout,
                    "type": "SILENT_ERROR_ESCAPE",
                    "wrong_fields": _wrong_fields(e.ground_truth, r3.final_invoice, strict_all=True),
                }
            )

    return {
        "total_docs": len(entries),
        "ablations": {
            "B0_naive_patram": summarize_records(entries, b0_records, no_gate=True),
            "B1_prompt_only_abstain": summarize_records(entries, b1_records, no_gate=True),
            "B2_pramaan_pass1_gate": summarize_records(entries, b2_records, use_pass1_only=True),
            "B3_pramaan_full": summarize_records(entries, b3_records),
        },
        "per_tier_b3": dict(tier_stats),
        "failure_and_quarantine_cases": failure_cases,
    }


def run_suite(
    entries: list[DocumentManifestEntry],
    data_dir: Path,
    client: Any,
) -> tuple[dict[str, Any], list[VerificationRecord]]:
    b0, b1, b2, b3 = [], [], [], []
    for e in entries:
        with Image.open(data_dir / e.image_path) as raw_img:
            img = raw_img.convert("RGB")
            b0.append(verify_image(img, client, e.doc_id, e.tier, e.layout, "indian_gst", PASS1_NAIVE_PROMPT, "b0", False))
            b1.append(verify_image(img, client, e.doc_id, e.tier, e.layout, "indian_gst", PASS1_OCR3_ABSTAIN_PROMPT, "b1", False))
            b2.append(verify_image(img, client, e.doc_id, e.tier, e.layout, "indian_gst", PASS1_OCR3_ABSTAIN_PROMPT, "b1", False))
            b3.append(verify_image(img, client, e.doc_id, e.tier, e.layout, "indian_gst", PASS1_OCR3_ABSTAIN_PROMPT, "b1", True))
    return compute_ablation_suite(entries, b0, b1, b2, b3), b3


def main() -> None:
    parser = argparse.ArgumentParser(description="Run 4-step ablation evaluation for Pramaan.")
    parser.add_argument("--backend", choices=("replay", "transformers", "vllm", "ci_fixture"), default="replay")
    parser.add_argument("--dataset", default="data/synthetic/manifest.json")
    parser.add_argument("--cache", default="results/patram15_real_cache.json")
    parser.add_argument("--load-in-4bit", action="store_true")
    parser.add_argument("--out", default="results/eval_report.json")
    args = parser.parse_args()

    manifest_path = Path(args.dataset)
    if not manifest_path.exists():
        raise FileNotFoundError(f"Manifest not found at {manifest_path}. Run scripts/generate_dataset.py first.")
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = [DocumentManifestEntry.model_validate(d) for d in raw["documents"]]
    client = build_client(
        args.backend,
        cache_path=args.cache,
        load_in_4bit=args.load_in_4bit,
        entries_by_id={e.doc_id: e for e in entries},
    )

    metrics, b3_records = run_suite(entries, manifest_path.parent, client)
    report = {
        "backend": client.backend_name,
        "benchmark_authentic": client.benchmark_authentic,
        "data_label": client.data_label,
        "dataset": str(manifest_path),
        "metrics": metrics,
        "records": [r.model_dump() for r in b3_records],
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print("=" * 84)
    print(f"PRAMAAN 4-STEP ABLATION REPORT  |  BACKEND: {client.data_label}")
    if not client.benchmark_authentic:
        print("WARNING: CI_FIXTURE_NOT_FOR_BENCHMARK — Do NOT cite as real Patram 1.5 scores!")
    print("=" * 84)
    print(f"{'System':<25} {'CritErr%':>9} {'Strict%':>8} {'Prec%':>7} {'Cov%':>7} {'Smudg%':>7} {'SrcErr%':>8}")
    for name, m in metrics["ablations"].items():
        print(
            f"{name:<25} {m['critical_silent_error_rate_pct']:>8.1f}% "
            f"{m['strict_all_field_silent_error_rate_pct']:>7.1f}% "
            f"{m['selective_precision_pct']:>6.1f}% {m['coverage_pct']:>6.1f}% "
            f"{m['smudge_quarantine_recall_pct']:>6.1f}% {m['corrupted_source_detection_pct']:>7.1f}%"
        )
    print("-" * 84)
    print(f"{'Tier':<18} {'Docs':>4} {'B0Err':>6} {'B3Err':>6} {'Verif':>6} {'Repair':>7} {'Quar':>6}")
    for tier, ts in metrics["per_tier_b3"].items():
        print(
            f"{tier:<18} {ts['total']:>4} {ts['b0_err']:>6} {ts['b3_err']:>6} "
            f"{ts['verified']:>6} {ts['auto_repaired']:>7} {ts['quarantined']:>6}"
        )
    print("=" * 84)
    print(f"Saved report to {out_path.resolve()}")


if __name__ == "__main__":
    main()
