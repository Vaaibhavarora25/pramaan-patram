"""Evidence checks that never read the dataset, image coordinates or labels."""
from __future__ import annotations

import math
import re
from difflib import SequenceMatcher

from .models import InvariantResult, RepairStep
from .regions import crop_layout_region
from .verifier import _to_float, check_invariants, is_valid_gstin

ROLES = ("vendor_gstin", "buyer_gstin")
MONEY_CHECKS = {"line_item_arithmetic", "subtotal_sum", "tax_slab_split", "grand_total_balance"}


def _id(x):
    return "".join(str(x or "").upper().split())


def _problem(name, fields, reason):
    return InvariantResult(name=name, passed=False, failing_fields=list(fields), message=reason)


def check_parties(record, second):
    """A valid check digit cannot prove who owns an ID. Never guess a swap."""
    inv = record.final_invoice
    extra = []
    for role, other in (ROLES, ROLES[::-1]):
        value = _id(getattr(inv, role))
        initial = _id(getattr(record.pass1_invoice, role))
        alternate = _id(getattr(second, role, None))
        if not is_valid_gstin(alternate)[0]:
            continue
        if value == alternate:
            continue
        # Allow an alternate *observed* full-page reading to rescue a failed crop.
        # Require a close first read, an invalid original and no valid conflicting role.
        duplicate = value == _id(getattr(inv, other))
        if (not is_valid_gstin(initial)[0] and
                (duplicate or not is_valid_gstin(value)[0]) and
                alternate != _id(getattr(inv, other)) and
                SequenceMatcher(None, initial, alternate).ratio() >= 0.85):
            record.repair_steps.append(RepairStep(
                field=role, region="full_page", pass1_value=value, pass2_value=alternate,
                accepted=True, reason="Alternate full-page read confirms a distinct, checksum-valid party ID."
            ))
            setattr(inv, role, alternate)
        else:
            extra.append(_problem("party_role_conflict", [role],
                                  f"Two page reads disagree about {role}. Check the printed label."))
    if is_valid_gstin(inv.vendor_gstin)[0] and _id(inv.vendor_gstin) == _id(inv.buyer_gstin):
        extra.append(_problem("duplicate_party", ROLES,
                              "Both roles have the same GSTIN. Confirm the buyer and seller separately."))
    return check_invariants(inv, "indian_gst") + extra


def supported_total(inv, alternate, checks):
    """Separate question: can we report the amount? This never authorizes payment."""
    if inv is None or alternate is None or not inv.line_items:
        return False
    if not MONEY_CHECKS.issubset({c.name for c in checks if c.passed}):
        return False
    # When totals differ, require the same subtotal and all tax components,
    # and reject a second, internally consistent competing amount.
    if _to_float(inv.grand_total) != _to_float(alternate.grand_total):
        other_checks = check_invariants(alternate, "indian_gst")
        if any(c.passed and c.name == "grand_total_balance" for c in other_checks):
            return False
        for key in ("cgst", "sgst", "igst", "discount", "round_off", "service_charge"):
            left, right = getattr(inv, key), getattr(alternate, key)
            if (0 if left is None else _to_float(left)) != (0 if right is None else _to_float(right)):
                return False
    x, y = (_to_float(page.subtotal) for page in (inv, alternate))
    if x is None or y is None or not math.isfinite(x) or x <= 0 or x != y:
        return False
    amount = _to_float(inv.grand_total)
    return amount is not None and math.isfinite(amount) and amount > 0


def plausible_number(value):
    # Masked identifiers and zero-filled placeholders can agree across both prompts.
    text = str(value or "").strip().upper()
    return (bool(re.search(r"[1-9]", text))
            and not re.search(r"X{3,}|[*#?]{2,}|\u2022{2,}", text))


def answer_fields(inv, alternate, checks, total_ok):
    """Return individual evidence decisions, never a substitute for document approval."""
    from .verifier import _is_valid_date, is_unclear
    passed = {c.name for c in checks if c.passed}
    blocked = {f for c in checks if not c.passed for f in c.failing_fields}
    results = {}
    for key in ("invoice_no", "invoice_date", *ROLES, "subtotal", "grand_total"):
        value = getattr(inv, key)
        if is_unclear(value) or "<illegible" in str(value).lower():
            results[key] = "ABSTAIN"
            continue
        match = alternate is not None and _id(value) == _id(getattr(alternate, key))
        if key == "grand_total":
            ok = total_ok
        elif key == "subtotal":
            ok = (total_ok and "subtotal_sum" in passed)
        elif key == "invoice_date":
            ok = match and _is_valid_date(value) and results.get("invoice_no") == "ACCEPT"
        elif key in ROLES:
            ok = (match and str(value) == _id(value) and not blocked.intersection(ROLES)
                  and all(is_valid_gstin(getattr(inv, f))[0] for f in ROLES)
                  and _id(inv.vendor_gstin) != _id(inv.buyer_gstin))
        else:
            ok = match and plausible_number(value)
        results[key] = "ACCEPT" if ok else "REVIEW"
    return results


def apply_evidence(record, image, client):
    from .patram_client import PASS1_NAIVE_PROMPT
    inv = record.final_invoice
    if inv is None:
        return record
    if record.resolved_profile == "indian_gst":
        second, status = client.extract_full_page(
            image, prompt=PASS1_NAIVE_PROMPT, doc_id=record.doc_id, prompt_key="b0")
        if status != "OK":
            second = None
        checks = check_parties(record, second)
        if second is None or not any(is_valid_gstin(getattr(second, key))[0] for key in ROLES):
            checks.append(_problem("missing_cross_check", ROLES, "Second page read unavailable."))
        record.total_supported = supported_total(inv, second, checks)
        record.field_decisions = answer_fields(inv, second, checks, record.total_supported)
        header = [] if plausible_number(inv.invoice_no) else ["invoice_no", "invoice_date"]
        if header:
            checks.append(_problem("header_evidence", header,
                                   "Confirm the invoice number and date from a clearer copy."))
        if not record.total_supported and all(c.passed for c in checks if c.severity == "HARD"):
            checks.append(_problem("insufficient_total_evidence", ["grand_total"],
                                   "Other page read does not support the total or its components."))
    else:
        if record.verdict == "QUARANTINED":
            record.field_decisions = {"grand_total": "REVIEW"}
            return record
        # A complete but fabricated example can balance perfectly. Read the bottom
        # of the receipt without a worked example or access to the first answer.
        crop, _ = crop_layout_region(image, "totals")
        fields, status = client.extract_region_fields(
            crop, region="totals", target_fields=["grand_total"], doc_id=record.doc_id)
        record.regions_queried.append("totals")
        amount = _to_float(fields.get("grand_total"))
        checks = list(record.final_invariants)
        if (status != "OK" or amount is None or not math.isfinite(amount)
                or amount != _to_float(inv.grand_total)):
            checks.append(_problem("receipt_total_evidence", ["grand_total"],
                                   "The bottom of the receipt did not confirm the page total."))
        else:
            record.total_supported = True
            checks.append(InvariantResult(name="receipt_total_evidence", passed=True,
                         actual=str(amount), message="Crop and page totals agree."))
    if record.resolved_profile == "generic_receipt":
        record.field_decisions = {"grand_total": "ACCEPT" if record.total_supported else "REVIEW"}
    record.final_invariants = checks
    failed = [c for c in checks if c.severity == "HARD" and not c.passed]
    record.quarantined_fields = list(dict.fromkeys(f for c in failed for f in c.failing_fields))
    if failed:
        record.verdict = "QUARANTINED"
        for step in record.repair_steps:
            if step.field in record.quarantined_fields:
                step.accepted = False
    elif any(step.accepted for step in record.repair_steps):
        record.verdict = "AUTO-REPAIRED"
        record.possible_source_error = False
    else:
        record.verdict = "VERIFIED"
    return record
