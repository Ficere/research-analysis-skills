#!/usr/bin/env python3
"""statlib.py — pure-stdlib statistics engine for the statistical-analysis skill.

Provides: data loading (CSV/TSV/JSON/JSONL/SQLite), type inference, descriptive statistics,
probability distributions (normal, t, chi-square, F) via incomplete beta/gamma functions,
assumption tests (D'Agostino-Pearson, Shapiro-Francia, Brown-Forsythe/Levene), inference
(Student/Welch t, paired t, one-way ANOVA, Mann-Whitney U, Wilcoxon signed-rank, Kruskal-Wallis,
Pearson/Spearman, chi-square, Fisher exact), effect sizes + confidence intervals (analytic and
fixed-seed bootstrap), multiple-comparison adjustments (Holm, BH), outlier/MAD helpers, SVG helpers.

No third-party packages and no network. All randomness is seeded and deterministic.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import random
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SEED = 20240101
Z_CRIT_95 = 1.959963984540054


# ------------------------------------------------------------------ IO helpers
def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def ensure_dir(p) -> None:
    Path(p).mkdir(parents=True, exist_ok=True)


def read_json(p, default=None):
    try:
        with open(p, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def write_json(p, obj) -> None:
    p = Path(p)
    if p.parent:
        p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
        f.write("\n")


def write_text(p, text: str) -> None:
    p = Path(p)
    if p.parent:
        p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        f.write(text)


def sha256_file(p) -> str:
    h = hashlib.sha256()
    try:
        with open(p, "rb") as f:
            for b in iter(lambda: f.read(65536), b""):
                h.update(b)
    except Exception:
        return ""
    return h.hexdigest()


def sha256_text(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8", "replace")).hexdigest()


# ------------------------------------------------------------------ math helpers
def safe_float(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        f = float(v)
        return f if math.isfinite(f) else None
    if isinstance(v, str):
        s = v.strip().replace(",", "")
        if not s:
            return None
        try:
            f = float(s)
            return f if math.isfinite(f) else None
        except ValueError:
            return None
    return None


def mean(xs):
    return sum(xs) / len(xs) if xs else None


def variance(xs, ddof=1):
    n = len(xs)
    if n <= ddof:
        return None
    m = mean(xs)
    return sum((x - m) ** 2 for x in xs) / (n - ddof)


def sd(xs, ddof=1):
    v = variance(xs, ddof)
    return math.sqrt(v) if v is not None else None


def quantile(xs, q):
    """Linear-interpolation quantile (numpy's default 'linear')."""
    if not xs:
        return None
    s = sorted(xs)
    n = len(s)
    if n == 1:
        return s[0]
    pos = (n - 1) * q
    lo = int(math.floor(pos))
    hi = int(math.ceil(pos))
    if lo == hi:
        return s[lo]
    return s[lo] + (s[hi] - s[lo]) * (pos - lo)


def median(xs):
    return quantile(xs, 0.5)


def skewness(xs):
    n = len(xs)
    if n < 3:
        return None
    m = mean(xs)
    m2 = sum((x - m) ** 2 for x in xs) / n
    m3 = sum((x - m) ** 3 for x in xs) / n
    if m2 <= 0:
        return None
    return m3 / (m2 ** 1.5)


def kurtosis_raw(xs):
    n = len(xs)
    if n < 4:
        return None
    m = mean(xs)
    m2 = sum((x - m) ** 2 for x in xs) / n
    m4 = sum((x - m) ** 4 for x in xs) / n
    if m2 <= 0:
        return None
    return m4 / (m2 ** 2)


def mad(xs):
    if not xs:
        return None
    med = median(xs)
    return median([abs(x - med) for x in xs])


def norm_pdf(x):
    return math.exp(-0.5 * x * x) / math.sqrt(2 * math.pi)


def norm_cdf(x):
    return 0.5 * (1.0 + math.erf(x / math.sqrt(2.0)))


def norm_sf(x):
    return 1.0 - norm_cdf(x)


def norm_ppf(p):
    """Acklam's inverse normal CDF approximation."""
    if p <= 0.0:
        return float("-inf")
    if p >= 1.0:
        return float("inf")
    a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02,
         1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00]
    b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02,
         6.680131188771972e+01, -1.328068155288572e+01]
    c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00,
         -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00]
    d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00,
         3.754408661907416e+00]
    pl = 0.02425
    if p < pl:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
               ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    if p > 1 - pl:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / \
               ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
    q = p - 0.5
    r = q * q
    return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / \
           (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)


# ------------------------------------------------------------------ incomplete beta/gamma
def _betacf(a, b, x):
    maxit = 300
    eps = 3e-14
    fpmin = 1e-300
    qab = a + b
    qap = a + 1.0
    qam = a - 1.0
    c = 1.0
    d = 1.0 - qab * x / qap
    if abs(d) < fpmin:
        d = fpmin
    d = 1.0 / d
    h = d
    for m in range(1, maxit + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        if abs(d) < fpmin:
            d = fpmin
        c = 1.0 + aa / c
        if abs(c) < fpmin:
            c = fpmin
        d = 1.0 / d
        del_ = d * c
        h *= del_
        if abs(del_ - 1.0) < eps:
            break
    return h


def betai(a, b, x):
    """Regularized incomplete beta I_x(a, b)."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    lbeta = math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
    bt = math.exp(a * math.log(x) + b * math.log(1.0 - x) - lbeta)
    if x < (a + 1.0) / (a + b + 2.0):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1.0 - x) / b


def _gser(a, x):
    """Series for regularized lower incomplete gamma P(a, x)."""
    if x <= 0:
        return 0.0
    gln = math.lgamma(a)
    ap = a
    s = 1.0 / a
    del_ = s
    for _ in range(500):
        ap += 1.0
        del_ *= x / ap
        s += del_
        if abs(del_) < abs(s) * 1e-15:
            break
    return s * math.exp(-x + a * math.log(x) - gln)


def _gcf(a, x):
    """Continued fraction for regularized upper incomplete gamma Q(a, x)."""
    gln = math.lgamma(a)
    b = x + 1.0 - a
    c = 1.0 / 1e-300
    d = 1.0 / b
    h = d
    for i in range(1, 500):
        an = -i * (i - a)
        b += 2.0
        d = an * d + b
        if abs(d) < 1e-300:
            d = 1e-300
        c = b + an / c
        if abs(c) < 1e-300:
            c = 1e-300
        d = 1.0 / d
        del_ = d * c
        h *= del_
        if abs(del_ - 1.0) < 1e-15:
            break
    return math.exp(-x + a * math.log(x) - gln) * h


def gamma_q(a, x):
    """Regularized upper incomplete gamma Q(a, x)."""
    if x <= 0:
        return 1.0
    if x < a + 1.0:
        return 1.0 - _gser(a, x)
    return _gcf(a, x)


def t_two_sided_p(t, df):
    if df <= 0:
        return None
    if t == 0:
        return 1.0
    x = df / (df + t * t)
    return betai(df / 2.0, 0.5, x)


def t_critical(alpha, df):
    """Two-sided critical t for given alpha (e.g. 0.05)."""
    target = alpha
    lo, hi = 0.0, 1.0
    while t_two_sided_p(hi, df) > target and hi < 1e6:
        hi *= 2
    for _ in range(200):
        mid = (lo + hi) / 2.0
        if t_two_sided_p(mid, df) > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def chi2_sf(x, df):
    if x <= 0:
        return 1.0
    if df <= 0:
        return None
    return gamma_q(df / 2.0, x / 2.0)


def f_sf(x, d1, d2):
    if x <= 0:
        return 1.0
    if d1 <= 0 or d2 <= 0:
        return None
    return betai(d2 / 2.0, d1 / 2.0, d2 / (d2 + d1 * x))


def p_to_str(p):
    if p is None:
        return "NA"
    if p < 0.001:
        return "<0.001"
    return "%.4f" % p


# ------------------------------------------------------------------ data loading
MISSING_TOKENS = {"", "na", "n/a", "nan", "null", "none", "?", "-", "--", ".", "#n/a", "missing", "unknown"}


def parse_value(raw, dtype):
    """Convert a raw cell to a typed value or None (missing). Returns (value, error)."""
    if raw is None:
        return None, None
    if isinstance(raw, bool):
        return raw, None
    if isinstance(raw, (int, float)):
        if isinstance(raw, float) and not math.isfinite(raw):
            return None, None
        return raw, None
    s = str(raw).strip()
    if s.lower() in MISSING_TOKENS:
        return None, None
    if dtype == "numeric":
        f = safe_float(s)
        if f is None:
            # tolerate unit suffixes like "12.3 mg"
            import re
            m = re.match(r"^([-+]?\d*\.?\d+(?:[eE][-+]?\d+)?)\s*([a-zA-Z%µμ]+)?$", s)
            if m:
                return float(m.group(1)), ("stripped_unit:" + m.group(2) if m.group(2) else None)
            return None, "not_numeric"
        return f, None
    if dtype == "date":
        return s, "date_as_string"
    return s, None


def infer_dtype(values):
    nonmissing = [v for v in values if v not in (None, "")]
    if not nonmissing:
        return "empty"
    numeric = 0
    for v in nonmissing:
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            numeric += 1
        elif isinstance(v, str) and safe_float(v.strip().replace(",", "")) is not None:
            numeric += 1
    if numeric >= 0.9 * len(nonmissing):
        return "numeric"
    uniq = {str(v) for v in nonmissing}
    if all(len(u) >= 8 and (u[:4].isdigit()) and ("-" in u or "/" in u) for u in list(uniq)[:20]):
        return "date"
    return "categorical"


def read_table(path: Path):
    """Read a CSV/TSV/JSON/JSONL file into {"columns": [...], "rows": [dict,...]}."""
    ext = path.suffix.lower()
    if ext in (".csv", ".tsv"):
        text = path.read_text(encoding="utf-8-sig", errors="replace")
        delim = "\t" if ext == ".tsv" or (text.count("\t") > text.count(",")) else ","
        reader = csv.DictReader(text.splitlines(), delimiter=delim)
        cols = [c.strip() for c in (reader.fieldnames or [])]
        rows = []
        for r in reader:
            rows.append({(k.strip() if k else k): v for k, v in r.items()})
        return {"columns": cols, "rows": rows}
    if ext in (".json",):
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        if isinstance(data, list) and data and isinstance(data[0], dict):
            cols = list(data[0].keys())
            for r in data[1:]:
                for k in r:
                    if k not in cols:
                        cols.append(k)
            return {"columns": cols, "rows": data}
        if isinstance(data, dict):
            for k in ("records", "rows", "data", "items"):
                if isinstance(data.get(k), list) and data[k] and isinstance(data[k][0], dict):
                    cols = list(data[k][0].keys())
                    for r in data[k][1:]:
                        for kk in r:
                            if kk not in cols:
                                cols.append(kk)
                    return {"columns": cols, "rows": data[k]}
            # column-oriented dict
            lists = {k: v for k, v in data.items() if isinstance(v, list)}
            if lists and len({len(v) for v in lists.values()}) == 1:
                n = len(next(iter(lists.values())))
                return {"columns": list(lists.keys()), "rows": [{k: lists[k][i] for k in lists} for i in range(n)]}
    if ext in (".jsonl", ".ndjson"):
        rows = []
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if line:
                try:
                    o = json.loads(line)
                    if isinstance(o, dict):
                        rows.append(o)
                except Exception:
                    continue
        cols = []
        for r in rows:
            for k in r:
                if k not in cols:
                    cols.append(k)
        return {"columns": cols, "rows": rows}
    raise ValueError("unsupported table extension: " + ext)


def read_sqlite(path: Path):
    """Read all user tables from an SQLite file. Returns {"tables": {name: {columns, rows}}, "schema": {...}}."""
    out = {"tables": {}, "schema": {}}
    con = sqlite3.connect("file:" + str(path) + "?mode=ro", uri=True)
    try:
        cur = con.cursor()
        cur.execute("SELECT name, sql FROM sqlite_master WHERE type IN ('table','view') AND name NOT LIKE 'sqlite_%'")
        for name, sql in cur.fetchall():
            out["schema"][name] = sql
            try:
                cur.execute('SELECT * FROM "%s"' % name.replace('"', '""'))
                cols = [d[0] for d in cur.description or []]
                rows = [dict(zip(cols, r)) for r in cur.fetchall()]
                out["tables"][name] = {"columns": cols, "rows": rows}
            except Exception as ex:  # noqa: BLE001
                out["tables"][name] = {"columns": [], "rows": [], "error": str(ex)[:200]}
    finally:
        con.close()
    return out


# ------------------------------------------------------------------ descriptive / cleaning helpers
def describe_numeric(xs):
    xs = [x for x in xs if x is not None]
    n = len(xs)
    if n == 0:
        return {"n": 0, "mean": None, "sd": None, "median": None, "q1": None, "q3": None,
                "iqr": None, "min": None, "max": None, "skewness": None, "kurtosis": None,
                "missing": None}
    s = sd(xs)
    q1 = quantile(xs, 0.25)
    q3 = quantile(xs, 0.75)
    return {
        "n": n, "mean": mean(xs), "sd": s, "se": (s / math.sqrt(n)) if s is not None and n > 0 else None,
        "median": median(xs), "q1": q1, "q3": q3, "iqr": (q3 - q1) if q1 is not None else None,
        "min": min(xs), "max": max(xs), "skewness": skewness(xs), "kurtosis_raw": kurtosis_raw(xs),
        "kurtosis_excess": (kurtosis_raw(xs) - 3.0) if kurtosis_raw(xs) is not None else None,
    }


def outliers_iqr(xs):
    xs = [x for x in xs if x is not None]
    if len(xs) < 4:
        return {"low": None, "high": None, "n": 0, "indices": []}
    q1, q3 = quantile(xs, 0.25), quantile(xs, 0.75)
    iqr = q3 - q1
    low, high = q1 - 1.5 * iqr, q3 + 1.5 * iqr
    idx = [i for i, x in enumerate(xs) if x < low or x > high]
    return {"low": low, "high": high, "n": len(idx), "indices": idx[:50]}


def outliers_mad(xs, threshold=3.5):
    xs = [x for x in xs if x is not None]
    med = median(xs) if xs else None
    m = mad(xs) if xs else None
    if med is None or not m:
        return {"n": 0, "indices": [], "threshold": threshold}
    idx = [i for i, x in enumerate(xs) if abs(0.6745 * (x - med) / m) > threshold]
    return {"n": len(idx), "indices": idx[:50], "threshold": threshold}


# ------------------------------------------------------------------ assumption tests
def dagostino_pearson(xs):
    """D'Agostino-Pearson omnibus test for normality (n >= 20 recommended)."""
    n = len(xs)
    if n < 8:
        return {"method": "D'Agostino-Pearson", "n": n, "statistic": None, "p": None,
                "note": "n<8: normality test not interpretable"}
    b1 = skewness(xs)
    b2 = kurtosis_raw(xs)
    if b1 is None or b2 is None:
        return {"method": "D'Agostino-Pearson", "n": n, "statistic": None, "p": None,
                "note": "constant data (zero variance)"}
    Y = b1 * math.sqrt((n + 1) * (n + 3) / (6.0 * (n - 2)))
    beta2 = 3.0 * (n * n + 27 * n - 70) * (n + 1) * (n + 3) / ((n - 2) * (n + 5) * (n + 7) * (n + 9))
    W2 = math.sqrt(2 * (beta2 - 1)) - 1
    W = math.sqrt(W2) if W2 > 0 else None
    if W is None or W2 <= 1:
        return {"method": "D'Agostino-Pearson", "n": n, "statistic": None, "p": None, "note": "n too small"}
    delta = 1.0 / math.sqrt(math.log(W))
    alpha = math.sqrt(2.0 / (W2 - 1))
    Z1 = delta * math.log(Y / alpha + math.sqrt((Y / alpha) ** 2 + 1))
    E = 3.0 * (n - 1) / (n + 1)
    var_b2 = 24.0 * n * (n - 2) * (n - 3) / ((n + 1) ** 2 * (n + 3) * (n + 5))
    if var_b2 <= 0:
        return {"method": "D'Agostino-Pearson", "n": n, "statistic": None, "p": None, "note": "n too small"}
    X = (b2 - E) / math.sqrt(var_b2)
    sqrt_b1 = 6.0 * (n * n - 5 * n + 2) / ((n + 7.0) * (n + 9)) * math.sqrt(
        6.0 * (n + 3) * (n + 5) / (n * (n - 2) * (n - 3)))
    A = 6.0 + 8.0 / sqrt_b1 * (2.0 / sqrt_b1 + math.sqrt(1 + 4.0 / (sqrt_b1 * sqrt_b1)))
    term = (1.0 - 2.0 / (9.0 * A)) / (1.0 + X * math.sqrt(2.0 / (A - 4.0)))
    if term <= 0:
        Z2 = 0.0
    else:
        Z2 = ((1.0 - 2.0 / (9.0 * A)) - term ** (1.0 / 3.0)) / math.sqrt(2.0 / (9.0 * A))
    K2 = Z1 * Z1 + Z2 * Z2
    return {"method": "D'Agostino-Pearson", "n": n, "statistic": K2, "skewness": b1,
            "kurtosis": b2, "z_skew": Z1, "z_kurt": Z2, "p": chi2_sf(K2, 2)}


def shapiro_francia(xs):
    """Shapiro-Francia normality test (normal-scores correlation) with Royston (1993) p approximation."""
    n = len(xs)
    if n < 5:
        return {"method": "Shapiro-Francia", "n": n, "statistic": None, "p": None,
                "note": "n<5: normality test not interpretable"}
    s = sorted(xs)
    m = mean(s)
    ss = sum((x - m) ** 2 for x in s)
    if ss <= 0:
        return {"method": "Shapiro-Francia", "n": n, "statistic": None, "p": None, "note": "constant data"}
    a = [norm_ppf((i + 1 - 0.375) / (n + 0.25)) for i in range(n)]
    a2 = sum(x * x for x in a)
    w = (sum(ai * xi for ai, xi in zip(a, s)) ** 2) / (a2 * ss)
    ln = math.log(n)
    if n <= 50:
        mu = -1.2725 + 1.0521 * ln
        sigma = 1.0308 - 0.26758 * ln
    else:
        mu = -1.5861 - 0.31082 * ln - 0.083751 * ln ** 2 + 0.0038915 * ln ** 3
        sigma = math.exp(-0.4803 - 0.082676 * ln + 0.0030302 * ln ** 2)
    if w >= 1.0:
        z = float("inf")
    elif w <= 0:
        z = float("-inf")
    else:
        z = (math.log(1.0 - w) - mu) / sigma
    p = norm_sf(z) if z != float("-inf") else 1.0
    return {"method": "Shapiro-Francia", "n": n, "statistic": w, "p": p, "z": z if math.isfinite(z) else 99.0}


def normality_test(xs, alpha=0.05):
    xs = [x for x in xs if x is not None]
    n = len(xs)
    if n < 8:
        r = shapiro_francia(xs)
        if r["p"] is None:
            return {"method": r["method"], "n": n, "statistic": None, "p": None, "passed": None,
                    "note": "n<5: not interpretable; nonparametric test recommended"}
        return {"method": r["method"], "n": n, "statistic": r["statistic"], "p": r["p"],
                "passed": r["p"] > alpha, "note": "small sample (n<20): Shapiro-Francia primary"}
    if n < 20:
        r = shapiro_francia(xs)
        d = dagostino_pearson(xs)
        return {"method": r["method"], "n": n, "statistic": r["statistic"], "p": r["p"],
                "passed": (r["p"] > alpha) if r["p"] is not None else None,
                "secondary": {"method": d["method"], "statistic": d["statistic"], "p": d["p"]},
                "note": "small sample (n<20): Shapiro-Francia primary"}
    d = dagostino_pearson(xs)
    sf = shapiro_francia(xs)
    return {"method": d["method"], "n": n, "statistic": d["statistic"], "p": d["p"],
            "passed": (d["p"] > alpha) if d["p"] is not None else None,
            "secondary": {"method": sf["method"], "statistic": sf["statistic"], "p": sf["p"]},
            "note": "n>=20: D'Agostino-Pearson primary; Shapiro-Francia recorded as secondary"}


def anova_f(groups):
    """One-way ANOVA F test on groups (list of lists). Returns dict with SS/MS/F/p and effect sizes."""
    groups = [g for g in groups if g]
    k = len(groups)
    n = sum(len(g) for g in groups)
    if k < 2 or n <= k:
        return {"valid": False, "reason": "not enough groups or observations"}
    grand = sum(sum(g) for g in groups) / n
    ssb = sum(len(g) * (mean(g) - grand) ** 2 for g in groups)
    ssw = sum(sum((x - mean(g)) ** 2 for x in g) for g in groups)
    sst = ssb + ssw
    df1, df2 = k - 1, n - k
    if ssw <= 0:
        return {"valid": False, "reason": "zero within-group variance"}
    msb, msw = ssb / df1, ssw / df2
    f = msb / msw
    p = f_sf(f, df1, df2)
    eta2 = ssb / sst if sst > 0 else None
    omega2 = (ssb - df1 * msw) / (sst + msw) if (sst + msw) > 0 else None
    return {"valid": True, "n": n, "k": k, "df1": df1, "df2": df2, "F": f, "p": p,
            "ss_between": ssb, "ss_within": ssw, "ss_total": sst, "ms_between": msb, "ms_within": msw,
            "eta_squared": eta2, "omega_squared": omega2}


def levene_brown_forsythe(groups):
    """Brown-Forsythe test (ANOVA on |x - group median|). Tests equality of variances."""
    groups = [g for g in groups if len(g) >= 2]
    if len(groups) < 2:
        return {"valid": False, "reason": "need >=2 groups with >=2 observations"}
    z = [[abs(x - median(g)) for x in g] for g in groups]
    r = anova_f(z)
    if not r.get("valid"):
        return {"valid": False, "reason": r.get("reason")}
    return {"valid": True, "F": r["F"], "df1": r["df1"], "df2": r["df2"], "p": r["p"],
            "method": "Brown-Forsythe (Levene on medians)"}


# ------------------------------------------------------------------ two-group tests
def _group_stats(xs):
    xs = [x for x in xs if x is not None]
    return {"n": len(xs), "mean": mean(xs), "sd": sd(xs), "median": median(xs), "q1": quantile(xs, 0.25),
            "q3": quantile(xs, 0.75)}


def t_test_independent(a, b, welch=False, alpha=0.05):
    a = [x for x in a if x is not None]
    b = [x for x in b if x is not None]
    n1, n2 = len(a), len(b)
    if n1 < 2 or n2 < 2:
        return {"valid": False, "reason": "each group needs >=2 observations"}
    m1, m2 = mean(a), mean(b)
    v1, v2 = variance(a), variance(b)
    diff = m1 - m2
    if welch:
        se = math.sqrt(v1 / n1 + v2 / n2)
        df = (v1 / n1 + v2 / n2) ** 2 / (((v1 / n1) ** 2) / (n1 - 1) + ((v2 / n2) ** 2) / (n2 - 1))
        method = "Welch t-test"
    else:
        df = n1 + n2 - 2
        sp2 = ((n1 - 1) * v1 + (n2 - 1) * v2) / df
        se = math.sqrt(sp2 * (1.0 / n1 + 1.0 / n2))
        method = "Student t-test"
    if se <= 0:
        return {"valid": False, "reason": "zero standard error (constant groups)"}
    t = diff / se
    p = t_two_sided_p(t, df)
    tc = t_critical(alpha, df)
    return {"valid": True, "method": method, "n1": n1, "n2": n2, "mean1": m1, "mean2": m2,
            "sd1": math.sqrt(v1), "sd2": math.sqrt(v2), "diff": diff, "se": se, "t": t, "df": df,
            "p": p, "alpha": alpha, "ci": [diff - tc * se, diff + tc * se], "t_crit": tc,
            "welch": bool(welch)}


def paired_t(diffs, alpha=0.05):
    diffs = [x for x in diffs if x is not None]
    n = len(diffs)
    if n < 2:
        return {"valid": False, "reason": "need >=2 paired differences"}
    m, s = mean(diffs), sd(diffs)
    if s is None or s <= 0:
        return {"valid": False, "reason": "zero variance of differences"}
    se = s / math.sqrt(n)
    t = m / se
    df = n - 1
    p = t_two_sided_p(t, df)
    tc = t_critical(alpha, df)
    d = m / s
    return {"valid": True, "method": "Paired t-test", "n": n, "mean_diff": m, "sd_diff": s, "se": se,
            "t": t, "df": df, "p": p, "alpha": alpha, "ci": [m - tc * se, m + tc * se],
            "cohens_dz": d, "t_crit": tc}


def ranks_avg(xs):
    """Average ranks (1-based)."""
    idx = sorted(range(len(xs)), key=lambda i: xs[i])
    ranks = [0.0] * len(xs)
    i = 0
    while i < len(idx):
        j = i
        while j + 1 < len(idx) and xs[idx[j + 1]] == xs[idx[i]]:
            j += 1
        avg = (i + j) / 2.0 + 1.0
        for k in range(i, j + 1):
            ranks[idx[k]] = avg
        i = j + 1
    return ranks


def tie_correction(ranks):
    from collections import Counter
    c = Counter(ranks)
    n = len(ranks)
    if n < 2:
        return 1.0
    s = sum(t ** 3 - t for t in c.values() if t > 1)
    denom = n ** 3 - n
    return (1.0 - s / denom) if denom > 0 else 1.0


def mann_whitney(a, b, alpha=0.05):
    a = [x for x in a if x is not None]
    b = [x for x in b if x is not None]
    n1, n2 = len(a), len(b)
    if n1 < 2 or n2 < 2:
        return {"valid": False, "reason": "each group needs >=2 observations"}
    allv = a + b
    r = ranks_avg(allv)
    R1 = sum(r[:n1])
    U1 = R1 - n1 * (n1 + 1) / 2.0
    U2 = n1 * n2 - U1
    n = n1 + n2
    mu = n1 * n2 / 2.0
    tie = tie_correction(r)
    sigma = math.sqrt(n1 * n2 * (n + 1) / 12.0 * tie)
    if sigma <= 0:
        return {"valid": False, "reason": "zero variance (all values tied)"}
    # normal approximation with continuity correction, two-sided
    z = (U1 - mu + (0.5 if U1 < mu else -0.5)) / sigma
    p = 2.0 * norm_sf(abs(z))
    r_rb = 2.0 * U1 / (n1 * n2) - 1.0  # rank-biserial correlation
    return {"valid": True, "method": "Mann-Whitney U test (normal approximation, tie-corrected, continuity corrected)",
            "n1": n1, "n2": n2, "mean1": mean(a), "mean2": mean(b), "median1": median(a), "median2": median(b),
            "U1": U1, "U2": U2, "U_min": min(U1, U2), "z": z, "p": p, "alpha": alpha,
            "rank_biserial": r_rb, "sigma": sigma}


def wilcoxon_signed_rank(diffs, alpha=0.05):
    d = [x for x in diffs if x is not None]
    d = [x for x in d if x != 0]
    n = len(d)
    if n < 2:
        return {"valid": False, "reason": "need >=2 non-zero paired differences"}
    absd = [abs(x) for x in d]
    r = ranks_avg(absd)
    w_plus = sum(ri for ri, x in zip(r, d) if x > 0)
    w_minus = sum(ri for ri, x in zip(r, d) if x < 0)
    mu = n * (n + 1) / 4.0
    tie = tie_correction(r)
    sigma = math.sqrt(n * (n + 1) * (2 * n + 1) / 24.0 * tie)
    if sigma <= 0:
        return {"valid": False, "reason": "zero variance"}
    z = (w_plus - mu + (0.5 if w_plus < mu else -0.5)) / sigma
    p = 2.0 * norm_sf(abs(z))
    r_rb = (w_plus - w_minus) / (w_plus + w_minus) if (w_plus + w_minus) > 0 else 0.0
    return {"valid": True, "method": "Wilcoxon signed-rank test (normal approximation, tie-corrected)",
            "n": n, "W_plus": w_plus, "W_minus": w_minus, "z": z, "p": p, "alpha": alpha,
            "rank_biserial": r_rb, "median_diff": median(d)}


def kruskal_wallis(groups, alpha=0.05):
    groups = [g for g in groups if len(g) > 0]
    k = len(groups)
    n = sum(len(g) for g in groups)
    if k < 2 or n <= k:
        return {"valid": False, "reason": "not enough groups or observations"}
    allv = [x for g in groups for x in g]
    r = ranks_avg(allv)
    pos = 0
    H = 0.0
    for g in groups:
        rg = r[pos:pos + len(g)]
        pos += len(g)
        H += sum(rg) ** 2 / len(g)
    H = 12.0 / (n * (n + 1)) * H - 3.0 * (n + 1)
    tie = tie_correction(r)
    if tie > 0:
        H /= tie
    p = chi2_sf(H, k - 1)
    epsilon2 = H / (n - 1) if n > 1 else None
    return {"valid": True, "method": "Kruskal-Wallis H test (tie-corrected)", "n": n, "k": k,
            "H": H, "df": k - 1, "p": p, "alpha": alpha, "epsilon_squared": epsilon2}


def chi_square_assoc(table, alpha=0.05):
    """table: list of rows, each a list of counts. Returns chi-square, p, Cramér's V, expected checks."""
    rows = [r for r in table if sum(r) > 0]
    table = rows
    r, c = len(table), len(table[0]) if table else 0
    if r < 2 or c < 2:
        return {"valid": False, "reason": "contingency table needs >=2 rows and >=2 columns"}
    n = sum(sum(row) for row in table)
    row_tot = [sum(row) for row in table]
    col_tot = [sum(table[i][j] for i in range(r)) for j in range(c)]
    expected = [[row_tot[i] * col_tot[j] / n for j in range(c)] for i in range(r)]
    chi2 = sum((table[i][j] - expected[i][j]) ** 2 / expected[i][j]
               for i in range(r) for j in range(c) if expected[i][j] > 0)
    df = (r - 1) * (c - 1)
    p = chi2_sf(chi2, df)
    v = math.sqrt(chi2 / (n * min(r - 1, c - 1))) if n and min(r - 1, c - 1) > 0 else None
    min_exp = min(min(row) for row in expected)
    low_cells = sum(1 for i in range(r) for j in range(c) if expected[i][j] < 5)
    return {"valid": True, "method": "Chi-square test of independence", "n": n, "rows": r, "cols": c,
            "chi2": chi2, "df": df, "p": p, "alpha": alpha, "cramers_v": v,
            "min_expected": min_exp, "cells_expected_lt5": low_cells,
            "expected_lt5_share": low_cells / float(r * c), "expected": expected}


def fisher_exact_2x2(a, b, c, d, alpha=0.05):
    """Two-sided Fisher exact test for [[a, b], [c, d]]."""
    if min(a, b, c, d) < 0:
        return {"valid": False, "reason": "negative counts"}
    r1, r2 = a + b, c + d
    c1, c2 = a + c, b + d
    n = r1 + r2
    if n == 0:
        return {"valid": False, "reason": "empty table"}

    def log_comb(nn, kk):
        return math.lgamma(nn + 1) - math.lgamma(kk + 1) - math.lgamma(nn - kk + 1)

    def prob(x):
        return math.exp(log_comb(r1, x) + log_comb(r2, c1 - x) - log_comb(n, c1))

    lo = max(0, c1 - r2)
    hi = min(r1, c1)
    p_obs = prob(a)
    p_two = sum(prob(x) for x in range(lo, hi + 1) if prob(x) <= p_obs + 1e-12)
    p_two = min(1.0, p_two)
    or_ = (a * d) / (b * c) if b > 0 and c > 0 else float("inf") if a * d > 0 else 0.0
    return {"valid": True, "method": "Fisher exact test (two-sided)", "n": n, "table": [[a, b], [c, d]],
            "p": p_two, "alpha": alpha, "odds_ratio": or_}


def pearson(a, b, alpha=0.05):
    pairs = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    n = len(pairs)
    if n < 3:
        return {"valid": False, "reason": "need >=3 complete pairs"}
    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]
    mx, my = mean(xs), mean(ys)
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    sxy = sum((x - mx) * (y - my) for x, y in pairs)
    if sxx <= 0 or syy <= 0:
        return {"valid": False, "reason": "zero variance in one variable"}
    r = sxy / math.sqrt(sxx * syy)
    r = max(-1.0, min(1.0, r))
    if abs(r) >= 1.0:
        p, t = 0.0, float("inf")
    else:
        t = r * math.sqrt((n - 2) / (1 - r * r))
        p = t_two_sided_p(t, n - 2)
    z = math.atanh(max(-0.999999, min(0.999999, r)))
    se = 1.0 / math.sqrt(max(1, n - 3))
    zc = norm_ppf(1 - alpha / 2)
    return {"valid": True, "method": "Pearson correlation", "n": n, "r": r, "r_squared": r * r,
            "t": t, "df": n - 2, "p": p, "alpha": alpha,
            "ci": [math.tanh(z - zc * se), math.tanh(z + zc * se)]}


def spearman(a, b, alpha=0.05):
    pairs = [(x, y) for x, y in zip(a, b) if x is not None and y is not None]
    n = len(pairs)
    if n < 3:
        return {"valid": False, "reason": "need >=3 complete pairs"}
    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]
    rx, ry = ranks_avg(xs), ranks_avg(ys)
    mx, my = mean(rx), mean(ry)
    sxx = sum((x - mx) ** 2 for x in rx)
    syy = sum((y - my) ** 2 for y in ry)
    sxy = sum((x - mx) * (y - my) for x, y in zip(rx, ry))
    if sxx <= 0 or syy <= 0:
        return {"valid": False, "reason": "zero variance in rank"}
    rho = sxy / math.sqrt(sxx * syy)
    rho = max(-1.0, min(1.0, rho))
    if abs(rho) >= 1.0:
        p, t = 0.0, float("inf")
    else:
        t = rho * math.sqrt((n - 2) / (1 - rho * rho))
        p = t_two_sided_p(t, n - 2)
    z = math.atanh(max(-0.999999, min(0.999999, rho)))
    se = 1.0 / math.sqrt(max(1, n - 3))
    zc = norm_ppf(1 - alpha / 2)
    return {"valid": True, "method": "Spearman rank correlation", "n": n, "rho": rho, "t": t,
            "df": n - 2, "p": p, "alpha": alpha, "ci": [math.tanh(z - zc * se), math.tanh(z + zc * se)]}


# ------------------------------------------------------------------ effect sizes & bootstrap
def cohens_d(a, b):
    a = [x for x in a if x is not None]
    b = [x for x in b if x is not None]
    n1, n2 = len(a), len(b)
    if n1 < 2 or n2 < 2:
        return None
    v1, v2 = variance(a), variance(b)
    sp2 = ((n1 - 1) * v1 + (n2 - 1) * v2) / (n1 + n2 - 2)
    if sp2 <= 0:
        return None
    d = (mean(a) - mean(b)) / math.sqrt(sp2)
    j = 1.0 - 3.0 / (4.0 * (n1 + n2) - 9.0) if (4.0 * (n1 + n2) - 9.0) > 0 else 1.0
    return {"cohens_d": d, "hedges_g": d * j, "j": j, "pooled_sd": math.sqrt(sp2)}


def bootstrap_ci(fn, n_boot=1000, seed=SEED, alpha=0.05):
    """Percentile bootstrap CI using fn() that returns a scalar; fn uses its own RNG seeded per call."""
    vals = []
    for _ in range(n_boot):
        v = fn()
        if v is not None and math.isfinite(v):
            vals.append(v)
    if len(vals) < max(10, n_boot // 10):
        return [None, None]
    vals.sort()
    lo = quantile(vals, alpha / 2)
    hi = quantile(vals, 1 - alpha / 2)
    return [lo, hi]


def bootstrap_d_ci(a, b, n_boot=1000, seed=SEED, alpha=0.05):
    a = [x for x in a if x is not None]
    b = [x for x in b if x is not None]
    if len(a) < 3 or len(b) < 3:
        return [None, None]
    rng = random.Random(seed)

    def one():
        sa = [a[rng.randrange(len(a))] for _ in range(len(a))]
        sb = [b[rng.randrange(len(b))] for _ in range(len(b))]
        r = cohens_d(sa, sb)
        return r["hedges_g"] if r else None

    return bootstrap_ci(one, n_boot=n_boot, seed=seed, alpha=alpha)


def bootstrap_eta_ci(groups, n_boot=1000, seed=SEED, alpha=0.05):
    if sum(len(g) for g in groups) < 10:
        return [None, None]
    rng = random.Random(seed)

    def one():
        sg = [[g[rng.randrange(len(g))] for _ in range(len(g))] for g in groups]
        r = anova_f(sg)
        return r.get("eta_squared") if r.get("valid") else None

    return bootstrap_ci(one, n_boot=n_boot, seed=seed, alpha=alpha)


def bootstrap_rankbiserial_ci(a, b, n_boot=1000, seed=SEED, alpha=0.05):
    a = [x for x in a if x is not None]
    b = [x for x in b if x is not None]
    if len(a) < 3 or len(b) < 3:
        return [None, None]
    rng = random.Random(seed)

    def one():
        sa = [a[rng.randrange(len(a))] for _ in range(len(a))]
        sb = [b[rng.randrange(len(b))] for _ in range(len(b))]
        r = mann_whitney(sa, sb)
        return r.get("rank_biserial") if r.get("valid") else None

    return bootstrap_ci(one, n_boot=n_boot, seed=seed, alpha=alpha)


def bootstrap_spearman_ci(xs, ys, n_boot=1000, seed=SEED, alpha=0.05):
    pairs = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    if len(pairs) < 6:
        return [None, None]
    rng = random.Random(seed)

    def one():
        sp = [pairs[rng.randrange(len(pairs))] for _ in range(len(pairs))]
        r = spearman([p[0] for p in sp], [p[1] for p in sp])
        return r.get("rho") if r.get("valid") else None

    return bootstrap_ci(one, n_boot=n_boot, seed=seed, alpha=alpha)


def bootstrap_cramers_v_ci(table, n_boot=1000, seed=SEED, alpha=0.05):
    rows = [list(r) for r in table if sum(r) > 0]
    if not rows:
        return [None, None]
    flat = []
    for i, r in enumerate(rows):
        for j, cnt in enumerate(r):
            flat.extend([(i, j)] * int(cnt))
    if len(flat) < 10:
        return [None, None]
    rng = random.Random(seed)

    def one():
        sample = [flat[rng.randrange(len(flat))] for _ in range(len(flat))]
        nr, nc = len(rows), len(rows[0])
        tab = [[0] * nc for _ in range(nr)]
        for i, j in sample:
            tab[i][j] += 1
        res = chi_square_assoc(tab)
        return res.get("cramers_v") if res.get("valid") else None

    return bootstrap_ci(one, n_boot=n_boot, seed=seed, alpha=alpha)


# ------------------------------------------------------------------ multiplicity
def adjust_pvalues(pvals, method="holm"):
    """Return adjusted p-values (same order). Supports holm and bh."""
    idx = [i for i, p in enumerate(pvals) if p is not None]
    if not idx:
        return [None] * len(pvals)
    m = len(idx)
    out = [None] * len(pvals)
    order = sorted(idx, key=lambda i: pvals[i])
    if method == "holm":
        running = 0.0
        for rank, i in enumerate(order):
            adj = min(1.0, (m - rank) * pvals[i])
            running = max(running, adj)
            out[i] = running
    elif method == "bh":
        running = 1.0
        for rank in range(m - 1, -1, -1):
            i = order[rank]
            adj = min(1.0, pvals[i] * m / (rank + 1))
            running = min(running, adj)
            out[i] = running
    else:
        for i in idx:
            out[i] = pvals[i]
    return out


def p_adjusted(pvals, alpha=0.05):
    holm = adjust_pvalues(pvals, "holm")
    bh = adjust_pvalues(pvals, "bh")
    return {"holm": holm, "bh": bh}


def magnitude_label(value, name, df=None):
    """Cohen-style benchmark labels; returns (label, thresholds_note)."""
    if value is None:
        return None, ""
    v = abs(value)
    if name in ("cohens_d", "hedges_g", "cohens_dz"):
        label = "small" if v < 0.2 else ("medium" if v < 0.5 else ("large" if v < 0.8 else "very large"))
        return label, "Cohen: 0.2 small, 0.5 medium, 0.8 large"
    if name in ("r", "rho", "cramers_v", "rank_biserial"):
        label = "negligible" if v < 0.1 else ("small" if v < 0.3 else ("medium" if v < 0.5 else "large"))
        return label, "Cohen: 0.1 small, 0.3 medium, 0.5 large (Cramér's V thresholds depend on df)"
    if name in ("eta_squared", "epsilon_squared"):
        label = "negligible" if v < 0.01 else ("small" if v < 0.06 else ("medium" if v < 0.14 else "large"))
        return label, "Cohen: 0.01 small, 0.06 medium, 0.14 large"
    if name == "omega_squared":
        label = "negligible" if v < 0.01 else ("small" if v < 0.06 else ("medium" if v < 0.14 else "large"))
        return label, "Cohen: 0.01 small, 0.06 medium, 0.14 large"
    return None, ""


# ------------------------------------------------------------------ SVG helpers
def svg_escape(s) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def svg_document(width, height, body, title="") -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" '
        'font-family="Helvetica, Arial, sans-serif" role="img" aria-label="%s">\n'
        '<rect x="0" y="0" width="%d" height="%d" fill="#ffffff"/>\n'
        '<text x="24" y="30" font-size="18" font-weight="bold" fill="#1f2937">%s</text>\n%s\n</svg>\n'
        % (width, height, width, height, svg_escape(title), width, height, svg_escape(title), body))


def fmt(v, nd=3):
    if v is None:
        return "NA"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if abs(v) < 1e-4 and v != 0:
            return "%.2e" % v
        return ("%." + str(nd) + "f") % v
    return str(v)


def as_list(v) -> list:
    if v is None:
        return []
    if isinstance(v, list):
        return v
    return [v]
