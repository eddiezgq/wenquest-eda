# 从 KiCad 官方库抽出来的符号和封装

三块板子用到的那一小部分，来自 KiCad 9.0.9 官方库（`kicad-symbols`、`kicad-footprints` 9.0.9）。由 `designs/tools/vendor_libs.py` 抽取，不要手改。

为什么放一份：官方库随 KiCad 升级会变，变了重新生成的原理图就不一样（ADR-0008）。

许可：KiCad 官方库是 CC-BY-SA 4.0，另带例外条款——用这些库画的设计不受 CC-BY-SA 约束。原文见 <https://www.kicad.org/libraries/license/>。抽取时没有改内容；符号文件重新排过版，封装文件逐字照拷。
