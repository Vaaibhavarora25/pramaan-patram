"""Crash-proof Patram 1.5 adapters decoupled from ground-truth manifests."""

from __future__ import annotations

import base64
import io
import json
import os
import re
from pathlib import Path
from typing import Any, Protocol

from PIL import Image

from pramaan.models import DocumentManifestEntry, ExtractedInvoice

MODEL_ID = "bharatgenai/Patram1.5-7B"

# B0: Naive single-pass prompt (NO abstention instruction — true baseline silent error rate)
PASS1_NAIVE_PROMPT = """Read this invoice or receipt image and extract all fields as JSON:
{
  "invoice_no": "string",
  "invoice_date": "YYYY-MM-DD",
  "vendor_name": "string",
  "vendor_gstin": "string or null",
  "buyer_gstin": "string or null",
  "supply_type": "INTRA or INTER or null",
  "tax_rate_pct": 18,
  "line_items": [{"description": "...", "hsn": "...", "qty": 1, "rate": 100.0, "amount": 100.0}],
  "subtotal": 100.0,
  "discount": 0.0,
  "service_charge": 0.0,
  "cgst": 9.0,
  "sgst": 9.0,
  "igst": 0.0,
  "round_off": 0.0,
  "grand_total": 118.0
}
Return ONLY valid JSON."""

# B1 / Pramaan Pass-1: Patram 1.5 OCR 3.0 prompt-controlled extraction with explicit abstention
PASS1_OCR3_ABSTAIN_PROMPT = """[OCR 3.0 — Selective Structured Extraction]
Read this invoice or receipt page image directly.
Extract ONLY what is clearly legible into strict JSON matching:
{
  "invoice_no": "string or UNCLEAR",
  "invoice_date": "YYYY-MM-DD or UNCLEAR",
  "vendor_name": "string or UNCLEAR",
  "vendor_gstin": "15-char GSTIN or UNCLEAR (null if non-GST receipt)",
  "buyer_gstin": "15-char GSTIN or UNCLEAR (null if non-GST receipt)",
  "supply_type": "INTRA or INTER or null",
  "tax_rate_pct": 18,
  "line_items": [{"description": "...", "hsn": "...", "qty": 1, "rate": 100.0, "amount": 100.0}],
  "subtotal": 100.0,
  "discount": 0.0,
  "service_charge": 0.0,
  "cgst": 9.0,
  "sgst": 9.0,
  "igst": 0.0,
  "round_off": 0.0,
  "grand_total": 118.0
}
ABSTENTION RULE: If any printed value is smudged, occluded, blurred, cut off, or ambiguous, output exactly "UNCLEAR" instead of guessing. Return ONLY JSON."""

PASS2_REGION_PROMPT_TEMPLATE = """[OCR 3.0 — High-Resolution Region Verification: {region}]
Inspect ONLY this zoomed crop of an invoice/receipt and extract these fields as strict JSON: {fields}.
If any character or digit of a requested field is smudged, covered by an ink/shadow blot, or unreadable, set that field to "UNCLEAR" — NEVER guess.
Return ONLY a JSON object with keys matching the requested fields."""

ABSTENTION_PHRASES = (
    "i don't know",
    "i cannot",
    "cannot determine",
    "unable to read",
    "unreadable",
    "illegible",
    "not legible",
    "unclear",
    "missing evidence",
)


class PatramClient(Protocol):
    backend_name: str
    benchmark_authentic: bool
    data_label: str

    def extract_full_page(
        self,
        image: Image.Image,
        prompt: str,
        doc_id: str | None = None,
        prompt_key: str = "b1",
    ) -> tuple[ExtractedInvoice | None, str]: ...

    def extract_region_fields(
        self,
        crop: Image.Image,
        region: str,
        target_fields: list[str],
        doc_id: str | None = None,
    ) -> tuple[dict[str, Any], str]: ...


def _strip_json_wrapper(text: str) -> str:
    cleaned = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
    if fence:
        cleaned = fence.group(1).strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start >= 0 and end > start:
        cleaned = cleaned[start : end + 1]
    # Remove trailing commas before } or ]
    cleaned = re.sub(r",\s*([}\]])", r"\1", cleaned)
    return cleaned


def safe_parse_json(raw_text: str) -> tuple[dict[str, Any] | None, str]:
    """Parse JSON safely, surfacing native Patram 1.5 text abstentions without crashing."""
    if not raw_text or not raw_text.strip():
        return None, "EMPTY_RESPONSE"
    try:
        parsed = json.loads(_strip_json_wrapper(raw_text))
        if isinstance(parsed, dict):
            return parsed, "OK"
        return None, "NON_OBJECT_JSON"
    except Exception:
        low = raw_text.lower()
        if any(phrase in low for phrase in ABSTENTION_PHRASES):
            return None, "MODEL_ABSTAINED"
        return None, "UNPARSEABLE_JSON"


def safe_parse_invoice(raw_text: str) -> tuple[ExtractedInvoice | None, str]:
    data, status = safe_parse_json(raw_text)
    if data is None:
        return None, status
    try:
        return ExtractedInvoice.model_validate(data), "OK"
    except Exception:
        return None, "SCHEMA_VALIDATION_FAILED"


def _image_to_data_url(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    return f"data:image/png;base64,{b64}"


class TransformersPatramClient:
    """Loads real bharatgenai/Patram1.5-7B via Hugging Face Transformers (Kaggle 2×T4 or INT4)."""

    backend_name = "transformers"
    benchmark_authentic = True
    data_label = "REAL_PATRAM_1_5_TRANSFORMERS"

    def __init__(self, model_id: str = MODEL_ID, load_in_4bit: bool = False) -> None:
        import torch
        from transformers import AutoModelForImageTextToText, AutoProcessor

        compute_dtype = (
            torch.bfloat16
            if (torch.cuda.is_available() and torch.cuda.is_bf16_supported())
            else torch.float16
        )
        kwargs: dict[str, Any] = {"device_map": "auto", "trust_remote_code": True}
        if load_in_4bit:
            from transformers import BitsAndBytesConfig

            kwargs["quantization_config"] = BitsAndBytesConfig(
                load_in_4bit=True,
                bnb_4bit_compute_dtype=compute_dtype,
                bnb_4bit_use_double_quant=True,
                bnb_4bit_quant_type="nf4",
            )
        else:
            kwargs["torch_dtype"] = compute_dtype

        self.processor = AutoProcessor.from_pretrained(model_id, trust_remote_code=True)
        self.model = AutoModelForImageTextToText.from_pretrained(model_id, **kwargs)
        self.model.eval()
        self._torch = torch
        self.last_raw_text: str = ""

    def _generate(self, image: Image.Image, prompt: str, max_new_tokens: int = 900) -> str:
        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "image", "image": image},
                    {"type": "text", "text": prompt},
                ],
            }
        ]
        text = self.processor.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True
        )
        target_device = next(self.model.parameters()).device
        inputs = self.processor(
            text=[text], images=[image], return_tensors="pt", padding=True
        ).to(target_device)
        with self._torch.inference_mode():
            out_ids = self.model.generate(
                **inputs, max_new_tokens=max_new_tokens, do_sample=False
            )
        trimmed = out_ids[0][inputs["input_ids"].shape[1] :]
        decoded = self.processor.decode(trimmed, skip_special_tokens=True).strip()
        self.last_raw_text = decoded
        return decoded

    def extract_full_page(
        self,
        image: Image.Image,
        prompt: str,
        doc_id: str | None = None,
        prompt_key: str = "b1",
    ) -> tuple[ExtractedInvoice | None, str]:
        return safe_parse_invoice(self._generate(image, prompt, max_new_tokens=900))

    def extract_region_fields(
        self,
        crop: Image.Image,
        region: str,
        target_fields: list[str],
        doc_id: str | None = None,
    ) -> tuple[dict[str, Any], str]:
        prompt = PASS2_REGION_PROMPT_TEMPLATE.format(
            region=region, fields=json.dumps(target_fields)
        )
        data, status = safe_parse_json(self._generate(crop, prompt, max_new_tokens=420))
        return (data or {}), status


class VllmPatramClient:
    """Calls an OpenAI-compatible vLLM server hosting bharatgenai/Patram1.5-7B."""

    backend_name = "vllm"
    benchmark_authentic = True
    data_label = "REAL_PATRAM_1_5_VLLM"

    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        timeout: float = 90.0,
    ) -> None:
        self.base_url = (base_url or os.getenv("PATRAM_BASE_URL", "http://localhost:8000/v1")).rstrip("/")
        self.model = model or os.getenv("PATRAM_MODEL", MODEL_ID)
        self.api_key = api_key or os.getenv("PATRAM_API_KEY", "EMPTY")
        self.timeout = timeout
        self.last_raw_text: str = ""

    def _chat(self, image: Image.Image, prompt: str, max_tokens: int) -> str:
        import httpx

        headers = {"Authorization": f"Bearer {self.api_key}"}
        payload = {
            "model": self.model,
            "temperature": 0.0,
            "max_tokens": max_tokens,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "image_url", "image_url": {"url": _image_to_data_url(image)}},
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
        }
        with httpx.Client(timeout=self.timeout) as http:
            resp = http.post(f"{self.base_url}/chat/completions", json=payload, headers=headers)
            resp.raise_for_status()
            content = resp.json()["choices"][0]["message"]["content"].strip()
            self.last_raw_text = content
            return content

    def extract_full_page(
        self,
        image: Image.Image,
        prompt: str,
        doc_id: str | None = None,
        prompt_key: str = "b1",
    ) -> tuple[ExtractedInvoice | None, str]:
        return safe_parse_invoice(self._chat(image, prompt, max_tokens=900))

    def extract_region_fields(
        self,
        crop: Image.Image,
        region: str,
        target_fields: list[str],
        doc_id: str | None = None,
    ) -> tuple[dict[str, Any], str]:
        prompt = PASS2_REGION_PROMPT_TEMPLATE.format(
            region=region, fields=json.dumps(target_fields)
        )
        data, status = safe_parse_json(self._chat(crop, prompt, max_tokens=420))
        return (data or {}), status


class ReplayPatramClient:
    """Replays real Patram 1.5 outputs saved by notebooks/patram15_kaggle_eval.ipynb."""

    backend_name = "replay"
    benchmark_authentic = True
    data_label = "REAL_PATRAM_1_5_REPLAY_CACHE"

    def __init__(self, cache_path: str | Path) -> None:
        self.cache_path = Path(cache_path)
        if not self.cache_path.exists():
            raise FileNotFoundError(
                f"Real Patram 1.5 cache not found at {self.cache_path}. "
                "Accept terms at https://huggingface.co/bharatgenai/Patram1.5-7B "
                "and run notebooks/patram15_kaggle_eval.ipynb on Kaggle 2xT4 first."
            )
        self.cache: dict[str, Any] = json.loads(self.cache_path.read_text(encoding="utf-8"))

    def extract_full_page(
        self,
        image: Image.Image,
        prompt: str,
        doc_id: str | None = None,
        prompt_key: str = "b1",
    ) -> tuple[ExtractedInvoice | None, str]:
        if not doc_id:
            return None, "NO_DOC_ID_IN_REPLAY"
        bucket = self.cache.get(prompt_key) or self.cache.get("pass1", {})
        raw = bucket.get(doc_id)
        if raw is None:
            return None, "CACHE_MISS"
        if isinstance(raw, str):
            return safe_parse_invoice(raw)
        try:
            return ExtractedInvoice.model_validate(raw), "OK"
        except Exception:
            return None, "SCHEMA_VALIDATION_FAILED"

    def extract_region_fields(
        self,
        crop: Image.Image,
        region: str,
        target_fields: list[str],
        doc_id: str | None = None,
    ) -> tuple[dict[str, Any], str]:
        if not doc_id:
            return {}, "NO_DOC_ID_IN_REPLAY"
        doc_regions = self.cache.get("pass2_regions", {}).get(doc_id, {})
        region_data = doc_regions.get(region)
        if isinstance(region_data, dict):
            return region_data, "OK"
        # Backward compat with flat pass2 dict
        flat = self.cache.get("pass2", {}).get(doc_id, {})
        if isinstance(flat, dict) and flat:
            return {f: flat[f] for f in target_fields if f in flat}, "OK"
        return {}, "CACHE_MISS"


class CIFixtureClient:
    """Unit-test & local UI preview fixture ONLY — NEVER cite as real Patram 1.5 benchmarks!

    Receives an entry lookup table strictly for offline unit-test simulation while keeping
    the exact same manifest-free signature as Transformers/Vllm clients.
    """

    backend_name = "ci_fixture"
    benchmark_authentic = False
    data_label = "CI_FIXTURE_NOT_FOR_BENCHMARK"

    def __init__(self, entries_by_id: dict[str, DocumentManifestEntry] | None = None) -> None:
        self.entries_by_id = entries_by_id or {}

    def extract_full_page(
        self,
        image: Image.Image,
        prompt: str,
        doc_id: str | None = None,
        prompt_key: str = "b1",
    ) -> tuple[ExtractedInvoice | None, str]:
        entry = self.entries_by_id.get(doc_id or "")
        if entry is None:
            # Unseen uploaded image preview in offline fixture mode
            return None, "OFFLINE_PREVIEW_NO_LIVE_MODEL"
        gt = entry.ground_truth.model_copy(deep=True)
        idx_num = int(entry.doc_id.split("-")[1])

        if entry.tier == "skewed" and idx_num % 2 == 0:
            g = str(gt.vendor_gstin)
            gt.vendor_gstin = g[:-1] + ("0" if g[-1] != "0" else "1")
        elif entry.tier == "blurred_low_dpi" and idx_num % 2 == 1:
            gt.grand_total = round(float(gt.grand_total or 0.0) + 100.0, 2)
        elif entry.tier == "dense_table" and idx_num % 3 != 0:
            gt.line_items[0].amount = round(float(gt.line_items[0].amount) + 10.0, 2)
        elif entry.tier == "smudged_total":
            # B0 hallucinates; B1 prompt-only abstains on ~38% and STILL hallucinates on ~62%
            abstain_b1 = (prompt_key == "b1") and (idx_num % 3 == 0)
            if entry.occluded_field == "vendor_gstin":
                gt.vendor_gstin = "UNCLEAR" if abstain_b1 else str(gt.vendor_gstin)[:-2] + "9X"
            else:
                gt.grand_total = "UNCLEAR" if abstain_b1 else round(float(gt.grand_total or 0.0) + 731.50, 2)
        elif entry.tier == "corrupted_source":
            # Ground truth itself has printed bad grand_total (source invoice math error!)
            gt.grand_total = round(float(gt.grand_total or 0.0) + 420.0, 2)
        return gt, "OK"

    def extract_region_fields(
        self,
        crop: Image.Image,
        region: str,
        target_fields: list[str],
        doc_id: str | None = None,
    ) -> tuple[dict[str, Any], str]:
        entry = self.entries_by_id.get(doc_id or "")
        if entry is None:
            return {}, "OFFLINE_PREVIEW_NO_LIVE_MODEL"
        out: dict[str, Any] = {}
        gt = entry.ground_truth
        for f in target_fields:
            if entry.tier == "smudged_total" and f == (entry.occluded_field or "grand_total"):
                out[f] = "UNCLEAR"
            elif entry.tier == "corrupted_source" and f == "grand_total":
                # Pass 2 zoomed crop reads the SAME wrong printed total -> flags possible_source_error!
                out[f] = round(float(gt.grand_total or 0.0) + 420.0, 2)
            elif f.startswith("line_item_") and f.endswith("_amount"):
                idx = int(f.split("_")[2])
                if 0 <= idx < len(gt.line_items):
                    out[f] = float(gt.line_items[idx].amount)
            elif hasattr(gt, f):
                out[f] = getattr(gt, f)
        return out, "OK"


def build_client(
    backend: str,
    cache_path: str | Path = "results/patram15_real_cache.json",
    load_in_4bit: bool = False,
    entries_by_id: dict[str, DocumentManifestEntry] | None = None,
) -> PatramClient:
    if backend == "transformers":
        return TransformersPatramClient(load_in_4bit=load_in_4bit)
    if backend == "vllm":
        return VllmPatramClient()
    if backend == "replay":
        return ReplayPatramClient(cache_path=cache_path)
    if backend == "ci_fixture":
        return CIFixtureClient(entries_by_id=entries_by_id)
    raise ValueError(f"Unknown backend: {backend}")
