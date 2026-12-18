#!/usr/bin/env python3
"""Report runtime facts for the writing skill: Python, optional libs, PDF/OCR tools, input layout.

Read-only. Usage: python3 probe_env.py
"""
from __future__ import annotations

import importlib.util
import json
import shutil
import sys
from pathlib import Path


def main():
    mods = {m: bool(importlib.util.find_spec(m)) for m in ("PIL", "numpy", "pandas", "openpyxl", "fitz", "pypdf", "docx", "yaml")}
    cli = {c: shutil.which(c) or "" for c in ("pdftotext", "pdftoppm", "tesseract", "libreoffice", "soffice", "unzip")}
    files = []
    inp = Path("/input")
    if inp.exists():
        for p in sorted(inp.rglob("*")):
            if p.is_file():
                files.append(str(p.relative_to(inp)))
    out = {"python": sys.version.split()[0], "modules": mods, "cli": cli, "input_files": files[:100], "input_file_count": len(files)}
    print(json.dumps(out, ensure_ascii=False, indent=2))
    print("| python:", out["python"], "| stdlib fact/grounding pipeline: OK |")
    print("| pdf/ocr:", ", ".join(k for k, v in cli.items() if v) or "none found (use platform pdf-text-tool / ocr-tool / pdf-render-tool)")


if __name__ == "__main__":
    main()
