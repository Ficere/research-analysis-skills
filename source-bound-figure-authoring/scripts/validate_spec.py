#!/usr/bin/env python3
"""Hard gate for work/spec.json: every entity/edge is grounded in a verbatim quote,
every chart datum is bound to a real data cell whose raw value matches, and all
case-required entities appear. Writes <work>/spec_validation.json; exit 1 on error.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mllib_fig as L  # noqa: E402


class Gate:
    def __init__(self):
        self.errors, self.warnings, self.checks = [], [], []

    def check(self, code, ok, msg=""):
        self.checks.append({"code": code, "ok": bool(ok), "message": "" if ok else msg})
        if not ok:
            self.errors.append({"code": code, "message": msg})
        return ok

    def warn(self, code, msg):
        self.warnings.append({"code": code, "message": msg})


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work", default="/app/work")
    a = ap.parse_args()
    work = Path(a.work)
    g = Gate()
    info = L.read_json(work / "case_info.json", {}) or {}
    sources = L.read_json(work / "sources.json", {}) or {}
    tables = L.read_json(work / "data_tables.json", {}) or {}
    spec = L.read_json(work / "spec.json")
    g.check("SPEC_PRESENT", isinstance(spec, dict), "spec.json 缺失或不是 JSON 对象")
    if not isinstance(spec, dict):
        spec = {}
    smap = {s["source_id"]: s for s in sources.get("sources") or []}
    bmap = {b["block_id"]: (s, b) for s in sources.get("sources") or [] for b in s.get("blocks") or []}
    tmap = {t["table_id"]: t for t in tables.get("tables") or []}
    tfile = {t["path"]: t for t in tables.get("tables") or []}

    def verify_ref(ref, where, need_quote=True):
        if not isinstance(ref, dict):
            g.check("REF_SHAPE_" + where, False, f"{where}: source_ref 必须是对象")
            return False
        sid = str(ref.get("source_id") or "")
        bid = str(ref.get("block_id") or "")
        quote = str(ref.get("quote") or "")
        if bid not in bmap:
            g.check("REF_BLOCK_" + where, False, f"{where}: block_id={bid!r} 不存在")
            return False
        src, blk = bmap[bid]
        if sid and sid != src["source_id"]:
            g.check("REF_SOURCE_" + where, False, f"{where}: source_id={sid} != {src['source_id']} for {bid}")
            return False
        if need_quote:
            if len(quote.strip()) < 2 or not L.quote_in_text(quote, blk["text"]):
                g.check("REF_QUOTE_" + where, False, f"{where}: quote 未在 {bid} 中逐字找到: {quote[:60]!r}")
                return False
        g.check("REF_OK_" + where, True)
        return True

    g.check("SPEC_TITLE", bool(str(spec.get("title") or "").strip()), "spec.title 为空")
    entities = spec.get("entities") or []
    edges = spec.get("edges") or []
    charts = spec.get("charts") or []
    g.check("SPEC_CONTENT", bool(entities or charts), "spec 至少要有 entities 或 charts")
    g.check("SPEC_ENTITIES_TYPE", isinstance(entities, list), "entities 必须是列表")
    g.check("SPEC_EDGES_TYPE", isinstance(edges, list), "edges 必须是列表")
    g.check("SPEC_CHARTS_TYPE", isinstance(charts, list), "charts 必须是列表")
    ids = {}
    for i, e in enumerate(entities if isinstance(entities, list) else []):
        if not isinstance(e, dict):
            g.check("ENTITY_SHAPE_" + str(i), False, f"entities[{i}] 必须是对象")
            continue
        eid = str(e.get("id") or "").strip()
        where = f"entity {eid or i}"
        g.check("ENTITY_ID_" + str(i), bool(eid), f"{where}: 缺 id")
        g.check("ENTITY_ID_UNIQUE_" + str(i), eid not in ids, f"{where}: id 重复")
        ids[eid] = "entity"
        g.check("ENTITY_LABEL_" + str(i), len(str(e.get("label") or "").strip()) >= 1, f"{where}: label 为空")
        verify_ref(e.get("source_ref"), where)
    for i, e in enumerate(edges if isinstance(edges, list) else []):
        if not isinstance(e, dict):
            g.check("EDGE_SHAPE_" + str(i), False, f"edges[{i}] 必须是对象")
            continue
        where = f"edge {e.get('id', i)}"
        g.check("EDGE_SRC_" + str(i), e.get("source") in ids, f"{where}: source={e.get('source')!r} 不是已定义 entity")
        g.check("EDGE_DST_" + str(i), e.get("target") in ids, f"{where}: target={e.get('target')!r} 不是已定义 entity")
        g.check("EDGE_STYLE_" + str(i), str(e.get("style") or "arrow") in ("arrow", "activate", "inhibit", "dashed"),
                f"{where}: style 必须是 arrow/activate/inhibit/dashed")
        verify_ref(e.get("source_ref"), where)
    # ---------------------------------------------------------------- charts
    cited_sources = set()
    for e in entities if isinstance(entities, list) else []:
        if isinstance(e, dict) and isinstance(e.get("source_ref"), dict):
            cited_sources.add(e["source_ref"].get("source_id"))
    for e in edges if isinstance(edges, list) else []:
        if isinstance(e, dict) and isinstance(e.get("source_ref"), dict):
            cited_sources.add(e["source_ref"].get("source_id"))
    cited_files = set()
    charts_out = []
    for i, c in enumerate(charts if isinstance(charts, list) else []):
        if not isinstance(c, dict):
            g.check("CHART_SHAPE_" + str(i), False, f"charts[{i}] 必须是对象")
            continue
        cid = str(c.get("id") or f"C{i + 1}")
        where = f"chart {cid}"
        g.check("CHART_TITLE_" + str(i), bool(str(c.get("title") or "").strip()), f"{where}: 缺 title")
        ctype = str(c.get("type") or "bar").lower()
        g.check("CHART_TYPE_" + str(i), ctype in ("bar", "line", "dot"), f"{where}: type 必须是 bar/line/dot")
        g.check("CHART_UNIT_" + str(i), bool(str(c.get("unit") or c.get("y_label") or "").strip()),
                f"{where}: 缺 unit 或 y_label（数值必须带单位/含义）")
        series = c.get("series") or []
        g.check("CHART_SERIES_" + str(i), isinstance(series, list) and len(series) >= 1, f"{where}: series 不能为空")
        for si, s in enumerate(series if isinstance(series, list) else []):
            if not isinstance(s, dict):
                g.check("SERIES_SHAPE_" + f"{i}_{si}", False, f"{where} series[{si}] 必须是对象")
                continue
            g.check("SERIES_NAME_" + f"{i}_{si}", bool(str(s.get("name") or "").strip()), f"{where} series[{si}]: 缺 name")
            cells = s.get("cells") or []
            g.check("SERIES_CELLS_" + f"{i}_{si}", isinstance(cells, list) and len(cells) >= 1,
                    f"{where} series[{si}]: cells 不能为空")
            for ci, d in enumerate(cells if isinstance(cells, list) else []):
                w2 = f"{where}/series{si}/cell{ci}"
                if not isinstance(d, dict) or not isinstance(d.get("cell"), dict):
                    g.check("CELL_SHAPE_" + w2, False, f"{w2}: 需 {{category, value, cell:{{file,row,category_column,value_column}}}}")
                    continue
                cell = d["cell"]
                fpath = str(cell.get("file") or "")
                t = tfile.get(fpath)
                if not t:
                    g.check("CELL_FILE_" + w2, False, f"{w2}: file={fpath!r} 不在数据表中（可用: {list(tfile)}）")
                    continue
                cited_files.add(fpath)
                try:
                    row_i = int(cell.get("row"))
                except Exception:
                    g.check("CELL_ROW_" + w2, False, f"{w2}: row 必须是整数")
                    continue
                row = next((r for r in t["rows"] if r["row"] == row_i), None)
                if row is None:
                    g.check("CELL_ROW_" + w2, False, f"{w2}: row={row_i} 不存在于 {fpath}（有效行 {[r['row'] for r in t['rows']][:5]}…）")
                    continue
                ccol = str(cell.get("category_column") or cell.get("column") or "")
                vcol = str(cell.get("value_column") or "")
                if vcol not in row["cells"]:
                    g.check("CELL_VALUE_COL_" + w2, False, f"{w2}: value_column={vcol!r} 不在列 {t['columns']}")
                    continue
                raw_val = str(row["cells"][vcol])
                try:
                    fval = float(raw_val)
                except Exception:
                    g.check("CELL_VALUE_NUM_" + w2, False, f"{w2}: 源单元格 {fpath}!row{row_i}.{vcol}={raw_val!r} 不是数值")
                    continue
                try:
                    spec_val = float(d.get("value"))
                except Exception:
                    g.check("CELL_VALUE_SPEC_" + w2, False, f"{w2}: value 不是数值")
                    continue
                g.check("CELL_VALUE_MATCH_" + w2, abs(spec_val - fval) < 1e-9,
                        f"{w2}: value={spec_val} != 源单元格 {fval} ({fpath}#row={row_i}.{vcol}={raw_val!r})")
                if ccol:
                    if ccol not in row["cells"]:
                        g.check("CELL_CAT_COL_" + w2, False, f"{w2}: category_column={ccol!r} 不在列 {t['columns']}")
                    else:
                        raw_cat = str(row["cells"][ccol])
                        g.check("CELL_CAT_MATCH_" + w2, str(d.get("category")) == raw_cat,
                                f"{w2}: category={d.get('category')!r} != 源单元格 {raw_cat!r} ({fpath}#row={row_i}.{ccol})")
                else:
                    g.warn("CELL_NO_CAT_COL", f"{w2}: 未给 category_column，跳过类别核对")
        charts_out.append(cid)
    # ------------------------------------------------------- required entities
    all_text = " ".join([str(spec.get("title") or "")] +
                        [str(e.get("label") or "") for e in entities if isinstance(e, dict)] +
                        [str(e.get("label") or "") for e in edges if isinstance(e, dict)] +
                        [str(c.get("title") or "") for c in charts if isinstance(c, dict)] +
                        [str(s.get("name") or "") for c in charts if isinstance(c, dict) for s in (c.get("series") or []) if isinstance(s, dict)] +
                        [str(d.get("category") or "") for c in charts if isinstance(c, dict) for s in (c.get("series") or []) if isinstance(s, dict) for d in (s.get("cells") or []) if isinstance(d, dict)]).lower()
    required = info.get("required_entities") or []
    missing = [r for r in required if str(r).lower() not in all_text]
    g.check("REQUIRED_ENTITIES", not missing, f"case 要求的实体未出现在图中: {missing}")
    # every primary text source should be cited at least once (warn, plus optional strict flag)
    doc_sources = [s for s in sources.get("sources") or [] if s["kind"] not in ("csv", "tsv", "json")]
    uncited = [s["source_id"] + " " + s["path"] for s in doc_sources if s["source_id"] not in cited_sources]
    if uncited:
        if spec.get("cite_all_sources"):
            g.check("CITE_ALL_SOURCES", False, f"未引用的文本来源: {uncited}")
        else:
            g.warn("UNCITED_SOURCES", f"未引用的文本来源（如与图无关可忽略）: {uncited}")
    all_files = [t["path"] for t in tables.get("tables") or []]
    unused_files = [f for f in all_files if f not in cited_files]
    if unused_files:
        g.warn("UNUSED_TABLES", f"未被图引用的数据表: {unused_files}")
    val = {"ok": not g.errors, "errors": g.errors, "warnings": g.warnings, "checks": g.checks,
           "stats": {"entities": len(entities or []), "edges": len(edges or []), "charts": len(charts_out),
                     "required_entities": len(required), "missing_required": missing,
                     "cited_source_ids": sorted(x for x in cited_sources if x),
                     "cited_data_files": sorted(cited_files)}}
    L.write_json(work / "spec_validation.json", val)
    print(f"checks: {sum(1 for c in g.checks if c['ok'])}/{len(g.checks)} passed; errors={len(g.errors)} warnings={len(g.warnings)}")
    for e in g.errors[:30]:
        print("  ERROR", e["code"], "—", e["message"])
    for w in g.warnings[:10]:
        print("  WARN ", w["code"], "—", w["message"])
    print("RESULT:", "PASS" if val["ok"] else "FAIL")
    return 0 if val["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
