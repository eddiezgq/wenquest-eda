# ADR-0002 拆成独立仓库 wenquest-eda

- 状态：已接受（Eddie 2026-12-25 09:50“好”；12-25 Eddie 建好公开仓库）
- 决定：
  1. WenQuest 的 `eda/` 连 18 个提交的历史（`git subtree split`，源提交 WenQuest `e2e7872f3`）迁到本仓库根目录。
  2. 三块真板子（`ctrl-ls`、`drv-joint`、`drv-joint-b`）从 WenQuest `factory/designs/` 拷进本仓库 `designs/`，作测试样板和回归基准。
  3. **过渡期**：WenQuest 的 `eda/`、`services/eda`、`factory/designs` 不动，线上照旧；电子会话改板子仍改 WenQuest 那份。E1 定同步规矩（建议：设计描述的源头迁到本仓库，WenQuest 按版本号取），定之前本仓库 `designs/` 是 12-25 的快照，不得单方面改。
  4. WenQuest 改为按版本号引用本仓库，放在 E1 做，验收条件：线上问渠电子页面、`/fct`、固件读的产物路径都不变。
- 后果：平台和教学平台分开管、分开开窗口；过渡期两份代码，改引擎要同时登记到两边 `STATUS.md`。
