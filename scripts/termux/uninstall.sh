#!/data/data/com.termux/files/usr/bin/sh
set -eu

prefix="${PREFIX:-/data/data/com.termux/files/usr}"
rm -f "$prefix/bin/zencode-mobile" "$HOME/.termux/boot/zencode-mobile"
echo "Launcher e hook de boot removidos. Dados preservados em ~/.local/share/ZenCode e no diretório do OpenCode."
