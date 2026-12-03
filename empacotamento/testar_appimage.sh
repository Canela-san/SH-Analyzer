#!/usr/bin/env bash
# O AppImage numa distribuição sem o .deb (roda DENTRO de um contêiner do Fedora, do Arch ou do openSUSE, como root;
# a CI dos instaladores o chama com `docker run`):
#
#   testar_appimage.sh ARQUIVO.AppImage
#
# Instala só o que um sistema de mesa já tem (o OpenGL, o EGL, o xkbcommon, o fontconfig e o D-Bus), e o aplicativo
# diz a versão e abre sem tela. No contêiner não há FUSE: o APPIMAGE_EXTRACT_AND_RUN=1 extrai e roda, como o
# runtime faz sozinho num sistema sem ele.
set -euo pipefail

etapa() { printf '\n==> %s\n' "$*"; }

etapa "as bibliotecas de um sistema de mesa em $(. /etc/os-release && echo "$PRETTY_NAME")"
# No Fedora e no openSUSE, pelo nome da biblioteca (o pacote que a traz tem outro nome em cada um).
bibliotecas=('libEGL.so.1()(64bit)' 'libGL.so.1()(64bit)' 'libxkbcommon.so.0()(64bit)' 'libfontconfig.so.1()(64bit)'
             'libdbus-1.so.3()(64bit)')
if command -v dnf >/dev/null; then
    dnf install -y -q "${bibliotecas[@]}" >/dev/null
elif command -v pacman >/dev/null; then
    pacman -Sy --noconfirm --needed --quiet libglvnd mesa libxkbcommon fontconfig dbus >/dev/null
elif command -v zypper >/dev/null; then
    zypper --non-interactive --quiet install "${bibliotecas[@]}" >/dev/null
else
    echo "sem um gerenciador de pacotes conhecido" >&2
    exit 2
fi

casa=$(mktemp -d)
cp "$1" "$casa/SH-Analyzer.AppImage"
chmod +x "$casa/SH-Analyzer.AppImage"
export HOME="$casa" XDG_CONFIG_HOME="$casa/config" XDG_CACHE_HOME="$casa/cache" XDG_DATA_HOME="$casa/dados" \
       PYTHON_KEYRING_BACKEND=keyring.backends.fail.Keyring QT_QPA_PLATFORM=offscreen APPIMAGE_EXTRACT_AND_RUN=1
cd "$casa"
etapa "a versão"
timeout 180 ./SH-Analyzer.AppImage --versao | tee versao.txt
grep -q "SH-Analyzer" versao.txt
etapa "abrir sem tela"
timeout 300 ./SH-Analyzer.AppImage --sair-ao-abrir
echo "o AppImage abriu e fechou"
