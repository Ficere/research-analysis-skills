#!/usr/bin/env python3
"""Build the numeric fact ledger that the written Results & Discussion must cite.

Facts come from:
  * every numeric cell in the normalized tables (type=cell, with file#sheet!col+rN)
  * column summaries (mean, SD, n, median, min, max) — type=summary
  * group summaries (mean/SD/n per group) and between-group differences, percent
    change and Welch t-test p — type=group / test
  * trend facts when a time/dose index exists (first, last, change pct, slope)
  * numbers reported in JSON result files (type=metric, "as reported")
  * figure readings merged from work/figure_readings.json when present (type=figure_reading)

Writes <work>/facts.json {"facts":[...], "counts":{...}}.
Usage: python3 extract_facts.py --work /app/work
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commonlib import fmt, flatten_numbers, read_json, to_number, write_json  # noqa: E402

UNIT_RE = re.compile(r"[\(\[\{]([^\(\)\[\]\{\}]{1,20})[\)\]\}]\s*$")
ID_NAME = re.compile(r"(^|[_ ])(id|sample|rep|replicate|replicate_no|well|plate|row|index|no|number|run|split|fold|batch_id)($|[_ ])", re.I)
TIME_HINT = re.compile(r"(^|[_ ])(time|day|hour|min|sec|week|dose|conc|concentration|temp|age|cycle)($|[_ ])", re.I)
GROUP_HINT = re.compile(r"(species|group|condition|treatment|batch|category|class|type|genotype|arm|cohort|sex|dose_group)", re.I)


def unit_of(h):
    m = UNIT_RE.search(h)
    return m.group(1).strip() if m else ""


def base_name(h):
    return UNIT_RE.sub("", h).strip() or h


def mean(xs):
    return sum(xs) / len(xs) if xs else None


def sd(xs):
    n = len(xs)
    if n < 2:
        return None
    m = mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))


def quantile(sx, q):
    n = len(sx)
    if n == 0:
        return None
    if n == 1:
        return sx[0]
    pos = (n - 1) * q
    lo, hi = int(math.floor(pos)), int(math.ceil(pos))
    return sx[lo] if lo == hi else sx[lo] + (sx[hi] - sx[lo]) * (pos - lo)


def welch(a, b):
    if len(a) < 2 or len(b) < 2:
        return None
    va, vb = sd(a) ** 2, sd(b) ** 2
    se = math.sqrt(va / len(a) + vb / len(b))
    if se == 0:
        return None
    t = (mean(a) - mean(b)) / se
    df = (va / len(a) + vb / len(b)) ** 2 / ((va / len(a)) ** 2 / (len(a) - 1) + (vb / len(b)) ** 2 / (len(b) - 1)) if (va or vb) else 0
    # normal approximation is adequate for writing-support screening; exact t via incomplete beta not needed here
    p = math.erfc(abs(t) / math.sqrt(2)) if df > 0 else None
    return {"t": t, "df": df, "p": p}


class FB:
    def __init__(self, start=0):
        self.facts = []
        self.n = start

    def add(self, ftype, metric, value=None, unit="", n=None, source=None, method="", note="", extra=None):
        self.n += 1
        fid = f"F-{self.n:04d}"
        f = {"fact_id": fid, "type": ftype, "metric": metric, "value": value, "unit": unit, "n": n,
             "source": source or {}, "method": method, "note": note}
        if extra:
            f.update(extra)
        self.facts.append(f)
        return f


def src(file, sheet, col=None, row=None, rows=None, json_path=None, panel=None, label=None):
    d = {"file": file}
    if sheet:
        d["sheet"] = sheet
    if col is not None:
        d["col"] = col
    if row is not None:
        d["row"] = row
    if rows:
        d["rows"] = rows
    if json_path:
        d["json_path"] = json_path
    if panel:
        d["panel"] = panel
    if label:
        d["label"] = label
    return d


def process_table(t, fb):
    file, sheet, header, rows = t["file"], t.get("sheet", ""), t["header"], t["rows"]
    idx = {h: j for j, h in enumerate(header)}
    cols = t.get("columns", [])
    num_cols = [c["name"] for c in cols if c["numeric_ratio"] >= 0.6]
    text_cols = [c["name"] for c in cols if c["numeric_ratio"] < 0.6]
    # cell facts (cap per table)
    cell_cap = 2500
    count = 0
    for h in num_cols:
        j = idx[h]
        unit = unit_of(h)
        for r in rows:
            v = to_number(r["values"][j])
            if v is None:
                continue
            fb.add("cell", f"{base_name(h)} (row {r['__row__']})", value=v, unit=unit, n=1,
                   source=src(file, sheet, h, row=r["__row__"]), method="read from source cell",
                   note=f"raw cell {h} at row {r['__row__']}")
            count += 1
            if count >= cell_cap:
                break
        if count >= cell_cap:
            break
    # summaries and groups
    group_cols = []
    for h in text_cols:
        j = idx[h]
        uniq = sorted(set(str(r["values"][j]).strip() for r in rows if str(r["values"][j]).strip() != ""))
        if 2 <= len(uniq) <= 30:
            group_cols.append((h, uniq))
    time_cols = [h for h in num_cols if TIME_HINT.search(h) and not ID_NAME.search(h)]
    for h in num_cols:
        if ID_NAME.search(h) and not unit_of(h):
            continue
        j = idx[h]
        pairs = [(r["__row__"], to_number(r["values"][j])) for r in rows]
        data = [(rn, v) for rn, v in pairs if v is not None]
        if not data:
            continue
        vs = [v for _rn, v in data]
        unit = unit_of(h)
        rows_all = [rn for rn, _v in data]
        n = len(vs)
        m, s = mean(vs), sd(vs)
        sx = sorted(vs)
        fb.add("summary", f"{base_name(h)} mean", value=m, unit=unit, n=n, source=src(file, sheet, h, rows=rows_all),
               method="mean of all numeric cells", note=f"SD={fmt(s)}, median={fmt(quantile(sx, 0.5))}, min={fmt(sx[0])}, max={fmt(sx[-1])}")
        if s is not None:
            fb.add("summary", f"{base_name(h)} SD", value=s, unit=unit, n=n, source=src(file, sheet, h, rows=rows_all), method="sample SD (n-1)")
        fb.add("summary", f"{base_name(h)} n", value=n, unit="", n=n, source=src(file, sheet, h, rows=rows_all), method="non-missing numeric cells")
        fb.add("summary", f"{base_name(h)} min", value=sx[0], unit=unit, n=n, source=src(file, sheet, h, rows=rows_all), method="minimum")
        fb.add("summary", f"{base_name(h)} max", value=sx[-1], unit=unit, n=n, source=src(file, sheet, h, rows=rows_all), method="maximum")
        # group summaries
        for gh, uniq in group_cols:
            jg = idx[gh]
            groups = {}
            for r in rows:
                g = str(r["values"][jg]).strip()
                v = to_number(r["values"][j])
                if g == "" or v is None:
                    continue
                groups.setdefault(g, []).append((r["__row__"], v))
            if len(groups) < 2:
                continue
            stats = []
            for g, gv in groups.items():
                vals = [v for _rn, v in gv]
                gm, gs = mean(vals), sd(vals)
                stats.append({"group": g, "n": len(vals), "mean": gm, "sd": gs, "rows": [rn for rn, _v in gv]})
                fb.add("group", f"{base_name(h)} {gh}={g} mean", value=gm, unit=unit, n=len(vals),
                       source=src(file, sheet, h, rows=[rn for rn, _v in gv]),
                       method=f"mean within {gh}={g}", note=f"SD={fmt(gs)}, n={len(vals)}")
                if gs is not None:
                    fb.add("group", f"{base_name(h)} {gh}={g} SD", value=gs, unit=unit, n=len(vals),
                           source=src(file, sheet, h, rows=[rn for rn, _v in gv]), method=f"SD within {gh}={g}")
                fb.add("group", f"{base_name(h)} {gh}={g} n", value=len(vals), unit="", n=len(vals),
                       source=src(file, sheet, h, rows=[rn for rn, _v in gv]), method=f"count within {gh}={g}")
            stats.sort(key=lambda d: d["mean"])
            lo, hi = stats[0], stats[-1]
            fb.add("test", f"{base_name(h)} difference {hi['group']} minus {lo['group']}", value=hi["mean"] - lo["mean"], unit=unit,
                   n=hi["n"] + lo["n"], source=src(file, sheet, col=f"{h} grouped by {gh}"),
                   method="difference of group means", note=f"{hi['group']} ({fmt(hi['mean'])}) - {lo['group']} ({fmt(lo['mean'])})")
            if lo["mean"] not in (0, None):
                pct = (hi["mean"] - lo["mean"]) / lo["mean"] * 100
                fb.add("test", f"{base_name(h)} percent change {hi['group']} vs {lo['group']}", value=pct, unit="%",
                       n=hi["n"] + lo["n"], source=src(file, sheet, col=f"{h} grouped by {gh}"),
                       method="(high-low)/low*100", note=f"{fmt(pct)}% relative to {lo['group']}")
            w = welch([v for _rn, v in groups[hi["group"]]], [v for _rn, v in groups[lo["group"]]])
            if w and w["p"] is not None:
                fb.add("test", f"{base_name(h)} Welch p ({hi['group']} vs {lo['group']})", value=w["p"], unit="p",
                       n=hi["n"] + lo["n"], source=src(file, sheet, col=f"{h} grouped by {gh}"),
                       method="Welch t-test, unequal variance (p from normal approximation — screening)",
                       extra={"t": w["t"], "df": w["df"], "diff": hi["mean"] - lo["mean"]},
                       note=f"t={fmt(w['t'])}, df={fmt(w['df'])}, diff={fmt(hi['mean'] - lo['mean'])}; report as screening unless design supports inference")
        # trend vs time/dose
        xh = next((x for x in time_cols if x != h and x in idx), None)
        if xh and len(data) >= 5:
            jx = idx[xh]
            xmap = {r["__row__"]: to_number(r["values"][jx]) for r in rows}
            xy = sorted([(xmap[rn], v) for rn, v in data if xmap.get(rn) is not None])
            if len(xy) >= 5:
                xs = [p[0] for p in xy]
                ys = [p[1] for p in xy]
                mx, my = mean(xs), mean(ys)
                sxx = sum((x - mx) ** 2 for x in xs)
                if sxx > 0:
                    slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
                    fb.add("trend", f"{base_name(h)} vs {base_name(xh)} slope", value=slope, unit=f"{unit}/{unit_of(xh) or 'x'}", n=len(xs),
                           source=src(file, sheet, f"{h} vs {xh}"), method="OLS slope",
                           extra={"first": ys[0], "last": ys[-1]},
                           note=f"first={fmt(ys[0])} at {xh}={fmt(xs[0])}, last={fmt(ys[-1])} at {xh}={fmt(xs[-1])}")
                    if ys[0] not in (0, None):
                        fb.add("trend", f"{base_name(h)} percent change from first to last {xh}", value=(ys[-1] - ys[0]) / ys[0] * 100, unit="%",
                               n=len(xs), source=src(file, sheet, f"{h} vs {xh}"), method="(last-first)/first*100",
                               extra={"first": ys[0], "last": ys[-1]})
                    fb.add("trend", f"{base_name(h)} first value at {base_name(xh)}={fmt(xs[0])}", value=ys[0], unit=unit, n=1,
                           source=src(file, sheet, h), method="first value along index")
                    fb.add("trend", f"{base_name(h)} last value at {base_name(xh)}={fmt(xs[-1])}", value=ys[-1], unit=unit, n=1,
                           source=src(file, sheet, h), method="last value along index")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    idx = read_json(work / "tables.json", default={"tables": []}).get("tables", [])
    fb = FB()
    for meta in idx:
        t = read_json(work / "tables" / f"{meta['id']}.json", default=None)
        if not t:
            continue
        try:
            process_table(t, fb)
        except Exception as e:
            fb.add("error", f"fact extraction failed for {meta['id']}", source={"file": meta.get("file", "")}, note=f"{type(e).__name__}: {e}")
    # JSON scalar metrics (stats outputs, p-values, etc.) — reported values
    inv = read_json(work / "inventory.json", default={})
    seen_files = {(t.get("file"), t.get("sheet")) for t in idx}
    inp = Path(inv.get("input", "/input"))
    if inp.exists():
        for f in sorted(inp.rglob("*.json")):
            relp = str(f.relative_to(inp))
            if relp in {"case.json"} or relp.startswith("."):
                continue
            if any((relp, s) in seen_files for s in ("", "records", "series")) or any(t.get("file") == relp for t in idx):
                # the JSON was already turned into a table; skip its record numbers here unless it is a metrics dict
                obj = read_json(f, default=None)
                is_table_like = isinstance(obj, list) or (isinstance(obj, dict) and obj and all(isinstance(v, list) for v in obj.values()))
                if is_table_like:
                    continue
            obj = read_json(f, default=None)
            if obj is None:
                continue
            for path, val in flatten_numbers(obj):
                fb.add("metric", f"{path}", value=val, source={"file": relp, "json_path": path},
                       method="read from input JSON as reported (not recomputed)",
                       note="reported value; cite as reported in the input JSON")
    # figure readings (if ingested into work/figure_readings.json values)
    fr = read_json(work / "figure_readings.json", default={})
    for rd in fr.get("readings", []) or []:
        for i, v in enumerate(rd.get("value_readings", []) or []):
            val = to_number(v.get("value"))
            if val is None:
                continue
            fb.add("figure_reading", f"{rd.get('figure')} {rd.get('panel', '')} {v.get('label', '')}".strip(), value=val,
                   unit=v.get("unit", ""), n=v.get("n"),
                   source=src(rd.get("figure", ""), "", panel=rd.get("panel", ""), label=v.get("label", "")),
                   method=f"read from figure by {rd.get('source_tool', 'read_image/ocr')} ({rd.get('confidence', 'moderate')})",
                   note=v.get("where", ""))
    counts = {}
    for f in fb.facts:
        counts[f["type"]] = counts.get(f["type"], 0) + 1
    write_json(work / "facts.json", {"facts": fb.facts, "counts": counts})
    print(f"FACTS total={len(fb.facts)} counts={counts}")


if __name__ == "__main__":
    main()
