#!/usr/bin/env python3
"""probe_env.py — runtime facts + /input inventory (no network, writes only work/env.json)."""
from __future__ import annotations

import argparse
import os
import platform
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import statlib as S


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    a = ap.parse_args()
    inp = Path(a.input)
    files = []
    if inp.exists():
        for p in sorted(inp.rglob("*")):
            if p.is_file():
                files.append({"rel": str(p.relative_to(inp)), "bytes": p.stat().st_size,
                              "ext": p.suffix.lower()})
    optional = {}
    for mod in ("numpy", "pandas", "scipy", "sqlite3"):
        try:
            __import__(mod)
            optional[mod] = True
        except Exception:
            optional[mod] = False
    info = {"python": sys.version.split()[0], "implementation": platform.python_implementation(),
            "platform": platform.platform(), "engine": "statlib pure stdlib", "stdlib_only": True,
            "network_used": False, "optional_packages_available": optional,
            "input_dir": str(inp), "input_exists": inp.exists(), "n_input_files": len(files),
            "input_files": files, "work_dir": a.work, "output_dir": a.output,
            "write_work": os.access(Path(a.work).exists() and a.work or ".", os.W_OK)}
    S.ensure_dir(a.work)
    S.write_json(Path(a.work) / "env.json", info)
    print("ENV python=%s engine=statlib stdlib_only=True network_used=False" % info["python"])
    print("INPUT dir=%s files=%d" % (a.input, len(files)))
    for f in files:
        print("  - %s (%d bytes)" % (f["rel"], f["bytes"]))
    print("WORK dir=%s writable=%s" % (a.work, info["write_work"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
