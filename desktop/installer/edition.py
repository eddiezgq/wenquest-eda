# -*- coding: utf-8 -*-
"""装好的是哪一版（accept.ps1 用）：python edition.py <安装文件夹> intl|cn。国内版连第三方库一起扫一遍"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import bundle  # noqa: E402

app, want = os.path.join(sys.argv[1], "wenquest"), sys.argv[2]
mark = os.path.join(app, "desktop", "EDITION")
got = "intl"
if os.path.exists(mark):
    with open(mark, encoding="utf-8") as f:
        got = f.read().strip()
if got != want:
    raise SystemExit("要的是 {}，装的是 {}".format(want, got))
left = bundle.scan(app) if want == "cn" else []
if left:
    raise SystemExit("国内版里还有不该有的字样：\n" + "\n".join(left))
print("版本", got)
