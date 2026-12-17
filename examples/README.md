# 合成示例

从包根运行 `python3 -B examples/run_minimal_demo.py`，或追加 `--stdlib-only`。
`--keep-out DIR`（与 `--dest` 等价，二者同传须一致）把 work 与 output 保留在包外指定目录；
运行结束打印首屏摘要框（总览计数、Top-3、硬排除/冲突摘要、Kendall τ 范围、7/7 gates、输出目录），末行打印该目录。
脚本执行盘点（含空值骨架与 partial 检查点）、写入手工示范判定、排序、编译和门禁。实际使用时由 Agent 根据当前材料替代示范判定。

minimal_case 中的标识、文献与意见均为虚构。P01 有重复，P04 有早期版本，P02 题名误导且两方有分歧，P03 由原文纠正导出，P06 需要补查。
sample_outputs 仅展示接口示例，禁止作为正式答案：

- `expected_result_example.json`：与示范 `result.json` 完全一致（含 `_example_notice`）。
- `expected_report_excerpt.md`：报告主排序表、去重与错标对照表、六维打分与稳健性表节选。
- `expected_brief_excerpt.md`：五块简报节选，另含一条 partial/零纳入降级示例。

复算标题对照时，对同一批规范记录按题名与研究问题的分词集合 Jaccard 降序排列，同分按规范 ID 升序。教学目标核心文献为 P01、P04、P09，重复后缀 b 归回原编号。在前三项统计核心命中数，并按二元相关度除以 log2(位次+1) 累加，与三项全命中折损增益之比为 nDCG@3。
