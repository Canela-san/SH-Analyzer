# O formato SHAN

<!-- Gerado por empacotamento/formato.py, da tabela do motor: não edite à mão. -->

O `.bin` que a placa grava: um cabeçalho fixo e, logo depois dele, as amostras. Esta página basta para ler um arquivo
sem o SH-Analyzer. O mesmo está em [shan.ksy](shan.ksy), para o [Kaitai Struct](https://kaitai.io) gerar o leitor na sua
linguagem, e em [shan-vectors/](shan-vectors/) há um arquivo pequeno de cada versão, com os valores esperados.

## As regras

- Tudo é **little-endian**, sem alinhamento (a struct do C é `packed`).
- Os quatro primeiros bytes são `SHAN`. Sem eles, o arquivo é de antes do cabeçalho: só amostras.
- Os textos são UTF-8 (a sonda, ASCII) e terminam em nulo; o que vem depois não vale.
- Os campos por canal têm 8 posições e seguem a ordem de `lista_canais`, a crescente. As posições além de `num_canais`
  não valem.
- `header_crc32` é o CRC-32 do zlib (o do `.zip`) sobre o cabeçalho inteiro (`tamanho_cabecalho` bytes), com os 4 bytes
  dele em zero.
- Os campos marcados `[final]` só valem com `blocos_gravados` maior que 0: a placa os escreve no fim. Uma captura
  interrompida tem 0 blocos no cabeçalho e as amostras que deu tempo de gravar.
- Uma versão mais nova que a conhecida mantém os campos de antes no mesmo byte: leia os que conhece, e comece as
  amostras em `tamanho_cabecalho`.

## As amostras

Começam no byte `tamanho_cabecalho` e vão até o fim do arquivo: inteiros de 16 bits sem sinal, um canal depois do outro,
na ordem de `lista_canais` (a amostra `i` é do canal da posição `i % num_canais`).

- A taxa de cada canal: `pru_clock_hz / sample_period_ticks / num_canais`. A `frequencia_hz` é a pedida, e difere dela
  quando o período não é um número inteiro de ciclos.
- A tensão no pino do ADC: `(código − 32768) × F / 65536`, com F = 20,48 V, 10,24 V ou 5,12 V para
  `faixa_adc_por_canal` 0, 1 ou 2. Antes da v3, a faixa não era gravada: F = 20,48 V.
- Na unidade medida (V, A, °C), multiplique pelo `ganho_por_canal` (v9), se ele não for 0.

## A versão 9 (a atual): 4096 bytes

### A parte fixa, do byte 0 ao 1023 (a mesma da versão 8)

| Byte | Campo | Tipo | O que é |
|---:|---|---|---|
| 0 | `magic` | char[4] | "SHAN", sem o nulo do fim |
| 4 | `versao_cabecalho` | uint32 | a versão do formato (1 a 9) |
| 8 | `tamanho_cabecalho` | uint32 | os bytes do cabeçalho: 1024 até a v8; desde a v9, onde começam as amostras |
| 12 | `timestamp_unix` | uint64 | o início da captura (s, UTC, pelo relógio da placa) |
| 20 | `frequencia_hz` | uint32 | a taxa total pedida (S/s, todos os canais) |
| 24 | `auto_seq_mask` | uint32 | a máscara dos canais na varredura automática do ADS8688 |
| 28 | `num_canais` | uint32 | quantos canais |
| 32 | `lista_canais` | uint8 × 8 | os canais, em ordem crescente (os que sobram: 0xFF) |
| 40 | `samples_per_buffer` | uint32 | as amostras de cada bloco (o buffer da PRU, de todos os canais) |
| 44 | `bytes_por_amostra` | uint32 | os bytes de cada amostra (2) |
| 48 | `pru_clock_hz` | uint32 | o relógio da PRU (200 MHz) |
| 52 | `sample_period_ticks` | uint32 | o período entre amostras em ciclos da PRU |
| 56 | `primeira_amostra_descartada` | uint32 | 1: a primeira conversão, de antes da varredura, foi descartada |
| 60 | `duracao_pedida_segundos` | float64 | a duração pedida (--duracao; 0 sem ela) |
| 68 | `blocos_gravados` | uint64 | os blocos gravados (0: a captura não chegou ao cabeçalho final) |
| 76 | `total_amostras_gravadas` | uint64 | as amostras gravadas, de todos os canais |
| 84 | `descricao` | char[272] | a descrição (UTF-8, terminada em nulo) |
| 356 | `kernel` | char[32] | o uname -r da placa |
| 388 | `timestamp_ns` | uint32 | a fração de segundo do início |
| 392 | `relogio_sincronizado` | uint32 | 1: o relógio estava sincronizado (NTP) |
| 396 | `uptime_s` | uint32 | há quanto tempo a placa estava ligada |
| 400 | `carga_1min_milesimos` | uint32 | a carga do ARM no último minuto, × 1000 |
| 404 | `grandeza_por_canal` | uint8 × 8 | a grandeza de cada canal: 0 tensão, 1 corrente, 2 temperatura; 0xFF sem uso |
| 412 | `sonda_id_por_canal` | char[32] × 8 | o id da sonda de cada canal (ASCII; vazio = nenhuma) |
| 668 | `faixa_adc_por_canal` | uint8 × 8 | a faixa de cada canal: 0 = ±10,24 V, 1 = ±5,12 V, 2 = ±2,56 V |
| 676 | `amostras_atrasadas` | uint32 | as amostras que a PRU não tirou no instante previsto |
| 680 | `buffers_sobrescritos` | uint32 | os buffers que o ARM não copiou a tempo: amostras perdidas |
| 684 | `quadros_preambulo_ruim` | uint32 | os quadros do SPI com ruído na linha SDO |
| 688 | `atraso_cs_iteracoes` | uint32 × 3 | as esperas do CS (setup, hold, alto), em iterações de 10 ns |
| 700 | `versao_firmware` | char[32] | o git describe do ler_adc que gravou |
| 732 | `taxa_medida_hz` | float64 | a taxa total medida pelo relógio do ARM (0: não medida) |
| 740 | `buffers_ping_pong` | uint32 | quantos buffers a PRU alterna na memória (2) |
| 744 | `folga_minima_ciclos` | uint32 | a menor folga da captura, em ciclos de 5 ns |
| 748 | `atraso_maximo_ciclos` | uint32 | o maior atraso das amostras atrasadas, em ciclos |
| 752 | `ciclos_rebase` | uint32 | os ciclos entre as duas leituras do contador no rebase |
| 756 | `versao_protocolo_pru` | uint32 | a versão do protocolo que a PRU escreveu |
| 760 | `modo_spi` | uint32 | o SPI: 0 lento; 1, 2, 3 rápido, gravando a fase A, B ou C |
| 764 | `divergencias_fase_a` | uint32 | os quadros em que a leitura a 60 ns discordou da de 75 ns |
| 768 | `divergencias_fase_c` | uint32 | idem, a de 90 ns |
| 772 | `titulo` | char[128] | o título (UTF-8, terminado em nulo) |
| 900 | `sistema_operacional` | char[64] | o /etc/dogtag da placa (ou o PRETTY_NAME) |
| 964 | `placa` | char[32] | a EEPROM da placa: modelo, revisão e número de série |
| 996 | `disco_saida_total_kib` | uint32 | o disco da captura (KiB) |
| 1000 | `disco_saida_livre_kib` | uint32 | livre no início (KiB) |
| 1004 | `disco_saida_livre_fim_kib` | uint32 | livre no fim (KiB) |
| 1008 | `disco_programa_total_kib` | uint32 | o disco do ler_adc (KiB) |
| 1012 | `disco_programa_livre_kib` | uint32 | livre (KiB) |
| 1016 | `memoria_disponivel_kib` | uint32 | o MemAvailable da placa (KiB) |
| 1020 | `header_crc32` | uint32 | o CRC-32 (zlib) do cabeçalho inteiro, com este campo zerado |

### A extensão, do byte 1024

| Byte | Campo | Tipo | O que é |
|---:|---|---|---|
| 1024 | `crc32_amostras` | uint32 | [final] o CRC-32 (zlib) das amostras, na ordem do arquivo |
| 1028 | `timestamp_fim_unix` | uint64 | [final] o último bloco visto pronto (s, UTC) |
| 1036 | `timestamp_fim_ns` | uint32 | [final] a fração de segundo do fim |
| 1040 | `pior_bloco_ms` | uint32 | [final] o bloco que mais demorou no ARM: cópia, CRC e gravação |
| 1044 | `duracao_monotonica_s` | float64 | [final] de soltar a PRU ao último bloco, pelo relógio monotônico |
| 1052 | `id_captura` | char[16] | 16 bytes aleatórios: a captura, mesmo com o arquivo renomeado |
| 1068 | `hostname` | char[32] | o uname -n: em qual placa |
| 1100 | `linha_de_comando` | char[512] | os argumentos do ler_adc, como digitados |
| 1612 | `ganho_por_canal` | float64 × 8 | o --ganho de cada canal (unidades por volt no pino; 0 = não declarado) |
| 1676 | `codigo_minimo` | uint16 × 8 | [final] o menor código de cada canal |
| 1692 | `codigo_maximo` | uint16 × 8 | [final] o maior código de cada canal |
| 1708 | `amostras_saturadas` | uint64 × 8 | [final] as amostras de cada canal nos códigos 0 ou 65535 |
| 1772 | `media_codigos` | float64 × 8 | [final] a média dos códigos de cada canal |
| 1836 | `desvio_codigos` | float64 × 8 | [final] o desvio padrão (RMS sem o DC) de cada canal, em LSB |

### A reserva, do byte 1900

Zerada pela placa. Um campo novo entra aqui sem mudar a versão, e o zero quer dizer que ele não existe.

| Byte | Campo | Tipo | O que é |
|---:|---|---|---|
| 1900 | `fim_pelo_computador` | uint32 | 1: a saída contínua caiu, e o computador fechou a captura com o que chegou |
| 2048 | `edicoes` | char[2048] | o que o computador fez com a captura (o recorte), em JSON |

## As versões anteriores: 1024 bytes

Nelas, o byte 1024 já é a primeira amostra. Cada versão só acrescentou campos antes do CRC, menos a 8, que aumentou o
título e a descrição e os mudou de lugar.

### A versão 8

A parte fixa da versão 9, acima.

### A versão 7

| Byte | Campo | Tipo | O que é |
|---:|---|---|---|
| 0 | `magic` | char[4] | "SHAN", sem o nulo do fim |
| 4 | `versao_cabecalho` | uint32 | a versão do formato (1 a 9) |
| 8 | `tamanho_cabecalho` | uint32 | os bytes do cabeçalho: 1024 até a v8; desde a v9, onde começam as amostras |
| 12 | `timestamp_unix` | uint64 | o início da captura (s, UTC, pelo relógio da placa) |
| 20 | `frequencia_hz` | uint32 | a taxa total pedida (S/s, todos os canais) |
| 24 | `auto_seq_mask` | uint32 | a máscara dos canais na varredura automática do ADS8688 |
| 28 | `num_canais` | uint32 | quantos canais |
| 32 | `lista_canais` | uint8 × 8 | os canais, em ordem crescente (os que sobram: 0xFF) |
| 40 | `samples_per_buffer` | uint32 | as amostras de cada bloco (o buffer da PRU, de todos os canais) |
| 44 | `bytes_por_amostra` | uint32 | os bytes de cada amostra (2) |
| 48 | `pru_clock_hz` | uint32 | o relógio da PRU (200 MHz) |
| 52 | `sample_period_ticks` | uint32 | o período entre amostras em ciclos da PRU |
| 56 | `primeira_amostra_descartada` | uint32 | 1: a primeira conversão, de antes da varredura, foi descartada |
| 60 | `duracao_pedida_segundos` | float64 | a duração pedida (--duracao; 0 sem ela) |
| 68 | `blocos_gravados` | uint64 | os blocos gravados (0: a captura não chegou ao cabeçalho final) |
| 76 | `total_amostras_gravadas` | uint64 | as amostras gravadas, de todos os canais |
| 84 | `titulo` | char[64] | o título (UTF-8, terminado em nulo) |
| 148 | `descricao` | char[256] | a descrição (UTF-8, terminada em nulo) |
| 404 | `grandeza_por_canal` | uint8 × 8 | a grandeza de cada canal: 0 tensão, 1 corrente, 2 temperatura; 0xFF sem uso |
| 412 | `sonda_id_por_canal` | char[32] × 8 | o id da sonda de cada canal (ASCII; vazio = nenhuma) |
| 668 | `faixa_adc_por_canal` | uint8 × 8 | a faixa de cada canal: 0 = ±10,24 V, 1 = ±5,12 V, 2 = ±2,56 V |
| 676 | `amostras_atrasadas` | uint32 | as amostras que a PRU não tirou no instante previsto |
| 680 | `buffers_sobrescritos` | uint32 | os buffers que o ARM não copiou a tempo: amostras perdidas |
| 684 | `quadros_preambulo_ruim` | uint32 | os quadros do SPI com ruído na linha SDO |
| 688 | `atraso_cs_iteracoes` | uint32 × 3 | as esperas do CS (setup, hold, alto), em iterações de 10 ns |
| 700 | `versao_firmware` | char[32] | o git describe do ler_adc que gravou |
| 732 | `taxa_medida_hz` | float64 | a taxa total medida pelo relógio do ARM (0: não medida) |
| 740 | `buffers_ping_pong` | uint32 | quantos buffers a PRU alterna na memória (2) |
| 744 | `folga_minima_ciclos` | uint32 | a menor folga da captura, em ciclos de 5 ns |
| 748 | `atraso_maximo_ciclos` | uint32 | o maior atraso das amostras atrasadas, em ciclos |
| 752 | `ciclos_rebase` | uint32 | os ciclos entre as duas leituras do contador no rebase |
| 756 | `versao_protocolo_pru` | uint32 | a versão do protocolo que a PRU escreveu |
| 760 | `modo_spi` | uint32 | o SPI: 0 lento; 1, 2, 3 rápido, gravando a fase A, B ou C |
| 764 | `divergencias_fase_a` | uint32 | os quadros em que a leitura a 60 ns discordou da de 75 ns |
| 768 | `divergencias_fase_c` | uint32 | idem, a de 90 ns |
| 772 | `header_crc32` | uint32 | o CRC-32 (zlib) do cabeçalho inteiro, com este campo zerado |

### A versão 6

| Byte | Campo | Tipo | O que é |
|---:|---|---|---|
| 0 | `magic` | char[4] | "SHAN", sem o nulo do fim |
| 4 | `versao_cabecalho` | uint32 | a versão do formato (1 a 9) |
| 8 | `tamanho_cabecalho` | uint32 | os bytes do cabeçalho: 1024 até a v8; desde a v9, onde começam as amostras |
| 12 | `timestamp_unix` | uint64 | o início da captura (s, UTC, pelo relógio da placa) |
| 20 | `frequencia_hz` | uint32 | a taxa total pedida (S/s, todos os canais) |
| 24 | `auto_seq_mask` | uint32 | a máscara dos canais na varredura automática do ADS8688 |
| 28 | `num_canais` | uint32 | quantos canais |
| 32 | `lista_canais` | uint8 × 8 | os canais, em ordem crescente (os que sobram: 0xFF) |
| 40 | `samples_per_buffer` | uint32 | as amostras de cada bloco (o buffer da PRU, de todos os canais) |
| 44 | `bytes_por_amostra` | uint32 | os bytes de cada amostra (2) |
| 48 | `pru_clock_hz` | uint32 | o relógio da PRU (200 MHz) |
| 52 | `sample_period_ticks` | uint32 | o período entre amostras em ciclos da PRU |
| 56 | `primeira_amostra_descartada` | uint32 | 1: a primeira conversão, de antes da varredura, foi descartada |
| 60 | `duracao_pedida_segundos` | float64 | a duração pedida (--duracao; 0 sem ela) |
| 68 | `blocos_gravados` | uint64 | os blocos gravados (0: a captura não chegou ao cabeçalho final) |
| 76 | `total_amostras_gravadas` | uint64 | as amostras gravadas, de todos os canais |
| 84 | `titulo` | char[64] | o título (UTF-8, terminado em nulo) |
| 148 | `descricao` | char[256] | a descrição (UTF-8, terminada em nulo) |
| 404 | `grandeza_por_canal` | uint8 × 8 | a grandeza de cada canal: 0 tensão, 1 corrente, 2 temperatura; 0xFF sem uso |
| 412 | `sonda_id_por_canal` | char[32] × 8 | o id da sonda de cada canal (ASCII; vazio = nenhuma) |
| 668 | `faixa_adc_por_canal` | uint8 × 8 | a faixa de cada canal: 0 = ±10,24 V, 1 = ±5,12 V, 2 = ±2,56 V |
| 676 | `amostras_atrasadas` | uint32 | as amostras que a PRU não tirou no instante previsto |
| 680 | `buffers_sobrescritos` | uint32 | os buffers que o ARM não copiou a tempo: amostras perdidas |
| 684 | `quadros_preambulo_ruim` | uint32 | os quadros do SPI com ruído na linha SDO |
| 688 | `atraso_cs_iteracoes` | uint32 × 3 | as esperas do CS (setup, hold, alto), em iterações de 10 ns |
| 700 | `versao_firmware` | char[32] | o git describe do ler_adc que gravou |
| 732 | `taxa_medida_hz` | float64 | a taxa total medida pelo relógio do ARM (0: não medida) |
| 740 | `buffers_ping_pong` | uint32 | quantos buffers a PRU alterna na memória (2) |
| 744 | `folga_minima_ciclos` | uint32 | a menor folga da captura, em ciclos de 5 ns |
| 748 | `atraso_maximo_ciclos` | uint32 | o maior atraso das amostras atrasadas, em ciclos |
| 752 | `ciclos_rebase` | uint32 | os ciclos entre as duas leituras do contador no rebase |
| 756 | `versao_protocolo_pru` | uint32 | a versão do protocolo que a PRU escreveu |
| 760 | `header_crc32` | uint32 | o CRC-32 (zlib) do cabeçalho inteiro, com este campo zerado |

### A versão 5

| Byte | Campo | Tipo | O que é |
|---:|---|---|---|
| 0 | `magic` | char[4] | "SHAN", sem o nulo do fim |
| 4 | `versao_cabecalho` | uint32 | a versão do formato (1 a 9) |
| 8 | `tamanho_cabecalho` | uint32 | os bytes do cabeçalho: 1024 até a v8; desde a v9, onde começam as amostras |
| 12 | `timestamp_unix` | uint64 | o início da captura (s, UTC, pelo relógio da placa) |
| 20 | `frequencia_hz` | uint32 | a taxa total pedida (S/s, todos os canais) |
| 24 | `auto_seq_mask` | uint32 | a máscara dos canais na varredura automática do ADS8688 |
| 28 | `num_canais` | uint32 | quantos canais |
| 32 | `lista_canais` | uint8 × 8 | os canais, em ordem crescente (os que sobram: 0xFF) |
| 40 | `samples_per_buffer` | uint32 | as amostras de cada bloco (o buffer da PRU, de todos os canais) |
| 44 | `bytes_por_amostra` | uint32 | os bytes de cada amostra (2) |
| 48 | `pru_clock_hz` | uint32 | o relógio da PRU (200 MHz) |
| 52 | `sample_period_ticks` | uint32 | o período entre amostras em ciclos da PRU |
| 56 | `primeira_amostra_descartada` | uint32 | 1: a primeira conversão, de antes da varredura, foi descartada |
| 60 | `duracao_pedida_segundos` | float64 | a duração pedida (--duracao; 0 sem ela) |
| 68 | `blocos_gravados` | uint64 | os blocos gravados (0: a captura não chegou ao cabeçalho final) |
| 76 | `total_amostras_gravadas` | uint64 | as amostras gravadas, de todos os canais |
| 84 | `titulo` | char[64] | o título (UTF-8, terminado em nulo) |
| 148 | `descricao` | char[256] | a descrição (UTF-8, terminada em nulo) |
| 404 | `grandeza_por_canal` | uint8 × 8 | a grandeza de cada canal: 0 tensão, 1 corrente, 2 temperatura; 0xFF sem uso |
| 412 | `sonda_id_por_canal` | char[32] × 8 | o id da sonda de cada canal (ASCII; vazio = nenhuma) |
| 668 | `faixa_adc_por_canal` | uint8 × 8 | a faixa de cada canal: 0 = ±10,24 V, 1 = ±5,12 V, 2 = ±2,56 V |
| 676 | `amostras_atrasadas` | uint32 | as amostras que a PRU não tirou no instante previsto |
| 680 | `buffers_sobrescritos` | uint32 | os buffers que o ARM não copiou a tempo: amostras perdidas |
| 684 | `quadros_preambulo_ruim` | uint32 | os quadros do SPI com ruído na linha SDO |
| 688 | `atraso_cs_iteracoes` | uint32 × 3 | as esperas do CS (setup, hold, alto), em iterações de 10 ns |
| 700 | `versao_firmware` | char[32] | o git describe do ler_adc que gravou |
| 732 | `taxa_medida_hz` | float64 | a taxa total medida pelo relógio do ARM (0: não medida) |
| 740 | `buffers_ping_pong` | uint32 | quantos buffers a PRU alterna na memória (2) |
| 744 | `header_crc32` | uint32 | o CRC-32 (zlib) do cabeçalho inteiro, com este campo zerado |

### A versão 4

| Byte | Campo | Tipo | O que é |
|---:|---|---|---|
| 0 | `magic` | char[4] | "SHAN", sem o nulo do fim |
| 4 | `versao_cabecalho` | uint32 | a versão do formato (1 a 9) |
| 8 | `tamanho_cabecalho` | uint32 | os bytes do cabeçalho: 1024 até a v8; desde a v9, onde começam as amostras |
| 12 | `timestamp_unix` | uint64 | o início da captura (s, UTC, pelo relógio da placa) |
| 20 | `frequencia_hz` | uint32 | a taxa total pedida (S/s, todos os canais) |
| 24 | `auto_seq_mask` | uint32 | a máscara dos canais na varredura automática do ADS8688 |
| 28 | `num_canais` | uint32 | quantos canais |
| 32 | `lista_canais` | uint8 × 8 | os canais, em ordem crescente (os que sobram: 0xFF) |
| 40 | `samples_per_buffer` | uint32 | as amostras de cada bloco (o buffer da PRU, de todos os canais) |
| 44 | `bytes_por_amostra` | uint32 | os bytes de cada amostra (2) |
| 48 | `pru_clock_hz` | uint32 | o relógio da PRU (200 MHz) |
| 52 | `sample_period_ticks` | uint32 | o período entre amostras em ciclos da PRU |
| 56 | `primeira_amostra_descartada` | uint32 | 1: a primeira conversão, de antes da varredura, foi descartada |
| 60 | `duracao_pedida_segundos` | float64 | a duração pedida (--duracao; 0 sem ela) |
| 68 | `blocos_gravados` | uint64 | os blocos gravados (0: a captura não chegou ao cabeçalho final) |
| 76 | `total_amostras_gravadas` | uint64 | as amostras gravadas, de todos os canais |
| 84 | `titulo` | char[64] | o título (UTF-8, terminado em nulo) |
| 148 | `descricao` | char[256] | a descrição (UTF-8, terminada em nulo) |
| 404 | `grandeza_por_canal` | uint8 × 8 | a grandeza de cada canal: 0 tensão, 1 corrente, 2 temperatura; 0xFF sem uso |
| 412 | `sonda_id_por_canal` | char[32] × 8 | o id da sonda de cada canal (ASCII; vazio = nenhuma) |
| 668 | `faixa_adc_por_canal` | uint8 × 8 | a faixa de cada canal: 0 = ±10,24 V, 1 = ±5,12 V, 2 = ±2,56 V |
| 676 | `amostras_atrasadas` | uint32 | as amostras que a PRU não tirou no instante previsto |
| 680 | `buffers_sobrescritos` | uint32 | os buffers que o ARM não copiou a tempo: amostras perdidas |
| 684 | `quadros_preambulo_ruim` | uint32 | os quadros do SPI com ruído na linha SDO |
| 688 | `atraso_cs_iteracoes` | uint32 × 3 | as esperas do CS (setup, hold, alto), em iterações de 10 ns |
| 700 | `header_crc32` | uint32 | o CRC-32 (zlib) do cabeçalho inteiro, com este campo zerado |

### A versão 3

| Byte | Campo | Tipo | O que é |
|---:|---|---|---|
| 0 | `magic` | char[4] | "SHAN", sem o nulo do fim |
| 4 | `versao_cabecalho` | uint32 | a versão do formato (1 a 9) |
| 8 | `tamanho_cabecalho` | uint32 | os bytes do cabeçalho: 1024 até a v8; desde a v9, onde começam as amostras |
| 12 | `timestamp_unix` | uint64 | o início da captura (s, UTC, pelo relógio da placa) |
| 20 | `frequencia_hz` | uint32 | a taxa total pedida (S/s, todos os canais) |
| 24 | `auto_seq_mask` | uint32 | a máscara dos canais na varredura automática do ADS8688 |
| 28 | `num_canais` | uint32 | quantos canais |
| 32 | `lista_canais` | uint8 × 8 | os canais, em ordem crescente (os que sobram: 0xFF) |
| 40 | `samples_per_buffer` | uint32 | as amostras de cada bloco (o buffer da PRU, de todos os canais) |
| 44 | `bytes_por_amostra` | uint32 | os bytes de cada amostra (2) |
| 48 | `pru_clock_hz` | uint32 | o relógio da PRU (200 MHz) |
| 52 | `sample_period_ticks` | uint32 | o período entre amostras em ciclos da PRU |
| 56 | `primeira_amostra_descartada` | uint32 | 1: a primeira conversão, de antes da varredura, foi descartada |
| 60 | `duracao_pedida_segundos` | float64 | a duração pedida (--duracao; 0 sem ela) |
| 68 | `blocos_gravados` | uint64 | os blocos gravados (0: a captura não chegou ao cabeçalho final) |
| 76 | `total_amostras_gravadas` | uint64 | as amostras gravadas, de todos os canais |
| 84 | `titulo` | char[64] | o título (UTF-8, terminado em nulo) |
| 148 | `descricao` | char[256] | a descrição (UTF-8, terminada em nulo) |
| 404 | `grandeza_por_canal` | uint8 × 8 | a grandeza de cada canal: 0 tensão, 1 corrente, 2 temperatura; 0xFF sem uso |
| 412 | `sonda_id_por_canal` | char[32] × 8 | o id da sonda de cada canal (ASCII; vazio = nenhuma) |
| 668 | `faixa_adc_por_canal` | uint8 × 8 | a faixa de cada canal: 0 = ±10,24 V, 1 = ±5,12 V, 2 = ±2,56 V |
| 676 | `header_crc32` | uint32 | o CRC-32 (zlib) do cabeçalho inteiro, com este campo zerado |

### A versão 2

| Byte | Campo | Tipo | O que é |
|---:|---|---|---|
| 0 | `magic` | char[4] | "SHAN", sem o nulo do fim |
| 4 | `versao_cabecalho` | uint32 | a versão do formato (1 a 9) |
| 8 | `tamanho_cabecalho` | uint32 | os bytes do cabeçalho: 1024 até a v8; desde a v9, onde começam as amostras |
| 12 | `timestamp_unix` | uint64 | o início da captura (s, UTC, pelo relógio da placa) |
| 20 | `frequencia_hz` | uint32 | a taxa total pedida (S/s, todos os canais) |
| 24 | `auto_seq_mask` | uint32 | a máscara dos canais na varredura automática do ADS8688 |
| 28 | `num_canais` | uint32 | quantos canais |
| 32 | `lista_canais` | uint8 × 8 | os canais, em ordem crescente (os que sobram: 0xFF) |
| 40 | `samples_per_buffer` | uint32 | as amostras de cada bloco (o buffer da PRU, de todos os canais) |
| 44 | `bytes_por_amostra` | uint32 | os bytes de cada amostra (2) |
| 48 | `pru_clock_hz` | uint32 | o relógio da PRU (200 MHz) |
| 52 | `sample_period_ticks` | uint32 | o período entre amostras em ciclos da PRU |
| 56 | `primeira_amostra_descartada` | uint32 | 1: a primeira conversão, de antes da varredura, foi descartada |
| 60 | `duracao_pedida_segundos` | float64 | a duração pedida (--duracao; 0 sem ela) |
| 68 | `blocos_gravados` | uint64 | os blocos gravados (0: a captura não chegou ao cabeçalho final) |
| 76 | `total_amostras_gravadas` | uint64 | as amostras gravadas, de todos os canais |
| 84 | `titulo` | char[64] | o título (UTF-8, terminado em nulo) |
| 148 | `descricao` | char[256] | a descrição (UTF-8, terminada em nulo) |
| 404 | `grandeza_por_canal` | uint8 × 8 | a grandeza de cada canal: 0 tensão, 1 corrente, 2 temperatura; 0xFF sem uso |
| 412 | `sonda_id_por_canal` | char[32] × 8 | o id da sonda de cada canal (ASCII; vazio = nenhuma) |
| 668 | `header_crc32` | uint32 | o CRC-32 (zlib) do cabeçalho inteiro, com este campo zerado |

### A versão 1

| Byte | Campo | Tipo | O que é |
|---:|---|---|---|
| 0 | `magic` | char[4] | "SHAN", sem o nulo do fim |
| 4 | `versao_cabecalho` | uint32 | a versão do formato (1 a 9) |
| 8 | `tamanho_cabecalho` | uint32 | os bytes do cabeçalho: 1024 até a v8; desde a v9, onde começam as amostras |
| 12 | `timestamp_unix` | uint64 | o início da captura (s, UTC, pelo relógio da placa) |
| 20 | `frequencia_hz` | uint32 | a taxa total pedida (S/s, todos os canais) |
| 24 | `auto_seq_mask` | uint32 | a máscara dos canais na varredura automática do ADS8688 |
| 28 | `num_canais` | uint32 | quantos canais |
| 32 | `lista_canais` | uint8 × 8 | os canais, em ordem crescente (os que sobram: 0xFF) |
| 40 | `samples_per_buffer` | uint32 | as amostras de cada bloco (o buffer da PRU, de todos os canais) |
| 44 | `bytes_por_amostra` | uint32 | os bytes de cada amostra (2) |
| 48 | `pru_clock_hz` | uint32 | o relógio da PRU (200 MHz) |
| 52 | `sample_period_ticks` | uint32 | o período entre amostras em ciclos da PRU |
| 56 | `primeira_amostra_descartada` | uint32 | 1: a primeira conversão, de antes da varredura, foi descartada |
| 60 | `duracao_pedida_segundos` | float64 | a duração pedida (--duracao; 0 sem ela) |
| 68 | `blocos_gravados` | uint64 | os blocos gravados (0: a captura não chegou ao cabeçalho final) |
| 76 | `total_amostras_gravadas` | uint64 | as amostras gravadas, de todos os canais |
| 84 | `titulo` | char[64] | o título (UTF-8, terminado em nulo) |
| 148 | `descricao` | char[256] | a descrição (UTF-8, terminada em nulo) |
| 404 | `header_crc32` | uint32 | o CRC-32 (zlib) do cabeçalho inteiro, com este campo zerado |
