/*
 * O cabeçalho do .bin (lido por scripts/supraharmonicos/cabecalho.py) e o CRC-32 dele e das amostras.
 */
#ifndef LER_ADC_CABECALHO_H
#define LER_ADC_CABECALHO_H

#include <stddef.h>
#include <stdint.h>
#include <sys/types.h>

#include "../memoria_pru.h"

// --- Cabeçalho do .bin --------------------------------------------------------------------------------------------
#define CABECALHO_MAGIC "SHAN"
#define CABECALHO_VERSAO 9u             // versão do FORMATO do cabeçalho (o histórico está em cabecalho.py)
#define CABECALHO_TAMANHO_TOTAL 4096u   // [v9] eram 1024: os campos da v8 onde estavam, e a extensão do byte 1024 em diante
#define CABECALHO_TAMANHO_V8 1024u
#define CABECALHO_ID_TAMANHO 16u        // [v9]
#define CABECALHO_HOSTNAME_TAMANHO 32u  // [v9]
#define CABECALHO_COMANDO_TAMANHO 512u  // [v9]
#define CABECALHO_TITULO_TAMANHO 128u   // [v8] eram 64
#define CABECALHO_DESCRICAO_TAMANHO 272u   // [v8] eram 256
#define CABECALHO_SONDA_ID_TAMANHO 32u
#define CABECALHO_VERSAO_FIRMWARE_TAMANHO 32u
#define CABECALHO_KERNEL_TAMANHO 32u    // [v8]
#define CABECALHO_SISTEMA_TAMANHO 64u   // [v8]
#define CABECALHO_PLACA_TAMANHO 32u     // [v8]
#define VALOR_DESCONHECIDO 0xFFFFFFFFu  // [v8] um campo numérico do sistema que não deu para ler
#ifndef VERSAO_FIRMWARE
#define VERSAO_FIRMWARE "desconhecida"  // o Makefile passa o 'git describe' (ou o arquivo VERSAO)
#endif

// Grandeza de cada canal (os mesmos códigos de supraharmonicos/constantes.py).
#define GRANDEZA_TENSAO       0u
#define GRANDEZA_CORRENTE     1u
#define GRANDEZA_TEMPERATURA  2u
#define GRANDEZA_NAO_USADA    0xFFu
#define GRANDEZA_PADRAO GRANDEZA_TENSAO

// Faixa de entrada do ADS8688 por canal (RANGE_SELn). O código é o índice de FAIXA_ADC_ESPAN_V, a faixa TOTAL em volts
// com VREF = 4,096 V (o --faixa do adc_tool.py).
#define FAIXA_ADC_NAO_USADA 0xFFu
#define FAIXA_ADC_PADRAO ADS8688_FAIXA_2_5_VREF
#define FAIXA_ADC_NUM_CODIGOS 3
extern const double FAIXA_ADC_ESPAN_V[];

// =====================================================================================================================
// Cabeçalho do .bin
// =====================================================================================================================
// 4096 bytes desde a v9 (1024 até a v8), little-endian, sem padding entre campos (packed): o layout é o do arquivo,
// não o do compilador. Os
// campos finais (blocos, contadores, taxa medida, grade, disco no fim) só valem depois da reescrita no fim da captura;
// o CRC-32 (zlib) cobre o cabeçalho inteiro com o próprio campo zerado.
//
// [v8, 03/11/2026] O título foi de 64 para 128 bytes e a descrição de 256 para 272, e entraram o sistema, a placa e o
// disco. Para os campos do byte 404 ao 771 (grandeza, sonda, faixa, contadores...), que os scripts leem por offset,
// ficarem onde estavam, a descrição e parte do sistema ocupam o lugar do título e da descrição antigos (bytes 84 a
// 403), e o título e o resto, o do padding (772 a 1019). Não sobra padding: o CRC é o último campo, no byte 1020.
struct cabecalho_arquivo_campos {
    char     magic[4];                                 // "SHAN"
    uint32_t versao_cabecalho;                         // CABECALHO_VERSAO
    uint32_t tamanho_cabecalho;                        // 1024
    uint64_t timestamp_unix;                           // o ARM soltou a PRU (s, UTC; a placa não tem RTC: confira a hora)
    uint32_t frequencia_hz;                            // taxa TOTAL pedida
    uint32_t auto_seq_mask;                            // bit N = canal N na varredura
    uint32_t num_canais;
    uint8_t  lista_canais[ADS8688_MAX_CANAIS];         // em ordem crescente (a da varredura); 0xFF nos não usados
    uint32_t samples_per_buffer;                       // amostras brutas (todos os canais) por bloco
    uint32_t bytes_por_amostra;                        // 2
    uint32_t pru_clock_hz;
    uint32_t sample_period_ticks;                      // a taxa real é pru_clock_hz / sample_period_ticks
    uint32_t primeira_amostra_descartada;              // sempre 0: no AUTO_RST a 1ª amostra já é do canal certo
    double   duracao_pedida_segundos;                  // --duracao, ou 0
    uint64_t blocos_gravados;                          // [final]
    uint64_t total_amostras_gravadas;                  // [final]
    char     descricao[CABECALHO_DESCRICAO_TAMANHO];   // UTF-8, terminada em '\0' (até a v7: 256 bytes, depois do título)
    char     kernel[CABECALHO_KERNEL_TAMANHO];         // [v8] uname -r
    uint32_t timestamp_ns;                             // [v8] a fração de segundo do timestamp_unix
    uint32_t relogio_sincronizado;                     // [v8] 1 = NTP sincronizado; 0 = não (a data pode estar errada)
    uint32_t uptime_s;                                 // [v8] há quanto tempo a placa está ligada
    uint32_t carga_1min_milesimos;                     // [v8] a carga média do ARM no último minuto, x 1000
    uint8_t  grandeza_por_canal[ADS8688_MAX_CANAIS];   // [v2] por posição de lista_canais
    char     sonda_id_por_canal[ADS8688_MAX_CANAIS][CABECALHO_SONDA_ID_TAMANHO];   // [v2]
    uint8_t  faixa_adc_por_canal[ADS8688_MAX_CANAIS];  // [v3] código de faixa que o ADC recebeu
    uint32_t amostras_atrasadas;                       // [v4, final] contadores da PRU (memoria_pru.h)
    uint32_t buffers_sobrescritos;
    uint32_t quadros_preambulo_ruim;
    uint32_t atraso_cs_iteracoes[3];                   // [v4] esperas de CS (setup, hold, alto)
    char     versao_firmware[CABECALHO_VERSAO_FIRMWARE_TAMANHO];   // [v5] VERSAO_FIRMWARE
    double   taxa_medida_hz;                           // [v5, final] pelo relógio do ARM; 0 = não medida
    uint32_t buffers_ping_pong;                        // [v5]
    uint32_t folga_minima_ciclos;                      // [v6, final] grade de tempo publicada pela PRU
    uint32_t atraso_maximo_ciclos;
    uint32_t ciclos_rebase;
    uint32_t versao_protocolo_pru;
    uint32_t modo_spi;                                 // [v7] MODO_SPI_*
    uint32_t divergencias_fase_a;                      // [v7, final]
    uint32_t divergencias_fase_c;
    char     titulo[CABECALHO_TITULO_TAMANHO];         // UTF-8, terminado em '\0' (até a v7: 64 bytes, no byte 84)
    char     sistema_operacional[CABECALHO_SISTEMA_TAMANHO];   // [v8] /etc/dogtag, ou o PRETTY_NAME do os-release
    char     placa[CABECALHO_PLACA_TAMANHO];           // [v8] EEPROM: modelo, revisão e nº de série da BeagleBone
    uint32_t disco_saida_total_kib;                    // [v8] o sistema de arquivos do .bin (como o df)
    uint32_t disco_saida_livre_kib;                    // [v8] livre no início
    uint32_t disco_saida_livre_fim_kib;                // [v8, final]
    uint32_t disco_programa_total_kib;                 // [v8] o sistema de arquivos do próprio ler_adc
    uint32_t disco_programa_livre_kib;
    uint32_t memoria_disponivel_kib;                   // [v8] MemAvailable do /proc/meminfo
    uint32_t header_crc32;
} __attribute__((packed));

// [v9, 11/11/2026] A extensão do cabeçalho, do byte 1024 em diante. Nada saiu nem mudou de lugar nos 1024 bytes da v8
// (os scripts leem campos por offset); o cabeçalho passou a 4096 bytes (as amostras começam alinhadas a uma página) e
// o que sobra depois destes campos é reserva, zerada, para os próximos entrarem sem outro aumento. O header_crc32
// continua no byte 1020 e cobre os 4096 bytes. Os campos [final] só valem com blocos gravados.
struct cabecalho_extensao_campos {
    uint32_t crc32_amostras;                           // [final] CRC-32 (zlib) de todas as amostras gravadas, na ordem do arquivo
    uint64_t timestamp_fim_unix;                       // [final] o último bloco visto pronto (s, UTC)
    uint32_t timestamp_fim_ns;                         // [final]
    uint32_t pior_bloco_ms;                            // [final] o bloco que mais demorou no ARM (cópia, CRC e gravação)
    double   duracao_monotonica_s;                     // [final] de soltar a PRU ao último bloco visto pronto (CLOCK_MONOTONIC)
    uint8_t  id_captura[CABECALHO_ID_TAMANHO];         // 16 bytes aleatórios: a captura segue identificável se o arquivo for renomeado
    char     hostname[CABECALHO_HOSTNAME_TAMANHO];     // uname -n: em qual BeagleBone
    char     linha_de_comando[CABECALHO_COMANDO_TAMANHO];   // os argumentos do ler_adc, como digitados (cortados se não couberem)
    double   ganho_por_canal[ADS8688_MAX_CANAIS];      // --ganho: unidades físicas por volt no pino; 0 = não declarado
    uint16_t codigo_minimo[ADS8688_MAX_CANAIS];        // [final] o sinal de cada canal em TODAS as amostras, por posição de
    uint16_t codigo_maximo[ADS8688_MAX_CANAIS];        // [final] lista_canais, em códigos do ADC
    uint64_t amostras_saturadas[ADS8688_MAX_CANAIS];   // [final] códigos 0 ou 65535
    double   media_codigos[ADS8688_MAX_CANAIS];        // [final]
    double   desvio_codigos[ADS8688_MAX_CANAIS];       // [final] o desvio padrão (o RMS sem o DC), em LSB
} __attribute__((packed));

// [v9, 16/11/2026] Os campos que entram na reserva, logo depois da extensão, sem mudar a versão: um leitor que não os
// conhece os vê zerados, e zero é o que o ler_adc grava.
struct cabecalho_reserva_campos {
    uint32_t fim_pelo_computador;                      // 1: a saída contínua (-o -) caiu, e o computador fechou a
                                                       // captura com o que chegou (os campos [final] são dele)
} __attribute__((packed));

struct cabecalho_arquivo {
    struct cabecalho_arquivo_campos campos;            // bytes 0 a 1023: os da v8, onde estavam
    struct cabecalho_extensao_campos extensao;         // [v9] do byte 1024 em diante
    struct cabecalho_reserva_campos reserva;           // [v9, 16/11/2026] o começo da reserva
    uint8_t reservado[CABECALHO_TAMANHO_TOTAL - sizeof(struct cabecalho_arquivo_campos)
                      - sizeof(struct cabecalho_extensao_campos)
                      - sizeof(struct cabecalho_reserva_campos)];   // [v9] zeros: os próximos campos entram aqui
} __attribute__((packed));

_Static_assert(sizeof(struct cabecalho_arquivo_campos) == CABECALHO_TAMANHO_V8, "os campos da v8 têm de ocupar 1024 bytes");
_Static_assert(sizeof(struct cabecalho_arquivo) == CABECALHO_TAMANHO_TOTAL, "o cabeçalho tem de ter 4096 bytes");
// [ARQUIVOS GRANDES, 11/11/2026] A BeagleBone é de 32 bits: sem _FILE_OFFSET_BITS=64, o off_t tem 32 bits e o fopen abre
// o .bin sem O_LARGEFILE. A gravação parava com EFBIG ("File too large") quando o arquivo chegava a 2 GiB: 1023 blocos,
// ~45 min a 400 kS/s (um --duracao 1h perdia o resto). É do Makefile, para todos os módulos: com ela em alguns, uma
// struct statvfs teria um tamanho em cada um.
_Static_assert(sizeof(off_t) >= 8, "off_t de 32 bits: o .bin pararia em 2 GiB (falta o -D_FILE_OFFSET_BITS=64 do Makefile)");

uint32_t atualizar_crc32(uint32_t crc, const void *dados, size_t tamanho);
uint32_t calcular_crc32(const void *dados, size_t tamanho);

#endif
