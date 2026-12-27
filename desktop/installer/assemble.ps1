# 拼安装内容：编好的 KiCad + 官方元件符号和封装库 + 问渠引擎和它要的程序
#   pwsh assemble.ps1 -Kicad <编好的文件夹> -Tools <tools.sh 的输出> -Out C:\pkg -Version 0.1.0-beta
param([Parameter(Mandatory)][string]$Kicad, [Parameter(Mandatory)][string]$Tools, [Parameter(Mandatory)][string]$Out, [Parameter(Mandatory)][string]$Version, [ValidateSet("intl", "cn")][string]$Edition = "intl")
$ErrorActionPreference = "Stop"; $ProgressPreference = "SilentlyContinue"
$repo = (Resolve-Path "$PSScriptRoot\..\..").Path
function Get-Checked($url, $file, $sha) {
  Invoke-WebRequest -UseBasicParsing $url -OutFile $file
  if ((Get-FileHash $file).Hash -ne $sha) { throw "校验码不对：$url" }
}
New-Item -ItemType Directory -Force $Out | Out-Null
Move-Item "$Kicad\*" $Out
$tmp = Join-Path ([IO.Path]::GetTempPath()) "wq-libs"; New-Item -ItemType Directory -Force $tmp | Out-Null
foreach ($l in @(
    @("symbols", "87c8f7957986888a7a25bc0d8de46ec833df6455eab7ec41d5fc3b2925823c58", "sym-lib-table"),
    @("footprints", "361ee4489be9ac27040b3037b277cad297407515322ed290a9ee42b889d0beb6", "fp-lib-table"))) {
  $n = "kicad-$($l[0])-9.0.9.1"
  Get-Checked "https://gitlab.com/kicad/libraries/kicad-$($l[0])/-/archive/9.0.9.1/$n.tar.gz" "$tmp\$n.tar.gz" $l[1]
  tar -xzf "$tmp\$n.tar.gz" -C $tmp; if ($LASTEXITCODE -ne 0) { throw "解包 $n" }
  $dst = "$Out\share\kicad\$($l[0])"; New-Item -ItemType Directory -Force $dst, "$Out\share\kicad\template" | Out-Null
  Get-ChildItem "$tmp\$n" | Where-Object { $_.Extension -in ".kicad_sym", ".sp", ".pretty" -or $_.Name -eq "LICENSE.md" } | Move-Item -Destination $dst -Force
  Move-Item "$tmp\$n\$($l[2])" "$Out\share\kicad\template" -Force
}
$py = "$Out\bin\python.exe"; $app = "$Out\wenquest"
$env:PYTHONUTF8 = "1"
& $py "$repo\desktop\bundle.py" $app $Version --edition $Edition; if ($LASTEXITCODE -ne 0) { throw "收引擎" }
& $py -m pip install -q --no-warn-script-location --target "$app\lib" -r "$repo\desktop\requirements.txt"; if ($LASTEXITCODE -ne 0) { throw "装引擎的库" }
Remove-Item "$app\lib\bin" -Recurse -Force -ErrorAction SilentlyContinue
# 我们自己的程序只放编译过的（和问渠 CAD 一样）；designs\tools 是按文件名调用的，留源码
foreach ($d in "wqeda", "mcp_server", "desktop\wq_desktop") {
  & $py -m compileall -q -b --invalidation-mode unchecked-hash "$app\$d"; if ($LASTEXITCODE -ne 0) { throw "编译 $d" }
  Get-ChildItem "$app\$d" -Recurse -Filter *.py | Remove-Item -Force
}
Copy-Item "$Tools\*" (New-Item -ItemType Directory -Force "$app\tools") -Recurse -Force
Get-Checked "https://github.com/freerouting/freerouting/releases/download/v1.9.0/freerouting-1.9.0.jar" "$app\tools\freerouting.jar" $env:FREEROUTING_SHA
& "$env:JAVA_HOME\bin\jlink.exe" --add-modules java.se --strip-debug --no-header-files --no-man-pages --output "$app\tools\java"; if ($LASTEXITCODE -ne 0) { throw "jlink" }
Get-ChildItem $Out -Recurse -Include *.pdb, *.lib -File | Remove-Item -Force
Get-ChildItem $Out -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
foreach ($d in "test", "idlelib", "turtledemo", "lib2to3\tests", "ctypes\test", "unittest\test", "distutils\tests", "tkinter\test") { Remove-Item "$Out\bin\Lib\$d" -Recurse -Force -ErrorAction SilentlyContinue }
& $py -m compileall -q --invalidation-mode unchecked-hash "$app\lib" "$Out\bin\Lib" | Out-Null   # 装好后不用再往安装文件夹里写
"{0:n0} MB" -f ((Get-ChildItem $Out -Recurse -File | Measure-Object Length -Sum).Sum / 1MB)
Get-ChildItem $Out, "$Out\bin", $app, "$app\tools" -Directory | ForEach-Object { [pscustomobject]@{ MB = [math]::Round((Get-ChildItem $_.FullName -Recurse -File | Measure-Object Length -Sum).Sum / 1MB); Dir = $_.FullName } } | Sort-Object MB -Descending | Select-Object -First 14 | Format-Table
exit 0   # 预编译第三方库时有个别文件编不了，不要紧
