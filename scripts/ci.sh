#!/usr/bin/env bash
# Roda localmente os mesmos testes da CI do GitHub: o .github/workflows/ci.yml chama este script, então os
# comandos e as versões das ferramentas vivem num lugar só. Rode da raiz do repositório (ou de qualquer lugar).
#
#   scripts/ci.sh                  tudo: o firmware, o pyright, a suíte inteira em Python 3.13 (com a interface) e, em 3.14, a
#                                  suíte sem o Qt e sem os e2e (os scripts de shell não mudam com o Python)
#   scripts/ci.sh rapido           ruff + pytest sem os e2e e sem o Qt (Python 3.13) + firmware: antes de cada commit
#   scripts/ci.sh testes [VERSAO] [ARGS]  ruff + pytest sem o Qt numa versão do Python (padrão 3.13): o motor, o
#                                  sh_placa e o agente; ARGS vão para o pytest (o 3.14 da CI: -m "not e2e")
#   scripts/ci.sh firmware         o C do ler_adc (gcc -Werror no x86 e no ARM, cppcheck, clang-tidy e a captura
#                                  simulada com os sanitizers) e o shellcheck nos scripts de shell
#   scripts/ci.sh fuzz [S]         o libFuzzer na linha de comando e na leitura do .bin do ler_adc, S segundos cada um
#                                  (padrão 60; a rodada noturna, 600). Precisa do clang com o libFuzzer
#   scripts/ci.sh interface [K/N]  os testes da interface gráfica (PySide6 e pytest-qt, sem tela); K/N: só a parte K
#                                  de N (a CI do GitHub roda as partes em jobs paralelos)
#   scripts/ci.sh formatar         o ruff format em todo o Python (a CI confere; a versão do ruff é a do uv.lock)
#   scripts/ci.sh jornada          a jornada curta da interface (abrir o exemplo, o espectro, exportar a figura, salvar e
#                                  reabrir): a CI a roda no Windows e no macOS; no Linux, ela está no `interface`
#   scripts/ci.sh cobertura [ARGS] a suíte com a interface (Python 3.13) e a cobertura de cada pacote: o motor, a
#                                  interface e o sh_placa (o pyproject.toml diz quais); ARGS vão para o pytest
#   scripts/ci.sh pintura [N]      a pintura consistente com N sementes de cada vista (padrão 200; a CI de cada push
#                                  roda 3): a rodada noturna
#   scripts/ci.sh pyright          os tipos do projeto inteiro (~1min40s): falha com qualquer erro (o projeto está
#                                  em zero desde 17/12/2026)
#   scripts/ci.sh instaveis [N]    a suíte com a interface N vezes (padrão 5), com os testes em quarentena: a taxa de
#                                  falha de cada um (a rodada noturna); falha se um teste fora da quarentena falhou
#   scripts/ci.sh complexidade     a catraca da complexidade ciclomática (o C901 do ruff): falha se as funções acima
#                                  de 10 passam do MAXIMO_DE_COMPLEXAS (o número só desce) ou se alguma passa de 20
#   scripts/ci.sh mutacao [NOMES]  os testes de mutação nas contas principais do motor (QLD-05: o [tool.mutmut] do
#                                  pyproject.toml): troca uma operação por vez e vê se algum teste acusa; a tabela e os
#                                  sobreviventes ficam em .mutantes/. NOMES: só estes mutantes (o padrão do mutmut)
#   scripts/ci.sh auditoria        o pip-audit sobre as versões travadas no uv.lock (todas as extras e os grupos):
#                                  falha se alguma tem uma vulnerabilidade conhecida (QLD-10)
#   scripts/ci.sh benchmarks [ARGS] os benchmarks contínuos (DES-01: scripts/benchmarks/): o tempo e a memória de pico
#                                  de cada caso, num processo novo; grava .benchmarks/<commit>.json (ARGS vão para o
#                                  rodar.py: --codigo LADO=PASTA, --casos, --rodadas, --saida)
#   scripts/ci.sh fraco [ARGS]     os gestos do aplicativo num computador fraco (FLU-04: scripts/benchmarks/gestos.py, um
#                                  núcleo a 40 %, ~30 s): falha se algum passa do limite dele
#   scripts/ci.sh fotos [PASTA]    as fotos da interface sem tela em .fotos/hoje (QLD-06: scripts/fotografar.py); com a
#                                  pasta src/ de outra versão, as dela também, e as que mudaram em .fotos/diferencas
#   scripts/ci.sh readme           refaz a foto do aplicativo no README, com a versão do pyproject.toml (DOC-05, a cada
#                                  versão: um teste cobra)
#   scripts/ci.sh manual [PASTA]   o site da documentação (DOC-02: manual/montar.py) em PASTA: roda as receitas e
#                                  falha se uma delas, ou um link, não funciona
#   scripts/ci.sh fotos-do-manual [PASTA]  as fotos de cada função, nos dois temas, para o manual (o Pages as
#                                  tira na hora de publicar; com SH_ANALYZER_FOTOS_DO_MANUAL=PASTA, o manual as usa)
#   scripts/ci.sh pdf-do-manual [SITE]  o manual inteiro em PDF, em SITE/manual/, impresso pelo Chrome do print_page/
#                                  (SITE é a pasta com o manual/ montado; o Pages o faz na hora de publicar)
#
# A CI do GitHub divide os testes sem o Qt em duas partes em cada Python e a interface em quatro (os jobs em
# paralelo); aqui, o mesmo com `testes 3.13 --parte K/2` e `interface K/4`.
#
# Precisa do uv (que baixa sozinho as versões do Python e o shellcheck) e do gcc. Sem o zpaq, os testes do
# compactar_amostras são pulados (a CI os roda: sudo apt install zpaq); sem o gcc-arm-linux-gnueabihf, o ler_adc.c
# não é compilado para o ARM de 32 bits, e sem o cppcheck ele não é analisado por ele (a CI faz os dois). Os ambientes ficam em .venv-ci/<versão do Python>[-qt]: o .venv
# é o de quem desenvolve (a interface aberta por ele), e a CI nunca o troca de Python nem de pacotes.
set -euo pipefail

readonly SHELLCHECK="shellcheck-py==0.11.0.1"  # versão FIXA: a do Ubuntu da CI (0.9) acusava o que a local não via
readonly PYRIGHT="pyright[nodejs]==1.1.414"     # versão FIXA, com o Node.js numa roda do PyPI (sem baixar à parte)
readonly PIP_AUDIT="pip-audit==2.10.1"          # versão FIXA
readonly MUTMUT="mutmut==3.10.0"                # versão FIXA: outra versão faz outros mutantes, e a taxa muda
readonly CLANG_TIDY="clang-tidy==18.1.8"        # versão FIXA (as regras estão no .clang-tidy)
# Os erros do pyright no projeto inteiro: zero desde 17/12/2026 (eram 4.362 em 10/12/2026, e 621 nos testes e nos
# scripts antes de zerar). Um erro novo derruba a CI. Nos testes, um ``# pyright: ignore[regra]`` só com o motivo ao
# lado, onde o tipo errado é de propósito ou o stub da biblioteca está errado.
readonly MAXIMO_DO_PYRIGHT=0
# A catraca de complexidade (QLD-01 do docs/master-plan.md): as funções com complexidade ciclomática acima de 10 em
# 05/12/2026, no código do aplicativo e no agente da placa. Só desce: ao simplificar uma, baixe o número. Nenhuma
# função passa de COMPLEXIDADE_MAXIMA (a meta da v2.0.0: menos de 40 acima de 10).
readonly MAXIMO_DE_COMPLEXAS=39
readonly COMPLEXIDADE_MAXIMA=20
# A menor taxa de mutantes mortos (em %) nas contas principais do motor (QLD-05): 89,5 % em 16/12/2026. Só sobe.
readonly MINIMO_DE_MORTOS=85

cd "$(dirname "${BASH_SOURCE[0]}")/.."

etapa() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }

uvpy() {   # $1 = versão do Python; $2 = sem_qt | com_qt; o resto vai para o uv run
    # Um ambiente por versão do Python e por Qt, fora do .venv: o uv recriaria o .venv a cada troca de Python, e quem
    # abrisse a interface no meio da CI (ou depois de uma CI interrompida) a teria na versão que a CI deixou. --exact:
    # cada ambiente só com os extras dele (o sem_qt prova que o motor, o sh_placa e o agente rodam sem o PySide6), e
    # um ambiente para cada um não desinstala e reinstala o Qt a cada troca de etapa.
    local py="$1" qt="$2"
    shift 2
    local extras=(--extra dev --extra placa)
    [[ $qt == com_qt ]] && extras=(--extra gui-dev)   # o gui-dev traz o dev, o placa, o PySide6 e o pytest-qt
    # O Parquet e o TDMS são opcionais: um ambiente os tem, para os testes deles; os outros provam que tudo roda sem.
    [[ $qt == sem_qt && $py == 3.13 ]] && extras+=(--extra parquet --extra tdms)
    UV_PROJECT_ENVIRONMENT=".venv-ci/${py}${qt/#com_qt/-qt}" uv run --exact --python "$py" "${extras[@]}" "$@"
}

suite() {   # $1 = versão do Python; $2 = sem_qt | com_qt; o resto vai para o pytest
    local py="$1" qt="$2"
    shift 2
    etapa "ruff (Python ${py})"
    # O agente da placa fica em firmware/ (que o ruff pula), mas é Python: confere nomeando o arquivo.
    uvpy "$py" "$qt" ruff check . firmware/agente/shan_agente.py
    uvpy "$py" "$qt" ruff format --check --quiet . firmware/agente/shan_agente.py || {
        echo "Há arquivos fora do formato (a lista acima): rode 'scripts/ci.sh formatar'." >&2
        return 1
    }
    local rotulo="sem o Qt"
    [[ $qt == com_qt ]] && rotulo="com a interface"
    etapa "pytest (Python ${py}, ${rotulo}) $*"
    # Uma rodada só, em paralelo (o -n auto do pyproject.toml): o motor, o sh_placa, o agente e, com o Qt, a
    # interface sem tela. Os testes da arquitetura conferem num processo novo que a rede e o Qt não vazam para o motor.
    QT_QPA_PLATFORM=offscreen uvpy "$py" "$qt" pytest "$@"
}

interface() {   # a interface sozinha (os jobs dela no GitHub, ao lado dos de testes); $1 = K/N, a parte
    local parte=()
    [[ -n ${1:-} ]] && parte=(--parte "$1")
    etapa "pytest da interface gráfica (PySide6, sem tela) ${1:+parte $1}"
    QT_QPA_PLATFORM=offscreen uvpy 3.13 com_qt pytest "${parte[@]}" \
        tests/gui tests/dados tests/test_arquitetura.py tests/test_marca.py
}

formatar() {
    uvpy 3.13 com_qt ruff format . firmware/agente/shan_agente.py
}

jornada() {
    etapa "a jornada curta da interface neste sistema (QLD-07)"
    QT_QPA_PLATFORM=offscreen uvpy 3.13 com_qt pytest -n 0 tests/gui/test_gui_jornada_curta.py
}

cobertura() {   # a suíte com a interface e a cobertura dos três pacotes ([tool.coverage] do pyproject.toml)
    etapa "pytest com a cobertura (Python 3.13, com a interface) $*"
    QT_QPA_PLATFORM=offscreen uvpy 3.13 com_qt pytest --cov --cov-report= "$@"
    etapa "a cobertura de cada pacote"
    local pacote total
    for pacote in supraharmonicos sh_analyzer_gui sh_placa; do
        total=$(uvpy 3.13 com_qt coverage report --include="src/${pacote}/*" --format=total)
        printf '%-16s %s %%\n' "$pacote" "$total"
        if [[ -n ${GITHUB_STEP_SUMMARY:-} ]]; then printf -- "- \`%s\`: %s %%\n" "$pacote" "$total" >> "$GITHUB_STEP_SUMMARY"; fi
    done
    printf '%-16s %s %%\n' "os três" "$(uvpy 3.13 com_qt coverage report --format=total)"
}

pintura() {   # $1 = as sementes de cada vista
    etapa "a pintura consistente com ${1} sementes de cada vista"
    SH_PINTURA_SEQUENCIAS="$1" QT_QPA_PLATFORM=offscreen uvpy 3.13 com_qt pytest tests/gui/test_gui_pintura_consistente.py
}

tipos() {
    etapa "pyright (${PYRIGHT}): o projeto inteiro, sem nenhum erro"
    local saida erros
    saida=$(mktemp)
    uvpy 3.13 com_qt --with "$PYRIGHT" pyright > "$saida" || true
    erros=$(grep -oE '^[0-9]+ errors?' "$saida" | grep -oE '^[0-9]+' || true)
    if [[ -z $erros ]]; then             # o pyright nem rodou
        cat "$saida"
        return 1
    fi
    tail -1 "$saida"
    if (( erros > MAXIMO_DO_PYRIGHT )); then
        grep -E ' - error' "$saida" | sed -E "s|^ *$PWD/||"
        echo "O pyright achou ${erros} erros, e o projeto está em zero: corrija-os (a lista acima)." >&2
        return 1
    fi
}

instaveis() {   # $1 = as rodadas
    local pasta=.instaveis k
    rm -rf "$pasta"
    mkdir -p "$pasta"
    for ((k = 1; k <= $1; k++)); do
        etapa "a rodada ${k} de ${1} (com a interface e os testes em quarentena)"
        QT_QPA_PLATFORM=offscreen uvpy 3.13 com_qt pytest -m "not e2e" --instaveis -q \
            --junitxml="${pasta}/rodada-${k}.xml" > "${pasta}/rodada-${k}.txt" 2>&1 || true
        tail -1 "${pasta}/rodada-${k}.txt"
    done
    etapa "a taxa de falha de cada teste"
    uvpy 3.13 com_qt python scripts/taxa_de_falhas.py "${pasta}"/rodada-*.xml
}

mutacao() {   # $@ = só estes mutantes (padrão: todos)
    # Num ambiente à parte (.venv-ci/mutacao): o mutmut traz dependências que o projeto não tem.
    etapa "${MUTMUT}: os mutantes das contas principais do motor"
    local roda=(uv run --exact --python 3.13 --extra dev --extra placa --with "$MUTMUT")
    UV_PROJECT_ENVIRONMENT=.venv-ci/mutacao "${roda[@]}" mutmut run "$@"
    etapa "a tabela e os sobreviventes (.mutantes/sobreviventes.txt)"
    UV_PROJECT_ENVIRONMENT=.venv-ci/mutacao "${roda[@]}" python scripts/mutantes.py .mutantes \
        --sobreviventes .mutantes/sobreviventes.txt --minimo "$MINIMO_DE_MORTOS"
}

complexidade() {
    etapa "complexidade: no máximo ${MAXIMO_DE_COMPLEXAS} funções acima de 10, nenhuma acima de ${COMPLEXIDADE_MAXIMA}"
    local onde=(src scripts firmware/agente/shan_agente.py) acima piores
    acima=$(uvpy 3.13 sem_qt ruff check --select C901 --config lint.mccabe.max-complexity=10 --output-format concise \
        --no-cache "${onde[@]}" | grep -c ' C901 ' || true)
    piores=$(uvpy 3.13 sem_qt ruff check --select C901 --config "lint.mccabe.max-complexity=${COMPLEXIDADE_MAXIMA}" \
        --output-format concise --no-cache "${onde[@]}" | grep ' C901 ' || true)
    echo "${acima} funções acima de 10"
    if [[ -n $piores ]]; then
        echo "$piores"
        echo "Acima de ${COMPLEXIDADE_MAXIMA}: divida a função em passos com nome." >&2
        return 1
    fi
    if (( acima > MAXIMO_DE_COMPLEXAS )); then
        echo "Mais funções complexas que as ${MAXIMO_DE_COMPLEXAS} de antes: simplifique a nova (ruff check --select C901)." >&2
        return 1
    fi
    if (( acima < MAXIMO_DE_COMPLEXAS )); then
        echo "Menos funções complexas que antes: baixe o MAXIMO_DE_COMPLEXAS do scripts/ci.sh para ${acima}."
    fi
}

firmware() {
    # As opções do C são as do Makefile (CFLAGS_ARM), com o C de 2011; o compile_flags.txt do clangd as repete.
    local opcoes=(-std=gnu11 -Wall -Wextra -D_FILE_OFFSET_BITS=64 -Ifirmware) fontes=(firmware/ler_adc.c firmware/modulos/*.c)
    etapa "gcc -Werror: o C do ler_adc, módulo a módulo (o clpru da PRU é proprietário e fica de fora)"
    gcc "${opcoes[@]}" -Werror -fsyntax-only "${fontes[@]}"
    # A BeagleBone é um ARM de 32 bits: tipos de outro tamanho (off_t, time_t, long) e o _Static_assert do off_t de
    # 64 bits só aparecem compilando para ela. Sem o compilador cruzado, só avisa (a CI do GitHub o instala).
    if command -v arm-linux-gnueabihf-gcc > /dev/null; then
        etapa "arm-linux-gnueabihf-gcc: o C do ler_adc para o ARM de 32 bits da BeagleBone"
        arm-linux-gnueabihf-gcc "${opcoes[@]}" -Werror -fsyntax-only "${fontes[@]}"
    else
        echo "Aviso: sem o arm-linux-gnueabihf-gcc, o ler_adc não é compilado para 32 bits (sudo apt install gcc-arm-linux-gnueabihf)." >&2
    fi
    if command -v cppcheck > /dev/null; then
        etapa "cppcheck: o C do ler_adc"
        cppcheck --quiet --std=c11 --platform=unix32 --enable=warning,performance,portability --inline-suppr \
            --error-exitcode=1 -D_FILE_OFFSET_BITS=64 -Ifirmware "${fontes[@]}"
    else
        echo "Aviso: sem o cppcheck, o C do ler_adc não é analisado por ele (sudo apt install cppcheck)." >&2
    fi
    etapa "${CLANG_TIDY}: o C do ler_adc (as regras do .clang-tidy)"
    # Um processo por arquivo: com vários no mesmo, o analisador acusa um va_list não iniciado que não existe.
    printf '%s\0' "${fontes[@]}" | xargs -0 -P "$(nproc)" -I '{}' \
        uvx --quiet "$CLANG_TIDY" --quiet '{}' -- "${opcoes[@]}"
    etapa "a captura simulada com o AddressSanitizer e o UndefinedBehaviorSanitizer"
    SHAN_SANITIZERS=1 uvpy 3.13 sem_qt pytest -q tests/firmware/test_ler_adc_captura.py \
        tests/firmware/test_ler_adc_resumo.py tests/firmware/test_ler_adc_trava.py tests/firmware/test_ler_adc_verificar.py
    etapa "shellcheck (${SHELLCHECK}): firmware/*.sh firmware/coleta/*.sh scripts/*.sh empacotamento/*.sh"
    uvx --quiet --from "$SHELLCHECK" shellcheck -x firmware/*.sh firmware/coleta/*.sh scripts/*.sh empacotamento/*.sh
}

fuzz() {   # $1 = segundos para cada alvo
    local segundos="${1:-60}" clang alvo pasta=.fuzz ok=1
    clang="$(command -v clang-18 || command -v clang)" || { echo "O fuzz precisa do clang com o libFuzzer (sudo apt install clang libclang-rt-18-dev)." >&2; return 1; }
    mkdir -p "$pasta"
    python3 tests/apoio/sementes_do_ler_adc.py "$pasta/sementes"
    for alvo in parsing resumo; do
        etapa "libFuzzer: $alvo, ${segundos} s"
        "$clang" -std=gnu11 -Wall -Wextra -Werror -D_FILE_OFFSET_BITS=64 -Ifirmware -g -O1 \
            -fsanitize=fuzzer,address,undefined,float-cast-overflow -fno-sanitize-recover=all \
            "tests/firmware/c/fuzz_$alvo.c" firmware/modulos/*.c -lm -pthread -o "$pasta/fuzz_$alvo"
        mkdir -p "$pasta/corpus_$alvo"
        # -close_fd_mask: as mensagens do ler_adc (uma por entrada recusada) não vão para o log, e as do fuzzer vão.
        "$pasta/fuzz_$alvo" -max_total_time="$segundos" -max_len=8192 -close_fd_mask=3 -print_final_stats=1 \
            -artifact_prefix="$pasta/achado_${alvo}_" "$pasta/corpus_$alvo" "$pasta/sementes/$alvo" \
            > "$pasta/$alvo.log" 2>&1 &
    done
    for alvo in parsing resumo; do
        wait -n || ok=0
    done
    for alvo in parsing resumo; do
        echo "== $alvo"
        tail -n 25 "$pasta/$alvo.log" | grep -v "# Uses:"
    done
    (( ok )) || { echo "O fuzzer achou uma entrada que quebra o ler_adc: está em $pasta/achado_*." >&2; return 1; }
}

benchmarks() {
    etapa "os benchmarks contínuos (scripts/benchmarks/: um processo novo para cada caso, ~1 min por lado e rodada)"
    local args=("$@")
    if [[ " ${args[*]} " != *" --saida "* ]]; then
        args+=(--saida ".benchmarks/$(git rev-parse --short HEAD).json")
    fi
    uvpy 3.13 com_qt python scripts/benchmarks/rodar.py "${args[@]}"
}

fraco() {
    etapa "os gestos num computador fraco (scripts/benchmarks/gestos.py: um núcleo a 40 %, um limite para cada gesto)"
    local tabela codigo=0
    tabela=$(uvpy 3.13 com_qt python scripts/benchmarks/gestos.py "$@") || codigo=$?
    printf '%s\n' "$tabela"
    if [[ -n ${GITHUB_STEP_SUMMARY:-} ]]; then printf '%s\n' "$tabela" >> "$GITHUB_STEP_SUMMARY"; fi
    return "$codigo"
}

fotos() {   # $1 = a pasta src/ (ou a scripts/, até a v1.4.2) de outra versão, para comparar (opcional)
    local pasta=.fotos codigo=0
    rm -rf "$pasta"
    etapa "as fotos da interface sem tela (scripts/fotografar.py): cada vista e área, em 3 temas, 2 larguras e 2 idiomas"
    uvpy 3.13 com_qt python scripts/fotografar.py tirar "$pasta/hoje"
    if [[ -n ${1:-} ]]; then
        etapa "as fotos de ${1}"
        uvpy 3.13 com_qt python scripts/fotografar.py tirar "$pasta/ontem" --codigo "$1"
        etapa "a comparação"
        # As diferenças não derrubam: uma mudança na tela costuma ser de propósito, e quem olha decide.
        uvpy 3.13 com_qt python scripts/fotografar.py comparar "$pasta/ontem" "$pasta/hoje" \
            --diferencas "$pasta/diferencas" > "$pasta/comparacao.md" || codigo=$?
        (( codigo == 0 || codigo == 3 )) || return "$codigo"
        cat "$pasta/comparacao.md"
    fi
}

# As exceções da auditoria: o ID e até quando vale (vencida, a auditoria volta a falhar, e alguém olha de novo). O motivo:
#   GHSA-rr9w-vmjp-9cg9 (CVE-2026-137940), vista em 23/12/2026: no Pillow 13.0.0, a divisão inteira do ImageMath derruba o
#   processo com uma imagem preparada. Nada aqui usa o ImageMath (o tests/test_arquitetura.py confere), e o 13.0.0 é o mais
#   novo: ainda não há uma versão corrigida.
readonly EXCECOES_DA_AUDITORIA=("GHSA-rr9w-vmjp-9cg9 2027-03-31")

auditoria() {
    # As versões exatas do uv.lock (o que o instalador e a CI usam), com os hashes, sem instalar nada: o
    # --disable-pip confere só a lista, que o uv export já traz completa.
    etapa "${PIP_AUDIT}: as dependências do uv.lock contra as vulnerabilidades conhecidas"
    local lista excecao id validade
    local ignorar=()
    for excecao in "${EXCECOES_DA_AUDITORIA[@]}"; do
        read -r id validade <<< "$excecao"
        if [[ $(date -u +%F) > $validade ]]; then
            printf 'A exceção %s venceu em %s: veja se já há uma versão corrigida.\n' "$id" "$validade"
        else
            printf 'Fora da conta até %s: %s (o motivo está no scripts/ci.sh).\n' "$validade" "$id"
            ignorar+=(--ignore-vuln "$id")
        fi
    done
    lista="$(mktemp)"
    uv export --quiet --frozen --all-extras --all-groups --no-emit-project --format requirements-txt \
        > "$lista"
    uvx --quiet --from "$PIP_AUDIT" pip-audit --strict --progress-spinner off --disable-pip \
        "${ignorar[@]}" -r "$lista"
    rm -f "$lista"
}

manual() {   # $1 = onde gravar o site (padrão: build/manual/site)
    etapa "o site da documentação: as receitas rodadas e nenhum link quebrado"
    UV_PROJECT_ENVIRONMENT=".venv-ci/manual" uv run --exact --python 3.13 --extra manual \
        python manual/montar.py "${1:-build/manual/site}"
}

pdf_do_manual() {   # $1 = a pasta do site montado (a que tem o manual/)
    etapa "o manual inteiro em PDF: o Chrome imprime o print_page/ (o plugin print-site)"
    local site="${1:-build/manual}" nome chrome
    nome="$(python3 -c 'import sys; sys.path.insert(0, "manual"); import montar; print(montar.PDF)')"
    chrome="$(command -v google-chrome || command -v chromium || command -v chromium-browser)" \
        || { echo "sem o Chrome (ou o Chromium) para imprimir o manual" >&2; return 1; }
    python3 -m http.server 8123 --bind 127.0.0.1 --directory "$site" > /dev/null 2>&1 &
    local servidor=$!
    for _ in $(seq 1 40); do curl -fs -o /dev/null http://127.0.0.1:8123/manual/print_page/ && break; sleep 0.25; done
    "$chrome" --headless --disable-gpu --no-pdf-header-footer --generate-pdf-document-outline \
        --virtual-time-budget=30000 --print-to-pdf="$site/manual/$nome" http://127.0.0.1:8123/manual/print_page/ \
        2> /dev/null || true
    kill "$servidor"
    # o manual tem dezenas de páginas e as fotos: um PDF pequeno é uma impressão que falhou
    test "$(stat -c %s "$site/manual/$nome" 2> /dev/null || echo 0)" -gt 500000 \
        || { echo "o PDF do manual não saiu (ou saiu vazio): $site/manual/$nome" >&2; return 1; }
    echo "$site/manual/$nome: $(( $(stat -c %s "$site/manual/$nome") / 1024 )) KiB"
}

command -v zpaq > /dev/null || echo "Aviso: sem o zpaq, os testes do compactar_amostras são pulados (sudo apt install zpaq)." >&2

case "${1:-tudo}" in
    tudo)      firmware; tipos; complexidade; suite 3.13 com_qt; suite 3.14 sem_qt -m "not e2e" ;;
    rapido)    suite 3.13 sem_qt -m "not e2e"; complexidade; firmware ;;
    testes)    suite "${2:-3.13}" sem_qt "${@:3}" ;;
    firmware)  firmware ;;
    fuzz)      fuzz "${2:-60}" ;;
    interface) interface "${2:-}" ;;
    formatar)  formatar ;;
    jornada)   jornada ;;
    cobertura) cobertura "${@:2}" ;;
    pintura)   pintura "${2:-200}" ;;
    pyright)   tipos ;;
    complexidade) complexidade ;;
    instaveis) instaveis "${2:-5}" ;;
    mutacao)   mutacao "${@:2}" ;;
    auditoria) auditoria ;;
    benchmarks) benchmarks "${@:2}" ;;
    fraco)     fraco "${@:2}" ;;
    fotos)     fotos "${2:-}" ;;
    readme)    etapa "a foto do aplicativo no README (scripts/fotografar.py readme)"
               uvpy 3.13 com_qt python scripts/fotografar.py readme ;;
    manual)    manual "${2:-}" ;;
    pdf-do-manual) pdf_do_manual "${2:-}" ;;
    fotos-do-manual) etapa "as fotos de cada função, para o manual (scripts/fotografar.py manual)"
               uvpy 3.13 com_qt python scripts/fotografar.py manual "${2:-build/manual/fotos}" ;;
    -h|--help) sed -n '2,/^set -euo pipefail/p' "$0" | sed '$d' | sed 's/^# \{0,1\}//'; exit 0 ;;
    *)         echo "Uso: scripts/ci.sh [tudo | rapido | testes [VERSAO] | firmware | fuzz [S] | interface | formatar | jornada | cobertura | pintura [N] | pyright | complexidade | instaveis [N] | mutacao [NOMES] | auditoria | benchmarks [ARGS] | fotos [PASTA] | readme | manual [PASTA] | fotos-do-manual [PASTA] | pdf-do-manual [SITE]]  (--help para detalhes)" >&2; exit 2 ;;
esac
etapa "tudo certo"
