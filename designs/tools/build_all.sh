#!/bin/sh
# 四块板子全部重新导出（不重新布线）。要 KiCad 9.0.9。用法：sh build_all.sh [python]
set -e
cd "$(dirname "$0")"
PY=${1:-python3}
$PY vendor_libs.py --check
$PY build.py --no-route
$PY build.py --no-route --rev B
$PY ctrl_ls_build.py --board --no-route
$PY mc_comm_build.py
