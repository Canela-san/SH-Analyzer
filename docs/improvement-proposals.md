# SH-Analyzer — Propostas de melhoria

> **Histórico (05/12/2026).** Este documento não é mais atualizado: o roteiro é o [`docs/master-plan.md`](master-plan.md), e o que ficou aberto aqui está na seção 9 dele.

Lista **só do que ainda está por fazer**, com o motivo medido, a proposta e como saber que deu certo. O que já foi
feito sai daqui: a história fica no `git log` e, para o relatório, em [`report-notes.md`](report-notes.md).

Cada item tem um código (F = firmware/aquisição, P = Python, T = testes/CI, R = repositório/dados/documentação,
H = hardware, S = sondas) e as colunas: **ganho** (o que melhora), **esforço** e se **toca a PRU** — mudança no
assembly só conta como feita depois de montada com `clpru` e validada no hardware.

Revisado em 22/10/2026. Saíram daqui, nesta ordem:

* a revisão do firmware (salto de 7 µs na troca de buffer, contadores de integridade, cabeçalho v4), a revisão dos
  testes e o novo `compactar_amostras.py`; a análise das capturas de bancada de 19/10 trouxe o F9 e o P6;
* R1 a R4 e T1: dados fora do repositório, nomes em inglês sem espaço nem acento, contagem de testes num lugar só,
  backups do Altium fora do git, `.gitattributes`/`.editorconfig`/`CITATION.cff` e a CI compilando o C e passando o
  `shellcheck`;
* a revisão do `adc_tool`: o P2 (importações sob demanda) e a parte do gráfico do P1; trouxe o P8;
* o P7, como opções extras do `--bandas-iec`: janelas sincronizadas e agregação de 3 s/10 min da IEC 61000-4-30;
* o R2 (histórico do git sem os dados antigos, `.git` de ~90 para ~29 MB num clone novo);
* o P6 (salto nas trocas de buffer em µs, comparado com os outros segmentos), o F9 na análise (o `medir_captura`
  pula 200 µs; as duas ferramentas avisam), o P4 (taxa da PRU por padrão, `--fs-pedida`), o P3 (correção de sonda
  em `contexto`), o P5 (atributos de proveniência no HDF5), o S8 (aviso de perfil com mais de 1 ano) e o F5
  (cabeçalho v5: versão do firmware e taxa medida pelo ARM). A conferência nas capturas de 19/10 mostrou que o salto
  antigo também derruba o SINAD de uma FFT de vários blocos (63 → 22 dB) e puxa a frequência em +1,5 ppm;
* o F2 (21/10, T7e): as esperas do CS desceram ao mínimo do datasheet (`3,1,3`) sem perda, e o padrão passou a
  312,5 kS/s;
* o F1 (21 e 22/10, T7e e T7f): a revisão do firmware rodou no hardware. O salto de 7 µs na troca sumiu; o defeito
  do rebase do contador apareceu e foi corrigido; e a grade ficou exata (espera de precisão, folga publicada, rebase
  autocalibrado: jitter de 8,5 → 0,00 ns). Os números estão em [`bench-results.md`](bench-results.md#t7f-a-grade-de-tempo);
* o F11 (o `ler_adc` e o `setup.sh` conferem no `/proc/iomem` que a DDR dos buffers está fora do Linux), o F12 (o
  simulador com as latências medidas: reproduz a folga do T7f), a parte do F6 que não pede a PRU (SIGTERM e SIGHUP
  como o Ctrl+C; a PRU parada no fim da captura) e o F14, que perdeu o motivo: a "cauda da escrita na DDR" era o
  quadro que dependia do dado (F15);
* o F15, o F10 e o F3, validados na bancada em 22/10/2026 (T7f, 2ª rodada, e T7g): o quadro fixo (folga de 25
  ciclos a 312,5 kS/s com qualquer sinal; o simulador acertou o quadro comum ao ciclo), a troca espalhada e o SPI
  rápido (~15,4 MHz, 0 divergências de leitura em ~140 milhões de quadros, o mesmo ruído, período constante até
  419,3 kS/s). **400 kS/s com o SPI rápido é o padrão do `ler_adc` desde então** (`--spi lenta` volta ao de antes).
* o F4 (05/12/2026, v1.1.5): o tamanho do bloco vem do ARM (o `amostras_por_buffer` da memória compartilhada,
  protocolo 6; o `LDI` do `.asm` só resta como o padrão para um ARM que não o escreva) e é escolhido a cada captura
  pelo `--amostras-por-bloco N|auto` (o automático: ~0,25 s à taxa pedida). Veio com uma fila de blocos na RAM e uma
  thread de gravação, para o bloco curto aguentar uma trava do cartão ou do cabo. Validado na placa a 20 e 400 kS/s,
  de 1024 a 1 048 576 amostras ([roteiro](lab-procedure.md#o-bloco-configurável-v115-validado-na-placa-em-05122026)).

---

## 1. Avaliação geral

**O que está bem resolvido** (manter): o Python é um pacote em camadas cujas regras são conferidas por teste
(`test_arquitetura.py`); as entradas em `scripts/` são finas e rodam com `uv run`; há CI, contrato automático
C ↔ Python, um simulador do assembly da PRU, testes em paralelo; cada
`.bin` se descreve sozinho (cabeçalho com CRC, faixa do ADC, integridade da captura); os dados brutos têm um
arquivamento sem perdas conferido bit a bit; a documentação cobre operação, arquitetura, laboratório e relatório.

### Avaliação do firmware (22/10/2026)

Feita com as 46 capturas do T7f e uma releitura do `spi_core.asm`, do `pru_main.c`, do `ler_adc.c`, do `setup.sh` e
da configuração da BeagleBone.

**Validado no hardware (não mexer sem motivo):**

* **A grade de tempo é exata:** jitter de 0,00 ns (piso do método ~0,3 ns), degrau de zero ciclo em 89 trocas de
  buffer e 28 rebases do contador, nenhuma amostra fora da grade a 312,5 kS/s (5 min, ARM ocupado, 2 canais).
* **A integridade do SPI:** 0 quadros com ruído no SDO em todas as capturas desde 19/10, com o SCLK a ~10,7 MHz.
* **O ADC no nível do datasheet:** o ruído com o tom é o da entrada em curto (0,77 LSB); o que sobra no SINAD é do
  gerador.
* **O protocolo ARM ↔ PRU:** o `ler_adc` recusa a captura se a PRU estiver com outro firmware; os contadores
  (atrasadas, sobrescritos, SDO) e a folga vão para o cabeçalho.
* **O ARM acompanha:** 0 buffers sobrescritos, também com um `dd` enchendo a DDR. O `ler_adc` tem ~3,4 s por bloco
  para gravar 2 MB.

**Onde ainda há margem ou risco, medido:**

1. **A folga a 312,5 kS/s é de só 3 a 5 ciclos (15 a 25 ns)** (F10). Na PRU real, o quadro comum leva ~612 ciclos
   (de 611 a 619, ao acaso: a escrita na DDR passa pelo barramento do ARM) e o da troca de buffer, ~634 (de 631 a
   638): a troca faz 5 acessos à memória compartilhada de uma vez (~22 ciclos). Até agora, nenhuma amostra saiu
   atrasada em ~130 trocas a 312,5 kS/s. Mas a cauda da escrita na DDR é aleatória: numa captura de horas (~1 000
   trocas por hora), uma troca atrasar alguns ciclos é plausível. Seria contada e é pequena (5 a 20 ns, uma
   amostra), mas tira o "toda amostra no ciclo exato".
2. **A reserva da DDR depende de uma linha fora do projeto** (F11). Os buffers ficam em `0x9F000000`, os últimos
   16 MB da DDR da BeagleBone. O Linux não os usa só porque o `/boot/uEnv.txt` da placa tem `mem=496M` (conferido em
   22/10: `/proc/cmdline`). Numa placa ou imagem nova sem essa linha, o Linux e a PRU escreveriam na mesma memória,
   em silêncio: capturas corrompidas e travamentos ao acaso. Nada no projeto confere isso hoje (o comentário no
   `AM335x_PRU.cmd` não reserva nada).
3. **O simulador prevê folga demais** (F12). Com 1 ciclo por instrução, ele dava 25 ciclos de folga onde a placa tem
   3 a 5. A PRU mediu 7 ciclos para um `LBBO` + `SBBO` no bloco de controle (o simulador conta 2). Sem calibrar as
   latências, o simulador não diz se uma mudança cabe.
4. **Um `kill` (SIGTERM) ou a queda do ssh deixam o cabeçalho incompleto** (F6): só o Ctrl+C reescreve o cabeçalho
   final (blocos, contadores, folga). E a PRU continua amostrando depois que o `ler_adc` sai.
5. **A estabilidade em 1 h com o firmware atual não foi medida** (F13). A captura mais longa do T7f tem 5 min; a de
   10 min (T7c) é do firmware antigo. A análise de uma captura de 1 h também esbarra no P1 (memória).
6. **O teto com período constante é ~315 kS/s.** Acima disso, até ~322 kS/s, só a troca de buffer atrasa (F10 a
   levaria a ~322 kS/s); acima de ~323 kS/s, as amostras comuns. Mais que isso pede o SPI mais rápido (F3: ~450 kS/s
   no papel). Os 500 kS/s do ADS8688 são divididos entre os canais, e o filtro interno de ~15 kHz não sai.

**Recomendação, em ordem:** F10 (a folga, que fecha o item 1), F11 (uma conferência de poucas linhas que evita o
pior defeito possível) e F12 (para a folga prevista bater com a medida), validados juntos com
`./coletar.sh bancada --grade` (~15 min). Depois, o F6 e o F13. O F3 só quando a taxa acima de 315 kS/s for necessária.

**Atualização, mais tarde no mesmo dia (T3 e T1 a 312,5 kS/s e uma releitura da parte J):** o item 1 tinha outra
causa. O quadro comum durava **605 + (bits 1 da amostra) ciclos**: a fração de amostras atrasadas de cada período da
parte J bateu com a fração de amostras com tantos bits 1, por 4 décadas (F15). Não havia cauda aleatória da DDR. As
correções F15 e F10 estão no `spi_core.asm` (o simulador calibrado prevê folga ≥ 29 ciclos a 312,5 kS/s, qualquer
que seja o sinal); os itens 2 a 4 foram resolvidos (F11, F12, F6 sem o bloco parcial). Falta a bancada:
`./coletar.sh bancada --grade`.

**Onde estão os outros limites (fora do firmware):**

1. **A taxa de 312,5 kS/s cobre a banda até ~140 kHz com 1 canal; com 2 canais, até ~70 kHz.** A cadeia de tensão
   atenua ~30 dB em 140 kHz (o filtro de ~15 kHz do ADC): falta o T3 até lá.
2. **Converter uma captura longa para Volts ainda usa o sinal inteiro em float64** (8 bytes por amostra): a análise
   de 10 min a 312,5 kS/s (188 milhões de amostras) pede ~1,5 GB de RAM; 1 h não caberia (P1).

### Revisão do firmware (23/10/2026)

**500 kS/s não cabem na arquitetura atual.** A 500 kS/s cada amostra tem 400 ciclos (2 µs, o ciclo mínimo do
próprio ADS8688), e só o CS baixo do quadro rápido leva ~430. Chegar lá pediria bits de 12 ciclos (SCLK de 16,7 MHz,
colado nos ~17 MHz do ADC e do isolador: CS baixo de 392 ciclos e 6 de CS alto, sobrando 2), um laço contado ciclo a
ciclo no lugar da espera de precisão, a escrita na DDR passada à PRU1 (pelo scratchpad) e espaço na IMEM. A leitura do
SDO aguentaria: no T7g o bit volta entre 25 e 60 ns, e a fase B (75 ns) ficaria com ≥ 10 ns de margem. O ganho é
pequeno: Nyquist de 250 kHz com 1 canal e ~6 dB a mais de rejeição de aliasing; com 2 canais, 125 kHz por canal, ainda
sem cobrir 150 kHz. Fica em 400 kS/s.

**O limite da aquisição é o aliasing no topo da banda.** O único anti-aliasing é o passa-baixa interno do ADS8688.
Pelo modelo do T3f, uma imagem chega a 130 kHz só 12,9 dB abaixo de um componente real de mesma amplitude (vinda de
270 kHz a 400 kS/s) e a 150 kHz só 9 dB abaixo (de 250 kHz). Remédios: capturar em duas taxas e comparar (`adc_tool.py
aliasing`, 23/10/2026) e, na próxima placa, um filtro externo (H3).

**Corrigido** (sem mudar o laço principal; protocolo 4, falta a bancada: `make`/`setup.sh` e uma captura):
* o `ler_adc` recusa taxas acima do teto da PRU (477 ticks no SPI rápido, 610 no lento, mais as esperas de CS fora do
  padrão), a não ser com `--forcar-taxa`: pedir 500000 Hz dava ~430 kS/s gravados como 500 kS/s. A frequência é lida
  inteira (o `atoi` lia "400k" como 400 Hz);
* toda saída com erro depois de a PRU ser ligada a para (antes ela ficava amostrando até a próxima captura);
* o início não depende mais de uma espera fixa de 50 ms: o `pru_main.c` avisa que está pronto
  (`versao_protocolo_pru = 0`, depois de zerar `config_ready`) e só então o `ler_adc` configura;
* a configuração escreve 0 nos registradores 02h (canais desligados) e 03h (formato do SDO), que nada reescrevia
  entre capturas. Não é um RST, que voltaria a faixa a ±10,24 V e provocaria o transitório do F9 em toda captura.

**O `ler_adc` reescrito (23/10/2026, depois de um dia de bancada):** a BeagleBone reiniciou, o `config-pin` se perdeu e
as capturas saíram todas zeradas com "tudo certo"; antes, as do teste em bateria (a placa de aquisição só recebe o 5 V
do conector, não o do USB). Agora ele confere os pinos da PRU onde o `config-pin` os grava e os reconfigura, e para
com o código 4 quando 65536 amostras seguidas são iguais (ADC mudo). A saída ficou em níveis (o essencial sempre;
`-v` para os detalhes), com cores e barra de progresso só num terminal, um resumo final de formato fixo (lido pelo
`coletar.sh bancada`) e códigos de saída 0 a 4; os comentários históricos saíram (a história está nestes documentos).

**As coletas num script só (23/10/2026): `./coletar.sh MODO`.** O `calibrar_sonda.sh` virou o modo `sonda` e o
`varrer_taxa.sh`, o motor das coletas em lote: `bancada` (o T7), `cadeia` (o T3f, que era o `--fase`) e dois modos
novos, `aliasing` (3 taxas, faixa automática, para o `adc_tool.py aliasing`, que passou a aceitar N capturas) e
`ruido` (o curto nas 3 faixas). E mais dois: `teto` (a maior taxa na grade por varredura em frequência, e a taxa de
trabalho) e `conferir` (~10 s antes de uma série: firmware, ADC, nível, offset, ruído, a faixa certa e o Vpp
esperado; teria pego a ligação errada e a placa sem alimentação de 23/10). Sem opções, cada modo usa a configuração
que dá uma boa análise. O `enviar` apaga os dois scripts antigos da placa. Em 24/10/2026 o `cadeia` virou `calibrar`, o método
principal de calibrar a sonda (S2, acima).

**Aberto:** o `ler_adc` sobrescreve um `.bin` existente sem aviso (recusar, com `--sobrescrever` para os scripts, muda
o uso: decisão do usuário). Em captura multicanal, os canais são amostrados 1/fs um depois do outro (2,5 µs a
400 kS/s, 135° em 150 kHz): o P8 (V×I) terá de adiantar cada canal k de k/fs.

---

## 2. Prioridade

| Código | Item | Ganho | Esforço | PRU? | Depende de |
|---|---|---|---|---|---|
| **F16** | Uma captura por vez: trava, fila e tempo-limite do bloco no `ler_adc` | Alto: dados misturados saíram com "✓" (12/11) | Baixo–Médio | não | — |
| **S1** | Calibrar a sonda de corrente (T10) com hold-out | Alto para corrente | Médio (bancada) | não | — |
| **P1** | Análise de capturas longas por blocos (sem o sinal inteiro em float64). **Feita em 10/12/2026** (o DES-02 do `master-plan.md`): 1 h a 400 kS/s com menos de 0,5 GB | Médio: 10 min = 1,6 GB; 1 h não cabe | Médio | não | — |
| **P8** | Potência, impedância e transferência V/I por frequência | Alto para pesquisa de emissão | Médio | não | S3 |
| **F6** | Gravar o bloco parcial no fim de uma captura indefinida | Baixo–Médio | Baixo | sim (publicar a posição) | F10 |
| **F13** | Estabilidade em 1 h no padrão (grade, folga, frequência, amplitude) | Médio: o número do relatório | Baixo (bancada) | não | F10, P1 |
| **F9** | Descartar o transitório de troca de faixa já na PRU (a análise já descarta) | Baixo: dado certo desde a 1ª amostra | Baixo | sim | — |
| **F7** | Conferência rápida do `coletar.sh sonda` mais leve na BeagleBone | Médio | Baixo | não | medir na BBB |
| **F17** | Apagar da placa os fontes do firmware depois de compilar | Baixo: a pasta só com o que roda; nada compilado lá com a versão de outro código | Baixo | não | — |
| **S2–S7** | Fase, subamostragem, perfil absoluto, teto de ganho, repetições | Alto para V×I | Médio–Alto | não | S1 |
| **F8** | Endereço do canal no SDO (verificar a ordem dos canais a cada amostra) | Baixo–Médio | Médio | sim | F3 |
| **H1–H2** | Isolador contra o BOM, pontos de teste na próxima PCB | Baixo–Médio | Baixo–Médio | não | — |
| **H3** | Filtro anti-aliasing externo (~170–200 kHz) na próxima PCB | Médio: a imagem a 150 kHz está só 9 dB abaixo | Médio | não | — |
| **H4** | O +5 V da placa de aquisição também pelo USB, na próxima PCB | Baixo: hoje a fonte externa é obrigatória | Baixo | não | — |
| **T2–T3** | Testes de host do C; cobertura da plotagem | Baixo | Baixo | não | — |

---

## 3. Firmware e aquisição

### F16 — Uma captura por vez: a trava, a fila e o tempo-limite do `ler_adc`

**Por quê.** Na validação da revisão de 11/11, em 12/11/2026 (02:27 a 02:35 UTC de 13/11), dois `ler_adc` rodaram ao
mesmo tempo na mesma PRU. O `coletar.sh aliasing` do passo 6 continuou em segundo plano depois de fechada a janela do
ssh, como devia, e os passos 7 e 8 começaram antes de ele terminar. Cada `ler_adc` reinicia e reconfigura a PRU ao
começar e a para no fim, e todos leem as mesmas flags de buffer pronto. Deu dois defeitos:

* **Dados misturados com "✓ Captura concluída".** A 3ª captura do aliasing (`ALS_2026-11-13_0225/X_..._320000_...`)
  levou 243,9 s para gravar 10 blocos, em vez de 32,8 s. Parte dos blocos veio da PRU configurada pelos outros
  `ler_adc`, a 400 kS/s, e o cabeçalho diz 320 kS/s. O único indício foi um aviso: a taxa medida pelo ARM, de
  39598 S/s (−87,6 %).
* **Espera sem fim.** Quando o aliasing terminou, ele parou a PRU no meio da captura do passo 8
  (`CAL_2026-11-13_0230`). Ela ficou 4,5 min esperando o 3º bloco, até o Ctrl+C: o laço de blocos não tem
  tempo-limite.

Os dados estão em `$DADOS/lab/2026-11-12/`. Nada impede o mesmo com dois terminais, um `for` esquecido ou uma coleta
que sobreviveu à queda do ssh. Num `for`, os `ler_adc` já rodam um depois do outro; o que falta é o mesmo sem ele.

**Proposta.**

1. **A trava.** O `ler_adc` pega uma trava exclusiva antes de reiniciar a PRU e só a solta depois de pará-la no fim. É
   um `flock` num arquivo em `/run/lock/`, onde ficam o pid, o arquivo de saída e a hora de início. O sistema solta o
   `flock` quando o processo morre: não sobra trava velha depois de um `kill -9` ou de uma queda.
2. **A fila, por padrão.** Com a trava ocupada, o `ler_adc` avisa e espera, sem tocar na PRU, por exemplo:
   `outra captura em andamento (pid 1234, X_..._320000.bin, desde 02:27:07): esperando ela terminar`. Assim dois
   comandos seguidos, sem `for`, entram um depois do outro. Duas opções:
   * `--sem-fila` recusa na hora, com um código de saída próprio, para os scripts que não podem esperar;
   * `--esperar-no-maximo T` desiste depois de T.

   Com vários processos esperando, o `flock` não garante a ordem de chegada. Para isso, seria preciso uma senha (um
   contador no arquivo da trava): decidir se vale.
3. **As coletas seguram a trava do começo ao fim.** Entre duas capturas de uma campanha (nas pausas e na conferência
   do sinal), outro `ler_adc` entraria no meio. O `coletar.sh` pega a mesma trava no começo e a passa aos seus
   `ler_adc` (pelo descritor herdado, avisado numa variável de ambiente), que não esperam por ela de novo. Um segundo
   `coletar.sh` espera ou recusa, como o `ler_adc`.
4. **O tempo-limite do bloco.** Se nenhum bloco novo chega em max(3 × a duração de um bloco, 5 s), o `ler_adc` para
   com um código de saída novo e fecha o arquivo com os blocos que já tinha. A mensagem diz o estado da PRU
   (`/sys/class/remoteproc/remoteproc1/state`): "a PRU foi parada por outro processo?". O `coletar.sh` trata esse
   código como captura cortada, e o `--continuar` a refaz.
5. **A taxa fora do esperado deixa de ser "✓".** O normal é ±0,1 %. Uma taxa medida pelo ARM a mais de ~1 % da pedida
   vira erro na captura e no `resumo.csv`, e a campanha refaz a captura. Hoje ela passa como boa.
6. **O roteiro.** O passo 6 da validação manda reconectar "depois de 2 min". Trocar por esperar o `== fim` no
   `log.txt` (ou `pgrep ler_adc` vazio).

**Como saber que deu certo.**

* Na placa falsa dos testes (`tests/apoio/pru_falsa.py`):
  * dois `ler_adc` lançados juntos gravam um depois do outro, cada um com os seus blocos;
  * com `--sem-fila`, o segundo sai na hora, com o código próprio;
  * com a PRU falsa parada no meio da captura, o `ler_adc` sai dentro do tempo-limite.
* Na bancada: o passo 6 da validação de novo, agora começando o passo 7 durante o aliasing. O passo 7 tem de avisar
  e esperar.

### F6 — O bloco parcial no fim de uma captura indefinida

**Por quê.** Numa captura indefinida, o Ctrl+C descarta o bloco que a PRU estava enchendo (até ~3,4 s a 312,5 kS/s).
(O resto do F6 foi feito em 22/10/2026: SIGTERM e SIGHUP terminam como o Ctrl+C, com o cabeçalho final reescrito, e o
`ler_adc` para a PRU no fim.)

**Proposta.** Gravar o bloco parcial pede a posição de escrita da PRU, e publicá-la a cada amostra custa 1 acesso à
memória: cabe na folga aberta pelo F10 e pelo F15 (≥ 29 ciclos), depois de validados.

### F13 — Estabilidade em 1 h no padrão

**Por quê.** O relatório precisa de um número de estabilidade com o firmware atual: a captura mais longa do T7f tem
5 min, e o T7c (10 min) é do firmware antigo.

**Proposta.** 1 h a 312,5 kS/s com o tom de 10 kHz (~2,2 GB; ~1 070 trocas e ~335 rebases): folga e atrasadas do
cabeçalho, jitter e degraus por trecho de 5 min, e a frequência e a amplitude do tom por bloco. A análise precisa do
P1 (por blocos) ou do `medir_captura.py` em trechos (`--inicio` e `--max-amostras`).

### F7 — Conferência rápida do `coletar.sh sonda` mais leve

**Por quê.** A cada captura, o script analisa 262.144 amostras em `od | awk`: 0,7 s no PC; numa Cortex-A8 deve
passar de vários segundos por ponto (não medido). É também o que domina o tempo de `tests/firmware/test_coletar_sonda.py`.

**Proposta.** Medir na BeagleBone (`time` numa captura). Se incomodar: analisar 65.536 amostras (sobram > 30 ciclos
do tom mais baixo do plano) ou mover a análise para um pequeno programa em C compilado junto com o `ler_adc`.

### F8 — Conferir a ordem dos canais a cada amostra

**Por quê.** O bug histórico de "canal trocado" passou meses sem ser visto. O ADS8688 pode anexar o endereço do canal
ao dado (registrador 03h, `SDO_FORMAT`): 3 bits a mais por quadro.

**Proposta.** Um modo de diagnóstico (`ler_adc --conferir-canais`) que liga esse formato, lê os 3 bits extras e
conta quadros fora da sequência esperada (um quarto contador de integridade). Custa ~3 clocks por quadro: deixar
desligado por padrão, ou ligar depois de F3.

### F9 — Descartar o transitório depois de trocar a faixa

**Por quê.** Nas capturas de 19/10 (roteiro, T0 e T1), toda vez que a faixa de um canal muda em relação à captura
anterior, as ~6 primeiras amostras desse canal (60 µs a 100 kS/s) decaem de até ~1 V até o valor certo. É o ADC se
acomodando à nova escala, com constante de tempo próxima à do passa-baixa interno. Sem troca de faixa, não há
transitório. Hoje nada é descartado, e o ruído medido sem `--inicio 100` sai 7 a 8 vezes maior.

**Já feito na análise (21/10):** o `medir_captura.py` pula os primeiros 200 µs de cada canal (`--inicio 0` mede
tudo) e ele e o `adc_tool.py` avisam quando o começo de um trecho foge do resto (`detectar_transitorio_inicial`).
O transitório é um tempo (< 1 LSB em ~80 µs com 1 e com 2 canais), não um nº de amostras.

**Proposta, o que falta.** Na PRU: depois de escrever os `RANGE_SELn` e o `AUTO_RST`, fazer ~16 quadros descartados
(≥ 100 µs) antes de zerar o contador de ciclos e começar a gravar, reaproveitando o corpo da transação (a IMEM está
em 89,1 % desde 23/10/2026, com o quadro do SPI rápido; o teste limita o `.asm` a 1.850 das 2.048 instruções, e
sobram 25: para abrir espaço, a instrução `LOOP` da PRU no quadro da configuração liberaria ~500). O campo `primeira_amostra_descartada` do cabeçalho já existe para registrar isso. Ganho: o `.bin` sai
certo desde a 1ª amostra também para quem o lê fora destas ferramentas.

**Como saber que deu certo.** Repetir a sequência de faixas do T0 (20.48 → 10.24 → 5.12) e conferir que as
primeiras amostras de cada captura já estão dentro do ruído (±3 LSB do valor final).

### F17 — A pasta do firmware na placa só com o que roda

**Por quê.** O `enviar` copia para a placa todos os arquivos versionados de `firmware/`, e o `setup.sh` compila lá o
`ler_adc` e o `fw_pru.out`. Depois de compilados, os fontes (`ler_adc.c`, `pru_main.c`, `spi_core.asm`,
`memoria_pru.h`, `AM335x_PRU.cmd`, o `Makefile`) e os `.obj` do `clpru` não servem para nada na placa. O código de
cada versão está no repositório, no commit do `VERSAO`. Liberar espaço não é o motivo: são ~170 kB, contra ~1,4 GB de
um dia de capturas. Os motivos são estes:

* a pasta mostra só o que roda: os dois binários, o `setup.sh`, o `coletar.sh` com `coleta/` e o `VERSAO`;
* fecha um caminho em que a versão gravada mente. Hoje, quem edita o `.c` na placa e roda o `setup.sh` gera um
  `ler_adc` com o `VERSAO` do commit enviado, mas com outro código. No PC, o `enviar` já evita isso: recusa
  `firmware/` com mudanças não commitadas.

**Proposta.**

1. **O `setup.sh` em dois modos.** Hoje ele roda `make clean` e `make` toda vez, e é rodado de novo depois de ligar a
   placa ou quando a PRU para de responder. Se ele rodar assim sem os fontes, o `make clean` apaga os dois binários e
   o `make` falha. A placa fica sem `ler_adc` até o próximo `enviar`. Por isso, os dois modos:
   * **com os fontes**, logo depois de um `enviar`: compila, carrega a PRU e só então apaga os fontes;
   * **sem os fontes**: pula a compilação, confere que o `ler_adc` e o `fw_pru.out` existem e só configura os pinos e
     carrega a PRU.

   A versão do título ("Compilação ..., versão X") passa a vir do `VERSAO`, não do `make -s versao`.
2. **Apagar só o que está numa lista.** As capturas `.bin` ficam na mesma pasta: o `status` as conta lá e o `trazer`
   as busca lá. Uma regra como "apagar tudo menos os binários e os scripts" apagaria as capturas também. Por isso, os
   fontes ficam numa lista explícita, num lugar só (por exemplo, uma variável no `setup.sh`). O `rm` apaga só o que
   está nela, mais os `.obj` e `.map` do `clpru`. Um teste confere que todo arquivo versionado de `firmware/` está numa
   de duas listas: a dos que são apagados depois de compilar ou a dos que ficam. Assim, um fonte novo sem
   classificação faz o teste falhar.
3. **Só depois do sucesso.** O `setup.sh` apaga os fontes só se o `make` terminou sem erro, se os dois binários
   existem e se a PRU ficou em `running`, ou seja, no fim dele. Com o `set -e`, qualquer falha antes desse ponto
   deixa os fontes na placa, e dá para compilar de novo.
4. **O plano B do `enviar`.**
   * Hoje o `enviar` reconhece um firmware anterior pelo `ler_adc.c`. Sem os fontes, ele passa a reconhecê-lo pelo
     `VERSAO` ou pelo `ler_adc`.
   * Hoje o plano B guarda "só o código". Ele passa a guardar o que estiver lá: os binários, os scripts e o `VERSAO`.
     Ele fica melhor assim: para voltar, não é preciso compilar; basta o `setup.sh` sem os fontes.
   * Hoje a cópia para o plano B (`cp -p "$pasta/$f" "$destino/"`) achata o `coleta/`: o `coleta/comum.sh` vai para a
     raiz do plano B, e o `coletar.sh` restaurado não acha os seus modos. A cópia precisa manter as pastas, com
     `cp --parents` ou um `tar`.
5. **Uma saída para depurar.** O `setup.sh --manter-fontes`, também no `enviar --setup`, serve para compilar na
   bancada de novo, depois de mexer no código na placa. Nesse caso, a versão gravada pode não bater com o código.
6. **A documentação.** Atualizar o `user-guide`, o `project-context` e o cabeçalho do `setup.sh`:
   * o `user-guide` diz "nada na BeagleBone é apagado" e "plano B só do código";
   * o `project-context` também diz "plano B só do código";
   * o cabeçalho do `setup.sh` diz para rodá-lo de novo quando a PRU parar de responder.

Outra solução seria compilar no PC (com o `arm-linux-gnueabihf-gcc` e o `clpru` para x86) e mandar só os binários.
Assim os fontes nem iriam para a placa. Ela fica de fora por ora, porque exigiria o compilador da TI em todo PC que
envia o firmware.

**Como saber que deu certo.**

* Nos testes com o ssh e o sudo falsos (`tests/firmware/test_scripts_shell.py`):
  * depois de um `setup` com sucesso, ficam na placa só os binários, os scripts, o `VERSAO` e os `.bin` que já
    estavam lá;
  * com o `make` falhando, os fontes continuam na placa;
  * um segundo `setup`, já sem os fontes, carrega a PRU sem compilar;
  * o plano B guarda os binários e mantém o `coleta/`.
* O teste das duas listas.
* Na placa: um `preparar` e um `ls ~/firmware`. Depois, desligar e ligar a placa, rodar o `setup` de novo e fazer uma
  captura curta.

---

## 4. Software Python

### P1 — Análise de capturas longas por blocos

**Por quê.** O gráfico desenha a envoltória mín/máx quando pedido (`--simplificar`: o da captura de 10 min cai de
26 s e 4,3 GB para 6 s e 1,6 GB), mas a análise ainda converte o trecho inteiro para Volts em float64 antes de tudo: 60 milhões de
amostras são ~0,5 GB por cópia, e o filtro e a correção de sonda fazem cópias. Uma captura de 1 h a 100 kS/s não
caberia em 16 GB.

**Proposta.** O Welch, o espectrograma e as bandas IEC já processam por segmentos: levar a conversão a Volts (e o
filtro, com `sosfilt` + estado entre blocos, ou `sosfiltfilt` por blocos sobrepostos) para dentro do laço, lendo do
memmap. A FFT única da `--fft` continua precisando do trecho inteiro (limitar a `--fft N` ciclos em capturas longas).

### P8 — Potência, impedância e transferência V/I por frequência

**Por quê.** Com tensão e corrente na mesma captura, a pesquisa de emissão quer a potência por componente, a
impedância vista pela carga e a direção da emissão, por frequência. Hoje a correção de sonda é só de magnitude (S3),
e os canais são amostrados com 1/taxa de diferença.

**Proposta.** Depois do S3 (ganho complexo no perfil): compensar o atraso de multiplexação (fase 2π·f·Δt, Δt
conhecido do cabeçalho) e a fase de cada sonda, e calcular, por harmônico e por banda, P, Q, a impedância V/I e a
coerência entre os canais (que diz se a relação é confiável naquela frequência). Antes disso, qualquer número de
potência acima de poucos harmônicos seria enganoso.

---

## 5. Testes e CI

### T2 — Testes de host do C

**Por quê.** As funções de parsing do `ler_adc.c` (`analisar_lista_canais`, `--faixa-adc`, `--atraso-cs`) são
puras, mas `static` dentro do arquivo.

**Proposta.** Movê-las para `parsing.c/.h` e um executável de teste compilado pela CI (lista vazia, canal repetido,
fora de 0–7, valores-limite).

### T3 — Cobertura onde está baixa

`plotagem.py` (49 %) e `escrita_perfil.py` (65 %) — `pytest --cov=scripts/supraharmonicos`. Ganho baixo: o que
importa (contas) já está coberto; vale cobrir a decimação de P1 quando ela existir.

---

## 6. Repositório, dados e documentação

### R5 — Diagrama ARM ↔ PRU ↔ ADC e lições aprendidas

Um diagrama de sequência (configuração, laço, troca de buffer com os contadores, rebase do contador) em
`software-architecture.md` ou num `docs/firmware.md`, e um recorte por tema (tempo do SPI, integridade de sinal,
formato de arquivo) das lições hoje espalhadas em comentários e em `report-notes.md`. Ganho de portfólio.

---

## 7. Hardware

### H1 — Confirmar o isolador contra o esquemático/BOM

O contexto cita o ADuM3150 (isolador digital, com distorção de largura de pulso especificada) "a confirmar". Fechar
isso e medir SCLK/MOSI/MISO na saída do isolador. Com F2/F3 (SPI mais rápido) a margem de tempo do isolador passa a
importar.

### H2 — Pontos de teste na próxima revisão da PCB

SCLK/CS/MOSI/MISO dos dois lados da barreira de isolamento e um GPIO livre da PRU exposto (marcar a primeira amostra
gravada — útil para medir a fase, S2). Desacoplamento de baixo ESR junto ao ADC e trilhas de SPI curtas.

### H3 — Filtro anti-aliasing externo na próxima revisão da PCB

**Por quê.** O único anti-aliasing da cadeia é o passa-baixa interno do ADS8688 (2ª ordem, ~15 kHz). A 400 kS/s, uma
imagem chega a 150 kHz só 9 dB abaixo de um componente real de mesma amplitude, e a 130 kHz, 12,9 dB (revisão de
23/10/2026). Fontes chaveadas emitem acima de 150 kHz. **Confirmado em bancada (23/10/2026):** um tom de 270 kHz
aparece em 130 kHz com −43,5 dB, a atenuação do perfil na frequência real, a 0,01 dB
([T8](bench-results.md#t9-e-t8-sinais-de-espectro-conhecido-e-aliasing)).

**Proposta.** Um passa-baixa de ~170 a 200 kHz antes da entrada do ADC, de ordem suficiente para somar 20 a 30 dB em
250 a 400 kHz. A atenuação dele em 150 kHz entra no perfil da cadeia, medido pelo método das quadradas (T3f), como o
resto.

### H4 — O +5 V da placa de aquisição também pelo USB, na próxima revisão da PCB

**Por quê.** A placa recebe o +5 V por um pino do conector que a BeagleBone só energiza pela entrada da fonte de 5 V.
Alimentada só pelo USB, a BeagleBone liga e o ADC não: todas as amostras saem 0x0000 (23/10/2026, a configuração B e C
da [alimentação](bench-results.md#a-alimentação-da-placa-e-o-terra)). Desde então o `ler_adc` para com o código 4 e o
`coletar.sh conferir` avisa, mas a exigência da fonte continua.

**Proposta.** Na próxima revisão, tirar o +5 V de um pino energizado também pelo USB, conferindo antes se a corrente
da placa cabe no que o USB entrega. A placa atual não foi desenhada para isso e fica como está: o instrumento usa a
fonte externa.

---

## 8. Fluxo de sondas

Propostas da [`probe-profile-audit.md`](probe-profile-audit.md) (seção 4) e do T3. A primeira calibração
real (cadeia de tensão, `scripts/sondas/cadeia_tensao.json`) já foi feita.

| Código | Proposta | Para quê | Esforço | Decisão de projeto? |
|---|---|---|---|---|
| **S1** | Calibrar a sonda de corrente (T10) e validar por frequências retidas (*hold-out*) | Exatidão de um perfil real; detectar ressonância perdida | Médio (bancada) | Não |
| **S2** | Medir a **fase** da cadeia **com uma onda quadrada, sem osciloscópio** (abaixo; ferramenta e coleta prontas, falta a bancada) | Validar a função de transferência ajustada só pela magnitude; preparar S3 | Baixo (bancada) | Não |
| **S3** | Ganho **complexo** no perfil | Análise V×I, potência, direção de emissão | Médio–Alto | Sim: muda o formato do perfil |
| **S4** | **Subamostragem** para medir \|H\| acima da Nyquist | Estender a curva à banda de supraharmônicos sem subir a taxa; separar f0 de Q (correlação −0,87 hoje) | Médio | Não |
| **S5** | Perfil **absoluto** (V/A) | Eliminar o risco de usar um `--ganho` diferente do da calibração | Médio | Sim: muda o `--ganho` |
| **S6** | Teto de ganho da correção | Não "corrigir" ruído onde a sonda atenua muito (o filtro do ADC já tira 12,5 dB a 45 kHz) | Baixo | Sim: altera o resultado |
| **S7** | Repetições no T3 (`--repeticoes 3`) | Incerteza por ponto; ajuste ponderado e χ² no `gerar_figuras.py` | Baixo (bancada) | Não |

**S2, revisado em 22/10/2026: a fase pela onda quadrada.** Sem o osciloscópio no SPI nem a entrada auxiliar dele,
a referência de tempo tem de vir do próprio sinal. Uma quadrada simétrica tem harmônicos ímpares com fase conhecida
entre si: no centro do pulso, todos são cossenos reais, qualquer que seja o duty. Numa captura, a fase de cada um
menos n vezes a da fundamental, `arg Xₙ − n·arg X₁`, não depende do instante em que a captura começou. Ela vale
`ψ(n·f₁) − n·ψ(f₁)`, a fase da cadeia menos a reta da fase em baixa frequência. Um atraso puro (a conversão, o
instante da amostra) some, e é o que se quer do filtro analógico. A magnitude de cada harmônico, dividida pelo 1/n
teórico, dá a resposta relativa à fundamental, também sem osciloscópio.

Simulado com o 2ª ordem do T3 (f0 = 24,17 kHz, Q = 0,529), com atraso puro de 3 µs, 43 ppm entre os relógios,
aliasing, quantização e o ruído do ADC. Uma quadrada de 1 kHz, 1 s a 312,5 kS/s, dá 70 pontos até 140 kHz:

* a fase com erro de 0,03° rms;
* f0 e Q recuperados só pela fase (24 167 Hz e 0,5288);
* a magnitude a 0,005 dB.

Um erro de duty não muda a fase, mas muda a magnitude dos harmônicos altos (3,8 dB com 0,2 %). Ele é estimado pelo
2º harmônico e corrigido (volta a 0,01 dB). As taxas e f₁ são escolhidas para o aliasing cair fora dos harmônicos
ímpares (taxa/f₁ ímpar ou meio-inteiro: 312,5 kS/s com 1 kHz; a 400 kS/s, f₁ = 997,5 Hz).

A ideia de dois tons somados num canal do gerador é o mesmo princípio, com um harmônico só. Ela pede f₂ múltiplo
inteiro de f₁ e o "alinhar fase" do gerador a cada troca de frequência, porque a fase relativa entre os canais tem de
ser conhecida. A quadrada já traz isso de fábrica, com todos os pontos numa captura só.

**Estado (22/10/2026): medido (o [T3f](bench-results.md#t3f-a-fase-da-cadeia-por-ondas-quadradas)).** O
`./coletar.sh cadeia` coletou 7 quadradas (256 a 20736 Hz, múltiplos ímpares de 256 Hz), 30 s cada, a 312,5 e a
400 kS/s, e as variantes de amplitude e offset. O `scripts/medir_fase.py` deu:

* **o modelo:** a cadeia de tensão é um 2ª ordem com f0 = 22,811 kHz e Q = 0,5001, vezes um polo real em 800 kHz;
* **o ajuste:** resíduo de 0,01 dB e 0,14°, e a magnitude e a fase dão o mesmo filtro (fase mínima);
* **a grade:** incerteza de ~0,002 dB e ~0,01°.

O polo a mais entra quando o BIC o pede (`--polo auto`). Duas lições ficaram na ferramenta:

* **O INL aparece na fundamental.** ~1 LSB de erro em arg X₁ entra multiplicado por n (10° no harmônico 580 da
  quadrada de 256 Hz). Ele é tirado por captura no ajuste, na costura (inclusive na captura-base, onde viraria um
  atraso puro) e no piso das variantes, que ele dobrava.
* **A quadrada não usa referência.** Por isso ela mostrou que o T3 por senoides herdou ~1,3 dB da referência do
  osciloscópio em alta frequência.

**Estado (24/10/2026): o método principal de calibrar, com a entrada medida.** O `coletar.sh cadeia` virou
`coletar.sh calibrar`. O que mais pesa no erro não é o ruído (0,0017 dB na grade), e sim o sistemático: a forma da
quadrada na entrada, a faixa do ADC, o K e o INL. Mais f₁ na mesma amplitude não ajudam (repetem o mesmo INL), e uma
2ª taxa só confere (a resposta é analógica). O que mudou:

* **A entrada medida** (`calibrar --referencia`, `medir_fase.py --entrada`): o osciloscópio salva a forma de onda da
  entrada em cada quadrada (THDP0200 na tensão, TCP0030A na corrente), e cada harmônico da captura é dividido pelo da
  entrada (`fase_quadrada.dividir_pela_entrada`). Como os dois invariantes não dependem do instante, as capturas não
  precisam ser simultâneas. Sai da conta a borda do gerador (o polo de 800 kHz fica decidido), o duty e a forma da
  corrente: com ela, a sonda de corrente se calibra pelo mesmo método. Num teste sintético, uma borda de 60 kHz vira,
  sem a entrada, um polo da cadeia achado pelo BIC; com ela, o 2ª ordem sai no lugar e o polo não entra.
* **As duas faixas** (±10,24 V, a de produção, e ±2,56 V) por padrão, **25344 Hz** (um 7º harmônico forte em 177 kHz,
  onde a incerteza era a maior) e **variantes de offset também em 256 Hz** (a base da costura): 68 capturas.
* **O passa-alta do TC não vira atraso** (corrigido em 24/10/2026; a primeira avaliação dizia que sim): a parte
  linear em n do adiantamento dele, o erro da fundamental tirado de cada captura (o do INL) já absorve. Numa
  simulação com 3 Hz, a âncora mediu atraso de 0,002 µs (e não os 7 µs da conta sem esse efeito); sobra uma curvatura
  de ~0,1 a 0,2° nos harmônicos mais baixos, que `medir_fase.py --passa-alta` mede (um passa-alta de 1ª ordem no
  modelo, que só relata).

**Estado (24/10/2026, 2ª parte): a sonda de corrente com magnitude e fase.** O limite é o sinal (60 µV/A: com o gerador
sozinho, ~1,6 A·espira, o perfil vale até ~50 kHz; [11/11/2026: a sensibilidade medida é 50,9 mV/A, e o sinal deixou
de ser o limite]) e, para a fase entre tensão e corrente, o método é a **razão de
dois canais capturados juntos**:

* `fase_quadrada` ganhou o passa-alta opcional no modelo; `razao_quadrada`, a razão por harmônico entre dois canais
  simultâneos (o atraso de 1/taxa total da varredura descontado; a diafonia subtraída); `perfil_complexo`, a leitura
  de um perfil com fase e da impedância de um shunt; `ancora_perfil`, a âncora do método de um canal num perfil
  absoluto.
* `medir_fase.py --canal-referencia` (com `--perfil-referencia`, `--resistencia`/`--shunt`, `--espiras`, `--ganho`,
  `--diafonia`): o perfil absoluto do canal medido com a fase e a razão medida; `--ancora` e `--passa-alta` no método
  de um canal. `medir_shunt.py`: Z(f) do resistor do laço pelo osciloscópio.
* `coletar.sh calibrar --canal-referencia R` (`--faixa-referencia`, `--diafonia`, `--resistencia`, `--espiras`).
* `gerar_perfil_sonda.py --reter` (hold-out) e `--comparar-com` (outro perfil).
* Tudo opcional: sem as opções novas, as ferramentas fazem o que faziam.

Falta: a fonte de corrente (1 a 2 A, bipolar) e o resistor não indutivo na bancada, a ida do T10 e o S3. Em
hardware, a carga de 0,12 Ω do SCT013 usa 0,2 % da faixa a 100 A; uma de ~10 Ω daria +38 dB de sinal (decisão de
projeto; pede recalibrar). [11/11/2026: a carga da placa já é de ~100 Ω (50,9 mV/A medidos); esta proposta perdeu o
objeto, e a questão virou a escolha da faixa: ±2,56 V satura acima de 50 A de pico.]

Depois: o S3 (usar a fase na correção).

### Buffers da DDR (avaliação de 22/10/2026)

Dois buffers de 1.048.576 amostras (2 MB cada), nos 16 MB reservados. A 400 kS/s, cada um enche em 2,6 s.

* **O barramento não depende do tamanho do buffer, só da taxa.** A PRU escreve 2 bytes por amostra (0,8 MB/s a
  400 kS/s): uma fração mínima da DDR. A cópia do ARM (2 MB por bloco) não atrasou nenhum quadro no T7f: a cauda
  do quadro era o dado (F15), e com um `dd` enchendo a DDR a folga mudou 1 ciclo.
* **A margem do ARM** é o tempo de um bloco (2,6 s a 400 kS/s) contra a cópia e o `fwrite` de 2 MB (dezenas de ms,
  para o cache de páginas do Linux). Desde 22/10 o `ler_adc` imprime o pior tempo e a margem (`ARM: ...`). Nenhum
  buffer foi sobrescrito em captura nenhuma, inclusive 5 min a 312,5 kS/s com a DDR ocupada.
* **Mais buffers** (4 de 2 MB, por exemplo) só aumentariam a tolerância a uma parada longa do ARM (de 2,6 para
  7,9 s): mexe na PRU e no `ler_adc`, e só vale se a margem medida for pequena ou se aparecer um sobrescrito.
  **Buffers maiores** pioram as capturas curtas (1 bloco = o mínimo: a calibração de sonda dura um bloco por ponto).
* **Desde 05/12/2026 (F4, v1.1.5)** o bloco é escolhido a cada captura: o automático é de ~0,25 s, e as duas
  regiões de 2 MiB ficam como o teto. Com o bloco curto, a tolerância dos 2 buffers a uma parada do ARM cai para
  ~0,25 s; quem a devolve é a fila de 32 MiB na RAM (41,8 s a 400 kS/s), que a cópia enche e uma thread esvazia: um
  `fwrite` de 407 ms no cartão, com blocos de 250 ms, passou sem perda.
* **O limite real das capturas longas é o disco da placa:** ~1,4 GB livres, 0,8 MB/s a 400 kS/s, ~30 min. 1 h
  (F13) pede outro destino (um pendrive, ou a gravação pela rede).

---

## Regras para quem for implementar

* Mudança no `spi_core.asm` só está pronta depois de montada com `clpru` e validada no hardware; o simulador
  (`tests/firmware/test_pru_asm.py`) confere a lógica e a grade de tempo em ciclos, não a latência real.
* O formato das **amostras** do `.bin` não muda (2 bytes por amostra, intercaladas); o cabeçalho pode crescer por
  versão, e o Python continua lendo todas as anteriores.
* Nada que rode por amostra na PRU deve ficar entre a espera e a descida do CS: o que precisa rodar por amostra vai
  na folga **antes** da espera (não muda o instante da amostra); o resto, na troca de buffer.
