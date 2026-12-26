#!/bin/sh
# 四块板子的计算书、板子报告、板子模型文件全部重写。要 KiCad 9.0.9、ngspice、CalculiX。
# 改了检查规则、器件数据、工艺能力表之后跑。用法：sh designs/tools/reports.sh [python]
set -e
cd "$(dirname "$0")/../.."
PY=${1:-python3}
CAP=examples/factories/example-smt.yaml
model() { $PY -m wqeda.model_io designs/$1/kicad/$1.kicad_pcb designs/$1/report/board-model.json.gz; }
for n in drv-joint drv-joint-b ctrl-ls mc-comm; do model $n; done
for n in drv-joint ctrl-ls mc-comm; do $PY -m wqeda.calcbook designs/$n/design.yaml --out designs/$n/calc; done
A=designs/drv-joint
$PY -m wqeda.report $A/design.yaml --factory $CAP --out $A/report --calc ../calc/calc.html --drc $A/out/drc.json \
  --gerber $A/out/gerber.zip --bom $A/out/bom.csv --cpl $A/out/pos.csv
B=designs/drv-joint-b
$PY -m wqeda.report $B/variant.yaml --factory $CAP --out $B/report --drc $B/out/drc.json \
  --gerber $B/out/gerber.zip --bom $B/out/bom.csv --cpl $B/out/pos.csv
# 平缝机控制器的计算书在 report/ 里也要一份：数字工厂“电路板设计”页直接打开 report/calc.html
C=designs/ctrl-ls
$PY -m wqeda.report $C/design.yaml --factory $CAP --out $C/report --drc $C/out/drc.json
D=designs/mc-comm
$PY -m wqeda.report $D/design.yaml --factory $CAP --out $D/report --calc ../calc/calc.html --drc $D/out/drc.json \
  --gerber $D/out/gerber.zip --bom $D/out/bom.csv --cpl $D/out/pos.csv
# 生产资料：贴片程序、扎针表、在线测试、功能测试（E6）
for n in drv-joint drv-joint-b ctrl-ls mc-comm; do
  f=designs/$n/design.yaml; [ -f $f ] || f=designs/$n/variant.yaml
  $PY -m wqeda.mfg $f --board designs/$n/report/board-model.json.gz --out designs/$n/mfg
done
# 12 V 示例故意有不通过的项，calcbook 因此以 1 退出：放最后，不能挡住前面的
$PY -m wqeda.calcbook examples/mc-comm-12v/variant.yaml --out examples/mc-comm-12v
