# 编辑现有 SVG 与保留性规则

## 流程
1. `read_case.py` 若发现 `edit_requests`/`edits`/`existing_figure`/`input_svg`，或 task 要求
   「保留源文件修改」，`edit_mode=true`，`existing_figure` 为 `/input` 下现有 SVG。
2. 检查现有 SVG 的可编辑元素：`grep -o 'id="[^"]*"' file.svg` 或运行
   `python3 scripts/svg_inventory.py --svg file.svg --out work/input_inventory.json`（如果脚本存在）。
   确认要改的是真实 `<text>`（不是路径/位图）。
3. 写 `work/edit_plan.json`（见 `reference/spec_schema.md` §3）。每个操作只指向一个目标元素
   （`id` 或精确旧文本），并写 `reason`。只列题目要求的修改；不要批量重排/重画。
4. 运行 `edit_svg.py`：
   - 成功：写输出 SVG + `change_log.json` + `work/edit_report.json`（`ok=true`,
     `preserved_missing=[]`）；
   - 任一 target 找不到：退出码 1，不写输出、不做部分修改（先用 grep/文本核对）。
5. 导出 `svg_raster.py --svg ... --png ...`，`png_to_pdf.py`；再 `validate_figure.py` +
   `finalize.py` + `validate_figure.py`（与创建流程相同，`finalize` 会识别 `change_log.mode`）。

## 保留性判定（edit_svg.py 内部）
- 每个 SVG 元素（含 defs）在编辑前做规范化 canonical：`(tag, 排序后的 (属性名→值), 直接文本)`；
  仅比较元素自身属性与直接文本，不含子元素内容（所以父分组不受子元素文本变化影响）。
- 编辑前对**被选为目标**的元素记录其原 canonical 到 `allowed_before`；其它原始元素不得消失或
  改变。
- 编辑后计算 `before_counter - after_counter - allowed_before`：必须为空。非空即
  `preserved_missing`，`RESULT: FAIL`、退出码 1。
- `add_text` 只新增元素；`move` 只追加 `translate(dx,dy)`；`set_attr` 只改指定属性；
  `replace_text` 只改目标 `<text>`（目标为分组时取其中第一个 `<text>`）。

## 校验（validate_figure.py 编辑模式）
- `change_log.json` 存在且每个 edit 的 `status=applied`；
- `work/edit_report.json.ok == true` 且 `preserved_missing == []`；
- 编辑后的 SVG 仍是有 `width/height/viewBox` 的合法 SVG、有可编辑文本、无 `<image>`、id 唯一、
  PNG/PDF 真实；
- 若 `edit_mode` 下没有 `provenance.json`，给 warning（题面若要求元素来源映射，请补写）；
- `result.json` 的 case_id 与契约字段指向非空文件。

## 常见坑
| 现象 | 原因/处置 |
|---|---|
| target not found | id 拼错/大小写；文本含换行或多余空格（用精确旧文本时先 grep 确认）；元素是 `<tspan>` 子文本（选父 `<text>` 的 id） |
| preserved_missing 非空 | edit_plan 误把不该改的元素列成目标；或目标被当成普通元素（如改分组会改其自身属性，必要时改子元素 id） |
| 编辑后文字没了/重叠 | 新文本更长：改字号/坐标或用 `move` 调整位置；不要删相邻元素 |
| 想要“改数据” | 不允许：量表数据只能改文字/样式/注释；数据图用创建流程重新绑定单元格 |
