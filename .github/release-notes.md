**问渠电子 {version}，测试版。** 电路板设计软件，由 KiCad 9.0.9.1 改来，右边多一栏问渠面板：写一句话出板子，检查板子能不能用，导出给工厂的资料。64 位 Windows 10（1809 以后）或 11。双击安装包；Windows 拦一下时点“更多信息 → 仍要运行”。授权码在官网下载页领。AI 起草的设计未经硬件验证，不能直接投产。

**WenQuest Electronics {version}, beta.** Circuit board design software based on KiCad 9.0.9.1, with a WenQuest panel that turns a written request into a board, checks whether it will work and exports files for the factory. 64-bit Windows 10 (1809 or later) or 11. Double-click the installer; if Windows stops it, click “More info”, then “Run anyway”. Get a licence code on the WenQuest downloads page. Designs drafted by AI are not verified on hardware and are not ready for production.

**1.2.1 修了什么**：1.2.0 在英文版 Windows 上点“出板子”会报错、出不了板，已修好；进度和报错一直显示在面板最上面，按钮上有计时；帮助补上了怎么打开面板。`-cn` 是国内版，AI 只用 DeepSeek；两版只装一个，后装的盖掉先装的。装着 1.2.0 的，直接装在原来的位置，授权码不用重填。

**Fixed in 1.2.1**: in 1.2.0, “Make the board” failed on English Windows. It now works. Progress and errors stay visible at the top of the panel, and the button shows the elapsed time. The help now explains how to open the panel. The `-cn` installer is the edition for China and uses DeepSeek only. Install one edition; the second replaces the first. If you have 1.2.0, install over it; your licence code is kept.

**源代码 / Source**：对 KiCad 的改动在 `desktop/patches`，编译方法在 `.github/workflows/desktop-build.yml`（提交 {commit}）；KiCad 原源代码在 https://gitlab.com/kicad/code/kicad ，标签 9.0.9.1。 *Changes to KiCad are in `desktop/patches` and the build recipe is in `.github/workflows/desktop-build.yml` at commit {commit}. The original source is at https://gitlab.com/kicad/code/kicad , tag 9.0.9.1. This is not an official KiCad release.*
