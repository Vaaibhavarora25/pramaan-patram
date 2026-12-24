"""Dual-profile deterministic verifier + manifest-free adaptive regional re-read."""

from __future__ import annotations

import re
import math
import time
from datetime import datetime
from typing import Any

from PIL import Image

from pramaan.models import (
    DocumentManifestEntry,
    ExtractedInvoice,
    InvariantResult,
    Profile,
    RepairStep,
    ResolvedProfile,
    Tier,
    VerificationRecord,
)
from pramaan.patram_client import PASS1_OCR3_ABSTAIN_PROMPT, PatramClient
from pramaan.regions import crop_layout_region, map_fields_to_regions

GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
VALID_STATE_CODES = (
    "01", "02", "03", "04", "05", "06", "07", "08", "09", "10",
    "11", "12", "13", "14", "15", "16", "17", "18", "19", "20",
    "21", "22", "23", "24", "26", "27", "29", "30", "31", "32",
    "33", "34", "35", "36", "37", "38",
)
GSTIN_RE = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
HSN_RE = re.compile(r"^[0-9]{4}([0-9]{2})?([0-9]{2})?$")
UNCLEAR_TOKENS = {"UNCLEAR", "ABSTAIN", "UNREADABLE", "N/A", "NA", "NONE", "NULL", "?", ""}


def compute_gstin_check_digit(first14: str) -> str:
    if len(first14) != 14:
        raise ValueError(f"Expected 14 characters, got {len(first14)}")
    factor = 2
    total = 0
    for ch in first14:
        code_point = GSTIN_CHARS.index(ch)
        addend = factor * code_point
        factor = 1 if factor == 2 else 2
        addend = (addend // 36) + (addend % 36)
        total += addend
    remainder = total % 36
    return GSTIN_CHARS[(36 - remainder) % 36]


def is_unclear(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str) and (value.strip().upper() in UNCLEAR_TOKENS or "<illegible" in value.lower()):
        return True
    return False


def _to_float(value: Any) -> float | None:
    if is_unclear(value) or isinstance(value, bool):
        return None
    cleaned = str(value).replace(",", "").replace("INR", "").replace("₹", "").replace("$", "").strip()
    try:
        number = float(cleaned)
        return number if math.isfinite(number) else None
    except ValueError:
        return None


def is_valid_gstin(value: Any) -> tuple[bool, str]:
    if is_unclear(value):
        return False, "GSTIN is missing or marked UNCLEAR."
    s = str(value).strip().upper().replace(" ", "")
    if not GSTIN_RE.match(s):
        return False, f"GSTIN '{s}' failed 15-character structure regex."
    if s[:2] not in VALID_STATE_CODES:
        return False, f"State code '{s[:2]}' is not a valid Indian GST state code."
    expected_digit = compute_gstin_check_digit(s[:14])
    if s[14] != expected_digit:
        return False, f"Mod-36 check digit mismatch: expected '{expected_digit}', got '{s[14]}'."
    return True, f"Valid GSTIN (state={s[:2]}, Mod-36 check={expected_digit})."


def _is_valid_date(value: Any) -> bool:
    if is_unclear(value):
        return False
    s = str(value).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y"):
        try:
            dt = datetime.strptime(s, fmt)
            return 2000 <= dt.year <= 2035
        except ValueError:
            continue
    return False


def resolve_profile(inv: ExtractedInvoice, requested: Profile) -> ResolvedProfile:
    if requested in ("indian_gst", "generic_receipt"):
        return requested
    gst_signals = (
        not is_unclear(inv.vendor_gstin)
        or not is_unclear(inv.buyer_gstin)
        or (_to_float(inv.cgst) or 0.0) > 0
        or (_to_float(inv.sgst) or 0.0) > 0
        or (_to_float(inv.igst) or 0.0) > 0
    )
    return "indian_gst" if gst_signals else "generic_receipt"


def check_invariants(
    inv: ExtractedInvoice, profile: ResolvedProfile = "indian_gst"
) -> list[InvariantResult]:
    results: list[InvariantResult] = []
    if profile == "generic_receipt":
        return _check_generic_receipt(inv)

    # 1. Mandatory fields + valid date
    missing: list[str] = []
    if is_unclear(inv.invoice_no):
        missing.append("invoice_no")
    if not _is_valid_date(inv.invoice_date):
        missing.append("invoice_date")
    results.append(
        InvariantResult(
            name="mandatory_and_date",
            passed=len(missing) == 0,
            expected="non-empty invoice_no & valid date (2000-2035)",
            actual=f"no={inv.invoice_no}, date={inv.invoice_date}",
            failing_fields=missing,
            message="Mandatory metadata present and valid."
            if not missing
            else f"Missing or invalid metadata: {', '.join(missing)}.",
        )
    )

    # 2. Vendor & Buyer GSTIN (Mod-36)
    v_ok, v_msg = is_valid_gstin(inv.vendor_gstin)
    results.append(
        InvariantResult(
            name="vendor_gstin_mod36",
            passed=v_ok,
            expected="Valid 15-char GSTIN (Mod-36)",
            actual=str(inv.vendor_gstin),
            failing_fields=[] if v_ok else ["vendor_gstin"],
            message=v_msg,
        )
    )
    b_ok, b_msg = is_valid_gstin(inv.buyer_gstin)
    results.append(
        InvariantResult(
            name="buyer_gstin_mod36",
            passed=b_ok,
            expected="Valid 15-char GSTIN (Mod-36)",
            actual=str(inv.buyer_gstin),
            failing_fields=[] if b_ok else ["buyer_gstin"],
            message=b_msg,
        )
    )

    if v_ok and b_ok and "".join(str(inv.vendor_gstin).upper().split()) == "".join(str(inv.buyer_gstin).upper().split()):
        results.append(InvariantResult(name="same_party_review", passed=False,
                       failing_fields=["vendor_gstin", "buyer_gstin"],
                       message="Same GSTIN for both parties. Confirm each printed role."))

    # 3. State-Code <-> Supply-Type cross-check (NEW)
    supply = str(inv.supply_type or "").upper().strip().replace("-STATE", "").replace("_STATE", "")
    if v_ok and b_ok and supply in ("INTRA", "INTER"):
        same_state = str(inv.vendor_gstin).strip()[:2] == str(inv.buyer_gstin).strip()[:2]
        expected_supply = "INTRA" if same_state else "INTER"
        sc_ok = supply == expected_supply
        results.append(
            InvariantResult(
                name="state_code_supply_type",
                passed=sc_ok,
                expected=expected_supply,
                actual=supply,
                failing_fields=[] if sc_ok else ["supply_type", "vendor_gstin", "buyer_gstin"],
                message=f"State codes match {supply}-STATE supply."
                if sc_ok
                else f"State codes imply {expected_supply}-STATE, but supply_type is {supply}.",
            )
        )

    # 4. Line item arithmetic + optional HSN sanity
    bad_rows: list[str] = []
    bad_hsn: list[str] = []
    row_sum = 0.0
    if not inv.line_items:
        bad_rows.append("line_items")
    for i, item in enumerate(inv.line_items):
        q = _to_float(item.qty)
        r = _to_float(item.rate)
        a = _to_float(item.amount)
        if q is None or r is None or a is None or abs(round(q * r, 2) - a) > 0.02:
            bad_rows.append(f"line_item_{i}_amount")
        else:
            row_sum = round(row_sum + a, 2)
        if item.hsn and str(item.hsn).strip() and not HSN_RE.match(str(item.hsn).strip()):
            bad_hsn.append(f"line_item_{i}_hsn")
    results.append(
        InvariantResult(
            name="line_item_arithmetic",
            passed=len(bad_rows) == 0,
            expected="qty × rate == amount (±₹0.02) for all rows",
            actual=f"{len(inv.line_items) - len(bad_rows)}/{len(inv.line_items)} rows pass",
            failing_fields=bad_rows,
            message="All line-item rows balance to the paisa."
            if not bad_rows
            else f"Row arithmetic mismatch in {', '.join(bad_rows)}.",
        )
    )
    if bad_hsn:
        results.append(
            InvariantResult(
                name="hsn_format",
                passed=True,
                severity="INFO",
                expected="4, 6, or 8-digit HSN code",
                actual=", ".join(bad_hsn),
                failing_fields=bad_hsn,
                message=f"Advisory: non-standard HSN format on {', '.join(bad_hsn)}.",
            )
        )

    # 5. Subtotal sum
    sub = _to_float(inv.subtotal)
    sub_ok = (sub is not None) and (len(bad_rows) == 0) and (abs(row_sum - sub) <= 0.02)
    sub_fail = [] if sub_ok else list(dict.fromkeys((bad_rows if bad_rows else []) + ["subtotal"]))
    results.append(
        InvariantResult(
            name="subtotal_sum",
            passed=sub_ok,
            expected=f"{row_sum:.2f}",
            actual="UNCLEAR" if sub is None else f"{sub:.2f}",
            failing_fields=sub_fail,
            message=f"Subtotal {sub:.2f} matches line-item sum."
            if sub_ok and sub is not None
            else f"Subtotal mismatch (sum={row_sum:.2f}, extracted={inv.subtotal}).",
        )
    )

    # 6. Tax split vs tax slab (discount-aware)
    disc = _to_float(inv.discount) or 0.0
    rate = _to_float(inv.tax_rate_pct)
    cgst = _to_float(inv.cgst)
    sgst = _to_float(inv.sgst)
    igst = _to_float(inv.igst)
    tax_fail: list[str] = []
    tax_ok = False
    tax_expected = ""
    tax_msg = ""
    if sub is None or rate is None or cgst is None or sgst is None or igst is None:
        tax_fail = ["subtotal", "cgst", "sgst", "igst"]
        tax_expected = "numeric tax fields"
        tax_msg = "One or more tax fields are missing or UNCLEAR."
    else:
        taxable = max(0.0, sub - disc)
        expected_tax = round(taxable * (rate / 100.0), 2)
        tax_sum = round(cgst + sgst + igst, 2)
        eff_supply = supply or ("INTRA" if (cgst > 0 or sgst > 0) else "INTER")
        if eff_supply == "INTRA":
            half = round(taxable * (rate / 200.0), 2)
            tax_expected = f"CGST={half:.2f}, SGST={half:.2f}, IGST=0.00"
            tax_ok = abs(cgst - half) <= 0.05 and abs(sgst - half) <= 0.05 and abs(igst) <= 0.02
            if not tax_ok:
                tax_fail = ["cgst", "sgst", "igst"]
                tax_msg = (
                    "Total tax matches slab, but INTRA/INTER split is wrong."
                    if abs(tax_sum - expected_tax) <= 0.05
                    else f"Tax amount mismatch ({tax_expected}; got CGST={cgst}, SGST={sgst}, IGST={igst})."
                )
        else:
            tax_expected = f"CGST=0.00, SGST=0.00, IGST={expected_tax:.2f}"
            tax_ok = abs(cgst) <= 0.02 and abs(sgst) <= 0.02 and abs(igst - expected_tax) <= 0.05
            if not tax_ok:
                tax_fail = ["igst", "cgst", "sgst"]
                tax_msg = (
                    "Total tax matches slab, but INTRA/INTER split is wrong."
                    if abs(tax_sum - expected_tax) <= 0.05
                    else f"Tax amount mismatch ({tax_expected}; got CGST={cgst}, SGST={sgst}, IGST={igst})."
                )
        if tax_ok:
            tax_msg = "Tax components match supply type and slab."
    results.append(
        InvariantResult(
            name="tax_slab_split",
            passed=tax_ok,
            expected=tax_expected,
            actual=f"CGST={inv.cgst}, SGST={inv.sgst}, IGST={inv.igst}",
            failing_fields=tax_fail,
            message=tax_msg,
        )
    )

    # 7. Grand total balance (supports discount, service_charge, round_off)
    gt = _to_float(inv.grand_total)
    roff = _to_float(inv.round_off) or 0.0
    svc = _to_float(inv.service_charge) or 0.0
    tol = 0.05
    if sub is None or cgst is None or sgst is None or igst is None or gt is None:
        gt_ok = False
        exp_gt_str = "numeric grand_total"
    else:
        exp_gt = round(sub - disc + svc + cgst + sgst + igst + roff, 2)
        gt_ok = abs(exp_gt - gt) <= tol
        exp_gt_str = f"{exp_gt:.2f}"
    results.append(
        InvariantResult(
            name="grand_total_balance",
            passed=gt_ok,
            expected=exp_gt_str,
            actual="UNCLEAR" if gt is None else f"{gt:.2f}",
            failing_fields=[] if gt_ok else ["grand_total"],
            message=f"Grand total {gt:.2f} equals net taxable + taxes."
            if gt_ok and gt is not None
            else f"Grand total mismatch (expected={exp_gt_str}, extracted={inv.grand_total}).",
        )
    )
    return results


def _check_generic_receipt(inv: ExtractedInvoice) -> list[InvariantResult]:
    results: list[InvariantResult] = []
    gt = _to_float(inv.grand_total)
    results.append(
        InvariantResult(
            name="receipt_total_present",
            passed=gt is not None and gt >= 0,
            expected="numeric non-negative grand_total",
            actual="UNCLEAR" if gt is None else f"{gt:.2f}",
            failing_fields=[] if (gt is not None and gt >= 0) else ["grand_total"],
            message=f"Receipt total {gt:.2f} parsed cleanly."
            if (gt is not None and gt >= 0)
            else "Receipt total missing or UNCLEAR.",
        )
    )
    sub = _to_float(inv.subtotal)
    if inv.line_items and sub is not None:
        item_sum = 0.0
        bad = False
        for item in inv.line_items:
            a = _to_float(item.amount)
            if a is None:
                bad = True
            else:
                item_sum = round(item_sum + a, 2)
        ok = (not bad) and abs(item_sum - sub) <= 0.10
        results.append(
            InvariantResult(
                name="receipt_line_sum",
                passed=ok,
                expected=f"{item_sum:.2f}",
                actual=f"{sub:.2f}",
                failing_fields=[] if ok else ["line_items", "subtotal"],
                message="Line items match receipt subtotal."
                if ok
                else f"Receipt line-item sum ({item_sum:.2f}) differs from subtotal ({sub:.2f}).",
            )
        )
    if sub is not None and gt is not None:
        tax = (_to_float(inv.cgst) or 0.0) + (_to_float(inv.sgst) or 0.0) + (_to_float(inv.igst) or 0.0)
        disc = _to_float(inv.discount) or 0.0
        svc = _to_float(inv.service_charge) or 0.0
        roff = _to_float(inv.round_off) or 0.0
        exp = round(sub + tax + svc - disc + roff, 2)
        ok = abs(exp - gt) <= 1.00
        results.append(
            InvariantResult(
                name="receipt_total_balance",
                passed=ok,
                expected=f"{exp:.2f}",
                actual=f"{gt:.2f}",
                failing_fields=[] if ok else ["grand_total"],
                message="Receipt total balances with subtotal, tax, and charges."
                if ok
                else f"Receipt balance mismatch (expected={exp:.2f}, extracted={gt:.2f}).",
            )
        )
    return results


def _apply_field_value(inv: ExtractedInvoice, field: str, value: Any) -> ExtractedInvoice:
    data = inv.model_dump()
    if field.startswith("line_item_") and field.endswith("_amount"):
        idx = int(field.split("_")[2])
        if 0 <= idx < len(data["line_items"]):
            parsed = _to_float(value)
            data["line_items"][idx]["amount"] = parsed if parsed is not None else value
        return ExtractedInvoice.model_validate(data)
    if field in ("subtotal", "discount", "service_charge", "cgst", "sgst", "igst", "round_off", "grand_total", "tax_rate_pct"):
        parsed = _to_float(value)
        data[field] = parsed if parsed is not None else value
    elif field in data:
        data[field] = value
    return ExtractedInvoice.model_validate(data)


def _get_field_value(inv: ExtractedInvoice, field: str) -> Any:
    if field.startswith("line_item_") and field.endswith("_amount"):
        idx = int(field.split("_")[2])
        if 0 <= idx < len(inv.line_items):
            return inv.line_items[idx].amount
        return None
    return getattr(inv, field, None)


def _choose_repair_targets(inv: ExtractedInvoice, invariants: list[InvariantResult]) -> list[str]:
    targets: list[str] = []
    for res in invariants:
        if res.passed or res.severity != "HARD":
            continue
        if res.name == "grand_total_balance":
            targets.append("grand_total")
        elif res.name == "subtotal_sum":
            row_fails = [f for f in res.failing_fields if f.startswith("line_item_")]
            targets.extend(row_fails if row_fails else ["subtotal"])
        else:
            targets.extend(res.failing_fields)
    for fname in ("vendor_gstin", "buyer_gstin", "subtotal", "grand_total"):
        if is_unclear(_get_field_value(inv, fname)) and fname not in targets:
            targets.append(fname)
    return list(dict.fromkeys(targets))


def _hard_all_passed(invs: list[InvariantResult]) -> bool:
    return all(r.passed for r in invs if r.severity == "HARD")


def verify_image(
    image: Image.Image,
    client: PatramClient,
    doc_id: str,
    tier: Tier = "unseen",
    layout: str = "unseen",
    profile: Profile = "auto",
    prompt: str = PASS1_OCR3_ABSTAIN_PROMPT,
    prompt_key: str = "b1",
    enable_pass2: bool = True,
) -> VerificationRecord:
    """Keep the single-read baselines separate from the full evidence policy."""
    from .evidence import apply_evidence

    started = time.perf_counter()
    record = _read_image(image, client, doc_id, tier, layout, profile, prompt, prompt_key, enable_pass2)
    if enable_pass2:
        # Early passes may share model objects with their audit snapshot.
        record = record.model_copy(deep=True)
        if record.final_invoice is not None:
            record.final_invoice = record.final_invoice.model_copy(deep=True)
        record = apply_evidence(record, image, client)
        record.latency_ms = round((time.perf_counter() - started) * 1000, 2)
    return record


def _read_image(
    image: Image.Image,
    client: PatramClient,
    doc_id: str,
    tier: Tier = "unseen",
    layout: str = "unseen",
    profile: Profile = "auto",
    prompt: str = PASS1_OCR3_ABSTAIN_PROMPT,
    prompt_key: str = "b1",
    enable_pass2: bool = True,
) -> VerificationRecord:
    """Manifest-free verification pipeline that works on ANY unseen image/receipt/invoice."""
    t0 = time.perf_counter()
    pass1_inv, parse_status = client.extract_full_page(
        image, prompt=prompt, doc_id=doc_id, prompt_key=prompt_key
    )
    if pass1_inv is None:
        elapsed = (time.perf_counter() - t0) * 1000.0
        return VerificationRecord(
            doc_id=doc_id,
            tier=tier,
            layout=layout,
            backend=client.backend_name,
            benchmark_authentic=client.benchmark_authentic,
            data_label=client.data_label,
            profile=profile,
            resolved_profile="indian_gst" if profile == "indian_gst" else "generic_receipt",
            verdict="QUARANTINED",
            pass1_parse_status=parse_status,
            pass1_invoice=None,
            final_invoice=None,
            pass1_invariants=[],
            final_invariants=[],
            repair_steps=[],
            regions_queried=[],
            quarantined_fields=["full_page"],
            latency_ms=round(elapsed, 2),
        )

    resolved = resolve_profile(pass1_inv, profile)
    pass1_invs = check_invariants(pass1_inv, profile=resolved)
    if _hard_all_passed(pass1_invs):
        elapsed = (time.perf_counter() - t0) * 1000.0
        return VerificationRecord(
            doc_id=doc_id,
            tier=tier,
            layout=layout,
            backend=client.backend_name,
            benchmark_authentic=client.benchmark_authentic,
            data_label=client.data_label,
            profile=profile,
            resolved_profile=resolved,
            verdict="VERIFIED",
            pass1_parse_status=parse_status,
            pass1_invoice=pass1_inv,
            final_invoice=pass1_inv,
            pass1_invariants=pass1_invs,
            final_invariants=pass1_invs,
            latency_ms=round(elapsed, 2),
        )

    if not enable_pass2:
        quarantined = list(
            dict.fromkeys(f for r in pass1_invs if not r.passed and r.severity == "HARD" for f in r.failing_fields)
        )
        elapsed = (time.perf_counter() - t0) * 1000.0
        return VerificationRecord(
            doc_id=doc_id,
            tier=tier,
            layout=layout,
            backend=client.backend_name,
            benchmark_authentic=client.benchmark_authentic,
            data_label=client.data_label,
            profile=profile,
            resolved_profile=resolved,
            verdict="QUARANTINED",
            pass1_parse_status=parse_status,
            pass1_invoice=pass1_inv,
            final_invoice=pass1_inv,
            pass1_invariants=pass1_invs,
            final_invariants=pass1_invs,
            quarantined_fields=quarantined,
            latency_ms=round(elapsed, 2),
        )

    # Pass 2: Manifest-free adaptive regional cropping + Patram OCR 3.0 targeted JSON re-read
    targets = _choose_repair_targets(pass1_inv, pass1_invs)
    region_groups = map_fields_to_regions(targets)
    current_inv = pass1_inv.model_copy(deep=True)
    repair_steps: list[RepairStep] = []
    regions_queried: list[str] = []
    agreed_bad = False

    for region_name, fields in region_groups.items():
        crop, bbox = crop_layout_region(image, region_name)
        regions_queried.append(region_name)
        updates, reg_status = client.extract_region_fields(
            crop, region=region_name, target_fields=fields, doc_id=doc_id
        )
        for field in fields:
            old_val = _get_field_value(pass1_inv, field)
            new_val = updates.get(field, "UNCLEAR") if reg_status == "OK" else "UNCLEAR"
            if is_unclear(new_val):
                repair_steps.append(
                    RepairStep(
                        field=field,
                        region=region_name,
                        pass1_value=old_val,
                        pass2_value="UNCLEAR",
                        crop_bbox=bbox,
                        accepted=False,
                        reason=f"Model abstained on zoomed '{region_name}' region — quarantined safely.",
                    )
                )
                continue
            # Check if Pass 1 and zoomed Pass 2 agree on the exact same failing value (possible bad source doc!)
            old_f, new_f = _to_float(old_val), _to_float(new_val)
            same_value = (
                (old_f is not None and new_f is not None and abs(old_f - new_f) <= 0.01)
                or (str(old_val).strip().upper() == str(new_val).strip().upper())
            )
            if same_value:
                agreed_bad = True
            candidate = _apply_field_value(current_inv, field, new_val)
            repair_steps.append(
                RepairStep(
                    field=field,
                    region=region_name,
                    pass1_value=old_val,
                    pass2_value=_get_field_value(candidate, field),
                    crop_bbox=bbox,
                    accepted=True,
                    reason=f"Updated from manifest-free '{region_name}' high-res crop.",
                )
            )
            current_inv = candidate

    final_invs = check_invariants(current_inv, profile=resolved)
    exposure = 0.0
    p1_gt = _to_float(pass1_inv.grand_total)
    fin_gt = _to_float(current_inv.grand_total)
    if _hard_all_passed(final_invs):
        verdict = "AUTO-REPAIRED"
        quarantined = []
        possible_src = False
        if p1_gt is not None and fin_gt is not None:
            exposure = round(abs(p1_gt - fin_gt), 2)
    else:
        verdict = "QUARANTINED"
        quarantined = list(
            dict.fromkeys(f for r in final_invs if not r.passed and r.severity == "HARD" for f in r.failing_fields)
        )
        possible_src = agreed_bad
        if p1_gt is not None:
            # Estimate delta against expected subtotal+tax if available
            gt_inv = next((r for r in final_invs if r.name == "grand_total_balance"), None)
            exp_gt = _to_float(gt_inv.expected) if gt_inv else None
            exposure = round(abs(p1_gt - exp_gt), 2) if exp_gt is not None else round(p1_gt, 2)
        for step in repair_steps:
            if step.field in quarantined:
                step.accepted = False
                if "abstained" not in step.reason:
                    step.reason = (
                        "Pass-1 and zoomed Pass-2 agree on inconsistent value — Possible Source Invoice Error."
                        if possible_src
                        else "Zoomed re-read did not satisfy deterministic invariants — quarantined."
                    )

    elapsed = (time.perf_counter() - t0) * 1000.0
    return VerificationRecord(
        doc_id=doc_id,
        tier=tier,
        layout=layout,
        backend=client.backend_name,
        benchmark_authentic=client.benchmark_authentic,
        data_label=client.data_label,
        profile=profile,
        resolved_profile=resolved,
        verdict=verdict,
        possible_source_error=possible_src,
        exposure_blocked_inr=exposure,
        pass1_parse_status=parse_status,
        pass1_invoice=pass1_inv,
        final_invoice=current_inv,
        pass1_invariants=pass1_invs,
        final_invariants=final_invs,
        repair_steps=repair_steps,
        regions_queried=regions_queried,
        quarantined_fields=quarantined,
        latency_ms=round(elapsed, 2),
    )


def verify_document(
    entry: DocumentManifestEntry,
    image: Image.Image,
    client: PatramClient,
    backend_name: str | None = None,
    benchmark_authentic: bool | None = None,
    data_label: str | None = None,
    prompt_key: str = "b1",
    enable_pass2: bool = True,
) -> VerificationRecord:
    """Thin wrapper over manifest-free verify_image for benchmark dataset iteration."""
    return verify_image(
        image=image,
        client=client,
        doc_id=entry.doc_id,
        tier=entry.tier,
        layout=entry.layout,
        profile="indian_gst",
        prompt=PASS1_OCR3_ABSTAIN_PROMPT,
        prompt_key=prompt_key,
        enable_pass2=enable_pass2,
    )


def apply_human_resolution(
    record: VerificationRecord, updates: dict[str, Any], notes: str | None = None
) -> VerificationRecord:
    base = record.final_invoice or ExtractedInvoice()
    updated = base.model_copy(deep=True)
    for field, val in updates.items():
        updated = _apply_field_value(updated, field, val)
    new_invs = check_invariants(updated, profile=record.resolved_profile)
    for check in record.final_invariants:
        if check.name in {"party_role_conflict", "receipt_total_evidence", "missing_cross_check",
                          "duplicate_party", "insufficient_total_evidence"} and not check.passed:
            if any(f not in updates for f in check.failing_fields):
                new_invs.append(check)
    all_ok = _hard_all_passed(new_invs)
    quarantined = (
        []
        if all_ok
        else list(dict.fromkeys(f for r in new_invs if not r.passed and r.severity == "HARD" for f in r.failing_fields))
    )
    return record.model_copy(
        update={
            "final_invoice": updated,
            "final_invariants": new_invs,
            "verdict": "HUMAN-VERIFIED" if all_ok else "QUARANTINED",
            "quarantined_fields": quarantined,
            "human_notes": notes,
            "total_supported": False,
            "field_decisions": {},
        }
    )
