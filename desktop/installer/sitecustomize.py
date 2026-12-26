# -*- coding: utf-8 -*-
"""问渠电子随带的 Python 只认自己安装目录里的库：编译机上写死的路径、电脑上别的 Python 的库都不用"""

import os
import site
import sys

_here = os.path.dirname(os.path.realpath(__file__))
_bin = os.path.normpath(os.path.join(_here, "..", ".."))
site.ENABLE_USER_SITE = False
if sys.prefix == sys.base_prefix:
    sys.path[:] = []
    for _p in ("DLLs", "Lib", os.path.join("Lib", "site-packages")):
        site.addsitedir(os.path.join(_bin, _p))
