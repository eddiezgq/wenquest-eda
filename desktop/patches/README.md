# 对 KiCad 9.0.9.1 源码的补丁

母体：<https://github.com/KiCad/kicad-source-mirror> 标签 `9.0.9.1`。`series.txt` 一行一个，按顺序打。KiCad 是 GPL-3.0，补丁同样按 GPL-3.0 公开。

| 补丁 | 改了什么 |
| --- | --- |
| `0001-panel.patch` | 电路板、原理图编辑器右边各加一栏“WenQuest”，显示本机引擎的网页；“视图 → 面板”里能开关。引擎是单独的程序，关了 KiCad 它自己退出 |
| `0002-name.patch` | 窗口标题、“关于”、程序说明换成问渠电子（写明由 KiCad 改来、和 KiCad 官方无关）；设置和文档放自己的文件夹，不碰电脑上官方的 KiCad；进程间接口缺省打开 |
| `0003-start.patch` | 启动页最上面加一项“WenQuest Electronics”：点一下开电路板编辑器和问渠面板；没开工程时自动用“文档”里的 WenQuest 工程；第一次打开不问问题；第二个窗口的面板也连得上（E9） |

图标在 `desktop/branding/`，编译前盖到源码的同名文件上。文件格式里写的 “KiCad” 不改，免得别的软件认不出。
