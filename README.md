# 可复核文献筛选 1.0

需要 Python 3.9+。将整个目录作为 Skill 安装，保持 scripts、schemas、resources 和 examples 的相对位置。无须联网、配置账户或安装依赖。以下命令从包根执行，使用独立、可写的 work 与 output 目录。

1. 盘点并保存保底结果。
   `python3 -B scripts/ingest_and_dedup.py --input /input --work /app/work --output /app/output`
2. Agent 按 [操作指南](SKILL.md) 阅读原始任务与 screening_packet.md，撰写 /app/work/judgments.json。必要时执行 `python3 -B scripts/inspect_record.py --work /app/work --conflicts`。
3. `python3 -B scripts/rank_and_audit.py --work /app/work --case /input/case.json`
4. `python3 -B scripts/compile_outputs.py --work /app/work --output /app/output --case /input/case.json`
5. `python3 -B scripts/audit_and_gate.py --work /app/work --output /app/output --case /input/case.json`

交付 result.json 与五份配套文件。报告和简报供阅读，CSV 可再筛选，screening_audit.json 保存完整排序、证据、分数与敏感性，dedup_and_conflicts.json 保存原始字段及分歧来源。若自动门禁退出 2，先读工作区 gate_report.json，修复上游再执行后续步骤。

## 环境和限制

- 可选使用环境已有的 PyMuPDF、Poppler pdftotext、pypdf 或 PyPDF2、pdfminer.six，依次尝试，最后回退标准库。--stdlib-only 关闭增强。解析器不同可能改变复杂 PDF 的文本和页定位。纯标准库按流顺序读常用文本指令与 ToUnicode 映射，不支持 OCR、完整字体布局和所有压缩格式。
- YAML 仅支持常见映射、缩进和零缩进列表、简单行内列表与块文本。结构化导出优先用 UTF-8 JSON、BibTeX、RIS、CSV。文章支持 Markdown、TXT、HTML、XML、DOCX 正文及 TeX 纯文本。嵌套复杂格式须核对提取结果。
- 契约支持常见对象、数组、类型、枚举、必填与封闭属性。自由文字、组合模式、外部引用和跨字段语义需 Agent 逐条复核。封闭模式省略的明细仍可在完整审计中找到。若 case_id 与封闭契约冲突，保留输入标识并报告。
- 不接入数据库，不对快照外覆盖作推断。算法核验引句存在性，语义支持程度需读者复核。同名、近题和注册号关联尤其容易误合并。每个案例使用新工作目录。
- 规则维护见 [方法](resources/screening_methodology.md)。调整权重时另存 profile，记录版本、动机和对边界条目的影响。运行 `python3 -B scripts/self_check.py` 回归两种执行模式。示例复现见 [演示说明](examples/README.md)。代码和原创合成材料按 MIT 许可发布，外部输入权利归原权利人。
