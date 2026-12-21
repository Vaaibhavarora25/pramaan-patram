"""Prepare an optional real public receipt slice from Hugging Face naver-clova-ix/cord-v2.

Run on Kaggle / internet-enabled Python with `pip install datasets pillow`.
Creates 30 clean real receipts + 10 synthetically smudged real receipts (zero PII).
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

from pramaan.synth import _draw_smudge


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare real CORD-v2 receipt evaluation slice.")
    parser.add_argument("--out", default="data/cord_v2")
    parser.add_argument("--count", type=int, default=30)
    parser.add_argument("--smudged", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    from datasets import load_dataset

    out_dir = Path(args.out)
    img_dir = out_dir / "images"
    img_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(args.seed)

    ds = load_dataset("naver-clova-ix/cord-v2", split="test")
    indices = list(range(len(ds)))
    rng.shuffle(indices)

    docs = []
    for idx in indices:
        if len(docs) >= args.count:
            break
        row = ds[idx]
        gt = json.loads(row["ground_truth"])
        gt_parse = gt.get("gt_parse", {})
        total_price = gt_parse.get("total", {}).get("total_price")
        if not total_price:
            continue
        doc_id = f"CORD-{len(docs) + 1:03d}"
        img = row["image"].convert("RGB")
        is_smudged = len(docs) >= (args.count - args.smudged)
        if is_smudged:
            w, h = img.size
            # Occlude lower-right totals region on real photo
            img = _draw_smudge(img, [int(w * 0.45), int(h * 0.72), int(w * 0.94), int(h * 0.88)], rng)
        rel = f"images/{doc_id}.png"
        img.save(out_dir / rel, format="PNG")
        docs.append(
            {
                "doc_id": doc_id,
                "tier": "smudged_total" if is_smudged else "clean",
                "image_path": rel,
                "width": img.width,
                "height": img.height,
                "occluded_field": "grand_total" if is_smudged else None,
                "ground_truth": {"grand_total": total_price},
                "synthetic_only": False,
                "source_dataset": "naver-clova-ix/cord-v2",
            }
        )

    (out_dir / "manifest.json").write_text(
        json.dumps({"seed": args.seed, "count": len(docs), "documents": docs}, indent=2),
        encoding="utf-8",
    )
    print(f"Prepared {len(docs)} real CORD-v2 receipts in {out_dir.resolve()}")


if __name__ == "__main__":
    main()
