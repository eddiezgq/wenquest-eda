# 裸编出来的 KiCad（还没放引擎和库）：从启动页点进电路板编辑器。desktop-build.yml 用
#   start_bare.ps1 -Out C:\k\out -Shots C:\shots [-Allow "窗口标题"]   Allow：旧程序里已知会问的窗口，按掉接着往下试
param([string]$Out, [string]$Shots, [string]$Allow = "")
$repo = (Resolve-Path "$PSScriptRoot\..\..").Path
New-Item -ItemType Directory -Force $Shots | Out-Null
$tpl = "$Out\share\kicad\template"; New-Item -ItemType Directory -Force $tpl | Out-Null
$fake = foreach ($n in "fp", "sym") { $f = "$tpl\$n-lib-table"; if (-not (Test-Path $f)) { Set-Content $f "($($n)_lib_table`n  (version 7)`n)"; $f } }   # 库打安装包时才放，先垫两张空表
& "$Out\bin\python.exe" "$repo\desktop\installer\start_page.py" "$Out\bin" $Shots "$repo\designs\mc-comm\kicad\mc-comm.kicad_pcb" --bare "--allow=$Allow"
$bad = $LASTEXITCODE
$fake | Where-Object { $_ } | Remove-Item
exit $bad
