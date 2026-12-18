#!/usr/bin/env python3
"""Deterministic profiling of all extracted tables → facts with source locators.

Computes (stdlib only):
  * summaries (n, mean, SD, median, IQR, CV, min/max), missingness, units
  * robust outliers (modified z, MAD; IQR fence) with row locators
  * trends over an index/time/x column (Theil-Sen slope, Spearman rho, OLS R²),
    plateau and saturation detection
  * one change point (CUSUM-style split, effect size)
  * group summaries + between-group effects (batch / sample / channel / well)
  * control-vs-treatment contrasts when control-like labels exist
  * linear calibration (slope, R², residuals, LOD) when a dose/conc column exists
  * long-format multi-series (id × index × value, e.g. many traces): per-series
    slope / outlier rate, and series-level anomaly ranking
  * JSON scalar metrics (split/estimator comparisons etc.)

Outputs <work>/facts.json {"facts":[...]}, <work>/analysis.json (index),
<work>/anomalies.json, <work>/trends.json, <work>/cause_candidates.json.

No causal claim is fabricated here: cause_candidates are evidence-linked
hypotheses for the Agent to accept/reject in interpretation.json.
"""
from __future__ import annotations

import argparse
import math
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from commonlib import fmt, read_json, to_number, write_json, write_text  # noqa: E402

# --------------------------------------------------------------------------- stats
def mean(xs):
    return sum(xs) / len(xs) if xs else None


def sd(xs):
    n = len(xs)
    if n < 2:
        return None
    m = mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))


def quantile(sorted_xs, q):
    n = len(sorted_xs)
    if n == 0:
        return None
    if n == 1:
        return sorted_xs[0]
    pos = (n - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return sorted_xs[lo]
    return sorted_xs[lo] + (sorted_xs[hi] - sorted_xs[lo]) * (pos - lo)


def median(xs):
    return quantile(sorted(xs), 0.5)


def mad(xs):
    m = median(xs)
    return median([abs(x - m) for x in xs])


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            r[order[k]] = avg
        i = j + 1
    return r


def pearson(x, y):
    n = len(x)
    if n < 3:
        return None
    mx, my = mean(x), mean(y)
    sx = math.sqrt(sum((a - mx) ** 2 for a in x))
    sy = math.sqrt(sum((b - my) ** 2 for b in y))
    if sx == 0 or sy == 0:
        return None
    return sum((a - mx) * (b - my) for a, b in zip(x, y)) / (sx * sy)


def spearman(x, y):
    return pearson(ranks(x), ranks(y))


def ols(x, y):
    n = len(x)
    if n < 3:
        return None
    mx, my = mean(x), mean(y)
    sxx = sum((a - mx) ** 2 for a in x)
    if sxx == 0:
        return None
    slope = sum((a - mx) * (b - my) for a, b in zip(x, y)) / sxx
    intercept = my - slope * mx
    ss_tot = sum((b - my) ** 2 for b in y)
    ss_res = sum((b - (slope * a + intercept)) ** 2 for a, b in zip(x, y))
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else None
    resid_sd = math.sqrt(ss_res / max(1, n - 2))
    return {"slope": slope, "intercept": intercept, "r2": r2, "resid_sd": resid_sd,
            "ss_res": ss_res, "ss_tot": ss_tot}


def theil_sen(x, y):
    n = len(x)
    if n < 3:
        return None
    pairs = []
    if n <= 400:
        for i in range(n - 1):
            for j in range(i + 1, n):
                dx = x[j] - x[i]
                if dx != 0:
                    pairs.append((y[j] - y[i]) / dx)
    else:
        step = max(1, n // 200)
        idx = list(range(0, n, step))
        for ii in range(len(idx) - 1):
            for jj in range(ii + 1, min(len(idx), ii + 15)):
                i, j = idx[ii], idx[jj]
                dx = x[j] - x[i]
                if dx != 0:
                    pairs.append((y[j] - y[i]) / dx)
    return median(pairs) if pairs else None


def betacf(a, b, x):
    MAXIT = 200
    EPS = 3e-12
    FPMIN = 1e-300
    qab, qap, qam = a + b, a + 1, a - 1
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < FPMIN:
        d = FPMIN
    d = 1.0 / d
    h = d
    for m in range(1, MAXIT + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < FPMIN:
            d = FPMIN
        c = 1.0 + aa / c
        if abs(c) < FPMIN:
            c = FPMIN
        d = 1.0 / d
        de = d * c
        h *= de
        if abs(de - 1.0) < EPS:
            break
    return h


def betai(a, b, x):
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x))
    if x < (a + 1) / (a + b + 2):
        return bt * betacf(a, b, x) / a
    return 1.0 - bt * betacf(b, a, 1 - x) / b


def t_pvalue(t, df):
    if df <= 0:
        return None
    x = df / (df + t * t)
    p = betai(df / 2.0, 0.5, x)
    return p


def welch(a, b):
    if len(a) < 2 or len(b) < 2:
        return None
    ma, mb = mean(a), mean(b)
    va, vb = sd(a) ** 2, sd(b) ** 2
    se = math.sqrt(va / len(a) + vb / len(b))
    if se == 0:
        return None
    t = (ma - mb) / se
    df = (va / len(a) + vb / len(b)) ** 2 / (
        (va / len(a)) ** 2 / (len(a) - 1) + (vb / len(b)) ** 2 / (len(b) - 1)
    ) if (va > 0 or vb > 0) else 0
    p = t_pvalue(t, df) if df > 0 else None
    return {"t": t, "df": df, "p": p, "diff": ma - mb}


# --------------------------------------------------------------------------- names
UNIT_RE = re.compile(r"[\(\[\{]([^\(\)\[\]\{\}]{1,20})[\)\]\}]\s*$")
INDEX_HINT = re.compile(r"(^|[_ ])(time|t|cycle|cycles|sec|secs|second|seconds|min|mins|hour|hours|day|days|index|idx|iteration|iter|step|frame|x|wavelength|nm|temperature|temp|conc|concentration|dose|dilution|volume|position|dist|distance|angle|theta|freq|frequency|energy|mz|m/z)($|[_ ])", re.I)
GROUP_HINT = re.compile(r"(batch|sample|channel|well|plate|run|replicate|rep|repeat|donor|subject|group|condition|treatment|arm|site|instrument|device|operator|lot|series|trace|curve|id|specimen|animal|mouse|cell|line|strain)", re.I)
CONTROL_RE = re.compile(r"^(control|ctrl|blank|vehicle|untreated|mock|baseline|reference|ref|standard|negative|positive|placebo|sham|wt|wild[- ]?type)[ _-]?\d*$", re.I)
CONTROL_SUB = re.compile(r"(control|ctrl|blank|vehicle|untreated|mock|baseline|reference|standard|sham|placebo)", re.I)
CONC_RE = re.compile(r"(conc|concentration|dose|standard|amount|known|nominal|calib)", re.I)
TIME_HINT = re.compile(r"(^|[_ ])(time|t|cycle|cycles|sec|secs|second|seconds|min|mins|minute|minutes|hour|hours|day|days|index|idx|iteration|iter|step|frame|wavelength|nm|temperature|temp|position|distance|angle|theta|freq|frequency|energy|m/z|mz)($|[_ ])", re.I)


def unit_of(name):
    m = UNIT_RE.search(name)
    return m.group(1).strip() if m else ""


def base_name(name):
    return UNIT_RE.sub("", name).strip() or name


def col_values(rows, j):
    out = []
    for i, r in enumerate(rows):
        vals = r["values"] if isinstance(r, dict) else r
        raw = vals[j] if j < len(vals) else ""
        out.append((i, r.get("__row__", i + 2) if isinstance(r, dict) else i + 2, raw, to_number(raw)))
    return out


# --------------------------------------------------------------------------- facts
class FactBook:
    def __init__(self):
        self.facts = []
        self._n = 0

    def add(self, ftype, metric, value=None, unit="", n=None, source=None, method="", note="", extra=None, statement=""):
        self._n += 1
        fid = f"F-{self._n:04d}"
        f = {
            "fact_id": fid, "type": ftype, "metric": metric, "value": value, "unit": unit,
            "n": n, "source": source or {}, "method": method, "note": note,
        }
        if statement:
            f["statement"] = statement
        if extra:
            f.update(extra)
        self.facts.append(f)
        return f


def src(file, sheet, column=None, rows=None, cell=None):
    d = {"file": file}
    if sheet:
        d["sheet"] = sheet
    if column is not None:
        d["column"] = column
    if rows:
        d["rows"] = rows
    if cell:
        d["cell"] = cell
    return d


def analyze_table(t, fb, trends, anomalies, causes):
    file, sheet, header, rows = t["file"], t.get("sheet", ""), t["header"], t["rows"]
    cols = t.get("columns", [])
    if not rows or not header:
        return
    numeric_cols_raw = [c["name"] for c in cols if c["numeric_ratio"] >= 0.6 and c["n_missing"] < max(1, int(0.5 * len(rows)))]
    text_cols = [c["name"] for c in cols if c["numeric_ratio"] < 0.6]
    name_to_idx = {h: j for j, h in enumerate(header)}
    # text columns with an index-like name and numeric prefixes (e.g. "Day 0", "0 s") become numeric indices
    for h in list(text_cols):
        if not INDEX_HINT.search(base_name(h)):
            continue
        j = name_to_idx[h]
        vals, ok = [], 0
        for r in rows:
            raw = str(r["values"][j]).strip()
            v = to_number(raw)
            if v is None:
                m = re.match(r"^\s*(-?\d+(?:\.\d+)?)", raw)
                v = float(m.group(1)) if m else None
            vals.append(v)
            ok += 1 if v is not None else 0
        if vals and ok >= 0.8 * len(vals):
            for r, v in zip(rows, vals):
                r["values"][name_to_idx[h]] = "" if v is None else str(v)
            if h not in numeric_cols_raw:
                numeric_cols_raw.append(h)
            if h in text_cols:
                text_cols.remove(h)
    # numeric identifier columns are grouping keys, not measures
    non_id_numeric = []
    for h in numeric_cols_raw:
        if GROUP_HINT.search(h) and not unit_of(h) and not INDEX_HINT.search(base_name(h)):
            continue
        non_id_numeric.append(h)
    # designate the table's primary index column: time-like first, then concentration/dose-like
    time_cols = [h for h in non_id_numeric if TIME_HINT.search(h)]
    conc_cols = [h for h in non_id_numeric if CONC_RE.search(h) and h not in time_cols and not unit_of(h).lower().startswith(("ug", "mg"))]
    idx_cols = time_cols[:1] + [c for c in conc_cols if c not in time_cols[:1]]
    primary_idx = time_cols[0] if time_cols else (conc_cols[0] if conc_cols else None)
    measures = [h for h in non_id_numeric if h not in time_cols]
    if primary_idx and primary_idx in measures:
        measures.remove(primary_idx)
    if not measures and non_id_numeric:
        measures = non_id_numeric[:]

    # ---- categorical / group columns
    group_cols, id_cols = [], []
    for h in text_cols:
        j = name_to_idx[h]
        vals = [str(r["values"][j]).strip() for r in rows if str(r["values"][j]).strip() != ""]
        uniq = sorted(set(vals))
        counts = {u: vals.count(u) for u in uniq}
        if 2 <= len(uniq) <= 30 and max(counts.values()) >= 2:
            group_cols.append((h, uniq))
        elif 2 <= len(uniq) <= 30 and not any(x in h.lower() for x in ("condition", "group", "treatment", "batch", "sample", "species", "class", "label")):
            # one-row-per-label identifier (e.g. sample_id): usable as id for long format only
            id_cols.append((h, uniq))
        elif 30 < len(uniq) <= 2000:
            id_cols.append((h, uniq))

    fb.add("table", f"{file}#{sheet or 'row'} shape", value=None, n=len(rows), source=src(file, sheet),
           method="row/column count", note=f"{len(header)} cols: {', '.join(header[:12])}; primary index: {primary_idx or 'none detected'}")
    n_ids = max([len(u) for _h, u in id_cols], default=0)
    long_format = bool(id_cols and time_cols and n_ids >= 8 and len(rows) >= 1.5 * n_ids)

    def x_for(h):
        """Index column to use as x for a measure column."""
        if h in conc_cols:
            return time_cols[0] if time_cols else None
        if primary_idx and primary_idx != h:
            return primary_idx
        return None

    # ---- per numeric column summaries
    series = {}
    for h in non_id_numeric:
        j = name_to_idx[h]
        pairs = col_values(rows, j)
        data = [(i, rnum, raw, v) for i, rnum, raw, v in pairs if v is not None]
        if not data:
            continue
        xs = [d[3] for d in data]
        series[h] = data
        n = len(xs)
        unit = unit_of(h)
        srt = sorted(xs)
        q1, q3 = quantile(srt, 0.25), quantile(srt, 0.75)
        m, s = mean(xs), sd(xs)
        md, mad_v = median(xs), mad(xs)
        fb.add("summary", f"{base_name(h)} summary", value=m, unit=unit, n=n,
               source=src(file, sheet, h), method="mean/SD/median/IQR/MAD",
               note=f"median={fmt(md)}, SD={fmt(s)}, CV={fmt(100 * s / m) + '%' if s and m else 'NA'}, min={fmt(min(xs))}, q1={fmt(q1)}, q3={fmt(q3)}, max={fmt(max(xs))}, missing={len(rows) - n}")
        if len(rows) - n > 0:
            fb.add("quality", f"{base_name(h)} missing cells", value=len(rows) - n, n=len(rows),
                   source=src(file, sheet, h), method="blank/non-numeric count",
                   note="missing or non-numeric cells are excluded from numeric summaries")
        if h in measures:
            repeated = n - len(set(xs))
            if n >= 5 and repeated >= max(3, 0.3 * n) and not INDEX_HINT.search(base_name(h)):
                fb.add("quality", f"{base_name(h)} repeated values", value=repeated, n=n,
                       source=src(file, sheet, h), method="duplicate value count",
                       note="many repeated readings — possible rounding, clipping, saturation or digitisation limit")
        if h not in measures:
            continue

        # ---- index / trend fit (needed for detrended outlier detection)
        xcol = x_for(h)
        xvals = yvals = None
        idx_name = None
        rnums = []
        if long_format:
            pass
        elif xcol:
            jx = name_to_idx[xcol]
            xmap = {rnum: v for _i, rnum, _raw, v in col_values(rows, jx) if v is not None}
            xy = [(xmap[rnum], v, rnum) for _i, rnum, _raw, v in data if rnum in xmap]
            xy.sort(key=lambda d: (d[0], d[2]))
            if len(xy) >= 5 and len(set(x for x, _y, _r in xy)) >= 4 and not long_format:
                xvals = [x for x, _y, _r in xy]
                yvals = [y for _x, y, _r in xy]
                rnums = [r for _x, _y, r in xy]
                idx_name = xcol
        if xvals is None and not long_format and (str(file).lower().endswith(".mat") or (len(measures) == 1 and not group_cols)):
            if len(data) >= 5:
                xvals = list(range(1, len(data) + 1))
                yvals = [d[3] for d in data]
                rnums = [d[1] for d in data]
                idx_name = "row order (assumed acquisition order — confirm against source)"
        fit_slope = fit_int = None
        if xvals and len(xvals) >= 5:
            fit_slope = theil_sen(xvals, yvals)
            if fit_slope is not None:
                fit_int = median([y - fit_slope * x for x, y in zip(xvals, yvals)])

        # ---- outliers on residuals when a trend/index exists, else on raw values
        out = []
        if xvals and fit_slope is not None and len(xvals) >= 5:
            resid = [y - (fit_slope * x + fit_int) for x, y in zip(xvals, yvals)]
            rmed, rmad = median(resid), mad(resid)
            if rmad and rmad > 0:
                for x, y, rn, rv in zip(xvals, yvals, rnums, resid):
                    z = 0.6745 * (rv - rmed) / rmad
                    if abs(z) > 3.5:
                        out.append({"row": rn, "value": y, "x": x, "z": z})
                rule = "residual modified z (|z|>3.5) after Theil-Sen fit"
            else:
                rule = "IQR fence on residuals (MAD=0)"
                sres = sorted(resid)
                q1r, q3r = quantile(sres, 0.25), quantile(sres, 0.75)
                iqr = q3r - q1r
                for x, y, rn, rv in zip(xvals, yvals, rnums, resid):
                    if iqr > 0 and (rv < q1r - 1.5 * iqr or rv > q3r + 1.5 * iqr):
                        out.append({"row": rn, "value": y, "x": x, "z": None})
        else:
            if mad_v and mad_v > 0:
                for i, rnum, raw, v in data:
                    z = 0.6745 * (v - md) / mad_v
                    if abs(z) > 3.5:
                        out.append({"row": rnum, "value": v, "z": z})
                rule = "modified z = 0.6745*(x-median)/MAD, |z|>3.5 (raw values)"
            else:
                iqr = q3 - q1
                lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
                for i, rnum, raw, v in data:
                    if v < lo or v > hi:
                        out.append({"row": rnum, "value": v, "z": None})
                rule = "IQR fence [Q1-1.5IQR, Q3+1.5IQR] (raw values)"
        if out:
            worst = max(out, key=lambda d: abs(d.get("z") or 0) or abs(d["value"] - md))
            fb.add("anomaly", f"{base_name(h)} point outliers", value=len(out), unit="points", n=n,
                   source=src(file, sheet, h), method=rule,
                   note=f"worst row {worst['row']} value {fmt(worst['value'])} (median {fmt(md)}); rows: {', '.join(str(o['row']) for o in out[:20])}",
                   extra={"rows": [o["row"] for o in out[:50]]})
            anomalies.append({
                "dimension": "row", "object": f"{file}#{sheet or 'row'}!{base_name(h)}",
                "metric": base_name(h), "unit": unit, "rule": rule,
                "threshold": "3.5 (modified z)" if mad_v and mad_v > 0 and not (xvals and fit_slope is not None) else ("3.5 (residual modified z)" if xvals and fit_slope is not None else "1.5*IQR"),
                "count": len(out), "worst": {"row": worst["row"], "value": worst["value"], "z": worst.get("z")},
                "rows": [o["row"] for o in out[:50]],
                "contamination": round(len(out) / n, 4),
                "note": "point-level robust outlier; confirm with instrument/QC log before attributing a cause",
            })

        if xvals and len(xvals) >= 5:
            ts = fit_slope
            fit = ols(xvals, yvals)
            rho = spearman(xvals, yvals)
            r2 = fit["r2"] if fit else None
            total_change = yvals[-1] - yvals[0]
            change_pct = (total_change / yvals[0] * 100) if yvals[0] not in (0, None) else None
            direction = "increasing" if (ts or 0) > 0 else ("decreasing" if (ts or 0) < 0 else "flat")
            strength = "strong" if rho is not None and abs(rho) >= 0.7 else ("moderate" if rho is not None and abs(rho) >= 0.4 else "weak")
            if rho is not None and abs(rho) < 0.2:
                direction, strength = "no monotonic trend", "negligible"
            ymin, ymax = min(yvals), max(yvals)
            rng = ymax - ymin
            note = (f"x={idx_name}, n={len(xvals)}, Theil-Sen slope={fmt(ts)}, Spearman rho={fmt(rho)}, "
                    f"OLS R2={fmt(r2)}, first={fmt(yvals[0])}, last={fmt(yvals[-1])}, change={fmt(total_change)}"
                    + (f" ({fmt(change_pct)}%)" if change_pct is not None else ""))
            plateau = False
            if rng > 0 and len(yvals) >= 9:
                w = max(3, len(yvals) // 5)
                roll = [abs(yvals[i + w - 1] - yvals[i]) / rng for i in range(0, len(yvals) - w + 1)]
                plateau = max(roll) < 0.1
                note += f", plateau={'yes' if plateau else 'no'}"
            sat = rng == 0 or (sum(1 for v in yvals if abs(v - ymax) / (rng or 1) < 1e-9) >= max(3, 0.1 * len(yvals)) and rng > 0)
            fb.add("trend", f"{base_name(h)} vs {base_name(idx_name)}", value=ts, unit=f"{unit}/{unit_of(idx_name) or 'step'}" if unit else "", n=len(xvals),
                   source=src(file, sheet, f"{h} vs {idx_name}"), method="Theil-Sen slope, Spearman rho, OLS",
                   note=note + (", max value repeated >=10% of points (possible saturation/clipping)" if sat else ""),
                   extra={"direction": direction, "strength": strength, "spearman_rho": rho, "ols_r2": r2,
                          "first": yvals[0], "last": yvals[-1], "change_pct": change_pct,
                          "plateau": plateau, "saturation_suspect": bool(sat), "x_column": xcol or "row_order"})
            trends.append({"file": file, "sheet": sheet, "column": h, "x": xcol or "row_order",
                           "n": len(xvals), "slope": ts, "rho": rho, "r2": r2,
                           "first": yvals[0], "last": yvals[-1], "change_pct": change_pct,
                           "direction": direction, "strength": strength,
                           "plateau": plateau, "saturation_suspect": bool(sat)})
            if len(yvals) >= 10:
                cp = changepoint(xvals, yvals)
                if cp:
                    fb.add("change_point", f"{base_name(h)} change point", value=cp["x"], unit=unit_of(idx_name),
                           source=src(file, sheet, h), method="max standardized mean shift over candidate splits",
                           note=(f"split at {idx_name}={fmt(cp['x'])}: mean before={fmt(cp['before'])} (n={cp['n1']}), "
                                 f"after={fmt(cp['after'])} (n={cp['n2']}), shift={fmt(cp['delta'])}, "
                                 f"Cohen d={fmt(cp['d'])}; confirm with refresh/reagent change log"),
                           extra=cp)

        # ---- group summaries + group-wise trends
        for gh, uniq in ([] if long_format else group_cols):
            jg = name_to_idx[gh]
            grouped = {}
            for i, rnum, raw, v in data:
                g = str(rows[i]["values"][jg]).strip()
                if g == "":
                    continue
                grouped.setdefault(g, []).append((rnum, v))
            if len(grouped) < 2:
                continue
            stats = []
            for g, gv in grouped.items():
                vs = [v for _r, v in gv]
                if not vs:
                    continue
                stats.append({"group": g, "n": len(vs), "mean": mean(vs), "sd": sd(vs), "median": median(vs),
                              "cv": (sd(vs) / mean(vs)) if sd(vs) and mean(vs) else None,
                              "min": min(vs), "max": max(vs)})
            stats.sort(key=lambda d: d["mean"])
            if len(stats) < 2:
                continue
            top, bot = stats[-1], stats[0]
            pooled = pooled_sd([[v for _r, v in grouped[s["group"]]] for s in stats if len(grouped[s["group"]]) > 1])
            eff = (top["mean"] - bot["mean"]) / pooled if pooled else None
            note = (f"groups={len(stats)} ({', '.join(s['group'] + ':' + str(s['n']) for s in stats[:10])}"
                    + (f", …+{len(stats)-10}" if len(stats) > 10 else "") + f"); low={bot['group']} mean={fmt(bot['mean'])}, "
                    f"high={top['group']} mean={fmt(top['mean'])}, difference={fmt(top['mean']-bot['mean'])}, standardized={fmt(eff)}")
            fb.add("group", f"{base_name(h)} by {base_name(gh)}", value=top["mean"] - bot["mean"], unit=unit, n=sum(s["n"] for s in stats),
                   source=src(file, sheet, f"{h} grouped by {gh}"), method="per-group mean/SD, pooled SD, max-min effect",
                   note=note, extra={"groups": stats[:60], "effect": eff})
            gm = median([s["mean"] for s in stats])
            for s in stats:
                ws = s["sd"] if s["sd"] and s["sd"] > 0 else pooled
                if ws and ws > 0 and abs(s["mean"] - gm) / ws > 3 and s["n"] >= 2:
                    anomalies.append({
                        "dimension": "group", "object": f"{file}#{sheet or 'row'}!{base_name(h)}/{gh}={s['group']}",
                        "metric": base_name(h), "unit": unit, "rule": "group mean deviates from median group mean by >3 within-group SD",
                        "threshold": 3, "count": 1,
                        "worst": {"row": None, "value": s["mean"], "z": (s["mean"] - gm) / ws},
                        "contamination": 1.0 / len(stats),
                        "note": f"group {gh}={s['group']} mean={fmt(s['mean'])}, SD={fmt(s['sd'])}, n={s['n']}; global group median={fmt(gm)}",
                    })
            # control contrast (prefer true control over blank)
            ctrl_groups = [s for s in stats if CONTROL_RE.match(str(s["group"]).strip()) or CONTROL_SUB.search(str(s["group"]))]
            if ctrl_groups:
                ctrl_groups.sort(key=lambda s: (0 if re.search(r"control|vehicle|untreated|mock|baseline|reference", str(s["group"]), re.I) else 1, s["group"]))
                cg = ctrl_groups[0]
                cvals = [v for _r, v in grouped[cg["group"]]]
                for s in stats:
                    if s["group"] == cg["group"]:
                        continue
                    w = welch([v for _r, v in grouped[s["group"]]], cvals)
                    if w:
                        fb.add("control", f"{base_name(h)} {gh}={s['group']} vs control ({cg['group']})", value=w["diff"], unit=unit,
                               n=s["n"] + cg["n"], source=src(file, sheet, f"{h} vs {gh}"),
                               method="Welch two-sample t (unequal variance)",
                               note=(f"control={cg['group']} n={cg['n']} mean={fmt(cg['mean'])} SD={fmt(cg['sd'])}; "
                                     f"group mean={fmt(s['mean'])} SD={fmt(s['sd'])}; diff={fmt(w['diff'])}, t={fmt(w['t'])}, "
                                     f"df={fmt(w['df'])}, p={fmt(w['p']) if w['p'] is not None else 'NA'}"
                                     + ("; p<0.05 (screening only — check design/replicates)" if w["p"] is not None and w["p"] < 0.05 else "")))
            # cell-level anomalies: group mean at a given index vs other groups at the same index
            if xcol and xcol != gh and len(grouped) >= 2 and not long_format:
                xmap_c = {rnum: v for _i, rnum, _raw, v in col_values(rows, name_to_idx[xcol]) if v is not None}
                cells = {}
                for g, gv in grouped.items():
                    for rnum, v in gv:
                        xv3 = xmap_c.get(rnum)
                        if xv3 is not None:
                            cells.setdefault((g, xv3), []).append(v)
                by_x = {}
                for (g, xv3), vs in cells.items():
                    by_x.setdefault(xv3, {})[g] = vs
                ss_c, df_c = 0.0, 0
                for vs in cells.values():
                    if len(vs) > 1:
                        mc = mean(vs)
                        ss_c += sum((v - mc) ** 2 for v in vs)
                        df_c += len(vs) - 1
                within = math.sqrt(ss_c / df_c) if df_c > 0 else None
                if not within:
                    within = pooled
                for xv3, gcells in by_x.items():
                    if len(gcells) < 2 or not within or within <= 0:
                        continue
                    means = {g: mean(vs) for g, vs in gcells.items() if vs}
                    mm = median(list(means.values()))
                    for g, mv in means.items():
                        dev = mv - mm
                        zc = dev / within
                        if abs(zc) > 3.0:
                            n_cell = len(gcells[g])
                            anomalies.append({
                                "dimension": "group",
                                "object": f"{file}#{sheet or 'row'}!{base_name(h)}/{gh}={g}@{xcol}={fmt(xv3)}",
                                "metric": base_name(h), "unit": unit,
                                "rule": f"cell mean deviates from the median of other {gh} groups at the same {xcol} by >3 pooled within-group SD",
                                "threshold": 3, "count": 1,
                                "worst": {"row": None, "value": mv, "z": zc},
                                "contamination": 1.0 / max(1, len(gcells)),
                                "note": f"{gh}={g} at {xcol}={fmt(xv3)}: mean={fmt(mv)} (n={n_cell}) vs median of other groups={fmt(mm)}, pooled SD={fmt(within)}, z={fmt(zc, 2)}",
                            })
                if anomalies and anomalies[-1]["metric"] == base_name(h):
                    last = anomalies[-1]
                    if "cell mean deviates" in str(last.get("rule", "")):
                        fb.add("anomaly", f"{base_name(h)} group-by-index cell anomaly", value=1, unit="cell", n=len(by_x),
                               source=src(file, sheet, f"{h} by {gh} over {xcol}"),
                               method="cell mean vs median of groups at the same index, >3 pooled within-group SD",
                               note=last["note"])
            # group-wise trend slopes (does the effect differ by batch/group?)
            if xcol and xcol != gh and len(grouped) >= 2 and max(len(v) for v in grouped.values()) >= 4:
                gslopes = []
                xmap_all = {rnum: v for _i, rnum, _raw, v in col_values(rows, name_to_idx[xcol]) if v is not None}
                for g, gv in grouped.items():
                    pts = []
                    for rnum, v in gv:
                        xv2 = xmap_all.get(rnum)
                        if xv2 is not None:
                            pts.append((xv2, v))
                    pts.sort()
                    if len(pts) >= 4 and len(set(p[0] for p in pts)) >= 3:
                        sl = theil_sen([p[0] for p in pts], [p[1] for p in pts])
                        if sl is not None:
                            gslopes.append({"group": g, "n": len(pts), "slope": sl})
                if len(gslopes) >= 2:
                    sls = [d["slope"] for d in gslopes]
                    msl, ssl = mean(sls), sd(sls)
                    gmin, gmax = min(gslopes, key=lambda d: d["slope"]), max(gslopes, key=lambda d: d["slope"])
                    fb.add("group_trend", f"{base_name(h)} slope by {base_name(gh)}", value=gmax["slope"] - gmin["slope"],
                           unit=f"{unit}/{unit_of(xcol) or 'step'}" if unit else "", n=sum(d["n"] for d in gslopes),
                           source=src(file, sheet, f"{h} by {gh} over {xcol}"),
                           method="per-group Theil-Sen slope; spread across groups",
                           note=(f"group slopes: " + ", ".join(f"{d['group']}={fmt(d['slope'])} (n={d['n']})" for d in gslopes[:12])
                                 + f"; min={gmin['group']}, max={gmax['group']}, difference={fmt(gmax['slope']-gmin['slope'])}, SD={fmt(ssl)}"),
                           extra={"group_slopes": gslopes[:60], "slope_sd": ssl, "mean_slope": msl})
                    if ssl and ssl > 0:
                        for d in gslopes:
                            z = (d["slope"] - msl) / ssl
                            if len(gslopes) >= 4 and abs(z) > 3.5:
                                anomalies.append({
                                    "dimension": "group", "object": f"{file}#{sheet or 'row'}!{base_name(h)}/{gh}={d['group']}",
                                    "metric": base_name(h), "unit": unit,
                                    "rule": "group trend slope deviates from mean group slope by >3.5 SD",
                                    "threshold": 3.5, "count": 1,
                                    "worst": {"row": None, "value": d["slope"], "z": z},
                                    "contamination": 1.0 / len(gslopes),
                                    "note": f"group {gh}={d['group']} slope={fmt(d['slope'])} vs mean {fmt(msl)} (z={fmt(z, 2)}, n={d['n']})",
                                })
        # ---- calibration
        for xh in conc_cols:
            if xh == h:
                continue
            jx = name_to_idx[xh]
            xm = {rnum: v for _i, rnum, _raw, v in col_values(rows, jx) if v is not None}
            xy = [(xm[rnum], v) for _i, rnum, _raw, v in data if rnum in xm]
            if len(xy) >= 4 and len(set(x for x, _ in xy)) >= 3:
                fit = ols([x for x, _ in xy], [y for _, y in xy])
                if fit and fit["slope"] not in (0, None):
                    lod = 3.3 * fit["resid_sd"] / abs(fit["slope"]) if fit["resid_sd"] else None
                    fb.add("calibration", f"{base_name(h)} linear fit vs {base_name(xh)}", value=fit["slope"], unit=f"{unit}/{unit_of(xh) or 'x'}",
                           n=len(xy), source=src(file, sheet, f"{h} vs {xh}"),
                           method="OLS, residual SD, LOD=3.3*s_resid/slope",
                           note=f"slope={fmt(fit['slope'])}, intercept={fmt(fit['intercept'])}, R2={fmt(fit['r2'])}, residual SD={fmt(fit['resid_sd'])}, LOD={fmt(lod)}",
                           extra={"intercept": fit["intercept"], "r2": fit["r2"], "resid_sd": fit["resid_sd"], "lod": lod})

    # long series detection
    if id_cols and non_id_numeric:
        analyze_long_series(t, fb, trends, anomalies, causes, [(h, len(u)) for h, u in id_cols])
    # ---- quality: duplicate rows
    seen = {}
    for r in rows:
        key = tuple(r["values"])
        seen[key] = seen.get(key, 0) + 1
    dups = sum(v - 1 for v in seen.values() if v > 1)
    if dups:
        fb.add("quality", f"{file}#{sheet or 'row'} duplicate rows", value=dups, n=len(rows),
               source=src(file, sheet), method="exact row match",
               note="identical rows may be copied data or genuine repeats — verify against raw instrument export")


def _x_of_row(rows, jx, rnum):
    for r in rows:
        if r.get("__row__") == rnum:
            return to_number(r["values"][jx])
    return None


def _row_for_x(data, xvals, x, y):
    """Find the original row number whose (x, y) matches."""
    for (i, rnum, raw, v), xv in zip(data, xvals):
        if xv == x and v == y:
            return rnum
    return None


def index_like_table(rows, numeric_cols, name_to_idx):
    """Fallback: a table of a single numeric measure across ordered rows is a series."""
    return len(numeric_cols) >= 1 and len(rows) >= 8


def pooled_sd(groups):
    ss, df = 0.0, 0
    for g in groups:
        if len(g) > 1:
            m = mean(g)
            ss += sum((x - m) ** 2 for x in g)
            df += len(g) - 1
    return math.sqrt(ss / df) if df > 0 else None


def changepoint(x, y):
    n = len(y)
    if n < 10:
        return None
    best = None
    lo, hi = max(3, n // 10), n - max(3, n // 10)
    for k in range(lo, hi + 1):
        a, b = y[:k], y[k:]
        pa = pooled_sd([a, b])
        if not pa or pa == 0:
            continue
        d = (mean(b) - mean(a)) / pa
        score = abs(d) * math.sqrt(min(k, n - k))
        if best is None or score > best[0]:
            best = (score, k, d, a, b)
    if best is None:
        return None
    _s, k, d, a, b = best
    if abs(d) < 1.0:
        return None
    return {"index": k, "x": x[k], "before": mean(a), "after": mean(b), "delta": mean(b) - mean(a),
            "d": d, "n1": len(a), "n2": len(b)}


def analyze_long_series(t, fb, trends, anomalies, causes, id_candidates=None):
    """Long format: id column × ordered index × value column(s) (e.g. 197 traces)."""
    file, sheet, header, rows = t["file"], t.get("sheet", ""), t["header"], t["rows"]
    name_to_idx = {h: j for j, h in enumerate(header)}
    cols = t.get("columns", [])
    numeric_cols = [c["name"] for c in cols if c["numeric_ratio"] >= 0.6]
    text_cols = [c["name"] for c in cols if c["numeric_ratio"] < 0.6]
    # candidate id column: many distinct values, name hints id/trace/sample/curve
    if id_candidates is None:
        id_candidates = []
        for h in text_cols:
            j = name_to_idx[h]
            vals = set(str(r["values"][j]).strip() for r in rows if str(r["values"][j]).strip() != "")
            if 8 <= len(vals) <= 2000:
                id_candidates.append((h, len(vals)))
    id_candidates = [c for c in id_candidates if c[1] >= 8]
    if not id_candidates:
        return
    id_candidates.sort(key=lambda d: (0 if GROUP_HINT.search(d[0]) else 1, -d[1]))
    id_col = id_candidates[0][0]
    # index column: numeric, named time/index/cycle or equally spaced integer
    idx_candidates = [h for h in numeric_cols if INDEX_HINT.search(base_name(h)) or re.search(r"(time|cycle|sec|min|index|step|frame|x)", h, re.I)]
    if not idx_candidates:
        return
    idx_col = idx_candidates[0]
    value_cols = [h for h in numeric_cols if h not in (idx_col,)]
    if not value_cols:
        return
    jid, jidx = name_to_idx[id_col], name_to_idx[idx_col]
    ids = sorted(set(str(r["values"][jid]).strip() for r in rows if str(r["values"][jid]).strip() != ""))
    if not (8 <= len(ids) <= 2000):
        return
    for vh in value_cols[:4]:
        jv = name_to_idx[vh]
        per = {}
        for r in rows:
            g = str(r["values"][jid]).strip()
            x = to_number(r["values"][jidx])
            y = to_number(r["values"][jv])
            if g == "" or x is None or y is None:
                continue
            per.setdefault(g, []).append((x, y))
        if len(per) < 8:
            continue
        series = []
        for g, pts in per.items():
            pts.sort()
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            if len(ys) < 3:
                series.append({"id": g, "n": len(ys), "slope": None, "outliers": 0, "outlier_rate": 0.0,
                               "start": ys[0] if ys else None, "end": ys[-1] if ys else None, "range": (max(ys) - min(ys)) if ys else None,
                               "max_z": 0.0})
                continue
            ts = theil_sen(xs, ys)
            if ts is not None:
                inter = median([y - ts * x for x, y in zip(xs, ys)])
                resid = [y - (ts * x + inter) for x, y in zip(xs, ys)]
            else:
                resid = ys
            md, madv = median(resid), mad(resid)
            n_out = 0
            max_z = 0.0
            for rv in resid:
                if madv and madv > 0:
                    z = abs(0.6745 * (rv - md) / madv)
                    max_z = max(max_z, z)
                    if z > 3.5:
                        n_out += 1
                else:
                    if rv != md:
                        n_out += 1
            series.append({"id": g, "n": len(ys), "slope": ts, "outliers": n_out,
                           "outlier_rate": n_out / len(ys), "start": ys[0], "end": ys[-1],
                           "range": max(ys) - min(ys), "max_z": max_z})
        slopes = [s["slope"] for s in series if s["slope"] is not None]
        if not slopes:
            continue
        msl, ssl = mean(slopes), sd(slopes)
        med_sl = median(slopes)
        n_neg = sum(1 for x in slopes if x < 0)
        n_pos = sum(1 for x in slopes if x > 0)
        rates = [s["outlier_rate"] for s in series]
        unit = unit_of(vh)
        note = (f"{len(series)} series; median slope={fmt(med_sl)} {unit}/{unit_of(idx_col) or 'x'} "
                f"(IQR {fmt(quantile(sorted(slopes), 0.25))}..{fmt(quantile(sorted(slopes), 0.75))}), "
                f"negative slope={n_neg}, positive={n_pos}; outlier points total={sum(s['outliers'] for s in series)} "
                f"across {sum(1 for s in series if s['outliers'])} series; median outlier rate={fmt(median(rates) * 100)}%")
        fb.add("series_collection", f"{base_name(vh)} per {base_name(id_col)} (long format)", value=med_sl, unit=f"{unit}/{unit_of(idx_col) or 'x'}",
               n=len(series), source=src(file, sheet, f"{vh} per {id_col}"), method="per-series Theil-Sen slope + MAD outliers",
               note=note, extra={"n_series": len(series), "median_slope": med_sl, "slope_sd": ssl,
                                 "negative": n_neg, "positive": n_pos,
                                 "outlier_series": sum(1 for s in series if s["outliers"]),
                                 "median_outlier_rate": median(rates)})
        # series-level anomalies: slope z vs collection
        sl_mad = mad(slopes)
        if sl_mad and sl_mad > 0:
            flagged = []
            for s in series:
                if s["slope"] is None:
                    continue
                z = 0.6745 * (s["slope"] - median(slopes)) / sl_mad
                if abs(z) > 3.5:
                    flagged.append((abs(z), s, z))
            flagged.sort(reverse=True, key=lambda d: d[0])
            if flagged:
                fb.add("anomaly", f"{base_name(vh)} anomalous {base_name(id_col)} (slope)", value=len(flagged), unit="series", n=len(series),
                       source=src(file, sheet, f"{vh} per {id_col}"), method="modified z of per-series slope, |z|>3.5 (median/MAD scale)",
                       note="slope outliers: " + ", ".join(f"{s['id']} (slope {fmt(s['slope'])}, z {fmt(z, 2)})" for _, s, z in flagged[:12]),
                       extra={"series": [{"id": s["id"], "slope": s["slope"], "z": z} for _, s, z in flagged[:50]]})
                for _, s, z in flagged[:25]:
                    anomalies.append({
                        "dimension": "series", "object": f"{file}#{sheet or 'row'}!{base_name(id_col)}={s['id']}",
                        "metric": base_name(vh), "unit": unit,
                        "rule": "per-series slope modified z (median/MAD) >3.5",
                        "threshold": 3.5, "count": 1,
                        "worst": {"row": None, "value": s["slope"], "z": z},
                        "contamination": 1.0 / len(series),
                        "note": f"series {s['id']}: slope={fmt(s['slope'])}, start={fmt(s['start'])}, end={fmt(s['end'])}, point outliers={s['outliers']}/{s['n']}",
                    })
                    causes.append({
                        "hypothesis": f"{base_name(id_col)} {s['id']} follows a different trajectory than the rest",
                        "target": f"{base_name(id_col)}={s['id']}",
                        "support": f"per-series slope {fmt(s['slope'])} vs collection median {fmt(med_sl)} (modified z={fmt(z, 2)})",
                        "needs": "check sample/batch/channel mapping, instrument log and raw trace for this series",
                        "confidence": "candidate",
                    })
        # high-outlier series
        flagged_rate = [s for s in series if s["outliers"] >= max(2, math.floor(0.03 * s["n"]))]
        if flagged_rate:
            fb.add("anomaly", f"{base_name(vh)} {base_name(id_col)} with high outlier rate", value=len(flagged_rate), unit="series", n=len(series),
                   source=src(file, sheet, f"{vh} per {id_col}"), method="series with >=max(3,5%) robust outliers",
                   note="high-outlier series: " + ", ".join(f"{s['id']} ({s['outliers']}/{s['n']})" for s in sorted(flagged_rate, key=lambda d: -d["outliers"])[:12]),
                   extra={"series": [{"id": s["id"], "outliers": s["outliers"], "n": s["n"], "max_z": s["max_z"]} for s in flagged_rate[:50]]})
        trends.append({"file": file, "sheet": sheet, "column": vh, "x": idx_col, "long_format": True,
                       "id_column": id_col, "n_series": len(series), "median_slope": med_sl,
                       "negative": n_neg, "positive": n_pos,
                       "outlier_series": sum(1 for s in series if s["outliers"])})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    idx = read_json(work / "tables.json", default={"tables": [], "metrics": []})
    fb = FactBook()
    trends, anomalies, causes = [], [], []

    for meta in idx.get("tables", []):
        t = read_json(work / "tables" / f"{meta['id']}.json", default=None)
        if not t:
            continue
        try:
            analyze_table(t, fb, trends, anomalies, causes)
        except Exception as e:  # never lose the rest of the analysis
            fb.add("error", f"analysis failed for {meta['id']}", source=src(meta.get("file", ""), meta.get("sheet", "")),
                   note=f"{type(e).__name__}: {e}")

    # JSON metrics as facts (split/estimator comparisons, reported summary numbers)
    for m in idx.get("metrics", []):
        if m.get("kind") == "json_number":
            fb.add("metric", m["source"].split("#")[-1], value=m.get("value"),
                   source={"file": m["source"].split("#")[0], "json_path": m["source"].split("#")[-1]},
                   method="read from JSON as provided (not recomputed)",
                   note="value is as reported in the input JSON; do not treat as recomputed unless verified")
        elif m.get("kind") in ("extract_error", "unsupported_xls"):
            fb.add("quality", f"unreadable input {m.get('source')}", source={"file": m.get("source", "")},
                   note=m.get("note", ""))

    # hypothesis prompts from quality signals
    qual = [f for f in fb.facts if f["type"] == "quality"]
    if qual:
        causes.append({
            "hypothesis": "Data-quality artefact (missing / repeated / clipped values) rather than a biological or instrument effect",
            "target": "affected columns",
            "support": "; ".join(f["metric"] + ": " + f["note"] for f in qual[:6]),
            "needs": "inspect raw instrument files, digitisation/rounding settings and acquisition log",
            "confidence": "candidate",
        })
    if any(t.get("plateau") for t in trends):
        causes.append({
            "hypothesis": "Signal saturation / detection ceiling or plateau (assay or detector limit)",
            "target": "plateauing series",
            "support": "; ".join(f"{t['column']} in {t['file']} plateaus (n={t['n']})" for t in trends if t.get("plateau"))[:600],
            "needs": "check detector range, dilution, upper standard; re-run with extended range",
            "confidence": "candidate",
        })
    if any(t.get("saturation_suspect") for t in trends):
        causes.append({
            "hypothesis": "Value clipping / saturation (maximum repeated)",
            "target": "saturation-suspect series",
            "support": "; ".join(f"{t['column']} in {t['file']}" for t in trends if t.get("saturation_suspect"))[:600],
            "needs": "verify instrument upper limit / raw range and whether values were capped during export",
            "confidence": "candidate",
        })

    out = {
        "generated_by": "analyze.py",
        "n_facts": len(fb.facts),
        "facts": fb.facts,
        "counts": {},
    }
    for f in fb.facts:
        out["counts"][f["type"]] = out["counts"].get(f["type"], 0) + 1
    write_json(work / "facts.json", out)
    write_json(work / "analysis.json", {
        "generated_by": "analyze.py",
        "n_tables": len(idx.get("tables", [])),
        "n_facts": len(fb.facts),
        "counts": out["counts"],
        "tables": idx.get("tables", []),
    })
    write_json(work / "anomalies.json", {"anomalies": anomalies})
    write_json(work / "trends.json", {"trends": trends})
    write_json(work / "cause_candidates.json", {"candidates": causes})
    print(f"ANALYZE facts={len(fb.facts)} types={out['counts']} anomalies={len(anomalies)} trends={len(trends)} candidates={len(causes)}")


if __name__ == "__main__":
    main()
