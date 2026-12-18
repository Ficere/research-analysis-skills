# 读取 PDF / DOCX / 图片 / 日志 / 代码与论文

`analyze.py` 只自动解析表格类文件（CSV/TSV/XLSX/MAT/JSON）。其余材料要用平台提供的工具读，
读到之后**写进 `sources` 与对应结论**，但不要在报告里编造没读到的数字。

## 1. PDF / DOCX（论文、SOP、批记录、报告）

1. 优先用平台的 `pdf-text-tool`（或环境里的 `pdftotext`）取文字层；扫描件/无文字层用 `pdf-render-tool`
   渲染页面 + `ocr-tool` 识别。
2. 记录：文件名、页/段位置（如 `paper.pdf p.3 Results`）、你引用的原话或数值；写进 `sources[].notes`
   或 `uncertainties`。
3. 论文里的阈值/方法/单位（如检测波长、流动相、校准范围、LOD/LOQ、统计方法）可以用来**解释**输入
   数据里的异常（例如标准品超出线性范围），但必须写"论文报告…"并标来源页；不能把论文数字当本批
   测量值。
4. 扫描件 OCR 出错（单位、上标、小数点）要标 `uncertainties`；拿不准的不写结论。

## 2. 图片（曲线、图谱、凝胶、显微、示意图）

1. 用 `pdf-render-tool`/read 看原图；需要读数时说明是目测近似，或明确"仅作定性"。
2. 图谱（HPLC/UV/IR/NMR…）的峰位/峰面积若没有提供数值表，不要臆造读数；只写"图中显示…"并标
   `uncertainties`；如任务要求定量，用工具/脚本从原图提取并记录方法。
3. 图与表冲突时：以原始数值表/仪器导出为准，把冲突写进 `uncertainties`（不要静默选一个）。

## 3. 日志 / 设备导出 / 代码（.m/.py）

1. 用 `read`/`grep` 查批号、时间、报警、通道、温度、波长、增益、采样率；这些支撑
   `equipment_materials` 与复核步骤。
2. `.m`/`.py` 脚本可以说明列含义/单位/预处理（例如去趋势、平滑、归一化）。如果脚本做了预处理，
   在 `limitations` 写"数据可能已平滑/去趋势，异常判定按处理后口径"。
3. 日志时间与数据时间不一致/跨批次时，写进 `equipment_materials` 与 `uncertainties`。

## 4. `sources` 的写法

```json
{"file": "paper.pdf", "role": "original paper (methods/units)", "notes": "p.3 reports calibration range 0.1-10 ug/mL; p.5 reports LOD"}
```
每个你实际用到的文件都要有一条；没读到的不要列。`role` 取值示例：raw_traces、workbook、metrics_json、
paper、protocol、instrument_log、code、figure。
