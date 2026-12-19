#!/usr/bin/env python3
"""Convert the rendered PNG page into a real PDF (Pillow)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import figlib as F  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--png", required=True)
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--resolution", type=float, default=200.0)
    a = ap.parse_args()
    try:
        res = F.png_to_pdf(a.png, a.pdf, resolution=a.resolution)
    except Exception as e:  # noqa: BLE001
        print("ERROR:", type(e).__name__, e, "(Pillow is required to embed the rendered page in PDF)")
        return 1
    print("PDF:", a.pdf, res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
