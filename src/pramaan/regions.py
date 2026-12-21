"""Manifest-free adaptive regional cropping for Patram 1.5 (zero external OCR, zero oracle leakage)."""

from __future__ import annotations

from typing import Literal

from PIL import Image, ImageOps

RegionName = Literal["header", "table", "totals", "totals_tight"]

# Normalized layout bands (x1, y1, x2, y2) and upscale factor for SigLIP2 high-res zooming.
REGION_SPECS: dict[RegionName, tuple[tuple[float, float, float, float], float]] = {
    "header": ((0.00, 0.00, 1.00, 0.42), 2.0),
    "table": ((0.00, 0.24, 1.00, 0.78), 2.0),
    "totals": ((0.00, 0.48, 1.00, 1.00), 2.2),
    "totals_tight": ((0.40, 0.50, 1.00, 0.96), 2.5),
}

HEADER_FIELDS = {"vendor_gstin", "buyer_gstin", "invoice_no", "invoice_date", "vendor_name", "supply_type"}
TOTAL_FIELDS = {"subtotal", "discount", "service_charge", "cgst", "sgst", "igst", "round_off", "grand_total", "tax_rate_pct"}


def crop_layout_region(image: Image.Image, region: RegionName) -> tuple[Image.Image, list[int]]:
    """Return an upscaled, lightly contrast-enhanced regional crop and pixel bbox [x1, y1, x2, y2]."""
    (fx1, fy1, fx2, fy2), scale = REGION_SPECS[region]
    w, h = image.size
    x1 = max(0, int(round(w * fx1)))
    y1 = max(0, int(round(h * fy1)))
    x2 = min(w, int(round(w * fx2)))
    y2 = min(h, int(round(h * fy2)))
    crop = image.crop((x1, y1, x2, y2)).convert("RGB")
    crop = ImageOps.autocontrast(crop, cutoff=1)
    # Cap upscaled side at 2200px so memory stays bounded on free T4 GPUs
    max_side = max(crop.width, crop.height)
    eff_scale = min(scale, 2200.0 / max_side) if max_side > 0 else 1.0
    if eff_scale > 1.0:
        crop = crop.resize(
            (max(1, int(round(crop.width * eff_scale))), max(1, int(round(crop.height * eff_scale)))),
            resample=Image.Resampling.BICUBIC,
        )
    return crop, [x1, y1, x2, y2]


def map_fields_to_regions(failing_fields: list[str]) -> dict[RegionName, list[str]]:
    """Group failing fields into the minimal set of manifest-free regional zoom bands."""
    grouped: dict[RegionName, list[str]] = {}
    for field in failing_fields:
        if field in HEADER_FIELDS:
            grouped.setdefault("header", []).append(field)
        elif field == "line_items" or field.startswith("line_item_"):
            grouped.setdefault("table", []).append(field)
        elif field in TOTAL_FIELDS:
            grouped.setdefault("totals_tight", []).append(field)
        else:
            grouped.setdefault("totals", []).append(field)
    return grouped
