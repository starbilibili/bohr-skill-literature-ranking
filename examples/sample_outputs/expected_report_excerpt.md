<!-- ILLUSTRATIVE_SYNTHETIC_EXAMPLE_ONLY -->

# screening_report.md 精选摘录（ILLUSTRATIVE_SYNTHETIC_EXAMPLE_ONLY）

以下表格摘自 examples/minimal_case 的真实本地合成输出（判定为预先编写），仅演示接口与表格结构，不代表官方测试集得分或排名；正式运行须以实际材料逐条重判。

## 主排序表（节选前 3 行，完整报告共 9 行）

| 位次 | 规范 ID (原 ID) | 题名 | 年份 | 决策 / 层级 | 得分 | 置信度 | 硬排除 / 陷阱 / 理由 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | R535bd210291dbc84 (R535bd210291dbc84, Re53c4ad3f700c902) | Canopy cooling along pedestrian routes | 2023 | include / core_evidence | 100 | high | 街道实测，树下和日照对照，测量高度可核实。 |
| 2 | Raec6f5db154a4e35 (Raec6f5db154a4e35, R63554dee24f08ef8) | Shade on city sidewalks | 2024 | include / core_evidence | 98.5 | high | 正午街道配对实测，有树与无树对照。 |
| 3 | R19fd7aad3e64cee4 (R19fd7aad3e64cee4) | Thermal transects across avenues | 2020 | include / core_evidence | 97.0 | high | 白昼行道树下与无遮挡地点对照实测。 |

## 去重归并与冲突裁定（节选）

| 左侧原始 ID | 右侧原始 ID | 归并依据 |
| --- | --- | --- |
| Re53c4ad3f700c902 | R535bd210291dbc84 | L1 doi |
| R63554dee24f08ef8 | Raec6f5db154a4e35 | L2 title/author/year |

| 规范 ID | 类型 | 冲突/意见 | 来源 | 裁定 |
| --- | --- | --- | --- | --- |
| R7e4550f183d5388f | 导出与正文冲突 | year: 导出 2017 → 正文 2022 | papers/P03_metadata_conflict.md | 原文标明 2022 年综述，保留导出的 2017 年实验记录供追踪。 |
| Raff5ed83529e21bc | 评审分歧 | Synthetic A: include（依据 title）；Synthetic B: exclude（依据 simulation） | 输入意见夹具 | A 据标题保留，B 据模拟排除。摘要支持 B。 |

## 六维分数与平局细则（节选前 2 行）

| 位次 | 规范 ID | Q匹配 | 对象 | 方法 | 证据 | 时间 | 元数据 | 陷阱/冲突扣分 | 复合分 | 硬条件/证据级/版本 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | R535bd210291dbc84 | 1 | 1 | 1 | 1 | 1 | 1 | 0 / 0 | 100 | 5 / 4 / version_of_record |
| 9 | Raff5ed83529e21bc | 0.2 | 0 | 0 | 0 | 1 | 1 | 25 / 0 | 0 | 1 / 4 / version_of_record |

## 排序与稳健性（结论行）

12 次 ±10% 权重扰动：Kendall τ [1.0, 1.0]，Top-k Jaccard [1.0, 1.0]，最大位次漂移 0（最敏感维度: question_alignment）

完整报告另含「逐条证据」引句坐标表与「待核查与限制」复核队列表；此处从略。
