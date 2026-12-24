"""Pydantic schemas for Pramaan document verification (Grand-Prize v2)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Tier = Literal[
    "clean",
    "skewed",
    "blurred_low_dpi",
    "smudged_total",
    "dense_table",
    "corrupted_source",
    "unseen",
]
Layout = Literal["classic_tally", "modern_two_col", "compact_pos", "buyer_first"]
Profile = Literal["auto", "indian_gst", "generic_receipt"]
ResolvedProfile = Literal["indian_gst", "generic_receipt"]
Verdict = Literal["VERIFIED", "AUTO-REPAIRED", "QUARANTINED", "HUMAN-VERIFIED"]


class LineItem(BaseModel):
    description: str = ""
    hsn: str = ""
    qty: float | str = 1.0
    rate: float | str = 0.0
    amount: float | str = 0.0


class ExtractedInvoice(BaseModel):
    invoice_no: str | None = None
    invoice_date: str | None = None
    vendor_name: str | None = None
    vendor_gstin: str | None = None
    buyer_gstin: str | None = None
    supply_type: Literal["INTRA", "INTER"] | str | None = None
    tax_rate_pct: float | str | None = None
    line_items: list[LineItem] = Field(default_factory=list)
    subtotal: float | str | None = None
    discount: float | str | None = 0.0
    service_charge: float | str | None = 0.0
    cgst: float | str | None = 0.0
    sgst: float | str | None = 0.0
    igst: float | str | None = 0.0
    round_off: float | str | None = 0.0
    grand_total: float | str | None = None


class InvariantResult(BaseModel):
    name: str
    passed: bool
    severity: Literal["HARD", "INFO"] = "HARD"
    expected: str = ""
    actual: str = ""
    failing_fields: list[str] = Field(default_factory=list)
    message: str


class RepairStep(BaseModel):
    field: str
    region: str = "totals"
    pass1_value: Any = None
    pass2_value: Any = None
    crop_bbox: list[int] | None = None
    accepted: bool = False
    reason: str = ""


class DocumentManifestEntry(BaseModel):
    doc_id: str
    tier: Tier
    layout: Layout = "classic_tally"
    image_path: str
    width: int
    height: int
    occluded_field: str | None = None
    source_corrupted: bool = False
    ground_truth: ExtractedInvoice
    field_bboxes: dict[str, list[int]] = Field(default_factory=dict)
    synthetic_only: bool = True


class VerificationRecord(BaseModel):
    doc_id: str
    tier: Tier
    layout: str = "unseen"
    backend: str
    benchmark_authentic: bool = False
    data_label: str = "CI_FIXTURE_NOT_FOR_BENCHMARK"
    profile: Profile = "auto"
    resolved_profile: ResolvedProfile = "indian_gst"
    verdict: Verdict
    possible_source_error: bool = False
    exposure_blocked_inr: float = 0.0
    total_supported: bool = False
    field_decisions: dict[str, str] = Field(default_factory=dict)
    pass1_parse_status: str = "OK"
    pass1_invoice: ExtractedInvoice | None = None
    final_invoice: ExtractedInvoice | None = None
    pass1_invariants: list[InvariantResult] = Field(default_factory=list)
    final_invariants: list[InvariantResult] = Field(default_factory=list)
    repair_steps: list[RepairStep] = Field(default_factory=list)
    regions_queried: list[str] = Field(default_factory=list)
    quarantined_fields: list[str] = Field(default_factory=list)
    latency_ms: float = 0.0
    human_notes: str | None = None
