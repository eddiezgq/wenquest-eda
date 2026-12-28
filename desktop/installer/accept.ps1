# 干净的 Windows 上验收安装包（E5 细则第四节）：先装官方 KiCad 当对照 → 装问渠电子 → 走一遍 → 真把界面打开截图 → 卸载，看干不干净。
#   pwsh accept.ps1 -Setup <安装包.exe> -Shots <截图放哪>
#   -Fresh：装好以后换上本仓库现在的引擎和面板再走（每晚冒烟用）；安装包可以是前些天打的
#   -Edition cn：国内版。和 -Fresh 一起用时，把国际版安装包的内容换成国内版再走
param([Parameter(Mandatory)][string]$Setup, [Parameter(Mandatory)][string]$Shots, [switch]$NoPanel, [switch]$Fresh, [ValidateSet("intl", "cn")][string]$Edition = "intl")
$ErrorActionPreference = "Stop"; $ProgressPreference = "SilentlyContinue"; $env:PYTHONUTF8 = "1"
$repo = (Resolve-Path "$PSScriptRoot\..\..").Path; $dir = "$env:ProgramFiles\WenQuestEDA"; $bin = "$dir\bin"
New-Item -ItemType Directory -Force $Shots | Out-Null
$official = (Get-ChildItem "C:\Program Files\KiCad" -Directory -ErrorAction SilentlyContinue | Select-Object -First 1).FullName
function Fingerprint($d) { (Get-ChildItem $d -Recurse -File | Sort-Object FullName | ForEach-Object { "$($_.FullName) $($_.Length) $($_.LastWriteTimeUtc.Ticks)" }) -join "`n" }
function Shot($name) {
  Add-Type -AssemblyName System.Windows.Forms, System.Drawing
  $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds; $m = New-Object System.Drawing.Bitmap $b.Width, $b.Height
  [System.Drawing.Graphics]::FromImage($m).CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size); $m.Save("$Shots\$name.png")
  "截图 $name；窗口：" + ((Get-Process | Where-Object MainWindowTitle | ForEach-Object { "[$($_.ProcessName)] $($_.MainWindowTitle)" }) -join "；")
}
$before = if ($official) { Fingerprint $official }
"—— 安装"
$t = Get-Date; $p = Start-Process $Setup -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/ALLUSERS", "/LANG=zh", "/LOG=$Shots\setup.log" -Wait -PassThru
if ($p.ExitCode -ne 0) { throw "安装失败 $($p.ExitCode)" }
"用时 {0:n0} 秒，{1:n0} MB" -f ((Get-Date) - $t).TotalSeconds, ((Get-ChildItem $dir -Recurse -File | Measure-Object Length -Sum).Sum / 1MB)

if ($Fresh) {
  "—— 换上现在的引擎和面板"
  $env:PYTHONDONTWRITEBYTECODE = "1"; $ver = (Get-Content "$dir\wenquest\desktop\RELEASE" -Raw).Trim()
  & "$bin\python.exe" "$repo\desktop\bundle.py" "$env:TEMP\fresh" $ver --edition $Edition; if ($LASTEXITCODE -ne 0) { throw "收引擎" }
  foreach ($d in Get-ChildItem "$env:TEMP\fresh") {
    if (Test-Path "$dir\wenquest\$($d.Name)") { Remove-Item "$dir\wenquest\$($d.Name)" -Recurse -Force }
    Copy-Item $d.FullName "$dir\wenquest" -Recurse
  }
}
"—— 是哪一版"
& "$bin\python.exe" "$repo\desktop\installer\edition.py" $dir $Edition; if ($LASTEXITCODE -ne 0) { throw "版本不对" }
"—— 没填授权码：面板锁着"
& "$bin\python.exe" "$repo\desktop\installer\locked.py" $dir; if ($LASTEXITCODE -ne 0) { throw "授权门不对" }

"—— 整条路（授权门先拿掉）"
Move-Item "$dir\wenquest\desktop\RELEASE" "$env:TEMP\RELEASE"
& "$bin\python.exe" "$repo\desktop\smoke.py" "$dir\wenquest" "$bin\pythonw.exe" "$Shots\smoke"; if ($LASTEXITCODE -ne 0) { throw "没走通" }

"—— 帮助和建库命令"
foreach ($l in "zh", "en") {
  $page = "$dir\wenquest\desktop\help\$l\index.html"
  foreach ($m in [regex]::Matches((Get-Content $page -Raw -Encoding utf8), 'src="(img/[^"]+)"')) { if (-not (Test-Path (Join-Path (Split-Path $page) $m.Groups[1].Value))) { throw "帮助缺图 $l $($m.Groups[1].Value)" } }
}
$menu = "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\问渠电子"
foreach ($n in "问渠电子", "帮助", "问渠电子建库命令", "卸载问渠电子") { if (-not (Test-Path "$menu\$n.lnk")) { throw "开始菜单缺：$n" } }
Set-Content "$env:TEMP\bom.csv" "Reference,Value,MPN,Qty`nQ1,2N7002,2N7002,1" -Encoding utf8
cmd /c "call `"$dir\wenquest\desktop\library-shell.cmd`" && wq-library bom `"$env:TEMP\bom.csv`" --out `"$env:TEMP\bom-result`""; if ($LASTEXITCODE -ne 0) { throw "建库命令跑不起来" }
Get-ChildItem "$env:TEMP\bom-result" | ForEach-Object Name

"—— 打开界面（没有显卡，临时放 Mesa 软件渲染）"
$h = @{}; if ($env:GH_TOKEN) { $h.Authorization = "Bearer $env:GH_TOKEN" }
$a = (Invoke-RestMethod -Headers $h https://api.github.com/repos/pal1000/mesa-dist-win/releases/latest).assets | Where-Object name -Match '^mesa3d-.*-release-msvc\.7z$' | Select-Object -First 1
Invoke-WebRequest -UseBasicParsing $a.browser_download_url -OutFile "$env:TEMP\mesa.7z"; 7z x "$env:TEMP\mesa.7z" "-o$env:TEMP\mesa" -y | Out-Null
$added = Get-ChildItem "$env:TEMP\mesa\x64" -Filter *.dll | Where-Object { -not (Test-Path "$bin\$($_.Name)") } | ForEach-Object { Copy-Item $_.FullName $bin; "$bin\$($_.Name)" }
$env:GALLIUM_DRIVER = "llvmpipe"
$pcb = (Get-ChildItem "$Shots\smoke" -Recurse -Filter *.kicad_pcb | Where-Object FullName -Match "我的工程" | Select-Object -First 1).FullName
Add-Type -AssemblyName Microsoft.VisualBasic
Remove-Item Env:PYTHONUTF8   # 界面要像用户点图标那样打开，不替它开 UTF-8
function Look($exe, $arg, $name, [switch]$Page) {
  $q = Start-Process "$bin\$exe" -ArgumentList $arg -PassThru
  foreach ($i in 1..4) {   # 第一次开会问几句（符号库、封装库用缺省的），回车就过
    Start-Sleep 12; Shot "$name-$i"
    if ($q.HasExited) { throw "$exe 自己退出了：$($q.ExitCode)" }
    $q.Refresh(); if ($q.MainWindowTitle -notmatch "\.kicad_|\u2014|WenQuest") { [Microsoft.VisualBasic.Interaction]::AppActivate($q.Id) | Out-Null; (New-Object -ComObject WScript.Shell).SendKeys("{ENTER}") }
  }
  $kids = Get-CimInstance Win32_Process | Where-Object { $_.ParentProcessId -eq $q.Id } | ForEach-Object Name
  "$exe 叫起来的程序：$($kids -join ' ')"
  $eng = (Get-CimInstance Win32_Process | Where-Object { $_.ParentProcessId -eq $q.Id -and $_.CommandLine -match "wq_desktop" }).ProcessId
  if ($Page -and -not $eng) { throw "引擎没起来" }
  if ($Page -and $kids -notcontains "msedgewebview2.exe") { "注意：面板没用上 WebView2（会改在浏览器里开）" }
  Stop-Process -Id $q.Id -Force; Start-Sleep 6
  if ($Page -and (Get-Process -Id $eng -ErrorAction SilentlyContinue)) { throw "KiCad 关了，引擎还在" }
}
Look "kicad.exe" @() "manager"
if ([version](Get-Content "$env:TEMP\RELEASE" -Raw).Trim() -ge [version]"1.3.0") {
  & "$bin\python.exe" "$repo\desktop\installer\start_page.py" $bin $Shots $pcb $(if (-not $NoPanel) { "--engine" }); if ($LASTEXITCODE -ne 0) { throw "从启动页走不进面板" }
} else { "注意：这个安装包早于 1.3.0，启动页还没有问渠入口，这一项跳过" }
Look "pcbnew.exe" @("`"$pcb`"") "board" -Page:(-not $NoPanel)
Look "eeschema.exe" @("`"$($pcb -replace '_pcb$', '_sch')`"") "sheet" -Page:(-not $NoPanel)
Get-Process msedge, chrome -ErrorAction SilentlyContinue | Stop-Process -Force
$added | Remove-Item -Force; Move-Item "$env:TEMP\RELEASE" "$dir\wenquest\desktop\RELEASE"

if ($Fresh) { Remove-Item "$dir\wenquest" -Recurse -Force }   # 换上去的文件安装程序不认识，先拿掉；卸得干不干净由正式验收管
"—— 卸载"
Start-Process "$dir\unins000.exe" -ArgumentList "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART" -Wait; Start-Sleep 5
$left = @($dir, "$env:ProgramData\Microsoft\Windows\Start Menu\Programs\问渠电子", "$env:PUBLIC\Desktop\问渠电子.lnk",
  "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\{3B7D1F52-8E0A-4C57-9A44-2D6C0E51B7A9}_is1") | Where-Object { Test-Path $_ }
if ($left) { $left | ForEach-Object { Get-ChildItem $_ -Recurse -ErrorAction SilentlyContinue | Select-Object -First 10 | ForEach-Object FullName }; throw "没卸干净：$($left -join '；')" }
if ($official) {
  if ((Fingerprint $official) -ne $before) { throw "官方 KiCad 的文件变了" }
  if (-not $NoPanel -and (Test-Path "$env:APPDATA\kicad")) { throw "动了官方 KiCad 的设置" }
  & "$official\bin\kicad-cli.exe" version; if ($LASTEXITCODE -ne 0) { throw "官方 KiCad 跑不起来了" }
}
"验收走完"
