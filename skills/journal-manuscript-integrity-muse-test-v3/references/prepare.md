# 从材料建立审查任务

从 0.4.0 起，全部输出必须在版本库外。使用本人所有的 0700 私有目录，避免共享或同步位置。以下 O 必须是全新的运行目录。程序会在重定向日志之前先检查输出位置。

使用本机已有 python-docx、Pillow、lxml、pypdfium2、pdfplumber、pdftotext 与英文 Tesseract，不在审查过程中更新依赖。命令中的 S、PY、D、F、O 见 SKILL.md。保密项目把错误流写进本机受限日志，不把文件内容或可能含身份信息的路径打印到对话。

```sh
umask 077
"$PY" -IB "$S/scripts/muse_guard.py" "$O" || exit 1
"$PY" -IB "$S/scripts/muse_prepare.py" "$D" "$F" "$O/current" 2>"$O/prepare.err"
```

查看本地 current/base/case.json、run_manifest.json、numbered.txt、evidence/order.json、hr.json。空表记未评估。按实际材料列出主图、补图、正文、方法、表格、各版本的检查范围。身份信息从任务中排除，整稿、全量 OCR 和本机路径仅供本机使用。

按 [示例](../assets/panels-example.json) 的 seed 数组和 groups 对象分别保存为 seed.json、groups.json。按同一实验聚合必要的图文引用。用中性的英文和数字短编号，首字符为字母，最多 48 位。首行 focus 写清核对什么，不预填答案。每题最多四张图，尽量一次只核对一个可验证问题，复杂表格按行分段，保留表头和单位。每批 1 至 64 题，答案与输入合用 16384 上下文，High 最多生成 10240，长材料先拆分。

- P 表示 PDF 物理页，长边缩放为 600 单位，左上角为原点，矩形为左、上、右、下。W 为 Word 中 image数字.png 的原始像素。分别保留组名、轴、图例、比例尺及相邻标注。
- lines 从 1 起。可对句中不必要内容使用 excerpts，例如 {"12":["原文逐字摘录"]}。摘录须与原文逐字相同。分组引用为 L行号、P页号@说明、W编号@说明。跨题传递摘录、找不到位置或同名区域有歧义时先重做清单。

```sh
"$PY" -IB "$S/scripts/muse_join.py" "$O/seed.json" "$O/groups.json" "$O/bound" 2>"$O/join.err"
"$PY" -IB "$S/scripts/muse_panels.py" "$D" "$F" "$O/current/numbered.txt" "$O/bound/plan.json" "$O/input" 2>"$O/panels.err"
"$PY" -IB "$S/scripts/muse_inventory.py" "$O/current" "$O/input" "$O/inventory.json"
```

核对 bound/coverage.json、inventory.json 和 input/review.json。对未引用的行、页、Word PNG 逐一判断是否漏分配。页被引用不证明整页覆盖，其他格式图片、Word 浮动图、扫描件和裁剪边界须另核。本机的 inputs.json 绑定 DOCX、PDF 和编号正文。裁图后生成 input/sources.json，保存原始路径、版本、计划及任务包摘要。保留原件和计划，直至复审结束。切换版本或变更计划时另建目录重新生成，不手改原记录。旧版任务包或缺少来源的手工任务仅限本地人工核对。仅内置的固定合成示例可免来源文件。

有向量或数值检查时先在本机准备 metrics-plan.json，参见 [数值检查](muse-metrics.md)。

```sh
"$PY" -IB "$S/scripts/muse_metrics.py" "$F" "$O/current/numbered.txt" "$O/input/regions" "$O/metrics-plan.json" "$O/metrics.json" 2>"$O/metrics.err"
```

把具体题的升级需求写至可选 input/flags.json。示例为 {"Fig2":["numeric","conflict"],"Fig4":["critical"]}。numeric 表示额外数值复核，conflict 表示程序与图文结果冲突，complex 表示跨材料关系复杂，critical 表示影响主要结论。不要把真实姓名、样本编码、期望答案写入任务编号或标记。规则只读首行和有限的状态信号，未自动命中的疑难题通过这些标记补足。高风险未解问题需要由授权人员查看本地原件。
