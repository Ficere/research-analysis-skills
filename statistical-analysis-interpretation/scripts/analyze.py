#!/usr/bin/env python3
"""analyze.py — descriptive statistics, assumption checks, test selection, effect sizes, CIs,
multiple-comparison adjustment and result interpretation.

Reads work/dataset.json, work/analysis_plan.json, work/cleaning.json. Writes work/results.json.
Rules:
  * Test selection is driven by the data: normality (D'Agostino-Pearson n>=20, Shapiro-Francia n<20)
    and Brown-Forsythe variance homogeneity are checked before choosing Student t / Welch t / ANOVA;
    violated or small-sample assumptions switch to Mann-Whitney / Kruskal-Wallis / Spearman.
  * Every key estimate gets a confidence interval (analytic for mean differences / correlations,
    fixed-seed percentile bootstrap for standardized effect sizes).
  * Missing values are handled available-case per analysis; n used and dropped rows are reported.
  * Alpha, correction and seeds come from the plan; multiple primary tests are adjusted with Holm
    and Benjamini-Hochberg; post-hoc pairwise tests are adjusted within their own family.
  * No claim of causation; interpretations separate statistical significance from practical meaning.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import statlib as S

N_BOOT = 1000
SMALL_N = 8


def derived_seed(base, key):
    return int(base) + int(S.sha256_text(str(key))[:6], 16) % 100000


def mean_ci(xs, alpha):
    xs = [x for x in xs if x is not None]
    n = len(xs)
    if n < 2:
        return [None, None]
    sd = S.sd(xs)
    if sd is None:
        return [None, None]
    tc = S.t_critical(alpha, n - 1)
    m = S.mean(xs)
    se = sd / (n ** 0.5)
    return [m - tc * se, m + tc * se]


def gstats(xs, alpha):
    xs = [x for x in xs if x is not None]
    st = S.describe_numeric(xs)
    st["mean_ci"] = mean_ci(xs, alpha)
    return st


def norm_entry(label, xs, alpha):
    r = S.normality_test(xs, alpha)
    out = {"group": label, "n": r.get("n"), "method": r.get("method"), "statistic": r.get("statistic"),
           "p": r.get("p"), "passed": r.get("passed"), "note": r.get("note", "")}
    if r.get("secondary"):
        out["secondary"] = r["secondary"]
    return out


def all_normal(norm_list):
    """True only when every group has an interpretable normality test that passed."""
    if not norm_list:
        return False
    for n in norm_list:
        if n.get("passed") is not True:
            return False
    return True


def small_sample(groups):
    return any(len(g) < SMALL_N for g in groups)


def p_sentence(p):
    if p is None:
        return "p = NA"
    if p < 0.001:
        return "p < 0.001"
    return "p = %.4f" % p


def sig_text(p, alpha):
    if p is None:
        return "not testable"
    if p < alpha:
        return "statistically significant at alpha=%.2f" % alpha
    return "not statistically significant at alpha=%.2f" % alpha


def practical_text(effect_value, magnitude, significant, alpha):
    if effect_value is None:
        return ""
    if significant is None:
        return ""
    if significant and magnitude in ("negligible", "small"):
        return ("The effect is statistically significant but its magnitude is %s — statistical significance "
                "does not by itself imply practical importance; compare with domain-relevant thresholds." % magnitude)
    if significant:
        return ("The effect size is %s; the difference is both statistically and practically meaningful "
                "under conventional benchmarks, pending domain confirmation." % magnitude)
    return ("The data do not provide statistical evidence of an effect at alpha=%.2f; this is absence of evidence, "
            "not evidence of absence — the confidence interval shows the range of effects still compatible "
            "with the data." % alpha)


def not_testable(an, reason, extra=None):
    r = {
        "analysis_id": an["analysis_id"], "kind": an["kind"], "label": an.get("label", ""),
        "focus": bool(an.get("focus", False)), "outcome": an.get("outcome"), "group": an.get("group"),
        "x": an.get("x"), "y": an.get("y"), "levels": an.get("groups"),
        "status": "not_testable", "reason": reason, "method": None, "method_selection": {"selected": None, "reason": reason},
        "n": 0, "groups": [], "statistic": {"name": None, "value": None}, "p_value": None,
        "effect_size": None, "estimate": None, "assumptions": {}, "direction": "na",
        "significant": None, "significant_adj_holm": None, "significant_adj_bh": None,
        "interpretation": "This analysis could not be tested: %s. No statistic, p-value or effect size is reported "
                          "rather than fabricating one." % reason,
        "limitations": [reason],
    }
    if extra:
        r.update(extra)
    return r


def choose_two_group(groups, norms, variance, explicit, alpha):
    """Return (test_key, reason)."""
    explicit = (explicit or "").lower()
    if explicit in ("welch", "welch_t", "welch t", "welch's t"):
        return "welch", "explicitly requested Welch t-test"
    if explicit in ("student", "student_t", "t", "t_test", "student t"):
        return "student", "explicitly requested Student t-test"
    if explicit in ("mann_whitney", "mann-whitney", "mannwhitney", "mw", "u", "wilcoxon_rank_sum"):
        return "mann_whitney", "explicitly requested Mann-Whitney U test"
    if small_sample(groups):
        return "mann_whitney", "small sample (a group has n<%d): nonparametric Mann-Whitney U selected" % SMALL_N
    if not all_normal(norms):
        bad = [n["group"] for n in norms if n.get("passed") is not True]
        return "mann_whitney", "normality not established for group(s) %s: nonparametric Mann-Whitney U selected" % ", ".join(bad)
    if variance.get("valid") and (variance.get("p") is not None) and variance["p"] < alpha:
        return "welch", "variances differ (Brown-Forsythe p=%s < %.2f): Welch t-test selected" % (S.fmt(variance["p"]), alpha)
    return "student", "normality satisfied and variances homogeneous (Brown-Forsythe p=%s): Student t-test selected" % S.fmt(
        (variance or {}).get("p"))


def choose_multi_group(groups, norms, variance, explicit, alpha):
    explicit = (explicit or "").lower()
    if explicit in ("anova", "f_test", "one_way_anova", "welch_anova"):
        return "anova", "explicitly requested one-way ANOVA"
    if explicit in ("kruskal", "kruskal_wallis", "kruskal-wallis", "kw"):
        return "kruskal", "explicitly requested Kruskal-Wallis test"
    if small_sample(groups):
        return "kruskal", "small sample (a group has n<%d): nonparametric Kruskal-Wallis selected" % SMALL_N
    if not all_normal(norms):
        bad = [n["group"] for n in norms if n.get("passed") is not True]
        return "kruskal", "normality not established for group(s) %s: nonparametric Kruskal-Wallis selected" % ", ".join(bad)
    if variance.get("valid") and (variance.get("p") is not None) and variance["p"] < alpha:
        return "kruskal", "variances differ (Brown-Forsythe p=%s < %.2f): nonparametric Kruskal-Wallis selected" % (
            S.fmt(variance["p"]), alpha)
    return "anova", "normality satisfied and variances homogeneous: one-way ANOVA selected"


def make_two_group(an, rows, cols, alpha, base_seed, force_multi=False):
    outcome, group = an["outcome"], an["group"]
    info = cols.get(group, {})
    avail = [str(x["value"]) for x in (info.get("levels") or []) if x.get("n", 0) > 0]
    levels = [str(g) for g in (an.get("groups") or avail)]
    levels = [l for l in levels if any(str(r.get(group)) == l and r.get(outcome) is not None for r in rows)]
    if len(levels) < 2:
        return not_testable(an, "fewer than 2 group levels have non-missing observations for %s" % outcome)
    if len(levels) > 2 or force_multi:
        return make_multi_group(an, rows, cols, alpha, base_seed, levels_override=levels)
    g1, g2 = levels
    v1 = [r[outcome] for r in rows if str(r.get(group)) == g1 and r.get(outcome) is not None]
    v2 = [r[outcome] for r in rows if str(r.get(group)) == g2 and r.get(outcome) is not None]
    if len(v1) < 2 or len(v2) < 2:
        return not_testable(an, "each group needs >=2 non-missing observations (n %s=%d, n %s=%d)" % (
            g1, len(v1), g2, len(v2)))
    norms = [norm_entry(g1, v1, alpha), norm_entry(g2, v2, alpha)]
    var = S.levene_brown_forsythe([v1, v2])
    test_key, reason = choose_two_group([v1, v2], norms, var, an.get("test"), alpha)
    limitation = []
    res = {
        "analysis_id": an["analysis_id"], "kind": "two_group", "label": an.get("label", ""),
        "focus": bool(an.get("focus", False)), "outcome": outcome, "group": group, "levels": levels,
        "x": None, "y": None, "status": "ok",
        "groups": [{"level": g1, **gstats(v1, alpha)}, {"level": g2, **gstats(v2, alpha)}],
        "assumptions": {"normality": norms, "variance": var,
                        "alpha": alpha,
                        "conclusion": "normality tested per group; variance homogeneity tested with Brown-Forsythe"},
    }
    seed = derived_seed(base_seed, an["analysis_id"])
    if test_key in ("student", "welch"):
        t = S.t_test_independent(v1, v2, welch=(test_key == "welch"), alpha=alpha)
        if not t.get("valid"):
            return not_testable(an, t.get("reason", "t-test not computable"))
        d = S.cohens_d(v1, v2) or {}
        ci = S.bootstrap_d_ci(v1, v2, n_boot=N_BOOT, seed=seed, alpha=alpha)
        ev = d.get("hedges_g")
        mag, bench = S.magnitude_label(ev, "hedges_g")
        res.update({
            "method": t["method"],
            "method_selection": {"selected": test_key, "reason": reason, "explicit": bool(an.get("test")),
                                 "normality_rule": "normality per group (alpha=%.2f)" % alpha,
                                 "variance_rule": "Brown-Forsythe p>=alpha keeps equal-variance test"},
            "n": t["n1"] + t["n2"],
            "statistic": {"name": "t", "value": t["t"], "df": t["df"]},
            "p_value": t["p"], "alpha": alpha,
            "effect_size": {"name": "hedges_g", "value": ev, "cohens_d": d.get("cohens_d"),
                            "ci_low": ci[0], "ci_high": ci[1], "magnitude": mag, "benchmark": bench,
                            "bootstrap_reps": N_BOOT, "direction": "group1_minus_group2",
                            "ci_method": "percentile bootstrap (fixed seed %d)" % seed},
            "estimate": {"type": "mean_difference", "value": t["diff"], "ci_low": t["ci"][0],
                         "ci_high": t["ci"][1], "se": t["se"], "direction": "%s - %s" % (g1, g2)},
            "direction": "positive" if t["diff"] > 0 else ("negative" if t["diff"] < 0 else "none"),
            "significant": (t["p"] < alpha) if t["p"] is not None else None,
        })
        res["interpretation"] = (
            "%s (mean %.3f, SD %.3f, n=%d) vs %s (mean %.3f, SD %.3f, n=%d): mean difference %.3f "
            "(95%% CI %.3f to %.3f); %s t(%s) = %.3f, %s; Hedges' g = %.3f (%s; 95%% bootstrap CI %.3f to %.3f). "
            "This difference is %s. %s"
            % (g1, t["mean1"], t["sd1"], t["n1"], g2, t["mean2"], t["sd2"], t["n2"], t["diff"],
               t["ci"][0], t["ci"][1], t["method"], S.fmt(t["df"], 1), t["t"], p_sentence(t["p"]),
               ev if ev is not None else float("nan"), mag or "NA",
               ci[0] if ci[0] is not None else float("nan"), ci[1] if ci[1] is not None else float("nan"),
               sig_text(t["p"], alpha), practical_text(ev, mag, res["significant"], alpha)))
        if test_key == "welch":
            limitation.append("equal variances not assumed: Welch df are fractional")
    else:
        mw = S.mann_whitney(v1, v2, alpha=alpha)
        if not mw.get("valid"):
            return not_testable(an, mw.get("reason", "Mann-Whitney not computable"))
        ci = S.bootstrap_rankbiserial_ci(v1, v2, n_boot=N_BOOT, seed=seed, alpha=alpha)
        ev = mw["rank_biserial"]
        mag, bench = S.magnitude_label(ev, "rank_biserial")
        res.update({
            "method": mw["method"],
            "method_selection": {"selected": "mann_whitney", "reason": reason, "explicit": bool(an.get("test")),
                                 "normality_rule": "normality per group (alpha=%.2f)" % alpha,
                                 "variance_rule": "Brown-Forsythe used only when parametric test is otherwise eligible"},
            "n": mw["n1"] + mw["n2"],
            "statistic": {"name": "U", "value": mw["U1"], "U2": mw["U2"], "U_min": mw["U_min"], "z": mw["z"]},
            "p_value": mw["p"], "alpha": alpha,
            "effect_size": {"name": "rank_biserial", "value": ev, "ci_low": ci[0], "ci_high": ci[1],
                            "magnitude": mag, "benchmark": bench, "bootstrap_reps": N_BOOT,
                            "direction": "group1_minus_group2",
                            "ci_method": "percentile bootstrap (fixed seed %d)" % seed},
            "estimate": {"type": "median_difference", "value": (mw["median1"] - mw["median2"]),
                         "direction": "%s - %s" % (g1, g2), "note": "no analytic CI for median difference; see rank-biserial CI"},
            "direction": "positive" if mw["median1"] > mw["median2"] else ("negative" if mw["median1"] < mw["median2"] else "none"),
            "significant": (mw["p"] < alpha) if mw["p"] is not None else None,
        })
        res["interpretation"] = (
            "%s (median %.3f, n=%d) vs %s (median %.3f, n=%d): Mann-Whitney U = %.1f (U2 = %.1f), z = %.3f, %s; "
            "rank-biserial correlation = %.3f (%s; 95%% bootstrap CI %.3f to %.3f). The difference is %s. %s"
            % (g1, mw["median1"], mw["n1"], g2, mw["median2"], mw["n2"], mw["U1"], mw["U2"], mw["z"],
               p_sentence(mw["p"]), ev, mag or "NA",
               ci[0] if ci[0] is not None else float("nan"), ci[1] if ci[1] is not None else float("nan"),
               sig_text(mw["p"], alpha), practical_text(ev, mag, res["significant"], alpha)))
        limitation.append("Mann-Whitney p uses a normal approximation with tie and continuity correction")
    # multiplicity fields filled later
    res["p_adj_holm"] = None
    res["p_adj_bh"] = None
    res["significant_adj_holm"] = None
    res["significant_adj_bh"] = None
    res["limitations"] = limitation
    res["assumptions"]["normality_conclusion"] = "all groups normal" if all_normal(norms) else "normality not established"
    res["assumptions"]["variance_conclusion"] = (
        "homogeneous (p=%.3f)" % var["p"] if var.get("valid") and var.get("p") is not None else "not testable")
    return res


def make_multi_group(an, rows, cols, alpha, base_seed, levels_override=None):
    outcome, group = an["outcome"], an["group"]
    info = cols.get(group, {})
    avail = [str(x["value"]) for x in (info.get("levels") or []) if x.get("n", 0) > 0]
    levels = levels_override or [str(g) for g in (an.get("groups") or avail)]
    levels = [l for l in levels if any(str(r.get(group)) == l and r.get(outcome) is not None for r in rows)]
    if len(levels) < 2:
        return not_testable(an, "fewer than 2 group levels have non-missing observations for %s" % outcome)
    if len(levels) == 2:
        an2 = dict(an)
        an2["groups"] = levels
        return make_two_group(an2, rows, cols, alpha, base_seed)
    groups = [[r[outcome] for r in rows if str(r.get(group)) == l and r.get(outcome) is not None] for l in levels]
    for l, g in zip(levels, groups):
        if len(g) < 2:
            return not_testable(an, "group %s has fewer than 2 non-missing observations" % l)
    norms = [norm_entry(l, g, alpha) for l, g in zip(levels, groups)]
    var = S.levene_brown_forsythe(groups)
    test_key, reason = choose_multi_group(groups, norms, var, an.get("test"), alpha)
    seed = derived_seed(base_seed, an["analysis_id"])
    res = {
        "analysis_id": an["analysis_id"], "kind": "multi_group", "label": an.get("label", ""),
        "focus": bool(an.get("focus", False)), "outcome": outcome, "group": group, "levels": levels,
        "x": None, "y": None, "status": "ok",
        "groups": [{"level": l, **gstats(g, alpha)} for l, g in zip(levels, groups)],
        "assumptions": {"normality": norms, "variance": var, "alpha": alpha,
                        "conclusion": "normality per group; Brown-Forsythe for homogeneous variance"},
    }
    limitation = []
    if test_key == "anova":
        r = S.anova_f(groups)
        if not r.get("valid"):
            return not_testable(an, r.get("reason", "ANOVA not computable"))
        eta = r["eta_squared"]
        ci = S.bootstrap_eta_ci(groups, n_boot=N_BOOT, seed=seed, alpha=alpha)
        mag, bench = S.magnitude_label(eta, "eta_squared")
        res.update({
            "method": "One-way ANOVA (F test)",
            "method_selection": {"selected": "anova", "reason": reason, "explicit": bool(an.get("test")),
                                 "normality_rule": "normality per group (alpha=%.2f)" % alpha,
                                 "variance_rule": "Brown-Forsythe p>=alpha"},
            "n": r["n"],
            "statistic": {"name": "F", "value": r["F"], "df": r["df1"], "df2": r["df2"]},
            "p_value": r["p"], "alpha": alpha,
            "effect_size": {"name": "eta_squared", "value": eta, "omega_squared": r.get("omega_squared"),
                            "ci_low": ci[0], "ci_high": ci[1], "magnitude": mag, "benchmark": bench,
                            "bootstrap_reps": N_BOOT, "ci_method": "percentile bootstrap (fixed seed %d)" % seed,
                            "direction": "between_group_variance_share"},
            "estimate": {"type": "eta_squared", "value": eta, "ci_low": ci[0], "ci_high": ci[1]},
            "direction": "some_groups_differ" if (r["p"] is not None and r["p"] < alpha) else "no_detected_difference",
            "significant": (r["p"] < alpha) if r["p"] is not None else None,
        })
        res["interpretation"] = (
            "One-way ANOVA across %d groups (%s; n=%d): F(%d, %d) = %.3f, %s; eta-squared = %.3f (%s; 95%% bootstrap CI "
            "%.3f to %.3f), omega-squared = %.3f. The omnibus difference is %s. %s"
            % (len(levels), ", ".join("%s: mean %.3f (SD %.3f, n=%d)" % (
                l, S.mean(g), S.sd(g), len(g)) for l, g in zip(levels, groups)), r["n"], r["df1"], r["df2"],
               r["F"], p_sentence(r["p"]), eta, mag or "NA",
               ci[0] if ci[0] is not None else float("nan"), ci[1] if ci[1] is not None else float("nan"),
               r.get("omega_squared") if r.get("omega_squared") is not None else float("nan"),
               sig_text(r["p"], alpha), practical_text(eta, mag, res["significant"], alpha)))
        if res["significant"]:
            posthoc = _posthoc(groups, levels, alpha, seed, parametric=True)
            if posthoc:
                res["posthoc"] = posthoc
    else:
        r = S.kruskal_wallis(groups, alpha=alpha)
        if not r.get("valid"):
            return not_testable(an, r.get("reason", "Kruskal-Wallis not computable"))
        eps = r.get("epsilon_squared")

        def one_eps():
            rng_seed = seed + 7
            import random
            rng = random.Random(rng_seed)
            sg = [[g[rng.randrange(len(g))] for _ in range(len(g))] for g in groups]
            rr = S.kruskal_wallis(sg)
            return rr.get("epsilon_squared") if rr.get("valid") else None

        ci = S.bootstrap_ci(one_eps, n_boot=N_BOOT, seed=seed, alpha=alpha)
        mag, bench = S.magnitude_label(eps, "epsilon_squared")
        res.update({
            "method": r["method"],
            "method_selection": {"selected": "kruskal", "reason": reason, "explicit": bool(an.get("test")),
                                 "normality_rule": "normality per group (alpha=%.2f)" % alpha,
                                 "variance_rule": "Brown-Forsythe p>=alpha keeps ANOVA; otherwise nonparametric"},
            "n": r["n"],
            "statistic": {"name": "H", "value": r["H"], "df": r["df"]},
            "p_value": r["p"], "alpha": alpha,
            "effect_size": {"name": "epsilon_squared", "value": eps, "ci_low": ci[0], "ci_high": ci[1],
                            "magnitude": mag, "benchmark": bench, "bootstrap_reps": N_BOOT,
                            "ci_method": "percentile bootstrap (fixed seed %d)" % seed,
                            "direction": "group_difference_rank_share"},
            "estimate": {"type": "epsilon_squared", "value": eps, "ci_low": ci[0], "ci_high": ci[1]},
            "direction": "some_groups_differ" if (r["p"] is not None and r["p"] < alpha) else "no_detected_difference",
            "significant": (r["p"] < alpha) if r["p"] is not None else None,
        })
        res["interpretation"] = (
            "Kruskal-Wallis across %d groups (%s; n=%d): H(%d) = %.3f, %s; epsilon-squared = %.3f (%s; 95%% bootstrap CI "
            "%.3f to %.3f). The omnibus difference is %s. %s"
            % (len(levels), ", ".join("%s: median %.3f (IQR %.3f-%.3f, n=%d)" % (
                l, S.median(g), S.quantile(g, 0.25), S.quantile(g, 0.75), len(g)) for l, g in zip(levels, groups)),
               r["n"], r["df"], r["H"], p_sentence(r["p"]), eps, mag or "NA",
               ci[0] if ci[0] is not None else float("nan"), ci[1] if ci[1] is not None else float("nan"),
               sig_text(r["p"], alpha), practical_text(eps, mag, res["significant"], alpha)))
        if res["significant"]:
            posthoc = _posthoc(groups, levels, alpha, seed, parametric=False)
            if posthoc:
                res["posthoc"] = posthoc
    res["p_adj_holm"] = None
    res["p_adj_bh"] = None
    res["significant_adj_holm"] = None
    res["significant_adj_bh"] = None
    res["limitations"] = limitation + ["omnibus tests do not identify which groups differ; see post-hoc comparisons"]
    res["assumptions"]["normality_conclusion"] = "all groups normal" if all_normal(norms) else "normality not established"
    res["assumptions"]["variance_conclusion"] = (
        "homogeneous (p=%.3f)" % var["p"] if var.get("valid") and var.get("p") is not None else "not testable")
    return res


def _posthoc(groups, levels, alpha, seed, parametric):
    out = []
    pairs = []
    for i in range(len(levels)):
        for j in range(i + 1, len(levels)):
            a, b = groups[i], groups[j]
            if len(a) < 2 or len(b) < 2:
                continue
            if parametric:
                t = S.t_test_independent(a, b, welch=True, alpha=alpha)
                if not t.get("valid"):
                    continue
                d = S.cohens_d(a, b) or {}
                pairs.append({"pair": "%s vs %s" % (levels[i], levels[j]), "method": t["method"],
                              "statistic": {"name": "t", "value": t["t"], "df": t["df"]},
                              "p_value": t["p"], "estimate": {"type": "mean_difference", "value": t["diff"],
                                                             "ci_low": t["ci"][0], "ci_high": t["ci"][1]},
                              "effect_size": {"name": "hedges_g", "value": d.get("hedges_g"),
                                              "magnitude": S.magnitude_label(d.get("hedges_g"), "hedges_g")[0]}})
            else:
                mw = S.mann_whitney(a, b, alpha=alpha)
                if not mw.get("valid"):
                    continue
                pairs.append({"pair": "%s vs %s" % (levels[i], levels[j]), "method": mw["method"],
                              "statistic": {"name": "U", "value": mw["U1"], "z": mw["z"]},
                              "p_value": mw["p"], "estimate": {"type": "median_difference",
                                                             "value": mw["median1"] - mw["median2"]},
                              "effect_size": {"name": "rank_biserial", "value": mw["rank_biserial"],
                                              "magnitude": S.magnitude_label(mw["rank_biserial"], "rank_biserial")[0]}})
    ps = [p["p_value"] for p in pairs]
    holm = S.adjust_pvalues(ps, "holm")
    bh = S.adjust_pvalues(ps, "bh")
    for k, p in enumerate(pairs):
        p["p_adj_holm"] = holm[k]
        p["p_adj_bh"] = bh[k]
        p["significant_adj_holm"] = (holm[k] is not None and holm[k] < alpha)
        out.append(p)
    return out


def make_correlation(an, rows, cols, alpha, base_seed):
    x, y = an.get("x"), an.get("y")
    if not (x in cols and y in cols):
        return not_testable(an, "x/y columns missing from dataset")
    if cols[x].get("dtype") != "numeric" or cols[y].get("dtype") != "numeric":
        return not_testable(an, "correlation requires two numeric variables (%s, %s)" % (x, y))
    pairs = [(r[x], r[y]) for r in rows if r.get(x) is not None and r.get(y) is not None]
    n = len(pairs)
    if n < 3:
        return not_testable(an, "fewer than 3 complete pairs for %s and %s (n=%d)" % (x, y, n))
    xs = [p[0] for p in pairs]
    ys = [p[1] for p in pairs]
    norms = [norm_entry(x, xs, alpha), norm_entry(y, ys, alpha)]
    pear = S.pearson(xs, ys, alpha)
    spear = S.spearman(xs, ys, alpha)
    if not (pear.get("valid") or spear.get("valid")):
        return not_testable(an, "zero variance in one variable; correlation undefined")
    explicit = (an.get("test") or "").lower()
    if explicit in ("spearman", "rho", "spearman_rank"):
        primary_key, reason = "spearman", "explicitly requested Spearman rank correlation"
    elif explicit in ("pearson", "r"):
        primary_key, reason = "pearson", "explicitly requested Pearson correlation"
    elif small_sample([[1] * n]) or not all_normal(norms):
        primary_key, reason = "spearman", "normality not established (or small n): Spearman rank correlation selected"
    else:
        primary_key, reason = "pearson", "both variables pass normality tests: Pearson correlation selected"
    seed = derived_seed(base_seed, an["analysis_id"])
    if primary_key == "pearson" and pear.get("valid"):
        r, ci, pstat = pear["r"], pear["ci"], pear
        effect_name, extra = "r", pear
        ci_boot = None
    elif spear.get("valid"):
        primary_key = "spearman"
        r, ci, pstat = spear["rho"], spear["ci"], spear
        effect_name, extra = "rho", spear
        ci_boot = S.bootstrap_spearman_ci(xs, ys, n_boot=N_BOOT, seed=seed, alpha=alpha)
        ci = ci_boot
    else:
        return not_testable(an, "correlation not computable")
    mag, bench = S.magnitude_label(r, effect_name)
    res = {
        "analysis_id": an["analysis_id"], "kind": "correlation", "label": an.get("label", ""),
        "focus": bool(an.get("focus", False)), "outcome": y, "group": None, "levels": None,
        "x": x, "y": y, "status": "ok",
        "method": pstat["method"],
        "method_selection": {"selected": primary_key, "reason": reason, "explicit": bool(an.get("test")),
                             "normality_rule": "normality of both variables (alpha=%.2f)" % alpha,
                             "variance_rule": "n/a"},
        "n": n, "groups": [],
        "statistic": {"name": "r" if primary_key == "pearson" else "rho", "value": r,
                      "t": pstat.get("t"), "df": pstat.get("df")},
        "p_value": pstat["p"], "alpha": alpha,
        "effect_size": {"name": effect_name, "value": r, "ci_low": ci[0], "ci_high": ci[1],
                        "r_squared": (r * r), "magnitude": mag, "benchmark": bench,
                        "bootstrap_reps": N_BOOT if ci_boot else 0,
                        "ci_method": ("percentile bootstrap (fixed seed %d)" % seed) if ci_boot else "Fisher z (analytic)",
                        "direction": "positive" if r > 0 else ("negative" if r < 0 else "none")},
        "estimate": {"type": "correlation", "value": r, "ci_low": ci[0], "ci_high": ci[1], "r_squared": r * r},
        "assumptions": {"normality": norms, "variance": {"valid": None, "note": "not applicable to correlation"},
                        "alpha": alpha,
                        "conclusion": "normality of both variables checked; linearity and no influential outliers are assumed but not formally tested",
                        "normality_conclusion": "both normal" if all_normal(norms) else "normality not established"},
        "direction": "positive" if r > 0 else ("negative" if r < 0 else "none"),
        "significant": (pstat["p"] < alpha) if pstat["p"] is not None else None,
        "pearson": {"r": pear.get("r"), "p": pear.get("p"), "ci": pear.get("ci")} if pear.get("valid") else None,
        "spearman": {"rho": spear.get("rho"), "p": spear.get("p"), "ci": spear.get("ci")} if spear.get("valid") else None,
        "limitations": ["correlation does not imply causation", "association may be confounded or non-linear"],
    }
    res["interpretation"] = (
        "%s between %s and %s (n=%d complete pairs): %s = %.3f (95%% CI %.3f to %.3f), r-squared = %.3f, %s. "
        "The association is %s. This is a correlation, not evidence of causation; check for confounding, "
        "non-linearity and influential outliers."
        % (pstat["method"], x, y, n, "r" if primary_key == "pearson" else "rho", r,
           ci[0] if ci[0] is not None else float("nan"), ci[1] if ci[1] is not None else float("nan"),
           r * r, p_sentence(pstat["p"]), sig_text(pstat["p"], alpha)))
    res["p_adj_holm"] = None
    res["p_adj_bh"] = None
    res["significant_adj_holm"] = None
    res["significant_adj_bh"] = None
    return res


def make_association(an, rows, cols, alpha, base_seed):
    x, y = an.get("x"), an.get("y")
    if not (x in cols and y in cols):
        return not_testable(an, "x/y columns missing from dataset")
    if cols[x].get("dtype") != "categorical" or cols[y].get("dtype") != "categorical":
        return not_testable(an, "association requires two categorical variables (%s, %s)" % (x, y))
    lx = [str(v["value"]) for v in (cols[x].get("levels") or [])]
    ly = [str(v["value"]) for v in (cols[y].get("levels") or [])]
    pairs = [(str(r[x]), str(r[y])) for r in rows if r.get(x) is not None and r.get(y) is not None]
    n = len(pairs)
    if n < 4:
        return not_testable(an, "fewer than 4 complete pairs for %s and %s (n=%d)" % (x, y, n))
    lx = [l for l in lx if any(p[0] == l for p in pairs)][:8]
    ly = [l for l in ly if any(p[1] == l for p in pairs)][:8]
    if len(lx) < 2 or len(ly) < 2:
        return not_testable(an, "contingency table needs at least 2 levels in both variables")
    table = [[sum(1 for p in pairs if p[0] == a and p[1] == b) for b in ly] for a in lx]
    chi = S.chi_square_assoc(table, alpha)
    if not chi.get("valid"):
        return not_testable(an, chi.get("reason", "chi-square not computable"))
    seed = derived_seed(base_seed, an["analysis_id"])
    v = chi["cramers_v"]
    ci = S.bootstrap_cramers_v_ci(table, n_boot=N_BOOT, seed=seed, alpha=alpha)
    mag, bench = S.magnitude_label(v, "cramers_v")
    use_fisher = (len(lx) == 2 and len(ly) == 2 and (chi["min_expected"] < 5 or chi["cells_expected_lt5"] > 0))
    fisher = None
    if use_fisher:
        a, b = table[0]
        c, d = table[1]
        fisher = S.fisher_exact_2x2(a, b, c, d, alpha)
    res = {
        "analysis_id": an["analysis_id"], "kind": "association", "label": an.get("label", ""),
        "focus": bool(an.get("focus", False)), "outcome": y, "group": None, "levels": lx,
        "x": x, "y": y, "status": "ok",
        "method": "Fisher exact test (two-sided)" if use_fisher else chi["method"],
        "method_selection": {"selected": "fisher_exact" if use_fisher else "chi_square",
                             "reason": ("2x2 table with expected count <5: Fisher exact test selected"
                                        if use_fisher else "all expected counts >=5 (or table larger than 2x2): chi-square selected"),
                             "explicit": bool(an.get("test")), "normality_rule": "n/a (categorical)",
                             "variance_rule": "n/a"},
        "n": n, "groups": [],
        "table": {"rows": lx, "cols": ly, "counts": table, "expected": chi.get("expected")},
        "statistic": ({"name": "fisher_exact", "p_two_sided": fisher["p"], "odds_ratio": fisher["odds_ratio"]}
                      if use_fisher else {"name": "chi2", "value": chi["chi2"], "df": chi["df"]}),
        "p_value": fisher["p"] if use_fisher else chi["p"], "alpha": alpha,
        "chi_square": {"chi2": chi["chi2"], "df": chi["df"], "p": chi["p"],
                       "min_expected": chi["min_expected"], "cells_expected_lt5": chi["cells_expected_lt5"],
                       "expected_lt5_share": chi["expected_lt5_share"]},
        "effect_size": {"name": "cramers_v", "value": v, "ci_low": ci[0], "ci_high": ci[1],
                        "magnitude": mag, "benchmark": bench, "bootstrap_reps": N_BOOT,
                        "ci_method": "percentile bootstrap (fixed seed %d)" % seed,
                        "direction": "association_strength"},
        "estimate": {"type": "cramers_v", "value": v, "ci_low": ci[0], "ci_high": ci[1]},
        "assumptions": {"normality": [], "variance": {"valid": None, "note": "not applicable to categorical data"},
                        "alpha": alpha,
                        "conclusion": "expected-count rule checked; independent observations assumed",
                        "variance_conclusion": "expected counts: min=%.2f, cells<5=%d/%d" % (
                            chi["min_expected"], chi["cells_expected_lt5"], chi["rows"] * chi["cols"])},
        "direction": ("association_present" if (fisher["p"] if use_fisher else chi["p"]) < alpha else "no_detected_association"),
        "significant": ((fisher["p"] if use_fisher else chi["p"]) < alpha),
        "limitations": ["association is not causation", "sparse cells reduce reliability of the statistic"],
    }
    if fisher:
        res["fisher_exact"] = fisher
    p_used = res["p_value"]
    if use_fisher:
        sig_line = "Fisher exact p = %s (odds ratio = %s)" % (p_sentence(p_used), S.fmt(fisher["odds_ratio"]))
        if fisher["odds_ratio"] in (0.0, float("inf")):
            sig_line += " [odds ratio with a zero cell: Haldane-Anscombe correction not applied; interpret with caution]"
    else:
        sig_line = "chi-square(%d) = %.3f, %s" % (chi["df"], chi["chi2"], p_sentence(p_used))
    res["interpretation"] = (
        "Contingency table of %s (rows: %s) by %s (cols: %s), n=%d: %s; Cramer's V = %.3f (%s; 95%% bootstrap CI %.3f to %.3f); "
        "minimum expected count %.2f, %d cells <5. The association is %s. Cross-tabular association does not establish "
        "causation; check confounding and study design."
        % (x, ", ".join(lx), y, ", ".join(ly), n, sig_line, v, mag or "NA",
           ci[0] if ci[0] is not None else float("nan"), ci[1] if ci[1] is not None else float("nan"),
           chi["min_expected"], chi["cells_expected_lt5"], sig_text(p_used, alpha)))
    res["p_adj_holm"] = None
    res["p_adj_bh"] = None
    res["significant_adj_holm"] = None
    res["significant_adj_bh"] = None
    return res


def make_paired(an, rows, cols, alpha, base_seed):
    x, y = an.get("x"), an.get("y")
    if not (x in cols and y in cols):
        return not_testable(an, "paired columns missing from dataset")
    if cols[x].get("dtype") != "numeric" or cols[y].get("dtype") != "numeric":
        return not_testable(an, "paired test requires two numeric columns (%s, %s)" % (x, y))
    diffs = [r[y] - r[x] for r in rows if r.get(x) is not None and r.get(y) is not None]
    n = len(diffs)
    if n < 2:
        return not_testable(an, "fewer than 2 complete pairs for %s and %s (n=%d)" % (x, y, n))
    norm = norm_entry("differences (%s - %s)" % (y, x), diffs, alpha)
    explicit = (an.get("test") or "").lower()
    if explicit in ("wilcoxon", "wilcoxon_signed_rank", "signed_rank"):
        key, reason = "wilcoxon", "explicitly requested Wilcoxon signed-rank test"
    elif explicit in ("paired_t", "paired t", "t_paired", "paired"):
        key, reason = "paired_t", "explicitly requested paired t-test"
    elif n < SMALL_N or norm.get("passed") is not True:
        key, reason = "wilcoxon", "small n or non-normal differences: Wilcoxon signed-rank selected"
    else:
        key, reason = "paired_t", "differences pass normality: paired t-test selected"
    seed = derived_seed(base_seed, an["analysis_id"])
    res = {
        "analysis_id": an["analysis_id"], "kind": "paired", "label": an.get("label", ""),
        "focus": bool(an.get("focus", False)), "outcome": y, "group": None, "levels": [x, y],
        "x": x, "y": y, "status": "ok", "n": n, "groups": [],
        "assumptions": {"normality": [norm], "variance": {"valid": None, "note": "not applicable to paired differences"},
                        "alpha": alpha,
                        "conclusion": "normality of within-pair differences checked",
                        "normality_conclusion": "differences normal" if norm.get("passed") else "normality not established"},
    }
    if key == "paired_t":
        r = S.paired_t(diffs, alpha=alpha)
        if not r.get("valid"):
            return not_testable(an, r.get("reason", "paired t-test not computable"))
        dz = r["cohens_dz"]
        mag, bench = S.magnitude_label(dz, "cohens_dz")

        def one():
            import random
            rng = random.Random(seed)
            sd_ = [diffs[rng.randrange(n)] for _ in range(n)]
            rr = S.paired_t(sd_, alpha=alpha)
            return rr.get("cohens_dz") if rr.get("valid") else None

        ci = S.bootstrap_ci(one, n_boot=N_BOOT, seed=seed, alpha=alpha)
        res.update({
            "method": r["method"],
            "method_selection": {"selected": "paired_t", "reason": reason, "explicit": bool(an.get("test")),
                                 "normality_rule": "normality of differences (alpha=%.2f)" % alpha,
                                 "variance_rule": "n/a"},
            "statistic": {"name": "t", "value": r["t"], "df": r["df"]},
            "p_value": r["p"], "alpha": alpha,
            "effect_size": {"name": "cohens_dz", "value": dz, "ci_low": ci[0], "ci_high": ci[1],
                            "magnitude": mag, "benchmark": bench, "bootstrap_reps": N_BOOT,
                            "ci_method": "percentile bootstrap (fixed seed %d)" % seed,
                            "direction": "y_minus_x"},
            "estimate": {"type": "mean_difference", "value": r["mean_diff"], "ci_low": r["ci"][0],
                         "ci_high": r["ci"][1], "se": r["se"], "direction": "%s - %s" % (y, x)},
            "direction": "positive" if r["mean_diff"] > 0 else ("negative" if r["mean_diff"] < 0 else "none"),
            "significant": (r["p"] < alpha) if r["p"] is not None else None,
        })
        res["interpretation"] = (
            "Paired comparison of %s and %s (n=%d pairs): mean change (%s - %s) = %.3f (95%% CI %.3f to %.3f); "
            "paired t(%d) = %.3f, %s; Cohen's dz = %.3f (%s; 95%% bootstrap CI %.3f to %.3f). The change is %s. %s"
            % (x, y, n, y, x, r["mean_diff"], r["ci"][0], r["ci"][1], r["df"], r["t"], p_sentence(r["p"]),
               dz, mag or "NA", ci[0] if ci[0] is not None else float("nan"),
               ci[1] if ci[1] is not None else float("nan"), sig_text(r["p"], alpha),
               practical_text(dz, mag, res["significant"], alpha)))
    else:
        r = S.wilcoxon_signed_rank(diffs, alpha=alpha)
        if not r.get("valid"):
            return not_testable(an, r.get("reason", "Wilcoxon signed-rank not computable"))
        med = r["median_diff"]
        import random

        def one_med():
            rng = random.Random(seed)
            sd_ = [diffs[rng.randrange(n)] for _ in range(n)]
            return S.median(sd_)

        ci = S.bootstrap_ci(one_med, n_boot=N_BOOT, seed=seed, alpha=alpha)
        ev = r["rank_biserial"]
        mag, bench = S.magnitude_label(ev, "rank_biserial")
        res.update({
            "method": r["method"],
            "method_selection": {"selected": "wilcoxon", "reason": reason, "explicit": bool(an.get("test")),
                                 "normality_rule": "normality of differences (alpha=%.2f)" % alpha,
                                 "variance_rule": "n/a"},
            "statistic": {"name": "W+", "value": r["W_plus"], "W_minus": r["W_minus"], "z": r["z"]},
            "p_value": r["p"], "alpha": alpha,
            "effect_size": {"name": "rank_biserial", "value": ev, "ci_low": None, "ci_high": None,
                            "magnitude": mag, "benchmark": bench, "bootstrap_reps": 0,
                            "ci_method": "no analytic CI for rank-biserial signed-rank; median-change CI provided",
                            "direction": "y_minus_x"},
            "estimate": {"type": "median_difference", "value": med, "ci_low": ci[0], "ci_high": ci[1],
                         "direction": "%s - %s" % (y, x)},
            "direction": "positive" if med > 0 else ("negative" if med < 0 else "none"),
            "significant": (r["p"] < alpha) if r["p"] is not None else None,
        })
        res["interpretation"] = (
            "Paired comparison of %s and %s (n=%d non-zero pairs): median change (%s - %s) = %.3f (95%% bootstrap CI "
            "%.3f to %.3f); Wilcoxon signed-rank W+ = %.1f, z = %.3f, %s; rank-biserial correlation = %.3f (%s). "
            "The change is %s. %s"
            % (x, y, r["n"], y, x, med, ci[0] if ci[0] is not None else float("nan"),
               ci[1] if ci[1] is not None else float("nan"), r["W_plus"], r["z"], p_sentence(r["p"]),
               ev, mag or "NA", sig_text(r["p"], alpha), practical_text(ev, mag, res["significant"], alpha)))
    res["p_adj_holm"] = None
    res["p_adj_bh"] = None
    res["significant_adj_holm"] = None
    res["significant_adj_bh"] = None
    res["limitations"] = ["paired analysis assumes pairing is meaningful and complete-case pairs are representative"]
    return res


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    w = Path(a.work)
    dataset = S.read_json(w / "dataset.json") or {}
    plan = S.read_json(w / "analysis_plan.json") or {}
    cleaning = S.read_json(w / "cleaning.json") or {}
    cols = {c["name"]: c for c in (dataset.get("columns") or [])}
    keep = set(cleaning.get("analysis_rows") or [])
    rows = [r for r in (dataset.get("rows") or []) if r.get("_row") in keep]
    alpha = float(plan.get("alpha") or 0.05)
    base_seed = int(plan.get("seed") or S.SEED)
    desc = {"numeric": {}, "categorical": {}, "by_group": {}}
    by_group_cols = set()
    for an in plan.get("analyses") or []:
        if an.get("group"):
            by_group_cols.add(an["group"])

    for c in dataset.get("columns") or []:
        if c.get("excluded_from_analysis") or c["dtype"] not in ("numeric", "categorical"):
            continue
        col = c["name"]
        if c["dtype"] == "numeric":
            xs = [r[col] for r in rows if r.get(col) is not None]
            st = S.describe_numeric(xs)
            st.update({"n_total": len(rows), "n_missing": len(rows) - len(xs),
                       "missing_pct": round(100.0 * (len(rows) - len(xs)) / max(1, len(rows)), 2),
                       "unit": c.get("unit", ""), "role": c.get("role", "analysis"),
                       "description": c.get("description", ""),
                       "mean_ci95": mean_ci(xs, alpha),
                       "outliers_iqr": S.outliers_iqr(xs)["n"], "outliers_modified_z": S.outliers_mad(xs)["n"]})
            desc["numeric"][col] = st
        else:
            xs = [r[col] for r in rows if r.get(col) is not None]
            from collections import Counter
            counts = Counter(xs)
            desc["categorical"][col] = {
                "n": len(xs), "n_total": len(rows), "n_missing": len(rows) - len(xs),
                "missing_pct": round(100.0 * (len(rows) - len(xs)) / max(1, len(rows)), 2),
                "n_unique": len(counts), "unit": c.get("unit", ""),
                "description": c.get("description", ""),
                "counts": [{"value": str(k), "n": v, "pct": round(100.0 * v / max(1, len(xs)), 2)}
                           for k, v in sorted(counts.items(), key=lambda kv: (-kv[1], str(kv[0])))[:20]],
            }
    for gcol in sorted(by_group_cols):
        if gcol not in cols:
            continue
        levels = [str(v["value"]) for v in (cols[gcol].get("levels") or [])]
        desc["by_group"][gcol] = {}
        for lv in levels:
            sub = [r for r in rows if str(r.get(gcol)) == lv]
            if not sub:
                continue
            entry = {"n": len(sub)}
            for c in dataset.get("columns") or []:
                if c["dtype"] == "numeric" and not c.get("excluded_from_analysis"):
                    xs = [r[c["name"]] for r in sub if r.get(c["name"]) is not None]
                    st = S.describe_numeric(xs)
                    entry[c["name"]] = {"n": st["n"], "mean": st["mean"], "sd": st["sd"],
                                        "median": st["median"], "q1": st["q1"], "q3": st["q3"]}
            desc["by_group"][gcol][lv] = entry

    tests = []
    tests_csv = []
    for an in plan.get("analyses") or []:
        kind = an.get("kind")
        if kind == "descriptive":
            continue
        if kind == "two_group":
            r = make_two_group(an, rows, cols, alpha, base_seed)
        elif kind == "multi_group":
            r = make_multi_group(an, rows, cols, alpha, base_seed)
        elif kind == "correlation":
            r = make_correlation(an, rows, cols, alpha, base_seed)
        elif kind == "association":
            r = make_association(an, rows, cols, alpha, base_seed)
        elif kind == "paired":
            r = make_paired(an, rows, cols, alpha, base_seed)
        else:
            r = not_testable(an, "unknown analysis kind '%s'" % kind)
        tests.append(r)

    # ---- multiple comparisons across primary tests
    ok_tests = [t for t in tests if t.get("status") == "ok" and t.get("p_value") is not None]
    if ok_tests:
        pvals = [t["p_value"] for t in ok_tests]
        holm = S.adjust_pvalues(pvals, "holm") if plan.get("correction", "holm") != "none" else pvals
        bh = S.adjust_pvalues(pvals, "bh")
        for t, ph, pb in zip(ok_tests, holm, bh):
            t["p_adj_holm"] = ph
            t["p_adj_bh"] = pb
            t["significant_adj_holm"] = (ph is not None and ph < alpha)
            t["significant_adj_bh"] = (pb is not None and pb < alpha)
            if len(ok_tests) > 1:
                t["interpretation"] += (" In the family of %d primary tests, Holm-adjusted p = %s and BH-adjusted p = %s%s."
                                        % (len(ok_tests), p_sentence(ph), S.fmt(pb),
                                           " (the primary decision should use the adjusted p)"
                                           if plan.get("correction", "holm") != "none" else ""))
    # ---- csv rows
    for t in tests:
        tests_csv.append({
            "analysis_id": t["analysis_id"], "kind": t["kind"], "label": t.get("label", ""),
            "outcome": t.get("outcome") or "", "group": t.get("group") or "",
            "x": t.get("x") or "", "y": t.get("y") or "",
            "method": t.get("method") or "", "n": t.get("n") or 0,
            "statistic_name": (t.get("statistic") or {}).get("name") or "",
            "statistic_value": (t.get("statistic") or {}).get("value") if (t.get("statistic") or {}).get("value") is not None else "",
            "df": (t.get("statistic") or {}).get("df") if (t.get("statistic") or {}).get("df") is not None else "",
            "df2": (t.get("statistic") or {}).get("df2") if (t.get("statistic") or {}).get("df2") is not None else "",
            "p_value": t.get("p_value") if t.get("p_value") is not None else "",
            "p_adj_holm": t.get("p_adj_holm") if t.get("p_adj_holm") is not None else "",
            "p_adj_bh": t.get("p_adj_bh") if t.get("p_adj_bh") is not None else "",
            "effect_name": (t.get("effect_size") or {}).get("name") or "",
            "effect_value": (t.get("effect_size") or {}).get("value") if (t.get("effect_size") or {}).get("value") is not None else "",
            "effect_ci_low": (t.get("effect_size") or {}).get("ci_low") if (t.get("effect_size") or {}).get("ci_low") is not None else "",
            "effect_ci_high": (t.get("effect_size") or {}).get("ci_high") if (t.get("effect_size") or {}).get("ci_high") is not None else "",
            "effect_magnitude": (t.get("effect_size") or {}).get("magnitude") or "",
            "significant": t.get("significant") if t.get("significant") is not None else "",
            "status": t.get("status"), "interpretation": (t.get("interpretation") or "")[:500],
        })

    assumptions = []
    for t in tests:
        assumptions.append({
            "analysis_id": t["analysis_id"], "method": t.get("method") or "none", "alpha": alpha,
            "normality": (t.get("assumptions") or {}).get("normality") or [],
            "variance": (t.get("assumptions") or {}).get("variance") or {},
            "conclusion": (t.get("assumptions") or {}).get("conclusion") or
                          ("not tested: " + str(t.get("reason") or "")),
            "normality_conclusion": (t.get("assumptions") or {}).get("normality_conclusion") or "",
            "variance_conclusion": (t.get("assumptions") or {}).get("variance_conclusion") or "",
        })

    gaps = []
    for t in tests:
        if t.get("status") != "ok":
            gaps.append({"analysis_id": t["analysis_id"], "gap": t.get("reason") or "not testable",
                         "type": "not_testable"})
            continue
        for lim in t.get("limitations") or []:
            gaps.append({"analysis_id": t["analysis_id"], "gap": lim, "type": "limitation"})
        for n in ((t.get("assumptions") or {}).get("normality") or []):
            if n.get("passed") is False:
                gaps.append({"analysis_id": t["analysis_id"], "gap": "normality rejected for group %s (%s p=%s)"
                             % (n.get("group"), n.get("method"), S.fmt(n.get("p"))), "type": "assumption_violation"})
        v = (t.get("assumptions") or {}).get("variance") or {}
        if v.get("valid") and v.get("p") is not None and v["p"] < alpha and t.get("kind") in ("two_group", "multi_group"):
            gaps.append({"analysis_id": t["analysis_id"], "gap": "variance homogeneity rejected (Brown-Forsythe p=%s)"
                         % S.fmt(v["p"]), "type": "assumption_violation"})
    if any(r.get("n_missing", 0) for r in desc["numeric"].values()):
        gaps.append({"analysis_id": None, "gap": "missing values present; available-case analysis used, no imputation",
                     "type": "missing_data"})
    if cleaning.get("warnings"):
        for wmsg in cleaning["warnings"]:
            gaps.append({"analysis_id": None, "gap": wmsg, "type": "cleaning_warning"})

    results = {
        "schema": "statistical-analysis-results/1.0", "case_id": dataset.get("case_id") or "",
        "question": dataset.get("question") or "", "alpha": alpha,
        "correction": plan.get("correction", "holm"), "seed": base_seed,
        "dataset_source": dataset.get("source") or {},
        "n_rows_raw": dataset.get("n_rows_raw"), "n_rows_analysis": len(rows),
        "descriptives": desc, "tests": tests, "tests_csv": tests_csv,
        "assumptions": assumptions, "gaps": gaps,
        "multiple_comparisons": {"family": "primary", "n_tests": len(ok_tests),
                                 "methods": ["holm", "bh"], "alpha": alpha,
                                 "note": "primary family = all testable primary analyses; post-hoc families adjusted separately"},
        "notes": [
            "all statistics computed with the pure-stdlib engine in statlib.py",
            "effect-size CIs for standardized effect sizes are percentile bootstrap with fixed seeds (deterministic)",
            "interpretations separate statistical significance from practical importance and avoid causal claims",
        ],
    }
    S.write_json(w / "results.json", results)
    n_ok = sum(1 for t in tests if t.get("status") == "ok")
    n_sig = sum(1 for t in tests if t.get("significant"))
    print("ANALYZE tests=%d ok=%d not_testable=%d significant=%d gaps=%d rows=%d" % (
        len(tests), n_ok, len(tests) - n_ok, n_sig, len(gaps), len(rows)))
    for t in tests:
        es = (t.get("effect_size") or {}).get("value")
        print("  %s [%s] %s | p=%s effect=%s | %s" % (
            t["analysis_id"], t["kind"], t.get("method") or "not_testable", S.p_to_str(t.get("p_value")),
            S.fmt(es) if es is not None else "-", t.get("status")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
