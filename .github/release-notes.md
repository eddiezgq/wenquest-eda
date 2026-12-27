**问渠电子 {version}，测试版。** 电路板设计软件，由 KiCad 9.0.9.1 改来，右边多一栏问渠面板：写一句话出板子，检查板子能不能用，导出给工厂的资料。64 位 Windows 10（1809 以后）或 11。双击安装包；Windows 拦一下时点“更多信息 → 仍要运行”。授权码在官网下载页领。AI 起草的设计未经硬件验证，不能直接投产。

**WenQuest Electronics {version}, beta.** Circuit board design software based on KiCad 9.0.9.1, with a WenQuest panel that turns a written request into a board, checks whether it will work and exports files for the factory. 64-bit Windows 10 (1809 or later) or 11. Double-click the installer; if Windows stops it, click “More info”, then “Run anyway”. Get a licence code on the WenQuest downloads page. Designs drafted by AI are not verified on hardware and are not ready for production.

**1.2.0 有什么新的**：需求点名要的接口，AI 不能再找理由跳过；多余的电源块会退回；导出的资料包里，计算书、测试表、贴片程序都有英文版；建库命令有英文。`-cn` 是国内版，AI 只用 DeepSeek；两版只装一个，后装的盖掉先装的。

**New in 1.2.0**: the AI can no longer explain away an interface you asked for by name; unused supply blocks are sent back; the exported package has the calculations, test lists and placement program in English; the part library command works in English. The `-cn` installer is the edition for China and uses DeepSeek only. Install one edition; the second replaces the first.

**源代码 / Source**：对 KiCad 的改动在 `desktop/patches`，编译方法在 `.github/workflows/desktop-build.yml`（提交 {commit}）；KiCad 原源代码在 https://gitlab.com/kicad/code/kicad ，标签 9.0.9.1。 *Changes to KiCad are in `desktop/patches` and the build recipe is in `.github/workflows/desktop-build.yml` at commit {commit}. The original source is at https://gitlab.com/kicad/code/kicad , tag 9.0.9.1. This is not an official KiCad release.*
