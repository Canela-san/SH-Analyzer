#!/usr/bin/env bash
# Constrói o aplicativo empacotado (o PyInstaller, numa pasta) e confere o pacote pronto (F7.12 em
# docs/history/gui-progress.md, 4h). O mesmo no computador de quem desenvolve e na CI dos instaladores
# (.github/workflows/instaladores.yml), no Linux, no Windows (no Git Bash) e no macOS (onde também sai o
# PASTA/dist/SH-Analyzer.app, e as conferências rodam o executável de dentro dele).
#
#   empacotamento/construir.sh PASTA        constrói em PASTA/dist/sh-analyzer-gui e confere
#   empacotamento/construir.sh PASTA --so-conferir
#
# PASTA fica fora do repositório (a construção tem ~400 MB). O ambiente é o .venv-ci/empacotar-<versão do Python>,
# com os extras gui e placa e o PyInstaller na versão fixa abaixo: o .venv de quem desenvolve não é tocado. Com
# SH_PYINSTALLER_DO_CODIGO=1 (a CI do Windows), o PyInstaller vem do código-fonte, com o carregador compilado na hora
# (PYINSTALLER_COMPILE_BOOTLOADER=1): o carregador pronto do pacote é o que mais dispara os antivírus.
# As conferências: a versão (--versao); a janela que abre e pinta o primeiro quadro, sem tela (--sair-ao-abrir); e o
# empacotamento/conferir_pacote.py rodado pelo próprio executável (os módulos, os dados, o agente, o exemplo e a
# placa simulada). As pastas de configuração, cache e dados das conferências são temporárias, e o cofre de senhas é
# o que recusa tudo: nada do usuário muda.
set -euo pipefail

readonly PYINSTALLER="pyinstaller==6.16.0"     # versão FIXA: a troca muda o pacote sem aviso
readonly PYTHON="${SH_PYTHON:-3.13}"
readonly MAXIMO_NO_LINUX_MB=290

[[ $# -ge 1 ]] || { sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; exit 2; }
cd "$(dirname "${BASH_SOURCE[0]}")/.."
mkdir -p "$1"
pasta="$(cd "$1" && pwd)"
case "$pasta/" in "$PWD"/*) echo "PASTA fica fora do repositório: $pasta" >&2; exit 2 ;; esac

etapa() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }

# O prazo de cada conferência: o timeout do GNU (no Linux e no Git Bash), o gtimeout (o coreutils do Homebrew) ou,
# no macOS sem eles, o alarme do perl (o processo recebe o SIGALRM no prazo).
prazo() {
    if command -v timeout >/dev/null; then timeout "$@"
    elif command -v gtimeout >/dev/null; then gtimeout "$@"
    else perl -e 'alarm shift; exec @ARGV or die "exec: $!"' "$@"
    fi
}
# Milissegundos (o date do macOS não tem o %N).
agora_ms() { perl -MTime::HiRes=time -e 'printf "%d\n", time * 1000'; }

if [[ ${2:-} != --so-conferir ]]; then
    etapa "PyInstaller (${PYINSTALLER}, Python ${PYTHON})"
    inicio=$SECONDS
    do_codigo=()
    if [[ ${SH_PYINSTALLER_DO_CODIGO:-} == 1 ]]; then
        do_codigo=(--no-binary-package pyinstaller)
        export PYINSTALLER_COMPILE_BOOTLOADER=1
        echo "o PyInstaller do código-fonte, com o carregador compilado aqui"
    fi
    UV_PROJECT_ENVIRONMENT=".venv-ci/empacotar-${PYTHON}" uv run --exact --python "$PYTHON" --extra gui --extra placa \
        --with "$PYINSTALLER" ${do_codigo[@]+"${do_codigo[@]}"} pyinstaller empacotamento/sh-analyzer-gui.spec \
        --distpath "$pasta/dist" --workpath "$pasta/obra" --noconfirm --log-level WARN
    echo "construído em $((SECONDS - inicio)) s"
fi

app="$pasta/dist/sh-analyzer-gui"
exe="$app/sh-analyzer-gui"
if [[ -d "$pasta/dist/SH-Analyzer.app" ]]; then      # no macOS, o que se entrega é o .app
    app="$pasta/dist/SH-Analyzer.app"
    exe="$app/Contents/MacOS/sh-analyzer-gui"
fi
[[ -x "$exe" ]] || exe="$app/sh-analyzer-gui.exe"
[[ -x "$exe" ]] || { echo "sem o executável em $app" >&2; exit 1; }

# Um usuário de mentira: a configuração, o cache, os dados e o log das conferências numa pasta que some no fim.
casa="$(mktemp -d)"
trap 'rm -rf "$casa"' EXIT
export XDG_CONFIG_HOME="$casa/config" XDG_CACHE_HOME="$casa/cache" XDG_DATA_HOME="$casa/dados" \
       XDG_STATE_HOME="$casa/estado" APPDATA="$casa/appdata" LOCALAPPDATA="$casa/localappdata" \
       QT_QPA_PLATFORM=offscreen PYTHON_KEYRING_BACKEND=keyring.backends.fail.Keyring

# Cada conferência com um prazo: um executável que trava (uma caixa de diálogo do Windows esperando um clique) falha
# aqui, e não no fim da hora da CI.
etapa "a versão"
prazo 120 "$exe" --versao

etapa "a janela abre e pinta o primeiro quadro (sem tela)"
inicio=$(agora_ms)
prazo 300 "$exe" --sair-ao-abrir
echo "aberta e fechada em $(( $(agora_ms) - inicio )) ms"

etapa "o pacote por dentro (empacotamento/conferir_pacote.py, no executável)"
SHAN_COMO_PYTHON=1 prazo 900 "$exe" empacotamento/conferir_pacote.py

etapa "o tamanho"
tamanho=$(du -sm "$app" | cut -f1)
echo "$tamanho MB"
if [[ $(uname) == Linux ]] && ((tamanho > MAXIMO_NO_LINUX_MB)); then
    echo "o pacote passou de $MAXIMO_NO_LINUX_MB MB (DES-07): veja o que entrou (empacotamento/receita.py, enxugar.py)" >&2
    exit 1
fi
etapa "pronto: $app"
