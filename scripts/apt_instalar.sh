#!/usr/bin/env bash
# Instala pacotes do apt nos jobs da CI (docs/gui-plano-v1.1.md, H), sem travar o job por um espelho lento:
#
#   scripts/apt_instalar.sh PACOTE...
#
# Os que já estão na imagem do runner não são baixados. Primeiro, sem o apt-get update (a lista de pacotes da imagem
# costuma servir, e o update leva ~20 s); se não der, com ele, em até três tentativas. Cada comando tem 3 minutos.
set -euo pipefail

faltam=()
for pacote in "$@"; do
    dpkg -s "$pacote" >/dev/null 2>&1 || faltam+=("$pacote")
done
if [[ ${#faltam[@]} -eq 0 ]]; then
    echo "já estão na imagem: $*"
    exit 0
fi
echo "a instalar: ${faltam[*]}"
opcoes=(-y -qq -o Acquire::Retries=3 -o DPkg::Lock::Timeout=120)
sudo timeout 180 apt-get install "${opcoes[@]}" "${faltam[@]}" && exit 0
for tentativa in 1 2 3; do
    echo "com o apt-get update (tentativa ${tentativa} de 3)"
    if sudo timeout 180 apt-get update -qq -o Acquire::Retries=3 &&
        sudo timeout 180 apt-get install "${opcoes[@]}" "${faltam[@]}"; then
        exit 0
    fi
    sleep 10
done
echo "não deu para instalar: ${faltam[*]}" >&2
exit 1
