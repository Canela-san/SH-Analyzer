# Gerado por empacotamento/formato.py, da tabela do motor: não edite à mão.
meta:
  id: shan
  title: SH-Analyzer capture (SHAN)
  file-extension: bin
  endian: le
  encoding: UTF-8
doc: |
  A captura da placa do SH-Analyzer: o cabeçalho e as amostras de 16 bits, com os canais intercalados. As regras que o
  Kaitai não diz (o CRC, a taxa e a conversão para volts) estão em docs/shan-format.md.
doc-ref: https://github.com/Canela-san/SH-Analyzer/blob/main/docs/shan-format.md
seq:
  - id: cabecalho
    size: tamanho_cabecalho
    type:
      switch-on: versao_do_leiaute
      cases:
        1: cabecalho_v1
        2: cabecalho_v2
        3: cabecalho_v3
        4: cabecalho_v4
        5: cabecalho_v5
        6: cabecalho_v6
        7: cabecalho_v7
        8: cabecalho_v8
  - id: amostras
    type: u2
    repeat: eos
instances:
  versao:
    pos: 4
    type: u4
  tamanho_cabecalho:
    pos: 8
    type: u4
  versao_do_leiaute:
    value: 'versao > 8 ? 8 : versao'
    doc: "A versão 9 mantém os campos da 8 e acrescenta a extensão."
  extensao:
    pos: 1024
    type: extensao_v9
    if: versao >= 9
types:
  cabecalho_v1:
    seq:
      - id: magic
        contents: SHAN
        doc: "\"SHAN\", sem o nulo do fim"
      - id: versao_cabecalho
        type: u4
        doc: "a versão do formato (1 a 9)"
      - id: tamanho_cabecalho
        type: u4
        doc: "os bytes do cabeçalho: 1024 até a v8; desde a v9, onde começam as amostras"
      - id: timestamp_unix
        type: u8
        doc: "o início da captura (s, UTC, pelo relógio da placa)"
      - id: frequencia_hz
        type: u4
        doc: "a taxa total pedida (S/s, todos os canais)"
      - id: auto_seq_mask
        type: u4
        doc: "a máscara dos canais na varredura automática do ADS8688"
      - id: num_canais
        type: u4
        doc: "quantos canais"
      - id: lista_canais
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "os canais, em ordem crescente (os que sobram: 0xFF)"
      - id: samples_per_buffer
        type: u4
        doc: "as amostras de cada bloco (o buffer da PRU, de todos os canais)"
      - id: bytes_por_amostra
        type: u4
        doc: "os bytes de cada amostra (2)"
      - id: pru_clock_hz
        type: u4
        doc: "o relógio da PRU (200 MHz)"
      - id: sample_period_ticks
        type: u4
        doc: "o período entre amostras em ciclos da PRU"
      - id: primeira_amostra_descartada
        type: u4
        doc: "1: a primeira conversão, de antes da varredura, foi descartada"
      - id: duracao_pedida_segundos
        type: f8
        doc: "a duração pedida (--duracao; 0 sem ela)"
      - id: blocos_gravados
        type: u8
        doc: "os blocos gravados (0: a captura não chegou ao cabeçalho final)"
      - id: total_amostras_gravadas
        type: u8
        doc: "as amostras gravadas, de todos os canais"
      - id: titulo
        type: strz
        size: 64
        doc: "o título (UTF-8, terminado em nulo)"
      - id: descricao
        type: strz
        size: 256
        doc: "a descrição (UTF-8, terminada em nulo)"
      - id: header_crc32
        type: u4
        doc: "o CRC-32 (zlib) do cabeçalho inteiro, com este campo zerado"
  cabecalho_v2:
    seq:
      - id: magic
        contents: SHAN
        doc: "\"SHAN\", sem o nulo do fim"
      - id: versao_cabecalho
        type: u4
        doc: "a versão do formato (1 a 9)"
      - id: tamanho_cabecalho
        type: u4
        doc: "os bytes do cabeçalho: 1024 até a v8; desde a v9, onde começam as amostras"
      - id: timestamp_unix
        type: u8
        doc: "o início da captura (s, UTC, pelo relógio da placa)"
      - id: frequencia_hz
        type: u4
        doc: "a taxa total pedida (S/s, todos os canais)"
      - id: auto_seq_mask
        type: u4
        doc: "a máscara dos canais na varredura automática do ADS8688"
      - id: num_canais
        type: u4
        doc: "quantos canais"
      - id: lista_canais
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "os canais, em ordem crescente (os que sobram: 0xFF)"
      - id: samples_per_buffer
        type: u4
        doc: "as amostras de cada bloco (o buffer da PRU, de todos os canais)"
      - id: bytes_por_amostra
        type: u4
        doc: "os bytes de cada amostra (2)"
      - id: pru_clock_hz
        type: u4
        doc: "o relógio da PRU (200 MHz)"
      - id: sample_period_ticks
        type: u4
        doc: "o período entre amostras em ciclos da PRU"
      - id: primeira_amostra_descartada
        type: u4
        doc: "1: a primeira conversão, de antes da varredura, foi descartada"
      - id: duracao_pedida_segundos
        type: f8
        doc: "a duração pedida (--duracao; 0 sem ela)"
      - id: blocos_gravados
        type: u8
        doc: "os blocos gravados (0: a captura não chegou ao cabeçalho final)"
      - id: total_amostras_gravadas
        type: u8
        doc: "as amostras gravadas, de todos os canais"
      - id: titulo
        type: strz
        size: 64
        doc: "o título (UTF-8, terminado em nulo)"
      - id: descricao
        type: strz
        size: 256
        doc: "a descrição (UTF-8, terminada em nulo)"
      - id: grandeza_por_canal
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "a grandeza de cada canal: 0 tensão, 1 corrente, 2 temperatura; 0xFF sem uso"
      - id: sonda_id_por_canal
        type: strz
        size: 32
        repeat: expr
        repeat-expr: 8
        doc: "o id da sonda de cada canal (ASCII; vazio = nenhuma)"
      - id: header_crc32
        type: u4
        doc: "o CRC-32 (zlib) do cabeçalho inteiro, com este campo zerado"
  cabecalho_v3:
    seq:
      - id: magic
        contents: SHAN
        doc: "\"SHAN\", sem o nulo do fim"
      - id: versao_cabecalho
        type: u4
        doc: "a versão do formato (1 a 9)"
      - id: tamanho_cabecalho
        type: u4
        doc: "os bytes do cabeçalho: 1024 até a v8; desde a v9, onde começam as amostras"
      - id: timestamp_unix
        type: u8
        doc: "o início da captura (s, UTC, pelo relógio da placa)"
      - id: frequencia_hz
        type: u4
        doc: "a taxa total pedida (S/s, todos os canais)"
      - id: auto_seq_mask
        type: u4
        doc: "a máscara dos canais na varredura automática do ADS8688"
      - id: num_canais
        type: u4
        doc: "quantos canais"
      - id: lista_canais
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "os canais, em ordem crescente (os que sobram: 0xFF)"
      - id: samples_per_buffer
        type: u4
        doc: "as amostras de cada bloco (o buffer da PRU, de todos os canais)"
      - id: bytes_por_amostra
        type: u4
        doc: "os bytes de cada amostra (2)"
      - id: pru_clock_hz
        type: u4
        doc: "o relógio da PRU (200 MHz)"
      - id: sample_period_ticks
        type: u4
        doc: "o período entre amostras em ciclos da PRU"
      - id: primeira_amostra_descartada
        type: u4
        doc: "1: a primeira conversão, de antes da varredura, foi descartada"
      - id: duracao_pedida_segundos
        type: f8
        doc: "a duração pedida (--duracao; 0 sem ela)"
      - id: blocos_gravados
        type: u8
        doc: "os blocos gravados (0: a captura não chegou ao cabeçalho final)"
      - id: total_amostras_gravadas
        type: u8
        doc: "as amostras gravadas, de todos os canais"
      - id: titulo
        type: strz
        size: 64
        doc: "o título (UTF-8, terminado em nulo)"
      - id: descricao
        type: strz
        size: 256
        doc: "a descrição (UTF-8, terminada em nulo)"
      - id: grandeza_por_canal
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "a grandeza de cada canal: 0 tensão, 1 corrente, 2 temperatura; 0xFF sem uso"
      - id: sonda_id_por_canal
        type: strz
        size: 32
        repeat: expr
        repeat-expr: 8
        doc: "o id da sonda de cada canal (ASCII; vazio = nenhuma)"
      - id: faixa_adc_por_canal
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "a faixa de cada canal: 0 = ±10,24 V, 1 = ±5,12 V, 2 = ±2,56 V"
      - id: header_crc32
        type: u4
        doc: "o CRC-32 (zlib) do cabeçalho inteiro, com este campo zerado"
  cabecalho_v4:
    seq:
      - id: magic
        contents: SHAN
        doc: "\"SHAN\", sem o nulo do fim"
      - id: versao_cabecalho
        type: u4
        doc: "a versão do formato (1 a 9)"
      - id: tamanho_cabecalho
        type: u4
        doc: "os bytes do cabeçalho: 1024 até a v8; desde a v9, onde começam as amostras"
      - id: timestamp_unix
        type: u8
        doc: "o início da captura (s, UTC, pelo relógio da placa)"
      - id: frequencia_hz
        type: u4
        doc: "a taxa total pedida (S/s, todos os canais)"
      - id: auto_seq_mask
        type: u4
        doc: "a máscara dos canais na varredura automática do ADS8688"
      - id: num_canais
        type: u4
        doc: "quantos canais"
      - id: lista_canais
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "os canais, em ordem crescente (os que sobram: 0xFF)"
      - id: samples_per_buffer
        type: u4
        doc: "as amostras de cada bloco (o buffer da PRU, de todos os canais)"
      - id: bytes_por_amostra
        type: u4
        doc: "os bytes de cada amostra (2)"
      - id: pru_clock_hz
        type: u4
        doc: "o relógio da PRU (200 MHz)"
      - id: sample_period_ticks
        type: u4
        doc: "o período entre amostras em ciclos da PRU"
      - id: primeira_amostra_descartada
        type: u4
        doc: "1: a primeira conversão, de antes da varredura, foi descartada"
      - id: duracao_pedida_segundos
        type: f8
        doc: "a duração pedida (--duracao; 0 sem ela)"
      - id: blocos_gravados
        type: u8
        doc: "os blocos gravados (0: a captura não chegou ao cabeçalho final)"
      - id: total_amostras_gravadas
        type: u8
        doc: "as amostras gravadas, de todos os canais"
      - id: titulo
        type: strz
        size: 64
        doc: "o título (UTF-8, terminado em nulo)"
      - id: descricao
        type: strz
        size: 256
        doc: "a descrição (UTF-8, terminada em nulo)"
      - id: grandeza_por_canal
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "a grandeza de cada canal: 0 tensão, 1 corrente, 2 temperatura; 0xFF sem uso"
      - id: sonda_id_por_canal
        type: strz
        size: 32
        repeat: expr
        repeat-expr: 8
        doc: "o id da sonda de cada canal (ASCII; vazio = nenhuma)"
      - id: faixa_adc_por_canal
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "a faixa de cada canal: 0 = ±10,24 V, 1 = ±5,12 V, 2 = ±2,56 V"
      - id: amostras_atrasadas
        type: u4
        doc: "as amostras que a PRU não tirou no instante previsto"
      - id: buffers_sobrescritos
        type: u4
        doc: "os buffers que o ARM não copiou a tempo: amostras perdidas"
      - id: quadros_preambulo_ruim
        type: u4
        doc: "os quadros do SPI com ruído na linha SDO"
      - id: atraso_cs_iteracoes
        type: u4
        repeat: expr
        repeat-expr: 3
        doc: "as esperas do CS (setup, hold, alto), em iterações de 10 ns"
      - id: header_crc32
        type: u4
        doc: "o CRC-32 (zlib) do cabeçalho inteiro, com este campo zerado"
  cabecalho_v5:
    seq:
      - id: magic
        contents: SHAN
        doc: "\"SHAN\", sem o nulo do fim"
      - id: versao_cabecalho
        type: u4
        doc: "a versão do formato (1 a 9)"
      - id: tamanho_cabecalho
        type: u4
        doc: "os bytes do cabeçalho: 1024 até a v8; desde a v9, onde começam as amostras"
      - id: timestamp_unix
        type: u8
        doc: "o início da captura (s, UTC, pelo relógio da placa)"
      - id: frequencia_hz
        type: u4
        doc: "a taxa total pedida (S/s, todos os canais)"
      - id: auto_seq_mask
        type: u4
        doc: "a máscara dos canais na varredura automática do ADS8688"
      - id: num_canais
        type: u4
        doc: "quantos canais"
      - id: lista_canais
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "os canais, em ordem crescente (os que sobram: 0xFF)"
      - id: samples_per_buffer
        type: u4
        doc: "as amostras de cada bloco (o buffer da PRU, de todos os canais)"
      - id: bytes_por_amostra
        type: u4
        doc: "os bytes de cada amostra (2)"
      - id: pru_clock_hz
        type: u4
        doc: "o relógio da PRU (200 MHz)"
      - id: sample_period_ticks
        type: u4
        doc: "o período entre amostras em ciclos da PRU"
      - id: primeira_amostra_descartada
        type: u4
        doc: "1: a primeira conversão, de antes da varredura, foi descartada"
      - id: duracao_pedida_segundos
        type: f8
        doc: "a duração pedida (--duracao; 0 sem ela)"
      - id: blocos_gravados
        type: u8
        doc: "os blocos gravados (0: a captura não chegou ao cabeçalho final)"
      - id: total_amostras_gravadas
        type: u8
        doc: "as amostras gravadas, de todos os canais"
      - id: titulo
        type: strz
        size: 64
        doc: "o título (UTF-8, terminado em nulo)"
      - id: descricao
        type: strz
        size: 256
        doc: "a descrição (UTF-8, terminada em nulo)"
      - id: grandeza_por_canal
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "a grandeza de cada canal: 0 tensão, 1 corrente, 2 temperatura; 0xFF sem uso"
      - id: sonda_id_por_canal
        type: strz
        size: 32
        repeat: expr
        repeat-expr: 8
        doc: "o id da sonda de cada canal (ASCII; vazio = nenhuma)"
      - id: faixa_adc_por_canal
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "a faixa de cada canal: 0 = ±10,24 V, 1 = ±5,12 V, 2 = ±2,56 V"
      - id: amostras_atrasadas
        type: u4
        doc: "as amostras que a PRU não tirou no instante previsto"
      - id: buffers_sobrescritos
        type: u4
        doc: "os buffers que o ARM não copiou a tempo: amostras perdidas"
      - id: quadros_preambulo_ruim
        type: u4
        doc: "os quadros do SPI com ruído na linha SDO"
      - id: atraso_cs_iteracoes
        type: u4
        repeat: expr
        repeat-expr: 3
        doc: "as esperas do CS (setup, hold, alto), em iterações de 10 ns"
      - id: versao_firmware
        type: strz
        size: 32
        doc: "o git describe do ler_adc que gravou"
      - id: taxa_medida_hz
        type: f8
        doc: "a taxa total medida pelo relógio do ARM (0: não medida)"
      - id: buffers_ping_pong
        type: u4
        doc: "quantos buffers a PRU alterna na memória (2)"
      - id: header_crc32
        type: u4
        doc: "o CRC-32 (zlib) do cabeçalho inteiro, com este campo zerado"
  cabecalho_v6:
    seq:
      - id: magic
        contents: SHAN
        doc: "\"SHAN\", sem o nulo do fim"
      - id: versao_cabecalho
        type: u4
        doc: "a versão do formato (1 a 9)"
      - id: tamanho_cabecalho
        type: u4
        doc: "os bytes do cabeçalho: 1024 até a v8; desde a v9, onde começam as amostras"
      - id: timestamp_unix
        type: u8
        doc: "o início da captura (s, UTC, pelo relógio da placa)"
      - id: frequencia_hz
        type: u4
        doc: "a taxa total pedida (S/s, todos os canais)"
      - id: auto_seq_mask
        type: u4
        doc: "a máscara dos canais na varredura automática do ADS8688"
      - id: num_canais
        type: u4
        doc: "quantos canais"
      - id: lista_canais
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "os canais, em ordem crescente (os que sobram: 0xFF)"
      - id: samples_per_buffer
        type: u4
        doc: "as amostras de cada bloco (o buffer da PRU, de todos os canais)"
      - id: bytes_por_amostra
        type: u4
        doc: "os bytes de cada amostra (2)"
      - id: pru_clock_hz
        type: u4
        doc: "o relógio da PRU (200 MHz)"
      - id: sample_period_ticks
        type: u4
        doc: "o período entre amostras em ciclos da PRU"
      - id: primeira_amostra_descartada
        type: u4
        doc: "1: a primeira conversão, de antes da varredura, foi descartada"
      - id: duracao_pedida_segundos
        type: f8
        doc: "a duração pedida (--duracao; 0 sem ela)"
      - id: blocos_gravados
        type: u8
        doc: "os blocos gravados (0: a captura não chegou ao cabeçalho final)"
      - id: total_amostras_gravadas
        type: u8
        doc: "as amostras gravadas, de todos os canais"
      - id: titulo
        type: strz
        size: 64
        doc: "o título (UTF-8, terminado em nulo)"
      - id: descricao
        type: strz
        size: 256
        doc: "a descrição (UTF-8, terminada em nulo)"
      - id: grandeza_por_canal
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "a grandeza de cada canal: 0 tensão, 1 corrente, 2 temperatura; 0xFF sem uso"
      - id: sonda_id_por_canal
        type: strz
        size: 32
        repeat: expr
        repeat-expr: 8
        doc: "o id da sonda de cada canal (ASCII; vazio = nenhuma)"
      - id: faixa_adc_por_canal
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "a faixa de cada canal: 0 = ±10,24 V, 1 = ±5,12 V, 2 = ±2,56 V"
      - id: amostras_atrasadas
        type: u4
        doc: "as amostras que a PRU não tirou no instante previsto"
      - id: buffers_sobrescritos
        type: u4
        doc: "os buffers que o ARM não copiou a tempo: amostras perdidas"
      - id: quadros_preambulo_ruim
        type: u4
        doc: "os quadros do SPI com ruído na linha SDO"
      - id: atraso_cs_iteracoes
        type: u4
        repeat: expr
        repeat-expr: 3
        doc: "as esperas do CS (setup, hold, alto), em iterações de 10 ns"
      - id: versao_firmware
        type: strz
        size: 32
        doc: "o git describe do ler_adc que gravou"
      - id: taxa_medida_hz
        type: f8
        doc: "a taxa total medida pelo relógio do ARM (0: não medida)"
      - id: buffers_ping_pong
        type: u4
        doc: "quantos buffers a PRU alterna na memória (2)"
      - id: folga_minima_ciclos
        type: u4
        doc: "a menor folga da captura, em ciclos de 5 ns"
      - id: atraso_maximo_ciclos
        type: u4
        doc: "o maior atraso das amostras atrasadas, em ciclos"
      - id: ciclos_rebase
        type: u4
        doc: "os ciclos entre as duas leituras do contador no rebase"
      - id: versao_protocolo_pru
        type: u4
        doc: "a versão do protocolo que a PRU escreveu"
      - id: header_crc32
        type: u4
        doc: "o CRC-32 (zlib) do cabeçalho inteiro, com este campo zerado"
  cabecalho_v7:
    seq:
      - id: magic
        contents: SHAN
        doc: "\"SHAN\", sem o nulo do fim"
      - id: versao_cabecalho
        type: u4
        doc: "a versão do formato (1 a 9)"
      - id: tamanho_cabecalho
        type: u4
        doc: "os bytes do cabeçalho: 1024 até a v8; desde a v9, onde começam as amostras"
      - id: timestamp_unix
        type: u8
        doc: "o início da captura (s, UTC, pelo relógio da placa)"
      - id: frequencia_hz
        type: u4
        doc: "a taxa total pedida (S/s, todos os canais)"
      - id: auto_seq_mask
        type: u4
        doc: "a máscara dos canais na varredura automática do ADS8688"
      - id: num_canais
        type: u4
        doc: "quantos canais"
      - id: lista_canais
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "os canais, em ordem crescente (os que sobram: 0xFF)"
      - id: samples_per_buffer
        type: u4
        doc: "as amostras de cada bloco (o buffer da PRU, de todos os canais)"
      - id: bytes_por_amostra
        type: u4
        doc: "os bytes de cada amostra (2)"
      - id: pru_clock_hz
        type: u4
        doc: "o relógio da PRU (200 MHz)"
      - id: sample_period_ticks
        type: u4
        doc: "o período entre amostras em ciclos da PRU"
      - id: primeira_amostra_descartada
        type: u4
        doc: "1: a primeira conversão, de antes da varredura, foi descartada"
      - id: duracao_pedida_segundos
        type: f8
        doc: "a duração pedida (--duracao; 0 sem ela)"
      - id: blocos_gravados
        type: u8
        doc: "os blocos gravados (0: a captura não chegou ao cabeçalho final)"
      - id: total_amostras_gravadas
        type: u8
        doc: "as amostras gravadas, de todos os canais"
      - id: titulo
        type: strz
        size: 64
        doc: "o título (UTF-8, terminado em nulo)"
      - id: descricao
        type: strz
        size: 256
        doc: "a descrição (UTF-8, terminada em nulo)"
      - id: grandeza_por_canal
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "a grandeza de cada canal: 0 tensão, 1 corrente, 2 temperatura; 0xFF sem uso"
      - id: sonda_id_por_canal
        type: strz
        size: 32
        repeat: expr
        repeat-expr: 8
        doc: "o id da sonda de cada canal (ASCII; vazio = nenhuma)"
      - id: faixa_adc_por_canal
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "a faixa de cada canal: 0 = ±10,24 V, 1 = ±5,12 V, 2 = ±2,56 V"
      - id: amostras_atrasadas
        type: u4
        doc: "as amostras que a PRU não tirou no instante previsto"
      - id: buffers_sobrescritos
        type: u4
        doc: "os buffers que o ARM não copiou a tempo: amostras perdidas"
      - id: quadros_preambulo_ruim
        type: u4
        doc: "os quadros do SPI com ruído na linha SDO"
      - id: atraso_cs_iteracoes
        type: u4
        repeat: expr
        repeat-expr: 3
        doc: "as esperas do CS (setup, hold, alto), em iterações de 10 ns"
      - id: versao_firmware
        type: strz
        size: 32
        doc: "o git describe do ler_adc que gravou"
      - id: taxa_medida_hz
        type: f8
        doc: "a taxa total medida pelo relógio do ARM (0: não medida)"
      - id: buffers_ping_pong
        type: u4
        doc: "quantos buffers a PRU alterna na memória (2)"
      - id: folga_minima_ciclos
        type: u4
        doc: "a menor folga da captura, em ciclos de 5 ns"
      - id: atraso_maximo_ciclos
        type: u4
        doc: "o maior atraso das amostras atrasadas, em ciclos"
      - id: ciclos_rebase
        type: u4
        doc: "os ciclos entre as duas leituras do contador no rebase"
      - id: versao_protocolo_pru
        type: u4
        doc: "a versão do protocolo que a PRU escreveu"
      - id: modo_spi
        type: u4
        doc: "o SPI: 0 lento; 1, 2, 3 rápido, gravando a fase A, B ou C"
      - id: divergencias_fase_a
        type: u4
        doc: "os quadros em que a leitura a 60 ns discordou da de 75 ns"
      - id: divergencias_fase_c
        type: u4
        doc: "idem, a de 90 ns"
      - id: header_crc32
        type: u4
        doc: "o CRC-32 (zlib) do cabeçalho inteiro, com este campo zerado"
  cabecalho_v8:
    seq:
      - id: magic
        contents: SHAN
        doc: "\"SHAN\", sem o nulo do fim"
      - id: versao_cabecalho
        type: u4
        doc: "a versão do formato (1 a 9)"
      - id: tamanho_cabecalho
        type: u4
        doc: "os bytes do cabeçalho: 1024 até a v8; desde a v9, onde começam as amostras"
      - id: timestamp_unix
        type: u8
        doc: "o início da captura (s, UTC, pelo relógio da placa)"
      - id: frequencia_hz
        type: u4
        doc: "a taxa total pedida (S/s, todos os canais)"
      - id: auto_seq_mask
        type: u4
        doc: "a máscara dos canais na varredura automática do ADS8688"
      - id: num_canais
        type: u4
        doc: "quantos canais"
      - id: lista_canais
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "os canais, em ordem crescente (os que sobram: 0xFF)"
      - id: samples_per_buffer
        type: u4
        doc: "as amostras de cada bloco (o buffer da PRU, de todos os canais)"
      - id: bytes_por_amostra
        type: u4
        doc: "os bytes de cada amostra (2)"
      - id: pru_clock_hz
        type: u4
        doc: "o relógio da PRU (200 MHz)"
      - id: sample_period_ticks
        type: u4
        doc: "o período entre amostras em ciclos da PRU"
      - id: primeira_amostra_descartada
        type: u4
        doc: "1: a primeira conversão, de antes da varredura, foi descartada"
      - id: duracao_pedida_segundos
        type: f8
        doc: "a duração pedida (--duracao; 0 sem ela)"
      - id: blocos_gravados
        type: u8
        doc: "os blocos gravados (0: a captura não chegou ao cabeçalho final)"
      - id: total_amostras_gravadas
        type: u8
        doc: "as amostras gravadas, de todos os canais"
      - id: descricao
        type: strz
        size: 272
        doc: "a descrição (UTF-8, terminada em nulo)"
      - id: kernel
        type: strz
        size: 32
        doc: "o uname -r da placa"
      - id: timestamp_ns
        type: u4
        doc: "a fração de segundo do início"
      - id: relogio_sincronizado
        type: u4
        doc: "1: o relógio estava sincronizado (NTP)"
      - id: uptime_s
        type: u4
        doc: "há quanto tempo a placa estava ligada"
      - id: carga_1min_milesimos
        type: u4
        doc: "a carga do ARM no último minuto, × 1000"
      - id: grandeza_por_canal
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "a grandeza de cada canal: 0 tensão, 1 corrente, 2 temperatura; 0xFF sem uso"
      - id: sonda_id_por_canal
        type: strz
        size: 32
        repeat: expr
        repeat-expr: 8
        doc: "o id da sonda de cada canal (ASCII; vazio = nenhuma)"
      - id: faixa_adc_por_canal
        type: u1
        repeat: expr
        repeat-expr: 8
        doc: "a faixa de cada canal: 0 = ±10,24 V, 1 = ±5,12 V, 2 = ±2,56 V"
      - id: amostras_atrasadas
        type: u4
        doc: "as amostras que a PRU não tirou no instante previsto"
      - id: buffers_sobrescritos
        type: u4
        doc: "os buffers que o ARM não copiou a tempo: amostras perdidas"
      - id: quadros_preambulo_ruim
        type: u4
        doc: "os quadros do SPI com ruído na linha SDO"
      - id: atraso_cs_iteracoes
        type: u4
        repeat: expr
        repeat-expr: 3
        doc: "as esperas do CS (setup, hold, alto), em iterações de 10 ns"
      - id: versao_firmware
        type: strz
        size: 32
        doc: "o git describe do ler_adc que gravou"
      - id: taxa_medida_hz
        type: f8
        doc: "a taxa total medida pelo relógio do ARM (0: não medida)"
      - id: buffers_ping_pong
        type: u4
        doc: "quantos buffers a PRU alterna na memória (2)"
      - id: folga_minima_ciclos
        type: u4
        doc: "a menor folga da captura, em ciclos de 5 ns"
      - id: atraso_maximo_ciclos
        type: u4
        doc: "o maior atraso das amostras atrasadas, em ciclos"
      - id: ciclos_rebase
        type: u4
        doc: "os ciclos entre as duas leituras do contador no rebase"
      - id: versao_protocolo_pru
        type: u4
        doc: "a versão do protocolo que a PRU escreveu"
      - id: modo_spi
        type: u4
        doc: "o SPI: 0 lento; 1, 2, 3 rápido, gravando a fase A, B ou C"
      - id: divergencias_fase_a
        type: u4
        doc: "os quadros em que a leitura a 60 ns discordou da de 75 ns"
      - id: divergencias_fase_c
        type: u4
        doc: "idem, a de 90 ns"
      - id: titulo
        type: strz
        size: 128
        doc: "o título (UTF-8, terminado em nulo)"
      - id: sistema_operacional
        type: strz
        size: 64
        doc: "o /etc/dogtag da placa (ou o PRETTY_NAME)"
      - id: placa
        type: strz
        size: 32
        doc: "a EEPROM da placa: modelo, revisão e número de série"
      - id: disco_saida_total_kib
        type: u4
        doc: "o disco da captura (KiB)"
      - id: disco_saida_livre_kib
        type: u4
        doc: "livre no início (KiB)"
      - id: disco_saida_livre_fim_kib
        type: u4
        doc: "livre no fim (KiB)"
      - id: disco_programa_total_kib
        type: u4
        doc: "o disco do ler_adc (KiB)"
      - id: disco_programa_livre_kib
        type: u4
        doc: "livre (KiB)"
      - id: memoria_disponivel_kib
        type: u4
        doc: "o MemAvailable da placa (KiB)"
      - id: header_crc32
        type: u4
        doc: "o CRC-32 (zlib) do cabeçalho inteiro, com este campo zerado"
  extensao_v9:
    seq:
      - id: crc32_amostras
        type: u4
        doc: "[final] o CRC-32 (zlib) das amostras, na ordem do arquivo"
      - id: timestamp_fim_unix
        type: u8
        doc: "[final] o último bloco visto pronto (s, UTC)"
      - id: timestamp_fim_ns
        type: u4
        doc: "[final] a fração de segundo do fim"
      - id: pior_bloco_ms
        type: u4
        doc: "[final] o bloco que mais demorou no ARM: cópia, CRC e gravação"
      - id: duracao_monotonica_s
        type: f8
        doc: "[final] de soltar a PRU ao último bloco, pelo relógio monotônico"
      - id: id_captura
        size: 16
        doc: "16 bytes aleatórios: a captura, mesmo com o arquivo renomeado"
      - id: hostname
        type: strz
        size: 32
        doc: "o uname -n: em qual placa"
      - id: linha_de_comando
        type: strz
        size: 512
        doc: "os argumentos do ler_adc, como digitados"
      - id: ganho_por_canal
        type: f8
        repeat: expr
        repeat-expr: 8
        doc: "o --ganho de cada canal (unidades por volt no pino; 0 = não declarado)"
      - id: codigo_minimo
        type: u2
        repeat: expr
        repeat-expr: 8
        doc: "[final] o menor código de cada canal"
      - id: codigo_maximo
        type: u2
        repeat: expr
        repeat-expr: 8
        doc: "[final] o maior código de cada canal"
      - id: amostras_saturadas
        type: u8
        repeat: expr
        repeat-expr: 8
        doc: "[final] as amostras de cada canal nos códigos 0 ou 65535"
      - id: media_codigos
        type: f8
        repeat: expr
        repeat-expr: 8
        doc: "[final] a média dos códigos de cada canal"
      - id: desvio_codigos
        type: f8
        repeat: expr
        repeat-expr: 8
        doc: "[final] o desvio padrão (RMS sem o DC) de cada canal, em LSB"
      - id: fim_pelo_computador
        type: u4
        doc: "1: a saída contínua caiu, e o computador fechou a captura com o que chegou"
