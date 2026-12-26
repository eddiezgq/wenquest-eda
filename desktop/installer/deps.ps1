# 把依赖库摆进编出来的 KiCad（KiCad 的安装步骤不带 Windows 依赖）：动态库、ngspice 模型、界面文字、Python 和它要的包。
# 摆法照 KiCad 官方打包程序 kicad-win-builder 的 Start-Prepare-Package。
#   pwsh deps.ps1 -Out C:\k\out -Vcpkg C:\k\build\vcpkg_installed\x64-windows
param([Parameter(Mandatory)][string]$Out, [Parameter(Mandatory)][string]$Vcpkg)
$ErrorActionPreference = "Stop"
$bin = "$Out\bin"
Get-ChildItem "$Vcpkg\bin" -Filter *.dll | Where-Object Name -notin "SPIRV-Tools-shared.dll", "vulkan-1.dll" | Copy-Item -Destination $bin -Force
Copy-Item "$Vcpkg\etc" $Out -Recurse -Force
New-Item -ItemType Directory -Force "$Out\lib\ngspice" | Out-Null
Copy-Item "$Vcpkg\lib\ngspice\*" "$Out\lib\ngspice" -Recurse -Force
Get-ChildItem "$Out\lib\ngspice" -Filter *64.cm | Rename-Item -NewName { $_.Name -replace '64\.cm$', '.cm' }
if (Test-Path "$Vcpkg\share\locale") {
  New-Item -ItemType Directory -Force "$Out\share\locale" | Out-Null
  Copy-Item "$Vcpkg\share\locale\*" "$Out\share\locale" -Recurse -Force
}
Copy-Item "$Vcpkg\tools\python3\*" $bin -Recurse -Force
Remove-Item "$bin\Scripts" -Recurse -Force -ErrorAction SilentlyContinue
if (-not (Test-Path "$bin\Lib\site-packages\wx")) { throw "没有 wxPython：$bin\Lib\site-packages\wx" }
Copy-Item "$PSScriptRoot\sitecustomize.py" "$bin\Lib\site-packages" -Force
& "$bin\python.exe" -m ensurepip --upgrade | Select-Object -Last 1
if ($LASTEXITCODE -ne 0) { throw "ensurepip" }
& "$bin\python.exe" -m pip install -q --no-warn-script-location "numpy<3" pillow six requests wheel
if ($LASTEXITCODE -ne 0) { throw "装 Python 包" }
Remove-Item "$bin\Scripts" -Recurse -Force -ErrorAction SilentlyContinue   # 里面写死了编译机的路径
& "$bin\python.exe" -c "import pcbnew, wx, sys; print(pcbnew.GetBuildVersion(), wx.version(), sys.version)"
if ($LASTEXITCODE -ne 0) { throw "KiCad 的 Python 接口跑不起来" }
# 微软 C++ 运行库随程序带，不另装
if (-not $env:VCToolsRedistDir) { throw "没有 VCToolsRedistDir（先设好编译环境）" }
Get-ChildItem "$env:VCToolsRedistDir\x64" -Directory | Where-Object Name -match "\.(CRT|OpenMP)$" | Get-ChildItem -Filter *.dll | Copy-Item -Destination $bin -Force
"WebView2 组件：" + ((Get-ChildItem $bin -Filter WebView2Loader*.dll | ForEach-Object Name) -join " ")
