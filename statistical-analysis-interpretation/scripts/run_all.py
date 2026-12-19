#!/usr/bin/env python3
"""run_all.py — run the full statistical-analysis workflow in order.

  probe_env -> read_case -> load_data -> make_plan -> clean_data -> analyze -> make_figures
            -> assemble_outputs -> validate_output

Exit code is non-zero only when validate_output fails. An empty/missing dataset does not crash:
assemble_outputs writes an honest failed deliverable.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

SD = Path(__file__).resolve().parent


def run(script, args):
    print("== %s" % script)
    return subprocess.call([sys.executable, str(SD / script)] + args)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--skip-validate", action="store_true")
    a = ap.parse_args()
    run("probe_env.py", ["--input", a.input, "--work", a.work, "--output", a.output])
    run("read_case.py", ["--input", a.input, "--work", a.work])
    run("load_data.py", ["--input", a.input, "--work", a.work])
    run("make_plan.py", ["--input", a.input, "--work", a.work])
    run("clean_data.py", ["--input", a.input, "--work", a.work])
    run("analyze.py", ["--input", a.input, "--work", a.work])
    run("make_figures.py", ["--work", a.work])
    run("assemble_outputs.py", ["--input", a.input, "--work", a.work, "--output", a.output])
    if a.skip_validate:
        return 0
    return run("validate_output.py", ["--input", a.input, "--work", a.work, "--output", a.output])


if __name__ == "__main__":
    sys.exit(main())
