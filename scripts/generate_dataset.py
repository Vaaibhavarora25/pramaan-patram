"""Generate the 40-document synthetic bilingual GST invoice evaluation set."""

from __future__ import annotations

import argparse
from pathlib import Path

from pramaan.synth import generate_dataset


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic GST invoices for Pramaan.")
    parser.add_argument("--out", default="data/synthetic", help="Output directory")
    parser.add_argument("--per-tier", type=int, default=8, help="Documents per difficulty tier")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed")
    args = parser.parse_args()

    entries = generate_dataset(Path(args.out), per_tier=args.per_tier, seed=args.seed)
    print(f"Generated {len(entries)} synthetic GST invoices in {Path(args.out).resolve()} (seed={args.seed})")


if __name__ == "__main__":
    main()
