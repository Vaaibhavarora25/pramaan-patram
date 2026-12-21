"""Comprehensive tests for Pramaan v2 (manifest-free, dual-profile, 4-step ablation)."""

from __future__ import annotations

import io
import random
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from eval.run_eval import run_suite
from pramaan.app import app
from pramaan.models import DocumentManifestEntry, ExtractedInvoice, LineItem
from pramaan.patram_client import (
    PASS1_OCR3_ABSTAIN_PROMPT,
    CIFixtureClient,
    ReplayPatramClient,
    safe_parse_invoice,
)
from pramaan.regions import crop_layout_region, map_fields_to_regions
from pramaan.synth import generate_dataset, generate_invoice_data, make_synthetic_gstin
from pramaan.verifier import (
    apply_human_resolution,
    check_invariants,
    compute_gstin_check_digit,
    is_valid_gstin,
    resolve_profile,
    verify_image,
)


def _sample_invoice(supply_type: str = "INTRA") -> ExtractedInvoice:
    rng = random.Random(7)
    inv = generate_invoice_data(rng, idx=1, tier="clean")
    sub = float(inv.subtotal or 0.0)
    rate = float(inv.tax_rate_pct or 18.0)
    if supply_type == "INTRA":
        gst = make_synthetic_gstin(rng, "07")
        half = round(sub * (rate / 200.0), 2)
        return inv.model_copy(
            update={"vendor_gstin": gst, "buyer_gstin": make_synthetic_gstin(rng, "07"), "supply_type": "INTRA", "cgst": half, "sgst": half, "igst": 0.0, "grand_total": round(sub + 2 * half, 2)}
        )
    igst = round(sub * (rate / 100.0), 2)
    return inv.model_copy(
        update={"vendor_gstin": make_synthetic_gstin(rng, "07"), "buyer_gstin": make_synthetic_gstin(rng, "27"), "supply_type": "INTER", "cgst": 0.0, "sgst": 0.0, "igst": igst, "grand_total": round(sub + igst, 2)}
    )


def test_gstin_mod36_and_state_validation() -> None:
    rng = random.Random(99)
    g = make_synthetic_gstin(rng, "07")
    assert is_valid_gstin(g)[0] is True
    assert g[-1] == compute_gstin_check_digit(g[:14])
    assert is_valid_gstin(g[:-1] + ("0" if g[-1] != "0" else "1"))[0] is False
    assert is_valid_gstin("99ABCDE1234F1Z5")[0] is False
    assert is_valid_gstin("UNCLEAR")[0] is False


def test_state_code_supply_type_mismatch_caught() -> None:
    inv = _sample_invoice("INTRA")
    inv.buyer_gstin = make_synthetic_gstin(random.Random(3), "27")  # Different state, still marked INTRA!
    res = {r.name: r for r in check_invariants(inv, "indian_gst")}
    assert res["state_code_supply_type"].passed is False


def test_invariants_intra_inter_discount_roundoff() -> None:
    inv = _sample_invoice("INTRA")
    assert all(r.passed for r in check_invariants(inv, "indian_gst"))
    inter = _sample_invoice("INTER")
    assert all(r.passed for r in check_invariants(inter, "indian_gst"))
    # With discount & round_off
    sub = float(inv.subtotal or 0.0)
    disc = 100.0
    half = round((sub - disc) * (float(inv.tax_rate_pct or 18.0) / 200.0), 2)
    raw_gt = sub - disc + 2 * half
    rounded = round(raw_gt)
    roff = round(rounded - raw_gt, 2)
    disc_inv = inv.model_copy(update={"discount": disc, "cgst": half, "sgst": half, "igst": 0.0, "round_off": roff, "grand_total": rounded})
    assert all(r.passed for r in check_invariants(disc_inv, "indian_gst"))


def test_generic_receipt_profile_passes_non_gst() -> None:
    rec = ExtractedInvoice(
        vendor_name="Sample Cafe",
        line_items=[LineItem(description="Latte", qty=2, rate=150.0, amount=300.0)],
        subtotal=300.0,
        service_charge=30.0,
        grand_total=330.0,
    )
    assert resolve_profile(rec, "auto") == "generic_receipt"
    assert all(r.passed for r in check_invariants(rec, "generic_receipt"))


def test_generic_receipt_catches_total_mismatch() -> None:
    rec = ExtractedInvoice(
        line_items=[LineItem(description="Tea", qty=1, rate=50.0, amount=50.0)],
        subtotal=50.0,
        grand_total=90.0,
    )
    res = {r.name: r for r in check_invariants(rec, "generic_receipt")}
    assert res["receipt_total_balance"].passed is False


def test_tax_split_diagnostic_message() -> None:
    inv = _sample_invoice("INTRA")
    total_tax = round(float(inv.cgst or 0.0) + float(inv.sgst or 0.0), 2)
    inv.cgst = 0.0
    inv.sgst = 0.0
    inv.igst = total_tax
    res = {r.name: r for r in check_invariants(inv, "indian_gst")}
    assert res["tax_slab_split"].passed is False
    assert "INTRA/INTER split" in res["tax_slab_split"].message


def test_safe_parse_handles_abstention_and_trailing_comma() -> None:
    inv, st = safe_parse_invoice("I don't know, the invoice total is completely unreadable.")
    assert inv is None
    assert st == "MODEL_ABSTAINED"
    inv2, st2 = safe_parse_invoice('```json\n{"grand_total": 120.0,}\n```')
    assert inv2 is not None and st2 == "OK" and float(inv2.grand_total or 0) == 120.0
    inv3, st3 = safe_parse_invoice("<<<corrupt>>>")
    assert inv3 is None and st3 == "UNPARSEABLE_JSON"


def test_manifest_free_regions_and_mapping() -> None:
    img = Image.new("RGB", (1200, 1600), (255, 255, 255))
    for name in ("header", "table", "totals", "totals_tight"):
        crop, bbox = crop_layout_region(img, name)  # type: ignore[arg-type]
        assert crop.width > 0 and crop.height > 0
        assert bbox[2] > bbox[0] and bbox[3] > bbox[1]
    grouped = map_fields_to_regions(["vendor_gstin", "line_item_0_amount", "grand_total"])
    assert set(grouped.keys()) == {"header", "table", "totals_tight"}


def test_multi_layout_48_doc_generation(tmp_path: Path) -> None:
    entries = generate_dataset(tmp_path, per_tier=8, seed=42)
    assert len(entries) == 48
    assert {e.tier for e in entries} == {"clean", "skewed", "blurred_low_dpi", "smudged_total", "dense_table", "corrupted_source"}
    assert {e.layout for e in entries} == {"classic_tally", "modern_two_col", "compact_pos"}
    assert sum(1 for e in entries if e.source_corrupted) == 8


def test_four_step_ablation_and_source_error_flag(tmp_path: Path) -> None:
    entries = generate_dataset(tmp_path, per_tier=4, seed=42)
    client = CIFixtureClient(entries_by_id={e.doc_id: e for e in entries})
    metrics, b3 = run_suite(entries, tmp_path, client)
    abl = metrics["ablations"]
    assert abl["B0_naive_patram"]["critical_silent_error_rate_pct"] > abl["B1_prompt_only_abstain"]["critical_silent_error_rate_pct"]
    assert abl["B3_pramaan_full"]["critical_silent_error_rate_pct"] == 0.0
    assert abl["B3_pramaan_full"]["coverage_pct"] > abl["B2_pramaan_pass1_gate"]["coverage_pct"]
    assert abl["B3_pramaan_full"]["corrupted_source_detection_pct"] == 100.0
    src_errs = [r for r in b3 if r.tier == "corrupted_source"]
    assert all(r.possible_source_error is True and r.verdict == "QUARANTINED" for r in src_errs)


def test_replay_missing_cache_raises(tmp_path: Path) -> None:
    try:
        ReplayPatramClient(tmp_path / "nope.json")
        raise AssertionError("Expected FileNotFoundError")
    except FileNotFoundError as exc:
        assert "Patram1.5-7B" in str(exc)


def test_unseen_upload_and_audit_json_api() -> None:
    tc = TestClient(app)
    assert tc.get("/").status_code == 200
    s = tc.get("/api/summary").json()
    assert s["metrics"]["ablations"]["B3_pramaan_full"]["critical_silent_error_rate_pct"] == 0.0

    # Download audit JSON
    docs = tc.get("/api/documents?verdict=QUARANTINED").json()["documents"]
    assert len(docs) >= 1
    doc_id = docs[0]["doc_id"]
    audit = tc.get(f"/api/documents/{doc_id}/audit.json")
    assert audit.status_code == 200
    assert audit.json()["schema"] == "pramaan.audit.v2"
    assert tc.get(f"/api/regions/{doc_id}/totals_tight").status_code == 200

    # Upload an unseen synthetic image
    buf = io.BytesIO()
    Image.new("RGB", (600, 800), (245, 245, 245)).save(buf, format="PNG")
    buf.seek(0)
    up = tc.post(
        "/api/verify/upload",
        files={"file": ("unseen.png", buf.getvalue(), "image/png")},
        data={"profile": "auto"},
    )
    assert up.status_code == 200
    up_rec = up.json()["record"]
    assert up_rec["tier"] == "unseen"
    assert up_rec["verdict"] == "QUARANTINED"


def test_human_resolution_flow(tmp_path: Path) -> None:
    entries = generate_dataset(tmp_path, per_tier=2, seed=42)
    smudged = next(e for e in entries if e.tier == "smudged_total")
    client = CIFixtureClient(entries_by_id={smudged.doc_id: smudged})
    with Image.open(tmp_path / smudged.image_path) as img:
        rec = verify_image(img.convert("RGB"), client, smudged.doc_id, smudged.tier, smudged.layout, "indian_gst", PASS1_OCR3_ABSTAIN_PROMPT, "b1", True)
    assert rec.verdict == "QUARANTINED"
    field = smudged.occluded_field or "grand_total"
    assert apply_human_resolution(rec, {field: "9999999"}).verdict == "QUARANTINED"
    fixed = apply_human_resolution(rec, {field: getattr(smudged.ground_truth, field)}, notes="checked")
    assert fixed.verdict == "HUMAN-VERIFIED"


def test_build_report_honesty_guard_rejects_ci_fixture(tmp_path: Path) -> None:
    import json
    from scripts.build_report import main as build_report_main

    fake_report = tmp_path / "ci_report.json"
    fake_report.write_text(
        json.dumps({"benchmark_authentic": False, "data_label": "CI_FIXTURE_NOT_FOR_BENCHMARK", "metrics": {}}),
        encoding="utf-8",
    )
    out_pdf = tmp_path / "should_not_exist.pdf"
    rc = build_report_main(["--report", str(fake_report), "--out", str(out_pdf)])
    assert rc == 2
    assert not out_pdf.exists()
