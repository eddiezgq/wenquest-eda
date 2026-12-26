#!/bin/bash
# 收仿真（ngspice）和热分析（CalculiX）两个命令行程序，连同它们要的动态库（在 GitHub 的 Windows 机器上用 MSYS2 跑）
#   bash tools.sh /c/pkg/wenquest/tools
set -e
out=$1
pacman -S --noconfirm --needed mingw-w64-ucrt-x86_64-ngspice
pacman -S --noconfirm --needed mingw-w64-ucrt-x86_64-calculix-ccx || pacman -S --noconfirm --needed mingw-w64-ucrt-x86_64-calculix
take() {   # 程序 文件夹 新名字
  mkdir -p "$out/$2"; cp "$1" "$out/$2/$3"
  ldd "$1" | awk '/\/ucrt64\// {print $3}' | sort -u | while read -r d; do cp "$d" "$out/$2/"; done
}
take /ucrt64/bin/ngspice_con.exe ngspice ngspice.exe
take "$(ls /ucrt64/bin/ccx*.exe | head -1)" ccx ccx.exe
pacman -Q | grep -E "ngspice|calculix" | tee "$out/VERSION.txt"
