#!/usr/bin/env bash
# O SBOM dos instaladores (QLD-11 do docs/master-plan.md): a lista de materiais do software, em CycloneDX 1.6 (JSON),
# com as versões exatas do uv.lock que o empacotamento/construir.sh põe no pacote (os extras gui e placa) e o
# PyInstaller fixado nele. O workflow dos instaladores o põe em cada release, ao lado do SHA256SUMS.
#
#   empacotamento/sbom.sh SAIDA.cdx.json
set -euo pipefail
cd "$(dirname "$0")/.."

readonly CYCLONEDX="cyclonedx-bom==9.0.2"      # versão FIXA
saida="${1:?uso: empacotamento/sbom.sh SAIDA.cdx.json}"
pyinstaller="$(sed -n 's/^readonly PYINSTALLER="\([^"]*\)".*/\1/p' empacotamento/construir.sh)"
[[ -n $pyinstaller ]] || { echo "sbom.sh: não achei o PYINSTALLER do empacotamento/construir.sh" >&2; exit 1; }
lista="$(mktemp)"
trap 'rm -f "$lista"' EXIT
uv export --quiet --frozen --no-dev --extra gui --extra placa --no-hashes --no-emit-project \
    --format requirements-txt > "$lista"
echo "$pyinstaller" >> "$lista"
uvx --quiet --from "$CYCLONEDX" cyclonedx-py requirements --spec-version 1.6 --output-format JSON \
    --output-reproducible --output-file "$saida" "$lista"
echo "SBOM: $saida ($(grep -c '"bom-ref"' "$saida") componentes)"
