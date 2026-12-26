# CLAUDE.md — wenquest-eda（问渠电子）

AI 原生电子设计与制造平台：以 KiCad 9 为母体（只打必要的补丁，ADR-0001），设计的源头是四层设计描述（YAML），KiCad 文件由它生成。功能块和元器件是“端口 + 参数 + 包络”；凡影响“能不能用”的判断都由确定性代码做，AI 只提议。总计划 `docs/plan.md`，决策 `docs/adr/`。项目负责人：Guoqing (Eddie) Zhang。

## 开工前必读

1. `STATUS.md`（总控指令先处理）。
2. `docs/plan.md` 当前阶段那一节；`docs/实施细则/` 最新一份和没标“已完成”的。
3. 读完用一两句话告诉 Eddie：现在在哪个阶段、做到哪、还剩什么。

## 工作方式

- 先定方案再施工：每阶段（E0–E7）先写 `docs/实施细则/E<n>_…md`（决定、规则、交付物、施工顺序与验收），Eddie 确认后才写代码；有偏差先写回细则。
- 范围、接口、schema、检查规则的变更：先改 `docs/plan.md` 或写 ADR，再改代码。
- 从 `main` 开分支 `e<阶段>/<简述>`，走 PR，不直接推 `main`；提交信息 `E<阶段>: <做了什么>`。
- 同一个 PR 不同时改 `wqeda/schema/*.schema.json` 和实现代码。
- 和 Eddie 交流用中文，结论先行，少术语；代码、注释可中文（沿用现有风格）。

## 必须遵守

- 判定（`wqeda/checks/` 等，见 `tests/test_purity.py`）是纯函数：不联网、不调 AI、不读数据库。
- 不编造器件参数：缺数据就不写该字段，结果判“未知”，不得判“通过”；示例值标“示例值”。
- 不得修改 `tests/golden/` 的预期结果来让测试通过；不得跳过、删除、弱化已有测试和检查。
- 测试不联网、不调用真实 LLM；要 KiCad pcbnew 的测试没有 KiCad 就跳过或在 `kicad.yml` 里跑。
- `designs/` 是三块真板子的源头（ADR-0008）。改设计改 `design.yaml` / `variant.yaml`，再 `sh designs/tools/build_all.sh` 重新导出，一起提交；不手改 `out/`、`.kicad_sch`。电路数值由 WenQuest 电子会话定，固件、下单文件归那边。
- KiCad 锁 9.0.9；换版本单独一个 PR，按 ADR-0008 第 5 条核对。
- 仓库公开：密钥、密码、服务器口令、企业数据（含 DEE 和任何客户物料清单）、未发表论文的关键结论不进仓库。
- 不开租用 GPU；安装包规矩同问渠 CAD（两次之间至少一周、只在 Eddie 要时出、上线前不登记下载页）。

## 命令

```bash
pip install -r requirements-dev.txt
python -m ruff check .          # 必须过
python -m pytest -q tests       # 装上 KiCad 9、ngspice、CalculiX 才是全套
sh designs/tools/build_all.sh   # 重新导出三块板子（KiCad 9.0.9）
```

## 总控协议（2026-11-24 起，所有窗口必须遵守；规则全文在私有仓库 eddiezgq/wenquest-hq 的 RULES.md）

- **开工**：先读本仓库 `STATUS.md`。"总控指令"里有未处理的，先处理或说明为什么不处理。
- **收工**（每次推送前）：更新 `STATUS.md`，30 行以内：本次完成、下一步、卡点、跨仓库需求（写成 `→ 仓库名：要什么`）、本会话模型。
- 跨仓库的事不口头交接，一律写进双方 `STATUS.md` 的"跨仓库需求"。
- 开发阶段：不做客户、市场、招标相关工作；只做 Eddie 和总控交代的任务，新想法写进"待议"，不擅自开工。
- 额度：子代理和例行检查默认用 Sonnet，Opus 留给设计、写作、审稿、疑难排错；不开租用 GPU；全量重建、批量渲染、一次开 3 个以上子代理先问 Eddie；重的 Actions 任务（装 KiCad、安装包）不在 PR 和 push 上重复跑。
- **错一次，补一测**（RULES v6 §5，2026-12-25 起）：任何问题修好，同时加一条能抓住它的测试（PR 或提交说明写明“这条测试修之前红、修之后绿”）；没有测试的修复不合并。用户（含 Eddie）先发现的问题，还要写明以后哪一项检查会先发现它。
- **对标表内免逐轮确认**（RULES v6 §5）：本仓库已批对标表里的项，写完细则就施工、周报汇报，不再逐轮等 Eddie 确认；对标表之外的新功能、新产品照旧先确认。
- 规则妨碍工作时，在 `STATUS.md` 的"规则反馈"写一行，由每周一的巡检汇总给 Eddie。
