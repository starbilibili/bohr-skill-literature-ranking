<!-- ILLUSTRATIVE_SYNTHETIC_EXAMPLE_ONLY -->
# final_reply_brief.md 精选摘录（ILLUSTRATIVE_SYNTHETIC_EXAMPLE_ONLY，合成示范节选，不代表官方测试集得分或排名）

## completed 示例（节选）

```text
# 文献筛选简报 · synthetic-canopy
Urban trees and daytime street air temperature cooling
**completed** · 仅限输入快照 · 原始 11 → 规范 9（合并 2）· 保留 5（核心 3 / 方法 1 / 背景 1）· 待定 1 · 排除 3 · k = 3
1. [core_evidence | 100 | high] Canopy cooling along pedestrian routes (2023) — 街道实测，树下和日照对照，测量高度可核实。 [锚点: R535bd210291dbc84 p1:L1 Paired street sensors measured daytim...]
拦截: 硬排除 0 条；错标纠正 2 条（R7e4550f183d5388f year: 导出 2017 → 正文 2022）；评审分歧 1 条（Raff5ed83529e21bc 已裁定）
敏感性: 12 次 ±10% 权重扰动：Kendall τ [1.0, 1.0]，Top-k Jaccard [1.0, 1.0]，最大位次漂移 0（最敏感维度: question_alignment）
待核查: R890b446fa3f5518e 请补查摘要或原文，确认对象和研究设计是否符合标准。
产物: result.json / screening_report.md / ranked_candidates.csv / screening_audit.json / dedup_and_conflicts.json / final_reply_brief.md
```

## partial / 零纳入降级示例（judgments 为空时的真实输出节选）
```text
**partial** · 仅限输入快照 · 原始 11 → 规范 9（合并 2）· 保留 0（核心 0 / 方法 0 / 背景 0）· 待定 9 · 排除 0 · k = 3
1. [needs_human_review | 0 | low] Thermal transects across avenues (2020) — No semantic assessment [锚点: 无]
待核查: 阻断 23 项: G4 Raff5ed83529e21bc unresolved opinions；…（完整清单见工作区 partial_checkpoint.json 与 gate_report.json）
```
