"""Multi-layout synthetic bilingual Indian GST invoice generator (zero real PII, zero hint leakage)."""

from __future__ import annotations

import io
import json
import math
import random
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from pramaan.models import DocumentManifestEntry, ExtractedInvoice, Layout, LineItem, Tier
from pramaan.verifier import VALID_STATE_CODES, compute_gstin_check_digit

SYNTH_VENDORS = [
    ("BHARAT SYNTHETIC TRADERS PVT LTD", "07", "Sector 14, Rohini, New Delhi 110085"),
    ("YAMUNA DEMO ELECTRICALS LLP", "09", "Industrial Area Phase II, Noida 201301"),
    ("ARAVALI MOCK HARDWARE CO.", "08", "Sitapura Zone, Jaipur 302022"),
    ("DECCAN TEST LOGISTICS PVT LTD", "27", "MIDC Andheri East, Mumbai 400093"),
    ("KAVERI SAMPLE STATIONERS", "29", "Whitefield Main Rd, Bengaluru 560066"),
    ("SATLUJ FICTIONAL COMPONENTS", "03", "Focal Point, Ludhiana 141010"),
]

SYNTH_ITEMS = [
    ("Thermal Printer Roll 80mm", "4811"),
    ("USB-C Docking Hub 7-Port", "8471"),
    ("Barcode Scanner Handheld", "8471"),
    ("LED Panel Light 18W", "9405"),
    ("Cat6 Ethernet Cable 10m", "8544"),
    ("A4 Copier Paper Ream 75GSM", "4802"),
    ("Label Sticker Roll 50x25mm", "4821"),
    ("Surge Protector 6-Socket", "8536"),
    ("Corrugated Shipping Box M", "4819"),
    ("Smart Weighing Scale 30kg", "8423"),
]

TIERS: tuple[Tier, ...] = (
    "clean",
    "skewed",
    "blurred_low_dpi",
    "smudged_total",
    "dense_table",
    "corrupted_source",
)
LAYOUTS: tuple[Layout, ...] = ("classic_tally", "modern_two_col", "compact_pos")


def make_synthetic_gstin(rng: random.Random, state_code: str) -> str:
    pan_letters_1 = "".join(rng.choice("ABCDEFGHJKLMNPQRSTVWXYZ") for _ in range(3))
    entity_type = rng.choice("CPFA")
    pan_letter_2 = rng.choice("ABCDEFGHJKLMNPQRSTVWXYZ")
    pan_digits = f"{rng.randint(1000, 9999)}"
    pan_last = rng.choice("ABCDEFGHIJKLMNOPQRSTUVWXYZ")
    first14 = f"{state_code}{pan_letters_1}{entity_type}{pan_letter_2}{pan_digits}{pan_last}1Z"
    return first14 + compute_gstin_check_digit(first14)


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "C:/Windows/Fonts/consolab.ttf" if bold else "C:/Windows/Fonts/consola.ttf",
        "C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _load_devanagari_font(size: int, bold: bool = False) -> tuple[ImageFont.FreeTypeFont | ImageFont.ImageFont, bool]:
    candidates: list[tuple[str, int]] = [
        ("C:/Windows/Fonts/Nirmala.ttc", 1 if bold else 0),
        ("C:/Windows/Fonts/NirmalaB.ttf" if bold else "C:/Windows/Fonts/Nirmala.ttf", 0),
        ("/usr/share/fonts/truetype/noto/NotoSansDevanagari-Bold.ttf" if bold else "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf", 0),
        ("/usr/share/fonts/truetype/lohit-devanagari/Lohit-Devanagari.ttf", 0),
    ]
    for path, idx in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size, index=idx), True
            except OSError:
                try:
                    return ImageFont.truetype(path, size=size), True
                except OSError:
                    continue
    return _load_font(size, bold=bold), False


def _transform_bbox_rotated(bbox: list[int], width: int, height: int, angle_deg: float) -> list[int]:
    rad = math.radians(-angle_deg)
    cx, cy = width / 2.0, height / 2.0
    corners = [(bbox[0], bbox[1]), (bbox[2], bbox[1]), (bbox[2], bbox[3]), (bbox[0], bbox[3])]
    xs, ys = [], []
    for x, y in corners:
        dx, dy = x - cx, y - cy
        xs.append(max(0, min(width, int(round(cx + dx * math.cos(rad) - dy * math.sin(rad))))))
        ys.append(max(0, min(height, int(round(cy + dx * math.sin(rad) + dy * math.cos(rad))))))
    return [min(xs), min(ys), max(xs), max(ys)]


def _draw_smudge(img: Image.Image, bbox: list[int], rng: random.Random) -> Image.Image:
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    x1, y1, x2, y2 = bbox
    cx = (x1 + x2) // 2 + rng.randint(-6, 6)
    cy = (y1 + y2) // 2 + rng.randint(-3, 3)
    rx = max(42, int((x2 - x1) * 0.64))
    ry = max(24, int((y2 - y1) * 0.98))
    od.ellipse([cx - rx - 14, cy - ry - 10, cx + rx + 14, cy + ry + 10], fill=(78, 52, 30, 195))
    od.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(22, 18, 15, 255))
    for _ in range(5):
        ox = cx + rng.randint(-rx // 2, rx // 2)
        oy = cy + rng.randint(-ry // 2, ry // 2)
        srx = rng.randint(16, max(18, rx // 2))
        sry = rng.randint(12, max(14, ry // 2))
        od.ellipse([ox - srx, oy - sry, ox + srx, oy + sry], fill=(16, 12, 10, 255))
    overlay = overlay.filter(ImageFilter.GaussianBlur(radius=1.5))
    return Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")


def _apply_jpeg_artifacts(img: Image.Image, quality: int = 38) -> Image.Image:
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=quality)
    buf.seek(0)
    return Image.open(buf).convert("RGB")


def generate_invoice_data(rng: random.Random, idx: int, tier: Tier) -> ExtractedInvoice:
    vendor_name, state_code, _ = rng.choice(SYNTH_VENDORS)
    supply_type = rng.choice(["INTRA", "INTRA", "INTER"])
    buyer_state = state_code if supply_type == "INTRA" else rng.choice([c for c in VALID_STATE_CODES if c != state_code])
    tax_rate_pct = float(rng.choice([12, 18, 18, 28]))
    n_items = rng.randint(5, 6) if tier == "dense_table" else rng.randint(2, 4)
    chosen = rng.sample(SYNTH_ITEMS, k=n_items)

    items: list[LineItem] = []
    subtotal = 0.0
    for desc, hsn in chosen:
        qty = float(rng.randint(1, 14))
        rate = round(rng.uniform(140.0, 2450.0), 2)
        amount = round(qty * rate, 2)
        subtotal = round(subtotal + amount, 2)
        items.append(LineItem(description=desc, hsn=hsn, qty=qty, rate=rate, amount=amount))

    if supply_type == "INTRA":
        half_rate = tax_rate_pct / 2.0
        cgst = round(subtotal * (half_rate / 100.0), 2)
        sgst = round(subtotal * (half_rate / 100.0), 2)
        igst = 0.0
    else:
        cgst = 0.0
        sgst = 0.0
        igst = round(subtotal * (tax_rate_pct / 100.0), 2)

    grand_total = round(subtotal + cgst + sgst + igst, 2)
    return ExtractedInvoice(
        invoice_no=f"SYN-26-{idx:03d}",
        invoice_date=f"2026-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
        vendor_name=vendor_name,
        vendor_gstin=make_synthetic_gstin(rng, state_code),
        buyer_gstin=make_synthetic_gstin(rng, buyer_state),
        supply_type=supply_type,
        tax_rate_pct=tax_rate_pct,
        line_items=items,
        subtotal=subtotal,
        cgst=cgst,
        sgst=sgst,
        igst=igst,
        grand_total=grand_total,
    )


def render_invoice(
    inv: ExtractedInvoice,
    tier: Tier,
    layout: Layout,
    rng: random.Random,
    occluded_field: str | None = None,
) -> tuple[Image.Image, dict[str, list[int]]]:
    w, h = 1200, 1600
    paper = (250, 247, 240) if layout == "classic_tally" else ((255, 255, 255) if layout == "modern_two_col" else (246, 244, 238))
    ink = (22, 22, 25)
    muted = (92, 88, 82)
    rule = (196, 189, 174) if layout != "modern_two_col" else (203, 213, 225)
    accent = (146, 64, 14) if layout == "classic_tally" else ((15, 76, 129) if layout == "modern_two_col" else (40, 40, 40))

    img = Image.new("RGB", (w, h), paper)
    draw = ImageDraw.Draw(img)

    f_title = _load_font(34, bold=True)
    f_hi, has_hi = _load_devanagari_font(26, bold=True)
    f_hi_sm, _ = _load_devanagari_font(19, bold=False)
    f_sub = _load_font(21, bold=True)
    f_body = _load_font(21 if tier != "dense_table" else 16, bold=False)
    f_body_b = _load_font(21 if tier != "dense_table" else 16, bold=True)
    f_sm = _load_font(15, bold=False)
    f_total = _load_font(27, bold=True)

    bboxes: dict[str, list[int]] = {}
    printed_gt = float(inv.grand_total or 0.0)
    if tier == "corrupted_source":
        # Deliberately print wrong math on the vendor invoice itself (+INR 420.00)
        printed_gt = round(printed_gt + 420.0, 2)

    title_hi = "कर बीजक" if has_hi else "KAR BIJAK"
    lbl_vendor_hi = "Seller GSTIN:"
    lbl_buyer_hi = "Buyer GSTIN:"
    lbl_total_hi = "कुल योग:" if has_hi else "Grand Total:"

    if layout == "classic_tally":
        draw.rectangle([48, 52, w - 48, h - 52], outline=ink, width=2)
        draw.rectangle([48, 52, w - 48, 134], fill=(238, 232, 218), outline=ink, width=2)
        draw.text((80, 74), "TAX INVOICE  |", fill=ink, font=f_title)
        draw.text((390, 74), title_hi, fill=accent, font=f_hi)
        draw.text((80, 158), inv.vendor_name or "", fill=ink, font=f_sub)
        draw.text((80, 206), lbl_vendor_hi, fill=muted, font=f_hi_sm)
        gb = draw.textbbox((270, 204), str(inv.vendor_gstin), font=f_body_b)
        draw.text((270, 204), str(inv.vendor_gstin), fill=ink, font=f_body_b)
        bboxes["vendor_gstin"] = [gb[0] - 8, gb[1] - 6, gb[2] + 8, gb[3] + 6]

        draw.text((80, 248), lbl_buyer_hi, fill=muted, font=f_hi_sm)
        bb = draw.textbbox((270, 246), str(inv.buyer_gstin), font=f_body_b)
        draw.text((270, 246), str(inv.buyer_gstin), fill=ink, font=f_body_b)
        bboxes["buyer_gstin"] = [bb[0] - 8, bb[1] - 6, bb[2] + 8, bb[3] + 6]

        draw.text((700, 158), f"Invoice No: {inv.invoice_no}", fill=ink, font=f_body_b)
        draw.text((700, 204), f"Date:       {inv.invoice_date}", fill=ink, font=f_body_b)
        draw.text((700, 248), f"Supply:     {inv.supply_type}-STATE ({int(float(inv.tax_rate_pct or 18))}%)", fill=muted, font=f_sm)
        tbl_top = 340
    elif layout == "buyer_first":
        draw.rectangle([72, 54, 1128, 137], fill=(25, 62, 75))
        draw.text((94, 77), "TAX INVOICE", font=f_sub, fill="white")
        draw.text((394, 77), f"Number: {inv.invoice_no}", font=f_sub, fill="white")
        draw.text((816, 77), f"Date: {inv.invoice_date}", font=f_sub, fill="white")
        draw.text((76, 169), "BILL TO / BUYER", font=f_sub, fill=ink)
        draw.text((598, 169), "ISSUED BY / SELLER", font=f_sub, fill=ink)
        draw.text((76, 215), f"{inv.supply_type}-STATE  |  GST {inv.tax_rate_pct}%", font=f_body, fill=ink)
        draw.text((598, 215), str(inv.vendor_name), font=f_sub, fill=ink)
        for left, key in [(76, "buyer_gstin"), (598, "vendor_gstin")]:
            draw.text((left, 263), "GSTIN", font=f_body, fill=ink)
            pos = (left + 93, 263)
            value = str(getattr(inv, key))
            draw.text(pos, value, font=f_body_b, fill=ink)
            bboxes[key] = list(draw.textbbox(pos, value, font=f_body_b, stroke_width=5))
        draw.line([559, 162, 559, 312], fill=rule, width=2)
        tbl_top = 350
    elif layout == "modern_two_col":
        draw.rectangle([0, 0, w, 18], fill=accent)
        draw.text((72, 62), "TAX INVOICE", fill=accent, font=f_title)
        draw.text((340, 66), title_hi, fill=muted, font=f_hi)
        draw.text((830, 68), str(inv.invoice_no), fill=ink, font=f_sub)
        draw.text((830, 102), f"Date: {inv.invoice_date}", fill=muted, font=f_body)
        draw.line([72, 152, w - 72, 152], fill=accent, width=3)

        draw.rectangle([72, 178, 575, 316], fill=(248, 250, 252), outline=rule, width=1)
        draw.text((92, 194), "SELLER (GST)", fill=accent, font=f_hi_sm)
        draw.text((92, 232), (inv.vendor_name or "")[:32], fill=ink, font=f_body_b)
        gb = draw.textbbox((92, 268), str(inv.vendor_gstin), font=f_body_b)
        draw.text((92, 268), str(inv.vendor_gstin), fill=ink, font=f_body_b)
        bboxes["vendor_gstin"] = [gb[0] - 8, gb[1] - 6, gb[2] + 8, gb[3] + 6]

        draw.rectangle([620, 178, w - 72, 316], fill=(248, 250, 252), outline=rule, width=1)
        draw.text((640, 194), "BUYER (GST)", fill=accent, font=f_hi_sm)
        draw.text((640, 232), f"{inv.supply_type}-STATE  |  GST {int(float(inv.tax_rate_pct or 18))}%", fill=muted, font=f_sm)
        bb = draw.textbbox((640, 268), str(inv.buyer_gstin), font=f_body_b)
        draw.text((640, 268), str(inv.buyer_gstin), fill=ink, font=f_body_b)
        bboxes["buyer_gstin"] = [bb[0] - 8, bb[1] - 6, bb[2] + 8, bb[3] + 6]
        tbl_top = 358
    else:
        # Compact POS / thermal GST receipt feel
        draw.rectangle([140, 48, w - 140, h - 58], fill=(255, 254, 249), outline=rule, width=2)
        draw.text((190, 78), (inv.vendor_name or ""), fill=ink, font=f_sub)
        draw.text((190, 114), f"GST TAX BILL  |  {title_hi}", fill=muted, font=f_hi_sm)
        draw.text((190, 158), f"Inv: {inv.invoice_no}    Date: {inv.invoice_date}", fill=ink, font=f_body)
        draw.text((190, 194), f"Supply: {inv.supply_type}-STATE ({int(float(inv.tax_rate_pct or 18))}%)", fill=muted, font=f_sm)
        draw.text((190, 232), "Seller GSTIN:", fill=muted, font=f_sm)
        gb = draw.textbbox((360, 228), str(inv.vendor_gstin), font=f_body_b)
        draw.text((360, 228), str(inv.vendor_gstin), fill=ink, font=f_body_b)
        bboxes["vendor_gstin"] = [gb[0] - 8, gb[1] - 6, gb[2] + 8, gb[3] + 6]
        draw.text((190, 268), "Buyer GSTIN: ", fill=muted, font=f_sm)
        bb = draw.textbbox((360, 264), str(inv.buyer_gstin), font=f_body_b)
        draw.text((360, 264), str(inv.buyer_gstin), fill=ink, font=f_body_b)
        bboxes["buyer_gstin"] = [bb[0] - 8, bb[1] - 6, bb[2] + 8, bb[3] + 6]
        draw.line([170, 316, w - 170, 316], fill=ink, width=2)
        tbl_top = 346

    # Table bounds adapt to layout
    tx1 = 72 if layout != "compact_pos" else 168
    tx2 = w - tx1
    row_h = 46 if tier == "dense_table" else 68
    draw.rectangle([tx1, tbl_top, tx2, tbl_top + 46], fill=accent if layout == "modern_two_col" else (30, 28, 25))
    cols = (
        [(tx1 + 14, "#"), (tx1 + 56, "Description"), (tx1 + 440, "HSN"), (tx1 + 540, "Qty"), (tx1 + 635, "Rate"), (tx2 - 175, "Amount (INR)")]
        if layout != "compact_pos"
        else [(tx1 + 12, "#"), (tx1 + 44, "Item"), (tx1 + 365, "HSN"), (tx1 + 455, "Qty"), (tx1 + 530, "Rate"), (tx2 - 165, "Amount")]
    )
    for cx, label in cols:
        draw.text((cx, tbl_top + 13), label, fill=(255, 255, 255), font=f_sm)

    y = tbl_top + 46
    for i, item in enumerate(inv.line_items, start=1):
        bg = (245, 241, 232) if (i % 2 == 0 and layout != "modern_two_col") else ((248, 250, 252) if i % 2 == 0 else paper)
        draw.rectangle([tx1, y, tx2, y + row_h], fill=bg, outline=rule, width=1)
        ty = y + (12 if tier == "dense_table" else 20)
        draw.text((cols[0][0], ty), f"{i}", fill=ink, font=f_body)
        desc_txt = item.description if layout != "compact_pos" else item.description[:22]
        draw.text((cols[1][0], ty), desc_txt, fill=ink, font=f_body)
        draw.text((cols[2][0], ty), item.hsn, fill=muted, font=f_body)
        draw.text((cols[3][0], ty), f"{int(float(item.qty))}", fill=ink, font=f_body)
        draw.text((cols[4][0], ty), f"{float(item.rate):,.2f}", fill=ink, font=f_body)
        amt_txt = f"{float(item.amount):,.2f}"
        abb = draw.textbbox((cols[5][0], ty), amt_txt, font=f_body_b)
        draw.text((cols[5][0], ty), amt_txt, fill=ink, font=f_body_b)
        bboxes[f"line_item_{i - 1}_amount"] = [abb[0] - 8, abb[1] - 4, abb[2] + 8, abb[3] + 4]
        y += row_h

    # Totals box cleanly spaced (zero overlap!)
    tot_y = max(y + 52, 920)
    bx1 = 565 if layout != "compact_pos" else 480
    bx2 = w - 72 if layout != "compact_pos" else w - 168
    if layout == "buyer_first":
        bx1, bx2 = 72, 680
    vx = bx2 - 250
    draw.rectangle([bx1, tot_y, bx2, tot_y + 278], fill=(244, 239, 228) if layout != "modern_two_col" else (248, 250, 252), outline=rule, width=2)

    def _draw_tot_row(ry: int, label: str, val: float, key: str, is_grand: bool = False) -> None:
        font_l = f_hi if (is_grand and has_hi) else (f_sub if is_grand else f_body)
        font_v = f_total if is_grand else f_body_b
        draw.text((bx1 + 22, ry), label, fill=ink if is_grand else muted, font=font_l)
        txt = f"INR {val:,.2f}"
        tb = draw.textbbox((vx, ry - (3 if is_grand else 0)), txt, font=font_v)
        draw.text((vx, ry - (3 if is_grand else 0)), txt, fill=ink, font=font_v)
        bboxes[key] = [tb[0] - 10, tb[1] - 6, tb[2] + 10, tb[3] + 6]

    _draw_tot_row(tot_y + 24, "Subtotal:", float(inv.subtotal or 0.0), "subtotal")
    _draw_tot_row(tot_y + 70, "CGST:", float(inv.cgst or 0.0), "cgst")
    _draw_tot_row(tot_y + 114, "SGST:", float(inv.sgst or 0.0), "sgst")
    _draw_tot_row(tot_y + 158, "IGST:", float(inv.igst or 0.0), "igst")
    draw.line([bx1 + 18, tot_y + 206, bx2 - 18, tot_y + 206], fill=ink, width=2)
    _draw_tot_row(tot_y + 220, lbl_total_hi, printed_gt, "grand_total", is_grand=True)

    # Neutral footer (NO verification hint leakage!)
    draw.text((tx1, h - 108), f"Synthetic specimen for testing  |  {inv.invoice_no}", fill=muted, font=f_sm)

    # Realistic perturbations
    if tier == "skewed":
        angle = rng.choice([-1, 1]) * rng.uniform(3.2, 5.2)
        img = img.rotate(angle, resample=Image.Resampling.BICUBIC, fillcolor=(220, 215, 204))
        bboxes = {k: _transform_bbox_rotated(v, w, h, angle) for k, v in bboxes.items()}
    elif tier == "blurred_low_dpi":
        img = img.resize((w // 2, h // 2), resample=Image.Resampling.BILINEAR)
        img = img.filter(ImageFilter.GaussianBlur(radius=1.2))
        img = img.resize((w, h), resample=Image.Resampling.BILINEAR)
        img = _apply_jpeg_artifacts(img, quality=42)
    elif tier == "smudged_total":
        target = occluded_field or "grand_total"
        img = _draw_smudge(img, bboxes[target], rng)
        img = img.filter(ImageFilter.GaussianBlur(radius=0.35))

    return img, bboxes


def generate_dataset(
    out_dir: str | Path,
    per_tier: int = 8,
    seed: int = 42,
    layouts: tuple[Layout, ...] = LAYOUTS,
) -> list[DocumentManifestEntry]:
    out_path = Path(out_dir)
    img_dir = out_path / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)

    entries: list[DocumentManifestEntry] = []
    idx = 1
    for tier in TIERS:
        for j in range(per_tier):
            doc_id = f"INV-{idx:03d}"
            layout = layouts[(idx - 1) % len(layouts)]
            inv = generate_invoice_data(rng, idx=idx, tier=tier)
            if layout == "buyer_first":
                inv.invoice_no = f"TX/{rng.randint(10000,99999)}/26"
            occluded: str | None = None
            if tier == "smudged_total":
                occluded = "grand_total" if j % 2 == 0 else "vendor_gstin"
            img, bboxes = render_invoice(inv, tier=tier, layout=layout, rng=random.Random(f"{seed}-{doc_id}"), occluded_field=occluded)
            rel_img = f"images/{doc_id}.png"
            img.save(out_path / rel_img, format="PNG")
            entries.append(
                DocumentManifestEntry(
                    doc_id=doc_id,
                    tier=tier,
                    layout=layout,
                    image_path=rel_img,
                    width=img.width,
                    height=img.height,
                    occluded_field=occluded,
                    source_corrupted=(tier == "corrupted_source"),
                    ground_truth=inv,
                    field_bboxes=bboxes,
                    synthetic_only=True,
                )
            )
            idx += 1

    payload: dict[str, Any] = {
        "seed": seed,
        "count": len(entries),
        "per_tier": per_tier,
        "layouts": list(layouts),
        "synthetic_only": True,
        "documents": [e.model_dump() for e in entries],
    }
    (out_path / "manifest.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return entries
