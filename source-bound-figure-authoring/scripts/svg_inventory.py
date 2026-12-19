#!/usr/bin/env python3
"""List editable elements of an existing SVG (ids, texts, layers, tags) for edit planning.

Usage: python3 scripts/svg_inventory.py --svg existing.svg [--out inventory.json]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import svg_model as M  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--svg", required=True)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    root, _ = M.parse_svg(a.svg)
    texts, layers, tags, ids = [], [], {}, []
    for el in M.walk(root):
        tag = M.local(el.tag)
        tags[tag] = tags.get(tag, 0) + 1
        eid = el.get("id")
        if eid:
            ids.append(eid)
        if tag == "g" and eid:
            layers.append(eid)
        if tag == "text":
            texts.append({"id": eid, "x": el.get("x"), "y": el.get("y"),
                          "font_size": el.get("font-size"), "text": "".join(el.itertext())})
    inv = {"svg": str(a.svg), "width": root.get("width"), "height": root.get("height"),
           "viewBox": root.get("viewBox"), "tags": tags, "layers": layers,
           "duplicate_ids": sorted({i for i in ids if ids.count(i) > 1}),
           "n_elements": sum(tags.values()), "n_text": len(texts), "texts": texts,
           "has_image": tags.get("image", 0) > 0}
    if a.out:
        outp = Path(a.out)
        outp.parent.mkdir(parents=True, exist_ok=True)
        outp.write_text(json.dumps(inv, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: inv[k] for k in ("width", "height", "tags", "layers", "n_text", "has_image")}, ensure_ascii=False))
    for t in texts:
        print(f"  <text id={t['id']!r} x={t['x']} y={t['y']} size={t['font_size']}> {t['text']!r}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
