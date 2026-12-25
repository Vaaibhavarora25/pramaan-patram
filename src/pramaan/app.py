"""FastAPI server for Pramaan v2 — includes unseen document upload & audit JSON export."""

from __future__ import annotations

import json
import os
from io import BytesIO
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from PIL import Image
from pydantic import BaseModel

from eval.run_eval import run_suite
from pramaan.models import DocumentManifestEntry, Profile, VerificationRecord
from pramaan.patram_client import PASS1_OCR3_ABSTAIN_PROMPT, build_client
from pramaan.regions import crop_layout_region
from pramaan.synth import generate_dataset
from pramaan.verifier import apply_human_resolution, verify_image

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "synthetic"
UPLOAD_DIR = ROOT / "results" / "uploads"
MANIFEST_PATH = DATA_DIR / "manifest.json"
REAL_CACHE_PATH = (
    ROOT / "results" / "patram15_dev48_cache.json"
    if (ROOT / "results" / "patram15_dev48_cache.json").exists()
    else ROOT / "results" / "patram15_real_cache.json"
)
STATIC_DIR = Path(__file__).resolve().parent / "static"


class ResolvePayload(BaseModel):
    updates: dict[str, Any]
    notes: str | None = None


class PramaanStore:
    def __init__(self) -> None:
        self.entries: dict[str, DocumentManifestEntry] = {}
        self.image_paths: dict[str, Path] = {}
        self.records: dict[str, VerificationRecord] = {}
        self.summary_cache: dict[str, Any] = {}
        self.backend: str = "ci_fixture"
        self.data_label: str = "CI_FIXTURE_NOT_FOR_BENCHMARK"
        self.benchmark_authentic: bool = False
        self.client: Any = None
        self.upload_counter: int = 0
        self._loaded = False

    def ensure_loaded(self) -> None:
        if self._loaded:
            return
        if not MANIFEST_PATH.exists():
            generate_dataset(DATA_DIR, per_tier=8, seed=42)
        raw = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        entries = [DocumentManifestEntry.model_validate(d) for d in raw["documents"]]
        entries_map = {e.doc_id: e for e in entries}

        requested_backend = os.getenv("PRAMAAN_BACKEND")
        backend = requested_backend or ("replay" if REAL_CACHE_PATH.exists() else "ci_fixture")
        client = build_client(backend, cache_path=REAL_CACHE_PATH, entries_by_id=entries_map)
        self.client = client
        self.backend = client.backend_name
        self.data_label = client.data_label
        self.benchmark_authentic = client.benchmark_authentic
        self.entries = entries_map
        self.image_paths = {e.doc_id: DATA_DIR / e.image_path for e in entries}

        metrics, b3_records = run_suite(entries, DATA_DIR, client)
        self.records = {r.doc_id: r for r in b3_records}
        self.summary_cache = metrics
        self._loaded = True


store = PramaanStore()
app = FastAPI(title="Pramaan — document review for Patram 1.5", version="0.2.0")


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/summary")
def get_summary() -> dict[str, Any]:
    store.ensure_loaded()
    return {
        "backend": store.backend,
        "data_label": store.data_label,
        "benchmark_authentic": store.benchmark_authentic,
        "synthetic_only": True,
        "metrics": store.summary_cache,
    }


@app.get("/api/documents")
def list_documents(tier: str | None = None, verdict: str | None = None) -> dict[str, Any]:
    store.ensure_loaded()
    items = []
    for doc_id, rec in store.records.items():
        if tier and rec.tier != tier:
            continue
        if verdict and rec.verdict != verdict:
            continue
        entry = store.entries.get(doc_id)
        items.append(
            {
                "doc_id": doc_id,
                "tier": rec.tier,
                "layout": rec.layout,
                "verdict": rec.verdict,
                "possible_source_error": rec.possible_source_error,
                "exposure_blocked_inr": rec.exposure_blocked_inr,
                "regions_queried": rec.regions_queried,
                "quarantined_fields": rec.quarantined_fields,
                "vendor_name": rec.final_invoice.vendor_name if rec.final_invoice and rec.final_invoice.vendor_name else "Unknown vendor",
                "total_supported": rec.total_supported,
            }
        )
    return {
        "backend": store.backend,
        "data_label": store.data_label,
        "benchmark_authentic": store.benchmark_authentic,
        "documents": items,
    }


@app.get("/api/documents/{doc_id}")
def get_document(doc_id: str) -> dict[str, Any]:
    store.ensure_loaded()
    rec = store.records.get(doc_id)
    img_path = store.image_paths.get(doc_id)
    if not rec or not img_path:
        raise HTTPException(status_code=404, detail="Document not found")
    with Image.open(img_path) as im:
        w, h = im.size
    entry = store.entries.get(doc_id)
    return {
        "doc_id": doc_id,
        "width": w,
        "height": h,
        "entry": entry.model_dump() if entry else None,
        "record": rec.model_dump(),
        "image_url": f"/api/images/{doc_id}",
    }


@app.get("/api/documents/{doc_id}/audit.json")
def export_audit_json(doc_id: str) -> JSONResponse:
    store.ensure_loaded()
    rec = store.records.get(doc_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Document not found")
    return JSONResponse(
        content={
            "schema": "pramaan.audit.v2",
            "doc_id": doc_id,
            "data_label": rec.data_label,
            "benchmark_authentic": rec.benchmark_authentic,
            "resolved_profile": rec.resolved_profile,
            "verdict": rec.verdict,
            "possible_source_error": rec.possible_source_error,
            "exposure_blocked_inr": rec.exposure_blocked_inr,
            "regions_queried": rec.regions_queried,
            "repair_steps": [s.model_dump() for s in rec.repair_steps],
            "final_invariants": [i.model_dump() for i in rec.final_invariants],
            "quarantined_fields": rec.quarantined_fields,
            "total_supported": rec.total_supported,
            "field_decisions": rec.field_decisions,
            "final_invoice": rec.final_invoice.model_dump() if rec.final_invoice else None,
        },
        headers={"Content-Disposition": f'attachment; filename="{doc_id}_audit.json"'},
    )


@app.get("/api/images/{doc_id}")
def get_image(doc_id: str) -> FileResponse:
    store.ensure_loaded()
    img_path = store.image_paths.get(doc_id)
    if not img_path or not img_path.exists():
        raise HTTPException(status_code=404, detail="Image not found")
    return FileResponse(img_path, media_type="image/png")


@app.get("/api/regions/{doc_id}/{region}")
def get_region_crop(doc_id: str, region: str) -> Response:
    store.ensure_loaded()
    img_path = store.image_paths.get(doc_id)
    if not img_path or not img_path.exists():
        raise HTTPException(status_code=404, detail="Image not found")
    if region not in ("header", "table", "totals", "totals_tight"):
        raise HTTPException(status_code=400, detail="Unknown region")
    with Image.open(img_path) as img:
        crop, _ = crop_layout_region(img.convert("RGB"), region)  # type: ignore[arg-type]
        buf = BytesIO()
        crop.save(buf, format="PNG")
    return Response(content=buf.getvalue(), media_type="image/png")


@app.post("/api/verify/upload")
async def upload_and_verify(
    file: UploadFile = File(...),
    profile: Profile = Form("auto"),
) -> dict[str, Any]:
    """Run manifest-free verification on any unseen uploaded invoice/receipt image."""
    store.ensure_loaded()
    raw_bytes = await file.read()
    try:
        img = Image.open(BytesIO(raw_bytes)).convert("RGB")
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Invalid image upload: {exc}") from exc

    store.upload_counter += 1
    doc_id = f"UPL-{store.upload_counter:03d}"
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    save_path = UPLOAD_DIR / f"{doc_id}.png"
    img.save(save_path, format="PNG")
    store.image_paths[doc_id] = save_path

    rec = verify_image(
        image=img,
        client=store.client,
        doc_id=doc_id,
        tier="unseen",
        layout="uploaded",
        profile=profile,
        prompt=PASS1_OCR3_ABSTAIN_PROMPT,
        prompt_key="b1",
        enable_pass2=True,
    )
    store.records[doc_id] = rec
    return {
        "doc_id": doc_id,
        "record": rec.model_dump(),
        "image_url": f"/api/images/{doc_id}",
        "note": (
            "Live verification executed."
            if store.backend in ("transformers", "vllm")
            else "Offline preview mode: unseen uploads safely quarantine until PATRAM_BACKEND=vllm or transformers is connected."
        ),
    }


@app.post("/api/documents/{doc_id}/resolve")
def resolve_document(doc_id: str, payload: ResolvePayload) -> dict[str, Any]:
    store.ensure_loaded()
    rec = store.records.get(doc_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Document not found")
    updated = apply_human_resolution(rec, updates=payload.updates, notes=payload.notes)
    store.records[doc_id] = updated
    return {"record": updated.model_dump()}
