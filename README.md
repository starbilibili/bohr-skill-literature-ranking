# 可复核文献筛选 2.0

需要 Python 3.9+。将整个目录作为 Skill 安装，保持 scripts、schemas、resources 和 examples 的相对位置。无须联网、配置账户或安装依赖。

## 3 步换成你自己的文献快照

1. 把 case.json（研究问题、纳排口径、top_k、output_contract）、task.md 与导出/正文文件放进一个只读输入目录。
2. 用下方无状态命令跑 Step 1 盘点，在生成的空值骨架上逐条填真实判定（参考 judgments_guide.json 与 screening_packet.md）。
3. 依次跑排序、编译、门禁；退出 0 后按 final_reply_brief.md 答复，退出 2 则按 gate_report.json 的 next_actions 修复后重跑。

## 无状态命令（每个新 shell 直接整段执行）

```sh
export PYTHONDONTWRITEBYTECODE=1
S="${SKILL_DIR:-/skills/weekly-skill}"; [ -d "$S/scripts" ] || S="$(pwd)"
[ -d "$S/scripts" ] || { echo "Invalid SKILL_DIR: $S" >&2; exit 2; }
I="${INPUT_DIR:-/input}"; C="$I/case.json"; W="${WORK_DIR:-/app/work}"; O="${OUTPUT_DIR:-/app/output}"
mkdir -p "$W" "$O"
python3 -B "$S/scripts/ingest_and_dedup.py" --input "$I" --case "$C" --task "$I/task.md" --work "$W" --output "$O" --emit-skeleton
python3 -B "$S/scripts/inspect_record.py" --work "$W" --summary --max-chars 3500
python3 -B "$S/scripts/rank_and_audit.py" --case "$C" --work "$W" --json
python3 -B "$S/scripts/compile_outputs.py" --case "$C" --work "$W" --output "$O"
python3 -B "$S/scripts/audit_and_gate.py" --case "$C" --work "$W" --output "$O" --json
```

- `--emit-skeleton`：Step 1 默认即写 $W/judgments_skeleton.json（超 30 条自动分批）与 judgments_guide.json；骨架只预填真实 canonical_id、null 六维分与触发的冲突空键，TODO/待填等占位符会被排序与门禁显式拦截。
- `inspect_record.py --summary / --packet --offset N --max-chars 3500`：所有输出严格限流并给出续读命令，防单轮 4096-token 爆窗。
- `rank_and_audit.py --json` / `audit_and_gate.py --json`：小于 3500 字符的结构化诊断（blocking_details 含 fix_hint、next_actions）。
- `examples/run_minimal_demo.py --keep-out DIR`：包外保留合成示范的 work 与 output 并打印首屏摘要框。
- `scripts/self_check.py`：离线双模式回归，默认与 `--stdlib-only` 输出逐位一致的 core_sha256；`--strict-github` 需联网，校验 GITHUB_URL.txt 单行 URL 与仓库/main 分支 SKILL.md 匿名双 HTTP 200。

## 配置与限制

- 配置一律用合法 JSON（case.json、judgments*.json、--projection、自定义 rubric profile）；rubric 复制 resources/default_rubric_profile.json 修改后在盘点与排序都传 --rubric。
- 交付 result.json 与五份配套文件；工作区另有 partial_checkpoint.json（契约见 schemas/partial_checkpoint.schema.json）记录不完整范围。
- 可选增强 PDF 阅读器（PyMuPDF、Poppler、pypdf/PyPDF2、pdfminer.six）按序尝试，--stdlib-only 关闭增强；纯标准库不支持 OCR 与全部压缩格式。YAML 仅支持常见映射与列表，结构化导出优先 UTF-8 JSON、BibTeX、RIS、CSV。
- 契约支持对象、数组、类型、枚举、必填、封闭属性、allOf/anyOf/oneOf、布尔子模式与本地 $ref；自由文字与跨字段语义需 Agent 逐条复核。
- 不接入数据库，不对快照外覆盖作推断；算法核验引句存在性，语义支持程度需读者复核。每个案例使用新工作目录。
- 规则维护见 resources/screening_methodology.md；操作细节见 SKILL.md；示例复现见 examples/README.md。代码与原创合成材料按 MIT 许可发布，外部输入权利归原权利人。
