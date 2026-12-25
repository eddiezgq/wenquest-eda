# STATUS — wenquest-eda（问渠电子）
> 窗口协议：开工先读本文件；收工更新本文件（30 行以内）。规则见 eddiezgq/wenquest-hq/RULES.md。
最后更新：2026-12-25（总控建仓，E0；Opus 5.5）

## 总控指令
- [ ] 2026-12-25 总控：**本仓库由原“AI 原生 FreeCAD 零件库”主窗口接手，做问渠电子 V1**（Eddie 12-25 09:50“好，搞好就立即开始”，D1–D5 全按建议，见 `docs/adr/0001–0005`）。按顺序：
  ① **E0 收尾**（12-25–1-1）：总控已完成拆仓（18 个提交历史）、三块真板子快照、计划定稿、ADR、CI（见“本次完成”）。剩：`ruff` 存量 197 条清零（只改格式与明显错误，不改行为；分小 PR）；`kicad.yml` 首跑（run 51803068304）装上 KiCad 9 后 6 项红：`wqeda/readers/kicad.py` 按 KiCad 7 的 pcbnew 写，KiCad 9 里 `PAD.GetSolderMaskExpansion()`、`GetEffectivePolygon()` 要层参数（`aLayer`）——改成 KiCad 9 写法（兼容 7 可不要，母体锁 9），修好后删掉 `kicad.yml` 里那步的 `continue-on-error`。
  ② **写《实施细则 · E1 模型定稿》**（`docs/实施细则/E1_模型定稿.md`，体例照 freecad-ai-parts 的细则）：设计描述 L1–L4 定 1.0、元器件 schema、功能块 schema、工艺能力表 1.0、golden v1（正确 / 错误各约 20 例）；**并定 ADR-0002 留的两件事**：①设计描述源头放哪、WenQuest 怎么按版本号引用（线上产物路径不变）；②产物一致回归（三块板子重新生成一字不差）怎么在 CI 里跑、生成脚本 `factory/designs/tools/` 迁不迁。写好交 Eddie 确认，确认后才施工（1-2 起）。
  ③ 和 WenQuest 电子会话的分工沿用 11-06：平台归本仓库；数字工厂、芯片、固件、教学内容和板子的电路数值归 WenQuest。改引擎的事两边 STATUS 都登记。
  做完在本行写结果。

## 本次完成（12-25 总控）
- `git subtree split` 把 WenQuest `eda/` 的 18 个提交迁到本仓库根（源提交 WenQuest e2e7872f3）。
- `designs/`：ctrl-ls、drv-joint、drv-joint-b 从 WenQuest 拷来（50 MB）；测试和两个示例变体改指这里。
- 测试：86 过、15 跳过、4 失败——4 项都是 `pcbnew` 缺（ModuleNotFoundError），与 WenQuest 里同一套测试结果相同；`kicad.yml` 装 KiCad 9 后跑全套。
- `docs/plan.md`（V1 计划定稿，新日期 E0 12-25 → E7 4-16）、`docs/adr/0001–0005`、`CLAUDE.md`、CI（`ci.yml` 每次 PR / push：ruff 报告 + pytest；`kicad.yml` 只在 main 推送和手动时装 KiCad 9）。

## 下一步
- E1 模型定稿 1-2 – 1-8；E2 元器件库 1-9 – 1-29；E5 桌面版 1-9 起并行。

## 卡点
- 无。

## 跨仓库需求
- → WenQuest：过渡期 `eda/` 两份并存；WenQuest 改引擎请同时登记到本文件，E1 定按版本号引用后删 WenQuest 那份。

## 待议
- 芯片一线（E3 之后另开窗口）。

## 规则反馈
