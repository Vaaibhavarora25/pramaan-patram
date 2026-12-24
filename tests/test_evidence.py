"""Behavioral checks independent of the development labels."""
from pathlib import Path
import random

import pytest
from PIL import Image
from fastapi.testclient import TestClient

from pramaan.app import app
from pramaan.models import ExtractedInvoice
from pramaan.patram_client import PASS1_NAIVE_PROMPT, PASS1_OCR3_ABSTAIN_PROMPT
from pramaan.synth import generate_invoice_data
from pramaan.verifier import verify_image, apply_human_resolution, _to_float
from eval.holdout import amount


class Reader:
    backend_name = "test"
    benchmark_authentic = False
    data_label = "TEST"

    def __init__(self, page, alternate=None, crop=None):
        self.page = page
        self.alternate = alternate
        self.crop = crop or {}

    def extract_full_page(self, image, prompt, doc_id, prompt_key):
        result = self.page if prompt_key=="b1" else self.alternate
        return result, "OK" if result else "CACHE_MISS"

    def extract_region_fields(self, crop, region, target_fields, doc_id):
        return self.crop, "OK"


def run(reader, profile="indian_gst"):
    return verify_image(Image.new("RGB", (240, 320)), reader, "never-in-cache", profile=profile)


@pytest.mark.parametrize("seed", [793, 382, 1025, 22])
def test_ownership_is_not_a_checksum(seed):
    page = generate_invoice_data(random.Random(seed), idx=71, tier="clean")
    assert run(Reader(page, page)).verdict == "VERIFIED"
    swapped = page.model_copy(update=dict(vendor_gstin=page.buyer_gstin, buyer_gstin=page.vendor_gstin))
    record = run(Reader(swapped, page))
    assert record.verdict == "QUARANTINED"
    assert record.field_decisions["vendor_gstin"] == "REVIEW"
    assert record.field_decisions["grand_total"] == "ACCEPT"
    assert apply_human_resolution(record, {}).verdict == "QUARANTINED"
    same = page.model_copy(update=dict(buyer_gstin=page.vendor_gstin))
    assert run(Reader(same, same)).verdict == "QUARANTINED"
    assert run(Reader(page)).verdict == "QUARANTINED"


def test_crop_cannot_copy_the_vendor_into_buyer():
    page = generate_invoice_data(random.Random(12), idx=32, tier="clean")
    incomplete = page.model_copy(update=dict(buyer_gstin="UNCLEAR"))
    r = run(Reader(incomplete, incomplete, {"buyer_gstin":page.vendor_gstin}))
    assert r.verdict == "QUARANTINED"
    assert r.field_decisions["vendor_gstin"] != "ACCEPT"
    assert r.pass1_invoice.buyer_gstin == "UNCLEAR"


@pytest.mark.parametrize("crop,expected", [(None, False),(888,False),("UNCLEAR",False),(118,True)])
def test_receipt_requires_second_observation_not_a_blacklist(crop, expected):
    page = ExtractedInvoice(grand_total=118, subtotal=118)
    r = run(Reader(page, crop={"grand_total":crop}), "generic_receipt")
    assert r.total_supported is expected
    assert (r.verdict == "VERIFIED") is expected
    assert "118" not in PASS1_NAIVE_PROMPT + PASS1_OCR3_ABSTAIN_PROMPT


def test_receipt_normalization():
    assert amount("240.000") == 240000
    assert amount("1,002.25") == amount("1.002,25")
    assert amount("UNCLEAR") is None
    assert _to_float("nan") is None


def test_real_replay(tmp_path):
    root = Path(__file__).resolve().parents[1]
    if not (root/"results/patram15_real_cache.json").exists():
        pytest.skip("private cache unavailable")
    tc = TestClient(app)
    checks = tc.get("/api/documents").json()["documents"]
    assert len(checks) == 48
    r = tc.get("/api/documents/INV-008/audit.json").json()
    assert r["verdict"] == "QUARANTINED"
    assert r["field_decisions"]["grand_total"] == "ACCEPT"
    assert any(i["name"] == "party_role_conflict" for i in r["final_invariants"])
    assert tc.get("/api/images/INV-008").status_code == 200
