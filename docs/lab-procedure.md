# Roteiro de laboratório

Lista de testes para validar o SH-Analyzer **de ponta a ponta** (ADC, firmware/PRU, divisor de tensão, sonda de corrente e software), com o sinal a injetar em cada um, os comandos exatos, o que anotar no osciloscópio e o que esperar. Feito para sair do laboratório com **dados que entram direto no relatório**.

Pré-requisito: [`user-guide.md`](user-guide.md) (capturar e analisar). Este roteiro supõe que você já sabe rodar `ler_adc` e `adc_tool.py`.

**Premissas desta versão** (todas conferidas nos testes indicados; se alguma falhar, o roteiro diz o que trocar):

* **Taxa: o padrão do firmware é 400 kS/s com o SPI rápido desde 22/10/2026** (período constante até 419,3 kS/s e 0 divergências de leitura no [T7g](bench-results.md#t7g-o-spi-rápido)); `--spi lenta` volta ao SPI de antes, que vai até 327,9 kS/s. De 21 a 22/10/2026 o padrão foi 312,5 kS/s com esse SPI e as esperas do CS no mínimo do datasheet (3,1,3), que continuam valendo. Os comandos deste roteiro que ainda dizem `100000` são de antes da mudança: valem como estão (a banda fica em 45 kHz) e serão recalibrados para 312,5 kS/s depois da [campanha do limite](#passo-a-passo-da-próxima-ida-a-campanha-do-limite-3125-kss).
* **Canal de tensão (canal 1 do ADC) = divisor resistivo de 5 resistores ligado direto ao ADS8688**, sem sonda. "Sonda de tensão", neste roteiro, é o **divisor + o filtro de ~15 kHz do ADC**, e o perfil dela corrige os dois.
* **Canal de corrente (canal 0 do ADC) = SCT013 100A:50mA + resistor de carga (~100 Ω pela sensibilidade medida, 50,9 mV/A; até 11/11/2026 este roteiro supunha 0,12 Ω) + 2 resistores em série + ADC**, **com o capacitor de filtro removido** (o capacitor existente é um passa-baixa de frequência de corte baixíssima, incompatível com supraharmônicos).
* **Faixa de entrada do ADC escolhida por canal** (`--faixa-adc`): **canal de tensão em ±10,24 V** (o padrão, `20.48`: o divisor já usa 91% dela com 127 V RMS) e **canal de corrente em ±2,56 V** (`--faixa-adc 0:5.12`: o sinal tem dezenas de µV e a faixa menor reduz o ruído em volts). O firmware escreve a faixa no ADC e a registra no cabeçalho, e as ferramentas de análise a leem de lá (nada de `--faixa` nos comandos). **A escala em si (referência de 4,096 V, mapeamento do código) foi confirmada nas três faixas no T0 de 19/10/2026**; veja o fato 3.

**Índice**

1. [Estado da campanha](#estado-da-campanha) (o que já foi medido e o que vem a seguir) e o [passo a passo da próxima ida](#passo-a-passo-da-próxima-ida-a-sonda-de-corrente-e-a-faixa-de-produção-sem-osciloscópio-2-h-30)
2. [Antes de ir: o que o datasheet e o código já dizem](#antes-de-ir-o-que-o-datasheet-e-o-código-já-dizem)
3. [Equipamentos, segurança e boas práticas](#equipamentos-segurança-e-boas-práticas)
4. [Convenções e a ferramenta `medir_captura.py`](#convenções-e-a-ferramenta-medir_capturapy)
5. [Plano: ordem, tempo e prioridade](#plano-ordem-tempo-e-prioridade)
6. [Os testes](#os-testes): [T0](#t0-preparação-e-sanidade) · [T1](#t1-piso-de-ruído-entrada-em-curto) · [T2](#t2-tensão-contínua-ganho-offset-e-linearidade) · [T3](#t3-resposta-em-frequência-da-cadeia-de-tensão) · [T4](#t4-frequência-de-amostragem-real) · [T5](#t5-distorção-e-faixa-dinâmica) · [T6](#t6-vários-canais-diafonia-e-atraso) · [T7](#t7-integridade-e-limite-de-taxa) · [T8](#t8-aliasing) · [T9](#t9-sinais-de-espectro-conhecido) · [T10](#t10-perfil-da-sonda-de-corrente) · [T11](#t11-ponta-a-ponta)
7. [Dados e figuras para o relatório](#dados-e-figuras-para-o-relatório)
8. [Critérios de aceitação](#critérios-de-aceitação)
9. [Problemas de bancada](#problemas-de-bancada)
10. [Checklist ao sair do laboratório](#checklist-ao-sair-do-laboratório)

---

## Estado da campanha

Os números de cada teste executado, com a data, o firmware e a pasta dos dados, estão em [`bench-results.md`](bench-results.md) (o que vai para o relatório). Atualize esta tabela a cada ida ao laboratório: ela é o resumo do avanço para a apresentação quinzenal ([`report-notes.md`](report-notes.md#7-apresentação-quinzenal-ao-orientador)) e diz o que já pode entrar no relatório. Os números vêm de `$DADOS/lab/2026-10-19/resultados.csv`, gerado com os comandos de cada teste; o detalhe está no parágrafo **Executado em 19/10/2026** do teste.

| Teste | Situação | Resultado principal | Falta |
|---|---|---|---|
| [T0](#t0-preparação-e-sanidade) | ✅ 19/10 | Escala do ADC **confirmada nas três faixas** (razão 0,9997; 0,9997; 0,9992). Achado: as ~6 primeiras amostras depois de uma troca de faixa são transitório | Refazer o −10 V (as capturas "−10 V" saíram com 0 V na entrada) |
| [T1](#t1-piso-de-ruído-entrada-em-curto) | ✅ 19/10 e 22/10 | Ruído de 160 / 91 / 58 µV RMS nas faixas de ±10,24 / ±5,12 / ±2,56 V, igual ao datasheet (172 / 96 / 61 µV); não muda com a taxa nem com 2 canais. **A 312,5 kS/s (22/10): 169 / 95 / 62 µV**, o mesmo; **a 400 kS/s (23/10, ±2,56 V): 61,6 µV**. Offset do canal 1: +2,6 a +3,5 mV (canal 0: +0,05 mV) | Pino do canal 1 em curto direto (origem do offset) |
| [T2](#t2-tensão-contínua-ganho-offset-e-linearidade) | ✅ 19/10 | Razão real do divisor 0,051554 (`$GV` medido = 19,397; −0,03 % do nominal com a carga do ADC); resíduo de linearidade ≤ 0,22 LSB | — |
| [T3](#t3-resposta-em-frequência-da-cadeia-de-tensão) | ✅ 19/10 e 22/10 | **Até 140 kHz a 312,5 kS/s (22/10, perfil `cadeia_tensao_312k`):** −3 dB em 16,8 kHz; 2ª ordem com f0 = 24,2 kHz e Q = 0,53 (resíduo de 0,1 dB em 3,5 décadas); −30,6 dB em 140 kHz. A 0,13 dB rms do de 19/10. **[T3f](bench-results.md#t3f-a-fase-da-cadeia-por-ondas-quadradas) (22/10), magnitude e fase por ondas quadradas, sem referência (perfil `cadeia_tensao_fase`, até 180 kHz):** dois polos reais em 22,81 kHz (Q = 0,5001) e um em 800 kHz; −3 dB em 14,68 kHz; resíduo de 0,01 dB e 0,14°; fase mínima confirmada. **Confirmado em 23/10 por senoides com o gerador como referência** ([T9 e T8](bench-results.md#t9-e-t8-sinais-de-espectro-conhecido-e-aliasing)): 10 tons de 60 Hz a 270 kHz a ±0,05 dB do modelo, e o polo de 800 kHz é da cadeia. Os perfis por senoides com o osciloscópio (1,2 a 1,3 dB altos acima de 40 kHz) erraram pela referência: **o de produção é o `cadeia_tensao_fase`** | O `calibrar` na faixa de produção (±10,24 V), sem osciloscópio ([próxima ida](#passo-a-passo-da-próxima-ida-a-sonda-de-corrente-e-a-faixa-de-produção-sem-osciloscópio-2-h-30)) |
| [T4](#t4-frequência-de-amostragem-real) | 🟡 19/10 | Taxa = 200 MHz ÷ ticks confirmada (102,4 kS/s: −64,0 ppm; 110 kS/s: −100,0 ppm; as exatas concordam em 0,02 ppm) | Leitura do contador do osciloscópio (separa gerador e cristal: hoje, −43,2 ppm somados) |
| [T5](#t5-distorção-e-faixa-dinâmica) | ⏳ | Prévia, das capturas do T4: SINAD 61 dB e ENOB 14,4 bits com o tom em −27,5 dBFS; THD −71,6 dB, limitado pelo gerador | Tudo |
| [T6](#t6-vários-canais-diafonia-e-atraso) | 🟡 19/10 | Diafonia 1 → 0 de −94,7 dB em 10 kHz; atraso entre canais 9,954 µs (esperado 10,000) | Refazer o ponto de 40 kHz em **20 kHz** (com 2 canais a Nyquist é 25 kHz) |
| [T7](#t7-integridade-e-limite-de-taxa) | 🟡 21/10 | O salto de 7 µs nas trocas de buffer sumiu (≤ 0,06 µs). [T7e](#t7e-onde-está-o-limite-de-taxa): as esperas do CS descem ao piso do datasheet (`3,1,3`) sem perda nenhuma; teto de 326 kS/s; **trabalho proposto: `6,2,6` a 250 kS/s; o padrão ficou em `3,1,3` a 312,5 kS/s**. Achado: degrau de 5 a 13 µs a cada 10,74 s (o rebase do contador), corrigido no firmware | ✅ 22/10: **[T7f](#t7f-o-período-entre-amostras-a-grade-de-tempo)**, a grade exata: jitter de 8,5 → 0,00 ns, degraus de 0 ciclo, ruído com o tom de 2,23 → 0,77 LSB, nenhuma atrasada a 312,5 kS/s (folga de 3 ciclos). Achado na análise: o quadro durava 605 + (bits 1 da amostra) ciclos; corrigido no firmware. **2ª rodada (22/10), com o quadro fixo:** folga de 25 ciclos com qualquer sinal, teto de 327,9 kS/s. **[T7g](bench-results.md#t7g-o-spi-rápido), o SPI rápido:** 0 leituras divergentes (margem do SDO ≥ 15 ns para cada lado), o mesmo ruído, período constante até 419,3 kS/s e 18 ciclos de folga a 400 kS/s: **o padrão desde 22/10** (`--spi lenta` volta ao de antes). Falta: T7d |
| [T8](#t8-aliasing) | ✅ 23/10 | O tom acima da Nyquist dobra com a atenuação da cadeia na frequência **real**, a 0,01 dB: 130 kHz a 100 kS/s (em 30 kHz), 270 kHz a 400 e 320 kS/s (em 130 e 50 kHz); −30,6 dB em 130 kHz e −43,5 dB em 270 kHz | — |
| [T9](#t9-sinais-de-espectro-conhecido) | 🟡 23/10 | 60 Hz de 16 Vpp com tons de 9 kHz (−60 e −70 dBc), 25 kHz (−40 dBc), AM a 40 kHz e FM a 75 kHz, a 400 kS/s: os tons a ±0,05 dB do nominal com o perfil; as bandas laterais da AM a 0,02 dB da teoria; menor tom detectável de 8 µV (9 kHz) a 105 µV (180 kHz) de pico em 30 s. A FM tem o espectro certo e a potência 1,6 dB abaixo | T9b (dois tons); 75 kHz sem FM (separa o gerador); o T9a já está nas quadradas do T3f |
| Alimentação | ✅ 23/10 | **A placa de aquisição só funciona com a fonte de 5 V na BeagleBone**: pelo USB, o pino de +5 V do conector fica sem tensão e o ADC, mudo (por projeto da placa). O laço de terra pelo gerador põe 33 µV de 60 Hz no pino, 106 dB abaixo da fundamental de produção | — |
| [T10](#t10-perfil-da-sonda-de-corrente) | ⏳ | — | Tudo: é o objetivo central ([próxima ida](#passo-a-passo-da-próxima-ida-a-sonda-de-corrente-e-a-faixa-de-produção-sem-osciloscópio-2-h-30)) |
| [T11](#t11-ponta-a-ponta) | ⏳ | — | Depois do T10 |

### O bloco configurável (v1.1.5): validado na placa em 05/12/2026

O bloco (o buffer da PRU) deixou de ser fixo em 1 048 576 amostras: o `ler_adc` o escreve na memória compartilhada
(o `amostras_por_buffer`, protocolo 6), e o `--amostras-por-bloco N|auto` o escolhe a cada captura. A 20 kS/s, um
bloco inteiro levava 52 s para encher, e nada aparecia antes. Conferido na placa pelo USB, com o firmware
`v1.1.4-3-g9aa1bdd`, no canal 1 sem sinal:

| Captura | Bloco | Resultado |
|---|---|---|
| `20000 1 --duracao 10s` | 5000 (0,25 s, automático) | O 1º bloco em 0,253 s; 40 blocos = 10,00 s; código 0, integridade limpa, taxa +0,00 % |
| `400000 0,1 --duracao 60s` no cartão | 100 000 (automático) | 240 blocos; fila de 167 blocos (31,9 MiB, 41,8 s), que chegou a 2; o pior `fwrite` no cartão levou 407 ms contra 250 ms de um bloco, sem perda (a fila absorveu); grade exata, folga de 18 ciclos |
| `400000 1 --duracao 20s --amostras-por-bloco 1024` | 1024 (2,56 ms) | 7813 blocos; fila de 4096, que chegou a 4; integridade limpa, taxa +0,01 % |
| `400000 0,1 --duracao 60s -o -` pelo SSH até o computador | 100 000 | 240 blocos, o pior envio em 27 ms; fechada no computador (`saida_continua.fechar`) com o CRC conferido e 0 bytes descartados |
| `400000 0 --blocos 1` (o de antes) | 1 048 576 (o máximo) | O mesmo arquivo de antes (2 101 248 bytes) |
| `20000 1 --blocos 1 --amostras-por-bloco auto` | 5000 | A captura inteira em 0,65 s, com a partida da PRU |

Para repetir: `sudo ./ler_adc 20000 1 --duracao 10s -v -o B20k.bin` (a linha `Bloco  5000 amostras = 250 ms
(automático)` e o 1º bloco em ~0,25 s) e `sudo ./ler_adc 400000 0,1 --duracao 60s -v -o B400k.bin` (a linha `a fila
de gravação chegou a ... de 167 blocos`, sem o aviso de pouca margem). Apague os dois depois de conferir.

### Uma captura por vez (v1.1.5): validado na placa em 06/12/2026

O `ler_adc` pega a trava `/run/lock/ler_adc.lock` antes de tocar na PRU (AQ-01): com outra captura rodando, ele
avisa de quem é e espera na fila. Conferido na placa pelo USB, com o firmware `v1.1.4-23-g3960991`, no canal 1 na
tomada, com uma captura A (`20000 1 --duracao 60s`) segurando a trava:

| Caso | Resultado |
|---|---|
| `--sem-fila` | Código 7 em 0,25 s, com o dono: `pid 2522, aq01_a.bin, desde 03:00:43` |
| `--esperar-no-maximo 2` | As linhas `fila` e `fim` (motivo `ocupada`), código 7 em 2,26 s |
| Ctrl+C (o `SIGINT` no `ler_adc`) na fila | Código 5 em 0,21 s: "interrompida na fila: a PRU não foi tocada" |
| B (`400000 1 --blocos 2`) na fila, e o Ctrl+C em A | B começou 0,58 s depois; 2 blocos, código 0, integridade limpa; A com o 5 |
| `verificar` com uma captura rodando | Esperou a vez e rodou (código 0) |
| O roteiro do aplicativo (o shell de root do Parar, `-o -`), o Parar na fila | Código 5 em 0,06 s, nada no stdout |
| O roteiro do aplicativo na fila, e o Parar já capturando | Começou 0,69 s depois do fim de A; 8 blocos, código 0, 1 608 192 bytes (o cabeçalho, os blocos e o final) |

Para repetir, em dois terminais: `sudo ./ler_adc 20000 1 --duracao 60s -o A.bin` no primeiro e `sudo ./ler_adc
400000 1 --blocos 2 -o B.bin` no segundo, que tem de avisar de quem é a captura e esperar; o Ctrl+C no primeiro
solta a placa, e o segundo grava. Um `kill -INT` no `sudo` (e não no `ler_adc`) não chega: o `sudo` não repassa um
sinal mandado do mesmo grupo de processos. Apague os dois depois de conferir.

O agente da placa (o `conferir` em passos com nome, do QLD-01) deu a mesma `saude` do de antes, campo a campo (fora a
carga, o relógio e a memória livre, que mudam de uma chamada para a outra).

### Validação da revisão de 11/11/2026 do firmware (~40 min, ANTES do resto da próxima ida)

A revisão de 11/11/2026 só foi conferida no computador (o simulador da PRU, o `ler_adc` contra uma placa falsa e os
scripts contra um `ler_adc` falso). O laço principal da PRU não mudou; mudaram o começo da captura (2 ms de espera
depois de configurar o ADC, protocolo 5), o `ler_adc` (arquivos acima de 2 GiB, o código 5, o SIGHUP, a hora, a taxa
medida, o `fsync`) e o `coletar.sh` (a conferência do sinal de cada captura, os campos do cabeçalho v8 no `conferir`).
Depois veio o cabeçalho v9 (4096 bytes, com o CRC das amostras, o sinal de cada canal e o ganho declarado), que mudou o
caminho de cada bloco no ARM (cópia da DDR, CRC e gravação): o passo 10 o confere. Cada passo abaixo diz o comando, o
que esperar e o que fazer se der diferente. Faça-os em ordem: se o passo 1 ou o 2
falhar, volte ao firmware anterior (no computador, `git checkout 018c500`, o `main` de antes da revisão, e
`scripts/BeagleBone_Setup.sh preparar`; `git checkout -` desfaz) e siga a ida com ele.

| # | Comando | Esperado | Se der diferente |
|---|---|---|---|
| 1 | No computador: `scripts/BeagleBone_Setup.sh preparar` | O `make` termina sem erro (o `clpru` aceita as 4 instruções novas do `spi_core.asm`; o gcc da placa aceita o `_Static_assert` do `off_t` de 64 bits) e "PRU0 rodando o firmware novo" | Erro do `clpru` em `LDI r1.w0`/`r1.w2` ou em `espera_acomodacao`: anote a linha e a mensagem. Erro do `_Static_assert`: anote a versão do gcc (`gcc --version`). Nos dois casos, volte ao firmware anterior |
| 2 | Na placa: `./coletar.sh conferir` (o gerador como estiver) | `captura íntegra, grade exata (folga de 18 a 23 ciclos), 0 divergências de leitura`: a folga a 400 kS/s é a do T7g e das capturas de 03/11, porque o laço não mudou. Uma linha `placa A335BNLT ... · BeagleBoard.org Debian ... · kernel ...`; a linha do relógio (o alerta de "não sincronizado por NTP" é normal sem internet: confira se a hora mostrada está certa); a linha do disco. Nenhum alerta de "protocolo 4" | Folga fora de 18 a 23: o laço mudou sem querer; não siga, anote a folga e a saída do `make`. `o firmware da PRU não é o deste ler_adc`: o `setup.sh` não carregou o fw novo, rode `sudo ./setup.sh`. Placa, imagem ou kernel vazios: rode `sudo ./ler_adc --blocos 1 -v -o /tmp/x.bin` e `ls -l /sys/bus/nvmem/devices/ /sys/bus/i2c/devices/0-0050/ /etc/dogtag` e anote (o caminho da EEPROM nesta imagem é outro); as capturas valem assim mesmo. Hora errada: `scripts/BeagleBone_Setup.sh hora` |
| 3 | Tom de 10,000 kHz, 20 Vpp, High-Z, no canal 1: `./coletar.sh bancada --partes S` (2 capturas de 60 s a 400 kS/s, com 1 e 2 canais) | Nas duas: `✓ folga 18 ciclos · divergências A 0, C 0 · ARM 400000 Hz (±0,05 %) · 0.867 Vpp, 10000.0 Hz` (a folga, de 18 a 23; o nível, perto disso), sem pergunta sobre o sinal (20 Vpp ÷ 19,357 × 0,839 do filtro em 10 kHz = 0,867 Vpp). No computador, `uv run scripts/medir_captura.py $DIA/T7g_*/S_*.bin --max-amostras 3145000`: jitter 0,00 ns e degraus de 0 ciclo nas trocas e nos rebases, como no T7f | Amostras atrasadas ou folga menor: compare com a mesma captura no firmware anterior. O script pergunta do sinal com o gerador certo: anote o Vpp e a frequência medidos e responda `s`; o nível esperado ou a tolerância (25 %) precisam de ajuste, e as capturas valem |
| 4 | Entrada do canal 1 em curto (ou o gerador desligado). `for f in 20.48 5.12 20.48 5.12; do sudo ./ler_adc 400000 1 --faixa-adc 1:$f --blocos 1 -o TRANS_${f}_$(date +%s).bin -t "transitorio $f"; sleep 1; done` e depois `for a in TRANS_*.bin; do echo "$a: $(od -An -tu2 -j 4096 -N 16 "$a") \| $(od -An -tu2 -j 12096 -N 16 "$a")"; done` | Em cada captura, as 8 primeiras amostras (à esquerda da barra) valem o mesmo que as 8 tomadas 4000 amostras depois (à direita), a menos do ruído (±3 LSB): a troca de faixa não deixa mais transitório. Antes da revisão, as primeiras decaíam de centenas a milhares de LSB | As primeiras amostras ainda decaem: a espera de 2 ms não bastou ou o transitório não é só de tempo. Anote os números das 4 capturas e continue pulando o começo nas medidas de ruído e DC (`--inicio 100`, como até aqui) |
| 5 | `sudo ./ler_adc --blocos 20 -o INT.bin; echo "codigo $?"` e, depois de ~6 s, Ctrl+C | `! Captura interrompida antes do fim` e `codigo 5`; `ls -l INT.bin` = 4096 + 2 097 152 × os blocos da linha `Arquivo` | Código 0: o `ler_adc` em uso não é o novo (`./ler_adc --help` tem de citar o código 5) |
| 6 | `./coletar.sh aliasing --segundos 30` (3 capturas, ~2 min) e, durante a 1ª, **feche a janela do ssh**. Reconecte depois de 2 min e veja `cat ALS_*/resumo.csv` e `ls -l ALS_*/` | As 3 linhas com `codigo_saida` 0 e os arquivos inteiros: 25 169 920 bytes a 400 e a 390,625 kS/s (12 blocos) e 20 975 616 a 320 kS/s (10 blocos). A queda da conexão não cortou a captura em curso | Uma linha com o código 5 ou um arquivo menor: a captura foi cortada; anote qual e rode `./coletar.sh aliasing --continuar` (ele a refaz). Diga também como a conexão caiu (USB, Wi-Fi) |
| 7 | Onda quadrada de 256 Hz, 20 Vpp, High-Z, no canal 1: `./coletar.sh calibrar --quadradas 256,25344 --taxas 400000 --faixa 5.12 --segundos 10` (ele pede cada quadrada) | perto de `· 1.033 Vpp, 256.0 Hz` e, na de 25344 Hz, de `· 0.633 Vpp, 25344.0 Hz` (o filtro do ADC deixa 61 % do pico a pico dela), sem pergunta sobre o sinal | Pergunta com o gerador certo: anote o medido, responda `s`. Se for só a de 25344 Hz, é o modelo do filtro (`queda_da_quadrada`); se forem as duas, o divisor ou o High-Z do gerador |
| 8 | A mesma quadrada de 256 Hz com o gerador em **0,5 Vpp**: `./coletar.sh calibrar --quadradas 256 --taxas 400000 --faixa 5.12 --segundos 10` | O script para: `O sinal não é o esperado: o nível no canal 1: esperado ~1.033 Vpp no pino, medido 0.026 (-97 %)`. Ponha o gerador em 20 Vpp e dê Enter: a captura é repetida e passa | Não parou: a conferência não rodou (o `resumo.csv` tem a coluna `sinal`?). Anote a linha da captura |
| 9 | Opcional, se houver 2,3 GB livres e 46 min (no almoço): `sudo ./ler_adc 400000 1 --duracao 46m -o GRANDE.bin -t "mais de 2 GiB"; echo "codigo $?"` | `✓ Captura concluída`, 11040 blocos (os automáticos, de 0,25 s; eram 1053 até a v1.1.4), `codigo 0`, e `ls -l GRANDE.bin` com 2 208 004 096 bytes | `a gravação do bloco 10738 parou ... (File too large)`: o `off_t` continua de 32 bits nesta placa; anote `gcc --version` e `getconf LONG_BIT`. Apague o arquivo depois de conferir |
| 10 | Com o tom do passo 3: `sudo ./ler_adc 400000 1 --faixa-adc 1:5.12 --ganho 1:19.357 --blocos 12 -v -o V9.bin`; depois, no computador (`lab trazer V9.bin`), `uv run scripts/adc_tool.py info $DIA/V9.bin` | Na placa: a linha `Canal 1  de ... a ... V no pino (~0.867 Vpp = ~16.8 V pico a pico), média ..., ~306 mV rms sem o DC`, sem aviso de saturação, e, com `-v`, `gravação no ARM (a thread da fila): ... por bloco em média, o pior ...` (o pior abaixo de ~400 ms, contra os 2,6 s de um bloco) e `a fila de gravação chegou a 1 ou 2 de ... blocos`. No computador: `CRC-32 das amostras: confere`, a linha `Captura <id> em '<nome da placa>': ler_adc 400000 1 ...` e o sinal do canal | A fila passando de alguns blocos, ou o aviso de pouca margem: a gravação ficou lenta nesta placa; anote os ms e avise antes de capturas longas. CRC que não confere: copie de novo; se persistir, compare `md5sum` na placa e no computador e anote. Aviso de saturação com o tom de 20 Vpp em ±2,56 V: confira a faixa |
| 11 | O T10-0 do passo a passo abaixo, já com `--esperado-vpp` e `--ganho 19.65` | O K de baixa frequência perto de 1: a sensibilidade de 50,9 mV/A confirmada, com a data e a pasta para o `bench-results.md` | K longe de 1: a sensibilidade é K × 50,9 mV/A; corrija o `$GI` (1 ÷ a sensibilidade), o `SENSIBILIDADE_CORRENTE` do `coleta/comum.sh` e o fato 5 |

Anote também quanto tempo cada captura das coletas passou a levar a mais (a conferência do sinal lê 131 072 amostras
com `od` e `awk`, ~1 a 2 s na BeagleBone, e o `fsync` do fim de cada captura depende do cartão): se passar de ~5 s por
captura, avise.

### Passo a passo da próxima ida: a sonda de corrente e a faixa de produção, sem osciloscópio (~2 h 30)

As senoides de 23/10 ([T9 e T8](bench-results.md#t9-e-t8-sinais-de-espectro-conhecido-e-aliasing)) fecharam duas
das três perguntas da ida anterior sem osciloscópio: o perfil por ondas quadradas está certo e o polo de 800 kHz é da
cadeia. A avaliação das sondas pelo osciloscópio fica para depois. Para o perfil, faltam duas coisas, e as duas
dispensam o osciloscópio: a **sonda de corrente** (T10, o objetivo central), pela razão de dois canais com um resistor
puro, e a **cadeia de tensão na faixa de produção** (±10,24 V).

**Antes de ir (em casa, 15 min).**

* **A fonte de 5 V da BeagleBone.** Sem ela a placa de aquisição não liga: pelo USB, o pino de +5 V do conector
  fica sem tensão ([23/10](bench-results.md#a-alimentação-da-placa-e-o-terra)).
* **Um resistor de 5 a 10 Ω não indutivo** (filme de potência, ou vários SMD em paralelo; 2 A em 5 Ω são 20 W).
  Meça-o a 4 fios no Fluke e anote R com 4 algarismos: ele entra como `--resistencia R`, no lugar do
  `medir_shunt.py`. Um resíduo de 50 nH em 10 Ω dá 0,2° em 100 kHz. Outro valor também serve (33 Ω com 16 espiras
  dá sinal de sobra: a conta está no passo 4); o que pesa é a indutância (passo 3).
* **Fio para 20 espiras** no SCT013 (e fita para fixá-las) e, se houver, a **fonte de corrente quadrada bipolar** de
  1 a 2 A (uma meia-ponte de MOSFET acionada pelo gerador, ou um amplificador de banda larga). Com a sensibilidade medida
  (50,9 mV/A), o gerador sozinho (~3 A·espira com 20 espiras e 10 Ω) já dá ~0,3 Vpp no pino: a fonte deixou de ser
  necessária pelo sinal (o T10-0 confirma). Com ela, cuide da saturação: ±2 A com 20 espiras são 2,0 V de pico em ±2,56 V.
* **Espaço na placa:** ~2,1 GB (1,4 GB da tensão e 0,7 GB da corrente). Traga as capturas anteriores antes.
* **O caderno** (`cp docs/lab-notes-template.md $DIA/anotacoes.md`), preenchido durante: o de 23/10 ficou vazio, e o
  relatório precisa da montagem de cada teste.

**1. Conferir (5 min).** A BeagleBone na fonte de 5 V e, no gerador, a mesma quadrada com que o `calibrar` começa
(assim o passo 2 sai sem mexer no gerador): **onda quadrada de 256 Hz, 20 Vpp, offset 0 V, duty 50 %, carga em
High-Z**, na entrada do divisor (canal 1). O `--ganho` é o do divisor, para o Vpp ser conferido na entrada:

```bash
./coletar.sh conferir --esperado-vpp 20 --ganho 19.357
```

* **OK:** ~1,03 Vpp no pino (≈ 20 Vpp na entrada), offset perto de 0 e nenhuma amostra fora da grade.
* **O gerador não aceita 20 Vpp:** a carga dele está em 50 Ω (o máximo ali é 10 Vpp). Mude para High-Z: o divisor
  é uma carga alta, e só em High-Z o valor do visor é o que chega a ele.
* **"ADC mudo"** (todas as amostras iguais): a placa sem os 5 V da fonte, ou os pinos da PRU sem configuração
  (`sudo ./setup.sh`).
* **Quase só ruído:** a saída do gerador desligada, ou o cabo fora da entrada do divisor.

**2. A faixa de produção da cadeia de tensão (~40 min, com 17 trocas de quadrada no gerador).** O `calibrar` mede as
quadradas nas duas faixas, ±10,24 V (a de produção) e ±2,56 V (a do T3f, que repete o perfil em outro dia), a 312,5
e a 400 kS/s:

```bash
./coletar.sh calibrar      # 68 capturas de 30 s, ~37 min, ~1,4 GB
```

No computador, os comandos saem no fim da coleta, um por faixa. O de ±10,24 V grava o perfil de produção:

```fish
uv run scripts/medir_fase.py $DIA/CAL_*/F_*_f20.48_*.bin --csv $DIA/fase_f20.48.csv --plot $DIA/bode_f20.48.png --perfil-base scripts/sondas/cadeia_tensao_fase.json --saida-perfil scripts/sondas/cadeia_tensao_fase_1024.json --ganho-baixa-frequencia 0.99795
uv run scripts/medir_fase.py $DIA/CAL_*/F_*_f5.12_*.bin --csv $DIA/fase_f5.12.csv --plot $DIA/bode_f5.12.png
```

* **f0, Q e o polo iguais nas duas faixas** (a ~0,1 %, o polo dentro da incerteza): a faixa não muda a resposta, e o
  perfil se reproduziu em outro dia.
* **O polo (ou f0) mudou:** é do PGA do ADC, e cada faixa tem o seu perfil. Em produção, o de ±10,24 V.

Se der tempo, repita três senoides de 23/10 na faixa de produção (5 min), para a mesma conferência por senoides:

```bash
mkdir -p SH_$(date +%F) && sudo ./ler_adc 400000 1 --faixa-adc 1:20.48 --duracao 30s --grandeza 1:tensao --sonda 1:cadeia_tensao_fase_1024 -o SH_$(date +%F)/S1_25k_f20.48.bin -t "S1 25 kHz em 20.48" -d "60 Hz 16 Vpp + 25 kHz 0,16 Vpp"
```

(e o mesmo com 130 kHz e com 270 kHz, 0,5 Vpp: `S4_130k_f20.48.bin` e `S4c_270k_f20.48.bin`).

**3. O laço de corrente (15 min).**

```text
gerador ou fonte de corrente ─► R (não indutivo) ─► N espiras no SCT013 ─► retorno ao terra
                                │                    (no condutor do lado do terra, onde a tensão quase não varia)
                                └─► entrada do divisor de tensão (canal 1): mede V = R·I
SCT013 ─► placa (canal 0, ±2,56 V)
```

O lado frio de R vai ao terra comum, num ponto só. Sem corrente contínua no laço: ela magnetiza o núcleo do TC (com
DC, um capacitor grande em série).

**O gerador: High-Z e 20 Vpp**, como ficou do passo 1. O modo de carga do gerador não muda o que ele entrega: muda
só o número do visor. O gerador é uma fonte de no máximo 20 Vpp em vazio, atrás de 50 Ω.

* Em **High-Z**, o visor mostra a tensão em vazio (até 20 Vpp).
* Em **50 Ω**, o visor mostra a metade dela, que é o que chegaria a uma carga de 50 Ω (até 10 Vpp).

"20 Vpp em High-Z" e "10 Vpp em 50 Ω" são, portanto, a mesma saída. No laço, a corrente é 20 Vpp ÷ (50 Ω + R). A
tensão em R é uma fração disso que nenhum dos dois modos mostra: 7,98 Vpp com 33,18 Ω. **O perfil não depende do
modo**, porque o canal 1 mede a tensão que de fato chega a R. Só o `--esperado-vpp` (passo 4) depende dele. A conta
do passo 4 supõe 20 Vpp em High-Z, ou 10 Vpp em 50 Ω. Com o gerador em outra amplitude, multiplique o
`--esperado-vpp` pela mesma fração (metade da amplitude, metade do valor).

**A indutância de R é o que pesa.** O método calcula a corrente como I = V/R. Uma indutância em série com R faz a
sonda parecer perder ganho e atrasar, e o perfil "corrigiria" isso em produção.

* **O que conta como R:** a impedância entre os dois pontos em que o canal 1 mede, ou seja, a entrada do divisor e o
  terra dele. Pode ser só o resistor, ou o resistor e fios e espiras, conforme onde o divisor está ligado. O que fica
  fora desses dois pontos só muda quanta corrente passa, não a medida.
* **Por que a indutância não pode ficar no perfil, mesmo com a montagem sempre igual:** em produção, a sonda mede a
  corrente de um condutor, e o resistor da calibração não está lá. A indutância do laço muda quanta corrente passa,
  não o modo como a sonda a mede. O que ela estraga é a régua da calibração, I = V/R. Se ficasse no perfil, toda
  corrente medida em produção sairia com esse erro: ~20° e algumas décimas de dB em 89 kHz.
* **O que se viu em 03/11:** com um resistor de fio de 33,58 Ω e 16 espiras, a fase da razão cresceu como uma
  indutância fixa de ~20 µH em série (19 a 21 µH de 3,8 a 88 kHz): −19,5° e −0,52 dB em 88 kHz. Em 13/11, com o
  mesmo laço e outro gerador, a curva se repetiu: −19,6° em 89 kHz.
* **Por que não dá para separar:** a razão não distingue a indutância de R de um polo da própria sonda.
* **Com um resistor de fio:** meça a impedância Z(f) dele (o passo 3b) e troque o `--resistencia` pelo `--shunt`. As
  capturas não dependem disso, porque o `--shunt` entra na análise. Guarde e identifique o resistor para medi-lo
  depois, se hoje não der.

**3b. A impedância do resistor no osciloscópio (~20 min, só se R for de fio).** A ponta diferencial mede a tensão
sobre R, e a ponta de corrente mede a corrente por ele, na mesma captura. O `medir_shunt.py` divide uma pela outra em
cada harmônico da quadrada e dá Z(f), com a fase. O laço é o do passo 3, com o gerador em 20 Vpp High-Z. A BeagleBone
pode continuar ligada: o divisor em paralelo com R muda Z em 0,1 %.

O que é preciso: o osciloscópio MSO46, a ponta diferencial THDP0200, a ponta de corrente TCP0030A, um pendrive e o
Fluke.

1. **R a 4 fios, entre os dois pontos do canal 1.** Meça onde o divisor se liga, entre a entrada dele e o terra dele, e
   não de uma ponta a outra do laço. Se o divisor estiver ligado nos terminais do resistor, as espiras ficam de fora.
   * No Fluke de bancada, use a função de 4 fios.
   * Num Fluke de mão, que mede a 2 fios: encoste uma ponta na outra, aperte REL (ou Δ) para descontar os cabos e só
     então meça R.

   Anote R com 4 algarismos: ele é o `--resistencia-dc` daqui e o `--resistencia` dos outros comandos. Os 0,4 Ω entre
   33,18 e 33,58 Ω mudam o K do perfil em 1,2 %.
2. **A ponta de tensão, a THDP0200, no canal 1 do osciloscópio.**
   * Ligue-a ao CH1. O osciloscópio reconhece a ponta e ajusta a escala sozinho.
   * Escolha a faixa de **±150 V** no botão da caixa da ponta. A de ±1500 V atenua 10 vezes mais e afoga os ~8 Vpp
     no ruído.
   * Prenda as garras nos **mesmos dois pontos do divisor**: a **+** onde a entrada do divisor se liga, do lado do
     gerador, e a **−** onde o terra dele se liga. A ponta mede só o que fica entre as garras, e tem de medir a mesma
     tensão que o canal 1.
3. **A ponta de corrente, a TCP0030A, no canal 2.**
   * Ligue-a ao CH2 e escolha a faixa de **5 A** no botão da caixa da ponta.
   * **Desmagnetize a ponta.** Com a garra fechada e travada e sem fio dentro, aperte DEGAUSS na caixa da ponta e
     espere a luz parar de piscar. O osciloscópio também pede isso quando a ponta é ligada.
   * Abra a garra, passe **uma vez** o fio que sai de R, no mesmo ramo dele, e feche e trave a garra. Não passe as 16
     espiras: só esse fio.
   * Ponha a **seta da ponta no sentido da corrente**: do gerador para R, e de R para o terra. Com a seta invertida, o
     resultado sai com 180° de fase.
4. **O osciloscópio.** Para abrir o menu de um canal, toque duas vezes no rótulo dele, embaixo da tela.
   * **Nos dois canais:** acoplamento DC, offset 0 e **limite de banda de 20 MHz**. Use o mesmo limite nos dois: um
     filtro em um canal só cria fase entre eles.
   * **Aquisição:** **High Res**.
   * **Escalas:** CH1 em **2 V/div** (~8 Vpp) e CH2 em **50 mA/div** (~240 mApp). As duas ondas têm de caber inteiras
     na tela, com folga em cima e embaixo: um pico cortado estraga os harmônicos.
   * **Deskew:** se o menu do canal oferecer o deskew das pontas, com o valor recomendado ou estático, aplique-o nos
     dois canais. Se não oferecer, deixe 0. Um erro de 10 ns dá 0,3° em 90 kHz.
   * **Gatilho:** borda de subida no CH1, nível 0 V, modo Normal.
5. **A captura de 1280 Hz.**
   * No gerador: quadrada de 1280 Hz, 20 Vpp, High-Z, a mesma do T10-0.
   * No horizontal (toque duas vezes no rótulo Horizontal): **10 ms/div** e registro de **1 M pontos**. São 100 ms de
     captura, 128 períodos, a 10 MS/s.
   * Aperte **Single** e espere a captura parar.
   * Salve em File → Save As → Waveform:
     * fonte: **todos os canais**, para o CH1 e o CH2 ficarem no mesmo arquivo;
     * formato: **.csv**;
     * destino: o pendrive;
     * nome: **`shunt_1280Hz`**. O script tira a frequência do nome.

     Se não houver a opção de todos os canais e o osciloscópio gravar um arquivo por canal, traga os dois arquivos:
     dá para juntá-los no computador.
6. **A captura de 20736 Hz.** Mude o gerador para 20736 Hz, com os mesmos 20 Vpp em High-Z. No horizontal, use **1 ms/div**,
   com o mesmo registro de 1 M pontos: são 10 ms, ~200 períodos, a 100 MS/s. O resto fica igual. Aperte **Single** e salve
   como **`shunt_20736Hz`**.
7. **No computador.** Copie os dois `.csv` para `$DIA` e rode:

   ```fish
   uv run scripts/medir_shunt.py $DIA/shunt_1280Hz.csv $DIA/shunt_20736Hz.csv --var-tensao CH1 --var-corrente CH2 --resistencia-dc <R> --csv $DIA/shunt_laco.csv --plot $DIA/shunt.png
   ```

   Confira três linhas da saída:
   * **`R + jωL com R = ... Ω e L = ... nH`.** R tem de ser positivo e perto do Fluke. Se R sair negativo, ou a fase
     perto de ±180°, a seta da TCP0030A estava invertida: rode de novo com `--escala-corrente -1`. Um L de algumas
     centenas de nH quer dizer que o resistor é não indutivo, e o `--resistencia` basta. Um L de ~20 000 nH (20 µH) é
     a indutância de 03/11 e 13/11.
   * **`Em 1280 Hz, |Z| = ... Ω; a 4 fios, ... Ω (... %)`.** É o erro de ganho das duas pontas juntas, que pode chegar a
     2 ou 3 %. Esse erro entraria no K do perfil. Para tirá-lo, rode de novo com `--escala-tensao` igual a R do Fluke
     ÷ o |Z| desta linha. O CSV fica com o R do Fluke e com a fase e a forma de Z(f) medidas pelo osciloscópio.
   * **`em 100 kHz, |Z| = ... Ω e ...°`.** Mostra o quanto R se afasta de um resistor puro na banda que importa.
8. **A análise do T10 com Z(f).** Use os mesmos comandos dos passos 4 e 5, trocando `--resistencia <R>` por
   `--shunt $DIA/shunt_laco.csv`. As capturas já feitas servem: não é preciso capturar de novo.

**4. T10-0: o sinal basta? (10 min).** Uma quadrada só, 10 s, para conferir a sensibilidade e o SNR antes da
coleta. Primeiro, a conta do nível, com o gerador em 20 Vpp High-Z direto no laço:

* a corrente é Ipp = 20 Vpp ÷ (50 Ω + R);
* no pino do canal 0, o `--esperado-vpp` é Ipp × N × 50,9 mV/A;
* em R, a tensão é Ipp × R.

O `calibrar` faz a mesma conta e a mostra no começo quando recebe `--resistencia` e `--espiras`.

| R | N | Corrente | `--esperado-vpp` (canal 0) | Em R, e no pino do canal 1 (±2,56 V) | Potência em R |
|---|---|---|---|---|---|
| 10 Ω | 20 | 333 mApp (±167 mA) | 0,34 | 3,3 Vpp e 0,17 Vpp | 0,28 W |
| 33,18 Ω | 16 | 240 mApp (±120 mA) | 0,196 | 7,98 Vpp e 0,41 Vpp | 0,48 W |

Os dois têm sinal de sobra. O T10-0 de 03/11 rodou com 0,5 Vpp, 40 vezes menos corrente, e já deu 0,14 dB e 0,9° de
incerteza mediana.

```bash
./coletar.sh calibrar --grandeza corrente --canal 0 --canal-referencia 1 --faixa-referencia 5.12 --resistencia <R> --espiras <N> --esperado-vpp <V> --quadradas 1280 --segundos 10 --sonda t10_0
```

A pasta e o comando da análise saem no fim da coleta. Use a pasta desta coleta, não `$DIA/CAL_*`: a pasta do dia tem
também as capturas da tensão (passo 2), e o glob as misturaria.

```fish
uv run scripts/medir_fase.py $DIA/CAL_<data_hora>/F_*.bin --canal 0 --canal-referencia 1 --perfil-referencia scripts/sondas/cadeia_tensao_fase.json --resistencia <R> --espiras <N> --ganho 19.65
```

O K de baixa frequência deve sair perto de 1 (os 50,9 mV/A medidos: `--ganho 19.65`). Longe disso, confira as
espiras e o resistor de carga da placa. Se os harmônicos perderem o SNR antes de ~50 kHz, aumente a corrente.

**5. A coleta do T10 (~25 min).** Com `--faixa-referencia 5.12`, o canal de tensão fica em ±2,56 V e o perfil de
referência é o `cadeia_tensao_fase`, já validado; a parte W pede o condutor fora da garra (a diafonia):

```bash
./coletar.sh calibrar --grandeza corrente --canal 0 --canal-referencia 1 --faixa-referencia 5.12 --diafonia --resistencia <R> --espiras <N> --esperado-vpp <V> --sonda sct013_100a_sn001      # 32 capturas, ~18 min, ~660 MB, e a parte W
```

O comando da análise sai no fim (`medir_fase.py --canal 0 --canal-referencia 1 --perfil-referencia
scripts/sondas/cadeia_tensao_fase.json --resistencia <R> --espiras <N> --ganho 19.65 --diafonia ... --saida-perfil
scripts/sondas/sct013_100a_sn001.json`). O perfil sai com magnitude e fase até ~95 kHz, a Nyquist de cada canal com
dois canais a 400 kS/s, que é também a banda da potência por componente em produção. Com um resistor de fio, rode
sem o `--saida-perfil` até ter o Z(f) dele (passo 3b). Assim, um perfil com a indutância de R não fica com o nome da
sonda.

**5b. Acima de 95 kHz: capturas separadas (~15 min, sem osciloscópio).** Com dois canais, cada um vai a 200 kS/s e
o perfil para em ~95 kHz. Cada canal sozinho, a 400 kS/s, vai até ~190 kHz. Para cada quadrada, o gerador parado
nela, faça três capturas em seguida: a corrente sozinha, a tensão sozinha e as duas juntas. A de dois canais dá a
fase e o módulo da fundamental às outras duas, e nos harmônicos abaixo de 95 kHz confere o método. Não mexa no laço
entre esta etapa e a medida do Z(f) dele (passo 3b ou o LCR).

```bash
q() { d=ALT_$(date +%F); mkdir -p $d; sudo ./ler_adc 400000 0 --faixa-adc 0:5.12 --duracao 30s --grandeza 0:corrente --sonda 0:sct013_100a_sn001 -o $d/I_quadrada${1}Hz.bin -t "I quadrada $1 Hz" -d "quadrada f=${1}Hz" && sudo ./ler_adc 400000 1 --faixa-adc 1:5.12 --duracao 30s --grandeza 1:tensao --sonda 1:cadeia_tensao_fase -o $d/V_quadrada${1}Hz.bin -t "V quadrada $1 Hz" -d "quadrada f=${1}Hz" && sudo ./ler_adc 400000 0,1 --faixa-adc 0:5.12,1:5.12 --duracao 30s --grandeza 0:corrente,1:tensao -o $d/IV_quadrada${1}Hz.bin -t "IV quadrada $1 Hz" -d "quadrada f=${1}Hz"; }
```

Depois, uma quadrada de cada vez (20 Vpp, High-Z): `q 6912`, `q 20736`, `q 25344`, `q 30976` e `q 38144` (múltiplos
ímpares de 256 Hz, com harmônicos em 104, 114, 127, 145, 155 e 177 kHz). No computador, com o Z(f) do laço como está
e o perfil do passo 5 como âncora (o K e o atraso saem dele na sobreposição; o perfil gravado usa os pontos dele até
o fim e os destas capturas acima):

```fish
uv run scripts/medir_fase.py $DIA/ALT_*/IV_*.bin --canal 0 --canal-referencia 1 --separadas $DIA/ALT_*/I_*.bin $DIA/ALT_*/V_*.bin --perfil-referencia scripts/sondas/cadeia_tensao_fase.json --shunt $DIA/shunt_laco.csv --espiras 16 --ganho 19.65 --ancora scripts/sondas/sct013_100a_sn001.json --csv $DIA/alt.csv --plot $DIA/alt.png --saida-perfil scripts/sondas/sct013_100a_sn001.json
```

Confira na saída, para cada quadrada, a linha `ancoradas em IV_...`: a amplitude do gerador entre as capturas
separadas (centésimos de dB) e a diferença para a de dois canais nos harmônicos em comum (esperado: ≤ 0,01 dB e
≤ 0,1°). E a linha `Âncora`: o resíduo entre esta sessão e a do passo 5 (esperado: ≤ 0,03 dB e ≤ 0,5°).

**6. As conferências (~30 min).** Cada uma é o mesmo comando com `--quadradas "1280 6912 20736"` e outro `--sonda`:

| Conferência | O que muda | Esperado |
|---|---|---|
| A garra invertida | o condutor no sentido contrário (`--sonda sct013_invertida`) | a mesma magnitude e a fase a 180°; o acoplamento capacitivo não inverteria |
| Metade das espiras | `--espiras <N/2>` (10 com 20, 8 com 16) e `--esperado-vpp` pela metade | o mesmo perfil (a capacitância entre espiras não pesa) |
| Metade da corrente | o gerador ou a fonte em metade da amplitude (10 Vpp em High-Z) e `--esperado-vpp` pela metade | o mesmo perfil (o TC linear, o resistor sem aquecer) |
| Reabrir a garra | abrir, fechar e repetir | a repetibilidade |

**7. Se sobrar tempo: os itens curtos (~45 min no total).**

| Item | Tempo | O que fazer |
|---|---|---|
| T1: o pino do canal 1 em curto direto | 5 min | `sudo ./ler_adc 400000 1 --faixa-adc 1:5.12 --duracao 10s -o T1_pino_curto.bin -t "T1 pino em curto"`: o offset de +2,6 mV some (é a ligação do divisor) ou fica (é o ADC) |
| T0: o −10 V | 5 min | uma fonte DC de −10 V no divisor e o Fluke: `sudo ./ler_adc 400000 1 --duracao 5s -o T0_m10v.bin -t "T0 -10 V"` |
| T2 com o firmware atual | 15 min | os 5 níveis DC do [T2](#t2-tensão-contínua-ganho-offset-e-linearidade), a 400 kS/s: o K dos perfis vem de 19/10 |
| T6: o atraso entre canais a 400 kS/s | 5 min | o mesmo sinal nos canais 1 e 2: `sudo ./ler_adc 400000 1,2 --duracao 10s -o T6b_400k.bin -t "T6b 400k"` (esperado: 2,5 µs) |
| T9b: dois tons | 10 min | 20,0 e 20,3 kHz somados no gerador (*Combine*), como no [T9b](#t9-sinais-de-espectro-conhecido) |
| 75 kHz sem FM | 2 min | o S3 sem a modulação: separa o −1,6 dB da FM entre o gerador e a medida |
| Fotos | 10 min | a bancada de cada montagem, a placa e o laço de corrente: não dá para fazê-las depois |

**Antes de sair:** `scripts/BeagleBone_Setup.sh trazer 'CAL_*' $DIA` (e `'SH_*'`, `'T*'`) e o caderno completo.

### Passo a passo da ida anterior: a referência do T3, o polo de ~800 kHz e a faixa de produção (~1 h)

> **Adiado em 02/11/2026.** As etapas 1 e 2 (a ponta e a referência no osciloscópio) ficam para quando houver a
> avaliação das sondas pelo osciloscópio. As perguntas que elas respondiam foram fechadas pelas senoides de 23/10: o
> perfil das quadradas está certo e o polo é da cadeia. A etapa 3 sem `--referencia` está na
> [próxima ida](#passo-a-passo-da-próxima-ida-a-sonda-de-corrente-e-a-faixa-de-produção-sem-osciloscópio-2-h-30).

O [T3f](bench-results.md#t3f-a-fase-da-cadeia-por-ondas-quadradas) (22/10/2026) mediu a cadeia por ondas quadradas,
sem instrumento de referência, e deixou três perguntas:

* **A senoide e a quadrada discordam acima de ~40 kHz.** O perfil por senoides de 22/10 (`cadeia_tensao_312k`) fica
  1,3 dB acima do da quadrada, e essa diferença é a queda da referência lida no osciloscópio (14 % de 50 Hz a
  140 kHz). A suspeita é a **ponta descompensada**: ela leria menos que a tensão real em alta frequência, e uma
  quadrada vista por ela teria os cantos arredondados, o "caráter capacitivo" visto na tela.
* **O polo real em ~800 kHz** (0,2 dB a 170 kHz) é da cadeia ou do gerador? Na cadeia, seria a resistência de saída
  do divisor (dezenas de kΩ) contra a capacitância da entrada do ADC e da fiação (alguns pF). No gerador, seria a
  borda da quadrada (subida de ~0,45 µs). A quadrada mede os dois juntos.
* **O perfil vale na faixa de produção?** Ele foi medido em ±2,56 V, e o canal de tensão usa ±10,24 V em produção. O
  PGA do ADS8688 muda de ganho entre as faixas, e a banda dele pode mudar junto: o polo de 800 kHz pode até ser ele.

A etapa 1 não precisa da BeagleBone.

**1. A ponta (5 min).** Antes de ajustar qualquer coisa, ligue a ponta à saída de calibração do osciloscópio (PROBE
COMP, a quadrada de ~1 kHz) e **fotografe a tela**. É o resultado:

* cantos arredondados: a ponta está subcompensada e perde as frequências altas;
* pico nos cantos: sobrecompensada.

Depois, ajuste o trimmer até a quadrada ficar plana e fotografe de novo. Anote o modelo e a atenuação da ponta.

**2. A referência em 6 frequências (15 min).** Com a ponta compensada, um T3 curto a 400 kS/s:

```bash
./coletar.sh sonda --taxa 400000 --canal-sonda 1 --pontos 6 --freq-min 1000 --freq-max 140k --blocos 1 --faixa-adc 5.12 --sonda conferencia_referencia --grandeza tensao --ref-externa
```

Em cada ponto, digite o RMS do osciloscópio (High Res, ≥ 8 ciclos na tela) e anote no caderno o RMS do **Fluke 289**
(ACV) até 50 kHz. O Fluke não passa pela ponta, então serve de testemunha independente. Leitura do resultado:

* **a referência fica plana**, a menos de ~1 %, como deve ser um gerador em High-Z, **e os pontos caem no
  `cadeia_tensao_fase`** (a ~0,1 dB): a quadrada está certa. Os perfis por senoides (`cadeia_tensao` e
  `cadeia_tensao_312k`) ficam 1,3 dB altos acima de ~40 kHz, e o de produção passa a ser o `cadeia_tensao_fase`;
* **a referência cai de novo**, com o osciloscópio e o Fluke concordando: a tensão no nó cai de verdade, e a
  quadrada não vê essa queda. Traga tudo para investigar.

**3. A borda do gerador e a faixa de produção, de uma vez (~50 min).** O `calibrar` mede as quadradas nas duas
faixas (±10,24 V, a de produção, e ±2,56 V, a do T3f) e, com `--referencia`, pede em cada uma a forma de onda da
entrada no osciloscópio: a **THDP0200** na entrada do divisor, onde a ponta estava no T3 (ligada desde o começo, até o
fim), no modo **Hi Res**, com 100 períodos ou mais na tela e 2 MS/s ou mais. Durante as capturas de cada quadrada,
salve a forma de onda com o nome que o script dá (`ref_<entrada>.csv`, no pendrive):

```bash
./coletar.sh calibrar --referencia      # 68 capturas de 30 s, 17 quadradas, ~1,5 GB: traga as anteriores antes
```

No computador, copie os `ref_*.csv` para a pasta `CAL_*` e analise cada faixa duas vezes, sem e com a entrada medida,
com o K do T2 (medido em ±10,24 V):

```fish
uv run scripts/medir_fase.py $DIA/CAL_*/F_*_f20.48_*.bin --csv $DIA/fase_f20.48_ideal.csv --plot $DIA/bode_f20.48_ideal.png
uv run scripts/medir_fase.py $DIA/CAL_*/F_*_f20.48_*.bin --entrada $DIA/CAL_*/ref_*.csv --csv $DIA/fase_f20.48.csv --plot $DIA/bode_f20.48.png --perfil-base scripts/sondas/cadeia_tensao_fase.json --saida-perfil scripts/sondas/cadeia_tensao_fase_1024.json --ganho-baixa-frequencia 0.99795
uv run scripts/medir_fase.py $DIA/CAL_*/F_*_f5.12_*.bin --entrada $DIA/CAL_*/ref_*.csv --csv $DIA/fase_f5.12.csv --plot $DIA/bode_f5.12.png
```

**O polo de 800 kHz.** Para cada entrada, o log diz quanto ela difere da quadrada ideal ("contra a quadrada ideal,
até ... dB e ...°"):

* **com a entrada medida, o polo some** ("→ sem o polo") e a entrada difere da ideal em ~0,2 dB perto de 170 kHz: o
  polo é do gerador, e o perfil bom é o com `--entrada`;
* **o polo fica** com a entrada medida, e ela é quase ideal: o polo é da cadeia e fica no perfil, como está.

**A faixa de produção.** Compare f0, Q e o polo das duas faixas, com a entrada medida:

* **iguais** (f0 e Q a ~0,1 %, o polo dentro da incerteza): a faixa não muda a resposta, e o perfil também se
  reproduziu em outro dia;
* **o polo mudou** (por exemplo, para ~4 vezes mais alto, como o ganho do PGA): ele é do ADC, e cada faixa precisa
  do seu perfil. Em produção, use o de ±10,24 V.

Com a quadrada a 20 Vpp, a fundamental em ±10,24 V tem ~2100 LSB em vez de ~8300, e o INL pesa 4 vezes mais: a
incerteza da grade sobe, mas é a da faixa que a produção usa. A subida da quadrada também pode ser lida direto na tela
(base de tempo em 100 ns/div ou menos; ~0,45 µs = o gerador, ≲ 0,1 µs = a cadeia), como conferência.

### Passo a passo da próxima ida: o quadro fixo e o SPI rápido

> **Executado em 22/10/2026** (os resultados estão no [T7g](bench-results.md#t7g-o-spi-rápido), no
> [T7f](bench-results.md#t7f-a-grade-de-tempo) e no [T3f](bench-results.md#t3f-a-fase-da-cadeia-por-ondas-quadradas)).

O firmware da 2ª revisão de 22/10/2026 corrige o que a análise do T7f achou: o quadro durava 605 + (bits 1 da
amostra) ciclos, e a troca de buffer fazia 5 acessos à memória de uma vez ([T7f](bench-results.md#t7f-a-grade-de-tempo)).
O simulador calibrado na placa prevê folga ≥ 29 ciclos a 312,5 kS/s (era 3 a 13), qualquer que seja o sinal. O mesmo
firmware traz o SPI rápido como opção (etapa 4). **Esta ida não precisa de osciloscópio no SPI:** a PRU mede a
própria folga e a margem do SDO.

**1. Firmware (10 min).** No computador: `lab`, `lab preparar` e `lab ssh` (ou os comandos da
[etapa 1 do T7f](#passo-a-passo-da-próxima-ida-a-grade-de-tempo-t7f)). O `setup.sh` agora confere também que a
memória dos buffers está fora do Linux. No terminal da placa, a captura de conferência:

```bash
sudo ./ler_adc --blocos 2 --faixa-adc 1:5.12 -o T7_bancada.bin -t "T7 bancada"
```

Esperado: a linha `Grade` com `folga mínima` de **29 a 40 ciclos** (era 5) e, no fim (com `-v`), `PRU parada`.

**2. A bancada (5 min).** A mesma do T7f: senoide de 10,000 kHz, 20 Vpp, High-Z, no canal 1.

**3. A grade de novo (~16 min).** Na BeagleBone:

```bash
./coletar.sh bancada --grade --simular   # 56 capturas, ~16 min, ~540 MB
./coletar.sh bancada --grade
```

Esperado: a mesma folga (29 a 40 ciclos) em todas as capturas G, H e K, com o tom e com o ARM ocupado; na parte J
(agora de 640 a 590 ticks), nenhuma amostra atrasada até ~611 ticks (~327 kS/s; era ~315) e todas a partir de ~600
(~333 kS/s; era ~327). Uma folga que muda com o sinal, ou bem menor que 30, quer dizer que o simulador errou: traga
as capturas.

**4. O SPI rápido (~11 min).** O mesmo firmware tem o SPI rápido como opção (`--spi rapido`: SCLK de ~15,4 MHz
contra ~10,7, teto previsto de ~418 kS/s). Sem osciloscópio no SPI, a margem vem da própria PRU: ela lê cada bit em 3
instantes (60, 75 e 90 ns depois da borda que o lança) e conta os quadros em que eles discordam. Primeiro uma
conferência, com o mesmo tom:

```bash
sudo ./ler_adc --blocos 2 --faixa-adc 1:5.12 --spi rapido -o T7_spi.bin -t "T7 SPI rapido"
```

Esperado: a linha `SPI  rápido, fase B gravada; divergências de leitura: 0 na fase A e 0 na C` (ou alguns em A ou em C:
ainda vale, é a margem de um lado só) e a folga de ~160 ciclos. Depois, a campanha:

```bash
./coletar.sh bancada --spi --simular   # 69 capturas, ~11 min, ~370 MB
./coletar.sh bancada --spi
```

| Parte | O que captura (tom de 10 kHz em ±2,56 V) | Para quê |
|---|---|---|
| P | 312,5 kS/s, 2 blocos: o SPI padrão e o rápido gravando a fase A, a B e a C | O mesmo SINAD e ruído nos quatro = o rápido lê o mesmo dado; as divergências de cada fase |
| S | 60 s a 400 kS/s com o rápido, com 1 canal e com 2 | A taxa nova, longa, com trocas de buffer e rebases |
| T | De 520 a 460 ticks (384,6 a 434,8 kS/s), 1 tick por vez, 2 blocos | O teto do rápido com período constante (previsto ~418 kS/s) |
| U | Ele para e pede: o gerador fora e o canal 1 em curto. O ruído no padrão e no rápido | O piso de ruído com o SCLK mais rápido |

Cada captura mostra `✓ folga N ciclos · divergências A x, C y`. Se a conferência mostrar o dado errado (o SINAD
desaba, ou `Integridade` com quadros ruins), pule a campanha e traga a captura: o padrão continua valendo.

**5. A fase da cadeia (~30 min).** Troque o tom por uma **onda quadrada** no mesmo canal (20 Vpp, High-Z, offset 0,
duty 50 %: confira no menu do gerador que é a quadrada simétrica, não um pulso). Os harmônicos ímpares dela têm fase
conhecida entre si, e a fase de cada um menos n vezes a da fundamental é a fase da cadeia, sem osciloscópio:

```bash
./coletar.sh cadeia    # 24 capturas de 30 s: 7 quadradas (256 a 20736 Hz) e as variantes, nas duas taxas
```

Ele para a cada troca no gerador (12 vezes) e diz a frequência, a amplitude e o offset. Ajuste a frequência com todos
os dígitos (ex.: `20736`). As variantes (1280 Hz em 10 Vpp; 6912 e 20736 Hz em 16 Vpp com offset de +2 e −2 V)
medem o erro do INL do ADC e o reduzem na média. Se o espaço na placa não bastar (~520 MB), traga as capturas
anteriores antes.

No computador, depois: `uv run scripts/medir_fase.py $DIA/T3f_*/F_*.bin --csv $DIA/fase.csv --plot $DIA/bode.png`. A
mesma medida também confere a magnitude do T3 de 22/10 sem o osciloscópio (a referência dele caiu 14 % até 140 kHz).

**6. Antes de sair.** `exit` no terminal da placa e, no computador, `lab trazer 'T7*'` e `lab trazer 'T3f*'`.

### Passo a passo da próxima ida: a grade de tempo (T7f)

> **Executado em 22/10/2026** (os resultados estão no [T7f](bench-results.md#t7f-a-grade-de-tempo)).

O firmware de 22/10/2026 tira o jitter de ~8,5 ns que as capturas de 21/10 tinham e faz a PRU medir a própria
folga ([T7f](#t7f-o-período-entre-amostras-a-grade-de-tempo)). O SPI é o mesmo de 21/10 (`v0.7`, a tag de backup).
Esta ida o valida (~15 min de captura) e, se sobrar tempo, segue para a
[campanha do limite](#passo-a-passo-da-próxima-ida-a-campanha-do-limite-3125-kss), que agora também mede a folga.

**1. Firmware de 22/10 (10 min).** No computador:

```fish
set DIA $DADOS/lab/(date +%F); mkdir -p $DIA/fotos              # a pasta do dia
cp docs/lab-notes-template.md $DIA/anotacoes.md                 # o caderno da sessão: preencha durante
scripts/BeagleBone_Setup.sh preparar                            # relógio, firmware de 22/10, compilação e PRU
script -a $DIA/terminal_bbb.txt -c "scripts/BeagleBone_Setup.sh ssh"   # o terminal da placa, gravado inteiro
```

Atalho: com o alias `lab` (a linha está no topo de [`scripts/sessao_lab.sh`](../scripts/sessao_lab.sh)), as duas
primeiras linhas viram `lab` (que também mostra o estado do código, da placa, do disco e do notebook), a terceira,
`lab preparar`, e a última, `lab ssh`. No fim, `lab trazer 'T7*'`.

No terminal da placa, a captura de conferência:

```bash
sudo ./ler_adc --blocos 2 --faixa-adc 1:5.12 -o T7_bancada.bin -t "T7 bancada"
```

Ela tem de terminar com `Grade  exata: folga mínima N ciclos ...` (toda amostra no ciclo exato da grade). Se
a resposta for `Erro: o firmware da PRU não é o deste ler_adc`, a PRU ficou com o firmware antigo: rode `./setup.sh`
na placa e repita. Se a compilação falhar, me mande o erro (é a primeira compilação do `spi_core.asm` novo no
`clpru`).

**2. A bancada (5 min).** A mesma de 21/10, sem mudar nada: senoide de 10,000 kHz, 20 Vpp, High-Z, no canal 1, e o
contador de frequência do osciloscópio no mesmo sinal (anote a leitura no começo e no fim).

**3. A campanha (~15 min).** Na BeagleBone:

```bash
./coletar.sh bancada --grade --simular   # 46 capturas, ~15 min, ~500 MB: confira o espaço livre
./coletar.sh bancada --grade
```

| Parte | O que captura (tom de 10 kHz em ±2,56 V, padrão: 312,5 kS/s e `3,1,3`) | Para quê |
|---|---|---|
| G | 60 s a 312,5 kS/s; 60 s a 100 kS/s; 5 min a 312,5 kS/s | O jitter e os degraus antes/depois (as de 21/10 são o "antes"), em ~90 trocas de buffer e ~28 rebases |
| H | 60 s a 312,5 kS/s com um `dd` enchendo a DDR do ARM | A folga e o `ler_adc` sob carga: a grade não pode depender do que o ARM faz |
| K | 60 s com 2 canais (312,5 kS/s no total) | A grade com a varredura automática de canais |
| J | De 640 a 600 ticks (312,5 a 333,3 kS/s), 1 tick por vez, 2 blocos | O teto com período constante, captura a captura |

Cada captura mostra `✓ folga N ciclos` no terminal. Na parte J, a folga vai caindo 1 ciclo por tick até a 1ª
amostra atrasada (`! atrasadas ...`): é o teto. Se a conexão cair, `./coletar.sh bancada --continuar` retoma a
`--grade` de onde parou.

**4. O osciloscópio (durante os 5 min da parte G).** CS na ponta (10x, terra curto). Gatilho na **descida** do CS,
base de tempo de 500 ns/div, e a persistência infinita (ou o histograma de período, se o osciloscópio tiver):

* a **próxima** descida do CS aparece 3,200 µs depois do gatilho. Amplie nela (zoom de 10 ns/div);
* com o firmware de 22/10 ela é **uma linha só**; com o de antes (`v0.7`), uma faixa de ~30 ns de largura (os 6
  ciclos da sondagem);
* meça a largura (ou o desvio-padrão do período, nas estatísticas da medida) e **fotografe**
  (`$DIA/fotos/cs_jitter_312k.png`, com a escala visível).

Uma linha fina aqui e o jitter ainda alto nas capturas = o jitter não é da PRU (gerador ou ADC). Uma faixa larga =
o firmware novo não está na PRU (confira a versão na primeira linha do `ler_adc`).

**5. Se sobrar tempo: a campanha do limite** (~35 min, a partir da etapa 3 da
[seção seguinte](#passo-a-passo-da-próxima-ida-a-campanha-do-limite-3125-kss): `./coletar.sh bancada --limite`).

**6. Antes de sair.** Saia do terminal da placa com `exit` e, no computador:

```fish
scripts/BeagleBone_Setup.sh trazer 'T7*' $DIA
```

O pacote é a pasta `T7f_*` (e a `T7e_*`, se a campanha do limite rodou), o `T7_bancada.bin`, o
`terminal_bbb.txt`, a foto do CS e o `anotacoes.md`.

**Quando parar e ir para casa.** Só se a etapa 1 falhar (o `clpru` não compila o `spi_core.asm` novo, ou o
`ler_adc` não vê o protocolo 2 nem depois do `./setup.sh`): traga o erro inteiro. Com a etapa 1 certa, todo o
resto roda sozinho.

### Passo a passo da próxima ida: a campanha do limite (312,5 kS/s)

> **Depois do [T7f](#passo-a-passo-da-próxima-ida-a-grade-de-tempo-t7f)**, no mesmo dia, se sobrar tempo: o
> firmware é o de 22/10 (as etapas 1 e 2 já estão feitas), e cada captura também mostra a folga.

Desde 21/10/2026, o padrão do firmware é **312,5 kS/s** (200 MHz ÷ 640, a primeira taxa exata acima de 300 kS/s:
Nyquist de 156 kHz com 1 canal) com as esperas do CS no **mínimo do datasheet** (`3,1,3`), e o rebase do contador
foi corrigido (o degrau de 10,74 s do [T7e](#t7e-onde-está-o-limite-de-taxa)). Esta ida valida as duas coisas e
mede o limite de taxa com precisão, para o relatório: em passos de 1 tick (5 ns), de 303 a 333 kS/s. São ~35 min
de captura, sem decisões no meio, mais ~20 min de preparação.

**1. Firmware de 21/10 (10 min).** No computador:

```fish
set DIA $DADOS/lab/(date +%F); mkdir -p $DIA/fotos              # a pasta do dia
cp docs/lab-notes-template.md $DIA/anotacoes.md                 # o caderno da sessão: preencha durante
scripts/BeagleBone_Setup.sh preparar                            # relógio, firmware de 21/10, compilação e PRU
script -a $DIA/terminal_bbb.txt -c "scripts/BeagleBone_Setup.sh ssh"   # o terminal da placa, gravado inteiro
```

No terminal da placa, `./ler_adc --help | head -8` tem de dizer `312500 Hz, o padrão`. Se a compilação pelo
`preparar` falhar, rode `./setup.sh` no terminal da placa (e me mande o erro).

**2. A bancada (10 min).** O mesmo sinal de 21/10: senoide de 10,000 kHz, 20 Vpp, High-Z, no canal 1, com o
contador de frequência do osciloscópio no mesmo sinal (anote a leitura no começo e no fim). Confira a interferência
da rede como na [etapa 1 do passo a passo de 21/10](#passo-a-passo-da-próxima-ida-firmware-novo-e-taxa-máxima),
agora na taxa padrão: `sudo ./ler_adc --blocos 1 --faixa-adc 1:5.12 -o T7_bancada.bin -t "T7 bancada"`.

**3. A campanha (~35 min).** Na BeagleBone:

```bash
./coletar.sh bancada --limite --simular   # 132 capturas, ~35 min, ~1,2 GB: confira o espaço livre e o tempo de cada parte
./coletar.sh bancada --limite
```

| Parte | O que captura (tom de 10 kHz em ±2,56 V) | Para quê |
|---|---|---|
| L | De 303 a 333 kS/s em passos de **1 tick** (61 taxas), com `3,1,3` e com `6,2,6`, 2 blocos cada | O limite exato de cada conjunto e a zona de transição: a partir de que taxa aparecem amostras atrasadas, e com que frequência |
| M | 60 s a 312,5, 315, 317,5 e 320 kS/s com `3,1,3`; a 312,5 e 307,7 kS/s com `6,2,6` | A folga perto do limite, em capturas longas que cruzam 2^31 ciclos 5 vezes |
| N | 10 min no padrão (312,5 kS/s, **sem** `--atraso-cs`) | O T7c da configuração nova: a estabilidade, a validação do rebase (55 vezes) e do padrão como uma captura qualquer o usa |
| Q | Ele para e pede: o canal 0 em curto. 2 canais no padrão (156 kS/s por canal) | A diafonia e o atraso entre canais na taxa nova |
| R | Ele para e pede: o gerador fora e o canal 1 em curto. O ruído no padrão e com `6,2,6` | O piso de ruído na taxa nova (o T1 rápido) |

Se o espaço livre não bastar, o `--simular` mostra o tamanho de cada parte: rode `--partes L`, traga as capturas
para o computador, apague-as da placa (`rm -r T7e_*`) e rode `--partes MNQR`. Se a conexão cair, a varredura para
na pausa seguinte com tudo salvo: `./coletar.sh bancada --continuar`. Opcional, se sobrar tempo: `./coletar.sh bancada
--validar` (a configuração `6,2,6` a 250 kS/s em 10 min, ~12 min).

**4. O osciloscópio (durante os 10 min da parte N).** CS e SCLK no padrão: o período do CS é de 3,20 µs, o CS baixo
dura (566 + 2 × (3 + 1)) × 5 ns = 2,87 µs, e o CS alto, ~0,33 µs. Meça os três, anote e **fotografe a tela**
(`$DIA/fotos/cs_padrao_312k.png`, com a base de tempo visível): é a anatomia do quadro no relatório.

**5. Antes de sair.** Saia do terminal da placa com `exit` e, no computador:

```fish
scripts/BeagleBone_Setup.sh trazer 'T7*' $DIA
```

O pacote é a pasta `T7e_*` (as capturas, o `log.txt` e o `resumo.csv`), o `T7_bancada.bin`, o `terminal_bbb.txt`,
as fotos e o `anotacoes.md` preenchido (a bancada, o contador, a tabela do CS). Com ele, a análise dá, para o
relatório: o quadro real em ciclos e o teto de cada conjunto de esperas, a zona de transição (a taxa a partir da qual
aparece a primeira amostra atrasada, e com que frequência), a qualidade em cada taxa até o limite, a estabilidade de
10 min, a validação do rebase e a margem da taxa padrão. Depois, os comandos do resto do roteiro passam para
312,5 kS/s.

### Passo a passo da próxima ida: firmware novo e taxa máxima

> **Executado em 21/10/2026** (a varredura T7e: os resultados estão no [T7e](#t7e-onde-está-o-limite-de-taxa)).
> Fica como referência: as etapas de bancada (interferência, osciloscópio, o pacote) valem para qualquer ida.

O dia tem um objetivo: validar o firmware de out/2026 e **decidir a taxa de trabalho**, antes de calibrar a sonda
(T10) e de refazer o que depende da banda. Cada etapa diz o que conferir e quando parar. O resultado é o
**[pacote da etapa 9](#9-antes-de-sair-o-pacote-para-a-análise)**: com ele completo, a análise confirma a correção
do firmware, torna as esperas de trabalho o padrão dele, recalibra os comandos do resto do roteiro para a taxa nova e
escreve o T7 e o T7e do relatório, **sem outra ida ao laboratório para isso**. São ~3 h.

* **Dois terminais no computador:** um com a BeagleBone (aberto na etapa 0, com tudo gravado em
  `$DIA/terminal_bbb.txt`), onde rodam os blocos `bash`; outro na raiz do repositório, onde rodam os blocos `fish`.
* **Sinal do dia todo:** senoide de **10,000 kHz, 20 Vpp, High-Z** no nó de entrada do divisor (canal 1), com o
  **contador de frequência** do osciloscópio no mesmo sinal. Anote a leitura no começo e no fim (ex.: 10 000,02 Hz):
  ela entra no `--referencia-freq`. Ligue tudo 30 minutos antes da etapa 4.
* **Faixa do dia toda: ±2,56 V** (`--faixa-adc 1:5.12`, já nos comandos). O tom (0,43 V de pico no pino) cabe nela, o
  ruído é 2,8 vezes menor que em ±10,24 V (uma piora com esperas menores aparece antes) e o T7a, o T7b e o T6a de
  19/10 foram nela: a comparação é direta. (O `teste.bin` de 21/10 foi em ±10,24 V.)
* **Anote tudo em `$DIA/anotacoes.md`** (o modelo vem na etapa 0) e salve as fotos em `$DIA/fotos/`.

**0. Preparação (15 min).** No computador:

```fish
set DIA $DADOS/lab/(date +%F); mkdir -p $DIA/fotos              # a pasta do dia
cp docs/lab-notes-template.md $DIA/anotacoes.md                 # o caderno da sessão: preencha durante
scripts/BeagleBone_Setup.sh                                     # o painel: a placa responde? relógio, firmware, PRU, disco
scripts/BeagleBone_Setup.sh enviar --simular                    # confira a versão (v0.6-...) e a lista de arquivos
scripts/BeagleBone_Setup.sh preparar                            # relógio, plano B, firmware novo, compilação e PRU
git tag bancada-(date +%F)                                      # marca o commit que foi para a bancada (git push --tags)
script -a $DIA/terminal_bbb.txt -c "scripts/BeagleBone_Setup.sh ssh"   # o terminal da placa, gravado inteiro
```

O `setup.sh` termina com `PRU0 rodando o firmware novo.`, e o painel do fim mostra a versão nova e a PRU0 rodando. A
última linha abre o terminal da BeagleBone, na pasta do firmware e com o sudo sem senha; tudo o que aparece nele
(`Integridade`, `Taxa real`, avisos) fica em `$DIA/terminal_bbb.txt`. Se ele fechar, rode a mesma linha de novo (o
`-a` acrescenta). Se o firmware não ficar em `~/firmware` na placa, acrescente `--pasta caminho/firmware` (ou grave-a
uma vez com o `configurar`). **Se o `make` falhar**, veja a [etapa 8](#8-quando-parar-e-ir-para-casa).

**1. A bancada sem interferência da rede (10 min).** O `teste.bin` de 21/10 tinha faixas laterais a ±120 e ±240 Hz do
tom, a −51 dBc (modulação pela rede elétrica, que 19/10 não tinha). Com ela, a varredura da etapa 4 compararia a
interferência, não as esperas. Na BeagleBone, com o tom:

```bash
sudo ./ler_adc 100000 1 --blocos 1 --faixa-adc 1:5.12 -o T7_bancada.bin -t "T7 bancada"
```

```fish
scripts/BeagleBone_Setup.sh trazer 'T7_bancada.bin' $DIA
uv run scripts/medir_captura.py $DIA/T7_bancada.bin --freq 10000 --sem-correcao-sonda --inicio 100
```

**Limpo:** `SFDR` de ~70 dBc ou mais, com o maior espúrio no H3 (29 999 Hz), como em 19/10 (73 dBc). **Com
interferência:** o maior espúrio fica a 120 Hz do tom (10 120 ou 9 880 Hz). Tente, uma coisa de cada vez, repetindo a
captura depois de cada uma: o notebook na bateria (sem o carregador), a BeagleBone por outra fonte ou outra porta USB,
os terras do gerador e do osciloscópio num ponto só, cabos mais curtos. Anote o que resolveu (ou não). Se não sumir em
20 minutos, siga e anote: a varredura compara os conjuntos entre si, na mesma bancada, e a análise desconta a
interferência.

**2. A correção do salto, em hardware (10 min; T0 passo 2 e [T7a](#t7-integridade-e-limite-de-taxa)).** Na
BeagleBone, com o tom:

```bash
./ler_adc --help | grep -E -- "--atraso-cs|--faixa-adc"   # as duas opções existem
sudo ./ler_adc 100000 1 --blocos 3 --faixa-adc 1:5.12 -o T7a_fs_100000.bin -t "T7a 100000"
sudo ./ler_adc 50000 1 --blocos 3 --faixa-adc 1:5.12 -o T7a_fs_50000.bin -t "T7a 50000"
```

No terminal de cada captura: a versão do firmware na primeira linha, a `Taxa medida` **sem** "DIFERENTE da pedida"
e `Integridade  tudo certo: 0 amostras atrasadas, 0 buffers sobrescritos, 0 quadros com ruído no SDO`.
No computador:

```fish
scripts/BeagleBone_Setup.sh trazer 'T7a*.bin' $DIA
uv run scripts/adc_tool.py info $DIA/T7a_fs_100000.bin     # Versão de cabeçalho: 5; Firmware; sem "CRC-32 NÃO confere"
uv run scripts/medir_captura.py $DIA/T7a_fs_*.bin --freq 10000 --sem-correcao-sonda --inicio 100 --csv $DIA/resultados.csv
```

**Passou:** `continuidade : OK` e `trocas de buffer : OK`, com o salto nas trocas nos milésimos de amostra, como fora
delas (em 19/10: `DESTOAM`, 6,96 µs). **Se aparecer `DESTOAM`**, veja a [etapa 8](#8-quando-parar-e-ir-para-casa).

**3. O "antes" no osciloscópio (10 min; [T7e](#t7e-onde-está-o-limite-de-taxa), método 2).** Ponta do osciloscópio
no **CS** e no **SCLK** enquanto roda:

```bash
sudo ./ler_adc 100000 1 --duracao 2m --faixa-adc 1:5.12 -o T7e_osc_padrao.bin -t "T7e osc padrao"
```

Esperado: período de 10,00 µs e CS baixo de 5,83 µs. Meça o período, o CS baixo e o CS alto, anote na tabela do
`anotacoes.md` e **fotografe a tela** (`$DIA/fotos/cs_padrao_100k.png`, com a base de tempo visível).

**4. A varredura das esperas e da taxa (~40 min; T7e, métodos 1 e 4, sem decisões no meio).** Um comando captura
tudo o que a escolha precisa e grava cada saída do `ler_adc`:

```bash
./coletar.sh bancada --simular     # o plano: ~100 capturas, ~40 min e ~650 MB (confira o disco)
./coletar.sh bancada               # a varredura
```

Ele faz, com o tom e na faixa de ±2,56 V, 3 blocos por captura:

* **A:** as esperas a 100 kS/s, do padrão `200,100,100` ao piso do datasheet `3,1,3` em 14 passos, e o S e o H
  sozinhos (a 100 kS/s o A não conta: o CS fica alto até a próxima amostra);
* **B:** a taxa de 125 a 500 kS/s para sete conjuntos de esperas (o padrão entre eles: é o "antes" do relatório), e o
  A sozinho a 250 kS/s;
* **D** (ele para e pede): o canal 0 em curto e o tom no canal 1, com 2 canais, para a diafonia;
* **C** (ele para e pede): o gerador fora e a entrada do canal 1 em curto, o ruído de cada conjunto (1 bloco).

A cada captura ele mostra os contadores e a taxa medida pelo ARM: um `!` com amostras atrasadas nas taxas altas é
esperado (é onde a PRU para). Tudo vai para `T7e_<data>_<hora>/`, com o `log.txt` (a saída inteira do `ler_adc`) e o
`resumo.csv`. `Ctrl+C` para no meio e guarda o que já foi feito; `--partes AB` roda só algumas partes. **Se a conexão
cair**, as capturas seguem até a próxima pausa e a varredura para ali (cada captura já está salva, com a linha dela no
`resumo.csv`): reconecte e rode `./coletar.sh bancada --continuar`, que retoma a última pasta, pula o que foi feito e
volta à pausa em que parou. No computador:

```fish
scripts/BeagleBone_Setup.sh trazer 'T7e_*' $DIA
```

**5. A escolha: me mande a pasta (~15 min).** Diga "analise `$DIA/T7e_...`". A análise mede cada captura
(amplitude, frequência, SINAD, ruído, DC, continuidade, diafonia), aplica os critérios do T7e e devolve as esperas de
trabalho (o dobro do menor conjunto que passou, nunca menos que `6,2,6`), o teto medido e a taxa de trabalho (a maior
com ≥ 10 % de folga, 250 kS/s se o hardware aguentar). Se você não puder esperar no laboratório, as etapas 6 e 7
ficam para a próxima ida.

**6. Na configuração escolhida (15 min).** O T7c, 10 min seguidos na configuração final (~300 MB a 250 kS/s). E, só se
a configuração escolhida não estiver entre as das partes D e C da varredura, o 2 canais e o curto nela. Na
BeagleBone:

```bash
CS=20,10,10; R=250000     # as esperas e a taxa de trabalho da etapa 5
# o tom de volta no canal 1
sudo ./ler_adc $R 1 --duracao 10m --atraso-cs $CS --faixa-adc 1:5.12 -o T7c_trabalho.bin -t "T7c 10 min $R cs $CS"
# só se a análise pedir: 2 canais (canal 0 em curto) e a entrada do canal 1 em curto
sudo ./ler_adc $R 0,1 --blocos 3 --atraso-cs $CS --faixa-adc 0:5.12,1:5.12 -o T6a_trabalho.bin -t "T6a 2 canais $R cs $CS"
sudo ./ler_adc $R 1 --blocos 3 --atraso-cs $CS --faixa-adc 1:5.12 -o T1_trabalho.bin -t "T1 curto $R cs $CS"
```

O T7c termina com `Integridade  tudo certo` e com a `Taxa medida` igual à pedida. Anote a leitura
do contador no começo e no fim dele.

**7. Confirmar no osciloscópio (durante os 10 min do T7c; T7e, passo 5).** Com as esperas e a taxa de trabalho: o
período do CS é 1/taxa, e o CS baixo dura (566 + 2 × (S + H)) × 5 ns (3,13 µs com `20,10,10`). Meça os três tempos,
anote e **fotografe a tela** (`$DIA/fotos/cs_trabalho.png`): é o "depois" da foto da etapa 3.

#### 8. Quando parar e ir para casa

| O que apareceu | O que quer dizer | O que fazer |
|---|---|---|
| O `make` falha (pelo `preparar` e também à mão, no terminal da placa) | Firmware ou compilador | Volte ao firmware de 19/10 ([plano B](#antes-de-sair-e-ao-chegar-levar-o-firmware-novo-à-beaglebone)); traga a mensagem e o `dmesg \| tail -n 20`. A taxa fica para outra ida; o dia segue com o T10 a 100 kS/s |
| `DESTOAM` na etapa 2, ou amostras atrasadas ou "DIFERENTE da pedida" a 100 kS/s com as esperas padrão | A correção do firmware não funciona no hardware | **Pare e vá para casa** com as capturas e o `terminal_bbb.txt`: o firmware precisa de correção antes de qualquer outro teste |
| Quadros com ruído no SDO, ou SINAD pior, com esperas menores | Limite do hardware (isolador ADuM3150, fiação), não do firmware | Siga: é o que a varredura (etapa 4) mede, e a escolha (etapa 5) usa o dobro do menor conjunto bom |
| Amostras atrasadas numa taxa que cabe pela tabela do T7e | O quadro real é mais longo que o do simulador | Siga com a maior taxa que passar; meça o período e o CS baixo no osciloscópio e anote |
| Buffers sobrescritos | O ARM ou o cartão não acompanham | Rode o método 3 do T7e (gravar em `/dev/shm`) e siga numa taxa menor |
| Nenhuma espera menor que o padrão passa | As esperas não sobem a taxa nesta placa | Taxa de trabalho de 125 kS/s com as esperas padrão (a maior exata com folga); faça a etapa 6 com ela |

Em todos os outros casos, o firmware de hoje serve: as esperas de trabalho viram o padrão dele depois, em casa, e até
lá basta passar `--atraso-cs` em toda captura, inclusive no `coletar.sh sonda`.

#### 9. Antes de sair: o pacote para a análise

Saia do terminal da placa com `exit` (fecha o `terminal_bbb.txt`) e, no computador:

```fish
scripts/BeagleBone_Setup.sh trazer 'T*' $DIA                   # todas as capturas e os .txt dos laços (tee)
uv run scripts/adc_tool.py info $DIA/*.bin 2>&1 | grep -iE "===|CRC|aviso|erro"   # nada corrompido?
ls $DIA $DIA/fotos
```

No `info`, cada captura boa é só a linha `===` (as da varredura estão em `$DIA/T7e_*/`, e o `resumo.csv` já tem os
contadores delas). Um "CRC-32 NÃO confere", ou amostras atrasadas fora da varredura, pede para refazer a captura antes
de sair.

Confira, item a item:

- [ ] **Capturas:** `T7_bancada`; `T7a_fs_50000` e `T7a_fs_100000`; `T7e_osc_padrao`; a pasta `T7e_<data>_<hora>/`
  da varredura inteira (com o `log.txt` e o `resumo.csv`); `T7c_trabalho`; e `T6a_trabalho` e `T1_trabalho`, se a
  análise pediu.
- [ ] **Saídas do terminal:** `terminal_bbb.txt`.
- [ ] **Fotos:** CS e SCLK com as esperas padrão a 100 kS/s; com as esperas e a taxa de trabalho; a bancada montada
  (como a placa, o gerador e o osciloscópio estão ligados e alimentados).
- [ ] **`anotacoes.md` preenchido:** a bancada (alimentação da placa, notebook na bateria ou no carregador, gerador e
  ponta), o que limpou a interferência, o contador (começo, fim e o do T7c), a tabela do CS, as esperas de trabalho,
  o teto e a taxa de trabalho, e todo problema com a hora em que aconteceu.
- [ ] **Na BeagleBone, nada apagado** até a análise confirmar que o pacote está completo.

Com ele, a análise faz, sem outra ida: a validação da correção em hardware (T7a, T7c) para o relatório; as esperas de
trabalho como padrão do firmware (`ATRASO_CS_*_PADRAO`, com os testes); os comandos do T1, T3, T4, T5, T6, T8, T9,
T10 e T11 recalibrados para a taxa de trabalho (taxas exatas, `--freq-max` a 0,9 × Nyquist, número de pontos, 2
canais); as figuras e tabelas do T7e (taxa real × pedida, qualidade × esperas, a anatomia do quadro, o teto); e o
aviso, se for o caso, de que o firmware precisa de outra correção antes da próxima ida.

### O que refazer com o firmware de out/2026

**O que muda e o que não muda.** Com os atrasos de CS padrão (sem `--atraso-cs`), a transação SPI do firmware novo é
idêntica à antiga: os mesmos 1 166 ciclos e os mesmos instantes de CS e SCLK, conferidos no simulador. Mudam só:

* a grade de tempo nas trocas de buffer (o salto de 6,97 µs a cada bloco sumiu);
* as ~10 primeiras amostras de cada captura (antes saíam adiantadas);
* as capturas abaixo de 48,8 kS/s, em que um bloco dura mais de 21,5 s (o contador travava no meio dele);
* o cabeçalho v4, com a integridade de cada captura.

O ADC, o divisor, o filtro analógico interno do ADS8688, o ruído e a escala **não** dependem do firmware nem da taxa
de amostragem. Uma medida feita dentro de um bloco, a 100 kS/s, vale com o firmware novo.

**O que depende da taxa:** a banda que se mede. Um perfil (T3, T10) vale até 0,9 × Nyquist da taxa em que foi
medido, com 1 canal. Acima disso, a correção mantém o ganho do último ponto, o que dá um valor errado (o
`adc_tool.py` avisa). Também dependem da taxa o *aliasing* (T8) e os sinais de teste (T9, T11).

| Teste | Se a taxa ficar em 100 kS/s | Se a taxa subir (esperas do CS reduzidas no T7e) |
|---|---|---|
| T0 | Só o passo 2 (sanidade do firmware novo) e o −10 V pendente | Idem: a escala não depende da taxa |
| T1 | Não precisa | **Refazer** na taxa e nas esperas novas: é o que mostra se o quadro mais curto trouxe ruído (T7e, método 4) |
| T2 | Não precisa | Não precisa (DC) |
| T3 | Não precisa; só faltam as repetições (`--repeticoes 3`) | **Refazer inteiro** até 0,9 × Nyquist, com `--repeticoes 3`. Os pontos até 45 kHz continuariam valendo (o filtro é analógico), mas uma curva só, medida de uma vez, é melhor para o relatório |
| T4 | Não precisa; falta a leitura do contador | **Refazer** nas taxas novas, com o contador (30 min) |
| T5 | Fazer (nunca foi feito) | Fazer na taxa final |
| T6 | Não precisa; falta o ponto de 20 kHz | **Refazer** com as esperas novas (a diafonia de memória pode mudar com quadros mais curtos) |
| T7a a T7c | **Refazer**: é a validação da correção | Refazer na taxa final |
| T7e | **Fazer**: decide a taxa | — |
| T8, T9, T11 | Fazer | Fazer na taxa final |
| T10 (sonda de corrente) | Fazer | Fazer **só depois do T7e**, na taxa final |

**Quando vale subir a taxa.** Use só taxas que dividem 200 MHz exatamente: 125, 160, 200, 250 e 400 kS/s (fato 6).
Com 1 canal, o perfil cobre até 45 kHz a 100 kS/s, 56 kHz a 125, 72 kHz a 160, 90 kHz a 200 e 112 kHz a 250 kS/s
(150 kHz pedem ~333 kS/s).

* **≥ 200 kS/s com integridade** (0 amostras atrasadas, 0 quadros com ruído no SDO, ruído e SINAD iguais aos do
  padrão): a banda medida dobra. Vale refazer tudo o que vai para o relatório, na coluna da direita.
* **125 a 160 kS/s:** ganho de 25 a 60 % na banda. Decida com o orientador; fique numa taxa exata.
* **Abaixo disso:** fique em 100 kS/s; os dados de 19/10 (T0 a T4, T6) continuam valendo.

Lembre que, em produção, tensão e corrente juntas dividem a taxa por 2 (os canais são multiplexados). Um perfil
medido com 1 canal na taxa máxima vale para qualquer taxa menor por canal: calibre uma vez, na taxa mais alta que
passar no T7e.

### Antes de sair e ao chegar: levar o firmware novo à BeagleBone

O firmware de out/2026 só foi conferido no simulador. Guarde o de 19/10, que funcionou, **antes** de copiar o novo:
se o `make` falhar ou o firmware novo se comportar mal, você volta a ele em 2 minutos e o dia não se perde. Vai
**só a pasta `firmware/`** (o repositório e o `.git` não fazem falta lá). No computador, com tudo commitado:

```fish
scripts/BeagleBone_Setup.sh configurar         # uma vez: IP, usuário, senha e a pasta do firmware lá
scripts/BeagleBone_Setup.sh enviar --simular   # confira a versão e a lista de arquivos
scripts/BeagleBone_Setup.sh preparar           # relógio + plano B guardado + firmware novo + setup.sh
git tag bancada-(date +%F)                     # marca o commit que foi para a bancada (depois: git push --tags)
```

Sem o `configurar`, valem os padrões da imagem Debian (`debian@192.168.6.2`, senha `temppwd`, pasta `~/firmware`);
`--ip`, `--pasta` e as variáveis `BBB_*` mudam um valor só naquele comando ([guia de uso](user-guide.md#preparar-a-beaglebone)).
O `enviar` guarda o firmware que estava lá, **só o código e os binários** (não as capturas: o antigo `cp -a` da pasta
inteira as duplicava), em `~/firmware-anteriores/<data>_<versão>/`. Para o firmware de 19/10, que não tinha
`VERSAO`, o nome termina em `sem-versao`. Ele também escreve em `firmware/VERSAO` o `git describe`, que o `ler_adc`
novo grava no cabeçalho (v5) e imprime na primeira linha (`firmware v0.6-...`); o `adc_tool.py info` a mostra de cada
captura. Ele recusa enviar com mudanças não commitadas em `firmware/` (a versão apontaria para um código que não
existe); `--forcar` envia assim mesmo, com `-dirty` na versão.

Depois do `preparar` (que já roda o `setup.sh` lá), o T0, passo 2.
**Plano B**, se o `make` falhar ou o T0 mostrar algo estranho: guarde a mensagem de erro e a saída do `dmesg`, rode
`cd ~/firmware-anteriores/<data>_sem-versao && ./setup.sh` (no terminal do `ssh`) e siga o dia com o firmware antigo (as capturas
continuam na pasta de sempre; só os comandos rodam da pasta do plano B). O T7 não valida nada com ele (o salto continua), mas o T10 e as
pendências curtas sim; as ferramentas leem o cabeçalho v3 normalmente.

Leve também: o tom de 10,000 kHz e o **contador de frequência** do osciloscópio (anote a leitura: faltou em 19/10);
pelo menos 500 MB livres na BeagleBone (`df -h`); e, no computador, as variáveis `DADOS` e `DIA` (Convenções).

**Próxima ida ao laboratório:** siga o [passo a passo](#passo-a-passo-da-próxima-ida-firmware-novo-e-taxa-máxima).
Os resultados de 19/10 continuam no relatório como caracterização do ADC (T0, T2) e como o "antes" da correção do
firmware (T7c).

---

## Antes de ir: o que o datasheet e o código já dizem

Oito fatos mudam o planejamento. Todos devem ser **confirmados** nos testes indicados.

**1. O teto de trabalho é 100 kS/s no total, e a Nyquist de cada canal é a taxa ÷ nº de canais ÷ 2.** O ADS8688 aceita 500 kS/s, mas o firmware hoje chega a ~140 kS/s. O gargalo foi localizado no próprio quadro SPI da PRU (~7 µs por amostra): ~4 µs são as três esperas do CS, calibradas empiricamente em 2/1/1 µs contra 30/10/30 ns do datasheet, e ~3 µs são os 32 clocks do SPI feitos em software. Quanto as esperas podem cair se mede no [T7e](#t7e-onde-está-o-limite-de-taxa). Trabalha-se em **100 kS/s**, que também é uma taxa exata da PRU (2000 ticks). Com **1 canal**, Nyquist = **50 kHz**; com **2 canais**, 50 kS/s cada, Nyquist = **25 kHz**. Consequências:

* o perfil e as medições valem até **~45 kHz** (90% de Nyquist), e a calibração usa `--freq-max 45k`;
* a banda de supraharmônicos (2 a 150 kHz) fica **só em parte coberta**. Cobrir até 150 kHz exigiria pelo menos 300 kS/s: **fica como sugestão de melhoria**; só reduzir as esperas do CS levaria o teto a ~330 kS/s no papel (T7e, método 4);
* componentes entre 50 e 150 kHz **dobram** para dentro de 0 a 50 kHz e não dá para separá-las depois ([T8](#t8-aliasing));
* acima de 100 kS/s use taxas só nos testes que pedem (T1, T4, T7), para mostrar no relatório o limite real e o que acontece além dele.

**2. O ADS8688 tem um filtro passa-baixa de 2ª ordem em cada canal, com corte de ~15 kHz.** Está no datasheet do repositório ([`datasheets/ads8688.pdf`](datasheets/ads8688.pdf), seção 8.3.5 e Figura 55; banda de pequenos sinais de **−3 dB em 15 kHz** e de −0,1 dB em 2,5 kHz). Não dá para desligar. Estimativa grosseira, entre um filtro de dois polos reais e um Butterworth de 2ª ordem:

| Frequência | 10 kHz | 15 kHz | 30 kHz | 45 kHz | 60 kHz | 90 kHz | 130 kHz |
|---|---|---|---|---|---|---|---|
| Atenuação estimada | −1 a −2 dB | −3 dB | −8 a −12 dB | −14 a −19 dB | −18 a −24 dB | −24 a −31 dB | −30 a −38 dB |

Os números reais saem do **T3** (tensão) e do **T10** (corrente). Daí vêm três decisões: (a) o perfil precisa cobrir o **conjunto** (divisor ou sonda, frontend e ADC) até a maior frequência de interesse; (b) a correção amplifica o ruído na mesma proporção (cerca de +14 a +19 dB perto de 45 kHz), o que limita a menor amplitude detectável ali; (c) o anti-aliasing é fraco: componentes de 60 a 130 kHz só caem de 18 a 38 dB e **dobram para dentro da banda** (T8).

**3. A faixa de entrada do ADC é escolhida pelo firmware (`--faixa-adc`), e diminuí-la melhora a resolução.** O `ler_adc --faixa-adc canal:volts` faz a PRU gravar o código de faixa de cada canal habilitado nos registradores `RANGE_SELn` do ADS8688 (05h a 0Ch; seção 8.3.4 do datasheet) **a cada captura** (o ADC guarda o valor entre capturas), e o cabeçalho (versão 3) registra o que foi aplicado. O `adc_tool.py`, o `medir_captura.py` e o `gerar_perfil_sonda.py` convertem código em volts com a faixa **do cabeçalho**, canal a canal; só digite `--faixa` para sobrepor (e eles avisam se divergir). Faixas bipolares aceitas, com a referência interna de 4,096 V (as unipolares do ADS8688 **não** são suportadas):

| `--faixa-adc` (fundo de escala total) | Faixa | 1 LSB | Ruído no pino (SNR típico do datasheet, tom em −0,5 dBFS) |
|---|---|---|---|
| `20.48` (padrão) | ±10,24 V (±2,5 × VREF) | 312,5 µV | ~172 µV RMS (92 dB) |
| `10.24` | ±5,12 V (±1,25 × VREF) | 156,3 µV | ~96 µV RMS (91 dB) |
| `5.12` | ±2,56 V (±0,625 × VREF) | 78,1 µV | ~61 µV RMS (89 dB) |

Pelo datasheet, a cada passo o LSB cai exatamente pela metade, mas o ruído em volts cai menos (~1,8× e ~2,8× contra a faixa padrão): em LSB, o ruído **sobe** (0,55 para ~0,8 LSB RMS). Ou seja, sim: faixa menor melhora a medida de sinais pequenos, até onde o sinal cabe. **Quem decide a faixa é o pico do sinal no pino**, com margem:

* **Canal 1 (tensão): fica em ±10,24 V.** 127 V RMS dão 9,28 V de pico no pino (91% da faixa) e +10% de tensão de rede (140 V RMS) já chega ao limite (±10,2 V). Não há como reduzir: ±5,12 V não comporta nem 127 V RMS.
* **Canal 0 (corrente): ±2,56 V** (`--faixa-adc 0:5.12`). O sinal esperado é de dezenas de µV a poucos mV (fato 5): sobra mais de 99% da faixa, e ±2,56 V é a menor do ADC.

**Hipóteses do [T0](#t0-preparação-e-sanidade), passo 6, e do T1, conferidas em 19/10/2026:**

* (a) A referência é a interna de 4,096 V e o código sai em binário deslocado: **confirmada**.
* (b) A escrita em `RANGE_SELn` pega em cada canal: **confirmada**, com a mesma tensão no pino nas três faixas (±0,08 %).
* (b') A conversão vale desde a primeira amostra: **não**. Depois de **trocar a faixa** de um canal em relação à captura anterior, as ~6 primeiras amostras desse canal (60 µs a 100 kS/s) são um transitório de acomodação, de até ~1 V no pino. Sem troca de faixa, não há transitório. Nas análises, pule o começo (`--inicio 100`).
* (c) O ruído por faixa segue o datasheet: **confirmada** (T1).

Capturas **antigas** (cabeçalho v1/v2, sem registro da faixa): o ADC estava na faixa de reset de ±10,24 V, e desde out/2026 as ferramentas as leem assim (`--faixa 20.48`). Até então elas assumiam 10.24, o que dava **a metade do valor real**: números antigos tirados dessas capturas precisam ser refeitos.

**4. Cadeia de tensão: o divisor de 5 resistores.** Os resistores medidos (R1 a R5, em série; o ADC mede R5):

| Item | Valor |
|---|---|
| R1, R2, R3, R4, R5 | 8,212 kΩ, 8,190 kΩ, 8,208 kΩ, 8,230 kΩ, **1,7890 kΩ** |
| Soma | 34,629 kΩ |
| Razão nominal R5 ÷ soma | **0,051662** (÷ 19,357; −25,7 dB) |
| Com a carga de 1 MΩ do ADC (0,85 a 1,15 MΩ) | 0,05157 (÷ 19,39), **−0,17%** (−0,15 a −0,20%) |
| Impedância vista pelo ADC | 1,70 kΩ (o datasheet pede menos de 30 kΩ para a proteção de ±20 V valer) |
| Gerador SDG1032X, 20 Vpp em High-Z (10 V de pico) | 0,517 V de pico no pino: **5% da faixa de ±10,24 V** (−26 dBFS) |
| Fundo de escala de ±10,24 V no pino | ±198 V de pico na entrada (**140 V RMS**) |
| Rede 127 V RMS (180 V de pico) | 9,28 V no pino: 91% da faixa. **Cabe** (com +10% de rede, ~10,2 V: no limite) |
| Rede 220 V RMS (311 V de pico) | 16,1 V no pino: 157% da faixa. **Satura** (o máximo absoluto de ±20 V não é ultrapassado) |
| 1 LSB, na entrada do divisor | 6,05 mV |
| Ruído do ADC (0,55 a 0,7 LSB RMS), na entrada | 3,3 a 4,2 mV RMS em banda larga |

**Não reduza a faixa do canal de tensão:** com `--faixa-adc 1:10.24` (±5,12 V) todas as linhas de "faixa" caem pela metade, o fundo de escala passa a ±99 V de pico (70 V RMS) e **nem 127 V RMS cabe**. O `--ganho` nominal do canal de tensão é **19,357** (o perfil sai relativo a ele; a carga de 1 MΩ aparece como ganho de baixa frequência ~0,998).

**5. Cadeia de corrente: 50,9 mV por ampère, e é a faixa do ADC que limita a corrente.** [Corrigido em 11/11/2026] A sensibilidade medida do canal de corrente é de **50,9 mV/A**, e não os 60 µV/A que este roteiro supunha: o SCT013 100A:50mA é um transformador de corrente de 2000:1, e a carga (burden) dele na placa é de ~100 Ω (100 Ω × 0,5 mA/A = 50 mV/A), não de 0,12 Ω. Confira o resistor na placa e registre a medida no T10-0. Então:

| Item | Valor |
|---|---|
| Sensibilidade medida | **50,9 mV por ampère** de corrente primária (por espira) |
| `--ganho` nominal | **19,65** A/V (1 ÷ 50,9 mV/A) |
| Maior corrente em cada faixa (o pico no pino) | ±2,56 V: **50 A de pico** (35,6 A RMS de senoide); ±5,12 V: 101 A de pico (71 A RMS); ±10,24 V: 201 A de pico (142 A RMS: os 100 A RMS do SCT013 só cabem nesta) |
| Resistores em série (1,79 kΩ + 1,7929 kΩ) sobre 1 MΩ do ADC | −0,36% (aparece no perfil) |
| 1 LSB | ±10,24 V: 312,5 µV = 6,1 mA com 1 espira; ±5,12 V: 3,1 mA; **±2,56 V (`--faixa-adc 0:5.12`): 78,1 µV = 1,5 mA** |
| Ruído do ADC (datasheet) | ±10,24 V: 170 a 220 µV RMS = 3,3 a 4,3 mA RMS em banda larga; **±2,56 V: ~61 µV RMS = 1,2 mA RMS** |
| Corrente máxima do gerador (20 Vpp High-Z, 50 Ω de saída) | 200 mA de pico sem carga; **~116 mA RMS** com o resistor de 10,92 Ω |
| 116 mA RMS com 20 espiras | 2,3 A·espira = 118 mV RMS no pino (0,33 Vpp): ~1500 LSB RMS em ±2,56 V, 6,5 % da faixa |
| Rede 127 V sobre os dois resistores de 22,12 Ω em série (44,24 Ω) | 2,87 A RMS, 146 mV RMS no pino com 1 espira: serve para o ponto de **60 Hz** |

Ou seja: sinal não falta (a calibração com o gerador e 20 espiras usa 6,5 % da menor faixa), e o que a faixa decide é a **maior corrente**. ±2,56 V satura acima de 50 A de pico: escolha a faixa de produção pela corrente de pico da carga, com folga para os picos de partida, e calibre o perfil nela (`./coletar.sh calibrar --grandeza corrente --faixas ...`; o PGA do ADC muda com a faixa). Uma fonte de corrente de ±2 A com 20 espiras são 40 A·espira, 2,0 V de pico no pino: cabe em ±2,56 V com pouca folga (use 10 espiras, ou ±5,12 V). O `coletar.sh calibrar` confere o nível de cada captura: passe `--esperado-vpp` (com o gerador de 50 Ω em 20 Vpp direto no laço, 20 Vpp ÷ (50 Ω + R) × N × 50,9 mV/A: 0,34 V com 10 Ω e 20 espiras). **O capacitor** do filtro, que será removido, tem R = 1,79 kΩ + 1,7929 kΩ = 3,583 kΩ: fc = 1 ÷ (2π · 3,583 kΩ · C) é 705 Hz para 63 nF, 7 Hz para 6,3 µF e 0,7 Hz para 63 µF. **Anote o valor medido e fotografe a placa antes de tirá-lo.**

**6. A taxa de amostragem real pode diferir da pedida.** O `ler_adc` calcula `ticks = 200 MHz ÷ taxa` com divisão **inteira**. Taxas que dividem 200 MHz exatamente saem exatas; as outras não:

| Taxa pedida | Ticks | Taxa gerada | Diferença |
|---|---|---|---|
| 50 000 | 4000 | 50 000 | 0 |
| **100 000** | 2000 | 100 000 | 0 |
| 102 400 | 1953 | 102 406,55 | **+64 ppm** |
| 110 000 | 1818 | 110 011,0 | +100 ppm |
| 125 000 | 1600 | 125 000 | 0 |
| 130 000 | 1538 | 130 039,0 | +300 ppm |
| 150 000 | 1333 | 150 037,5 | +250 ppm |
| 200 000 | 1000 | 200 000 | 0 |
| 500 000 | 400 | 500 000 | 0 |

Isso desloca todas as frequências medidas pela mesma razão (um tom de 10 kHz aparece em 9 999,36 Hz a 102,4 kS/s). Além disso, o relógio de 200 MHz da PRU vem do cristal da BeagleBone, que tem erro de dezenas de ppm. O arredondamento foi **confirmado no [T4](#t4-frequência-de-amostragem-real)** em 19/10/2026 (−64,0 ppm a 102,4 kS/s e −100,0 ppm a 110 kS/s, como na tabela); falta separar o erro do cristal do erro do gerador. **Recomendação: use 100 kS/s** (ou 50 kS/s) nos testes de exatidão.

**7. Os instrumentos têm incerteza própria (cite no relatório).** O osciloscópio **MSO46** converte com 8 bits a 6,25 GS/s, 12 bits a 3,125 GS/s e até 16 bits em modo Hi-Res a 125 MS/s, com exatidão de ganho DC de **±1%** (±1,5% em ganho variável; o datasheet da série 4 ainda deixa 0,1%/°C acima de 30 °C). Para sinais de até 100 kHz use taxa de amostragem baixa (≤ 125 MS/s), Hi-Res ou média, e limite de banda. A ponta de corrente **TCP0030A** tem exatidão garantida de ±3% (típica ±1%) de DC a 60 Hz e ±1,5% de 60 Hz a 5 kHz na faixa de 5 A; **acima de 5 kHz não há exatidão especificada** (banda nominal de 120 MHz), então ela é a melhor referência disponível, não uma verdade absoluta. O multímetro **Fluke 289** é a melhor referência de tensão AC em 60 Hz a 1 kHz (confira a tabela de exatidão do manual: piora acima disso); o CEM DT-989 não tem banda conhecida (não use para AC acima de 60 Hz). Orçamento de incerteza do relatório: algo entre 1 e 3% para a referência.

**8. Um gerador de funções comum não serve para medir THD de um ADC de 16 bits.** O ADS8688 tem THD de −102 dB (típico, 1 kHz); geradores comuns têm −50 a −70 dBc, e o osciloscópio não enxerga abaixo de uns −60 dBc. O T5 explica o que fazer (filtro passa-faixa no gerador, ou fonte de baixa distorção).

> **Fora do roteiro:** o `datasheets/lv25-p.pdf` do repositório **não se aplica a esta placa**: o canal de tensão é um divisor resistivo, e não o transdutor LV 25-P.

---

## Equipamentos, segurança e boas práticas

### O que levar

Equipamentos do seu levantamento (`bench-notes.md`), com o que importa de cada um para o roteiro:

| Item | Para quê |
|---|---|
| **Gerador Siglent SDG1032X** (30 MHz, 150 MSa/s, 14 bits, 2 canais; **20 Vpp em High-Z e 10 Vpp em 50 Ω**; offset de ±10 V em High-Z; os 2 canais podem ser combinados) | Todos os tons. Ajuste a carga para **High-Z** com o divisor de tensão |
| **Osciloscópio Tektronix MSO46** (500 MHz, 6,25 GS/s, 6 canais) | Referência de tensão e de corrente, frequência (contador), FFT, formas de onda (`.m`/`.mat`) e o período do CS da PRU (T7e) |
| **Ponta de tensão TPP0500B** (500 MHz, 10 MΩ ∥ 3,9 pF, 300 V CAT II) | Tensão no nó de entrada do divisor |
| **Ponta de corrente TCP0030A** (5 A ou 30 A, DC a 120 MHz) | **Referência de corrente** do T10 (faixa de 5 A) |
| **Multímetros Fluke 289 e CEM DT-989** (true RMS) | DC (T2) e AC de 60 Hz a 1 kHz (Fluke); o CEM só para DC e 60 Hz |
| **SCT013 100A:50mA** (YHDC) | Sonda de corrente sob teste |
| **2 resistores de 22,12 Ω, 400 W, 93 V**, com derivação central (10,92 Ω) | Carga de corrente do T10 e da rede (T10 ponto de 60 Hz, T11c). **Corrente máxima de 4,2 A cada** (93 V ÷ 22,12 Ω) |
| Terminadores BNC de 50 Ω, curto BNC, conectores T de BNC | T1, T6 |
| Fio flexível de pelo menos 1,5 mm² e fita para fixar as espiras | T10: 10 a 20 voltas pela garra do SCT013 (janela de ~13 mm: confira quantas cabem) |
| Medidor LCR (opcional) | Capacitor removido, indutância dos resistores de potência (fio enrolado: indutivos em alta frequência) |
| Transformador de isolamento 1:1 (e, de preferência, autotransformador) | **Só** para o T2c e o T11c com a rede |
| Notebook com este repositório e `uv`; cabo USB/Ethernet para a BeagleBone | Análise |

### Segurança

* **Limite do ADC.** O máximo absoluto na entrada é de ±20 V (com a placa alimentada e fonte de baixa impedância) e **apenas ±11 V se o ADC estiver sem alimentação**. Nunca injete sinal com a placa desligada. Comece sempre com amplitude mínima no gerador e suba. **Rede de 220 V não cabe** no divisor (fato 4: satura em 157% da faixa), e uma faixa menor que ±10,24 V no canal de tensão (`--faixa-adc 1:10.24`) tira até os 127 V. A faixa escolhida muda só o ponto de saturação: o limite de ±20 V nos pinos é o mesmo em todas.
* **Rede elétrica.** Só nas etapas marcadas (T2c, T11c), com supervisão do orientador ou do técnico. A BeagleBone, o notebook e o osciloscópio estão ligados à terra: a garra de terra da ponta **em curto com a terra** de qualquer ponto da rede danifica o equipamento e machuca. Use transformador de isolamento, ponta diferencial ou osciloscópio isolado. O isolamento galvânico do frontend (DAQ_Module) protege o ADC, não o osciloscópio.
* **Resistores de potência.** 400 W viram calor: deixe longe de fios e de plástico, não encoste, e respeite 93 V e 4,2 A. Com o gerador (≤ 0,2 A) não há risco; na rede, sim.
* **SCT013.** É um transformador de corrente: **nunca deixe o secundário aberto** com corrente no primário (tensão perigosa e saturação). Mantenha o resistor de carga ligado sempre; só mexa na placa com o primário desenergizado.
* **TCP0030A.** Não passe mais que 30 A RMS (e 50 A de pico) por ela; **desmagnetize (botão DEGAUSS) e faça o zero** a cada ligação, com o condutor fora da garra.
* Desligue a saída do gerador antes de trocar ligações e descarregue capacitores antes de mexer na placa (inclusive antes de remover o capacitor do filtro).

### Boas práticas de medição

* **Impedância do gerador.** A saída é de 50 Ω. A entrada do divisor é de 34,6 kΩ: ajuste o gerador para carga **"High-Z"** (senão o painel erra por um fator 2: com "50 Ω" configurado e carga real de alta impedância, sai o **dobro** do valor do painel). Mesmo em High-Z a tensão real fica 0,14% abaixo do painel (50 Ω ÷ 34,6 kΩ). O que vale é a leitura do osciloscópio ou do multímetro **no mesmo nó**.
* **Mesmo nó.** Ponta do osciloscópio e entrada do divisor no mesmo ponto (conector T de BNC). Cabos curtos (menos de 1 m) até 50 kHz não têm problema de linha de transmissão. Não meça direto sobre R5 (nó do ADC) com a ponta de 10 MΩ ∥ 3,9 pF: a ponta pesa 0,4% a 100 kHz sobre 1,7 kΩ; meça na entrada do divisor, onde a fonte é de 50 Ω.
* **Terra.** Um só ponto de terra (gerador, ponta e retorno do divisor). Se aparecer zumbido de 60 Hz, veja [Problemas de bancada](#problemas-de-bancada).
* **Aquecimento.** Ligue tudo 30 minutos antes (gerador, osciloscópio, ponta TCP0030A, BeagleBone e frontend). Deriva térmica entra no resultado.
* **Osciloscópio.** Ponta compensada (ajuste no sinal de calibração); acoplamento DC; **limite de banda em 20 MHz ou menos** (os sinais têm no máximo 50 kHz; reduz o ruído); sinal ocupando 60% ou mais da tela; use a medida de **RMS em número inteiro de ciclos** (≥ 8 ciclos) com média de 16 aquisições ou mais, ou modo Hi-Res. Anote a escala vertical usada. Para gravar a forma de onda (`.m`): pelo menos 10 ciclos do tom e 20 amostras por ciclo.
* **Frequência.** Leia a frequência no contador do osciloscópio (o SDG1032X também tem um contador de frequência de entrada) e use esse valor, não o do painel do gerador. Se o gerador tiver entrada de referência de 10 MHz, ligue-o à saída de referência do osciloscópio.
* **Caderno de laboratório.** Para cada teste: data, hora, temperatura, ajustes do gerador e do osciloscópio, comprimento dos cabos, qual canal, qual taxa. O título gravado na captura (`-t`) já guarda o essencial.

---

## Convenções e a ferramenta `medir_captura.py`

### Nomes e pastas

* **Na BeagleBone** (`firmware/`): `T<n><letra>_<descrição>.bin`, por exemplo `T5a_1k_m40dBFS.bin`, e título curto no cabeçalho com `-t "T5a 1kHz -40dBFS"` (até 127 bytes).
* **No computador:** copie tudo para `$DADOS/lab/AAAA-MM-DD/` (a pasta do dia, `$DIA` nos comandos), **fora do repositório**: dentro dele, um `git clean` apagaria os dados. As coletas do `coletar.sh sonda` (`firmware/capturas/<id>/` na BeagleBone) vão para `$DIA/capturas/<id>/`. Todos os resultados numéricos vão para **um único** `$DIA/resultados.csv`.
* **Canais desta bancada, em todos os testes: canal 1 = tensão (divisor) e canal 0 = corrente (SCT013).** Os comandos abaixo já usam essa atribuição (para mudá-la, troque o número do canal no `ler_adc`, em `--faixa-adc`, `--grandeza`, `--sonda` e `--canal-sonda`). Nos comandos de captura, o argumento depois da taxa é a lista de canais. **Com os dois canais, o ADS8688 varre sempre em ordem crescente: o canal 0 (corrente) é convertido primeiro e o canal 1 (tensão) 1/taxa total depois** (10 µs a 100 kS/s; veja o T6b).
* **Variáveis do roteiro (fish, no computador, na raiz do repositório).** Defina uma vez por sessão e use nos comandos de análise; assim, se o T2 ou o T10-0 mudarem um ganho, ou se você for analisar outro dia, troca só uma linha:

```fish
set -q DADOS; or set -Ux DADOS ~/Documents/sh-analyzer-data   # a pasta de dados (fica salva no fish)
set DIA $DADOS/lab/(date +%F)   # a pasta do dia de bancada; para outro dia: set DIA $DADOS/lab/2026-10-19
mkdir -p $DIA
set GV 19.357      # --ganho do canal de tensão: 1 ÷ razão do divisor (34,629 kΩ ÷ 1,789 kΩ)
set GI 19.65       # --ganho do canal de corrente: 1 ÷ 50,9 mV/A (medido; até 11/11/2026 este roteiro usava 16667)
```

* **Faixa do ADC nos comandos.** Na **captura** (BeagleBone), o canal de tensão usa o padrão (nada a passar, ±10,24 V) e o de corrente leva `--faixa-adc 0:5.12` (±2,56 V). Na **análise** (computador), **não** se passa `--faixa`: ela vem do cabeçalho de cada captura (a primeira linha da saída mostra `canal 0: ±10.24 V` e `canal 1: ±2.56 V`). Se a captura for de um `ler_adc` antigo (sem faixa no cabeçalho), as ferramentas usam a faixa de reset, 20.48 (±10,24 V), e avisam.

* **Forma de onda do osciloscópio (`.m`).** Salve o arquivo de cada ponto com o **mesmo nome base da captura** (`calibracao_1000Hz_rep1.m` ao lado de `calibracao_1000Hz_rep1.bin`); o `gerar_perfil_sonda.py --referencia-osciloscopio` e o `medir_captura.py --osciloscopio` o encontram sozinhos. Anote o ajuste vertical e se a ponta é 10x (`--osc-escala`). Nesta versão, a variável salva pelo osciloscópio deve estar na **grandeza física** (tensão no nó de entrada do divisor; corrente da TCP0030A em A) e use `--osc-unidade A` (o nome é histórico: "A" aqui quer dizer "já está na grandeza física do canal, não multiplique pelo `--ganho`").
* **"A sonda" = o conjunto.** Neste projeto, "sonda" e "perfil da sonda" designam o conjunto medido de ponta a ponta: no canal de tensão, o **divisor + o ADS8688**; no de corrente, o **SCT013 + resistores + o ADS8688**. A frequência de corte do filtro do ADC não precisa ser conhecida: aparece na curva medida.
* **Grandeza no perfil de tensão.** Com `--grandeza tensao`, o `coletar.sh sonda` grava `--grandeza <canal>:tensao` nas capturas do divisor, como em produção (`--grandeza 1:tensao --sonda 1:cadeia_tensao`), e os textos dele falam da tensão na entrada da cadeia em vez de "shunt". Coletas feitas antes dessa opção ficaram marcadas como `corrente`: é só um rótulo, que o gerador de perfil não usa nos modos de 1 canal.
* **0 dBFS = metade do fundo de escala total** no pino do ADC: 10,24 V no canal 1 (tensão, ±10,24 V; 2,56 V no canal 0, corrente, em ±2,56 V). Amplitudes de pico no pino do canal 1: −0,5 dBFS = 9,67 V; −6 dBFS = 5,13 V; −20 dBFS = 1,024 V; −40 dBFS = 102 mV; −60 dBFS = 10,2 mV. **Pelo divisor** o gerador só chega a 0,517 V de pico (−26 dBFS): a tabela de gerador do [T5](#t5-distorção-e-faixa-dinâmica) já converte.

Para copiar as capturas (e as coletas de calibração do dia):

```fish
scripts/BeagleBone_Setup.sh trazer 'T*.bin' $DIA
scp -r 'debian@192.168.6.2:firmware/capturas' $DIA/     # as coletas do coletar.sh sonda (uma pasta inteira)
```

### `medir_captura.py` em um minuto

Mede uma ou mais capturas e imprime **números com unidade**, prontos para uma tabela:

```fish
uv run scripts/medir_captura.py $DIA/T5a_*.bin --csv $DIA/resultados.csv
```

Como o `adc_tool.py`, ele lê frequência, canais, sonda **e a faixa do ADC de cada canal** do cabeçalho (e aceita `-f`, `--canais`, `--faixa`, `--ganho`, `--offset`, `--formato`). **Atenção:** o cabeçalho **não** guarda o ganho; passe `--ganho $GV` no canal de tensão e `--ganho $GI` no de corrente, senão ele usa 1 (numa captura com os dois canais, `--ganho $GI,$GV`: um valor por canal, na ordem crescente dos canais, 0 e 1). `--faixa` só serve para sobrepor a do cabeçalho (ele avisa se divergir) ou para capturas antigas (v1/v2), que assumem a faixa de reset, 20.48. O que mede, por canal:

| Grandeza | Significado | Onde aparece |
|---|---|---|
| DC, RMS CA, pico a pico, saturação | Estatística básica. Saturação acima de 0,05% das amostras = captura inválida (aviso) | `media`, `rms_ca`, `pico_a_pico`, `saturacao_pct` |
| Densidade de ruído, ruído em LSB | Piso de ruído (mediana do espectro). 1 LSB = faixa total × ganho ÷ 65536 (a faixa de cada canal) | `densidade_ruido_por_rthz`, `ruido_rms_lsb` |
| Tom | Frequência e amplitude (pico e RMS) do maior pico espectral, em FFT com janela Kaiser sobre a captura inteira | `freq_tom_hz`, `amplitude_pico`, `amplitude_rms` |
| Harmônicos e THD | Soma das potências dos harmônicos (até `--harmonicos`, padrão 9) sobre a fundamental, em dB. Harmônicos acima de Nyquist são medidos na frequência **dobrada** (marcados `[alias]`) | `thd_db`, `thd_pct` |
| SINAD, SNR, ENOB | Sinal ÷ (ruído + distorção); sinal ÷ ruído; bits efetivos, **corrigidos** para um tom abaixo do fundo de escala | `sinad_db`, `snr_db`, `enob_bits` |
| SFDR | Fundamental ÷ maior espúrio, em dBc, com a frequência do espúrio e se ele é um harmônico | `sfdr_dbc`, `freq_espurio_hz`, `ordem_espurio` |
| Continuidade | Maior salto de fase do tom entre segmentos, em **amostras equivalentes** e em µs. Uma amostra perdida ou duplicada vale ~1,0 | `salto_max_amostras`, `salto_max_us`, `saltos_acima_do_limite`, `variacao_amplitude_pct` (variação da amplitude do tom entre segmentos) |
| Trocas de buffer | O salto **em cada troca de buffer da PRU** (a cada 1 048 576 amostras brutas) contra o típico dos outros segmentos. "DESTOAM" quando a mediana das trocas passa de 10 vezes o típico e de 0,05 µs: pega um atraso fixo menor que meia amostra, que a continuidade sozinha não acusa (o de 7 µs com 2 canais). Uma captura de 1 bloco não tem troca ("esta captura não testa a troca") | `trocas_buffer`, `salto_trocas_amostras`, `salto_trocas_us`, `salto_tipico_amostras`, `trocas_destoam` |
| Acoplamento (≥ 2 canais) | Amplitude de cada canal no tom do canal mais forte (diafonia, dB) e atraso entre canais (µs) | `diafonia_db`, `atraso_medido_us`, `atraso_esperado_us` |
| Comparação com instrumento | `--referencia-rms` (RMS lido, **na unidade física do canal**: V no nó de entrada do divisor; A no condutor, vezes o número de espiras) e `--referencia-freq` (Hz): erro em % e em ppm. `--amplitude-referencia` (`500mVpp`; padrão: a dos metadados; em V é a tensão **no pino**, antes do `--ganho`) e `--osciloscopio` (o `.m`): ADC ÷ injetado, ADC ÷ osciloscópio e osciloscópio ÷ injetado | `erro_amplitude_pct`, `erro_freq_ppm`, `razao_vs_amplitude_ref`, `razao_vs_osc`, `osc_vs_amplitude_ref_pct` |

Opções que você vai usar muito:

| Opção | Para quê |
|---|---|
| `--freq HZ` | Dica da frequência do tom (busca em ±10%). Obrigatória quando há interferência mais forte que o tom (60 Hz) |
| `--sem-tom` | Só ruído e estatística (entrada em curto) |
| `--canais-medir 1` | Mede só um dos canais da captura |
| `--rotulo "texto"` | Nome do teste no CSV (padrão: título do cabeçalho) |
| `--fs-pedida` | Analisa com a taxa **pedida**. O padrão (desde out/2026) é a que a PRU de fato gera, `clock ÷ ticks` do cabeçalho; as duas só diferem quando 200 MHz ÷ taxa não é inteiro (102,4 kS/s: +64 ppm). Serve para repetir o T4. (O antigo `--fs-pru` ainda é aceito e não muda nada) |
| `--sem-correcao-sonda` | Não aplica o perfil da sonda/cadeia. **Use para caracterizar o ADC**; sem isso, ruído e ENOB de um canal corrigido não descrevem o ADC |
| `--sondas-dir`, `--sonda-perfil C:ARQ` | Onde achar o perfil (padrão: `scripts/sondas/`) |
| `--inicio N`, `--max-amostras N` | Janela de análise, por canal (padrão: 4 194 304 amostras, ≈ 42 s a 100 kS/s, depois de pular os primeiros **200 µs**, 20 amostras a 100 kS/s). O pulo é o transitório de uma troca de faixa: se a faixa de algum canal mudou desde a captura anterior, as primeiras amostras decaem de até ~1 V e inflam o `rms_ca` (2,5 LSB em vez de 0,6 LSB numa captura de 10 s, no T0). Com `--inicio 0` mede tudo, e a ferramenta avisa quando o começo foge do resto. Os comandos deste roteiro continuam com `--inicio 100` (1 ms), que sobra; a coluna `inicio_por_canal` do CSV registra o usado |

**Limites do método** (para citar no relatório): usa uma FFT única sobre até 4 M amostras com janela Kaiser (β = 14), cujo vazamento limita o SINAD medido a ~110 dB (acima do ADC de 16 bits, com folga); um tom a menos de ~13 bins do DC (captura curta demais para tom muito grave) sai impreciso e a ferramenta avisa; só enxerga harmônicos que não coincidem entre si depois de dobrados.

---

## Plano: ordem, tempo e prioridade

| Teste | O que valida | Tempo | Dia sugerido |
|---|---|---|---|
| [T0](#t0-preparação-e-sanidade) | Bancada, firmware, cabeçalho, **escala do ADC nas três faixas** | 40 min | 1 |
| [T1](#t1-piso-de-ruído-entrada-em-curto) | Ruído, offset, ruído vs taxa, nº de canais e **faixa de entrada** | 40 min | 1 |
| [T2](#t2-tensão-contínua-ganho-offset-e-linearidade) | Ganho real do divisor, offset, linearidade | 40 min | 1 |
| [T3](#t3-resposta-em-frequência-da-cadeia-de-tensão) | **Perfil da cadeia de tensão** (divisor + filtro de 15 kHz) | 60-90 min | 1 |
| [T4](#t4-frequência-de-amostragem-real) | Taxa de amostragem real (ppm) | 30 min | 2 |
| [T5](#t5-distorção-e-faixa-dinâmica) | THD, SINAD, ENOB, SFDR | 60 min | 2 |
| [T6](#t6-vários-canais-diafonia-e-atraso) | Diafonia e atraso entre canais | 45 min | 2 |
| [T7](#t7-integridade-e-limite-de-taxa) | Nenhuma amostra perdida até 100 kS/s e sob carga; **limite real de taxa (T7e)** | 90 min | 2 |
| [T8](#t8-aliasing) | Rejeição de aliasing | 30 min | 2 |
| [T9](#t9-sinais-de-espectro-conhecido) | Pipeline de supraharmônicos contra espectros conhecidos | 2 h | 3 |
| [T10](#t10-perfil-da-sonda-de-corrente) | **Perfil da sonda de corrente** + validação | 3-4 h | 4 |
| [T11](#t11-ponta-a-ponta) | O sistema inteiro: sinal composto e carga real | 1-2 h | 5 |

**Se só houver um dia:** T0, T1, T3, T7a, T7e e T10 (nessa ordem). É o mínimo para afirmar que o sistema captura sem perder dados, ter o limite de taxa documentado e os perfis do divisor e da sonda.

---

## Os testes

### T0: preparação e sanidade

**Objetivo.** Ter certeza de que firmware, relógio, cabeçalho **e a escala do ADC (nas três faixas)** estão certos antes de gastar tempo em medidas.

1. No computador, com a BeagleBone por USB: `scripts/BeagleBone_Setup.sh hora` (o `preparar` já faz). O painel (`scripts/BeagleBone_Setup.sh`) mostra o relógio dela com `(certo)`.
2. Na BeagleBone: `cd firmware && ./setup.sh && dmesg | tail -n 20` (a PRU sobe sem reclamar). O `setup.sh` **recompila** o firmware (`make clean; make`): é preciso fazer isso depois de atualizar o repositório. A revisão de out/2026 (grade de tempo e contadores de integridade, cabeçalho v4) mexeu no `spi_core.asm` e só foi validada no simulador `tests/apoio/pru_sim.py`. Se o `make` falhar, guarde a mensagem e use o plano B ([Antes de sair e ao chegar](#antes-de-sair-e-ao-chegar-levar-o-firmware-novo-à-beaglebone)). Confira com `./ler_adc --help` que as opções `--faixa-adc` e `--atraso-cs` existem, e, na captura do passo 5, que o `ler_adc` termina com a linha `Integridade  tudo certo: 0 amostras atrasadas, 0 buffers sobrescritos, 0 quadros com ruído no SDO` e que o resumo do cabeçalho diz `Versão de cabeçalho: 5` e `Firmware:` com a versão que você copiou.
3. Ligue o gerador, o osciloscópio, a ponta TCP0030A, o frontend e a BeagleBone **30 minutos antes** do T1.
4. **Capacitor do canal de corrente:** com tudo desligado, meça o valor dele (Fluke ou LCR; o seu 63 mF parece impreciso) e fotografe a placa. Anote o valor, **remova-o** e confirme que os dois resistores em série (1,79 kΩ e 1,7929 kΩ) continuam no lugar.
5. Entrada do canal de tensão em curto (a entrada do divisor ligada ao retorno). Capture:

```bash
sudo ./ler_adc 100000 1 --blocos 1 -o T0_sanidade.bin -t "T0 sanidade 100k"
ls -l T0_sanidade.bin        # 2098176 bytes = 1024 de cabeçalho + 1048576 amostras de 2 bytes
```

```fish
uv run scripts/medir_captura.py $DIA/T0_sanidade.bin --sem-tom --sem-correcao-sonda --inicio 100
```

6. **Escala do ADC nas três faixas (10 minutos).** Gerador em **DC** (forma de onda DC, *High-Z*) com **+10,000 V** no nó de entrada do divisor, o Fluke 289 no mesmo nó (anote a leitura `V_in`, com todos os dígitos). No pino do ADC isso é `V_in × 0,05157` ≈ 0,516 V, que cabe nas três faixas. Capture o canal de tensão **uma vez em cada faixa**:

```bash
sudo ./ler_adc 100000 1 --blocos 1 --faixa-adc 1:20.48 -o T0_dc_p10_f2048.bin -t "T0 DC +10V faixa 20.48"
sudo ./ler_adc 100000 1 --blocos 1 --faixa-adc 1:10.24 -o T0_dc_p10_f1024.bin -t "T0 DC +10V faixa 10.24"
sudo ./ler_adc 100000 1 --blocos 1 --faixa-adc 1:5.12  -o T0_dc_p10_f512.bin  -t "T0 DC +10V faixa 5.12"
```

```fish
# --ganho 1: o 'media' sai em volts NO PINO, na faixa que o cabeçalho de cada captura registra
for f in 2048 1024 512
    uv run scripts/medir_captura.py $DIA/T0_dc_p10_f$f.bin --sem-tom --sem-correcao-sonda --ganho 1 --inicio 100
end
```

Cada saída mostra, no resumo do cabeçalho, `canal 1: ±10.24 V`, `±5.12 V` e `±2.56 V`, respectivamente (se aparecer `±10.24 V` nas três, o `ler_adc` não está gravando a faixa: recompile). Divida cada `media` por `V_in × 0,05157` (a **razão** abaixo) e compare:

| Razão com 20.48 | Razão com 10.24 | Razão com 5.12 | Conclusão |
|---|---|---|---|
| ≈ 1,00 | ≈ 1,00 | ≈ 1,00 | **Tudo certo**: referência de 4,096 V, escrita de `RANGE_SELn` e conversão código → volts conferem. As três `media` devem concordar entre si em poucos mV (diferença de offset por faixa; datasheet: ±0,5 mV típico) |
| ≈ 1,00 | ≈ 0,50 | ≈ 0,25 | A escrita de `RANGE_SELn` **não pegou**: o ADC continua em ±10,24 V e só o cabeçalho diz o contrário. Problema de firmware (guarde o `dmesg` e a saída do `ler_adc`) |
| ≈ 2,00 | ≈ 2,00 | ≈ 2,00 | A escala-base é **metade** da suposta (referência de 2,048 V, por exemplo) |
| ≈ 0,50 | ≈ 0,50 | ≈ 0,50 | A escala-base é o **dobro** da suposta |
| Outra combinação | | | Pare e investigue (ganho no frontend, referência externa, `RANGE_SEL` escrito por outra rotina, ADC saturando) antes de seguir |

Repita com **−10,000 V** em pelo menos a faixa de ±2,56 V (o sinal da leitura confere, e `media` muda de sinal sem offset grande). O T2 refina o ganho do divisor; este passo só confirma a escala. As capturas **antigas** (anteriores à faixa por canal) já são lidas com ±10,24 V pelas ferramentas desde out/2026; a `media` delas tem de bater com a de `T0_dc_p10_f2048.bin` para o mesmo sinal.

**Passou se:** o resumo do cabeçalho aparece sem "CRC-32 NÃO confere"; o tamanho do arquivo é o esperado; a saída do `medir_captura` não tem avisos; o DC (`media`) do curto é de poucos mV; **as três faixas dão a mesma tensão no pino (razão ≈ 1,00)**. Para a razão ficar limpa, desconte de cada `media` o offset da mesma faixa (a `media` com 0 V na entrada): o canal 1 tem ~3 mV de offset, 0,7 % dos 0,515 V.

**Executado em 19/10/2026** (firmware anterior à revisão de out/2026, cabeçalho v3; Fluke 289: `V_in` = 9,988 V):

| Faixa | `media` com +10 V | `media` com 0 V (offset) | Razão, descontado o offset | Ruído (0 V) |
|---|---|---|---|---|
| ±10,24 V | 518,41 mV | 3,47 mV | **0,9997** | 0,51 LSB (160 µV) |
| ±5,12 V | 517,40 mV | 2,46 mV | **0,9997** | 0,59 LSB (92 µV) |
| ±2,56 V | 517,22 mV | 2,55 mV | **0,9992** | 0,74 LSB (58 µV) |

* **Escala conferida:** referência de 4,096 V, escrita de `RANGE_SELn` e conversão código → volts certas nas três faixas, dentro de 0,08 %. As capturas antigas (v1/v2) eram lidas com metade do valor real (fato 3); as ferramentas foram corrigidas em out/2026.
* **As capturas `T0_dc_n10_*` saíram com 0 V na entrada**, não −10 V: a `media` delas é igual à do curto. Serviram como medida do offset por faixa (a coluna do meio). O −10 V do T2 confere (−511,6 mV no pino); refaça só se quiser o sinal negativo nas faixas menores.
* **Achado: transitório depois de trocar a faixa.** Em toda captura em que a faixa de um canal mudou desde a captura anterior, as ~6 primeiras amostras desse canal decaem de até ~1 V até o valor certo. No fim, a constante de tempo é de ~8 µs, próxima à do passa-baixa medido no T3 (polos em −22 kHz: 7 µs), o que sugere o filtro interno do ADC se acomodando à nova escala. Sem troca de faixa, não há transitório: são 15 capturas de 19/10, todas coerentes com essa regra. Na média de 10 s o efeito é desprezível (µV), mas no `rms_ca` ele domina (2,5 LSB em vez de 0,6 LSB): por isso o `--inicio 100` nos comandos. Para o relatório: "as primeiras 60 µs depois de mudar a faixa de entrada são descartadas".

### T1: piso de ruído (entrada em curto)

**Objetivo.** Ruído, offset e como eles variam com a taxa e o número de canais.

**Montagem.** Três condições, todas sem sinal:

* **Canal 1 (tensão):** entrada do divisor em curto. Se der para acessar o pino do ADC (R5), faça uma rodada ali e outra pela entrada do divisor: a diferença é o ruído do divisor (1,7 kΩ de impedância de fonte).
* **Canal 0 (corrente), curto:** terminais de entrada da placa em curto.
* **Canal 0, sonda ligada:** SCT013 ligado, garra fechada, **sem condutor**. Mostra o ruído captado do ambiente (60 Hz, rádio).

**Sinal.** Nenhum.

```bash
sudo ./ler_adc 100000 1   --blocos 1 -o T1_curto_100k_1ch.bin -t "T1 curto 100k 1ch"
sudo ./ler_adc 50000 1    --blocos 1 -o T1_curto_50k_1ch.bin -t "T1 curto 50k 1ch"
sudo ./ler_adc 100000 0,1 --faixa-adc 0:5.12 --blocos 1 -o T1_curto_100k_2ch.bin -t "T1 curto 100k 2ch"
# ruído × faixa de entrada (canal 1 em curto; a de 20.48 é a T1_curto_100k_1ch): o dado que mostra quanto reduzir a faixa ajuda
sudo ./ler_adc 100000 1 --faixa-adc 1:10.24 --blocos 1 -o T1_curto_100k_faixa1024.bin -t "T1 curto 100k faixa 10.24"
sudo ./ler_adc 100000 1 --faixa-adc 1:5.12  --blocos 1 -o T1_curto_100k_faixa512.bin  -t "T1 curto 100k faixa 5.12"
# opcional, se os outros canais tiverem entrada acessível (em curto):
sudo ./ler_adc 100000 0,1,2,3,4,5,6,7 --blocos 1 -o T1_curto_100k_8ch.bin -t "T1 curto 100k 8ch"
# ACIMA do recomendado (só para o relatório; veja T7e; acima do teto da PRU o ler_adc pede --forcar-taxa):
sudo ./ler_adc 130000 1 --blocos 1 -o T1_curto_130k_1ch.bin -t "T1 curto 130k 1ch"
sudo ./ler_adc 200000 1 --blocos 2 -o T1_curto_200k_1ch.bin -t "T1 curto 200k 1ch"
sudo ./ler_adc 500000 1 --blocos 5 --forcar-taxa -o T1_curto_500k_1ch.bin -t "T1 curto 500k 1ch"
```

Repita com a condição "sonda ligada, sem condutor" no canal 0, **já na faixa de produção do canal de corrente**:

```bash
sudo ./ler_adc 100000 0   --faixa-adc 0:5.12 --blocos 1 -o T1_sonda_100k_1ch.bin -t "T1 sonda 100k 1ch"
sudo ./ler_adc 100000 0,1 --faixa-adc 0:5.12 --blocos 1 -o T1_sonda_100k_2ch.bin -t "T1 sonda 100k 2ch"
```

Para ver o efeito da faixa no **mesmo** canal, faça também o canal 0 (corrente) em curto nas três faixas (`--faixa-adc 0:20.48`, `0:10.24` e `0:5.12`, um canal só): o ruído em volts deve cair com a faixa e o ruído em LSB, subir.

```fish
uv run scripts/medir_captura.py $DIA/T1_*.bin --sem-tom --sem-correcao-sonda --ganho 1 --inicio 100 --csv $DIA/resultados.csv
uv run scripts/adc_tool.py $DIA/T1_curto_100k_1ch.bin --welch --modo-espectro ruido --sem-correcao-sonda --inicio 100 -o $DIA/fig_T1_psd.png
```

(`--inicio 100`: pula o transitório de troca de faixa do T0. Sem ele, o ruído das capturas de 19/10 que trocaram de faixa sai 7 a 8 vezes maior: 4,1 a 5,7 LSB em vez de 0,5 a 0,75 LSB.)

**Anote.** Nada no osciloscópio (opcional: tensão de ruído na entrada, só para ver se há zumbido evidente).

**Esperado.** Pelo datasheet (tom em −0,5 dBFS), o ruído no pino depende da faixa: **±10,24 V** (SNR de 90 a 92 dB): **~170 a 215 µV RMS**, ou **0,55 a 0,7 LSB** (1 LSB = 312,5 µV); **±5,12 V** (SNR típico de 91 dB, mínimo de 89 dB): **~96 a 121 µV** (0,6 a 0,8 LSB de 156 µV); **±2,56 V** (SNR típico de 89 dB, mínimo de 87,5 dB): **~61 a 72 µV** (0,8 a 0,9 LSB de 78 µV). Ou seja, reduzir a faixa diminui o ruído **em volts** (cerca de 1,8× e 2,8×), mas não na proporção da faixa: confira esses números, são a evidência de quanto a faixa menor ajuda. O offset deve ficar dentro de ±0,75 mV (típico ±0,5 mV) no pino do ADC. Ruído de 2 LSB ou mais indica problema de placa (cabo longo, terra, USB, alimentação): investigue antes de seguir. O espectro de ruído (PSD) deve ser plano, com poucos picos; **qualquer pico fixo** (60 Hz e harmônicos, relógio, 50 kHz) vai aparecer nos dados reais e precisa ser identificado. Para o relatório, converta o ruído para **a entrada de cada cadeia**: ÷ 0,051662 no canal de tensão (**~3,3 a 4,2 mV RMS** de banda larga) e ÷ 60 µV/A no de corrente (**~3 a 4 A RMS** equivalentes, com 1 espira): é a medida honesta da sensibilidade do projeto. Acima de 100 kS/s o ruído pode piorar (as margens de tempo do SPI): é o dado que se quer.

**Para o relatório.** Tabela: taxa × nº de canais × (ruído em LSB, µV RMS, nV/√Hz, offset em mV, ruído equivalente na entrada). Tabela do ruído por **faixa de entrada** (±10,24; ±5,12 e ±2,56 V) em µV RMS e em LSB, contra o datasheet. Figura: a PSD do curto.

**Executado em 22/10/2026, a 312,5 kS/s** (`T1_curto_312k_f{2048,1024,512}.bin`, 2 blocos cada): 0,54 / 0,61 / 0,79 LSB (169 / 95 / 62 µV) nas faixas de ±10,24 / ±5,12 / ±2,56 V, o mesmo de 19/10; offset igual. A taxa mais alta e a espera de precisão não trouxeram ruído ([T1 dos resultados](bench-results.md#t1-piso-de-ruído)).

**Executado em 19/10/2026** (curto na entrada, `--inicio 100`):

| Captura | Canal e faixa | Ruído | Offset | Datasheet (típico) |
|---|---|---|---|---|
| 50, 100, 130, 200 e "500" kS/s, 1 canal | 1, ±10,24 V | **0,51 a 0,52 LSB** (159 a 161 µV) | +3,39 a +3,48 mV | 172 µV |
| 100 kS/s, 1 canal | 1, ±5,12 V | **0,58 LSB** (91 µV) | +2,47 mV | 96 µV |
| 100 kS/s, 1 canal | 1, ±2,56 V | **0,75 LSB** (58 µV) | +2,55 mV | 61 µV |
| 100 kS/s, 2 canais | 0 (curto), ±2,56 V / 1, ±10,24 V | 0,71 LSB (56 µV) / 0,51 LSB (159 µV) | +0,05 mV / +3,44 mV | |
| 100 kS/s, sonda ligada sem condutor (1 e 2 canais) | 0, ±2,56 V | 0,71 LSB (55 µV) | +0,12 mV | |

* **O ruído segue o datasheet nas três faixas** (5 a 7 % abaixo do típico) e cai 1,8× e 2,8× em volts com a faixa, como previsto: a faixa menor ajuda o canal de corrente.
* **Não depende da taxa nem do número de canais.** Acima de ~140 kS/s a taxa real é menor que a pedida (T7e); a densidade em nV/√Hz dessas capturas só vale com a taxa real.
* **Sonda ligada = curto:** com 0,71 LSB nos dois casos, o SCT013 sem condutor não acrescenta ruído de ambiente mensurável em banda larga. Picos fixos (60 Hz, rádio), se houver, só aparecem na PSD: gere a `fig_T1_psd` também para `T1_sonda_100k_1ch.bin`.
* **O offset do canal 1 (+2,5 a +3,5 mV no pino, 50 a 67 mV referidos à entrada do divisor) é de 10 a 70 vezes o do canal 0 (+0,05 a +0,21 mV) e passa do máximo do datasheet (±0,75 mV).** O canal 0 tem ~100 Ω de impedância de fonte (a carga do TC; supunham-se 0,12 Ω) e o canal 1, 1,7 kΩ (o divisor). A hipótese é que o offset venha da ligação do divisor (retorno ou terra), e não do ADC. Para conferir, faça uma rodada com o pino do canal 1 (R5) em curto direto. Na banda de supraharmônicos ele não importa: o filtro passa-alta e a FFT o removem.

### T2: tensão contínua (ganho, offset e linearidade)

**Objetivo.** Ganho real do divisor (vira o `$GV` calibrado), offset e linearidade, com DC.

**T2a: pelo divisor (canal 1).** O gerador em DC é a fonte (offset de ±10 V em High-Z), o Fluke 289 mede no nó de entrada do divisor. Sinal: **−10, −5, 0, +5 e +10 V** (os 5 níveis do gerador, anote cada leitura do multímetro com todos os dígitos).

```bash
sudo ./ler_adc 100000 1 --blocos 1 -o T2_dc_p5v.bin -t "T2 DC +5V"    # e assim para os 5 níveis
```

```fish
uv run scripts/medir_captura.py $DIA/T2_dc_*.bin --sem-tom --sem-correcao-sonda --ganho 1 --csv $DIA/resultados.csv
```

**Análise (planilha).** `media` (volts no pino) contra a leitura do multímetro na entrada: ajuste linear. A **inclinação é a razão real do divisor com a carga do ADC**: compare com 0,05157 (nominal com a carga de 1 MΩ; 0,051662 sem ela). Se for diferente por mais de ~0,3%, use `1 ÷ inclinação` como `$GV` (e se for perto de **metade** ou do **dobro**, a escala do T0 está errada). O intercepto é o offset (esperado ±0,75 mV no pino, ±15 mV referido à entrada); o resíduo, em LSB, é o erro de linearidade **na faixa de ±0,5 V do pino** (só 10% da escala).

**T2b (opcional): linearidade na escala inteira.** O divisor só deixa ver ±0,52 V no pino. Se algum outro canal tiver a entrada ligada direto no pino do ADC, repita lá com DC de **−9, −6, −3, 0, +3, +6, +9 V** do gerador (≤ ±10 V). Sem esse acesso, a linearidade acima de ±0,5 V só pode ser conferida na rede (T2c).

**T2c (opcional, com supervisão): a rede.** Transformador de isolamento + autotransformador (se houver), 3 níveis de rede: ~60, ~100 e ~127 V RMS. Fluke 289 no mesmo nó; capture 1 bloco a 100 kS/s e rode `medir_captura.py ... --freq 60 --referencia-rms <leitura do Fluke> --ganho $GV` (precisa estar sem saturação: `saturacao_pct` = 0). **Nunca 220 V** (satura). Mostra o ganho no uso real do projeto e a margem até o fundo de escala (127 V = 91%).

**Esperado (datasheet, faixa de ±2,5 × VREF).** Erro de ganho típico ±0,02% da faixa (máx. ±0,05%), offset típico ±0,5 mV (máx. ±0,75 mV), INL típica ±0,75 LSB (máx. ±2 LSB). Os resistores do divisor (medidos com multímetro) e o multímetro limitam o que você consegue provar: registre as incertezas.

**Para o relatório.** Gráfico `media` × referência com a reta e o resíduo em LSB; razão real do divisor, offset e (se feita) linearidade em escala inteira.

**Executado em 19/10/2026** (T2a, faixa de ±10,24 V; Fluke 289 no nó de entrada: +9,989; +4,9924; +0,0019; −4,9924 e −9,988 V):

| Grandeza | Medido | Esperado |
|---|---|---|
| Inclinação (razão real do divisor com a carga do ADC) | **0,051554** | 0,05157 (−0,03 %); sem a carga, 0,051662 (−0,21 %, contra −0,17 % previstos) |
| `$GV` = 1 ÷ inclinação | **19,397** | 19,357 nominal (+0,21 %, abaixo do limiar de 0,3 % para trocar) |
| Intercepto (offset no pino) | +3,49 mV | o mesmo do T1 |
| Resíduo de linearidade | ≤ 0,22 LSB nos 5 pontos | INL do datasheet ±0,75 LSB típica (só ±0,5 V do pino, 5 % da escala) |
| Ruído em cada nível | 0,50 a 0,57 LSB | o do T1 (o gerador em DC não acrescenta ruído) |

O `$GV` continua 19,357, como no perfil do T3: o ganho de baixa frequência do perfil (K = 0,9969) já absorve a carga do ADC, e 19,357 ÷ 0,9969 = 19,417 fica a 0,1 % do valor DC medido aqui.

### T3: resposta em frequência da cadeia de tensão

**Objetivo.** Medir a **atenuação de amplitude** da cadeia de tensão (divisor e filtro de 15 kHz do ADC) de 50 Hz até 45 kHz (90% da Nyquist de 1 canal a 100 kS/s). É o resultado mais importante para a banda de supraharmônicos de tensão, e dele sai um perfil (`.json`) para corrigir o canal de tensão. Trate-o como "o perfil da sonda de tensão".

**Montagem.** Gerador (*High-Z*) → nó de entrada do divisor. Ponta TPP0500B do osciloscópio e o Fluke (em baixa frequência) no **mesmo nó**.

**Sinal.** Senoide pura, de 50 Hz a **45 kHz** em 24 pontos logarítmicos, **sempre com a amplitude máxima do gerador (20 Vpp)**: no pino fica 1,03 Vpp (5% da faixa de ±10,24 V), e perto de 45 kHz o filtro deixa só ~0,1 Vpp (0,5% da escala, ainda acima do limiar de 0,2% do assistente). Não reduza a amplitude. Em cada frequência você lê o RMS real **na entrada do divisor** (osciloscópio; o gerador cai de amplitude em alta frequência), então a amplitude pode mudar de ponto a ponto: não precisa ser constante.

**Execução com o assistente de calibração**, que escolhe as frequências, confere cada captura e guarda o RMS que você digita:

```bash
cd firmware
./coletar.sh sonda --taxa 100000 --canal-sonda 1 --pontos 24 --freq-max 45k --blocos 1 --sonda cadeia_tensao --grandeza tensao --ref-externa
```

* O script pede a "**tensão RMS na entrada da cadeia**": a do nó de entrada do divisor que você lê no osciloscópio/multímetro (ex.: `7.0712` para 20 Vpp; aceita também `7.0712 Vrms` ou `7071.2m`).
* Leia o RMS **antes** de apertar ENTER para medir (com o sinal estável) e digite quando o script perguntar.
* Em **todos** os pontos o script avisa "sinal fraco no canal da sonda" (o máximo é 5% da escala, e o limiar de aviso é 10%): é esperado, aceite com `C`. Em 45 kHz o nível cai para ~0,5% da escala; se algum ponto for recusado como "sem sinal" (abaixo de 0,2%), confira o gerador (20 Vpp, *High-Z*) e a ligação.

**Variante com amplitude conhecida (nada a digitar a cada ponto).** Se o gerador mantém o nível (confira no osciloscópio em 3 ou 4 frequências), informe a amplitude que ajustou: o script a grava nos metadados de cada captura (`ref: f=.. amp=..`). **Atenção à convenção:** em volts, a amplitude é a tensão **no pino do ADC, antes do `--ganho`**, e não na entrada do divisor. Informe, portanto, o que o divisor nominal entrega ao pino: 20 Vpp no gerador (*High-Z*) × 0,051662 = **1,0332 Vpp**:

```bash
./coletar.sh sonda --taxa 100000 --canal-sonda 1 --pontos 24 --freq-max 45k --blocos 1 --sonda cadeia_tensao --grandeza tensao --amplitude 1.0332Vpp
```

(Se informar `20Vpp` junto com `--ganho 19.357`, o gerador de perfil entende 387 Vpp injetados e o ganho de baixa frequência sai ~0,05: o aviso "fora de [0,7; 1,3]" denuncia o erro.)

No computador, com a leitura do osciloscópio digitada (coluna `tensao_rms_V`: a leitura já é a tensão física, sem shunt):

```fish
uv run scripts/gerar_perfil_sonda.py $DIA/capturas/cadeia_tensao --referencia-externa --ganho $GV --plot
```

Uma coleta feita antes de `--grandeza tensao` gravou a leitura na coluna `v_shunt_rms_V`: para ela, some `--resistencia-shunt 1` (com 1 Ω, a "corrente" calculada é numericamente a tensão em volts). Para a variante de amplitude conhecida, o mesmo comando **sem** `--referencia-externa` (a amplitude vem dos metadados). Para um `.m` por ponto (tensão na entrada do divisor, em V), troque por `--referencia-osciloscopio --osc-unidade A`. O resultado é `scripts/sondas/cadeia_tensao.json` e um PNG com a curva. O `$GV` usado aqui é o mesmo que vai em produção: o perfil sai **relativo a ele** (ganho de baixa frequência esperado ~0,998, a carga de 1 MΩ).

**Verificação pontual, sem o assistente.** Para conferir a amplitude em uma frequência, sem gerar perfil:

```bash
sudo ./ler_adc 100000 1 --blocos 2 -o T3_f40000.bin -t "T3 40 kHz"
```

```fish
uv run scripts/medir_captura.py $DIA/T3_f40000.bin --freq 40000 --referencia-rms 7.0712 --sem-correcao-sonda --ganho $GV --csv $DIA/resultados.csv
```

Imprime o erro de amplitude em % (ADC contra instrumento): a atenuação da cadeia nessa frequência.

**Ensaio prévio do fluxo.** O caminho "assistente → `gerar_perfil_sonda.py` → correção no `medir_captura.py`" foi ensaiado com dados sintéticos de uma cadeia de dois polos com −3 dB em 15 kHz (24 pontos, 50 Hz a 160 kHz, **400 kS/s**, 1 canal): o perfil recuperou o ganho com erro de 0,001%, e uma onda quadrada de 10 kHz, que sem correção mostrava a 15ª harmônica 31 dB abaixo da teoria, voltou à teoria em ±0,05 dB até 150 kHz (a fundamental, em 0,03%). A 100 kS/s o fluxo é o mesmo, mas só vai até 45 kHz. Avisos "fora da faixa válida" aparecem se a análise tiver componentes além do último ponto do perfil (o ganho é mantido constante ali, sem extrapolar).

**Esperado.** Ganho plano (±0,1 dB) até ~2,5 kHz, **−3 dB perto de 15 kHz** e queda de 12 dB por oitava, chegando a algo entre −14 e −19 dB em 45 kHz. O `gerar_perfil_sonda.py` imprime o resumo da resposta (ganho de baixa frequência, frequência de −3 dB, inclinação final em dB/oitava e quanto a correção amplifica o ruído na maior frequência: ~+14 a +19 dB) e o grava no perfil (`calibracao_adc.resposta_conjunto`). Como o último ponto é 45 kHz, a inclinação final tem pouca excursão: a frequência de −3 dB é o resultado mais seguro. Se a curva mostrar ressonâncias ou picos, são do divisor ou da fiação: aumente a densidade de pontos ali (`--modo refinar`).

**Para o relatório.** A curva de ganho (dB) × frequência (eixo logarítmico), com a frequência de −3 dB marcada e a curva teórica do datasheet por cima; tabela de ganho em 1, 5, 10, 15, 20, 30 e 45 kHz. A figura sai do script das figuras do relatório, que lê o perfil, ajusta um passa-baixa de 2ª ordem (em dB) e grava, além do PDF, as macros com K, f0, Q e f−3dB para o texto:

```fish
uv run report/gerar_figuras.py perfil_cadeia_tensao --png
```

**Executado em 19/10/2026** (48 pontos de 50 Hz a 45 kHz, `--ref-externa`, sem repetições; `scripts/sondas/cadeia_tensao.json`): −3 dB em **17,3 kHz** e −12,5 dB em 45 kHz; o 2ª ordem ajusta com f0 = 24,1 kHz, Q = 0,54 e resíduo de 0,13 dB. Para a próxima rodada: `--grandeza tensao` (a coleta de 19/10 é anterior à opção e ficou marcada como corrente, o que não muda o perfil) e `--repeticoes 3`, para ter a incerteza de cada ponto (o ajuste passa a ser ponderado). A fase não foi medida: a função de transferência vale sob a hipótese de fase mínima (ver `docs/report-notes.md`, Marco 12).

**Executado em 22/10/2026, até 140 kHz na taxa padrão** (`coletar.sh sonda --taxa 312500 --canal-sonda 1 --pontos 32 --freq-max 140k --blocos 1 --faixa-adc 5.12 --sonda cadeia_tensao_312k --grandeza tensao --ref-externa`, 43 pontos; `scripts/sondas/cadeia_tensao_312k.json`): −3 dB em **16,8 kHz**, 2ª ordem com f0 = 24,2 kHz e Q = 0,53 e resíduo de 0,1 dB até 140 kHz (nenhum outro polo), −30,6 dB em 140 kHz; a 0,13 dB rms do perfil de 19/10 nas frequências em comum. Em produção, foi o `cadeia_tensao_312k` até o T3f (abaixo). A referência digitada caiu 14 % de 50 Hz a 140 kHz: na próxima rodada, anote o instrumento e confira 2 ou 3 pontos altos no osciloscópio. Os números e a figura de comparação estão no [T3 dos resultados](bench-results.md#t3-resposta-em-frequência-da-cadeia-de-tensão).

**Executado em 22/10/2026, a fase por ondas quadradas (T3f)** (`./coletar.sh cadeia`, 24 capturas de 30 s;
`uv run scripts/medir_fase.py`; `scripts/sondas/cadeia_tensao_fase.json`, de 50 Hz a 178,5 kHz): dois polos reais em
22,81 kHz (Q = 0,5001) e um em 800 kHz, −3 dB em **14,68 kHz**, resíduo de 0,01 dB e 0,14°; a magnitude e a fase
dão o mesmo filtro (fase mínima). As senoides acima ficam 1,2 a 1,3 dB acima da quadrada a partir de ~40 kHz: é a
queda da referência do osciloscópio. **Em produção, `--sonda 1:cadeia_tensao_fase`**: as senoides de 23/10, com o
gerador como referência, o confirmaram a ±0,05 dB de 60 Hz a 270 kHz e mostraram que o polo de 800 kHz é da cadeia
([T9 e T8](bench-results.md#t9-e-t8-sinais-de-espectro-conhecido-e-aliasing)); falta a faixa de produção, na
[próxima ida](#passo-a-passo-da-próxima-ida-a-sonda-de-corrente-e-a-faixa-de-produção-sem-osciloscópio-2-h-30). Os números estão no
[T3f dos resultados](bench-results.md#t3f-a-fase-da-cadeia-por-ondas-quadradas).

### T4: frequência de amostragem real

**Objetivo.** Medir quanto a taxa gerada pela PRU difere da pedida, e se a diferença é só a divisão inteira dos ticks.

**Montagem.** Gerador → divisor (canal 1); osciloscópio no mesmo nó **com o contador de frequência** (ou use a entrada de 10 MHz de referência do gerador).

**Sinal.** Senoide de **10,000 kHz**, 20 Vpp (máximo do gerador). Anote a frequência real no contador, com todos os dígitos (ex.: `10000.02`).

Capture com cada taxa (1 canal, ~10 s):

```bash
for taxa in 50000 100000 102400 110000 125000; do
  sudo ./ler_adc $taxa 1 --duracao 10s -o T4_fs_$taxa.bin -t "T4 fs $taxa"
done
```

```fish
for taxa in 50000 100000 102400 110000 125000
    uv run scripts/medir_captura.py $DIA/T4_fs_$taxa.bin --freq 10000 --referencia-freq 10000.02 --sem-correcao-sonda --inicio 100 --csv $DIA/resultados.csv
end
```

(As taxas acima de 125 kS/s ficam no [T7e](#t7e-onde-está-o-limite-de-taxa): lá a taxa real pode nem acompanhar a pedida.)

**Como ler.** Desde out/2026, o `medir_captura.py` (e o `adc_tool.py` e o `gerar_perfil_sonda.py`) analisa com a taxa que a PRU **gera**, `200 MHz ÷ ticks`, gravada no cabeçalho: a primeira linha de cada captura diz `102406.55 Hz (a que a PRU gera, clock ÷ ticks; a pedida era 102400 Hz, +64.0 ppm ...)`, e a coluna `fs_pru_hz` do CSV guarda esse valor. Com ela, **todas as taxas devem dar o mesmo `erro_freq_ppm`**: é o erro do cristal da PRU (δ_cristal), comum a todas (frequência medida menos a do contador, em ppm; o contador é a verdade, então o erro do gerador não entra). Para ver o arredondamento dos ticks, rode de novo com `--fs-pedida` (a análise supõe a taxa pedida, como antes):

* Taxas que dividem 200 MHz (50, 100, 125 kS/s) dão o mesmo valor com e sem `--fs-pedida`.
* Com `--fs-pedida`, 102,4 kS/s deve dar `−(δ_cristal + 64 ppm)` e 110 kS/s, `−(δ_cristal + 100 ppm)`: a diferença para as taxas exatas é o arredondamento dos ticks.
* Se as taxas exatas **não** derem o mesmo valor, o laço da PRU tem um número de ciclos fixo a mais por amostra (a hipótese "taxa = clock ÷ ticks" está errada): isso também vai para o relatório.
* Use o trecho inteiro só com o firmware novo. Com o antigo, o salto na troca de buffer puxa a frequência medida em ~+1,5 ppm e a amplitude em −0,3 % numa captura de 2 blocos: por isso as capturas de 19/10 foram medidas no primeiro bloco (`--max-amostras 1048000`).

**Esperado.** Cristal da BeagleBone na faixa de dezenas de ppm. Em frequências medidas, isso é um erro relativo de 0,00x%, desprezível para amplitude, mas relevante se você quiser separar tons muito próximos ou comparar a frequência com uma referência.

**Para o relatório.** Tabela: taxa pedida × ticks × taxa gerada prevista × erro medido (ppm). Recomendação do uso de taxas exatas.

**Executado em 19/10/2026** (10 kHz, 20 Vpp; **sem a leitura do contador**; firmware antigo, então só o primeiro bloco: `--inicio 100 --max-amostras 1048000`, porque o salto na troca de buffer desloca a frequência estimada nas capturas de 2 blocos):

| Taxa pedida | Ticks | Tom medido | Diferença para as taxas exatas | Prevista pelos ticks |
|---|---|---|---|---|
| 50 000 | 4000 | 9 999,5681 Hz | 0 (referência) | 0 |
| 100 000 | 2000 | 9 999,5682 Hz | +0,01 ppm | 0 |
| 125 000 | 1600 | 9 999,5680 Hz | −0,01 ppm | 0 |
| 102 400 | 1953 | 9 998,9279 Hz | **−64,03 ppm** | −64,0 ppm |
| 110 000 | 1818 | 9 998,5684 Hz | **−99,98 ppm** | −100,0 ppm |

* **A hipótese "taxa = 200 MHz ÷ ticks" vale:** as três taxas exatas concordam em 0,02 ppm (não há ciclo fixo a mais por amostra) e as outras duas erram exatamente o arredondamento. Com a taxa da PRU (hoje o padrão; na época, `--fs-pru`), 102,4 e 110 kS/s caem em 9 999,5679 e 9 999,5684 Hz, sobre as exatas. A tabela acima é a do `--fs-pedida`.
* **Erro comum de −43,2 ppm** (o tom aparece em 9 999,568 Hz): é o erro do cristal da BeagleBone **somado** ao do gerador. Só a leitura do contador do osciloscópio separa os dois; anote-a na próxima vez.
* De quebra, as capturas dão a prévia do T5 a −27,5 dBFS (tom de 0,4316 V de pico): SINAD 60,5 a 61,5 dB, ENOB 14,3 a 14,5 bits e THD −71,6 dB, com a 3ª harmônica a −73 dBc. É o THD do **gerador** (fato 8), não o do ADC.

### T5: distorção e faixa dinâmica

**Objetivo.** THD, SINAD, ENOB e SFDR do ADC com tom puro, contra o nível e contra a frequência.

**Atenção à fonte.** O THD do gerador de funções (−50 a −70 dBc) **esconde** o THD de −102 dB do ADC. Duas saídas: passar o gerador por um filtro passa-faixa (LC ou ativo) na frequência do tom, ou usar uma fonte de baixa distorção (uma boa placa de som, com THD melhor que −90 dB). Se o THD medido for igual ao do datasheet do gerador, o resultado é limite do **gerador**, não do ADC, e o relatório deve dizer isso.

**Montagem e limite do nível.** Pelo divisor o gerador só entrega ao pino **−26 dBFS** (0,517 V de pico, com 20 Vpp). A varredura de nível fica, então, de −26 a −70 dBFS. Se houver acesso direto ao pino de algum canal, acrescente os níveis altos (−0,5 e −6 dBFS: 19,3 Vpp e 10,3 Vpp, com `--ganho 1`). Tabela do que ajustar no gerador (*High-Z*), nível no pino → entrada do divisor:

| Nível no pino | Pico no pino | Vpp no gerador (pelo divisor) |
|---|---|---|
| −26 dBFS | 513 mV | **19,9 Vpp** (máximo) |
| −30 dBFS | 324 mV | 12,5 Vpp |
| −40 dBFS | 102 mV | 3,96 Vpp |
| −50 dBFS | 32,4 mV | 1,25 Vpp |
| −60 dBFS | 10,2 mV | 0,40 Vpp |
| −70 dBFS | 3,2 mV | 0,125 Vpp |

**T5a: varredura de amplitude, 1 kHz.** Níveis −26, −30, −40, −50, −60 e −70 dBFS:

```bash
sudo ./ler_adc 100000 1 --blocos 2 -o T5a_1k_m40dBFS.bin -t "T5a 1kHz -40dBFS"    # e os outros níveis
```

**T5b: varredura de frequência, −26 dBFS (20 Vpp).** 1, 5, 10, 20 e 40 kHz (**não** use 50 kHz: é a própria Nyquist).

```fish
uv run scripts/medir_captura.py $DIA/T5*.bin --sem-correcao-sonda --ganho 1 --harmonicos 9 --csv $DIA/resultados.csv
```

(`--ganho 1`: o ADC sozinho, em volts no pino.)

**Anote.** Amplitude real no osciloscópio/multímetro em cada ponto; modelo e THD do gerador; se usou filtro.

**Esperado (datasheet, tom em −0,5 dBFS, 1 kHz, faixa de ±2,5 × VREF).** SNR 92 dB (mín. 90), SINAD 91,5 dB (mín. 89), **ENOB ≈ 14,9 bits** (mín. 14,5), THD −102 dB, SFDR 103 dB. Como o nível máximo pelo divisor é −26 dBFS, o SINAD medido tende a ~66 dB (cai 1 dB por dB de nível, até o piso de ruído); a **faixa dinâmica** vem da extrapolação da reta de SINAD × nível. O ENOB do `medir_captura.py` já é corrigido para o nível do tom. Em frequências mais altas o THD medido parece **melhor** do que é: os harmônicos (2f, 3f...) são atenuados mais ainda pelo filtro de 15 kHz, e acima de Nyquist dobram para dentro.

**Para o relatório.** Figura: SINAD (e ENOB) × nível em dBFS; a faixa dinâmica é o nível em que o SINAD chega a 0 dB. Figura: THD, SINAD e SFDR × frequência. Tabela: valores medidos contra datasheet.

**Prévia (capturas do T4, 19/10/2026):** 10 kHz a −27,5 dBFS sem filtro no gerador dá SINAD de 61 dB, ENOB de 14,4 bits e THD de −71,6 dB. O SINAD está no esperado para o nível (≥ 62 dB a −26 dBFS) e o THD é o do gerador: o T5 de verdade precisa do filtro ou da fonte de baixa distorção.

### T6: vários canais (diafonia e atraso)

**Objetivo.** Quanto um canal vaza no outro, e se o intervalo de multiplexação entre canais é o esperado (importante para qualquer cálculo que combine tensão e corrente).

**T6a: diafonia.** Capture 2 canais (0 e 1) a 100 kS/s (50 kS/s cada). **Canal 1** (tensão) recebe um tom de 10 kHz com **20 Vpp** (−26 dBFS no pino, o máximo pelo divisor); **canal 0** (corrente) com a entrada em curto. Repita com **20 kHz**: com 2 canais a Nyquist de cada um é **25 kHz**, e um tom de 40 kHz aparece dobrado em 10 kHz (foi o que aconteceu em 19/10). Na varredura (0, 1, 0, 1, ...), o canal 0 é amostrado **logo depois** do 1, que é o pior caso para a "diafonia de memória". (O agressor no canal 0 não é possível: o resistor de 0,12 Ω da entrada de corrente curto-circuita o gerador. Só seria possível com acesso direto ao pino.) Para o pior caso global, capture 8 canais a 100 kS/s com o tom no canal 1 e os demais em curto, se as entradas forem acessíveis (o canal 2 é o amostrado logo depois do 1).

```bash
sudo ./ler_adc 100000 0,1 --faixa-adc 0:5.12 --blocos 2 -o T6a_10k_ch1.bin -t "T6a 10kHz ch1 agressor"
sudo ./ler_adc 100000 0,1 --faixa-adc 0:5.12 --blocos 2 -o T6a_20k_ch1.bin -t "T6a 20kHz ch1 agressor"
```

**T6b: atraso entre canais.** Precisa do **mesmo sinal** nos dois canais, com o mesmo condicionamento. Se a placa tiver dois canais equivalentes (dois divisores, ou dois pinos acessíveis), ligue-os em paralelo com um conector T de BNC, cabos do mesmo comprimento, a 100 kS/s, em 1, 5 e 10 kHz. Senão, use o teste **V–I** (opcional): gerador → resistor de 10,92 Ω → **N espiras** no SCT013 → retorno; a tensão **no resistor** vai para o divisor (canal 1) e a corrente é a do SCT013 (canal 0), com o MSO46 medindo a mesma tensão (TPP0500B) e a corrente (TCP0030A) ao mesmo tempo. A diferença entre o atraso visto pelo ADC e o do osciloscópio é o atraso da cadeia (acrescido da fase do SCT013, que o perfil de amplitude **não** corrige). O sinal da corrente é fraco (T10-0): use 1 kHz e 4 blocos, e só confie no resultado se o `snr_db` do canal 0 (corrente) passar de 30 dB. Na varredura, o canal 0 é convertido **antes** do 1 (1/taxa total, 10 µs a 100 kS/s): esse atraso de conversão é o que entra no `atraso_esperado_us`, somado ao das cadeias.

```bash
sudo ./ler_adc 100000 1,2 --faixa-adc 1:5.12,2:5.12 --blocos 4 -o T6b_1k.bin -t "T6b mesmo sinal 1kHz"   # dois canais de tensão em paralelo (como em 19/10)
sudo ./ler_adc 100000 0,1 --faixa-adc 0:5.12 --blocos 4 -o T6b_VI_1k.bin -t "T6b V-I 1kHz"                # ou o teste V-I
```

```fish
uv run scripts/medir_captura.py $DIA/T6*.bin --sem-correcao-sonda --csv $DIA/resultados.csv
```

(A diafonia é medida em volts no pino, então as faixas diferentes dos dois canais, lidas do cabeçalho, não atrapalham; o canal 0 em ±2,56 V tem menos ruído, e a diafonia mínima mensurável melhora na mesma medida.)

**Como ler.** A saída traz "Acoplamento entre canais no tom de ...": em T6a, `diafonia_db` do canal em curto; em T6b, `atraso_medido_us` contra `atraso_esperado_us`.

**Esperado.** Datasheet: isolamento entre canais de **110 dB** e diafonia de memória de **90 dB** (com agressor em sobrecarga de 2× o fundo de escala). Aqui o agressor está 26 dB abaixo do fundo de escala e o que a ferramenta mede é limitado pelo ruído por bin (~−110 dB): se o resultado estiver no piso, escreva "melhor que X dB". O atraso entre canais consecutivos deve ser **1/taxa total** (10 µs a 100 kS/s): é o que a PRU configura, e vale compensar no cálculo de potência (a 60 Hz isso é 0,22°; a 5 kHz, 18°; a 40 kHz, 144°).

**Para o relatório.** Tabela de diafonia (frequência × par de canais); tabela de atraso medido contra esperado.

**Executado em 19/10/2026** (firmware antigo; os dois canais em ±2,56 V; `--inicio 100`):

| Captura | Resultado | Leitura |
|---|---|---|
| T6a, 10 kHz no canal 1 (−15,5 dBFS na faixa de ±2,56 V), canal 0 em curto | Diafonia **−94,7 dB** (5,6 µV RMS no canal 0, ~37 dB acima do ruído por bin) | Dentro da diafonia de memória do datasheet (90 dB, com o agressor em sobrecarga). É o canal convertido logo depois do agressor, o pior caso |
| T6a, "40 kHz" | Tom em **10,0017 kHz** nos dois canais: o 40 kHz dobrou (Nyquist de 25 kHz com 2 canais); diafonia de −83,2 dB entre os tons dobrados | Não vale como ponto de 40 kHz. O comando passou a pedir 20 kHz |
| T6b, 1 kHz nos canais 1 e 2 em paralelo | Atraso **9,954 µs** contra 10,000 µs (−0,46 %, dentro de ±2 %); amplitude do canal 2 0,48 % acima da do canal 1 | O atraso é a multiplexação, como a PRU configura. A diferença de amplitude é do condicionamento de cada canal: confirme o que estava ligado ao canal 2 |
| T7b, 8 canais com o tom nos canais 1 e 2 | Canal 3 a −42 dB e canal 4 a −58 dB do tom; canais 5 a 7 sem tom | Entradas **abertas**, sem fonte que as segure: não é medida de diafonia, e o relatório não deve citá-la como tal |

O SINAD de 22 a 42 dB que a ferramenta imprime nessas capturas é o salto do firmware antigo na troca de buffer, e não ruído (T7).

### T7: integridade e limite de taxa

**Objetivo.** Provar que **nenhuma amostra é perdida ou duplicada** até 100 kS/s e sob carga na BeagleBone, que os dados chegam ao disco inteiros (requisito de desempenho do projeto), e **documentar onde está o limite real** e o que acontece acima dele.

**Sinal.** Senoide de 10 kHz com 20 Vpp (−26 dBFS no pino), estável (a continuidade se verifica pela fase do tom: um tom estável é essencial). Canal 1 (tensão).

**T7a: taxas até o limite recomendado.** 1 canal, **3 blocos** em cada taxa (31 s a 100 kS/s). Tem de ser mais de 1 bloco: o que se quer ver são as **trocas de buffer** da PRU, e uma captura de 1 bloco (10 s a 100 kS/s) não tem nenhuma; as de 19/10 eram assim.

```bash
for taxa in 50000 100000; do
  sudo ./ler_adc $taxa 1 --blocos 3 --faixa-adc 1:5.12 -o T7a_fs_$taxa.bin -t "T7a $taxa"
done
```

**T7b: dois canais.** 2 canais a 100 kS/s (50 kS/s por canal), `--blocos 3`, tom de 10 kHz no canal 1 (tensão) e o canal 0 em curto; e, se as entradas forem acessíveis, 8 canais a 100 kS/s (12,5 kS/s por canal) com `--blocos 8`: com 8 canais, 1 bloco dá só 131 072 amostras por canal, pouco para a continuidade (a ferramenta responde "não verificada").

**T7c: longa duração e deriva.** 10 minutos a 100 kS/s com o tom (≈ 120 MB; confira o espaço livre).

```bash
sudo ./ler_adc 100000 1 --duracao 10m -o T7c_10min.bin -t "T7c 10 min 100k"
```

```fish
for ini in (seq 0 6000000 54000000)
    uv run scripts/medir_captura.py $DIA/T7c_10min.bin --freq 10000 --inicio $ini --max-amostras 4000000 --rotulo "T7c ini $ini" --sem-correcao-sonda --csv $DIA/resultados.csv
end
```

**T7d: sob carga.** Repita o T7a a 100 kS/s **enquanto** outra janela copia um arquivo grande por `scp` e outra roda `top`. Mostra se o sistema de arquivos ou a CPU atrapalham a captura.

```fish
uv run scripts/medir_captura.py $DIA/T7[abcd]*.bin --freq 10000 --sem-correcao-sonda --inicio 100 --csv $DIA/resultados.csv
```

**Esperado.** Em cada captura: `continuidade : OK`, **0 eventos**, maior salto de fase **de poucos milésimos de amostra** (0,001 a 0,004 nas capturas de 19/10 sem troca de buffer, 0,01 a 0,04 µs), e a linha `trocas de buffer : OK -- N no trecho, salto mediano 0.00x amostra(s) (0.0x µs ...) contra 0.00x ... longe delas`: o salto nas trocas igual ao dos outros segmentos. O critério de 0,5 amostra **do canal** não basta sozinho: o salto de 7 µs do firmware antigo vale 0,7 amostra com 1 canal a 100 kS/s, mas 0,35 com 2 canais e 0,09 com 8. É a linha das trocas que o pega em qualquer nº de canais (nas capturas de 19/10: `DESTOAM -- ... 6.96 µs ... contra 0.0229 µs`). Tamanho do arquivo igual ao do cabeçalho (a ferramenta avisa se não for); amplitude do tom varia menos de ~0,1% entre segmentos. No T7c, o tom pode derivar um pouco pelo gerador: compare com a leitura do osciloscópio no início e no fim.

**Passou se:** zero eventos e `trocas de buffer : OK` em todas as capturas de até 100 kS/s, inclusive T7b e T7d, e o `ler_adc` termina com `Integridade  tudo certo: 0 amostras atrasadas, 0 buffers sobrescritos, 0 quadros com ruído no SDO`. Um evento = anote em qual taxa, que amostra (`perto da amostra N`) e olhe a saída do terminal do `ler_adc` e o `dmesg` daquele instante.

**Executado em 19/10/2026, com o firmware anterior a out/2026** (canal 1, tom de 10 kHz, `--inicio 100`):

| Captura | Blocos | Maior salto | Leitura |
|---|---|---|---|
| T7a, 50 e 100 kS/s, 1 canal | 1 | 0,003 a 0,004 amostra | OK, mas sem nenhuma troca de buffer dentro da captura |
| T7b, 50 e 100 kS/s, 2 canais | 1 | 0,001 a 0,002 amostra | Idem |
| T7b, 8 canais | 1 | não verificada | Curta demais por canal |
| T4, 110 e 125 kS/s; T6a; T6b | 2 a 4 | **0,77 e 0,87**; 0,35 com 2 canais | Salto em toda troca de buffer |
| **T7c, 10 min a 100 kS/s** | 58 | **+0,697 amostra (6,97 µs) em todas as 57 trocas**, desvio de ±0,002 | O defeito do firmware antigo (abaixo) |

* **O defeito:** o contador de ciclos da PRU era zerado a cada troca de buffer **depois** da transação da última amostra, e a primeira amostra do bloco seguinte saía uma transação (~1 394 ciclos, 6,97 µs) atrasada. O salto, em amostras, cresce com a taxa (0,697 a 100 kS/s, 0,77 a 110 kS/s, 0,87 a 125 kS/s): é um tempo fixo. Nenhuma amostra se perdeu; a grade de tempo é que escorregou. O `medir_captura.py` o aponta ("numa troca de buffer da PRU"). A correção (out/2026) está no [Marco 13](report-notes.md#marco-13--revisão-do-firmware-grade-de-tempo-e-integridade-da-captura) das notas.
* **Dentro de cada bloco, o sistema é estável:** em 11 janelas de 1 bloco espalhadas pelos 10 min, o tom ficou em 9 999,5690 a 9 999,5699 Hz (0,09 ppm) e a amplitude em 0,304809 a 0,304836 V RMS (0,009 %).
* **A refazer, com o firmware novo** (`./setup.sh`): T7a e T7b com ≥ 3 blocos e o T7c. O maior salto tem de cair para os milésimos em todas as trocas, e o `ler_adc` tem de terminar com a linha `Integridade  tudo certo`. É a validação em hardware da correção (o simulador já confere a lógica).

#### T7e: onde está o limite de taxa

**Objetivo.** Saber **até onde** vai a taxa real e **qual parte** do projeto é o gargalo (a PRU/SPI, o ADC ou o lado ARM), em vez de supor. **Ordem:** o método 2 (osciloscópio, 10 min), o método 1 com as esperas padrão, o **método 4** (a busca das esperas mínimas e do teto: é ele que decide a taxa de trabalho) e o método 3 só se aparecerem buffers sobrescritos. **Atalho:** o `firmware/coleta/campanha.sh` faz os métodos 1 e 4 (e a diafonia e o ruído em curto de cada conjunto) de uma vez, sem decisões no meio; a escolha sai da análise das capturas ([etapas 4 e 5 do passo a passo](#passo-a-passo-da-próxima-ida-firmware-novo-e-taxa-máxima)). São os itens F2 e F3 de [`improvement-proposals.md`](improvement-proposals.md#f2--medir-até-onde-as-esperas-do-cs-podem-cair), medidos em bancada.

**Hipótese a testar** (confirmada na leitura do firmware e no simulador em out/2026; falta a medida no CS). O ADS8688 precisa só de ~2 µs por amostra (500 kS/s), mas a PRU gasta bem mais: pela contagem estática do `spi_core.asm` (±10%), 32 bits de SCLK de ~16 a 19 ciclos cada (≈ 2,9 µs) mais os três laços de atraso do CS (200 + 100 + 100 iterações de 2 ciclos = 800 ciclos = **4,0 µs**) dão **~7 µs por quadro**, ou seja, ~140 kS/s no papel; o limite que você observou (130 kS/s) está nessa faixa. Executar o próprio `spi_core.asm` num simulador de PRU (`tests/apoio/pru_sim.py`, 1 ciclo por instrução, sem hardware) deu o mesmo resultado: **1 395 ciclos = 6,98 µs por quadro (~143 kS/s)** no firmware de out/2026, dos quais **800 ciclos (57 %) são os três laços de atraso do CS** (em geral, 595 + 2 × (S + H + A) ciclos; ver o método 4). É um teto de papel (acessos à memória externa podem somar ciclos): só o osciloscópio (método 2) confirma. Os mínimos do datasheet são 30/10/30 ns (tSU_CSCK, tD_CKCS, tPH_CS); reduza só pelo método 4, medindo. Se for isso, a taxa **real** satura entre 130 e 145 kS/s, **sem perder amostra**, qualquer que seja a taxa pedida, e o firmware de out/2026 conta as **amostras atrasadas** a cada captura. O lado ARM é improvável (130 kS/s = 260 kB/s; cada buffer de 2 MB demora ~8 s para encher).

**Método 1: pelo tom.** 3 blocos em cada taxa pedida (para ter a taxa medida pelo ARM e trocas de buffer dentro do
arquivo; ~20 a 30 s cada), com a senoide de 10,000 kHz do T4 (anote a leitura do contador):

```bash
for taxa in 100000 110000 120000 125000 130000 135000 140000 150000 200000 250000 500000; do
  sudo ./ler_adc $taxa 1 --blocos 3 --faixa-adc 1:5.12 -o T7e_fs_$taxa.bin -t "T7e fs $taxa" 2>&1 | tee -a T7e_saida_ler_adc.txt
done
grep -E "Integridade|Taxa real" T7e_saida_ler_adc.txt     # uma linha de cada por taxa, na ordem do laço
```

```fish
for taxa in 100000 110000 120000 125000 130000 135000 140000 150000 200000 250000 500000
    uv run scripts/medir_captura.py $DIA/T7e_fs_$taxa.bin --referencia-freq 10000.02 --sem-correcao-sonda --rotulo "T7e fs $taxa" --csv $DIA/resultados.csv
end
```

(sem `--freq`: o tom pode aparecer deslocado quando a taxa real é menor que a pedida; a ferramenta usa o maior pico.) Calcule **`fs_real = fs_pedida × 10000,02 ÷ freq_tom_hz`** (equivale a `fs_pedida ÷ (1 + erro_freq_ppm × 10⁻⁶)`).

**Método 2: pelo CS no osciloscópio (10 min, sem tocar no firmware).** Ponta do MSO46 no **CS** do ADS8688 (e, num segundo canal, no **SCLK**), terra curto, gatilho na borda de descida do CS. Para cada taxa pedida, meça o **período** do CS e a **largura** do nível baixo. A 100 kS/s o período é de 10,00 µs; a 130 kS/s, de 7,69 µs. Se, ao pedir 200 ou 500 kS/s, o período **para de diminuir** perto de ~7 a 8 µs, o limite é o quadro da PRU: anote quanto dura cada parte (CS baixo ≈ 2 µs de setup + ~2,9 µs de 32 bits de SCLK + 1 µs de hold; CS alto ≥ 1 µs). O ADC aguentaria um quadro de ~2 µs: pelo datasheet, a amostra é tomada na borda de descida do CS, a conversão leva até 850 ns (tCONV) e a aquisição pede pelo menos 1,15 µs (tACQ) antes da próxima borda de descida, com SCLK de até 17 MHz.

**Método 4: buscar o extremo das esperas do CS (firmware de out/2026).** É o teste que decide a taxa de trabalho. As
três esperas de cada amostra são dadas ao `ler_adc` em `--atraso-cs S,H,A`, em iterações de 10 ns:

* **S (setup):** do CS descer ao 1º clock (datasheet: tSU_CSCK ≥ 30 ns);
* **H (hold):** do último clock ao CS subir (tD_CKCS ≥ 10 ns);
* **A (alto):** o CS em nível alto entre duas amostras (tPH_CS ≥ 30 ns).

O padrão `200,100,100` (2/1/1 µs) foi calibrado empiricamente, na época dos jumpers longos. O piso do datasheet é
**`3,1,3`** (30/10/30 ns, tabela 7.6): abaixo dele o ADC trabalha fora da especificação, mesmo que pareça funcionar,
e a busca não desce além. A conversão (≤ 850 ns) não limita: ela termina durante os 16 bits de comando (1,6 µs),
qualquer que seja o setup.

**Quanto cada conjunto rende.** Pelo simulador da PRU, o quadro mínimo é de **595 + 2 × (S + H + A) ciclos** de 5 ns.
Os 595 ciclos fixos (~3 µs) são os 32 clocks do SPI feitos em software, e por isso nenhuma espera passa de ~330 kS/s
(para ir além, F3: SCLK mais rápido). A última coluna deixa ≥ 10 % de folga, porque o simulador conta 1 ciclo por
instrução e o acesso real à DDR pode custar mais:

| `--atraso-cs` | Quadro mínimo | Taxa máxima (papel) | Maior taxa exata com ≥ 10 % de folga |
|---|---|---|---|
| `200,100,100` (padrão) | 1 395 ciclos = 6,98 µs | 143 kS/s | 125 kS/s |
| `100,50,50` | 995 ciclos = 4,98 µs | 201 kS/s | 160 kS/s |
| `50,25,25` | 795 ciclos = 3,98 µs | 252 kS/s | 200 kS/s |
| `20,10,10` | 675 ciclos = 3,38 µs | 296 kS/s | 250 kS/s |
| `10,5,5` | 635 ciclos = 3,18 µs | 315 kS/s | 250 kS/s |
| `6,2,6` | 623 ciclos = 3,12 µs | 321 kS/s | 250 kS/s |
| `3,1,3` (piso do datasheet) | 609 ciclos = 3,05 µs | 328 kS/s | 250 kS/s |

Ou seja: 250 kS/s é o teto prático com o SPI atual, e já `20,10,10` chega lá. A busca diz se o hardware aguenta.

**Sinal:** o tom de 10,000 kHz do T4 (20 Vpp, canal 1, contador do osciloscópio anotado). Todas as capturas com
`--blocos 3`, para ter a taxa medida pelo ARM e trocas de buffer dentro do arquivo.

*Passo 1: a qualidade contra as esperas, a 100 kS/s.* A 100 kS/s todos os conjuntos cabem no período, então só a
qualidade pode mudar. Aqui só o S e o H mudam o quadro de verdade: depois do A, a PRU espera a próxima amostra com o
CS alto, e a 100 kS/s ele fica alto por mais de 4 µs, qualquer que seja o A. O A é posto à prova no passo 4, quando o
quadro enche o período. Na BeagleBone:

```bash
for cs in 200,100,100 100,50,50 50,25,25 20,10,10 10,5,5 6,2,6 3,1,3; do
  sudo ./ler_adc 100000 1 --blocos 3 --atraso-cs $cs --faixa-adc 1:5.12 -o T7e_cs_${cs//,/_}.bin -t "T7e cs $cs 100k"
done 2>&1 | tee T7e_passo1.txt
grep -E "Integridade|Taxa real" T7e_passo1.txt     # uma linha de cada por captura, na ordem do laço
```

No computador:

```fish
uv run scripts/medir_captura.py $DIA/T7e_cs_*.bin --freq 10000 --sem-correcao-sonda --inicio 100 --csv $DIA/T7e_cs.csv
```

Com várias capturas, o `medir_captura.py` termina com uma **tabela-resumo**, uma linha por captura: tom, amplitude,
SINAD, SNR, THD, ruído em LSB, DC e maior salto, lado a lado. É nela que se comparam os conjuntos.

Um conjunto **passa** se, comparado com o `200,100,100`:

* o `ler_adc` termina com `Integridade  tudo certo: 0 amostras atrasadas, 0 buffers sobrescritos, 0 quadros com
  ruído no SDO` (o ruído no SDO é o primeiro sinal de clock ou dado chegando fora de hora);
* a amplitude do tom fica igual em ±0,02 %, e a frequência em ±0,1 ppm (o gerador sozinho deriva ~0,09 ppm em 10 min;
  uma amostra fora de hora apareceria nos contadores do `ler_adc`, não só na frequência);
* SINAD e SNR ficam em ±0,5 dB, THD em ±1 dB, densidade de ruído em ±5 % e DC (`media`) em ±0,1 mV;
* a continuidade fica nos milésimos de amostra.

Para pegar erro de bit que um tom pode esconder, repita os dois menores conjuntos que passaram com a **entrada em
curto**: o ruído e o pico a pico têm de ser os do T1 na mesma faixa (±2,56 V: 58 µV RMS, 0,74 LSB).

*Passo 2 (só se algum conjunto falhar): qual espera importa.* Volte ao último conjunto bom, fixe duas esperas nele e
baixe só a terceira, uma de cada vez (por exemplo, se `10,5,5` passa e `6,2,6` falha: `6,5,5`, depois `10,2,5`, depois
`10,5,6`). Assim se sabe qual tempo o hardware precisa de verdade (o isolador ADuM3150 atrasa os sinais nos dois
sentidos) e qual pode ir ao piso.

*Passo 3: escolher as esperas de trabalho.* Use o **dobro** do menor conjunto que passou em tudo, em iterações, e
nunca menos que `6,2,6` (o dobro do piso). É a margem para temperatura, cabos e outro exemplar da placa. Exemplos:
`3,1,3` passou → `6,2,6`; `10,5,5` foi o último bom → `20,10,10`.

*Passo 4: o teto com as esperas escolhidas.* Suba pelas taxas exatas (fato 6). A de 312,5 kS/s deve falhar e mostra
onde está a borda:

```bash
CS=20,10,10    # as escolhidas no passo 3
for taxa in 125000 160000 200000 250000 312500; do
  sudo ./ler_adc $taxa 1 --blocos 3 --atraso-cs $CS --faixa-adc 1:5.12 -o T7e_teto_${taxa}.bin -t "T7e teto $taxa cs $CS"
done 2>&1 | tee T7e_passo4.txt
grep -E "Integridade|Taxa real" T7e_passo4.txt
```

```fish
uv run scripts/medir_captura.py $DIA/T7e_teto_*.bin --referencia-freq 10000.02 --sem-correcao-sonda --inicio 100 --csv $DIA/T7e_teto.csv
```

(sem `--freq`: se a PRU não alcançar a taxa, o tom aparece deslocado.) Uma taxa **passa** com:

* `0 amostra(s) atrasada(s)`;
* `Taxa medida` igual à pedida (sem o aviso "DIFERENTE da pedida");
* `erro_freq_ppm` igual ao das taxas exatas do T4 (o mesmo erro de cristal);
* SINAD e ruído iguais aos do passo 1.

A maior taxa que passa é o **teto medido**. A de trabalho é a maior que passa com ≥ 10 % de folga (a tabela acima).
Se uma taxa que **cabe** no quadro (pela tabela) falhar sem amostras atrasadas, com ruído no SDO ou SINAD pior, o
suspeito é o A, que a 100 kS/s não foi testado: repita essa taxa com o A dobrado (ex.: `20,10,20`).

*Passo 5: confirmar no osciloscópio* (método 2), com as esperas escolhidas e a taxa de trabalho. O período do CS tem
de ser 1/taxa; o CS baixo, (566 + 2 × (S + H)) × 5 ns (5,83 µs no padrão; 3,13 µs com `20,10,10`); o resto do
período é o CS alto. Fotografe a tela, para a anatomia do quadro no relatório.

*Passo 6: usar.* Até virarem o padrão do firmware (`ATRASO_CS_*_PADRAO` em `firmware/memoria_pru.h`, junto com os
testes que fixam o padrão), passe `--atraso-cs` **em toda captura** na taxa nova, inclusive no
`coletar.sh sonda --atraso-cs S,H,A`, que o repassa ao `ler_adc` e confere no cabeçalho de cada captura. O que
refazer a partir daí está em [O que refazer com o firmware de out/2026](#o-que-refazer-com-o-firmware-de-out2026).

**Método 3: separar o lado ARM.** Repita o ponto de 130 kS/s (e o de 100 kS/s) (a) gravando em disco, (b) gravando em RAM (`-o /dev/shm/T7e_ram.bin`, 2,6 MB) e (c) com o disco ocupado (`scp` grande em outra janela). Se só (c) gerar eventos de continuidade, o gargalo é de I/O do ARM; se (a), (b) e (c) derem o mesmo, não é o ARM.

**Como ler.**

| Observação | Gargalo provável | Melhoria (ver `improvement-proposals.md`) |
|---|---|---|
| `fs_real` **satura** (130 a 145 kS/s) e o período do CS para de diminuir; continuidade OK; o `ler_adc` acusa amostras atrasadas | Tempo fixo do quadro da PRU (atrasos do CS e bits do SPI) | F2 (atrasos do CS, método 4) e F3 (SPI) |
| `fs_real` = pedida, mas o `ler_adc` acusa buffers sobrescritos, mais com disco ocupado | Escrita/CPU do ARM | R1 (cartão/disco) e F6 |
| `fs_real` = pedida, sem eventos, mas ruído sobe com a taxa | Acoplamento digital-analógico ou tempo de aquisição do ADC | H1, H2 |

**Anote.** Para cada taxa: `fs_real`, eventos, tudo o que o `ler_adc` escreveu no terminal (`T7e_saida_ler_adc.txt`) e o `dmesg`; a taxa a partir da qual o resultado deixa de ser confiável.

**Para o relatório.** Figura: `fs_real` × taxa pedida (a "joelheira" no limite); tabela de eventos por taxa e por condição de carga; o período do CS e a anatomia do quadro; a conclusão sobre o gargalo e a taxa que seria necessária (≥ 300 kS/s) para cobrir a banda até 150 kHz.

**Executado em 21/10/2026** (firmware v0.6-11, `firmware/coleta/campanha.sh`, 101 capturas com o tom de 10 kHz em
±2,56 V; `$DADOS/lab/2026-10-21/T7e_2026-10-21_1731/`):

* **Integridade:** 0 quadros com ruído no SDO e 0 buffers sobrescritos em todas as capturas; amostras atrasadas só
  acima do teto de cada conjunto.
* **O teto de cada conjunto** (taxa medida pelo ARM) fica ~0,6 % abaixo do simulador (a escrita na DDR):

| `--atraso-cs` | Teto medido | Simulador |
|---|---|---|
| `200,100,100` (padrão) | 142,8 kS/s | 143,3 kS/s |
| `100,50,50` | 199,8 kS/s | 201 kS/s |
| `50,25,25` | 250,0 kS/s | 252 kS/s |
| `20,10,10` | 294,5 kS/s | 296 kS/s |
| `10,5,5` | 313 kS/s | 315 kS/s |
| `6,2,6` | 319 kS/s (1 amostra atrasada a 312,5) | 321 kS/s |
| `3,1,3` (piso do datasheet) | 326 kS/s | 328 kS/s |

* **A qualidade não depende das esperas** (medida antes de 10,7 s, por causa do defeito abaixo): em todos os
  conjuntos, até `3,1,3` e até 250 kS/s, SINAD de 62,1 a 63,7 dB, THD de −71,6 a −72,0 dB, ruído com o tom de 2,4 a
  2,9 LSB, amplitude em ±0,02 % e DC em ±0,05 mV; com a entrada em curto, 0,74 a 0,76 LSB (o mesmo do T1); com 2
  canais a 250 kS/s, diafonia de −94,1 a −95,1 dB (o mesmo de 19/10). As diferenças seguem a hora da captura (a deriva
  do gerador), não as esperas.
* **A correção do salto de 7 µs funciona:** nas trocas de buffer, o salto ficou em 0,0003 a 0,06 µs (era 6,97 µs).
* **Defeito novo, do firmware de out/2026:** a cada 2^31 ciclos da PRU (10,74 s desde o começo da captura), a grade
  atrasava de 5 a 13 µs de uma vez (~1 quadro mais o que já tinha passado de 2^31), sem amostra atrasada nos
  contadores. Numa captura de 31 s, isso derrubava o SINAD de 63 para 24 dB. Causa: com a PRU rodando, uma escrita no
  contador de ciclos o **zera**, e o rebase escrevia `CYCLE − 2^31`. Corrigido em 21/10 (o rebase zera o contador e
  recua o instante da próxima amostra o mesmo tanto); o simulador passou a zerar o contador em toda escrita, e o
  `medir_captura.py` reconhece o degrau ("cai em múltiplos de 10,74 s"). **Falta validar no hardware:** no computador,
  `scripts/BeagleBone_Setup.sh enviar --setup`; na BeagleBone, com o tom, `./coletar.sh bancada --validar` (~12 min, numa
  pasta nova: não precisa da varredura anterior). Ele recusa rodar se o firmware na PRU não for o corrigido.
* **Decisão:** esperas de trabalho **`6,2,6`** (60/20/60 ns, o dobro do piso do datasheet, que passou em tudo);
  taxa de trabalho **250 kS/s** (o quadro de 3,12 µs deixa 22 % de folga no período de 4 µs; a 312,5 kS/s a folga é de
  2,7 %, e já houve 1 amostra atrasada).

#### T7f: o período entre amostras (a grade de tempo)

**Objetivo.** Confirmar que o período entre amostras é constante: que cada amostra sai no instante exato da grade de
200 MHz ÷ ticks, sem jitter e sem degraus nas trocas de buffer e nos rebases do contador da PRU.

**Por que agora.** A análise das capturas de 21/10 com o `medir_captura.py` (a medida do jitter, nova) mostrou
**~8,5 ns rms de jitter de amostragem** em todas elas, a 100, 250 e 312,5 kS/s e com qualquer espera do CS. A causa
provável era a espera da PRU: ela sondava o contador de ciclos e soltava a amostra na 1ª leitura depois do
instante, ou seja, de 0 a ~6 ciclos (30 ns) depois, ao acaso (uniforme em 30 ns = 8,7 ns rms). Num tom de 10 kHz a
~1/6 do fundo de escala, esse jitter **triplica o ruído** (2,46 LSB contra 0,78 LSB onde o tom é plano, o ruído do
ADC) e limita o SNR a ~64 dB. Num componente de 150 kHz, o jitter limita a ~42 dB a relação entre ele e o próprio
ruído de fase. Nas trocas de buffer, o degrau já era de só +0,3 ns (±0,1 ns de incerteza): a correção de 21/10
tinha resolvido o salto de 7 µs.

**O firmware de 22/10/2026 (protocolo 2) corrige a grade de tempo:**

* **Espera de precisão:** a sondagem só vai até faltarem 255 ciclos. Daí, a PRU espera exatamente os ciclos que
  faltam, num laço de duração conhecida, e o CS desce sempre no mesmo ciclo depois do instante da grade.
* **Folga medida:** a PRU guarda a **menor folga** da captura, quantos ciclos sobravam quando ela terminou o
  trabalho da amostra anterior (DDR, troca de buffer, rebase). Folga > 0 e nenhuma amostra atrasada provam que
  **toda** amostra saiu no ciclo exato. O `ler_adc` imprime a folga (linha `Grade`: `folga mínima ...`) e a
  grava no cabeçalho v6.
* **Rebase autocalibrado:** o recuo da grade no rebase do contador usava uma constante chutada (2 ciclos). Agora a
  PRU mede, antes da 1ª amostra, a latência das leituras e da escrita do contador.
* **Versão do protocolo:** o `ler_adc` recusa a captura se o firmware carregado na PRU não for o dele.

No simulador, com latências de memória hipotéticas e escritas na DDR que demoram, todo intervalo entre descidas do
CS é exatamente o período, ao ciclo (`tests/firmware/test_pru_asm.py`).

**Como.** `./coletar.sh bancada --grade` ([passo a passo](#passo-a-passo-da-próxima-ida-a-grade-de-tempo-t7f)), com o
tom de 10 kHz de 21/10. Depois, no computador:

```fish
python scripts/medir_captura.py $DIA/T7f_*/G_*.bin $DIA/T7f_*/H_*.bin $DIA/T7f_*/K_*.bin --max-amostras 100000000 --csv $DIA/T7f.csv
```

Cada canal ganha duas linhas: `jitter de amostragem` (ns rms) e `degraus de tempo` (a mediana do degrau nas trocas
de buffer e nos rebases, em ns, e a dispersão "longe deles", que é a escala do nada aconteceu). A linha
`Grade de tempo (PRU)` vem do cabeçalho.

**Critérios.**

| O que | Aceita | Antes (21/10) |
|---|---|---|
| Folga mínima da PRU a 312,5 kS/s | > 0 em toda captura, nenhuma amostra atrasada | não medida |
| Jitter de amostragem (tom de 10 kHz) | < 1 ns; o que sobrar é do gerador e do ADC | 8,5 ns |
| Degrau nas trocas e nos rebases | dentro de 3× a dispersão "longe deles" | +0,3 ns (trocas); +4,8 a 6,6 µs (rebases, corrigido em 21/10) |
| Ruído com o tom (10 kHz, ±2,56 V) | perto do ruído onde o tom é plano (~0,8 LSB) | 2,46 LSB |
| Folga com o ARM ocupado (parte H) | > 0 | — |
| Teto com período constante (parte J) | = 200 MHz ÷ (640 − folga); a 1ª amostra atrasada aparece exatamente ali | 326 kS/s (sem grade exata) |

**Se o jitter não cair** (continuar perto de 8 ns com a folga > 0), ele não é da PRU: é do gerador ou do
caminho do CS. O osciloscópio separa os dois (etapa 4 do passo a passo).

**Para o relatório.** A tabela acima, antes e depois. O ruído e o SNR do tom de 10 kHz antes e depois, que é o
efeito visível da correção. A folga e o teto com período constante. É a evidência de que "o instrumento amostra numa
grade de tempo exata", que vale tanto quanto a integridade das amostras para medir supraharmônicos.

**Executado em 22/10/2026** (firmware `v0.7-1-gb2f9078`, protocolo 2; `./coletar.sh bancada --grade`, 46 capturas com o
tom de 10 kHz em ±2,56 V; `$DADOS/lab/2026-10-22/T7f_2026-10-22_0435/`). O firmware compilou no `clpru` de primeira.

| O que | Medido | Antes (21/10) |
|---|---|---|
| Amostras atrasadas a 312,5 kS/s | **0** em 60 s, 5 min, 60 s com o ARM ocupado e 60 s com 2 canais | — |
| Folga mínima a 312,5 kS/s | **3 a 5 ciclos** (15 a 25 ns); o simulador dava 25 | não medida |
| Jitter de amostragem | **0,00 ns** (abaixo do piso de ~0,3 ns do método), em todas as capturas | 8,5 ns |
| Degrau nas trocas de buffer (5 min) | 89 trocas: −0,03 ± 0,03 ns (o pior, +0,8 ns) | +0,3 ns |
| Degrau nos rebases do contador (5 min) | 28 rebases: −0,04 ± 0,07 ns (o pior, +0,8 ns); a PRU mediu 7 ciclos entre as leituras (o simulador, 2) | +4,8 a +6,6 µs (o defeito corrigido em 21/10) |
| Ruído com o tom, fora de ±50 Hz do tom e dos harmônicos | **0,77 LSB** = o ruído do ADC em curto | 2,23 LSB |
| SNR / SINAD (10 s, como em 21/10) | 69,4 / 67,4 dB (6,7 s: 71,2 / 68,6 dB) | 64,0 / 63,4 dB |
| Diafonia, 2 canais a 312,5 kS/s | −97,3 dB | −94 a −95 dB (250 kS/s) |

* **O jitter era da PRU** e sumiu: a espera de precisão funciona. Um degrau na PRU só pode valer múltiplos de 5 ns
  (1 ciclo): todos os medidos ficaram abaixo de 1,6 ns, ou seja, **zero ciclos** em toda troca e todo rebase.
* **O que sobra no SINAD é do gerador:** o ruído a menos de 5 Hz do tom (o ruído de fase dele, ±0,7 a 1 Hz a −72 a
  −80 dBc) e a THD de −72 dB. Por isso uma FFT de 60 s dá SINAD menor (~60 dB) que uma de 10 s: ela resolve o ruído
  de fase do gerador. Fora dele, o ruído é o do ADC.
* **O teto com período constante (parte J, 1 troca por captura):** nenhuma atrasada até 635 ticks (314,96 kS/s); de
  634 a 620 ticks (315,5 a 322,6 kS/s), 1 ou 2 amostras atrasadas por captura, de 1 a 13 ciclos: as **trocas de
  buffer**; de 619 ticks em diante, também as amostras comuns; a partir de 610 ticks (327,9 kS/s), todas (o laço
  sem espera, ~326 a 328 kS/s, como em 21/10). Na PRU de verdade, o quadro comum leva ~620 ciclos e o da troca de
  buffer, ~636: ~18 ciclos a mais que no simulador (os acessos à memória: leitura e escrita no bloco de controle
  levam 7 ciclos, contra 2).
* **Decisão:** 312,5 kS/s fica como padrão: toda amostra no ciclo exato, também com o ARM ocupado (a carga custou 1
  ciclo de folga). Mas a margem é pequena (3 ciclos). Melhoria no firmware, a validar com a mesma `--grade`: tirar
  da troca de buffer o que pode esperar a amostra seguinte e a espera mínima de CS alto do caminho em dia (ela só
  importa quando uma amostra sai atrasada, emendada na anterior).

**Para o relatório (geral do T7).** Tabela taxa × canais × duração × nº de eventos × maior salto. É a evidência do requisito de "não corromper os dados medidos".

### T8: aliasing

**Objetivo.** Quanto de um sinal **acima** de Nyquist dobra para dentro da banda, dado o anti-aliasing embutido (e fraco) do ADC.

**Sinal.** Senoides de **20 Vpp** (a amplitude máxima do gerador) em frequências **acima** de Nyquist a **100 kS/s** (Nyquist 50 kHz): 60, 75, 90, 120 e 130 kHz. Cada uma aparece em `|f − k × 100 kHz|`: 40, 25, 10, 20 e 30 kHz. Leia no osciloscópio o RMS real de cada tom na entrada do divisor (o gerador cai de amplitude em alta frequência).

```bash
sudo ./ler_adc 100000 1 --blocos 2 -o T8_f120k.bin -t "T8 120kHz alias 20k"
```

```fish
uv run scripts/medir_captura.py $DIA/T8_f120k.bin --freq 20000 --referencia-rms 7.07 --sem-correcao-sonda --ganho $GV --csv $DIA/resultados.csv
```

(`--freq` é a frequência **onde o tom aparece** depois do dobramento; `--referencia-rms` é a leitura do osciloscópio do tom real de 120 kHz, na entrada do divisor.)

**Esperado.** `erro_amplitude_pct` entre −87% e −99%, segundo a atenuação do filtro de 15 kHz na frequência **real** do tom (estimativa entre dois polos reais e Butterworth):

| Frequência real | Aparece em | Atenuação esperada | Resíduo na banda |
|---|---|---|---|
| 60 kHz | 40 kHz | −18 a −24 dB | 12 a 8% |
| 75 kHz | 25 kHz | −21 a −28 dB | 9 a 4% |
| 90 kHz | 10 kHz | −24 a −31 dB | 6 a 3% |
| 120 kHz | 20 kHz | −29 a −36 dB | 3,5 a 1,5% |
| 130 kHz | 30 kHz | −30 a −38 dB | 3 a 1,3% |

Ou seja, **de 1 a 12% do sinal de entrada aparece como um falso tom na banda**, e a **correção de perfil piora**: ela amplifica o falso tom pelo ganho da frequência aparente. Um conversor chaveado em 120 kHz com 1 V de ondulação deixaria ~30 mV de "supraharmônico" em 20 kHz.

**Para o relatório.** Tabela: frequência real × frequência aparente × rejeição (dB). A conclusão de projeto: com no máximo 100 kS/s e o filtro de 15 kHz, as emissões de 50 a 150 kHz **não** podem ser medidas nem separadas das de 0 a 50 kHz: é preciso (a) uma taxa maior, depois de resolvido o gargalo (T7e), ou (b) um filtro anti-aliasing externo mais forte.

### T9: sinais de espectro conhecido

**Objetivo.** Conferir o **pipeline** de supraharmônicos (FFT, Welch, picos, correção) contra espectros que se sabe calcular de antemão. Capture todos a 100 kS/s, 1 canal (canal 1, com `--ganho $GV` e o perfil `cadeia_tensao` do T3), e compare com a teoria e com o osciloscópio. **Cuidado com o aliasing:** acima de 50 kHz tudo dobra (T8), então a comparação vai só até ~30 kHz.

**T9a: onda quadrada.** **2 kHz**, 50% de ciclo, 20 Vpp (10 V de pico no gerador, sem offset). Os harmônicos ímpares têm amplitude de pico `4A/(nπ)`: −9,54 dBc (3ª, 6 kHz), −13,98 (5ª, 10 kHz), −16,90 (7ª, 14 kHz), −19,08 (9ª, 18 kHz), −20,83 (11ª, 22 kHz), −22,28 (13ª, 26 kHz), −23,52 dBc (15ª, 30 kHz). Além da 15ª, os harmônicos de 17ª a 25ª (34 a 50 kHz) ficam contaminados pelos harmônicos acima de Nyquist que dobram (a 100 kS/s, a 35ª, de 70 kHz, cai em 30 kHz, por exemplo): a conta mostra um erro de até ±0,7 dB na 15ª e menos de 0,2 dB até a 9ª. Um ciclo de trabalho fora de 50% (o gerador tem ~1% de erro) cria harmônicos pares: use isso como teste.

```bash
sudo ./ler_adc 100000 1 --blocos 4 -o T9a_quadrada_2k.bin -t "T9a quadrada 2k" --grandeza 1:tensao --sonda 1:cadeia_tensao
```

```fish
# sem correção da cadeia (o que o ADC "vê") e com a correção do perfil do T3
uv run scripts/medir_captura.py $DIA/T9a_quadrada_2k.bin --freq 2000 --harmonicos 15 --sem-correcao-sonda --ganho $GV --rotulo "T9a sem correcao" --csv $DIA/resultados.csv
uv run scripts/medir_captura.py $DIA/T9a_quadrada_2k.bin --freq 2000 --harmonicos 15 --ganho $GV --rotulo "T9a com perfil" --csv $DIA/resultados.csv
uv run scripts/adc_tool.py $DIA/T9a_quadrada_2k.bin --welch --picos -70 --filtro-passa-alta 500 --ganho $GV -o $DIA/fig_T9a.png
```

**Esperado.** Sem correção, os harmônicos altos saem **bem abaixo** da teoria (o filtro: a 15ª, em 30 kHz, ~−9 a −12 dB abaixo do que seria). Com o perfil do T3, os níveis relativos devem bater com a teoria em ~1 dB até a 15ª harmônica (30 kHz). É a demonstração mais convincente de que o perfil funciona. Compare com a FFT do osciloscópio (mesma janela de tempo).

**T9b: dois tons e resolução.** 20,0 kHz e 20,3 kHz, mesma amplitude, somadas pela função *Combine* do SDG1032X (CH1 + CH2) ou com dois resistores de 1 kΩ (cada tom fica com metade da amplitude do gerador). Com o gerador a 20 Vpp em cada canal e a soma resistiva, saem 5 V de pico por tom no nó (0,26 V no pino, −32 dBFS). O Welch com `--resolucao-welch 200` não separa; com `--resolucao-welch 50` separa. Mede o limite de resolução do método. Produtos de intermodulação (19,7 e 20,6 kHz) mostram a linearidade.

**T9c: fundamental forte e supraharmônicos fracos.** O caso real: **60 Hz** a ~9 V de pico no gerador (18 Vpp; 0,47 V no pino) somado a 9 kHz em −60 dBc (9 mV de pico), 25 kHz em −50 dBc (28 mV) e 40 kHz em −40 dBc (90 mV). Gerador arbitrário de 2 canais ou dois geradores com somador resistivo. Os tons fracos têm 1,5 a 15 LSB de pico no pino (9 a 90 mV de pico na entrada do divisor, onde 1 LSB vale 6 mV): só aparecem na FFT porque o ganho de processamento deixa o ruído por bin em ~7 µV na entrada. **Meça cada fonte sozinha** no osciloscópio (em amplitude maior) para saber os níveis reais; depois some. O DAC do gerador tem 14 bits (1,2 mV de passo em 20 Vpp): confira que a soma não distorce.

```fish
uv run scripts/adc_tool.py $DIA/T9c.bin --welch --janela hann --filtro-passa-alta 2000 --picos -100 --ganho $GV -o $DIA/fig_T9c_welch.png
uv run scripts/adc_tool.py $DIA/T9c.bin --fft --janela hann --ganho $GV -o $DIA/fig_T9c_fft.png
```

**Esperado.** Os três tons são vistos acima do piso; sem a correção da cadeia, o de 40 kHz sai ~12 a 17 dB abaixo do injetado. Anote o **menor tom detectável** (10 dB acima do piso) em cada frequência: é o limite de detecção do sistema.

**T9d: modulação em frequência (dithering).** Portadora **senoidal** de 20 kHz com FM de ±1 kHz a 100 Hz (os harmônicos de uma quadrada dobrariam, T8): espalha a energia em torno de 20 kHz. Compare `--fft --freq-min 19000 --freq-max 21000` (borra) com `--welch` (média) e `--agrupar-bandas 200`. A FM não muda a potência da portadora: o RMS lido **na entrada** (osciloscópio) deve ser o mesmo com e sem modulação. No ADC, o filtro de 15 kHz pesa de forma diferente os componentes espalhados, então compare o `rms_ca` das duas capturas (com e sem modulação) **com a correção do perfil** e aceite ±2%.

**T9e (opcional): distúrbio momentâneo.** Salva de 10 kHz com 5 ms ligados a cada 100 ms: use `adc_tool.py captura.bin --inicio N --fim M --fft --freq-min 9000 --freq-max 11000` para isolar uma salva e `--fft 10 --freq-min 9000 --freq-max 11000` (os 10 primeiros ciclos). O `--fft` procura a fundamental entre 45 e 65 Hz por padrão: sem `--freq-min/--freq-max` ele não acha um tom de 10 kHz.

**Para o relatório.** Figuras sobrepostas "teoria × ADC (sem correção) × ADC (com perfil) × osciloscópio" para a quadrada; o menor tom detectável do T9c; os espectros do T9d.

### T10: perfil da sonda de corrente

**Objetivo.** Medir a resposta em frequência da **sonda mais a cadeia de aquisição** (SCT013 + resistor de carga + resistores em série + ADS8688, com o capacitor removido) do canal de produção, gerar `scripts/sondas/<id>.json` e **validar** o perfil em frequências que não entraram nele. É o objetivo central do projeto.

**O método com magnitude e fase (24/10/2026): a razão de dois canais.** O roteiro abaixo (senoides com a TCP0030A, um
canal a 100 kS/s) dá só a magnitude, até 45 kHz, e continua valendo como conferência. Para a magnitude **e a fase**
(a fase entre tensão e corrente é a que a potência por componente precisa), o método é capturar os dois canais juntos:
o SCT013 no canal 0 e a tensão num resistor do mesmo laço, pelo divisor, no canal 1 ([guia](user-guide.md#a-razão-de-dois-canais---canal-referencia)).
A forma da corrente se cancela na razão, e o osciloscópio fica só para a impedância do resistor e a conferência.

* **Bancada.** Uma fonte de corrente quadrada **bipolar** de 1 a 2 A (uma meia-ponte de MOSFET em ±12 V acionada pelo
  gerador, ou um amplificador de potência de banda larga; sem corrente contínua, que magnetiza o núcleo do TC; com DC,
  um capacitor grande em série), um resistor de **5 a 10 Ω não indutivo** (filme de potência, ou vários SMD em
  paralelo; 2 A em 5 Ω são 20 W: dissipador) e **20 espiras** no SCT013, no condutor do lado do terra. Com 50,9 mV/A, o gerador
  sozinho com 20 espiras já dá ~0,3 Vpp no pino (a fonte deixou de ser necessária pelo sinal; o T10-0 confirma).
* **1. O resistor (osciloscópio, 10 min).** A THDP0200 sobre ele e a TCP0030A pelo fio, na mesma captura, numa quadrada
  de 1280 Hz e numa de 20736 Hz; salve as duas formas de onda (CSV com os dois canais) e meça R a 4 fios com o Fluke:
  `uv run scripts/medir_shunt.py $DIA/shunt_*.csv --resistencia-dc <R> --csv scripts/sondas/shunt_laco.csv --plot $DIA/shunt.png`.
* **2. A coleta (~25 min).** `./coletar.sh calibrar --grandeza corrente --canal 0 --canal-referencia 1 --diafonia --resistencia <R> --espiras 20 --sonda sct013_100a_sn001`.
  A parte W pede o condutor fora da garra (a diafonia). Com `--referencia`, cada pausa pede também a TCP0030A no
  osciloscópio, para o método de um canal (acima de 95 kHz).
* **3. A análise.** O comando sai no fim da coleta: `medir_fase.py --canal 0 --canal-referencia 1 --perfil-referencia
  <o perfil com fase da tensão em ±10,24 V> --shunt scripts/sondas/shunt_laco.csv --espiras 20 --ganho $GI --diafonia ...`.
  O K de baixa frequência deve sair perto de 1 (o `--ganho` dos 50,9 mV/A medidos: `$GI` = 19,65); longe disso, confira as espiras e o shunt.
* **4. As conferências.** A garra invertida (o sinal indutivo troca de sinal; o acoplamento capacitivo, não), N = 10 e
  N = 20, duas amplitudes, reabrir a garra e repetir; e as senoides abaixo como hold-out:
  `gerar_perfil_sonda.py ... --comparar-com scripts/sondas/sct013_100a_sn001.json`.

**Regras de ouro.**

1. **Mesmo canal e mesmo `--ganho` (`$GI`)** que você usará em produção, **e a faixa de ±2,56 V (`--faixa-adc 0:5.12`)**, que é a que dá mais resolução a esse sinal. O ganho em volts no pino não depende da faixa (o cabeçalho a registra e as ferramentas convertem sozinhas), mas o ruído depende: use a de produção. O perfil só vale para essa cadeia (o `adc_tool.py` e o `medir_captura.py` avisam se o `--ganho` divergir).
2. **Um canal só**, taxa de **100 kS/s** (Nyquist 50 kHz, taxa exata; ver T4). Com `--freq-max 45k` você cobre de 50 Hz até 90% de Nyquist. Acima de 50 kHz é impossível (aliasing, T8): isso é uma limitação do projeto a declarar.
3. **A corrente de referência vem da ponta TCP0030A** (faixa de 5 A), **não** de um shunt externo nem de "tensão do gerador ÷ resistência": o resistor de 22,12 Ω é de fio enrolado (indutivo em alta frequência) e o gerador tem 50 Ω de saída, então o valor da corrente muda com a frequência e **só a ponta o mede**. A amplitude pode mudar a cada ponto: ajuste o gerador sempre ao **máximo (20 Vpp, High-Z)** para maximizar o sinal.
4. **A referência é "N × I"** (ampère-espira): o SCT013 enxerga as N espiras e a TCP0030A uma só passada. O perfil sai **por ampère de corrente primária de 1 espira**, que é o uso em produção (condutor passando uma vez pela garra).

**Montagem.**

```text
SDG1032X (High-Z, 20 Vpp) ─► resistor 10,92 Ω ─► 1 passada pela TCP0030A ─► N espiras no SCT013 ─► retorno ao gerador
                                                          │
              MSO46: TCP0030A (faixa 5 A) em A ─────────────┘          (terra do gerador, um só ponto)

SCT013 ─► placa (0,12 Ω ∥ 1,79 kΩ + 1,7929 kΩ, sem o capacitor) ─► canal 0 do ADC (BeagleBone)
```

* O resistor de 10,92 Ω (derivação central do de 22,12 Ω) limita a corrente a ~164 mA de pico (116 mA RMS): `I_pico ≈ V_pico(aberto) ÷ (50 Ω + R)`. Dá para usar o de 22,12 Ω (98 mA RMS) ou os dois em paralelo (~116 mA RMS). **Não** ultrapasse 4,2 A por resistor (só importa na rede).
* **Várias espiras no SCT013 (N = 10 de início; 20 se o SNR faltar).** O sinal do SCT013 por espira é de 50,9 mV/A (fato 5): com 116 mA RMS e N = 10, são ~59 mV RMS no pino (~760 LSB RMS em ±2,56 V); as espiras servem para usar mais da faixa, e o limite passa a ser a saturação (50 A·espira de pico em ±2,56 V). Passe o fio N vezes **no mesmo sentido**, centrado e fixo com fita; confira que o resultado **não** depende de N (veja a linearidade abaixo): se depender em alta frequência, a capacitância e a indutância entre espiras estão atrapalhando.
* **TCP0030A:** aqueça 20 minutos, **desmagnetize (DEGAUSS) e faça o zero** com o condutor **fora** da garra, depois feche a garra no fio, no sentido da seta. Com 116 mA RMS ela está em 2% da faixa de 5 A: use média de 16 ou mais aquisições (ou Hi-Res), limite de banda de 20 MHz ou menos e RMS de ciclos inteiros, e anote o ruído dela sem corrente (é o piso da sua referência).
* O SCT013 é um **transformador** (só AC; não há zero a fazer) e o secundário **não pode ficar aberto** (fio solto da placa) com corrente no primário.
* Mantenha o laço de corrente pequeno: cada microhenry de laço a 45 kHz vale ~0,3 Ω, o que só limita a corrente (somado aos 50 Ω do gerador) e **não** afeta o resultado, porque a corrente real é medida na TCP0030A.

**T10-0: o sinal é suficiente? (15 minutos, antes da coleta)**. Confirma os 50,9 mV/A medidos (até 11/11/2026 a premissa era 60 µV/A) e escolhe N. Em 1 kHz e 20 Vpp, N = 10, capture 2 blocos e compare com a TCP0030A (RMS em A lido no osciloscópio, multiplicado por N):

```bash
sudo ./ler_adc 100000 0 --faixa-adc 0:5.12 --blocos 2 -o T10_0_1k_N10.bin -t "T10-0 1kHz N10" --grandeza 0:corrente
```

```fish
# --referencia-rms = N x I_rms da TCP0030A. Exemplo: N=10, 116 mA -> 1.16
uv run scripts/medir_captura.py $DIA/T10_0_1k_N10.bin --sem-correcao-sonda --ganho $GI --freq 1000 --referencia-rms 1.16
```

**Esperado.**

* A ferramenta **acha o tom** em 1 kHz (ela só aceita um pico que esteja ≥ 20 dB acima da mediana do espectro; sem isso, imprime "nenhum tom" e o sinal está abaixo do aceitável).
* `erro_amplitude_pct` perto de **0% (dentro de ±20%** nesta checagem rápida; o objetivo é só confirmar a sensibilidade, o perfil refina isso).
* **Ignore o `snr_db` deste comando:** ele é a potência do tom contra **todo** o ruído da banda de 0 a 50 kHz. Com 70 µV de tom e ~61 µV de ruído de banda larga (faixa de ±2,56 V) ele sai **perto de 0 dB** (~ +1 dB; seria ~ −9 dB em ±10,24 V), e isso é normal. O que decide é o SNR **por bin**, que você calcula assim: `20·log10( amplitude_rms ÷ (densidade_ruido_por_rthz × √resolução) )`, com a `resolução espectral` que a saída imprime (≈ 0,05 Hz com 2 blocos). Esperado: **~55 dB ou mais** em 1 kHz (~46 dB se a captura ficar em ±10,24 V). Mínimo para seguir: **30 dB**.
* Se o `erro_amplitude_pct` for de dezenas de vezes (amplitude medida ≈ 0,02× ou 50× a referência), a premissa "0,12 Ω sobre 2000:1" está errada (outro resistor de carga, ou ganho antes do ADC): refaça `$GI` com `GI_real = $GI ÷ razão_medida_sobre_esperada` e a conta dos fatos 4 e 5.
* Se o SNR por bin for menor que 30 dB, aumente N (até 20), use 4 blocos e procure fontes de ruído (T1).
* Repita com N = 5 e N = 20: a razão medida ÷ referência deve ser **constante dentro de ~3%** (a medida **não** pode depender de N).

**Passo 1: coletar (na BeagleBone).** 24 pontos, 2 repetições, 4 blocos por captura (≈ 42 s: o dobro de tempo é 3 dB de SNR; veja a conta abaixo):

```bash
cd firmware
./coletar.sh sonda --taxa 100000 --canal-sonda 0 --pontos 24 --freq-max 45k \
    --blocos 4 --repeticoes 2 --sonda sct013_100a_sn001 --ref-externa --faixa-adc 5.12
```

O `--faixa-adc 5.12` coloca o canal da sonda em ±2,56 V; vale para todo o plano (fica em `plano_coleta.txt`) e o script confere, em cada captura, se o cabeçalho registrou o código pedido. Em cada ponto: ajuste a frequência no gerador (20 Vpp, High-Z), espere estabilizar, **leia o RMS da corrente na TCP0030A** (A, RMS de ciclos inteiros, com média), aperte ENTER para medir e digite o valor **em ampères, da ponta (uma passada)** quando o script perguntar (ex.: `0.1162` ou `116.2m`; o script escreve "tensão no shunt, em V": aqui é a corrente em A, e o N entra depois, em `--resistencia-shunt`).

* **O script vai dizer "praticamente sem sinal no canal da sonda" em todos os pontos.** O limiar dele é 0,2% da escala (~10 mV pico a pico em ±2,56 V; ~41 mV em ±10,24 V) e o seu sinal tem dezenas de µV: é esperado e **não** invalida a captura. **Digite `C`** para aceitar (a sugestão do menu, neste caso, é `R`: apertar só ENTER refaz o ponto). A captura fica registrada com `aceito_com_erro_qc_sem_sinal_sonda` no manifesto e o `gerar_perfil_sonda.py` a usa normalmente (ele mede a frequência e a amplitude por FFT, que enxerga tons abaixo de 1 LSB). Os campos "frequência medida" e "ganho relativo" que o script mostra, calculados por métodos rápidos sobre ruído, **não valem** aqui.
* O script confere cabeçalho, CRC e tamanho do arquivo, que valem sim. Depois da primeira rodada, use `--modo refinar --pontos 4` para acrescentar pontos onde o ganho mais varia (ressonâncias do SCT013 em alta frequência) e `--modo adensar` se a curva for acidentada. Mais detalhes em [`user-guide.md`](user-guide.md#sondas-de-corrente-calibração-e-correção).

**Quanto sinal sobra (ordem de grandeza, ruído branco do ADC, N = 10 e 116 mA RMS, faixa de ±2,56 V).** Tom de 70 µV em 1 kHz: ~55 a 57 dB acima do ruído por bin com 10 s (erro de amplitude por ruído ~0,2%); em 20 kHz (−4 dB do filtro): ~51 dB (0,3%); em 40 kHz (−17 dB): ~38 a 40 dB (1%); com 4 blocos (42 s) cada ponto ganha ~6 dB (em 40 kHz: ~0,6%). Em ±10,24 V seriam 9 dB a menos (46 a 48; 42; 29 a 31 dB; erros de 0,5%; 0,8%; 3%). Interferência real (60 Hz e harmônicos, rádio) vai piorar isso: o `gerar_perfil_sonda.py` avisa quando o tom de um ponto não passa 20 dB acima do piso por bin; refaça esses pontos com mais blocos ou mais espiras.

**Passo 1b: variante com `.m` do osciloscópio.** Em vez de digitar o RMS, salve a forma de onda da TCP0030A (em A) de cada ponto como `.m` (ou `.mat`/`.csv`) com o **mesmo nome base da captura** (`calibracao_1000Hz_rep1.m`), com pelo menos 10 ciclos e 20 amostras por ciclo. O `coletar.sh sonda` é o mesmo comando do passo 1, **sem** `--ref-externa` (nesse modo ele não pede nenhum valor a cada ponto: só captura; ou use `--ref-externa` e salve também o `.m`, para ter as duas referências e poder compará-las). A amplitude de cada `.m` entra no passo 2, com `--referencia-osciloscopio` no lugar de `--referencia-externa`. A amplitude de referência vem do ajuste de senoide por mínimos quadrados (IEEE 1057), que usa todos os ciclos e é melhor que o RMS lido do painel.

**Passo 1c: amplitude "conhecida" não se aplica aqui** (a corrente não é `V_gerador ÷ R`: o resistor de fio enrolado e os 50 Ω de saída deixam o valor dependente da frequência). Só use `--amplitude ...Apk` se tiver medido a corrente na TCP0030A numa frequência e souber que o gerador é plano. Em **tensão** o método vale, e a variante do T3 já usa esse raciocínio.

**Conferir o método (uma medição com amplitude conhecida e `.m`).** Antes da coleta completa, ou com uma captura que você já tenha, verifique se o método devolve a amplitude certa:

```fish
# SEM correção: ADC/osciloscópio mostra o ganho do conjunto nessa frequência, com a corrente real vinda do .m da TCP0030A (A)
uv run scripts/medir_captura.py captura.bin --sem-correcao-sonda --osciloscopio captura.m --osc-unidade A --osc-escala 10 --ganho $GI --rotulo "metodo 12kHz" --csv $DIA/resultados.csv
```

(`--osc-escala 10` = N espiras: o valor do osciloscópio é multiplicado por 10.) Com o perfil pronto, repita **com** a correção: ADC ÷ osciloscópio deve dar ~1 numa frequência que não entrou na calibração.

**Linearidade (faça no meio da coleta).** Em 1 kHz, capture 5 amplitudes (gerador em 2, 5, 10, 15 e 20 Vpp; o SNR cai nas menores) e 3 valores de N (5, 10, 20): o ganho **não** pode depender da amplitude nem de N. Se depender da amplitude, o SCT013 satura ou o resistor aquece.

**Ponto de 60 Hz com a corrente da rede (opcional, com supervisão).** Com transformador de isolamento, **127 V** sobre os **dois resistores de 22,12 Ω em série** (44,24 Ω) dá **2,87 A RMS** (cada resistor com 63,5 V e 182 W, dentro dos 93 V e 400 W). Fio **uma só vez** (N = 1, a configuração de produção) pela TCP0030A (ainda na faixa de 5 A, exatidão de ±1% a 60 Hz) e pelo SCT013: o sinal é de 172 µV RMS (0,55 LSB), ~55 dB acima do ruído por bin. É o melhor ponto de ancoragem do ganho em baixa frequência. **Nunca 220 V** (110 V por resistor, acima dos 93 V) e confira o aquecimento.

**Passo 2: gerar o perfil (no computador).** Copie `capturas/sct013_100a_sn001/` para `$DIA/capturas/` (com os `.m` do osciloscópio, se houver) e rode:

```fish
uv run scripts/gerar_perfil_sonda.py $DIA/capturas/sct013_100a_sn001 --referencia-externa \
    --resistencia-shunt 0.1 --ganho $GI --formato uint16 \
    --fabricante "YHDC" --modelo "SCT013 100A:50mA" --numero-serie "SN001" --plot
```

(`--resistencia-shunt` é `1 ÷ N`: com N = 10 a "tensão" digitada, que na verdade é a corrente em A da TCP0030A, vira `N × I`. `--ganho` é o do **canal da sonda**, o mesmo da produção. Para o `.m` por captura, troque por `--referencia-osciloscopio --osc-unidade A --osc-escala 10`.) O script mede a frequência e a amplitude de cada captura, calcula `ganho = amplitude da sonda ÷ corrente de pico` (com `corrente de pico = √2 × I_RMS × N`), agrega as repetições e grava o `.json`. Atenção aos avisos: repetições que divergem mais de 10% (remeça o ponto, com mais blocos), SNR baixo (esperado em 40 a 45 kHz), ganho na menor frequência fora de [0,7; 1,3] (o `$GI` provavelmente não é 1/sensibilidade nominal: ajuste-o e refaça o perfil).

**Passo 3: validar em frequências que ficaram de fora (hold-out).** Escolha 4 a 6 frequências **que não estão** no perfil e que ficam entre pontos: por exemplo 330 Hz, 3,3 kHz, 12 kHz, 27 kHz e 41 kHz. Em cada uma, capture **registrando a sonda no cabeçalho** (para a correção ser automática) e leia a corrente na TCP0030A:

```bash
sudo ./ler_adc 100000 0 --faixa-adc 0:5.12 --duracao 40s -o H_27kHz.bin -t "H 27kHz" --grandeza 0:corrente --sonda 0:sct013_100a_sn001
```

```fish
# --referencia-rms = N x I_rms da TCP0030A. Exemplo: N=10 e 112 mA -> 1.12
uv run scripts/medir_captura.py $DIA/H_27kHz.bin --ganho $GI --freq 27000 --referencia-rms 1.12 --rotulo "H 27kHz" --csv $DIA/resultados.csv
```

O `erro_amplitude_pct` do CSV é o erro do **sistema corrigido** contra a TCP0030A, nas frequências de validação. Repita com `--sem-correcao-sonda` para mostrar o quanto a correção melhora.

**Esperado.** Sem correção, o erro em 40 kHz será de dezenas de % (filtro do ADC mais a banda do SCT013). Com correção, deve cair para **poucos %**, limitado por: exatidão da TCP0030A (±1,5% até 5 kHz e **sem especificação** acima: some a incerteza do osciloscópio de ±1%), SNR (~0,2% até 20 kHz e ~1% em 40 kHz em ±2,56 V), interpolação entre pontos (0,17% com 18 pontos, 0,06% com 25, para curvas suaves; ver [`probe-profile-audit.md`](probe-profile-audit.md)) e repetibilidade (o desvio entre repetições aparece no próprio perfil). A correção restaura a **amplitude**, não a fase: não use o canal corrigido para potência por componente.

**Comparar as referências (para o relatório).** Gere o perfil pela leitura digitada e pelo `.m` (`-o scripts/sondas/x_digitado.json` e `-o scripts/sondas/x_osc.json`) e compare os ganhos ponto a ponto: a diferença em dB por frequência é a incerteza de leitura do RMS do painel. Para o **perfil de tensão** (T3), compare também a amplitude conhecida (1,0332 Vpp) com o osciloscópio: a diferença é a planura do gerador somada ao erro de amplitude do painel, ou seja, o quanto a "amplitude conhecida" é confiável sem osciloscópio.

**Piso de detecção (para o relatório).** O ruído do ADC visto pelo canal de corrente, na faixa de ±2,56 V, é de ~1,8 mA por bin de 0,1 Hz numa captura de 10 s com 1 espira (~12 mA em 40 kHz, depois de desfazer o filtro) e de ~70 mA numa banda de 200 Hz (em ±10,24 V seriam ~5 mA, ~35 mA e ~0,2 A). Calcule os seus números com o `ruido_rms_lsb` do T1 e com o ganho do perfil em cada frequência: é o que diz se supraharmônicos de corrente de miliampères são mensuráveis com a placa atual, ou se são necessários mais ganho antes do ADC ou um resistor de carga maior (a faixa de entrada de ±2,56 V, a menor do ADC, já está em uso).

**Para o relatório.** A curva do perfil (PNG do `--plot`) com os pontos e as barras de desvio; o resumo da resposta do conjunto (−3 dB, inclinação, amplificação de ruído); a tabela de validação (frequência, corrente de referência, corrente medida sem e com correção, erro %); o teste de linearidade (amplitude e N); a comparação entre referências; o orçamento de incerteza (TCP0030A, osciloscópio, SNR, interpolação, repetibilidade); o piso de detecção.

### T11: ponta a ponta

**Objetivo.** Medir um sinal **parecido com o real** com o sistema completo (sonda corrigida, tensão corrigida, pipeline de análise) e compará-lo com o osciloscópio.

**T11a: tensão composta (com gerador).** Cinco tons simultâneos na entrada do divisor, somando no máximo 20 Vpp: **60 Hz** (12 Vpp), **2 kHz** (3 Vpp), **9 kHz** (1 Vpp), **20 kHz** (0,3 Vpp) e **40 kHz** (0,1 Vpp), total de 16,4 Vpp. Monte a soma com uma forma de onda arbitrária no gerador, ou com a função **Combine** dos dois canais do SDG1032X (a mesma do T9b). Procedimento:

1. Meça **cada tom sozinho** no nó de entrada do divisor (RMS no osciloscópio; o Fluke 289 para 60 Hz e 2 kHz) e anote. Valores nominais (V RMS): 4,243; 1,061; 0,354; 0,106; 0,035. **Use o que você mediu**, não o nominal.
2. Ligue **todos juntos** e capture 1 canal a 100 kS/s, 4 blocos, com a tensão e a sonda registradas no cabeçalho.
3. Em paralelo, grave no osciloscópio a mesma forma de onda (para a figura "forma de onda × ADC") e use a FFT dele.

```bash
sudo ./ler_adc 100000 1 --blocos 4 -o T11a.bin -t "T11a tensao composta" --grandeza 1:tensao --sonda 1:cadeia_tensao
```

```fish
# Espectro com a correção da cadeia de tensão (picos até -90 dB)
uv run scripts/adc_tool.py $DIA/T11a.bin --welch --janela hann --filtro-passa-alta 20 --picos -90 --ganho $GV -o $DIA/fig_T11a.png

# Um comando por tom: --freq escolhe o tom (busca em ±10%) e --referencia-rms é o RMS medido SOZINHO (V no nó de entrada)
uv run scripts/medir_captura.py $DIA/T11a.bin --freq 60    --referencia-rms 4.24  --ganho $GV --rotulo "T11a 60Hz"  --csv $DIA/resultados.csv
uv run scripts/medir_captura.py $DIA/T11a.bin --freq 2000  --referencia-rms 1.06  --ganho $GV --rotulo "T11a 2kHz"  --csv $DIA/resultados.csv
uv run scripts/medir_captura.py $DIA/T11a.bin --freq 9000  --referencia-rms 0.354 --ganho $GV --rotulo "T11a 9kHz"  --csv $DIA/resultados.csv
uv run scripts/medir_captura.py $DIA/T11a.bin --freq 20000 --referencia-rms 0.106 --ganho $GV --rotulo "T11a 20kHz" --csv $DIA/resultados.csv
uv run scripts/medir_captura.py $DIA/T11a.bin --freq 40000 --referencia-rms 0.035 --ganho $GV --rotulo "T11a 40kHz" --csv $DIA/resultados.csv
```

(Confira que a coluna `correcao_sonda` do CSV está `sim`: se estiver vazia, o perfil `cadeia_tensao` não foi achado em `scripts/sondas/` ou a captura não registrou `--sonda 1:cadeia_tensao`. Rode também com `--sem-correcao-sonda` para mostrar o efeito da correção.)

**Esperado.** Cada tom com erro de poucos % contra o valor medido sozinho (o de 40 kHz é o mais sensível: a correção ali amplifica ~17 dB, junto com o ruído), e **nenhum pico espúrio** fora dos tons injetados e de seus harmônicos (intermodulação e aliasing aparecem como picos extras: veja onde caem).

**T11b: corrente composta (só se o T10-0 e o T10 deram SNR suficiente).** Dois tons de corrente pelo SCT013 com N = 10, do mesmo circuito do T10 (resistor de 10,92 Ω): **1 kHz** (12 Vpp no gerador, ~70 mA RMS) e **20 kHz** (8 Vpp, ~46 mA RMS), somados pelo Combine ou por forma arbitrária. Meça **cada tom sozinho** na TCP0030A (RMS × N) e depois os dois juntos, **só o canal 0**, a 100 kS/s:

```bash
sudo ./ler_adc 100000 0 --faixa-adc 0:5.12 --blocos 4 -o T11b.bin -t "T11b corrente composta" --grandeza 0:corrente --sonda 0:sct013_100a_sn001
```

```fish
# --referencia-rms = N x I_rms do tom medido sozinho (aqui N=10: 70 mA -> 0.70 e 46 mA -> 0.46)
uv run scripts/medir_captura.py $DIA/T11b.bin --freq 1000  --referencia-rms 0.70 --ganho $GI --rotulo "T11b 1kHz"  --csv $DIA/resultados.csv
uv run scripts/medir_captura.py $DIA/T11b.bin --freq 20000 --referencia-rms 0.46 --ganho $GI --rotulo "T11b 20kHz" --csv $DIA/resultados.csv
```

Mesmo critério do T11a, com o SNR por bin do T10 (cada tom precisa de ≥ 30 dB acima do piso). Aqui N = 10 serve só para ter sinal: com N = 1 (o uso real) os tons ficam 20 dB mais fracos (veja o piso de detecção do T10).

**T11c: carga real (opcional, exige supervisão).** Uma carga chaveada (fonte de computador, carregador, driver de LED, dimmer) na rede de **127 V** (nunca 220 V: o divisor satura), com **transformador de isolamento** e o osciloscópio isolado. Capture 10 s no canal de tensão e compare a lista de picos do `--welch --picos` (com a correção) com a FFT do osciloscópio nos mesmos picos (frequência e amplitude): a frequência de chaveamento e seus primeiros harmônicos, **até 45 kHz**. É o teste mais próximo do uso real. A corrente da carga também pode ser capturada (SCT013 com 1 espira, canal 0), mas os supraharmônicos de miliampères ficam **abaixo do piso** (ver T10): só os de 60 Hz e seus primeiros harmônicos aparecem; registre isso.

**Para o relatório.** Tabela dos tons de T11a e T11b (valor injetado, medido, erro %); figura com os espectros ADC × osciloscópio de T11c.

---

## Dados e figuras para o relatório

A coluna "Situação" diz o que já existe (✅), o que existe mas tem de ser refeito (🟡) e o que falta (⏳).

| Item | Origem | Situação |
|---|---|---|
| Foto da bancada e diagrama de ligações de cada teste; lista de instrumentos com modelo, exatidão e data da última calibração; valor do capacitor removido | Todos | ⏳ (a lista de instrumentos está em `bench-notes.md`) |
| Escala do ADC conferida nas três faixas (razão `media` ÷ `V_in × 0,05157`); transitório de troca de faixa | T0 | ✅ tabela no T0 |
| Ruído em LSB, µV e nV/√Hz × taxa e nº de canais; **ruído × faixa de entrada**; PSD do curto; ruído equivalente na entrada de cada cadeia | T1 | ✅ tabela no T1; ⏳ PSD |
| Razão real do divisor e offset; resíduo de linearidade em LSB | T2 | ✅ tabela no T2; ⏳ gráfico |
| **Perfil da cadeia de tensão** (dB × Hz, −3 dB) e o ajuste do passa-baixa (K, f0, Q, resíduos): `report/gerar_figuras.py` | T3 | ✅ `report/figures/` |
| **Bode da cadeia por ondas quadradas** (magnitude e fase, ajuste, resíduos) e a senoide contra a quadrada (`perfil_cadeia_tensao_fase`, `perfil_cadeia_tensao_referencia`) | T3f | ✅ `report/figures/` |
| Erro da taxa de amostragem (ppm) × taxa pedida | T4 | 🟡 tabela no T4, sem o contador |
| SINAD/ENOB × nível; THD, SINAD e SFDR × frequência; faixa dinâmica | T5 | ⏳ (prévia no T5) |
| Diafonia e atraso entre canais | T6 | 🟡 tabela no T6; falta 20 kHz |
| Tabela de continuidade (eventos, salto máximo) por taxa e carga; deriva em 10 min; **salto de 6,97 µs a cada bloco antes da correção** (figura: fase do tom × tempo ao redor de uma troca, antes e depois) | T7 | 🟡 tabela do firmware antigo no T7; falta o depois |
| **Taxa real × taxa pedida (limite de ~140 kS/s), período do CS, gargalo; taxa máxima × atrasos do CS** | T7e | ⏳ |
| Rejeição de aliasing × frequência (e o que sobra do 50–150 kHz) | T8 | ⏳ |
| Quadrada: teoria × ADC × perfil × osciloscópio; menor tom detectável; resolução de dois tons | T9 | ⏳ |
| **Perfil da sonda de corrente** (curva, pontos, desvios); validação hold-out (erro % com e sem correção); linearidade (amplitude e N); piso de detecção | T10 | ⏳ |
| Tons compostos e carga real: ADC × osciloscópio | T11 | ⏳ |
| `resultados.csv` de cada dia, os `.bin` (arquivar sem perdas com `uv run scripts/compactar_amostras.py PASTA_DO_DIA`: ~11 % do tamanho, conferido pelo SHA-256) e os prints do osciloscópio | Todos | 🟡 19/10: `.bin` e `resultados.csv`; faltam os prints |

**Sugestão de estrutura:** uma tabela "requisito do projeto → teste → resultado → critério" com os testes T7 (não perder dados e limite de taxa), T10 (perfil da sonda), T3 (banda de supraharmônicos de tensão) e T11 (ponta a ponta).

**Declare no relatório** as limitações que você encontrou: a taxa de trabalho de 100 kS/s (teto de ~140 kS/s no firmware atual) e, com ela, a banda coberta (até 45 kHz de 150 kHz) e o aliasing do que está acima; o filtro de 15 kHz do ADC e sua correção (que amplifica o ruído); a sensibilidade do canal de corrente (50,9 mV/A medidos), o piso de detecção resultante e a corrente máxima de cada faixa do ADC (±2,56 V satura acima de 50 A de pico); a faixa de ±10,24 V do canal de tensão, sem margem para reduzir (127 V RMS = 91%); o aliasing de componentes acima de Nyquist; a taxa de amostragem real; a exatidão do osciloscópio e da TCP0030A (sem especificação acima de 5 kHz); o fato de a correção de sonda restaurar só a amplitude (não a fase); o transitório de ~60 µs depois de trocar a faixa de um canal; e que as capturas de 19/10 têm o salto de 6,97 µs a cada bloco do firmware antigo (as análises de um bloco não são afetadas; as de fase e de continuidade, sim). **Sugestões de melhoria** que saem daqui: reduzir as esperas do CS e acelerar o SPI da PRU (T7e) para chegar a ≥ 300 kS/s; a escolha da faixa do canal de corrente pela corrente da carga; um anti-aliasing externo mais forte.

---

## Critérios de aceitação

Os limites abaixo são **propostas** (baseadas no datasheet e em boas práticas); ajuste e justifique no relatório.

| Teste | Critério | Referência |
|---|---|---|
| T0 | Cabeçalho íntegro, tamanho do arquivo correto, sem avisos; razão da escala ≈ 1,00 (±1%) nas três faixas | Projeto |
| T1 | Ruído ≤ ~1 LSB RMS da faixa usada (no pino do ADC: ≤ ~220 µV em ±10,24 V; ≤ ~80 µV em ±2,56 V); offset ≤ ±1 mV | Datasheet (SNR ≥ 89 dB; offset máx. ±0,75 mV) |
| T2 | Erro de ganho ≤ 0,1% da faixa (limitado pelo multímetro e pelos resistores); INL ≤ 2 LSB | Datasheet (±0,05%; ±2 LSB) |
| T3 | −3 dB perto de 15 kHz; planicidade ±0,1 dB abaixo de 2,5 kHz (ADC); ganho de baixa frequência 0,998 ± 0,5% | Datasheet; projeto |
| T4 | Erro de taxa explicado pelos ticks e pelo cristal (diferença entre taxas exatas < 5 ppm) | Projeto |
| T5 | SINAD ≈ SINAD do datasheet menos o nível (−26 dBFS: ≥ 62 dB); SFDR ≥ 100 dB (se a fonte permitir) | Datasheet |
| T6 | Diafonia ≤ −90 dB (ou "melhor que" o piso); atraso entre canais = 1/taxa total ±2% | Datasheet; projeto |
| T7 | **0 eventos de continuidade** até 100 kS/s e sob carga; amplitude estável em ±0,1%. Acima: documentar `fs_real` e a taxa de saturação | Projeto (requisito de desempenho) |
| T8 | Rejeição documentada; sem exigência numérica (é uma característica do ADC) | Datasheet |
| T9 | Harmônicos da quadrada dentro de ±1 dB da teoria (com perfil) até a 15ª (30 kHz); menor tom detectável documentado | Teoria |
| T10 | Erro de validação (hold-out) ≤ 3% de 60 Hz a 20 kHz e ≤ 5% até 45 kHz (ou o melhor que o SNR e a exatidão da TCP0030A permitirem, com justificativa) | Projeto |
| T11 | Cada tom dentro de ~5% do valor de referência, sem tons espúrios | Projeto |

---

## Problemas de bancada

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| Pico forte de 60 Hz e harmônicos no curto | Laço de terra (USB/rede, gerador e osciloscópio em tomadas diferentes) | Um só ponto de terra; notebook com bateria; cabos de sinal curtos e trançados; ferrite |
| Ruído muito acima de 1 LSB | Jumper longo entre a placa de aquisição e o frontend; fonte ruidosa; USB | Veja "Preparar a BeagleBone" no [guia](user-guide.md); desligue o que não precisa |
| Tensão lida pela **metade** (ou o dobro) do que o Fluke mostra | `--faixa` digitado diferente da do cabeçalho (a ferramenta avisa), ferramentas anteriores a out/2026 numa captura antiga (v1/v2: liam 10.24), ou escala-base do ADC diferente da suposta | Omita `--faixa` (vale a do cabeçalho; nas v1/v2, a faixa de reset, 20.48); atualize o repositório; refaça o T0, passo 6 |
| Amplitude no ADC o dobro (ou a metade) do esperado, só com o gerador | Gerador em 50 Ω com carga High-Z (ou o contrário) | Ajuste a carga do gerador (High-Z) e **leia o osciloscópio**, não o painel |
| `saturou o ADC` | Amplitude acima da faixa pedida (rede de 220 V; `--faixa-adc 1:10.24` com 127 V; ou o canal de corrente em ±2,56 V com sinal alto) | Reduza o sinal ou aumente a faixa (`--faixa-adc`); no canal de tensão, ±10,24 V cobre até 140 V RMS |
| `sinal fraco` em todo ponto do canal de tensão | Máximo de 5% da escala pelo divisor | Esperado; aceite com `C` |
| `praticamente sem sinal` em todo ponto do canal de corrente | Com 50,9 mV/A, o limiar (0,2% da escala = ~10 mV pico a pico em ±2,56 V) são 0,2 A·espira de pico a pico: o sinal não chegou | Confira a amplitude do gerador (High-Z, saída ligada), o laço e as espiras (`./coletar.sh conferir --canais 0 --faixa 5.12`) |
| Sinal de corrente nulo (só ruído) mesmo com N = 20 | SCT013 aberto ou fora da garra; fio fora do centro; resistor de 0,12 Ω ou resistores em série dessoldados; gerador desligado | Confira a ligação com a TCP0030A; meça a tensão sobre o 0,12 Ω com o osciloscópio |
| Perfil de tensão com ganho de baixa frequência ~0,05 (em vez de ~1) | `--amplitude` em volts na **entrada** do divisor com `--ganho 19.357` | Informe a amplitude do **pino** (1,0332Vpp) ou use `--referencia-externa` |
| `frequência medida fora da planejada` | Gerador mal ajustado, ou taxa pedida ≠ gerada | Confira o contador do osciloscópio; veja T4 |
| O tom aparece em outra frequência acima de ~140 kS/s | A PRU não alcança a taxa pedida (T7e) | Calcule `fs_real` e use só taxas até 100 kS/s |
| Perfil com ganho de 1,0 em baixa frequência muito diferente (ex.: 0,1) | `--ganho` diferente de 1/sensibilidade | Use o ganho certo (divisor: 19,357; SCT013 sobre 0,12 Ω: 16 667) |
| Perfil "dentes de serra" ou pontos fora da curva | Gerador instável; resistor aquecendo; ponta mal compensada; TCP0030A sem zero/DEGAUSS | Refaça os pontos (`R`); repita com `--repeticoes`; compense a ponta |
| `ler_adc` trava | PRU parada | `dmesg`; `./setup.sh` |
| `Erro: o ADC não está respondendo` (código 4; amostras todas 0x0000) | A placa de aquisição sem alimentação (a BeagleBone só no USB: a placa é alimentada pelo 5 V do conector) ou os pinos da PRU sem configuração | Ligue a fonte de 5 V no conector da BeagleBone; se persistir, `sudo ./setup.sh` |
| `Aviso: os pinos da PRU não estavam no modo do SPI` | A BeagleBone reiniciou (o `config-pin` se perde) | Nada: o `ler_adc` os configura de novo e segue |
| `ler_adc` termina com código 3 e a linha `Integridade` acusa **buffers sobrescritos** | O ARM não gravou um bloco antes de a PRU voltar a ele: amostras perdidas e um bloco misturado | Captura inválida. Grave em RAM (`-o /dev/shm/...`) ou num disco mais rápido; feche o que estiver usando o disco; T7e, método 3 |
| A linha `Integridade` acusa **amostras atrasadas** | A taxa pedida passou do que a PRU alcança (~419 kS/s com o SPI rápido; o `ler_adc` recusa acima disso sem `--forcar-taxa`) | A taxa real é menor que a do cabeçalho: use a que o `ler_adc` imprime ou fique em ≤ 100 kS/s. Esperado no T7e |
| A linha `Integridade` acusa **quadros com ruído no SDO** | Ruído ou reflexo na linha de dados (o problema dos jumpers longos) | Encurte e reforce as ligações entre a BeagleBone e a placa; as amostras desses quadros são suspeitas |
| `DESCONTINUIDADE ... numa troca de buffer da PRU` (~0,7 amostra a 100 kS/s, ~0,35 com 2 canais) | Firmware anterior a out/2026 | `./setup.sh` e refaça a captura; nas antigas, analise um bloco por vez (`--inicio`/`--max-amostras`) |
| Ruído do T1 de 4 a 6 LSB numa faixa nova, mas normal nas outras | Transitório das primeiras ~6 amostras depois de trocar a faixa | `--inicio 100` |
| Tom em frequência inesperada com vários canais (ex.: 40 kHz aparece em 10 kHz) | Acima da Nyquist **do canal** (taxa ÷ nº de canais ÷ 2) | Reduza a frequência ou o número de canais |
| Disco cheio | Capturas longas | `df -h`; copie e apague; `coletar.sh sonda` pausa abaixo de 50 MB |

---

## Checklist ao sair do laboratório

- [ ] Todos os `.bin` copiados para o computador (e **também** em um segundo lugar: `uv run scripts/compactar_amostras.py $DIA`, e o pacote em dois lugares) e o tamanho conferido.
- [ ] A saída de terminal do `ler_adc` de cada captura guardada (as linhas `Integridade` e `Taxa medida` não ficam só no cabeçalho).
- [ ] `resultados.csv` do dia salvo, com uma linha por canal medido.
- [ ] Pastas `capturas/cadeia_tensao/` e `capturas/sct013_100a_sn001/` em `$DIA/capturas/` (incluem `referencia_externa.csv` e `plano_coleta.txt`) copiadas, junto com o `.m` do osciloscópio de cada ponto (mesmo nome da captura) e as leituras da TCP0030A.
- [ ] Escala do ADC conferida no T0 (razões das três faixas) e a tabela de ruído por faixa do T1; os valores de `$GV` e `$GI` realmente usados nos perfis e a faixa de cada canal (`--faixa-adc`) anotados.
- [ ] Perfis `scripts/sondas/cadeia_tensao.json` e `scripts/sondas/sct013_100a_sn001.json` gerados e validados (T3, T10), e os PNG das curvas.
- [ ] Limite de taxa (T7e): tabela `fs_real` × taxa pedida, período do CS, saída do `ler_adc`.
- [ ] Leitura do contador de frequência do osciloscópio anotada em cada teste com tom (sem ela o T4 não separa o cristal do gerador).
- [ ] Fotos da bancada (e da placa antes de remover o capacitor) e prints do osciloscópio de cada teste (com a escala visível).
- [ ] Caderno: instrumentos e ajustes, temperatura, anomalias, o que **ficou por fazer**; o que estava ligado em cada canal (inclusive os que não são o 0 e o 1).
- [ ] A tabela [Estado da campanha](#estado-da-campanha) atualizada.
- [ ] Hipóteses confirmadas ou refutadas: escala e faixas do ADC (T0, T1), filtro de 15 kHz (T3), taxa real e ticks (T4), diafonia (T6), perda de amostras e gargalo (T7), sensibilidade do canal de corrente, 50,9 mV/A (T10-0).
- [ ] Se algo mudou (outro `--ganho`, outro canal, nova taxa, outro número de espiras), anote: o perfil só vale para a cadeia em que foi medido.
