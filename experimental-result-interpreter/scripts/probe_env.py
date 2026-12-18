#!/usr/bin/env python3
"""Report runtime facts: Python, optional libraries, CLI tools, input layout.

Read-only. Never imports heavyweight libs that are not installed.
Usage: python3 probe_env.py
"""
from __future__ import annotations

import importlib.util
import json
import os
import shutil
import sys
from pathlib import Path

MODS = ["numpy", "pandas", "PIL", "openpyxl", "scipy", "matplotlib", "fitz", "pypdf", "docx", "yaml"]
CLI = ["pdftotext", "pdftoppm", "tesseract", "libreoffice", "soffice", "git", "unzip"]


def main():
    mods = {m: bool(importlib.util.find_spec(m)) for m in MODS}
    cli = {c: shutil.which(c) or "" for c in CLI}
    inp = Path("/input")
    files = []
    if inp.exists():
        for p in sorted(inp.rglob("*")):
            if p.is_file():
                files.append(str(p.relative_to(inp)))
    out = {
        "python": sys.version.split()[0],
        "cwd": os.getcwd(),
        "modules": mods,
        "cli": cli,
        "input_exists": inp.exists(),
        "input_file_count": len(files),
        "input_files": files[:80],
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    print("| python:", out["python"], "| offline stdlib pipeline: OK |")
    print("| pdf/ocr routes:", ", ".join(k for k, v in cli.items() if v) or "none found (use platform tools)")


if __name__ == "__main__":
    main()
