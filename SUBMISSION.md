## 好任务

科研人员面对 50–500 条跨库导出记录时，手工去重预印本/正式版、逐篇核验关键词陷阱与正文错标常需数小时；朴素词面排序易把关键实证埋至 40 位以后，甚至把综述、温室模拟顶进前 3，直接放大漏读与误读成本。
本作品面向已有研究问题、纳排口径与有限文献快照的初筛：保留每条原始编号，区分核心证据、方法参考、背景、待定与排除，并让每个名次都能回查原文核验引句。
**能力边界：本作品仅处理给定有限文献快照与标注口径，不联网检索外部数据库、不宣称全局召回、不替代真人专家复核。**

## 好作品

60 秒开箱复现（Python 3.9+ 纯标准库、零第三方依赖，示范运行 < 2s，适配 64 req / 900s / 4096 tok 预算）：

```sh
python3 -B examples/run_minimal_demo.py --stdlib-only --keep-out /tmp/s5_demo
python3 -B scripts/self_check.py --stdlib-only
```

真实首屏摘录：`原始 11 → 规范 9（合并 2）· 保留 5 · 待定 1 · 排除 3`、`Top-3: P01 100, P04 98.5, P09 97.0`、`7/7 gates passed`、`PASS files=30 … core_sha256=2e86f9ff…`（默认与 --stdlib-only 的 64 位指纹逐位一致）。

极简 result.json 契约片段（完整契约见 examples/minimal_case/case.json）：

```json
{"case_id": "synthetic-canopy", "status": "completed",
 "summary": {"raw": 11, "canonical": 9, "merged": 2, "include": 5, "maybe": 1, "exclude": 3},
 "top_k": 3, "ranked_candidates": [{"rank": 1, "canonical_id": "R535bd210291dbc84",
   "decision": "include", "tier": "core_evidence", "composite_score": 100}],
 "evidence": [], "uncertainty": [], "sources": [], "change_records": []}
```

七项门禁编号清单：G1 记录守恒；G2 算分与平局复算；G3 引句定位与参考区隔离；G4 归并边与冲突处置；G5 output_contract 校验；G6 诚实声明与反占位符；G7 六产物跨文件一致。任一失败退出 2，保留富内容 partial 结果并写工作区 partial_checkpoint.json，绝不伪造完成。
输出目录精确交付 6 份：result.json、screening_report.md、ranked_candidates.csv、screening_audit.json、dedup_and_conflicts.json、final_reply_brief.md；空值骨架、填写向导与检查点全部留在工作目录。
Agent 在 Step 1 生成的空值骨架 judgments_skeleton.json 上填真实裁决（占位符被显式拦截），脚本反查引句、复算六维加权分与六级平局，并做 12 次 ±10% 权重扰动检查阅读顺序敏感性。

生态复用：领域无关、MIT 许可，仅替换输入目录、--rubric（自定义六维权重/层序/状态别名）与 --projection（任意 Schema 点路径映射）即可接入新学科、新标签、新语种：

```sh
python3 -B scripts/ingest_and_dedup.py --input /input --case /input/case.json --work /app/work --output /app/output --emit-skeleton
python3 -B scripts/rank_and_audit.py --case /input/case.json --work /app/work --rubric /app/work/my_profile.json --json
python3 -B scripts/compile_outputs.py --case /input/case.json --work /app/work --output /app/output --projection '{"shortlist":"top_candidates"}'
```

## 好效果

**仅为本地合成验证（n=9，判定为预先编写），不代表官方测试集得分或排名，无官方分数、无平台白板对照。**

指标口径：二元相关性（核心实证 P01/P04/P09 记 1，其余记 0）；阅读深度 = 按顺序读到最后一篇核心实证时的位次。对照基线为题名与问题分词集合 Jaccard 降序。

| 排序方式 | 前三位 | 核心命中 | Precision@3 | nDCG@3 | 阅读深度 |
|---|---|---:|---:|---:|---:|
| 题名相似度 | P02、P03、P08 | 0/3 | 0.0 | 0.0 | 9 |
| 语义判定与脚本排序 | P01、P04、P09 | 3/3 | 1.0 | 1.0 | 3 |

陷阱拦截与权重扰动 Before/After（同一合成批次）：

| 记录 | Before（词面/导出直觉） | After（证据与脚本复算） |
|---|---|---|
| P02 | 题名命中 5 个关键词，词面第 1 | 正文短引 simulation predicts leaf temperature in greenhouse seedlings → 排除并裁定 A/B 分歧 |
| P03 | 导出 2017 experiment | 正文 Published: 2022 / Study type: review 纠偏 → 按背景保留 |
| P08 | 题名高度匹配 | year=2012 早于时间窗 → 超窗排除 |
| ±10% 逐维扰动 | 阅读顺序可能漂移 | Kendall τ = 1.0，Top-3 Jaccard = 1.0，最大位移 0 |

诚实边界：1 条待定（P06 缺摘要与年份，进入复核队列并给出最小核查问题）；对抗抽查中伪造引句与参考区引句均被 G3 拒签（退出 2 保留 partial，不降级为伪造完成）。
以上为接口与规则演示，不是准确率估计；小样本无法推断陌生材料上的表现、实际节省时间或官方排名。复算方法见 examples/README.md。
