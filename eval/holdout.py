"""Buyer-first validation. No caller passes ground truth to the model."""
import hashlib
import json
import random
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

from PIL import Image
from pramaan.patram_client import PASS1_NAIVE_PROMPT, PASS1_OCR3_ABSTAIN_PROMPT, TransformersPatramClient
from pramaan.synth import generate_dataset
from pramaan.verifier import verify_image
from eval.run_eval import compute_ablation_suite, _field_matches

SEED = 902317
FIELDS = ("invoice_no", "invoice_date", "vendor_gstin", "buyer_gstin", "subtotal", "grand_total")


def write(path, value):
    path = Path(path)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf8")
    tmp.replace(path)


def scored(entries, records):
    assert len(entries) == len(records)
    rows = {}
    for key in FIELDS:
        accepted, wrong = [], []
        for e, r in zip(entries, records):
            assert e.doc_id == r.doc_id
            if r.field_decisions.get(key) != "ACCEPT":
                continue
            accepted.append(e.doc_id)
            actual = getattr(r.final_invoice, key)
            if not _field_matches(getattr(e.ground_truth, key), actual):
                wrong.append(e.doc_id)
        rows[key] = dict(n=len(entries), accepted=len(accepted), errors=wrong,
                         accepted_accuracy=(1-len(wrong)/len(accepted)) if accepted else None)
    return rows


class Meter:
    """Record the two reads once. Replay page calls without sharing mutable objects."""
    backend_name = "transformers"
    benchmark_authentic = True
    data_label = "PATRAM_1_5_HOLDOUT"

    def __init__(self, client):
        self.client = client
        self.pages = {}
        self.cache = dict(model_id="bharatgenai/Patram1.5-7B", b0={}, b1={}, pass2_regions={})

    def extract_full_page(self, image, prompt, doc_id, prompt_key):
        key = (doc_id, prompt_key, prompt)
        if key not in self.pages:
            value, status = self.client.extract_full_page(image, prompt, doc_id, prompt_key)
            self.pages[key] = (value, status)
            self.cache[prompt_key][doc_id] = value.model_dump() if value else None
        value, status = self.pages[key]
        return (value.model_copy(deep=True) if value else None), status

    def extract_region_fields(self, crop, region, target_fields, doc_id):
        result, status = self.client.extract_region_fields(crop, region, target_fields, doc_id)
        if status == "OK":
            self.cache["pass2_regions"].setdefault(doc_id, {})[region] = result
        return result, status


def synthetic(client, out):
    data = out/"synthetic"
    entries = generate_dataset(data, per_tier=4, seed=SEED, layouts=("buyer_first",))
    wrapped = Meter(client)
    b0, b1, full = [], [], []
    for n, e in enumerate(entries, 1):
        with Image.open(data/e.image_path) as img:
            args = (img.convert("RGB"), wrapped, e.doc_id, e.tier, e.layout, "indian_gst")
            b0.append(verify_image(*args, PASS1_NAIVE_PROMPT, "b0", False))
            b1.append(verify_image(*args, PASS1_OCR3_ABSTAIN_PROMPT, "b1", False))
            full.append(verify_image(*args))
        write(out/"patram15_real_cache.json", wrapped.cache)
        write(out/"records.json", [x.model_dump() for x in full])
        print("Invoice", n, "/", len(entries), full[-1].verdict, flush=True)
    result = compute_ablation_suite(entries, b0, b1, b1, full)
    result["field_answers"] = scored(entries, full)
    write(out/"metrics.json", result)
    print(result["ablations"], result["field_answers"])


def amount(value):
    # CORD uses mixed thousands separators. Reject ambiguous non-numeric text.
    raw = re.sub(r"^(?:Rp\.?|IDR)\s*", "", str(value).strip(), flags=re.I).replace(" ", "")
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", raw):
        raw = raw.replace(".", "").replace(",", "")
    elif re.fullmatch(r"\d{1,3}(?:,\d{3})+\.\d{1,2}", raw):
        raw = raw.replace(",", "")
    elif re.fullmatch(r"\d{1,3}(?:\.\d{3})+,\d{1,2}", raw):
        raw = raw.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d+(?:[.,]\d{1,2})?", raw):
        raw = raw.replace(",", ".")
    else:
        return None
    try:
        return Decimal(raw)
    except InvalidOperation:
        return None


def receipts(client, out):
    from datasets import load_dataset
    ds = load_dataset("naver-clova-ix/cord-v2", split="test")
    ids = list(range(len(ds)))
    random.Random(42).shuffle(ids)
    # Skip all 20 previously used eligible documents, even when labels were blank.
    eligible = 0
    rows = []
    for idx in ids:
        row = ds[idx]
        label = json.loads(row["ground_truth"])["gt_parse"].get("total", {})
        if not isinstance(label, dict) or not label.get("total_price"):
            continue
        eligible += 1
        if eligible <= 20:
            continue
        image = row["image"].convert("RGB")
        key = f"receipt-{idx}"
        check = verify_image(image, client, key, "clean", "receipt", "generic_receipt")
        pred = check.final_invoice.grand_total if check.final_invoice else None
        gt = amount(label["total_price"])
        accepted = check.verdict in ("VERIFIED", "AUTO-REPAIRED")
        rows.append(dict(index=idx, expected=str(gt), prediction=pred, accepted=accepted,
                         correct=gt is not None and amount(pred) == gt,
                         checks=[x.name for x in check.final_invariants if not x.passed]))
        write(out/"receipts.json", rows)
        print("Receipt", len(rows), "/ 20", check.verdict, flush=True)
        if len(rows) == 20:
            break
    assert len(rows) == 20
    print("Receipts accepted", sum(x["accepted"] for x in rows),
          "correct among accepted", sum(x["accepted"] and x["correct"] for x in rows))


if __name__ == "__main__":
    root = Path("validation")
    root.mkdir(exist_ok=True)
    client = TransformersPatramClient(load_in_4bit=False)
    synthetic(client, root)
    # Invoice layout transfer only.
