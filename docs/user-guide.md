# Guia de uso

Passo a passo para quem vai **operar** o SH-Analyzer: capturar na BeagleBone, analisar no computador e calibrar sondas de corrente. Para uma visão geral do projeto, comece pelo [`README.md`](../README.md).

**Índice**

1. [O fluxo em resumo](#o-fluxo-em-resumo)
2. [Preparar a BeagleBone](#preparar-a-beaglebone)
3. [Capturar com `ler_adc`](#capturar-com-ler_adc)
4. [Levar a captura para o computador](#levar-a-captura-para-o-computador) e [onde guardar os dados](#onde-guardar-os-dados)
5. [Analisar com `adc_tool.py`](#analisar-com-adc_toolpy)
6. [FFT ou Welch?](#fft-ou-welch)
7. [Sondas de corrente: calibração e correção](#sondas-de-corrente-calibração-e-correção)
8. [Medir uma captura para o relatório: `medir_captura.py`](#medir-uma-captura-para-o-relatório-medir_capturapy)
9. [Guardar as capturas sem perdas: `compactar_amostras.py`](#guardar-as-capturas-sem-perdas-compactar_amostraspy)
10. [O arquivo `.bin`](#o-arquivo-bin)
11. [Utilitários](#utilitários)
12. [Problemas comuns](#problemas-comuns)

Indo ao laboratório validar o projeto inteiro? Siga o [`lab-procedure.md`](lab-procedure.md): testes numerados, sinal a injetar em cada um, comandos e o que anotar.

> Os comandos `uv run scripts/...` deste guia são executados **a partir da raiz do repositório**, no computador (`./scripts/adc_tool.py ...` também funciona: o próprio script chama o `uv`). Os comandos `./setup.sh`, `./ler_adc` e `./coletar.sh sonda` são executados **na BeagleBone**, dentro da pasta `firmware/`.

---

## O fluxo em resumo

| Etapa | Onde | Ferramenta | Resultado |
|---|---|---|---|
| 1. Preparar | Computador → BeagleBone | `scripts/BeagleBone_Setup.sh preparar` | Relógio certo, firmware enviado, pinos configurados, firmware da PRU carregado, `ler_adc` compilado |
| 2. Capturar | BeagleBone | `firmware/ler_adc` | Arquivo `.bin` autodescritivo |
| 3. Transferir | Computador | `scripts/BeagleBone_Setup.sh trazer` (ou `scp`, ou a pasta do `montar`) | `.bin` no seu computador |
| 4. Analisar | Computador | `scripts/adc_tool.py` | Gráficos, lista de picos, CSV ou HDF5 |
| (extra) Calibrar sonda | BeagleBone + computador | `firmware/coleta/sonda.sh` → `scripts/gerar_perfil_sonda.py` | Perfil `.json` que corrige a resposta em frequência da sonda |
| (extra) Medir para o relatório | Computador | `scripts/medir_captura.py` | Números com unidade (ruído, THD, SINAD, ENOB, SFDR, continuidade, diafonia) e uma linha de CSV por canal |

---

## Preparar a BeagleBone

> [!WARNING]
> **Ligue a fonte de 5 V na BeagleBone.** A placa de aquisição recebe o +5 V por um pino que a BeagleBone só energiza pela entrada da fonte: alimentada só pelo USB, ela liga, mas o ADC fica desligado (o `ler_adc` para com "o ADC não está respondendo"). O USB continua sendo a ligação com o computador.

**Antes de ligar:** conecte a placa de aquisição ao frontend analógico com o cabo mais curto possível. Jumpers longos acoplam ruído no barramento SPI e saturam as leituras do ADC.

**Pré-requisitos na BeagleBone:** `gcc` e o compilador `clpru` da Texas Instruments.

**Tudo o que se faz com a placa, do computador: `scripts/BeagleBone_Setup.sh`.** Rode-o sem argumentos para ver o estado dela (conexão, relógio, firmware lá × repositório, PRU, disco, capturas) e com `ajuda` para a lista de comandos. Para começar o dia, com a BeagleBone ligada por USB:

```bash
scripts/BeagleBone_Setup.sh preparar     # acerta o relógio, leva o firmware, compila e carrega a PRU
scripts/BeagleBone_Setup.sh ssh          # terminal na pasta do firmware, com o sudo liberado
```

| Comando | O que faz |
|---|---|
| `status` (o padrão) | O painel: conexão, relógio da placa contra o do computador, versão do firmware lá contra a do repositório, PRU0, espaço livre (em minutos de captura) e capturas na pasta do firmware |
| `preparar` | `hora`, `enviar` e `setup`, nessa ordem, e o `status` no fim |
| `hora` | Acerta o relógio da BeagleBone pelo do computador (o antigo `set_date.sh`) |
| `enviar [--setup] [--forcar] [--simular]` | Leva `firmware/` com a versão e um plano B do firmware que estava lá (abaixo) |
| `setup` | Roda o `setup.sh` lá: pinos, compilação e carga da PRU, sem pedir a senha do sudo |
| `ssh [comando]` | Abre um terminal na pasta do firmware, com `sudo` sem senha (para o `sudo ./ler_adc`); com um comando, só o roda lá (`ssh 'sudo ./ler_adc 100000 1 --blocos 3'`) |
| `trazer [padrão] [destino]` | Copia capturas (e pastas, como a `T7e_*` do `coletar.sh bancada`) da pasta do firmware (padrão `'*.bin'`) para o computador (padrão `$DIA`, ou a pasta atual) |
| `montar [pasta]` / `desmontar` | Monta o home da BeagleBone numa pasta do computador por `sshfs` (padrão `~/BeagleBone`; `sudo apt install sshfs`). Ele recusa uma pasta dentro do repositório: lá, um `git clean -xfd` apagaria arquivos **da placa** pela montagem |
| `configurar` | Grava IP, usuário, senha e as pastas em `~/.config/sh-analyzer/beaglebone.conf` (só você lê), para não informar de novo |

**Acesso, informado uma vez.** Padrões da imagem Debian da BeagleBone: `debian@192.168.6.2`, senha `temppwd` (também a do sudo). Em alguns sistemas a placa aparece em `192.168.7.2`: `--ip 192.168.7.2`. Para outros valores, `configurar` (grava), as variáveis `BBB_IP`, `BBB_USER`, `BBB_SENHA`, `BBB_SENHA_SUDO`, `BBB_PASTA`, `BBB_MONTAGEM` (valem sobre o arquivo) ou as opções `--ip`, `--usuario`, `--pasta` (valem sobre tudo). A senha nunca vai na linha de comando, onde `ps` a mostraria: o login SSH a recebe do próprio script (`SSH_ASKPASS`) e o sudo, de um arquivo em `/dev/shm` (RAM, só do usuário) que é apagado no fim de cada comando ou sessão. Com uma chave SSH autorizada (`ssh-copy-id debian@192.168.6.2`), o login nem usa senha. Uma conexão é reaproveitada pelos comandos seguintes por 2 minutos, porque a placa demora para abrir conexões.

**O que vai para a BeagleBone: só a pasta `firmware/`** (o `enviar`). Ela compila e roda o `ler_adc`, o código da PRU, o `setup.sh` e o `coletar.sh` (bash puro, com os modos em `coleta/`); a análise é toda no computador. O repositório inteiro e o `.git` só ocupariam o espaço das capturas. O `enviar` recusa se `firmware/` tem mudanças não commitadas (`--forcar` envia, marcando a versão com `-dirty`); escreve em `firmware/VERSAO` o `git describe` (é a versão que o `ler_adc` grava em cada captura, já que na BeagleBone não há `.git`); guarda o firmware que estava lá, **só o código**, em `~/firmware-anteriores/<data>_<versão>/` (o plano B); e copia os arquivos versionados de `firmware/` mais o `VERSAO`, numa conexão SSH só. Nada na BeagleBone é apagado, e capturas que estejam na pasta do firmware não são copiadas para o plano B. `--simular` mostra o que faria.

**O `setup.sh`** (o `setup`, ou `./setup.sh` lá, na pasta do firmware) faz, nesta ordem: configura os pinos SPI (`config-pin`), mostra a versão que vai compilar, recompila tudo (`make clean && make`, que gera `ler_adc` e `fw_pru.out`), copia o firmware para `/lib/firmware/am335x-pru0-fw` e reinicia a PRU pelo `remoteproc`. Ele para no primeiro erro (uma compilação que falha não carrega firmware velho na PRU) e, no fim, confere que a PRU ficou rodando; se não ficou, mostra as últimas mensagens do kernel (à mão: `dmesg | tail -n 20`). Rode-o de novo depois de cada reboot da placa e de cada mudança no firmware.

**Acerte o relógio** (o `hora`, que o `preparar` já faz). A BeagleBone não tem bateria de RTC, então depois de ligada ela pode estar com a data errada, e o `timestamp` gravado no cabeçalho de cada captura sairia errado. O `hora` envia o instante do computador em UTC (vale qualquer que seja o fuso dela), desconta o tempo que o sudo levou e diz quanto o relógio estava errado. O `coletar.sh sonda` avisa quando o relógio marca um ano antes de 2024.

---

## Capturar com `ler_adc`

```bash
sudo ./ler_adc [frequencia_hz [lista_de_canais]] [opções]
```

`sudo` é necessário porque o programa acessa a PRU, os pinos e `/dev/mem`. `./ler_adc --help` mostra as opções.

| Argumento | O que faz |
|---|---|
| `frequencia_hz` | Frequência **total** de amostragem, de 1 a 500000 Hz. Com mais de um canal, ela é dividida entre eles. **Opcional:** sem ela (nenhum argumento, ou o primeiro já é uma opção), **400000** (200 MHz ÷ 500, exata, com o SPI rápido: o padrão desde 22/10/2026; antes, 312500). A lista de canais só vem depois dela |
| `lista_de_canais` | Canais do ADS8688 separados por vírgula, sem espaços (ex.: `0,1,3`). Sem ela, captura só o **canal 1** |
| `--blocos N` | Captura exatamente N blocos e para. `N=0` captura até você apertar `Ctrl+C`. Padrão: 1 bloco |
| `--duracao T` | Alternativa a `--blocos`: captura por um tempo (`600`, `10m`, `1.5h`; sem sufixo = segundos). As duas flags são mutuamente exclusivas |
| `--amostras-por-bloco N\|auto` | O tamanho de cada bloco (o buffer da PRU), nas amostras de todos os canais: de 1024 a 1048576, arredondado para cima a quadros inteiros dos canais (o `ler_adc` avisa), ou `auto`: ~0,25 s à taxa pedida e, com `--duracao`, blocos iguais que somam a duração. Padrão: `auto` com `--duracao`; o bloco inteiro de 1048576 com `--blocos` ou sem os dois (o de antes da v1.1.5, que os roteiros do `coletar.sh` usam). Nada aparece, nem a primeira linha do progresso nem o arquivo, antes de o primeiro bloco encher: a 20 kS/s, o bloco inteiro leva 52 s, e o automático, 0,25 s (desde 05/12/2026) |
| `-o ARQUIVO` | Nome do `.bin` de saída. Sem ele: `captura_AAAAMMDD_HHMMSS.bin` (hora local) |
| `-t "título"` | Título curto gravado no cabeçalho (até 127 bytes em UTF-8) |
| `-d "descrição"` | Descrição gravada no cabeçalho (até 271 bytes). Texto maior que o limite é **erro**, não é truncado |
| `--grandeza C:G[,...]` | Grandeza de cada canal: `tensao`, `corrente` ou `temperatura` (ex.: `0:tensao,1:corrente`). Canal não citado = `tensao` |
| `--sonda C:ID[,...]` | Id da sonda usada em cada canal (ex.: `1:fluke_i30_01`), até 31 caracteres. É só um texto no cabeçalho; a correção é feita depois, no `adc_tool.py` |
| `--faixa-adc C:V[,...]` | **Faixa de entrada do ADC** de cada canal, como fundo de escala total em Volts: `20.48` (±10,24 V, o padrão), `10.24` (±5,12 V) ou `5.12` (±2,56 V). Ex.: `0:20.48,1:5.12`. Canal não citado = `20.48`. Veja [Faixa de entrada do ADC](#faixa-de-entrada-do-adc) |
| `--spi MODO` | `rapido` (o padrão desde 22/10/2026: SCLK de ~15,4 MHz, período constante até ~419 kS/s, validado no T7g) ou `lenta` (o SPI de antes: ~10,7 MHz, até ~328 kS/s). No rápido, cada bit é lido 60, 75 e 90 ns depois da borda do SCLK que o lança (fases A, B e C); grava-se a B (a mesma latência do padrão), ou a pedida em `rapido:a`/`rapido:c`, e o fim da captura diz em quantos quadros as outras discordaram: a margem de tempo do SDO, medida pela PRU. Vai para o cabeçalho (versão 7) |
| `--forcar-taxa` | Aceita uma frequência acima do **teto da PRU** (419287 Hz com o SPI rápido e 327868 com o lento, nas esperas de CS padrão; esperas maiores baixam o teto). Sem ela, desde 23/10/2026, o `ler_adc` recusa: acima do teto as amostras saem atrasadas e a taxa real fica menor que a do cabeçalho (pedir 500000 dava ~430 kS/s gravados como 500 kS/s). Só para varreduras que medem o teto, como o `coletar.sh bancada` |
| `-v`, `--verbose` | Mostra também os detalhes: a configuração da PRU, os pinos, a DDR, o cabeçalho, cada bloco (fora de um terminal) e os tempos de gravação do ARM. Sem ela, só o que importa: a configuração, a barra de progresso, os avisos e o resumo final |
| `--atraso-cs S,H,A` | Atrasos do CS em cada amostra, em passos de 10 ns: CS descendo → 1º clock, último clock → CS subindo, CS alto entre amostras. Padrão `3,1,3` (30/10/30 ns, o mínimo do datasheet, desde 21/10/2026; era `200,100,100`, 2/1/1 µs). Esperas maiores só alongam o quadro e baixam a taxa máxima. Veja [Integridade e taxa máxima](#integridade-da-captura-e-taxa-máxima) |

Exemplos:

```bash
sudo ./ler_adc 102400                                   # 1 bloco, canal 1, nome automático
sudo ./ler_adc 102400 0,1,3 --blocos 5                  # 5 blocos, 3 canais
sudo ./ler_adc 102400 --blocos 0                        # indefinido, até Ctrl+C
sudo ./ler_adc 102400 --duracao 10m -o ensaio_bancada.bin \
    -t "Ensaio de bancada" -d "Sinal de 15 kHz injetado no canal 1"
sudo ./ler_adc 102400 0,1 --grandeza 0:tensao,1:corrente --sonda 1:fluke_i30_01
sudo ./ler_adc 100000 0,1 --faixa-adc 0:20.48,1:5.12   # canal 0 em ±10,24 V, canal 1 (sinal pequeno) em ±2,56 V
```

### O que aparece no terminal

```
ler_adc · SH-Analyzer · firmware v0.7-12-gabc1234
  Arquivo      SH_2026-10-23/S0_60Hz.bin
  Título       S0 60 Hz
  Taxa         400000 S/s (SPI rápido, fase B)
  Canal 1      tensão, ±2.56 V, sonda cadeia_tensao_fase
  Duração      12 blocos = 31.46 s (pedida: 30 s)

  Capturando  ████████████░░░░░░░░░░░░  6/12 blocos · 15.7 de 31.5 s
```

e, no fim:

```
✓ Captura concluída
  Arquivo      SH_2026-10-23/S0_60Hz.bin (12 blocos, 31.46 s, 24.0 MiB)
  Integridade  tudo certo: 0 amostras atrasadas, 0 buffers sobrescritos, 0 quadros com ruído no SDO
  Grade        exata: folga mínima 18 ciclos (90 ns), período constante até 414938 S/s
  SPI          rápido, fase B gravada; divergências de leitura: 0 na fase A e 0 na C
  Taxa medida  399931 S/s pelo relógio do ARM (-0.02 % da pedida)
```

* **Avisos e erros** saem no stderr, com `Aviso:` ou `Erro:` na frente; o resto, no stdout. Num terminal há cores e a
  barra de progresso; fora dele (num log, no `coletar.sh`), o texto sai limpo. O `coletar.sh` lê as linhas
  `Integridade`, `Grade`, `SPI` e `Taxa medida` do resumo.
* **O resultado** é `✓ Captura concluída`, `! Captura concluída, com avisos` (amostras atrasadas ou ruído no SDO),
  `! Captura interrompida antes do fim` (Ctrl+C numa captura com tamanho definido) ou `✗ ...` (amostras perdidas, erro
  de escrita, ADC sem resposta).
* **Códigos de saída:** 0 ok, 1 erro, 2 argumento inválido, 3 buffers sobrescritos (amostras perdidas: refaça), 4 ADC
  sem resposta e 5 captura **interrompida** por um sinal (Ctrl+C, `kill`, a queda da conexão) antes dos blocos
  pedidos: o arquivo fecha inteiro, mas mais curto (com `--blocos 0`, "até Ctrl+C", o código é 0). O `coletar.sh`
  refaz uma captura assim no `--continuar`. O 6 é o da saída contínua: quem recebia parou. O 7: outra captura está
  com a PRU (com o `--sem-fila`, ou o `--esperar-no-maximo` venceu); nada foi gravado.
* **Uma captura por vez** (desde a v1.1.5): o `ler_adc` pega a trava `/run/lock/ler_adc.lock` antes de tocar na PRU e
  grava nela o pid, o arquivo e a hora. Com outra captura rodando, ele avisa de quem é e **espera na fila** (o Ctrl+C
  desiste sem tocar na PRU); o `--sem-fila` sai na hora e o `--esperar-no-maximo T` desiste depois de T segundos, os
  dois com o código 7. O `verificar` também espera a vez. Duas capturas ao mesmo tempo misturavam os blocos das duas.
* **A saída contínua** (`-o -`, desde 16/11/2026): a captura vai pelo stdout, para um pipe ou o `ssh`, sem o limite do
  cartão: o cabeçalho provisório, os blocos à medida que ficam prontos e o cabeçalho final **depois** do último bloco
  (um pipe não volta ao começo). Quem recebe põe os 4 096 bytes do fim no início e os tira do fim, e o arquivo é o que
  o `-o ARQUIVO` gravaria, menos os campos do disco (o de quem recebe, que o `ler_adc` não vê). O texto do `ler_adc`
  vai todo para o stderr, e num terminal o `-o -` é recusado. Se quem recebe parar (a conexão caiu), ou sumir sem
  fechar (o cabo USB que sai: nada anda por 10 s, ou por 2 s depois de um Ctrl+C), a PRU para, o código é 6, e do
  outro lado a captura vai até o último bloco que chegou inteiro, sem o cabeçalho final. À mão:

  ```bash
  ssh debian@192.168.6.2 'sudo ~/firmware/ler_adc 400000 1 --duracao 10m -o -' > fluxo.bin
  { tail -c 4096 fluxo.bin; tail -c +4097 fluxo.bin | head -c -4096; } > captura.bin
  ```

* **`--progresso-json`:** uma linha JSON por evento no stderr, para um programa acompanhar a captura (a interface
  gráfica): `{"evento":"inicio",...}` com a configuração, o identificador da captura e o protocolo da PRU, um
  `"bloco"` por bloco com os contadores de integridade acumulados (os do cabeçalho, com a grade de tempo) e as amostras
  saturadas por canal, e o `"fim"` com o código, o motivo e o CRC das amostras. O texto para humanos continua, em linhas que não começam com `{`; a barra sai.
* **O sinal de cada canal no resumo** (cabeçalho versão 9): `Canal 1  de -0.5142 a +0.5194 V no pino (1.0336 Vpp), média
  +2.73 mV, 365.5 mV rms sem o DC`, medido em todas as amostras, e um aviso se alguma bateu no fundo de escala
  (`o canal 1 SATUROU`). Com `--ganho C:G` (ex.: `--ganho 1:19.357,0:19.65`), o ganho de cada canal fica no cabeçalho
  e a análise o usa sem ninguém digitar de novo.
* **Capturas longas:** o arquivo pode passar de 2 GiB (~45 min a 400 kS/s; desde 11/11/2026), e no fim o `ler_adc`
  manda os dados para o cartão (`fsync`) antes de dizer `Captura concluída`. Um `SIGHUP` que já chega ignorado
  (`nohup`, ou o `coletar.sh`) não interrompe a captura.
* **O começo da captura vale:** desde 11/11/2026 (protocolo 5 da PRU) a PRU espera 2 ms depois de configurar o ADC,
  e o transitório de troca de faixa (~80 µs) não entra mais nas primeiras amostras. A hora do cabeçalho é a de quando
  a PRU é solta.

**O que o `ler_adc` confere sozinho, antes e durante a captura:**

* **Os pinos da PRU** (P9_28 a P9_31, os mesmos do `config-pin` do `setup.sh`). O `config-pin` se perde quando a
  BeagleBone reinicia: sem ele, a PRU chaveia pinos desligados e a captura sai **toda zerada**. O `ler_adc` lê o modo de
  cada pino onde o `config-pin` o grava (`/sys/devices/platform/ocp/ocp:P9_xx_pinmux/state`) e, se não for o da PRU,
  avisa e o configura de novo. Numa imagem sem esse caminho, só avisa que não deu para conferir.
* **A memória dos buffers** fora do Linux (`mem=496M` no `/boot/uEnv.txt`).
* **O ADC respondendo**, a cada bloco: 65536 amostras iguais seguidas só acontecem com o ADC mudo (a placa de
  aquisição sem alimentação: **pelo USB da BeagleBone ela fica desligada**, ligue a fonte de 5 V no conector; ou os
  pinos sem configuração) ou com a entrada saturada. A captura para com o código 4 e a causa provável.
* **A taxa** pedida contra o teto da PRU (ver `--forcar-taxa`) e o firmware da PRU contra o do `ler_adc` (o protocolo).

### Faixa de entrada do ADC

O ADS8688 converte cada canal em 16 bits dentro de uma **faixa de entrada** programável **por canal**. Quanto menor a faixa, menor o degrau de quantização (LSB) em Volts, e o mesmo sinal é medido com mais resolução:

| `--faixa-adc` (fundo de escala total) | Faixa de entrada | LSB (16 bits) | Quando usar |
|---|---|---|---|
| `20.48` (padrão) | ±10,24 V | 312,5 µV | Sinais que chegam perto de 10 V de pico (o canal de tensão da rede, depois do divisor) |
| `10.24` | ±5,12 V | 156,3 µV | Sinais de até ~4,5 V de pico |
| `5.12` | ±2,56 V | 78,1 µV | Sinais de até ~2,2 V de pico: saída de sondas de corrente e sensores de mV |

* **Escolha a menor faixa que comporta o pico do sinal, com 10 a 20% de margem.** Faixa maior que o necessário desperdiça resolução; faixa menor corta o sinal (o ADC satura em 0 ou 65535 e a captura perde a forma de onda). O erro de quantização cai exatamente na proporção da faixa (4x entre `20.48` e `5.12`); o ruído do próprio ADC cai menos, porque o SNR típico do datasheet também cai um pouco nas faixas menores (92, 91 e 89 dB). Meça o ganho real no passo T2 do [roteiro de laboratório](lab-procedure.md).
* **O que o programa faz.** A PRU escreve a faixa de cada canal habilitado nos registradores `RANGE_SELn` do ADC **a cada captura** (o ADC guarda o valor entre capturas) e o `ler_adc` grava o código no cabeçalho (desde a versão 3). Sem `--faixa-adc`, todos os canais ficam em `20.48`, o padrão de fábrica do ADC. Conferido em bancada (19/10/2026): a tensão no pino sai a mesma nas três faixas, a 0,08 %.
* **Ao trocar a faixa, descarte o começo.** Se a faixa de um canal mudou em relação à captura anterior, o começo desse canal é um transitório de até ~1 V enquanto o ADC se acomoda: cai abaixo de 1 LSB em ~80 µs (as primeiras ~8 amostras a 100 kS/s; é um tempo, o mesmo com 1 e 2 canais). Sem troca de faixa, não há transitório. O `medir_captura.py` pula os primeiros 200 µs sozinho (`--inicio 0` mede tudo). O `adc_tool.py`, que também converte e exporta, não descarta nada, mas avisa quando o começo foge do resto e diz de onde começar (`--inicio N`). Sem isso, o ruído medido sai 7 a 8 vezes maior.
* **Na análise, não precisa informar.** O `adc_tool.py`, o `medir_captura.py` e o `gerar_perfil_sonda.py` convertem cada canal em Volts com a faixa gravada no cabeçalho. Um `--faixa` digitado **vence**, mas avisa se divergir do cabeçalho. Capturas de versão 1 ou 2 do cabeçalho não registram a faixa. O firmware dessa época nunca a mudava, então as ferramentas assumem a faixa de reset do ADC, ±10,24 V (`--faixa 20.48`), conferida no T0. Até out/2026 assumiam 10.24, o que as lia com **metade** do valor: números antigos tirados dessas capturas precisam ser refeitos.
* As faixas unipolares do ADS8688 (0 a 5 V, 0 a 10 V) **não** são suportadas: o pós-processamento assume saída bipolar, com 0 V no meio da escala.

### Integridade da captura e taxa máxima

Enquanto captura, a PRU conta três coisas que indicariam dados ruins, sem custo para a amostragem (as contas ficam na folga entre uma amostra e a espera pela próxima, e só são publicadas a cada bloco). O `ler_adc` avisa quando um deles aumenta, mostra os três na linha `Integridade` do resumo e os grava no cabeçalho (versão 4):

| Contador | O que significa | O que fazer |
|---|---|---|
| amostras atrasadas | A PRU chegou atrasada para tomar a amostra: a taxa pedida passou do que ela alcança (~419 kS/s com o SPI rápido e as esperas padrão; o `ler_adc` recusa acima disso sem `--forcar-taxa`) ou ela foi segurada. A taxa real do arquivo é **menor** que a do cabeçalho | Peça uma taxa menor (o padrão, 400 kS/s, ou uma exata abaixo do teto) |
| buffers sobrescritos | A PRU começou a reescrever um bloco que o ARM ainda não tinha gravado: amostras **perdidas**. O `ler_adc` sai com código 3 | Refaça a captura; veja se o cartão SD está lento ou o sistema sobrecarregado |
| quadros com ruído no SDO | O ADC mantém a linha de dados em 0 durante o comando de cada amostra; um 1 ali é ruído ou reflexo na ligação (o problema histórico dos jumpers longos) | Confira a ligação ADC ↔ BeagleBone; essas amostras são suspeitas |

No fim, o `ler_adc` também mostra a **taxa real** (linha `Taxa medida`), medida pelo relógio do ARM entre o primeiro e o último bloco (precisa de 2 blocos ou mais; incerteza ~0,02 %), e a grava no cabeçalho (versão 5, com a versão do firmware que fez a captura, a da primeira linha do `ler_adc`; o `adc_tool.py info` mostra as duas).

**A grade de tempo (firmware de 22/10/2026).** A PRU solta cada amostra num ciclo exato da grade de `200 MHz ÷ ticks`: ela espera os ciclos que faltam, em vez de sondar o relógio (o jeito antigo dava ~8,5 ns rms de jitter). E mede quanto sobrou: a linha `Grade` do resumo é

```
  Grade        exata: folga mínima 18 ciclos (90 ns), período constante até 414938 S/s
```

A **folga mínima** é o que sobrava, no pior momento da captura (em geral, uma troca de buffer), entre o fim do trabalho de uma amostra e o instante da seguinte. Maior que 0, sem amostra atrasada, quer dizer que **todas** as amostras saíram no ciclo exato. A PRU a publica logo depois de cada bloco (já com a troca de buffer) e ela vai para o cabeçalho (versão 6 em diante). A 312,5 kS/s, com o firmware de 22/10/2026 (quadro fixo), espere de 29 a 40 ciclos, com qualquer sinal (no SPI rápido, ~160). Com `-v`, a linha `gravação no ARM` diz quanto o ARM levou para gravar um bloco, em média e no pior, contra o tempo de encher um, e a linha `a fila de gravação` até quantos blocos esperaram juntos na fila da RAM, com a folga em segundos. Desde 05/12/2026 o `ler_adc` só copia cada bloco da DDR para essa fila e devolve o buffer à PRU; uma thread grava a fila no cartão ou na saída (32 MiB, até 1/4 da memória livre). Um cartão ou um cabo que travem por um instante enchem a fila, e não os 2 buffers da PRU (com o bloco de 0,25 s, uma trava de 0,5 s já sobrescreveria um). A média perto do tempo de um bloco, ou a fila passando da metade, viram um aviso. Se o `ler_adc` disser `o firmware da PRU não é o deste ler_adc`, a PRU ficou com outra versão: `./setup.sh` na pasta `firmware/` (ou `scripts/BeagleBone_Setup.sh enviar --setup` no computador). O `adc_tool.py`, o `medir_captura.py` e o `gerar_perfil_sonda.py` avisam quando um contador do cabeçalho não é zero, e a calibração de sonda descarta a captura com amostras perdidas ou atrasadas.

**O que limita a taxa.** Cada amostra leva ~7 µs na PRU: ~3 µs são os 32 clocks do SPI (feitos em software) e ~4 µs são três esperas do CS (2, 1 e 1 µs), calibradas na época do problema dos jumpers. O datasheet do ADS8688 pede só 30, 10 e 30 ns. Com `--atraso-cs` dá para medir em bancada até onde elas podem cair (teste T7e, método 4, do [roteiro](lab-procedure.md), com a tabela de quanto cada conjunto rende); só reduzi-las levaria o teto de ~140 para ~330 kS/s, e 250 kS/s é o teto prático com folga. Valores reduzidos são **experimentais**: confira o ruído, a distorção e a continuidade antes de usar uma captura feita assim.

### Números úteis

* **1 bloco** = as amostras do `--amostras-por-bloco` (somando todos os canais): ~0,25 s no `auto` (100.000 amostras a 400 kHz totais, 5.000 a 20 kHz); 1.048.576 no `--blocos` sem a opção (10,24 s a 102,4 kHz totais).
* **Tamanho do arquivo:** cada amostra ocupa 2 bytes. A 102,4 kHz são ~200 kB/s, ou cerca de 700 MB por hora.
* **Frequência efetiva por canal** = frequência total ÷ número de canais. A **Nyquist** de cada canal é metade disso. Exemplo: 5 canais a 102,4 kHz totais dão 20,48 kHz por canal e Nyquist de 10,24 kHz. Para enxergar supraharmônicos mais altos, use poucos canais ou aumente a frequência total.

### A ordem dos canais

O ADS8688 varre os canais habilitados **sempre em ordem crescente**, não na ordem digitada. O `ler_adc` ordena a lista e imprime a ordem real. Você não precisa se preocupar com isso na análise: o cabeçalho da captura já guarda a ordem correta.

---

## Há supraharmônicos? `ler_adc verificar`

Um testador rápido, sem arquivo e sem análise no computador. Ligue o sinal ao canal e rode:

```bash
sudo ./ler_adc verificar
```

Em ~8 s, ele escreve no **stdout só `1`** (há supraharmônicos de 2 a 150 kHz) ou **`0`** (não há). O relatório, com o
que achou, vai para o **stderr**. No terminal aparecem os dois; num script, `x=$(sudo ./ler_adc verificar)` guarda só
o número.

**Como ele decide:**

1. **Captura 1 bloco em cada taxa:** 400 e 312,5 kS/s por padrão, no canal 1 e na faixa de ±10,24 V. A PRU é
   reiniciada entre as taxas. Nada é gravado.
2. **Espectro de cada bloco:**
   - um passa-alta em 1 kHz tira a fundamental e os harmônicos baixos;
   - a média de |FFT|² vem de 63 segmentos de 16384 amostras, com a janela Blackman-Harris;
   - a resolução fica em 24 Hz.
3. **Bandas e piso:** o espectro é dividido em bandas de 200 Hz, as da IEC 61000-4-7. O piso de cada banda é a
   mediana das 50 vizinhas de cada lado (±10 kHz). O piso do ADC cai ~15 dB de 2 a 130 kHz, e um piso único acusaria
   o começo da faixa.
4. **Componentes:** são as bandas que ficam **15 dB acima do piso local**, agrupadas quando vizinhas.
5. **Conferência entre as taxas.** Uma componente só **conta** se aparecer na mesma frequência **em todas as
   taxas**. Se ela muda de lugar com a taxa, é a **imagem (aliasing)** de um sinal acima da Nyquist e não conta. O
   relatório diz a frequência verdadeira que explica as posições: por exemplo, um tom de 270 kHz aparece em 130 kHz a
   400 kS/s e em 42,5 kHz a 312,5 kS/s.
   - O que aparece numa taxa só, sem explicação, também não conta e é listado: pode ser intermitente.
6. **Saturação é erro.** Uma entrada que bate no fundo de escala dá erro, porque os cortes criariam harmônicos que
   pareceriam supraharmônicos.

**Os padrões foram calibrados nas capturas de 23/10/2026**, a ±2,56 V e 400 kS/s:

| Captura | Maior excesso sobre o piso | Resultado |
|---|---|---|
| 60 Hz limpo, 16 Vpp | +3,6 dB | 0 |
| Gerador desligado ligado ao divisor (captação) | +8,6 dB em 18 kHz | 0 |
| 9 kHz com 5 mVpp na entrada do divisor (−70 dBc) | +22,8 dB | 1 |
| 25 kHz com 0,16 Vpp | +51,7 dB | 1 |
| Tom de 270 kHz, a 400 e a 320 kS/s | +35 dB, mas em 130 e em 50 kHz | 0: imagem de ~270 kHz |

| Opção | O que faz |
|---|---|
| `--canal N` | O canal (padrão: 1, o de tensão) |
| `--faixa-adc V` | A faixa total, sem o canal: `20.48` (padrão; a rede de 127 V pelo divisor usa 91 % dela), `10.24` ou `5.12` (a sonda de corrente) |
| `--taxas F,F[,...]` | As taxas totais (padrão `400000,312500`; até 4). Cada uma precisa ter a Nyquist acima de `--ate`. Com uma taxa só, não há a conferência de aliasing, e ele avisa |
| `--de HZ`, `--ate HZ` | A faixa analisada (padrão: 2 kHz e 150 kHz; aceita `9k`). `--de 9k` deixa de fora a faixa de 2 a 9 kHz, onde ficam os harmônicos de ordem alta da rede |
| `--limiar DB` | Quanto acima do piso local (padrão 15). Com 10, a captação da bancada já conta |
| `--ganho G` | Unidades na entrada por volt no pino (ex.: `19.357` no divisor). O relatório estima o nível de cada componente na entrada, descontando o filtro do ADC pelo modelo do T3f |
| `--spi`, `--atraso-cs` | Como na captura |
| `-v` | Mostra também as 5 bandas mais altas de cada taxa, mesmo abaixo do limiar, e os detalhes da placa |

**Códigos de saída:**

| Código | Significado |
|---|---|
| 0 | A verificação foi feita, e o resultado está no stdout |
| 1 | Erro, incluindo a entrada saturada |
| 2 | Argumento inválido |
| 4 | ADC sem resposta |
| 5 | Interrompida |

Fora o 0, o stdout fica vazio.

**Limites:**
- **Em ±10,24 V, a sensibilidade estimada é de ~2 mV rms em 5 kHz e de ~10 mV rms em 100 kHz** na entrada do
  divisor. A conta usa o piso das capturas de 23/10, a ±2,56 V, levado para essa faixa, e o filtro do ADC. Em
  ±2,56 V, é 4 vezes mais sensível.
- **Na rede, os harmônicos de 60 Hz acima de 2 kHz contam**, porque fazem parte da faixa de 2 a 150 kHz. Para ver
  só o que vem acima, use `--de 9k`.
- **Uma emissão larga, que suba o piso por mais de ±10 kHz,** fica parecida com o próprio piso e pode passar.
- **Um sinal cuja imagem cai no mesmo lugar nas duas taxas** (356,25 kHz cai em 43,75 kHz a 400 e a 312,5 kS/s)
  conta como real. Uma terceira taxa (`--taxas 400000,312500,320000`) desfaz a coincidência.

---

## Coletar dados: `coletar.sh`

O `ler_adc` faz uma captura. O `coletar.sh` (na pasta do firmware, na BeagleBone) faz as **coletas**: chama o `ler_adc`
do jeito certo para cada finalidade, confere cada captura, grava tudo numa pasta própria e diz, no fim, o comando de
análise no computador. **Sem opções, cada modo usa a configuração que dá uma boa análise depois** (mais taxas, mais
tempo, todas as faixas, conforme o caso).

```bash
./coletar.sh --help
```

| Modo | Para quê | Sem opções | Pasta | Análise no computador |
|---|---|---|---|---|
| `conferir` | **Antes de uma série de capturas** e depois de mexer na bancada: o firmware, os pinos e o ADC respondendo; o nível (Vpp), o offset e o ruído do sinal; a frequência; a menor faixa que o comporta; com `--esperado-vpp` e `--esperado-hz`, se o sinal é o que o gerador manda; e o que o cabeçalho guarda do sistema (a placa, a imagem, o kernel, o relógio, o disco) | canal 1, 400 kS/s, ±10,24 V, 1 bloco (~10 s) | `conferencia.bin` | — (o veredito sai no terminal; código 1 = algo errado) |
| `calibrar` | **A calibração da cadeia** (sonda + frontend + ADC), magnitude e fase, por ondas quadradas; com `--referencia`, dividida pela entrada medida no osciloscópio; com `--canal-referencia`, dois canais juntos e a razão entre eles ([`medir_fase.py`](#a-calibração-por-ondas-quadradas-medir_fasepy)) | 17 quadradas × 2 taxas × 2 faixas (±10,24 e ±2,56 V), 30 s cada (pede cada uma; ~36 min) | `CAL_*` | `medir_fase.py`, uma vez por faixa |
| `sonda` | A calibração por senoides, ponto a ponto ([Passo 1](#passo-1-coletar-os-pontos-na-beaglebone)): o ganho em baixa frequência (o K) e a conferência da curva do `calibrar` | interativo | `capturas/<id>/` | `gerar_perfil_sonda.py` |
| `aliasing` | O mesmo sinal em várias taxas, para separar componentes reais de imagens ([abaixo](#real-ou-imagem-adc_toolpy-aliasing)) | 400, 390,625 e 320 kS/s, 10 s cada, faixa automática | `ALS_*` | `adc_tool.py aliasing` |
| `ruido` | O piso de ruído com a entrada em curto | as 3 faixas, 400 kS/s, 4 blocos cada (pede o curto) | `RUIDO_*` | `medir_captura.py --sem-tom` |
| `teto` | A maior taxa com toda amostra na grade, por varredura em frequência, e a taxa de trabalho | SPI rápido e lento, margem de 10 ticks | `TETO_*` | — (`teto.csv`) |
| `bancada` | As varreduras de hardware do T7: esperas do CS, taxa, grade (`--grade`), SPI (`--spi`), limite (`--limite`), validação (`--validar`) | as partes A, B, D e C (~100 capturas, pede o curto) | `T7e_*`, `T7f_*`, `T7g_*` | `medir_captura.py` |

**Cada captura é conferida na hora** (desde 11/11/2026). Nos modos em lote (`calibrar`, `bancada`, `aliasing`,
`ruido`), o script mede o sinal de cada `.bin` logo depois de gravá-lo e mostra o pico a pico no pino e a frequência
(`· 1.033 Vpp, 256.0 Hz`); os dois vão para o `resumo.csv` (colunas `vpp_pino_v`, `freq_medida_hz` e `sinal`). Ele
acusa: a **frequência** diferente da quadrada pedida (ou do tom de 10 kHz da bancada) em mais de 1 %; o **nível** fora
de ±25 % do esperado (na tensão, os Vpp pedidos pelo divisor de 19,357; na corrente, o `--esperado-vpp`: o pico a pico
no pino com a quadrada de 20 Vpp); sem nível esperado, o **sinal fraco** (menos de 1 % da faixa); a **saturação**; e
sinal numa entrada que devia estar em **curto**. Se a 1ª captura depois de uma pausa não bate, ele para e pergunta:
Enter **repete** a captura (depois de corrigir a bancada), `s` segue assim mesmo (a captura fica marcada e é listada
no fim) e `p` pula a parte. Sem ninguém no terminal, ele segue.

```bash
./coletar.sh conferir --faixa 5.12 --esperado-vpp 16 --ganho 19.357 --esperado-hz 256   # 16 Vpp e 256 Hz no divisor: chega certo?
./coletar.sh aliasing --grandeza 1:tensao --sonda 1:cadeia_tensao_fase
./coletar.sh teto
./coletar.sh calibrar --referencia --simular
```

* **Cada modo tem a sua ajuda:** `./coletar.sh aliasing --help`.
* **Os modos em lote** (`calibrar`, `aliasing`, `ruido`, `bancada`) gravam a pasta com as capturas, o `log.txt` (tudo o
  que o `ler_adc` disse) e o `resumo.csv` (uma linha por captura: integridade, folga da grade, taxa medida, divergências
  do SPI). `--simular` mostra o plano, o tempo e o espaço sem capturar. Se a conexão cair, a coleta segue até a próxima
  pausa e para; `--continuar` retoma a última do modo (ou uma pasta dada), com as mesmas opções e a mesma faixa.
* **Faixa automática** (`aliasing`, o padrão): uma captura curta em ±10,24 V e a menor faixa em que o pico de todos os
  canais cabe com 15 % de folga. Fica gravada em `faixa_automatica.bin`, na pasta da coleta.
* **O `teto`** estima o teto pela folga que a PRU publica numa taxa folgada, varre 1 tick (5 ns) por vez a partir de
  um pouco acima da estimativa até duas taxas seguidas com amostras atrasadas e confirma o teto com uma captura longa
  (10 blocos). A taxa de trabalho é a maior taxa exata (200 MHz ÷ ticks inteiro) com a margem pedida (`--margem`).
  O quadro da PRU não depende do sinal: qualquer entrada serve.
* **O `sonda`** roda como root (o `coletar.sh` o chama com `sudo`); os outros modos pedem o `sudo` uma vez, no começo.
* **O `bancada` e o `teto`** passam `--forcar-taxa` ao `ler_adc`: eles medem o teto de propósito. Os outros, não.

---

## Levar a captura para o computador

Qualquer cópia serve. O `trazer` copia da pasta do firmware, direto para a pasta de dados (abaixo):

```fish
scripts/BeagleBone_Setup.sh trazer 'T7*.bin' $DADOS/lab/(date +%F)
```

Com a placa montada (`scripts/BeagleBone_Setup.sh montar`), as capturas também aparecem em `~/BeagleBone/firmware/`: copie de lá. Analise sempre a cópia no computador, não o arquivo na montagem: pela rede, o `adc_tool.py` leria uma captura longa muito mais devagar, e a cópia é o seu backup.

### Onde guardar os dados

As capturas ficam **fora do repositório**, numa pasta própria. Dentro dele, mesmo ignoradas pelo `.gitignore`, um `git clean -xfd` (comum para "limpar" a cópia de trabalho) apagaria todas, sem aviso. Nada no código depende do caminho; os documentos usam a variável `DADOS` (no computador do projeto, `~/Documents/sh-analyzer-data`):

```fish
set -Ux DADOS ~/Documents/sh-analyzer-data    # uma vez: o fish guarda a variável
```

| Pasta | Conteúdo |
|---|---|
| `$DADOS/lab/AAAA-MM-DD/` | Um dia de bancada: os `.bin`, o `resultados.csv` do `medir_captura.py` e, em `capturas/<id>/`, as coletas do `coletar.sh sonda` |
| `$DADOS/legacy/` | Capturas anteriores ao roteiro de laboratório (firmware antigo) |

Os comandos `uv run scripts/...` continuam sendo executados na raiz do repositório, com os caminhos apontando para `$DADOS`. Os perfis de sonda gerados (`scripts/sondas/<id>.json`) são pequenos, fazem parte da configuração do instrumento e **ficam** no repositório. Para guardar um dia inteiro sem perdas e em pouco espaço, use o `compactar_amostras.py` (veja [Guardar as capturas sem perdas](#guardar-as-capturas-sem-perdas-compactar_amostraspy)) e mantenha o pacote em dois lugares.

---

## Analisar com `adc_tool.py`

```bash
uv run scripts/adc_tool.py captura.bin [opções]
```

O `uv` instala as dependências na primeira execução. Quando o `.bin` tem cabeçalho (todas as capturas feitas com o `ler_adc` atual têm), a frequência, os canais, a grandeza de cada canal e a sonda vêm de lá, e um resumo da captura é impresso antes da análise. O que você passar na linha de comando sempre tem prioridade sobre o cabeçalho.

A ferramenta tem três modos: **plotagem** (padrão), **conversão** `.bin` ↔ `.csv` e **exportação HDF5**. A referência completa de flags está em `uv run scripts/adc_tool.py --help`.

**Uma ferramenta, vários subcomandos.** O `adc_tool.py` é a porta de entrada de todas as ferramentas do computador:

| Comando | O que faz |
|---|---|
| `adc_tool.py captura.bin ...` ou `adc_tool.py analisar captura.bin ...` | A análise (esta seção): forma de onda, FFT, Welch, harmônicos, bandas IEC, espectrograma, picos, exportação |
| `adc_tool.py info *.bin [--estatisticas]` | O que cada captura é: cabeçalho, canais, faixa, integridade, CRC e, com `--estatisticas`, média, RMS, extremos, fator de crista e saturação por canal. Instantâneo, sem análise espectral |
| `adc_tool.py medir ...` | As métricas de bancada (o mesmo que `medir_captura.py`) |
| `adc_tool.py perfil ...` | O perfil de uma sonda (o mesmo que `gerar_perfil_sonda.py`) |
| `adc_tool.py compactar ...` | O arquivamento sem perdas (o mesmo que `compactar_amostras.py`) |
| `adc_tool.py lote receita.toml` | As mesmas análises em várias capturas, por uma receita (veja [O lote por uma receita](#o-lote-por-uma-receita)) |
| `adc_tool.py aliasing A.bin B.bin` | Separa componentes reais de imagens de aliasing com duas capturas do mesmo sinal em taxas diferentes (veja [Real ou imagem?](#real-ou-imagem-adc_toolpy-aliasing)) |

Os scripts separados continuam funcionando, e os comandos do roteiro de laboratório não mudam. Cada comando carrega só as bibliotecas que usa: o `--help` e o `info` não carregam o SciPy nem o matplotlib, e a análise sem gráfico não carrega o matplotlib.

**Sem gráfico.** `--sem-grafico` deixa só os números (no terminal e nas exportações), sem carregar o matplotlib: é o modo para processar muitas capturas, por SSH ou num servidor. Sem tela e sem `-o`, o gráfico é pulado sozinho, com um aviso. Numa captura longa, `--simplificar` desenha a forma de onda como envoltória mín/máx (veja [Plotagem](#plotagem)): o gráfico de 10 min cai de 26 s e 4,3 GB de RAM para 6 s e 1,6 GB.

### Plotagem

```bash
uv run scripts/adc_tool.py captura.bin                      # só a forma de onda no tempo
uv run scripts/adc_tool.py captura.bin --fft                # + espectro por FFT
uv run scripts/adc_tool.py captura.bin --welch              # + espectro médio (Welch)
uv run scripts/adc_tool.py captura.bin --fft -o grafico.png # salva em arquivo em vez de abrir a janela
uv run scripts/adc_tool.py captura.bin --inicio 50000 --fim 150000 --fft   # só um trecho (índices de amostra)
```

Numa captura de vários canais, `--inicio` e `--fim` contam amostras **brutas** (com 2 canais, 2 por instante). Se `--inicio` cair no meio de um ciclo de canais, ele é arredondado para baixo até o começo do ciclo (com aviso): senão um canal seria lido com o rótulo do outro.

**A taxa de amostragem usada é a que a PRU gera**, `200 MHz ÷ ticks` do cabeçalho, e não a pedida: as duas só diferem quando 200 MHz ÷ taxa não é inteiro (102,4 kS/s pedidos viram 102 406,55 Hz, +64 ppm), e a da PRU foi confirmada em bancada a 0,02 ppm (T4). A linha `usando a frequência:` diz qual foi usada. `--fs-pedida` volta à taxa pedida (o comportamento de antes de out/2026); `-f` vence as duas. O mesmo vale para o `medir_captura.py` e o `gerar_perfil_sonda.py`. Prefira taxas que dividem 200 MHz (100, 125, 200, 250 kS/s).

Sem `-o`, abre uma janela interativa. Em um computador sem tela (por exemplo, via SSH), use sempre `-o`.

**A forma de onda mostra todas as amostras do intervalo.** Com poucas amostras visíveis (até 400, num zoom ou num `--inicio`/`--fim` curto), cada uma ganha um marcador. Repare que as retas entre elas não são o sinal: um tom de 10 kHz a 100 kS/s tem só 10 amostras por ciclo, e as retas desenham um polígono, não a senoide, que está nas amostras (o espectro e o `medir_captura.py` a medem). Para uma captura longa (10 min a 100 kS/s são 60 milhões de amostras, ~30 s e ~4 GB de RAM para desenhar), `--simplificar` desenha a envoltória mín/máx de 20 000 pontos, como o modo de pico de um osciloscópio (nenhum pico some), e `--max-pontos N` escolhe outro tanto. Na janela, o zoom refaz o trecho visível: ampliada, a envoltória dá lugar às amostras de verdade. (Sem isso, ela viraria um zigue-zague com pontos só no máximo e no mínimo, parecido com uma onda triangular: foi o que aconteceu antes de out/2026, quando a envoltória era o padrão.)

### Vários canais

```bash
# Só os canais 0 e 3, sobrepostos no mesmo eixo
uv run scripts/adc_tool.py captura.bin --canais-exibir 0,3 --layout-canais sobrepostos --fft
```

Cada canal tem a sua própria análise espectral. `--layout-canais` aceita `separados` (um gráfico por canal, padrão) e `sobrepostos`.

### Converter amostras em unidades físicas

Por padrão, o código de 16 bits do ADC vira Volts na entrada do ADC (`--formato uint16`, `--faixa` lida do cabeçalho da captura, ou 10.24 em capturas antigas, `--ganho 1.0`, offset automático). Para ler a grandeza real, informe o ganho do frontend/sensor de cada canal, na ordem dos canais:

```bash
# Canal 0 = tensão (ganho 19.53), canal 1 = corrente (ganho 0.1)
uv run scripts/adc_tool.py captura.bin --ganho 19.53,0.1 --fft
```

`--faixa`, `--ganho` e `--offset` aceitam um valor (vale para todos os canais) ou uma lista (um por canal). `--faixa` é o **fundo de escala total** em Volts (`20.48` para ±10,24 V; `10.24` para ±5,12 V; `5.12` para ±2,56 V, com `--formato uint16`) e quase nunca precisa ser digitado: veja [Faixa de entrada do ADC](#faixa-de-entrada-do-adc).

### Filtros digitais

Filtros Butterworth de fase zero, aplicados antes de qualquer análise:

```bash
uv run scripts/adc_tool.py captura.bin --filtro-passa-baixa 45000 --fft       # corta ruído perto da Nyquist
uv run scripts/adc_tool.py captura.bin --filtro-passa-alta 20 --ordem-filtro 8 --fft   # remove deriva de DC
```

### Normalização, bandas e picos

| Flag | Para quê |
|---|---|
| `--modo-espectro tom` (padrão) | Amplitude de um tom discreto |
| `--modo-espectro ruido` | Densidade espectral de potência (V²/Hz; A²/Hz num canal de corrente): correta para ruído de banda larga |
| `--agrupar-bandas HZ` | Resume o espectro em bandas de largura fixa (ex.: 200 Hz), com o nível **RMS** de cada banda. Facilita comparar capturas com resoluções diferentes; dá o mesmo valor em `tom` e em `ruido`, com qualquer janela |
| `--picos LIMIAR_DB` | Lista no console a frequência e a amplitude dos picos acima do limiar (padrão: de 2 kHz até a Nyquist). Um tom que cai entre dois bins sai com o nível e a frequência dele: a forma da janela diz onde ele caiu |
| `--janela NOME` | Janela espectral: `retangular` (padrão), `hann`, `blackmanharris`, `flattop`, `kaiser` |

```bash
# Espectro médio, em bandas de 200 Hz, listando os picos acima de -60 dB
uv run scripts/adc_tool.py captura.bin --welch --agrupar-bandas 200 --picos -60
```

### Converter para CSV e exportar para HDF5

```bash
uv run scripts/adc_tool.py -c captura.bin -o captura.csv                         # .bin -> .csv
uv run scripts/adc_tool.py -c captura.csv -o captura_volta.bin                   # .csv -> .bin
uv run scripts/adc_tool.py captura.bin --export-hdf5 captura.h5 --incluir-tensao # HDF5
```

* O **HDF5** tem `/amostras` (códigos brutos, matriz amostras × canais) e, com `--incluir-tensao`, `/tensao_v` (em Volts). Junto, sem mexer nesses dados:
  * todos os campos do cabeçalho como atributos da raiz, mais a taxa que a PRU gera (`frequencia_pru_hz`), o trecho exportado, a versão do código e `correcao_sonda_aplicada_por_canal` (sempre 0: `/tensao_v` não é corrigida pela sonda);
  * `/cabecalho_bruto`: os bytes do cabeçalho do `.bin` (1024 até a versão 8, 4096 na 9), como gravados (nada do `.bin` se perde, nem um campo que esta versão não conheça);
  * `/sondas/canalN`, para cada canal com sonda registrada (no cabeçalho ou por `--sonda-perfil`; `--sondas-dir` diz onde procurar): o JSON do perfil, inteiro (`perfil_json`), os pontos (`freq_hz`, `ganho`), a data de calibração, o SHA-256 do arquivo e, em `como_aplicar`, a receita da correção. Com isso, quem tem só o `.h5` aplica a correção no MATLAB ou no Python sem procurar o arquivo de sonda. Perfil não encontrado: o HDF5 sai sem ele, com aviso.

  No MATLAB: `h5read('c.h5','/amostras')`, `h5readatt('c.h5','/','frequencia_pru_hz')`, `jsondecode(h5readatt('c.h5','/sondas/canal1','perfil_json'))`. O arquivo é escrito em blocos, então funciona mesmo com capturas de dezenas de GB.
* O **CSV** guarda só os valores brutos. O cabeçalho não sobrevive à ida e volta.
* Nenhuma das duas exportações aplica a [correção de sonda](#sondas-de-corrente-calibração-e-correção).

### Capturas sem cabeçalho (arquivos antigos)

Sem cabeçalho, informe você mesmo a frequência total e a lista de canais, na ordem impressa pelo `ler_adc`:

```bash
# Captura feita com: sudo ./ler_adc 102400 0,1,3
uv run scripts/adc_tool.py captura.bin -f 102400 --canais 0,1,3 --fft
```

---

## FFT ou Welch?

A FFT assume que o trecho analisado se repete infinitamente. Quando a "emenda" entre o fim e o começo do trecho é descontínua, parte da energia vaza para as frequências vizinhas (*vazamento espectral*) e borra os picos. Isso atrapalha principalmente quem procura um supraharmônico fraco ao lado de uma fundamental forte. Fundamental e supraharmônicos pedem tratamentos diferentes:

| | `--fft` | `--welch` |
|---|---|---|
| **Serve para** | Fundamental e harmônicos | Supraharmônicos |
| **Ideia** | Corta o sinal em um número inteiro de ciclos da rede, o que elimina o vazamento na origem | Divide o sinal em segmentos, calcula o espectro de cada um e tira a **média** |
| **Por que** | Fundamental e harmônicos têm fase travada na rede, então dá para sincronizar o corte | Supraharmônicos vêm de conversores chaveados e **não têm relação de fase com a rede**. Além disso, a frequência de chaveamento costuma oscilar (*dithering*), o que uma FFT longa borraria |
| **Custo** | Precisa da fundamental na faixa `--freq-min`/`--freq-max` (padrão 45–65 Hz); sem ela, a análise para com erro em vez de inventar uma | Resolução fixa em frequência, definida por `--resolucao-welch` (padrão 200 Hz) |
| **Janela padrão** | Retangular (o trecho é síncrono: não vaza para os harmônicos, como na IEC 61000-4-7) | Hann (o segmento não é síncrono com nada). `--janela` muda as duas |

Você pode usar as duas na mesma execução: cada uma desenha a sua curva.

```bash
uv run scripts/adc_tool.py captura.bin --fft              # todos os ciclos completos da janela
uv run scripts/adc_tool.py captura.bin --fft 10           # só os 10 primeiros ciclos (um distúrbio momentâneo)
uv run scripts/adc_tool.py captura.bin --welch --resolucao-welch 100 --filtro-passa-alta 2000
```

> ⚠️ **Cuidado ao combinar `--fft` com filtro passa-alta.** Um `--filtro-passa-alta` igual ou maior que `--freq-min` remove a fundamental, e o `--fft` não consegue mais sincronizar o corte em ciclos. O `adc_tool.py` detecta isso e avisa. Nesse caso, rode `--fft` e `--welch`/`--picos` em comandos separados.

Para os detalhes de implementação (estimativa da fundamental, janelas, normalização), veja a seção `pipeline_dsp_python` de [`project-context.md`](project-context.md).

### Análise para pesquisa: harmônicos, bandas IEC, espectrograma e exportação

Ferramentas para quem vai publicar ou comparar com a literatura de qualidade de energia. Todas trabalham sobre o sinal já calibrado, corrigido pela sonda e filtrado, e podem ser combinadas numa só execução:

```fish
uv run scripts/adc_tool.py captura.bin --ganho 19.357 --fft --harmonicos 40 --welch --picos -70 \
    --bandas-iec --espectrograma --exportar resultados/rede --exportar-mat resultados/rede.mat -o resultados/rede.png
```

| Opção | O que dá | Método |
|---|---|---|
| `--harmonicos N` (com `--fft`) | Tabela dos harmônicos 1..N: frequência, RMS da **componente**, do **subgrupo** e do **grupo harmônico**, % da fundamental e **fase** relativa à fundamental; THD, THDS e THDG | FFT retangular sobre ciclos inteiros: o harmônico h cai exatamente no bin h·n. O subgrupo soma o harmônico e o que fica a até 5 Hz dele (os bins vizinhos da janela de 10/12 ciclos da IEC 61000-4-7): é a grandeza que a IEC 61000-4-30 classe A pede, e o THDS é o THD dela. O grupo soma o conteúdo até a metade do caminho para os vizinhos, com metade da potência nos bins de borda (IEC 61000-4-7). A norma define o THD até a ordem 40 (`--harmonicos 40`) e usa 200 ms (12 ciclos em 60 Hz): com menos de 5 ciclos no trecho, a fundamental pode errar perto de 2 %, e a ferramenta avisa. A fase está no referencial seno, `v(t) = Σ √2·V_h·sin(h·ω·t + θ_h)` com θ₁ = 0, e não depende de onde o trecho começa |
| `--bandas-iec` | Bandas de 200 Hz (centros 2100, 2300... Hz) **ao longo do tempo**, com o RMS das janelas, o máximo, o percentil 95 (CP95) e o mínimo de cada banda; figura com as estatísticas e o mapa tempo × banda | IEC 61000-4-7, anexo B, que a IEC 61000-4-30 (anexo C, informativo) indica de 2 a 9 kHz: janelas de 200 ms sem lacunas, retangular, bins de 5 Hz, banda b = (b − 100, b + 100] Hz. **Acima de 9 kHz**, as bandas de 200 Hz são a extensão usual na literatura, e não o método que o anexo C descreve para 9 a 150 kHz (janelas de 0,5 ms com lacunas e bins de 2 kHz, ou o receptor da CISPR 16-1-1): diga num trabalho qual foi usado. `--bandas-iec-min`/`--bandas-iec-max` limitam a faixa (a norma de 2 a 9 kHz para em 9000 Hz) |
| `--bandas-iec-sincronizar` (extra) | As mesmas bandas, com cada janela de exatamente 10 ciclos (rede de 50 Hz) ou 12 ciclos (60 Hz) da fundamental **medida** | IEC 61000-4-30, classe A. Com a rede fora da frequência nominal, a janela fixa de 200 ms não tem ciclos inteiros e a fundamental vaza para as bandas: com a rede a 60,1 Hz, 46 mV numa banda vazia de 2,5 kHz, contra 1,7 mV sincronizada. A referência é o primeiro canal de tensão; janelas que não têm os ciclos dentro de ±0,03 % (a da borda do trecho, ou um salto de fase) são descartadas com aviso |
| `--bandas-iec-agregar` (extra) | Também as séries de 150/180 ciclos (~3 s) e de 10 min, com as mesmas estatísticas (o P95 dos valores agregados aparece no console, no gráfico e na exportação) | IEC 61000-4-30: cada valor é o RMS das janelas do intervalo; só intervalos completos; a de 10 min só com 10 min de captura ou mais |
| `--espectrograma` | O espectro ao longo do tempo: quando cada supraharmônico aparece, some ou muda de frequência | Os segmentos do Welch (`--resolucao-welch`, `--sobreposicao-welch`, janela Hann), sem a média de todos: são reunidos em até 600 colunas, cada uma a média dos seus segmentos |
| `--exportar PREFIXO` | Um CSV por resultado e por canal (`PREFIXO_canal1_welch.csv`, `..._harmonicos.csv`, `..._bandas_iec.csv` e `..._bandas_iec_serie.csv`, `..._espectrograma.csv`, `PREFIXO_picos.csv`) e `PREFIXO_metadados.json` | Os metadados dizem tudo o que produziu o número: arquivo e cabeçalho da captura, calibração e sonda de cada canal, janela, resolução, ENBW, filtros, versão do código (commit), Python/NumPy/SciPy e o comando exato |
| `--exportar-mat ARQ.mat` | Os mesmos resultados no MATLAB/Octave: `load('ARQ.mat')`, depois `sh.canal1.welch.f`, `sh.canal1.harmonicos.thd_pct`, `sh.canal1.bandas_iec.niveis`, `sh.metadados` | Formato `.mat` v5 (scipy.io) |

Por padrão, o `--bandas-iec` usa janelas de 200 ms fixas e as estatísticas são sobre elas; `--bandas-iec-sincronizar` e `--bandas-iec-agregar` são extras, para quem precisa do método da IEC 61000-4-30. **Os canais não são simultâneos.** O ADC converte um canal por quadro, em sequência: com 2 canais a 400 kS/s, o segundo sai 2,5 µs depois do primeiro. Cada canal é analisado no próprio relógio (as amplitudes não mudam), mas a **fase entre dois canais** de um componente de frequência f carrega 360°·f·Δt: 0,05° em 60 Hz e 45° em 50 kHz. O cabeçalho mostra o atraso de cada canal, e ele vai para o HDF5 (`atraso_de_amostragem_por_canal_s`) e para os metadados de `--exportar`; o `medir_fase.py --canal-referencia` já o desconta.

Diferenças que restam em relação às normas, a declarar num trabalho: a borda de cada janela sincronizada é arredondada à amostra (0,005 % a 100 kS/s, dentro dos ±0,03 % da norma); os intervalos de 10 min contam a partir do início da captura, e não do relógio UTC (00:00, 00:10...) como na classe A; e a correção de sonda é só de amplitude, então a fase dos harmônicos de um canal corrigido inclui a fase da sonda.

**As normas e o Brasil.** As normas citadas aqui são **internacionais**, da IEC (International Electrotechnical Commission). A IEC 61000-4-30 tem edição brasileira, a [ABNT NBR IEC 61000-4-30](https://www.normas.com.br/visualizar/abnt-nbr-nm/30581/abnt-nbriec61000-4-30-compatibilidade-electromagnetica-emc-parte-4-30-tecnicas-de-ensaio-e-medicao-metodos-de-medicao-de-qualidade-de-energia) (edição de 09/2023, que substituiu a de 2011). A regulação brasileira da qualidade de energia é o **PRODIST, Módulo 8**, da ANEEL. Para harmônicos, ele define indicadores como o DTT95% (distorção harmônica total de tensão): o valor superado por só 5 % das 1008 leituras válidas de 10 min de uma semana, ou seja, um P95 de valores de 10 min, como os que o `--bandas-iec-agregar` calcula para as bandas. O PRODIST trata dos harmônicos, e não da faixa de 2 a 150 kHz. Antes de citar, confira as edições vigentes: o PRODIST é revisado periodicamente, e a edição de 2015 da IEC 61000-4-30 consta como cancelada em 2025 num catálogo de normas europeu.

Com `-o grafico.png`, as figuras extras saem ao lado: `grafico_espectrograma.png` e `grafico_bandas_iec.png`.

---

### O lote por uma receita

Uma **receita** é um arquivo de texto (TOML) que diz quais capturas, o que fazer com o sinal e quais análises. As contas são as
mesmas da interface e da `supraharmonicos.api`: um teste confere, para cada tipo de vista, que as três dão o mesmo número.

```bash
uv run scripts/adc_tool.py lote minha-receita.toml
```

```toml
[entrada]
capturas = ["2026-12-*/*.bin"]   # relativas à pasta da receita
canais = [0, 1]                  # sem esta linha, todos
de_s = 0.0
ate_s = 10.0
etapas = [{ tipo = "correcao_sonda" }]

[[analise]]
tipo = "qualidade"

[[analise]]
tipo = "espectro"
nome = "espectro fino"
resolucao_hz = 50.0
```

A pasta `resultados`, ao lado da receita, recebe:

- o **`resumo.csv`**, com uma linha por captura, canal, análise e medida (o valor e a unidade);
- **uma tabela por análise** que tem uma: o espectro inteiro, cada janela da qualidade, a lista dos eventos;
- a **`receita.toml`** usada, com a versão do programa, para repetir a conta depois.

Uma captura ilegível ou uma análise que não dá vira uma linha com o erro, e o lote continua.

| Campo | O que faz |
|---|---|
| `capturas` | os arquivos (`.bin`, `.csv` ou `.h5`), com `*` e `**` |
| `canais`, `de_s`, `ate_s` | os canais e o trecho, em segundos |
| `etapas` | a cadeia do traço, na ordem: `correcao_sonda`, `filtro`, `remover_dc`, `derivar`, `integrar`, `rms_movel`, `envoltoria`, `frequencia_instantanea`, `expressao` |
| `ignorar_s` | os trechos ruins, como `[[1.2, 1.5]]` |
| `sondas` | a pasta dos perfis das sondas, se não for a do programa |
| `[saida]` | `pasta`, `tabelas` (`true` ou `false`), `separador` e `decimal` (`";"` e `","` para uma planilha em português) |
| `[[analise]]` | o `tipo`, um `nome` livre, os `canais` só dela, o `segundo` canal (no `xy` e na `transferencia`) e os parâmetros |

`adc_tool.py lote --listar` mostra as análises e os parâmetros de cada uma, com os padrões. Um exemplo completo está em
[`examples/batch-recipe.toml`](../examples/batch-recipe.toml).

Com `--extensoes PASTA`, o lote carrega também as análises escritas por você ou por outras pessoas
([como escrever uma](gui-guide.md#extensoes)). Esse código roda com as suas permissões: use só o que você confia.

## Sondas de corrente: calibração e correção

**Por quê:** o frontend de **tensão** tem ganho constante, então basta o `--ganho`. Uma **sonda de corrente**, ao contrário, atenua de forma diferente em cada frequência. Medir supraharmônicos de corrente sem corrigir isso dá amplitudes erradas. A solução é medir a resposta em frequência da sonda uma vez, guardar num **perfil** (`.json`) e deixar o `adc_tool.py` corrigir cada captura.

O canal de **tensão** também passa pelo filtro de ~15 kHz do ADC (veja abaixo), então, para supraharmônicos de tensão, a cadeia de tensão (divisor + frontend + ADC) é calibrada com o **mesmo fluxo**, como se fosse uma sonda: `coletar.sh sonda --grandeza tensao`. O que muda é só a bancada (o gerador vai direto à entrada do divisor, sem shunt) e os textos do script; o perfil é aplicado ao canal de tensão em produção com `--sonda <canal>:<id>`.

O fluxo tem três passos:

### Passo 1: coletar os pontos (na BeagleBone)

> **O que é "a sonda" neste projeto.** O perfil descreve o **conjunto medido de ponta a ponta**: a sonda de corrente (ou, com `--grandeza tensao`, o divisor/ponta do canal de tensão), o frontend/isolador e o ADS8688 (que tem um filtro passa-baixa interno de 2ª ordem em cada canal, corte de ~15 kHz). Tudo o que esse conjunto atenua ou realça entra no ganho por frequência do perfil, e a correção em produção o desfaz. Por isso a referência precisa ser **o que foi injetado na entrada do conjunto**, e a frequência de corte do filtro do ADC não precisa ser conhecida: ela aparece na curva medida.

Para o perfil, o script precisa saber **o que foi injetado** em cada frequência. Há quatro jeitos (escolha um):

| Jeito | Opção do `coletar.sh sonda` | Canais por captura | Nyquist por canal | Quando usar |
|---|---|---|---|---|
| **Amplitude conhecida** | `--amplitude 500mVpp` (ou `--amplitude-por-ponto`) | **1** (só a saída da sonda) | taxa ÷ 2 | O gerador injeta uma **senoide pura** de amplitude e frequência ajustáveis e você **sabe a amplitude** que ajustou. Nada é digitado a cada ponto: amplitude e frequência ficam gravadas nos **metadados** de cada captura, e várias frequências dão o perfil |
| **Osciloscópio** | `--ref-externa` (leitura digitada) ou o `.m` do osciloscópio (veja abaixo) | **1** | taxa ÷ 2 | Chega até a banda inteira de supraharmônicos, e o osciloscópio mede o que o gerador **de fato** entregou (planura do gerador incluída) |
| Segundo canal do ADC | `--canal-referencia N` | 2 (sonda e shunt) | taxa ÷ 4 | Sem instrumento externo. O shunt (ou a entrada da cadeia de tensão) vai a um segundo canal; divide a taxa entre os dois. **O filtro de ~15 kHz do ADC é igual nos dois canais e se cancela na razão: o perfil sai sem ele** |
| Amplitude constante, sem declarar | (nenhuma das anteriores) | 1 | taxa ÷ 2 | Você mantém a mesma amplitude em todas as frequências e a informa só depois, em `gerar_perfil_sonda.py --amplitude-referencia` (a deriva do gerador entra no perfil) |

**Corrente ou tensão?** `--grandeza corrente` (o padrão) ou `--grandeza tensao`. Vai para o cabeçalho de cada captura (`ler_adc --grandeza`), fica no plano (`--modo retomar` a herda) e muda as instruções: com `tensao`, o osciloscópio mede a tensão **na entrada da cadeia** (não há shunt), a leitura vai para a coluna `tensao_rms_V` do `referencia_externa.csv` e o comando sugerido no fim não leva `--resistencia-shunt`. Sem a opção, o modo interativo pergunta. Coletas feitas antes dessa opção ficaram marcadas como corrente (é só um rótulo: nos modos de 1 canal o `gerar_perfil_sonda.py` não o usa).

**Qual canal?** Por padrão a calibração usa **um canal só**, e o número dele é obrigatório: `--canal-sonda N` (0 a 7; se você esquecer, o script pergunta). É o canal onde a saída da sonda está ligada, o mesmo que você usará em produção: o perfil descreve a cadeia daquele canal.

Monte a bancada: gerador de sinal (com amplificador, se precisar de mais corrente), o condutor atravessando a garra da sonda e, nos jeitos que medem a corrente, um **resistor shunt de precisão e baixa indutância** em série. Com `--ref-externa`, o osciloscópio mede a tensão sobre o shunt (a corrente real é V ÷ R); com `--canal-referencia`, um segundo canal do ADC faz isso. Com `--amplitude`, não há nada para medir: vale a amplitude que você ajustou no gerador. A amplitude pode variar de uma frequência para outra em todos os jeitos, **menos** no de amplitude constante sem declarar (use `--amplitude-por-ponto` quando ela mudar). Ajuste para o sinal da sonda ocupar ~20% a ~80% da escala do ADC, sem saturar.

**Amplitude conhecida (`--amplitude`).** Sinal injetado: uma **senoide pura** (a conversão entre pico a pico, pico e eficaz só vale para senoide) com amplitude e frequência reguláveis.

* **Como escrever a amplitude:** número + unidade + tipo, sempre os três: `500mVpp` (pico a pico), `250mVpk` (pico), `176.8mVrms` (eficaz), `2Arms`. `500mV` sozinho é recusado de propósito: pico a pico, pico e eficaz diferem por um fator 2 ou 1,41, que viraria erro de ganho silencioso. Prefixos `n`, `u` (ou `µ`), `m` e `k`; espaços e vírgula decimal são aceitos.
* **Em V ou em A.** Em **V**, é a tensão injetada no ponto onde o `--ganho` do canal é aplicado (a saída da sonda, antes do ganho); a grandeza física injetada é `V × ganho` (500 mVpp com `--ganho 10` são 2,5 A de pico). Em **A**, é a própria corrente. Na **cadeia de tensão** isso quer dizer a tensão **no pino do ADC**, não a da entrada do divisor: 20 Vpp na entrada × 0,051662 = `--amplitude 1.0332Vpp` (o script pergunta assim e recusa amplitude em A com `--grandeza tensao`). O ganho do perfil sai como (amplitude medida) ÷ (amplitude injetada), na mesma grandeza física.
* **Metadados.** Cada captura sai do `ler_adc` com `ref: f=1000Hz amp=500mVpp` no campo `descricao` do cabeçalho (`-d`), e o `gerar_perfil_sonda.py` lê esse trecho: não há nada para digitar depois. Se a amplitude muda entre pontos (o gerador não mantém o nível, ou você a reduziu para não saturar), use `--amplitude-por-ponto`: o script pergunta a amplitude de cada frequência (ENTER mantém a anterior; `--amplitude` dá o valor inicial).
* **Cuidados com o gerador.** (1) O "500 mVpp" do display de um gerador vale para carga de **50 Ω**; numa entrada de alta impedância a tensão real é o **dobro** (1 Vpp). Configure o gerador para *High-Z* ou confira com o osciloscópio. (2) A planura do gerador em função da frequência (décimos de dB, mais em frequência alta) entra no perfil como se fosse da sonda; por isso vale conferir alguns pontos com o osciloscópio (veja "Conferir o método"). (3) Se você injeta **tensão** no lugar da saída da sonda, o perfil mede o frontend e o ADC, **sem a sonda de corrente**; para incluí-la, injete **corrente** de verdade pela garra (amplitude em A, conhecida pela tensão no shunt ÷ R).

Você só diz **quantos pontos** quer, a **taxa de amostragem** do ADC e o **nome da sonda**. O script escolhe as frequências, chama o `ler_adc` para cada uma (com cabeçalho preenchido corretamente), confere o `.bin` e guarda tudo no formato que o `gerar_perfil_sonda.py` lê:

```bash
cd firmware
# 1 canal, referência no osciloscópio, até a banda de supraharmônicos (Nyquist 200 kHz, pontos até 160 kHz):
./coletar.sh sonda --taxa 400000 --canal-sonda 1 --pontos 24 --freq-max 160k --sonda fluke_i30_sn0001 --ref-externa

# Amplitude conhecida: senoide de 500 mVpp no gerador, a mesma em todos os pontos; vai para os metadados de cada captura
./coletar.sh sonda --taxa 400000 --canal-sonda 1 --pontos 24 --freq-max 160k --sonda fluke_i30_sn0001 --amplitude 500mVpp

# Sem osciloscópio: segundo canal do ADC (canal 0) no shunt; Nyquist por canal = taxa/4
./coletar.sh sonda --taxa 204800 --canal-sonda 1 --canal-referencia 0 --pontos 20 --sonda fluke_i30_sn0001

# Cadeia de tensão (divisor no canal 1), referência no osciloscópio na entrada do divisor
./coletar.sh sonda --taxa 100000 --canal-sonda 1 --pontos 24 --freq-max 45k --sonda cadeia_tensao --grandeza tensao --ref-externa

# Sonda com saída de poucos mV: faixa de entrada do ADC de ±2,56 V no canal da sonda (mais resolução)
./coletar.sh sonda --taxa 100000 --canal-sonda 1 --pontos 20 --sonda fluke_i30_sn0001 --amplitude 5mVpp --faixa-adc 5.12
```

`--faixa-adc` (e `--faixa-adc-referencia`, para o canal de referência) escolhe a [faixa de entrada do ADC](#faixa-de-entrada-do-adc), vale para todo o plano (fica em `plano_coleta.txt`, e `--modo retomar` a reaproveita) e é conferida no cabeçalho de cada captura. Escolha a menor faixa que comporta o pico da saída da sonda, sem saturar nas amplitudes mais altas do plano.

Desde 21/10/2026 as esperas padrão do firmware (3,1,3) alcançam ~326 kS/s, então dá para calibrar a 312,5 kS/s sem nada a mais. Com outras esperas (`--atraso-cs`), o script as repassa ao `ler_adc`, guarda no plano e confere no cabeçalho de cada captura; com as antigas (`200,100,100`), a PRU não passa de ~143 kS/s e toda captura acima disso é recusada por amostras atrasadas.

> Se aparecer `Permission denied`, o arquivo está sem permissão de execução: rode `chmod +x coletar.sh coleta/*.sh` uma vez (ou use `bash coletar.sh sonda`). Sem nenhuma opção, o script pergunta o que precisa. A taxa aceita `102400`, `102.4k` ou `102,4 kHz`.

**Quais frequências?** O script espalha os pontos em **escala logarítmica** entre 50 Hz e **80% da Nyquist efetiva** (com 1 canal a 400 kHz, de 50 Hz a 160 kHz; com 2 canais a 102,4 kHz, de 50 Hz a 20,4 kHz), arredondados para valores fáceis de ajustar no gerador, e mostra o plano antes de começar. Escala logarítmica é a escolha padrão porque a resposta de uma sonda varia por décadas de frequência, e depois da primeira rodada o script sugere **pontos extras** onde o ganho mais variou entre vizinhos. Para outra faixa: `--freq-min` e `--freq-max`.

> **Nyquist efetiva.** A taxa que você informa é a **total**, dividida entre os canais da captura. Com **1 canal** (o padrão), ele é amostrado a essa taxa e a maior frequência que dá para medir é **taxa ÷ 2**: a 400 kHz, 200 kHz. Com **2 canais** (`--canal-referencia`), cada um é amostrado à metade da taxa e o limite cai para **taxa ÷ 4**: a 500 kHz (o máximo do ADC), 125 kHz, o que **não cobre** os 150 kHz dos supraharmônicos. Por isso, para calibrar até 150 kHz, use 1 canal e pelo menos ~400 kHz. O script recusa planos a partir de 98% do limite e avisa acima de 90%.
>
> **O ADS8688 tem um filtro passa-baixa interno de 2ª ordem em cada canal, com corte de ~15 kHz** (seção 8.3.5 do datasheet). Acima disso o sinal chega ao conversor cada vez menor (algo como −15 a −21 dB em 50 kHz e −33 a −40 dB em 150 kHz, a medir). Por isso o script avisa "sinal fraco" nas frequências altas: é esperado. Mantenha a amplitude no pino do ADC alta (~4 V de pico) para que o sinal ainda fique acima do ruído. O perfil gerado inclui esse filtro, e a correção devolve a amplitude, **amplificando também o ruído** na mesma proporção (+30 dB em 100 kHz).

**Em cada ponto**, o script diz o que fazer:

```text
Ponto 4 de 20  |  129 Hz  |  repetição 1 de 1
  >>> INJETE 129 Hz no gerador <<<
  ENTER para medir  |  p = pular este ponto  |  a = abortar:
```

Você ajusta o gerador e aperta ENTER. Com `--amplitude`, a instrução também diz a amplitude (`Ajuste o gerador para uma SENOIDE pura de 500mVpp`); com `--amplitude-por-ponto`, o script pergunta a amplitude que o gerador está injetando (`Amplitude da senoide no gerador (...) [anterior]`). Com `--ref-externa`, o script pede então a leitura do osciloscópio (`Osciloscópio: tensão RMS no shunt, em V (ex.: 0.7071 ou 707.1m)`; com `--grandeza tensao`, `tensão RMS na entrada da cadeia`); leia o **RMS de ciclos inteiros, com média**, e digite (ENTER sem valor deixa o ponto sem referência, e o gerador de perfil o descarta). A captura leva ~10 s (um bloco a 102,4 kHz). O script então confere a captura:

* **cabeçalho**: taxa, canais, a grandeza pedida no canal da sonda (`corrente` ou `tensão`), id da sonda, CRC-32 e tamanho do arquivo (o `ler_adc` devolve sucesso mesmo quando o disco enche e a captura sai cortada, e só o tamanho revela isso);
* **saturação** do ADC (mais de 0,05% das amostras no fundo de escala, o mesmo critério que o `gerar_perfil_sonda.py` usa para descartar a captura);
* **nível do sinal**: sem sinal (gerador desligado, sonda fora do condutor, menos de 0,2% da escala pico a pico) é erro; abaixo de 10% da escala é aviso de sinal fraco;
* **frequência realmente injetada**: se ficou mais de 5% fora do planejado, avisa; mais de 10%, é erro (o gerador está ajustado errado).

Ele mostra o nível de cada canal, a frequência medida e o **ganho relativo ao ponto de menor frequência** (em dB; com amplitude conhecida, já descontada a amplitude injetada em cada ponto), o que ajuda a perceber na hora uma ligação errada. Depois você escolhe (ENTER aceita a sugestão: `C` se a captura está boa, `R` se tem erro):

| Tecla | O que faz |
|---|---|
| `C` | **Continuar**: aceita a captura e segue |
| `R` | **Refazer**: descarta e mede o mesmo ponto de novo |
| `P` | **Pular**: descarta e deixa o ponto de fora (dá para pegá-lo depois com `--modo retomar`) |
| `A` | **Abortar**: encerra; o que já foi aceito fica salvo |

Uma captura nunca vira ponto sem você aceitar: ela é gravada num arquivo temporário e só ganha o nome definitivo depois. Ctrl+C também é seguro (descarta a captura em andamento e mantém as aceitas). Se o `ler_adc` travar, o script o interrompe após um tempo limite e deixa você refazer o ponto.

**Modos** (`--modo`), todos sobre a mesma pasta `capturas/<id-da-sonda>/`:

| Modo | Para quê |
|---|---|
| `novo` (padrão) | Plano novo de `--pontos` frequências |
| `retomar` | Continua uma coleta interrompida: mede só o que falta do plano (taxa e canais vêm do plano salvo) |
| `refinar` | Acrescenta pontos onde o ganho muda mais entre frequências vizinhas (`--pontos N` = quantos extras) |
| `adensar` | Acrescenta 1 ponto (média geométrica) entre **cada** par de frequências já capturadas |
| `refazer` | Mede de novo pontos já aceitos (`--freqs 200,1000`; sem `--freqs`, sugere os aceitos com erro). A captura antiga só sai de cena depois que a nova é aceita, e vai para `descartadas/` |
| `resumo` | Só mostra a tabela da coleta e os próximos passos (não mede nada) |

Outras opções úteis: `--repeticoes N` (várias capturas por frequência: o `gerar_perfil_sonda.py` tira a média e registra o desvio entre repetições), `--blocos N` (capturas mais longas, boas para frequências baixas), `--sim`/`-y` (não pede confirmação do plano), `--verboso` (mostra a saída do `ler_adc`) e `--help` (lista completa).

**O que fica em disco** (em `capturas/<id-da-sonda>/`, na pasta onde você rodou o script):

| Arquivo | Conteúdo |
|---|---|
| `calibracao_<FREQ>Hz_rep<N>.bin` | As capturas aceitas, que o `gerar_perfil_sonda.py` lê. O campo `descricao` do cabeçalho leva o que foi injetado (`ref: f=1000Hz amp=500mVpp`; só `f=` se a amplitude não foi declarada) |
| `referencia_externa.csv` | Só com `--ref-externa`: a tensão RMS que você digitou em cada ponto, na coluna `v_shunt_rms_V` (corrente: tensão no shunt) ou `tensao_rms_V` (tensão: entrada da cadeia) |
| `pontos_coletados.csv` | Histórico de cada ponto: status (`ok`, `ok_com_aviso_...`, `aceito_com_erro_...`, `pulado`, `substituido`), métricas rápidas e a amplitude injetada (`amplitude_ref`) |
| `plano_coleta.txt` | Grandeza, taxa, canais, amplitude, repetições e frequências do plano (é o que o `--modo retomar` lê) |
| `ler_adc.log` | Saída completa do `ler_adc` em cada tentativa |
| `descartadas/` | Capturas substituídas pelo `--modo refazer` (nunca são apagadas) |

Ao terminar, o script mostra a tabela da coleta (frequência medida, nível da sonda, ganho relativo) e o comando do próximo passo. Se você pedir uma coleta nova numa sonda que já tem pasta, ele oferece retomar ou arquivar a anterior em `capturas/_arquivadas/` (nada é apagado).

**Dica:** use de 15 a 25 pontos. Com poucos pontos (6, por exemplo), o erro de interpolação entre eles pode chegar a ~0,5% ou mais. O script avisa quando o plano tem menos de 10.

### Passo 2: gerar o perfil (no computador)

Copie a pasta `capturas/<id-da-sonda>/` para o computador e rode o comando que corresponde ao jeito que você usou no passo 1:

```bash
# --amplitude (1 canal, senoide de amplitude conhecida): nenhuma flag de referência, a amplitude de cada captura está nos metadados
uv run scripts/gerar_perfil_sonda.py capturas/fluke_i30_sn0001 --ganho 10 --plot

# --ref-externa (1 canal + osciloscópio). --resistencia-shunt é o valor EFETIVO do shunt (R/N se o fio deu N voltas na garra)
uv run scripts/gerar_perfil_sonda.py capturas/fluke_i30_sn0001 --referencia-externa --resistencia-shunt 0.1 --ganho 10 --plot

# --canal-referencia (2 canais): a corrente real vem do segundo canal
uv run scripts/gerar_perfil_sonda.py capturas/fluke_i30_sn0001 --resistencia-shunt 0.1 --ganho 10 --plot

# Amplitude constante em toda a varredura, informada aqui (capturas sem metadados de amplitude)
uv run scripts/gerar_perfil_sonda.py capturas/fluke_i30_sn0001 --amplitude-referencia 500mVpp --ganho 10 --plot

# A referência vem de um .m do osciloscópio por captura (calibracao_1000Hz_rep1.bin -> calibracao_1000Hz_rep1.m)
uv run scripts/gerar_perfil_sonda.py capturas/fluke_i30_sn0001 --referencia-osciloscopio --ganho 10 --plot

# Cadeia de tensão (--grandeza tensao --ref-externa): a leitura já é a tensão de entrada, não há shunt
uv run scripts/gerar_perfil_sonda.py capturas/cadeia_tensao --referencia-externa --ganho 19.357 --plot
```

Uma coleta de tensão feita antes de `--grandeza tensao` gravou a leitura na coluna `v_shunt_rms_V`; nesse caso some `--resistencia-shunt 1` (com 1 Ω, a "corrente" calculada é a própria tensão). Na cadeia de tensão com **2 canais**, os dois canais estão marcados como tensão: passe `--canal-referencia R --canal-sonda S --resistencia-shunt 1` (o script imprime o comando exato no fim).

* **De onde vem a referência.** Sem nenhuma flag de referência, se as capturas trazem `ref: amp=...` nos metadados, o script usa a amplitude de **cada captura** (modo `amplitude`; o perfil registra `modo_referencia: "amplitude"`). `--amplitude-referencia AMP` (`500mVpp`, `2Arms`; um número puro continua valendo como pico em A) vale para **todas** as capturas e, se os metadados dizem outra coisa, **vence com um aviso**. `--referencia-osciloscopio` usa um arquivo do osciloscópio por captura. `--referencia-externa [CSV]` lê o `referencia_externa.csv` da pasta (ou o arquivo que você indicar) e calcula a corrente de pico de cada ponto como `√2 × V_RMS ÷ R` (coluna `v_shunt_rms_V`; com `corrente_rms_A` ou `tensao_rms_V` o valor já é a grandeza física e não precisa de `--resistencia-shunt`); pontos sem leitura ficam de fora. Com `--resistencia-shunt` sozinho, a corrente vem do segundo canal da captura. As quatro fontes são exclusivas.
* **Amplitude em V ou A.** Em V, a amplitude é a tensão no ponto onde o `--ganho` é aplicado (grandeza física = V × `--ganho`); em A, já é a grandeza física. O ganho do perfil sai como amplitude medida ÷ amplitude injetada, na mesma grandeza.
* **Resumo da resposta.** Ao final, o script imprime e grava no perfil (`calibracao_adc.resposta_conjunto`) o ganho de baixa frequência, a frequência da queda de 3 dB, a inclinação final (um passa-baixa de 2ª ordem cai 12 dB/oitava; o filtro de ~15 kHz do ADS8688 aparece aqui) e quanto a correção amplifica o ruído na maior frequência medida.
* `--ganho` é o fator tensão no pino do ADC → grandeza física (corrente: tipicamente 1 ÷ sensibilidade, sonda de 100 mV/A → `--ganho 10`; tensão: 1 ÷ razão do divisor, ex.: `19.357`). O perfil é **relativo** a ele: use o mesmo valor em produção. O script avisa se o ganho na menor frequência ficar fora de 0,7 a 1,3, o que indica um `--ganho` errado.
* O script **mede** a frequência e a amplitude de cada captura (não confia no nome do arquivo; FFT única da captura inteira, com erro de amplitude < 0,01% em sinais sintéticos), descarta capturas com sinal fraco demais (SNR abaixo de 20 dB) e avisa se alguma repetição divergir mais de 10%.
* `--plot` salva um PNG com a curva obtida.
* Use os mesmos `--formato` e `--ganho` que você usará no `adc_tool.py`; o `adc_tool.py` avisa se forem diferentes. A `--faixa` não precisa ser a mesma: a de cada captura vem do cabeçalho (`--faixa-adc`), e um perfil gerado assim vale para qualquer faixa. Capturas de cabeçalho v1/v2 (sem a faixa) assumem 20.48, a de reset do ADC, e aí o `adc_tool.py` avisa se a `--faixa` de produção for outra.

O resultado é `scripts/sondas/<id>.json`. Para ver o formato de um perfil, abra [`probe-profile-example.json`](probe-profile-example.json).

**Validação (opcional).** A única conferência que pega uma ressonância perdida entre os pontos ou um erro de
interpolação em dados reais é medir onde o perfil não foi medido:

* `--reter 3000,27000,95000`: os pontos dessas frequências ficam fora do perfil, e o log diz o erro do perfil
  interpolado em cada um (e o rms), ao lado da dispersão entre as repetições do ponto;
* `--comparar-com scripts/sondas/<outro>.json`: o erro de outro perfil da mesma cadeia (o das ondas quadradas) em cada
  ponto medido aqui, a conferência entre os dois métodos (avisa se o `--ganho` dele for outro).

### Referência pelo osciloscópio (arquivo `.m`)

Se você tem o osciloscópio de gigasamples medindo o **mesmo sinal** de cada captura, ele é a referência mais independente: mede o que o gerador de fato entregou, com a planura do gerador incluída.

1. Em cada ponto, salve a forma de onda do osciloscópio (`.m` do MATLAB, ou `.mat`/`.csv`/`.txt`) com o **mesmo nome base da captura**, na mesma pasta: `calibracao_1000Hz_rep1.bin` ↔ `calibracao_1000Hz_rep1.m`. Se preferir outra pasta: `--referencia-osciloscopio PASTA`.
2. Rode `gerar_perfil_sonda.py capturas/<id> --referencia-osciloscopio --ganho G`. A senoide do arquivo é ajustada por mínimos quadrados (amplitude, frequência, fase e nível DC; o método de referência para tons, IEEE 1057) e a amplitude vira a referência daquela captura. Capturas sem arquivo do osciloscópio ficam de fora, com aviso.
3. O formato de um `.m` varia conforme o osciloscópio, então o leitor é tolerante (variáveis `Y = [...]`, vetor de tempo, matriz `[t v]`, escalares como `Tinterval`). Se não tiver certeza do que é a forma de onda, ele **para e lista o que achou**; aí use `--osc-var NOME` (ou `NOME:COLUNA`), `--osc-tempo NOME` e `--osc-fs HZ`. Ponta 10x que o osciloscópio não compensou: `--osc-escala 10`. Se o arquivo já está em A (tensão no shunt ÷ R), use `--osc-unidade A`.

### Conferir o método com o osciloscópio (uma medição basta)

Antes de confiar no perfil, vale checar o conjunto numa captura onde você **sabe a amplitude injetada** e tem o `.m`. O `medir_captura.py` compara as três coisas, na grandeza física do canal:

```bash
# Captura SEM correção: a razão ADC/injetado é o ganho do conjunto naquela frequência
uv run scripts/medir_captura.py senoide.bin --sem-correcao-sonda --amplitude-referencia 500mVpp --osciloscopio senoide.m --ganho 10

# Captura COM o perfil já aplicado (de preferência numa frequência que NÃO entrou na calibração): a razão deve dar ~1
uv run scripts/medir_captura.py senoide.bin --amplitude-referencia 500mVpp --osciloscopio senoide.m --ganho 10
```

A saída traz `vs amplitude injetada` (ADC ÷ injetado), `vs osciloscópio` (ADC ÷ osciloscópio, com a frequência em ppm) e `osciloscópio vs injetada`: se o osciloscópio e a amplitude do gerador divergem mais de ~1%, o gerador não entregou o que foi ajustado (carga de 50 Ω × alta impedância, por exemplo), e o osciloscópio é a referência melhor para o perfil. Sem `--amplitude-referencia`, a amplitude usada é a gravada nos metadados da captura (`ref: amp=...`).

### Passo 3: usar o perfil na análise

Se a captura foi feita com `--grandeza` e `--sonda`, **não há nada a fazer**: o `adc_tool.py` lê o id no cabeçalho, procura `scripts/sondas/<id>.json` e aplica a correção sozinho.

```bash
sudo ./ler_adc 102400 0,1 --grandeza 0:tensao,1:corrente --sonda 1:fluke_i30_sn0001   # na BeagleBone
uv run scripts/adc_tool.py captura.bin --welch --picos -60                             # no computador
```

Outras situações:

```bash
# Captura antiga, sem sonda no cabeçalho: aponte o perfil na mão
uv run scripts/adc_tool.py captura.bin --grandeza 1:corrente --sonda-perfil 1:scripts/sondas/fluke_i30_sn0001.json --welch

# Comparar com o espectro sem correção
uv run scripts/adc_tool.py captura.bin --sem-correcao-sonda --welch
```

### O que a correção não faz

* Corrige a **amplitude** por frequência, **não a fase**. Não use para análises que dependam da fase relativa entre tensão e corrente (potência por componente, por exemplo). Um perfil feito pelo `medir_fase.py` já traz a fase de cada ponto (`fase_rad`), mas a correção ainda não a usa (S3).
* O perfil descreve a **sonda e a cadeia de aquisição juntas** (ADC, isolador, frontend). Se o frontend mudar, recalibre. Um perfil calibrado mais de 1 ano antes da captura (`data_calibracao` do perfil contra a data do cabeçalho) gera um aviso para recalibrar.
* A confiabilidade física do perfil depende da bancada: tolerância e indutância parasita do shunt, qualidade do gerador, linearidade da sonda.
* As exportações CSV/HDF5 não aplicam a correção.

A análise completa dos limites está em [`probe-profile-audit.md`](probe-profile-audit.md).

### A calibração por ondas quadradas: `medir_fase.py`

É **o método principal de calibrar uma sonda** (a cadeia inteira: sonda, frontend e ADC), em magnitude e fase. Uma
**onda quadrada** traz a referência de tempo dentro dela: no centro do pulso, todos os harmônicos são cossenos em fase.
Numa captura que começou num instante qualquer, a fase de cada harmônico ímpar menos n vezes a da fundamental é a fase
da cadeia (a menos de um atraso puro, que não se separa sem uma referência externa). A magnitude de cada harmônico,
dividida pelo 1/n teórico, dá a resposta relativa à fundamental.

**Na bancada:** `./coletar.sh calibrar`: 68 capturas de 30 s e 17 trocas no gerador, ~36 min de captura (~1,5 GB).
Ele pede quadradas de 256, 768, 1280, 2304, 6400, 6912, 20736 e 25344 Hz (20 Vpp, High-Z, no canal 1), todas múltiplos
ímpares de 256 Hz, e as variantes, que mudam os códigos que as bordas atravessam (o INL, abaixo):

* 256 Hz em 16 Vpp com offset de +2 V e de −2 V;
* 1280 Hz em 10 Vpp;
* 6912, 20736 e 25344 Hz em 16 Vpp com offset de +2 V e de −2 V.

Cada uma é capturada a 312,5 kS/s (SPI lento) e a 400 kS/s (rápido), nas faixas ±10,24 V (a de produção do canal de
tensão) e ±2,56 V (a do T3f). O `medir_fase.py` recusa misturar faixas (o PGA do ADS8688 muda com a faixa, e a
resposta pode mudar com ele): o fim da coleta dá um comando por faixa. Opções: `--faixas`, `--taxas 400000:rapido,...`,
`--quadradas 256,1280:10,...`, `--segundos`, `--canal`, `--sonda`, `--grandeza`, `--referencia` (`--help`).

* **Duas taxas bastam?** Bastaria uma: a resposta é da cadeia analógica, antes da amostragem, e não depende da taxa
  (no T3f, 312,5 e 400 kS/s deram a mesma curva a 0,0005 dB e 0,004°). A segunda confere isso, confere que o modo do
  SPI não muda nada e põe o aliasing em outro lugar (um harmônico descartado numa taxa entra na outra).
* **Mais frequências reduzem o erro?** Pouco. O erro aleatório já é pequeno (no T3f, 0,0017 dB e 0,012° na grade). O
  que sobra é sistemático: a forma da quadrada na entrada (a borda do gerador; abaixo), a faixa do ADC, o K e o INL.
  Mais f₁ na mesma amplitude repetem o mesmo erro de INL; o que o reduz são as variantes de amplitude e offset. A
  25344 Hz entrou por outro motivo: um 7º harmônico forte em 177 kHz, onde a incerteza do T3f era a maior.

**A entrada medida: `--referencia` e `--entrada`.** A análise supõe a quadrada IDEAL na entrada: bordas instantâneas,
só o duty fora do lugar. A borda real do gerador entra como se fosse da cadeia: no T3f, um "polo de 800 kHz" que a
quadrada sozinha não diz se é do gerador ou da cadeia (até 0,21 dB em 178 kHz). Com a forma de onda da entrada medida
por um instrumento de banda muito maior que a da cadeia, cada harmônico da captura é dividido pelo mesmo harmônico da
entrada, e a forma da entrada deixa de importar (o duty, a borda, a carga). As duas capturas não precisam ser
simultâneas: os dois invariantes não dependem do instante, só precisam ser da mesma forma de onda (o gerador parado na
mesma quadrada).

1. `./coletar.sh calibrar --referencia`: em cada pausa, ele pede também, no osciloscópio, a ponta **THDP0200** na
   entrada da sonda (ligada desde o começo, até o fim), o modo **Hi Res** (a média põe nulos nos múltiplos da taxa, de
   onde viria o aliasing), 100 períodos ou mais e 2 MS/s ou mais; durante as capturas, salve a forma de onda com o nome
   que ele dá: `ref_<entrada>.csv` (ex.: `ref_quadrada6912Hz16Vpp+2V.csv`).
2. No computador, copie os `ref_*.csv` para a pasta da coleta e passe `--entrada`:

```fish
uv run scripts/medir_fase.py $DIA/CAL_*/F_*_f20.48_*.bin --entrada $DIA/CAL_*/ref_*.csv --csv $DIA/fase_f20.48.csv --plot $DIA/bode_f20.48.png
```

Cada captura usa a entrada de mesma f₁; entre várias (as variantes), a do nome `ref_<entrada>`, com a `<entrada>` do
nome da captura. Toda captura precisa da sua. Para cada entrada, o log diz quanto ela difere da quadrada ideal (até
quantos dB e graus): é o que a borda do gerador poria na medida sem a referência. Com uma ponta passiva no lugar da
THDP0200, compense-a antes (a descompensação vira um degrau na referência, e ele entra na calibração).

**A sonda de corrente.** Num canal só, funciona com a entrada medida (`--grandeza corrente` a torna obrigatória):
uma corrente quadrada nunca é a ideal (a indutância do circuito e a saída do gerador arredondam as bordas, com o
caráter de carga de capacitor que se vê na tela), e sem a referência isso entraria como se fosse da sonda. A referência
é a **TCP0030A** no condutor (desmagnetize e zere antes). As variantes são só de amplitude (um offset não passa pelo TC
e magnetiza o núcleo), e a faixa padrão é a menor (±2,56 V): passe a de produção do canal com `--faixas`.

```bash
./coletar.sh calibrar --grandeza corrente --canal 0 --sonda sct013_100a_sn001 --faixas 5.12
```

O passa-alta do TC (alguns Hz) não estraga a fase: a parte linear do adiantamento dele, o erro da fundamental tirado
de cada captura já absorve. O que sobra é uma curvatura de ~0,1 a 0,2° nos harmônicos mais baixos; `--passa-alta` a
mede (ajusta o passa-alta e relata, sem mudar o perfil). A sensibilidade do canal é de **50,9 mV/A** no pino (medida; até 11/11/2026 este guia supunha 60 µV/A, o SCT013
sobre 0,12 Ω): o gerador sozinho com 20 espiras (~3 A·espira) dá ~0,3 Vpp, e o que limita é a **faixa**: ±2,56 V
satura acima de 50 A·espira de pico (±5,12 V, de 101; ±10,24 V, de 201). O `calibrar` confere o nível de cada captura
com `--esperado-vpp` (o pico a pico no pino com a quadrada de 20 Vpp) e, sem ele, acusa o sinal fraco.

#### A razão de dois canais: `--canal-referencia`

Para a fase entre tensão e corrente (potência, impedância e direção de emissão por componente), o método é outro:
os **dois canais ao mesmo tempo**. O TC no canal medido e, no de referência, a tensão num resistor do mesmo laço,
pelo divisor (a cadeia de tensão já calibrada):

```text
fonte de corrente quadrada ─► R (NÃO indutivo) ─► N espiras no SCT013 ─► retorno
                              │                   (o TC do lado do terra)
                              └─► divisor ─► canal 1 (±10,24 V)        SCT013 ─► canal 0 (±2,56 V)
```

Como os dois canais veem a mesma corrente no mesmo instante, a razão entre eles em cada harmônico é H_I/H_V com a
fase **absoluta**, qualquer que seja a forma da corrente (a borda, o duty, o gerador limitando), sem modelo, sem fase
mínima e sem o osciloscópio. O atraso de 1/taxa total entre os canais da varredura (2,5 µs a 400 kS/s) é descontado.
A corrente no laço é a tensão no resistor (que o perfil de tensão converte) dividida pela impedância dele, e o TC
enxerga N espiras dela: `H_I = razão · (faixa_I/faixa_V) · (G_I/G_V) · Z / N · H_V`. Em V·I*, a fase de H_V se cancela:
para a potência, só a fase da razão importa. Com dois canais, cada um vai a metade da taxa: até ~95 kHz a 400 kS/s, o
mesmo limite de qualquer análise V×I em produção.

1. **A impedância do resistor** (um de fio é indutivo: 30° em 100 kHz não são raros): no osciloscópio, a THDP0200
   sobre ele e a TCP0030A pelo fio, na mesma captura, uma quadrada de f₁ baixa e uma de f₁ alta. O `medir_shunt.py`
   dá Z(f) (e R e L), o `--shunt` do passo 3:

   ```fish
   uv run scripts/medir_shunt.py $DIA/shunt_1280Hz.csv $DIA/shunt_20736Hz.csv --var-tensao CH1 --var-corrente CH2 --resistencia-dc 10.02 --csv scripts/sondas/shunt_laco.csv --plot $DIA/shunt.png
   ```

   Com um resistor de filme não indutivo medido a 4 fios, `--resistencia 10.02` basta.
2. **Na bancada:** o calibrar com o canal de referência (e, com `--diafonia`, 3 quadradas com o condutor fora da
   garra: o vazamento da tensão no canal de corrente, que a análise subtrai; a diafonia cresce com a frequência):

   ```bash
   ./coletar.sh calibrar --grandeza corrente --canal 0 --canal-referencia 1 --diafonia --resistencia 10.02 --espiras 20 --sonda sct013_100a_sn001
   ```

3. **No computador**, com o perfil COM fase da cadeia de tensão na faixa do canal de referência:

   ```fish
   uv run scripts/medir_fase.py $DIA/CAL_*/F_*_f5.12_*.bin --canal 0 --canal-referencia 1 --perfil-referencia scripts/sondas/cadeia_tensao_fase_1024.json --shunt scripts/sondas/shunt_laco.csv --espiras 20 --ganho 19.65 --diafonia $DIA/CAL_*/W_*_f5.12_*.bin --csv $DIA/razao.csv --plot $DIA/razao.png --saida-perfil scripts/sondas/sct013_100a_sn001.json
   ```

   O perfil sai absoluto (K incluso: o R a 4 fios e o K da tensão do T2 dão ~0,1 a 0,2 %, melhor que a ponta), com a
   fase e o bloco `resposta_fase.razao` (a razão medida, a que a correção de V·I vai usar). O `--csv` grava os
   harmônicos, a grade absoluta (`_grade.csv`) e a da razão (`_razao.csv`).
4. **Acima de ~95 kHz** (só a magnitude da corrente importa ali), o método de um canal com a entrada medida, ancorado
   no perfil da razão: `--ancora` tira dele o K e o atraso, na sobreposição, e diz o resíduo entre os dois métodos (a
   conferência); o perfil gravado usa os pontos da âncora até o fim dela e os da curva acima:

   ```fish
   uv run scripts/medir_fase.py $DIA/CAL1_*/F_*_f5.12_*.bin --canal 0 --entrada $DIA/CAL1_*/ref_*.csv --ancora scripts/sondas/sct013_100a_sn001.json --passa-alta --saida-perfil scripts/sondas/sct013_100a_sn001_190k.json
   ```

   **Ou sem o osciloscópio: capturas separadas** (`--separadas`). Para cada quadrada, o gerador parado nela, três
   capturas em seguida: o canal medido sozinho, o de referência sozinho (os dois a 400 kS/s, até ~190 kHz) e os dois
   juntos. Duas capturas separadas não têm instante em comum, mas cada harmônico relativo à fundamental da própria
   captura (girado por n vezes a fase dela) não depende do instante: a razão disso entre as duas é H_I/H_V a menos de
   n·θ₁ e da mudança de amplitude do gerador entre elas. A captura de dois canais da mesma quadrada dá as duas coisas
   (θ₁ e o módulo da fundamental), e nos harmônicos que ela também mede (abaixo de 95 kHz) os dois métodos se
   conferem. Saem magnitude e fase até onde vai o perfil de tensão de referência. Com `--ancora`, o resultado é
   emendado num perfil de outra sessão da mesma sonda (K e o atraso na sobreposição): o Z do laço de cada sessão
   entra no `--shunt` dela.

   ```fish
   uv run scripts/medir_fase.py $DIA/ALT_*/IV_*.bin --canal 0 --canal-referencia 1 --separadas $DIA/ALT_*/I_*.bin $DIA/ALT_*/V_*.bin --perfil-referencia scripts/sondas/cadeia_tensao_fase.json --shunt $DIA/shunt_laco.csv --espiras 16 --ganho 19.65 --ancora <perfil da coleta> --saida-perfil scripts/sondas/sct013_100a_sn001.json
   ```

**O que torna o perfil de corrente confiável** (o roteiro do T10 tem o passo a passo):

* os dois métodos concordarem na sobreposição (o resíduo do `--ancora`), e senoides fora da grade (`gerar_perfil_sonda.py
  --reter` e `--comparar-com`, abaixo);
* a garra invertida: o sinal indutivo troca de sinal, o acoplamento capacitivo entre o primário e o secundário não;
* N = 10 e N = 20, e duas amplitudes: a linearidade e o INL em sinal pequeno (dezenas de LSB);
* reabrir a garra e repetir, e outro dia.

**Sem a entrada medida:**

```fish
uv run scripts/medir_fase.py $DIA/CAL_*/F_*_f20.48_*.bin --csv $DIA/fase_f20.48.csv --plot $DIA/bode_f20.48.png
```

Para cada captura, ele mostra:

* a f₁ medida e o duty estimado;
* quantos harmônicos entraram e por que os outros saíram: aliasing sobre eles, SNR abaixo de 30 dB ou um nulo do
  duty (com `--entrada`, a SNR da entrada e os harmônicos que ela não mediu; o duty deixa de importar).

**Como as capturas viram uma curva só.** Cada captura é dividida em blocos de ~3 s. A média coerente deles dá a
medida, e a dispersão entre eles, a incerteza. Somam-se a ela:

* um piso por harmônico, `--piso-sistematico` (padrão 0,02 LSB, o INL do ADC): um harmônico fraco pesa pouco;
* o erro do duty (sem `--entrada`) ou o ruído da entrada medida (com ela).

Depois, a **costura**. A quadrada de 256 Hz mede o ganho e a fase na fundamental de cada uma das outras (todas são
múltiplos ímpares dela), e cada captura é posta na mesma escala por essa medida, não pelo modelo. Por fim, uma
**grade** de 20 faixas por década: em cada faixa, a média ponderada de todos os harmônicos que caem nela. O que
domina cada faixa é a quadrada que tem ali os harmônicos mais fortes: as de f₁ alta em alta frequência.

**O que limita a medida é o INL do ADC, não o ruído.** Em cada borda da quadrada, o INL faz um erro cujo espectro é
o mesmo qualquer que seja a f₁. Numa dada frequência, o erro relativo é o mesmo em todas as capturas: comparar f₁
diferentes não o mostra, e captura mais longa não o reduz. O que o revela é mudar os códigos que as bordas
atravessam, isto é, a amplitude e o offset (as variantes). A média das variantes o reduz: na simulação, com um INL
de 0,4 LSB, de ~0,2° para ~0,05° a 150 kHz. A dispersão entre as variantes vira o piso de incerteza por harmônico:
quando ela passa do `--piso-sistematico`, a análise passa a usá-la (`--piso-fixo` impede). Antes, sai de cada
variante o erro do INL na fundamental (|X₁| e arg X₁, abaixo), que a costura já tira: contado, ele dobrava o piso
no T3f (0,165 LSB em vez de 0,080).

No fim, três conferências:

* o χ² mediano das faixas: ~1 quer dizer que as capturas concordam dentro das incertezas;
* a diferença entre as curvas de 312,5 e de 400 kS/s, que deveria ser só ruído;
* a dispersão entre as variantes de cada quadrada (o INL).

O `--csv` grava os harmônicos e, ao lado, a grade (`_grade.csv`).

Depois, o ajuste do modelo: o passa-baixa de 2ª ordem e, se ele se pagar, um **polo real a mais**. Com `--polo auto`
(o padrão), o polo entra quando baixa o BIC (χ² + parâmetros × ln N) em mais de 10; `--polo sim` e `--polo nao`
forçam. No T3f de 22/10/2026 ele entrou, em ~800 kHz: sem ele, a magnitude acima de 100 kHz fica 0,1 a 0,2 dB abaixo
do 2ª ordem. O ajuste é feito de três jeitos: pela magnitude e pela fase juntas, só pela magnitude e só pela fase. Se
os três dão o mesmo f0 e Q (a ±3 σ), a cadeia é o modelo, de **fase mínima**, e a função de transferência do
relatório fica confirmada pela fase. Se não, ele avisa: a fase medida é a que vale.

**O erro da fase da fundamental.** Um erro δ na fase medida da fundamental entra em `arg Xₙ − n·arg X₁` multiplicado
por n. No T3f, ~1 LSB de INL em quadratura com a fundamental dá δ de 0,005° a 0,016°, conforme a amplitude e o
offset (e igual nas duas taxas), e isso são 10° no harmônico 580 da quadrada de 256 Hz. O ajuste e a costura acham
um δ por captura e o tiram. O que sobra é a curvatura da fase, que é o que o filtro tem. Na captura de f₁ mais baixa,
que ancora as outras, o δ vira um atraso puro, que a medida não define de qualquer jeito.

**O perfil com a fase:** acrescente `--perfil-base scripts/sondas/cadeia_tensao_312k.json --saida-perfil
scripts/sondas/<id>.json`. A magnitude é a relativa da quadrada vezes K, o ganho em baixa frequência: por padrão a
mediana do perfil base abaixo de 1 kHz, ou `--ganho-baixa-frequencia 0.99795` (o T2, em DC, com o Fluke). Cada ponto
ganha `fase_rad`. O perfil continua corrigindo a magnitude como sempre.

**Escolha da f₁:** a taxa dividida por f₁ não pode ficar perto de um inteiro par, senão o aliasing dos harmônicos
altos cai em cima dos ímpares (o `medir_fase.py` acusa e descarta). As do `calibrar` servem a 312,5, 320, 390,625 e
400 kS/s. A f₁ baixa
dá muitos pontos e a alta, mais sinal por harmônico: num harmônico de ordem n, a amplitude é 1/n da fundamental. Um
erro de duty pesa nos harmônicos altos da f₁ baixa, e os perto do nulo são descartados.

**Precisa refazer o perfil por senoides (`coletar.sh sonda`)?** Não. A quadrada mede a magnitude relativa sem
instrumento de referência; na senoide, a referência é o osciloscópio. No T3f, as senoides de 22/10 ficaram 1,2 a
1,3 dB acima da quadrada acima de ~40 kHz, a queda da referência do osciloscópio (suspeita: a ponta descompensada;
a conferência está no roteiro). O ganho absoluto vem do K: o T2, em DC, com o Fluke, levado à faixa da captura pelo
T0 (0,99743 em ±2,56 V). Uma varredura por senoides só serve de conferência independente, e com a ponta compensada.

---

## Real ou imagem? `adc_tool.py aliasing`

**O problema.** O único anti-aliasing da cadeia é o passa-baixa interno do ADS8688 (2ª ordem, ~15 kHz). Ele atenua o
que está acima da Nyquist, mas pouco mais do que o que está logo abaixo: a 400 kS/s, uma imagem chega a 130 kHz só
~13 dB abaixo de um componente real de mesma amplitude (vinda de 270 kHz) e a 150 kHz, só ~9 dB (de 250 kHz). Fontes
chaveadas emitem acima de 150 kHz, então, numa captura só, um pico no topo da banda pode ser uma imagem.

**O método.** Capture o mesmo sinal em várias taxas. Um componente real abaixo das Nyquist aparece na mesma
frequência em todas; uma imagem muda de lugar, e as posições dão a frequência de entrada. A amplitude também tem de
bater, porque o filtro do ADC age antes da amostragem e atenua a mesma entrada igual em todas. Na BeagleBone, o
`coletar.sh` faz as capturas (400, 390,625 e 320 kS/s, 10 s cada, na faixa certa para o sinal):

```bash
./coletar.sh aliasing
```

No computador, o comando que ele mostra no fim:

```bash
uv run scripts/adc_tool.py aliasing $DIA/ALS_<data>/X_*_sinal_*.bin --csv aliasing.csv
```

Com duas capturas feitas à mão (`ler_adc` em duas taxas) também serve: `adc_tool.py aliasing A.bin B.bin`.

A saída é uma tabela, um componente por linha: a frequência de entrada deduzida, onde ele aparece em cada captura (A
é a primeira, a referência), a amplitude em cada uma (em dBV no pino do ADC, sem a correção da sonda) e o diagnóstico:
`real`, `real em A; imagem em B` (acima da Nyquist de B), `imagem em todas, de X kHz`, `sem pico em C` ou `sem par
nas outras capturas`. Com duas capturas e um tom de 270 kHz:

```
     entrada         em A      dB         em B      dB   diagnóstico
       (kHz)        (kHz)                (kHz)
      60.000       60.000   -26.0       60.000   -26.0   real
     270.000      130.000   -26.0       50.000   -26.0   imagem nas duas, de 270.00 kHz
```

* **As taxas:** 400, 390,625 e 320 kS/s são exatas (200 MHz ÷ 500, 512 e 625 ticks) e têm Nyquist ≥ 160 kHz, acima
  da banda. Qualquer taxa até o teto da PRU serve (`--taxas`).
* **Por que três:** algumas entradas caem no mesmo lugar em duas taxas (com 400 e 320 kS/s, 360 kHz aparece em 40 kHz
  nas duas, como um real de 40 kHz). Com duas, a ferramenta marca um pico ali como `AMBÍGUO`, com a entrada mais baixa
  como a provável (o filtro atenua a de cima ~40 dB a mais). A 3ª taxa desfaz isso: cada par contra a 1ª captura dá as
  entradas possíveis, e vale a que todos aceitam. No fim, a ferramenta diz se ainda sobra alguma posição ambígua.
* **As capturas não são simultâneas** (o ADC é um só): a emissão tem de ser estável entre elas. Uma diferença de
  amplitude acima de `--tolerancia-db` (3 dB) sai marcada; `--tolerancia-hz` (100 Hz) aceita uma emissão que deriva.
* **Opções:** `--canal`, `--freq-min` (2 kHz), `--freq-max` (98 % da Nyquist de cada uma), `--acima-do-piso` (20 dB
  acima da mediana do espectro), `--resolucao` (25 Hz), `--f-max-entrada` (1 MHz), `--max-segundos` (10 s).

---

## Medir uma captura para o relatório: `medir_captura.py`

O `adc_tool.py` mostra o sinal; o `medir_captura.py` o **mede** e imprime números com unidade, prontos para uma tabela. Serve para caracterizar o ADC (ruído, distorção), conferir a integridade de uma captura e comparar com um osciloscópio.

```bash
uv run scripts/medir_captura.py captura.bin                          # tudo sobre o maior tom
uv run scripts/medir_captura.py curto_*.bin --sem-tom --csv res.csv  # só ruído; uma linha de CSV por canal
# com várias capturas, a saída termina com uma tabela-resumo (uma linha por canal) para comparar de relance
uv run scripts/medir_captura.py t.bin --freq 10000 --referencia-rms 1.7654 --referencia-freq 10000.02
```

O que ele mede, por canal:

* **Estatística**: DC, RMS CA, pico a pico, saturação (acima de 0,05% das amostras no fundo de escala, ele avisa).
* **Ruído**: densidade (nV/√Hz, pela mediana do espectro) e ruído RMS em LSB.
* **Tom e distorção**: frequência e amplitude (pico e RMS) do maior pico, THD (até o harmônico `--harmonicos`, padrão 9; os que passam de Nyquist são medidos dobrados e marcados `[alias]`), SINAD, SNR, ENOB (corrigido para um tom abaixo do fundo de escala) e SFDR.
* **Continuidade**: salto de fase do tom entre segmentos, em amostras equivalentes e em µs. Uma amostra perdida ou duplicada vale ~1,0; acima de 0,5 é descontinuidade. Num tom que passeia, como a rede elétrica, a fase varia mais que a de uma amostra perdida: a ferramenta escreve `NÃO DÁ PARA VER UMA AMOSTRA` e de que tamanho um salto teria de ser para aparecer.
* **Jitter de amostragem** (com tom): o erro de tempo das amostras, em ns rms. Uma amostra fora do instante erra `inclinação × atraso`: a ferramenta separa o ruído que cresce com a inclinação do tom (nos cruzamentos por zero) do que não cresce (nos picos, o ruído do ADC). As capturas de 21/10/2026 davam ~8,5 ns (a espera antiga da PRU); com a grade exata, o que sobra é do gerador e do ADC. Precisa de um tom estável bem acima do ruído (o de 10 kHz do roteiro dá ~0,3 ns de piso).
* **Degraus de tempo**: quanto a grade andou, em ns, em cada troca de buffer e em cada rebase do contador da PRU (a cada 2^31 ciclos = 10,74 s), com a fase do tom ajustada antes e depois de cada um. Para comparação, o mesmo a meio caminho entre eles ("longe deles"): é a escala do nada aconteceu.
* **Trocas de buffer**: o salto em cada troca de buffer da PRU contra o típico dos outros segmentos. Um atraso fixo a cada troca, como os 6,97 µs do firmware antigo, vale menos de meia amostra com 2 canais ou mais e passaria pela continuidade; aqui ele aparece como `DESTOAM` (mediana das trocas acima de 10 vezes o típico e de 0,05 µs). Uma captura de 1 bloco não tem troca, e a ferramenta diz isso.
* **Começo da captura**: por padrão, pula os primeiros 200 µs de cada canal (o transitório de uma troca de faixa; `--inicio 0` mede tudo e avisa se o começo destoar).
* **Acoplamento** (2 canais ou mais): diafonia (quanto do tom do canal mais forte aparece nos outros) e atraso entre canais, contra o esperado (`Δposição ÷ taxa total`).
* **Comparação com instrumento**: `--referencia-rms` (RMS do tom lido no osciloscópio, na unidade do canal) e `--referencia-freq` (Hz, do contador) dão o erro em % e em ppm. `--amplitude-referencia` (a amplitude injetada, com unidade e tipo; padrão: a dos metadados) e `--osciloscopio` (o `.m` do mesmo sinal) comparam o ADC com a amplitude ajustada e com a medida do osciloscópio (veja "Conferir o método com o osciloscópio"). A análise usa a taxa que a PRU de fato gera (`clock ÷ ticks`; veja [Plotagem](#plotagem)); `--fs-pedida` usa a pedida.

Canais de corrente com sonda registrada no cabeçalho são corrigidos pelo perfil antes das métricas, como no `adc_tool.py`. Nesse caso, ruído, SINAD e ENOB **não** descrevem o ADC: use `--sem-correcao-sonda` para caracterizá-lo. O método (FFT única, janela Kaiser β = 14, vazamento abaixo de −110 dBc) e os limites estão em [`software-architecture.md`](software-architecture.md) e no docstring de `supraharmonicos/metricas_captura.py`; os testes de laboratório que o usam, em [`lab-procedure.md`](lab-procedure.md).

---

## Guardar as capturas sem perdas: `compactar_amostras.py`

Um `.bin` guarda as amostras cruas, 2 bytes cada, sem compressão. O `compactar_amostras.py` junta pastas inteiras (as capturas e o que mais estiver nelas: `.csv`, logs, planos de coleta) num único **pacote** `.zpaq.tar` com cerca de 11 % do tamanho, e só o dá por pronto depois de relê-lo do disco, descomprimir tudo e conferir que cada arquivo volta **idêntico, bit a bit** (SHA-256). Precisa do `zpaq` (`sudo apt install zpaq`; se faltar, o script oferece instalar).

```fish
set P $DADOS/lab/2026-10-19_<data>.zpaq.tar                    # o nome que o comando abaixo cria
uv run scripts/compactar_amostras.py $DADOS/lab/2026-10-19      # → o pacote, ao lado da pasta
uv run scripts/compactar_amostras.py listar $P                  # o que tem dentro (instantâneo)
uv run scripts/compactar_amostras.py extrair $P                 # restaura tudo na pasta atual
uv run scripts/compactar_amostras.py extrair $P T7c_10min.bin -d /tmp/x   # só um
uv run scripts/compactar_amostras.py verificar $P               # confere o pacote (de vez em quando)
```

* **O que entra.** Tudo o que houver nas pastas dadas, recursivamente, com o caminho a partir da pasta (como o `tar`): `compactar $DADOS/lab` guarda `lab/2026-10-19/...`. Sem `-o`, o pacote é criado **ao lado** da (primeira) pasta, nunca na pasta atual (que costuma ser o repositório). `--excluir '*.png'` deixa algo de fora; links simbólicos não entram (o script avisa).
* **O que ele usa da máquina.** Um compressor por núcleo, até o que couber em 70 % da memória livre (~800 MB cada; `--memoria GB` e `-j N` mudam isso), com prioridade baixa: o computador continua usável. A tela mostra o progresso e o tempo que falta. O zpaq -m5 é lento e simétrico: os 407 MB das capturas até out/2026 levaram 15 min para comprimir e outros 15 para verificar (i7-7700HQ, 8 processos, ~0,07 MB/s cada). Um arquivo grande vira peças de 64 MiB e cada peça ocupa um processo do começo ao fim, então é a maior peça que costuma decidir o tempo total. `--rapido` usa o xz: ~20 vezes mais rápido, pacote ~40 % maior, não precisa do zpaq.
* **Nada fica pela metade.** Até ser verificado, o pacote se chama `*.parcial`; um Ctrl+C ou erro apaga o parcial e os temporários. Se um original mudar durante a compactação, o script para e pede para rodar de novo.
* **Liberar o espaço.** `--remover-originais` apaga os originais depois da verificação, só os que continuam idênticos ao que foi guardado (cada um é conferido de novo), e pede confirmação (`--sim` para não perguntar). Ainda assim, guarde o pacote em **dois lugares** (outro disco, nuvem): é a única cópia dos dados.
* **Extrair.** Os arquivos voltam com a data e as permissões originais, cada um conferido pelo SHA-256 antes de ganhar o nome final. O padrão pode ser o nome do arquivo, um caminho, uma pasta (`2026-10-19/capturas`) ou um curinga (`'*100Hz*'`). Um arquivo que já existe no destino é pulado (`--sobrescrever` para substituir).

**Por que zpaq, e o que tem dentro.** Medido nas capturas do projeto: o ruído do ADC limita qualquer compressor sem perdas a ~1,1–2,2 bits por amostra, e o zpaq -m5 (modelagem de contexto) é o que chega mais perto (~10 % do original; 7-Zip e xz ficam em ~14 %, FLAC em ~15 %). Antes de comprimir, as amostras de uma captura multicanal são **desentrelaçadas** (todas do canal 0, depois as do 1...), o que rende ~6 % numa captura de 8 canais. Nas capturas até out/2026 (407 MB, 129 arquivos), o pacote ficou com **44,9 MB (11,0 %)**; o 7-Zip do script antigo dava 59,4 MB (14,6 %), e o `--max` dele (zpaq -m5 com tudo num arquivo só) 45,1 MB, sem verificação, sem extração de um arquivo isolado e com 4,7 GB de RAM. Ou seja: o zpaq já está perto do limite que o ruído do ADC permite, e o ganho deste script sobre aquele modo é a segurança, não o tamanho. O pacote é um `tar` comum com um `LEIA-ME.txt` que explica como recuperar tudo **sem este programa** (só `tar`, `zpaq` e, para as capturas multicanal, cinco linhas de numpy), um `manifesto.json` legível (caminhos, tamanhos, datas, SHA-256, resumo do cabeçalho de cada captura) e as peças `pecas/*.zpaq`, uma (ou mais, num arquivo grande) por arquivo. Uma peça corrompida estraga só o arquivo dela, e o `verificar` diz qual.

---

## O arquivo `.bin`

Um `.bin` é um **cabeçalho de 4096 bytes** (1024 até a versão 8; o tamanho está no próprio cabeçalho) seguido das **amostras brutas** (2 bytes cada, intercaladas por canal: com N canais, a amostra `i` pertence ao canal `lista_canais[i % N]`).

O cabeçalho começa com o texto `SHAN` e termina com um **CRC-32**; se o `adc_tool.py` perceber que o CRC não confere (arquivo truncado ou corrompido), ele avisa. Campos principais:

| Campo | Descrição |
|---|---|
| `versao_cabecalho` | Versão do formato (hoje 5) |
| `timestamp_unix` | Instante da captura (UTC) |
| `frequencia_hz` | Frequência total de amostragem |
| `lista_canais` | Canais capturados, em ordem crescente |
| `grandeza_por_canal`, `sonda_id_por_canal` | Grandeza e sonda de cada canal (versão 2) |
| `faixa_adc_por_canal` | Código da faixa de entrada do ADC de cada canal: 0 = ±10,24 V, 1 = ±5,12 V, 2 = ±2,56 V (versão 3) |
| `amostras_atrasadas`, `buffers_sobrescritos`, `quadros_preambulo_ruim` | Integridade da captura, contada pela PRU (versão 4; veja [Integridade da captura](#integridade-da-captura-e-taxa-máxima)) |
| `atraso_cs_iteracoes` | Atrasos do CS usados na captura (versão 4; `--atraso-cs`) |
| `modo_spi`, `divergencias_fase_a`, `divergencias_fase_c` | O SPI da captura (0 = padrão; 1, 2, 3 = rápido gravando a fase A, B ou C) e os quadros em que a fase A ou a C discordou da B (versão 7; `--spi`) |
| `versao_firmware` | Qual build do `ler_adc` gravou a captura: o `git describe` do repositório (versão 5) |
| `taxa_medida_hz` | Taxa total medida pelo relógio do ARM, 0 se a captura teve 1 bloco (versão 5) |
| `pru_clock_hz`, `sample_period_ticks` | O relógio da PRU e o período em ciclos: `clock ÷ ticks` é a taxa que a análise usa |
| `samples_per_buffer`, `bytes_por_amostra` | Geometria dos blocos: o tamanho de cada bloco (o buffer do ping-pong) em amostras **brutas**, gravado desde a versão 1. Era sempre 1 048 576 (2 MiB, ~10,5 s a 100 kS/s); desde a v1.1.5, é o do `--amostras-por-bloco` (de 1 024 a 1 048 576), e a análise lê qualquer um |
| `buffers_ping_pong` | Quantos buffers a PRU alterna na DDR (2; versão 5). O `adc_tool.py info` mostra a geometria inteira: `Ping-pong: 2 buffers de 1048576 amostras brutas (2.0 MiB cada; ... por canal; cada bloco dura ... s)` |
| `blocos_gravados`, `total_amostras_gravadas` | Totais reais, preenchidos ao final da captura |
| `titulo`, `descricao` | Texto livre (`-t`, até 127 bytes; `-d`, até 271 bytes; até o cabeçalho v7, 63 e 255). Convenção para calibração: um trecho `ref: f=1000Hz amp=500mVpp` na descrição registra a frequência e a amplitude injetadas, e o `gerar_perfil_sonda.py` o lê; texto livre antes ou depois é ignorado |
| `placa`, `sistema_operacional`, `kernel` | A BeagleBone da captura: modelo, revisão e nº de série (da EEPROM), a imagem do sistema e o kernel (versão 8). O nº de série separa uma placa da outra: o erro do cristal, e da taxa, é de cada uma |
| `relogio_sincronizado`, `timestamp_ns` | Se o relógio estava sincronizado por NTP (sem isso a data pode estar errada: a placa não tem RTC) e a fração de segundo do início (versão 8) |
| `uptime_s`, `carga_1min`, `memoria_disponivel_kib` | Há quanto tempo a placa estava ligada, a carga do ARM e a memória disponível no início (versão 8) |
| `crc32_amostras` | O CRC-32 de todas as amostras gravadas (versão 9). O `adc_tool.py info` o confere contra o arquivo: diz se a captura no computador é, bit a bit, a que a BeagleBone gravou (cópia interrompida, disco com defeito, arquivo editado) |
| `id_captura`, `hostname`, `linha_de_comando` | Um identificador aleatório por captura (continua valendo se o arquivo for renomeado), a BeagleBone e os argumentos exatos do `ler_adc` (versão 9) |
| `ganho_por_canal` | O `--ganho` declarado no `ler_adc` (unidades físicas por volt no pino: 19.357 no divisor de tensão, 19.65 na sonda de corrente). É o padrão do `--ganho` do `adc_tool.py` e do `medir_captura.py` (versão 9) |
| `codigo_minimo/maximo_por_canal`, `media/desvio_codigos_por_canal`, `amostras_saturadas_por_canal` | O sinal de cada canal medido pelo `ler_adc` em **todas** as amostras: pico a pico, média, RMS sem o DC e quantas bateram no fundo de escala (versão 9). O `ler_adc` avisa a saturação no fim da captura |
| `timestamp_fim_*`, `duracao_monotonica_s`, `pior_bloco_ms` | Quando o último bloco ficou pronto, quanto a captura durou pelo relógio do ARM e o bloco que mais demorou para ser copiado e gravado (versão 9) |
| `disco_saida_*_kib`, `disco_programa_*_kib` | Total e livre (como o `df`) do disco do `.bin`, no início e no fim, e do disco onde está o `ler_adc` (versão 8). O `ler_adc` avisa antes de começar se o disco não comporta a captura |
| `header_crc32` | Detecta corrupção do cabeçalho |

Arquivos feitos antes do cabeçalho existir continuam sendo lidos (veja [Capturas sem cabeçalho](#capturas-sem-cabeçalho-arquivos-antigos)), e os de versão 1 a 7 do cabeçalho também. A tabela completa, com os deslocamentos de cada campo, está em [`project-context.md`](project-context.md) (seção `formato_bin_v2`, que descreve todas as versões até a 8).

**Capturas feitas antes de out/2026** (cabeçalho versão 3 ou anterior) têm um salto de ~7 µs a cada bloco (~0,7 amostra a 100 kS/s), um defeito do firmware antigo já corrigido. Numa análise de um bloco só, ele não aparece; numa que atravessa blocos, sim: além da fase e da continuidade, ele derruba o SINAD de uma FFT única (de 63 dB num bloco para ~22 dB em 4 blocos, no T7) e puxa a frequência e a amplitude medidas (+1,5 ppm e −0,3 % em 2 blocos, no T4). O `medir_captura.py` o aponta em qualquer nº de canais (`trocas de buffer : DESTOAM`). Para medir essas capturas, fique dentro do primeiro bloco (`--max-amostras` menor que 1 048 576 ÷ nº de canais).

---

## Utilitários

| Script | Onde roda | O que faz |
|---|---|---|
| `firmware/coletar.sh` | BeagleBone | As coletas de dados, por modo: `conferir`, `calibrar`, `sonda`, `aliasing`, `ruido`, `teto` e `bancada` (veja [Coletar dados](#coletar-dados-coletarsh)); os modos ficam em `firmware/coleta/` |
| `scripts/BeagleBone_Setup.sh` | Computador | A interface com a BeagleBone: `status`, `preparar`, `hora`, `enviar`, `setup`, `ssh`, `trazer`, `montar`/`desmontar` e `configurar`. Veja [Preparar a BeagleBone](#preparar-a-beaglebone) |
| `scripts/medir_shunt.py` | Computador | A impedância Z(f) de um resistor pelo osciloscópio (a tensão e a corrente na mesma captura): R, L e o CSV do `--shunt` do `medir_fase.py --canal-referencia`. Veja [A razão de dois canais](#a-razão-de-dois-canais---canal-referencia) |
| `scripts/compactar_amostras.py` | Computador | (ou `adc_tool.py compactar`) Arquiva pastas de captura sem perdas num pacote `.zpaq.tar` (~11 % do tamanho), conferido bit a bit; também `listar`, `extrair` e `verificar`. Veja [Guardar as capturas sem perdas](#guardar-as-capturas-sem-perdas-compactar_amostraspy) |
| `report/gerar_figuras.py` | Computador | Gera as figuras do relatório (PDF vetorial, já no tamanho final, com o texto composto pelo LaTeX) e um `.tex` com os números citados (macros siunitx). `uv run report/gerar_figuras.py` gera todas; `--listar`, `--png` (prévia), `--formato artigo --idioma en` (coluna de artigo, em inglês), `--saida PASTA` (ex.: a pasta do projeto LaTeX). Inclua no documento sem `width=`, para as fontes baterem com as do texto. As figuras `readme_*` são as do README: SVG transparente, gravado direto em `docs/images/` |
| `report/gerar_marca.py` | Computador | Refaz a marca do projeto em `docs/images/`: o banner do README (uma versão para o tema claro e outra para o escuro), o logo e o ícone do aplicativo (o detalhado e o de 16 a 32 px). `uv run report/gerar_marca.py`; `--saida PASTA` grava em outra pasta, para comparar antes de trocar. Depois de mudar o desenho, commite os SVGs |

---

## Problemas comuns

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| `uv: command not found` | `uv` não instalado | Instale o [`uv`](https://docs.astral.sh/uv/) |
| A janela do gráfico não abre | Computador sem tela (SSH, servidor) | Use `-o grafico.png` para salvar em arquivo |
| `-f/--frequencia é obrigatório no modo de plotagem` | Arquivo sem cabeçalho (captura antiga) | Informe `-f` (frequência total) e `--canais` |
| Aviso "CRC-32 do cabeçalho NÃO confere" | Cópia truncada ou arquivo corrompido | Copie o arquivo de novo e compare o tamanho. Os campos mostrados podem estar errados |
| Aviso "canal N é de corrente mas não tem sonda/perfil resolvido" | A captura não registrou a sonda | Use `--sonda-perfil N:ARQUIVO.json` (ou refaça a captura com `--sonda`) |
| `compactar_amostras.py`: "o zpaq não está instalado" | Falta o compressor | `sudo apt install zpaq`, ou `--rapido` (xz, pacote maior) |
| `ler_adc`: "amostra(s) tomada(s) depois do instante previsto" | Taxa acima do que a PRU alcança com período constante (~419 kS/s com o SPI rápido, ~328 kS/s com `--spi lenta`) | Use o padrão (400 kS/s) ou uma taxa exata menor; a taxa real foi menor que a gravada |
| `ler_adc` sai com código 3, "buffer(s) sobrescrito(s)" | O ARM não gravou um bloco a tempo: amostras perdidas | Refaça; verifique o cartão SD e o que mais está rodando na BeagleBone |
| `medir_captura`: DESCONTINUIDADE "numa troca de buffer da PRU" | Captura feita com o firmware anterior a out/2026 | Recompile o firmware (`./setup.sh`) e capture de novo |
| A captura não termina e a barra de progresso não anda (com `-v` fora de um terminal: nenhuma linha `bloco N gravado`) | PRU parada ou presa | Confira `dmesg \| tail -n 20` e `cat /sys/class/remoteproc/remoteproc1/state`. Rode `./setup.sh` de novo |
| `Erro: o ADC não está respondendo` (amostras todas 0x0000; código 4) | A placa de aquisição sem alimentação (a BeagleBone só no USB) ou os pinos da PRU sem configuração | Ligue a fonte de 5 V no conector da BeagleBone; se persistir, `sudo ./setup.sh` |
| Timestamp do cabeçalho errado | Relógio da BeagleBone desatualizado | Rode `scripts/BeagleBone_Setup.sh hora` no computador |
| `--fft` dá resultado estranho depois de aplicar passa-alta | Filtro removeu a fundamental | Veja o aviso em [FFT ou Welch?](#fft-ou-welch) e rode `--fft` e `--welch` separados |
| `ler_adc` recusa o `-t` ou o `-d` com erro | Título acima de 127 bytes ou descrição acima de 271 (o texto não é truncado) | Encurte o texto (letras acentuadas ocupam 2 bytes) |
| Canais parecem trocados | Você digitou os canais fora de ordem | O ADC sempre varre em ordem crescente. Deixe a ordem vir do cabeçalho (não passe `--canais`) |
| `Permission denied` ao rodar `coletar.sh sonda` | Arquivo sem permissão de execução | `chmod +x coletar.sh coleta/*.sh` |
| `coletar.sh sonda`: "o `ler_adc` travou (estourou o tempo limite)" | PRU parada ou presa | Confira o `dmesg` e rode `./setup.sh` de novo; depois refaça o ponto (`R`) |
| `coletar.sh sonda`: "captura incompleta (disco cheio?)" | O `ler_adc` devolve sucesso mesmo com o disco cheio, a captura sai cortada | Libere espaço (copie capturas antigas para o computador) e refaça o ponto |
| `coletar.sh sonda`: "saturou o ADC" | Amplitude do gerador (ou corrente) alta demais | Reduza a amplitude e refaça o ponto. Capturas saturadas são descartadas pelo `gerar_perfil_sonda.py` |
| `coletar.sh sonda`: "frequência medida fora da planejada" | Gerador ajustado errado | Corrija a frequência no gerador e refaça o ponto |
| `coletar.sh sonda`: "praticamente sem sinal" | Gerador desligado, shunt/sonda mal ligados ou canal errado | Confira a bancada e o número de `--canal-sonda` (e `--canal-referencia`, se usou) |
| `coletar.sh sonda`: "sinal fraco" nas frequências altas | Filtro passa-baixa de ~15 kHz embutido no ADS8688 | Esperado. Aumente a amplitude no pino do ADC; aceite o ponto (`C`) se ainda tiver ≥ 0,2% da escala |
| `coletar.sh sonda` recusa o plano: "frequência máxima ... Nyquist" | `--freq-max` ≥ 98% da Nyquist efetiva (taxa ÷ 2 com 1 canal, ÷ 4 com 2) | Aumente `--taxa` ou use 1 canal; para 150 kHz, 400 kHz e 1 canal |
| `coletar.sh sonda`/`gerar_perfil_sonda.py`: amplitude "sem tipo" ou "sem unidade" | `500mV`, `0.5` ou `2rms`: faltou dizer se é pico a pico, pico ou eficaz, ou se é V ou A | Escreva número + unidade + tipo: `500mVpp`, `250mVpk`, `176.8mVrms`, `2Arms` |
| `gerar_perfil_sonda.py`: "informe a referência da grandeza injetada" ou "sem amplitude conhecida" | As capturas não trazem `ref: amp=...` nos metadados e nenhuma flag de referência foi dada | Use `--amplitude-referencia AMP` (mesma amplitude em todas), `--referencia-osciloscopio`, `--referencia-externa` ou `--resistencia-shunt`; ou refaça a coleta com `--amplitude` |
| `gerar_perfil_sonda.py`: "ADC/osciloscópio" ou "osciloscópio vs injetada" diverge mais de ~1% | O gerador não entregou a amplitude ajustada (carga de 50 Ω × alta impedância, planura em frequência alta) | Use o osciloscópio como referência (`--referencia-osciloscopio`) ou corrija o ajuste do gerador |
| `gerar_perfil_sonda.py`: ganho na menor frequência fora de [0,7; 1,3] | `--ganho` diferente de 1 ÷ sensibilidade da sonda | Confira o `--ganho` (sonda de 100 mV/A → 10) e o `--resistencia-shunt` |

Se o problema não está aqui, a referência técnica completa está em [`project-context.md`](project-context.md).
