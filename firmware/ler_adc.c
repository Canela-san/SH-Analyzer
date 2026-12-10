/*
 * ler_adc -- captura do SH-Analyzer na BeagleBone.
 *
 * A PRU0 (spi_core.asm) lê o ADS8688 pelo SPI numa grade de tempo exata e enche, alternando, dois buffers na DDR. Este
 * programa prepara a placa (pinos da PRU, memória reservada), configura e reinicia a PRU, grava cada buffer cheio num
 * .bin (cabeçalho de 4096 bytes + amostras de 16 bits intercaladas por canal) e confere a integridade da captura.
 *
 *   sudo ./ler_adc [FREQUENCIA [CANAIS]] [opções]        (./ler_adc --help)
 *
 * O contrato com a PRU está em memoria_pru.h; o formato do .bin, na struct cabecalho_arquivo_campos (lida por
 * scripts/supraharmonicos/cabecalho.py; tests/firmware/test_contrato_firmware.py confere os dois lados).
 */
// [ARQUIVOS GRANDES, 11/11/2026] A BeagleBone é de 32 bits: sem isto, o off_t tem 32 bits e o fopen abre o .bin sem
// O_LARGEFILE. A gravação parava com EFBIG ("File too large") quando o arquivo chegava a 2 GiB: 1023 blocos, ~45 min a
// 400 kS/s (um --duracao 1h perdia o resto). Tem de vir antes do primeiro #include.
#define _FILE_OFFSET_BITS 64

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <math.h>
#include <poll.h>
#include <pthread.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/mman.h>
#include <sys/statvfs.h>
#include <sys/sysinfo.h>
#include <sys/timex.h>
#include <sys/utsname.h>
#include <time.h>
#include <unistd.h>

#include "memoria_pru.h"

// =====================================================================================================================
// Constantes
// =====================================================================================================================

#define CANAL_PADRAO 1                  // o canal de tensão da placa
#define BLOCOS_PADRAO 1
// 200 MHz ÷ 500, exata: Nyquist de 200 kHz com 1 canal, acima da banda de supraharmônicos (até 150 kHz).
#define FREQUENCIA_PADRAO_HZ 400000u
#define FREQUENCIA_MAXIMA_HZ 500000u    // o ADS8688 converte no máximo 500 kS/s no total

// Teto da PRU: o menor período, em ticks de 5 ns, com toda amostra no ciclo exato da grade, medido na placa com as
// esperas de CS padrão: 477 no SPI rápido (419,3 kS/s, T7g) e 610 no lento (327,9 kS/s, T7f). Abaixo dele as
// amostras atrasam e a taxa real fica menor que a do cabeçalho; ver teto_ticks_da_pru() para outras esperas.
#define TETO_TICKS_SPI_RAPIDO 477u
#define TETO_TICKS_SPI_LENTO  610u

#define PRU_CLOCK_HZ 200000000u
#define BUFFERS_PING_PONG 2u            // buffers (de até SAMPLES_PER_BUFFER amostras) que a PRU alterna na DDR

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
static const double FAIXA_ADC_ESPAN_V[] = {20.48, 10.24, 5.12};
#define FAIXA_ADC_NUM_CODIGOS 3

// --- Placa ------------------------------------------------------------------------------------------------------------
// Os caminhos da placa podem ser trocados na compilação (#ifndef): tests/firmware/test_ler_adc_captura.py compila este arquivo
// com eles apontando para uma placa falsa (um arquivo no lugar do /dev/mem e uma PRU em Python) e roda a captura
// inteira no computador.
#ifndef REMOTEPROC_PRU0_ESTADO
#define REMOTEPROC_PRU0_ESTADO "/sys/class/remoteproc/remoteproc1/state"
#endif
#ifndef CAMINHO_DA_TRAVA
#define CAMINHO_DA_TRAVA "/run/lock/ler_adc.lock"    // uma captura por vez (pegar_a_trava)
#endif
#ifndef BASE_PINMUX
#define BASE_PINMUX "/sys/devices/platform/ocp"     // onde o config-pin lê e escreve o modo de cada pino
#endif
#ifndef CAMINHO_DEV_MEM
#define CAMINHO_DEV_MEM "/dev/mem"
#endif
#ifndef CAMINHO_IOMEM
#define CAMINHO_IOMEM "/proc/iomem"
#endif
#define PRU_AINDA_NAO_INICIOU 0xFFFFFFFFu            // marca em versao_protocolo_pru, trocada por 0 pelo pru_main.c

// Com o ruído do ADC (~0,8 LSB rms), tantas amostras iguais seguidas só acontecem com o ADC mudo (SDO parado em 0: a
// placa de aquisição sem alimentação ou os pinos da PRU sem configuração) ou com a entrada saturada.
#define AMOSTRAS_CONFERIDAS_ADC_MUDO 65536u

// --- Códigos de saída -------------------------------------------------------------------------------------------------
#define SAIDA_OK 0
#define SAIDA_ERRO 1
#define SAIDA_USO 2
#define SAIDA_SOBRESCRITO 3             // buffers sobrescritos: amostras perdidas
#define SAIDA_ADC_MUDO 4
#define SAIDA_INTERROMPIDA 5            // um sinal parou a captura antes dos blocos pedidos: o .bin está mais curto
#define SAIDA_FECHADA 6                 // -o -: quem recebia o fluxo parou (EPIPE); do outro lado, os blocos que chegaram
#define SAIDA_OCUPADA 7                 // outra captura está com a PRU: o --sem-fila, ou o --esperar-no-maximo venceu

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
_Static_assert(sizeof(off_t) >= 8, "off_t de 32 bits: o .bin pararia em 2 GiB (ver _FILE_OFFSET_BITS no topo)");

// CRC-32 refletido, polinômio 0xEDB88320 (o do zlib): o Python confere com zlib.crc32. Incremental, como o do zlib:
// comece com 0 e passe o valor devolvido à chamada seguinte. Por tabela (1 KiB, montada no 1º uso): desde a v9 o CRC
// das amostras passa por 2 MB a cada bloco, e bit a bit isso custaria ~0,2 s por bloco no Cortex-A8.
static uint32_t atualizar_crc32(uint32_t crc, const void *dados, size_t tamanho) {
    static uint32_t tabela[256];
    static int tabela_pronta = 0;
    if (!tabela_pronta) {
        for (uint32_t i = 0; i < 256; i++) {
            uint32_t c = i;
            for (int bit = 0; bit < 8; bit++) {
                c = (c >> 1) ^ (0xEDB88320u & (0u - (c & 1u)));
            }
            tabela[i] = c;
        }
        tabela_pronta = 1;
    }
    const uint8_t *bytes = (const uint8_t *)dados;
    crc = ~crc;
    for (size_t i = 0; i < tamanho; i++) {
        crc = tabela[(crc ^ bytes[i]) & 0xFFu] ^ (crc >> 8);
    }
    return ~crc;
}

static uint32_t calcular_crc32(const void *dados, size_t tamanho) {
    return atualizar_crc32(0u, dados, tamanho);
}

// =====================================================================================================================
// Saída no terminal
// =====================================================================================================================
// stdout: o resumo da captura, o progresso e, com -v, os detalhes. stderr: avisos e erros. Cores e a barra de progresso
// só num terminal (fora dele, como nos logs do varrer_taxa.sh e do calibrar_sonda.sh, o texto sai limpo). Na saída
// contínua (-o -) o stdout é o da captura, e o texto todo vai para o stderr (abrir_saida_continua).

static int verboso = 0;
static int progresso_json = 0;      // --progresso-json: uma linha JSON por bloco no stderr, e nenhuma barra
static int terminal_stdout = 0;     // stdout é um terminal: barra de progresso
static int cor_stdout = 0;
static int cor_stderr = 0;
static int progresso_ativo = 0;     // a última linha do stdout é a barra (\r): limpá-la antes de qualquer outro texto

enum estilo { NEGRITO, FRACO, VERMELHO, VERDE, AMARELO, CIANO };
static const char *const CODIGOS_ANSI[] = {"\033[1m", "\033[2m", "\033[31m", "\033[32m", "\033[33m", "\033[36m"};

static int usa_cor(FILE *f) { return f == stderr ? cor_stderr : cor_stdout; }
static const char *ansi(FILE *f, enum estilo e) { return usa_cor(f) ? CODIGOS_ANSI[e] : ""; }
static const char *fim_ansi(FILE *f) { return usa_cor(f) ? "\033[0m" : ""; }

static int pode_usar_cor(int fd) {
    const char *term = getenv("TERM");
    return isatty(fd) && getenv("NO_COLOR") == NULL && term != NULL && strcmp(term, "dumb") != 0;
}

static void limpar_progresso(void) {
    if (progresso_ativo) {
        fputs("\r\033[K", stdout);
        fflush(stdout);
        progresso_ativo = 0;
    }
}

static const char *plural(unsigned long long n, const char *singular, const char *plural_) {
    return n == 1 ? singular : plural_;
}

__attribute__((format(printf, 1, 2)))
static void erro(const char *formato, ...) {
    limpar_progresso();
    fflush(stdout);
    fprintf(stderr, "%s%sErro:%s ", ansi(stderr, NEGRITO), ansi(stderr, VERMELHO), fim_ansi(stderr));
    va_list args;
    va_start(args, formato);
    vfprintf(stderr, formato, args);
    va_end(args);
    fputc('\n', stderr);
}

__attribute__((format(printf, 1, 2)))
static void aviso(const char *formato, ...) {
    limpar_progresso();
    fflush(stdout);
    fprintf(stderr, "%s%sAviso:%s ", ansi(stderr, NEGRITO), ansi(stderr, AMARELO), fim_ansi(stderr));
    va_list args;
    va_start(args, formato);
    vfprintf(stderr, formato, args);
    va_end(args);
    fputc('\n', stderr);
}

// Uma linha "rótulo  valor" do resumo (sempre exibida). O rótulo é alinhado em colunas, não em bytes (UTF-8).
#define LARGURA_ROTULO 12
__attribute__((format(printf, 2, 3)))
static void campo(const char *rotulo, const char *formato, ...) {
    limpar_progresso();
    int colunas = 0;
    for (const char *p = rotulo; *p; p++) {
        colunas += ((unsigned char)*p & 0xC0u) != 0x80u;
    }
    printf("  %s%s%*s%s ", ansi(stdout, FRACO), rotulo, colunas < LARGURA_ROTULO ? LARGURA_ROTULO - colunas : 0, "",
           fim_ansi(stdout));
    va_list args;
    va_start(args, formato);
    vprintf(formato, args);
    va_end(args);
    putchar('\n');
}

// Um detalhe (só com -v).
__attribute__((format(printf, 1, 2)))
static void detalhe(const char *formato, ...) {
    if (!verboso) {
        return;
    }
    limpar_progresso();
    printf("  %s·%s ", ansi(stdout, FRACO), fim_ansi(stdout));
    va_list args;
    va_start(args, formato);
    vprintf(formato, args);
    va_end(args);
    putchar('\n');
}

// Uma etapa concluída que vale mostrar sempre (ex.: pinos reconfigurados).
__attribute__((format(printf, 1, 2)))
static void feito(const char *formato, ...) {
    limpar_progresso();
    printf("  %s✓%s ", ansi(stdout, VERDE), fim_ansi(stdout));
    va_list args;
    va_start(args, formato);
    vprintf(formato, args);
    va_end(args);
    putchar('\n');
}

// Uma duração para ler: "250 ms" abaixo de 1 s (com um decimal abaixo de 10 ms), "2.621 s" a partir dele.
static const char *texto_de_duracao(char *texto, size_t tamanho, double segundos) {
    if (segundos < 1.0) {
        snprintf(texto, tamanho, segundos < 0.01 ? "%.1f ms" : "%.0f ms", 1e3 * segundos);
    } else {
        snprintf(texto, tamanho, "%.3f s", segundos);
    }
    return texto;
}

static void imprimir_ajuda(const char *argv0) {
    const char *programa = strrchr(argv0, '/') ? strrchr(argv0, '/') + 1 : argv0;
    printf("%sUso:%s sudo ./%s [FREQUENCIA [CANAIS]] [opções]\n"
           "\n"
           "Captura o ADS8688 pela PRU0 e grava um .bin (cabeçalho de 4096 bytes + amostras de 16 bits).\n"
           "\n"
           "%sArgumentos%s\n"
           "  FREQUENCIA            taxa TOTAL em Hz, inteiro (padrão: %u). Teto da PRU com as esperas\n"
           "                        de CS padrão: 419287 Hz com o SPI rápido e 327868 com o lento. Com N\n"
           "                        canais, cada um recebe FREQUENCIA/N. Prefira divisores de 200 MHz.\n"
           "  CANAIS                canais do ADS8688 separados por vírgula, sem espaços (padrão: %d).\n"
           "                        A varredura é sempre em ordem crescente.\n"
           "\n"
           "%sDuração%s (uma das duas; padrão: %d bloco de %u amostras)\n"
           "  --blocos N            N blocos e para; 0 = até Ctrl+C\n"
           "  --duracao T           tempo com sufixo s, m ou h (30s, 10m, 1.5h), em blocos inteiros\n"
           "  --amostras-por-bloco N|auto\n"
           "                        o tamanho do bloco: de %u a %u amostras (as de todos os canais), em\n"
           "                        quadros inteiros. auto: ~0,25 s por bloco (o 1º bloco chega logo em\n"
           "                        qualquer taxa) e, com --duracao, blocos iguais que somam a duração.\n"
           "                        Padrão: auto com --duracao; com --blocos, %u (o bloco de antes)\n"
           "\n"
           "%sArquivo e metadados%s\n"
           "  -o, --saida ARQUIVO   .bin de saída (padrão: captura_AAAAMMDD_HHMMSS.bin)\n"
           "  -o -                  saída contínua: a captura no stdout (para um pipe ou o ssh), com o\n"
           "                        cabeçalho final DEPOIS do último bloco: quem recebe o põe no início e\n"
           "                        tira os 4096 bytes do fim. O texto vai todo para o stderr\n"
           "  -t, --titulo TEXTO    título curto (até %u bytes)\n"
           "  -d, --descricao TEXTO descrição (até %u bytes)\n"
           "  --grandeza C:G,...    tensao, corrente ou temperatura por canal (padrão: tensao)\n"
           "  --sonda C:ID,...      id do perfil de sonda por canal (até %u bytes), para o adc_tool.py\n"
           "\n"
           "%sADC e PRU%s\n"
           "  --ganho C:G,...       unidades físicas por volt no pino, por canal (ex.: 1:19.357 no divisor de\n"
           "                        tensão, 0:19.65 na sonda de corrente): fica no cabeçalho e vira o padrão\n"
           "                        do --ganho da análise\n"
           "  --faixa-adc C:V,...   faixa total por canal: 20.48 (±10,24 V, padrão), 10.24 ou 5.12\n"
           "  --spi MODO            rapido (padrão, ~15,4 MHz, lê na fase B), rapido:a, rapido:c ou\n"
           "                        lenta (~10,7 MHz, o SPI de antes de 22/10/2026)\n"
           "  --atraso-cs S,H,A     esperas do CS em passos de 10 ns (padrão: %u,%u,%u, o mínimo do ADC)\n"
           "  --forcar-taxa         aceita uma taxa acima do teto da PRU (só para varrer o teto: a taxa\n"
           "                        real sai menor que a do cabeçalho)\n"
           "\n"
           "%sUma captura por vez%s\n"
           "  Com outra captura na PRU, o ler_adc espera ela terminar (a fila), sem tocar na PRU.\n"
           "  --sem-fila            não espera: sai na hora, com o código 7\n"
           "  --esperar-no-maximo T desiste depois de T segundos na fila (código 7)\n"
           "\n"
           "%sSaída%s\n"
           "  -v, --verbose         mostra também os detalhes: cabeçalho, PRU, pinos, cada bloco, tempos\n"
           "  --progresso-json      uma linha JSON por evento no stderr (inicio, cada bloco, fim), com os\n"
           "                        contadores de integridade, para um programa acompanhar a captura\n"
           "  -h, --help            esta ajuda\n"
           "\n"
           "%sVerificação rápida%s\n"
           "  sudo ./%s verificar   há supraharmônicos no sinal? Escreve só 1 ou 0 (%s verificar --help)\n"
           "  ./%s resumo ARQ.bin   o sinal de cada canal de uma captura, sem a placa (%s resumo --help)\n"
           "\n"
           "Antes de capturar, o ler_adc confere a memória reservada da DDR e os pinos da PRU (P9_28 a\n"
           "P9_31; se a placa reiniciou, ele os configura de novo) e, a cada bloco, que o ADC está\n"
           "respondendo.\n"
           "\n"
           "%sCódigos de saída%s  0 ok · 1 erro · 2 argumento inválido · 3 buffers sobrescritos (amostras\n"
           "perdidas) · 4 ADC sem resposta · 5 interrompida (Ctrl+C, kill) antes dos blocos pedidos ·\n"
           "6 a saída contínua fechou (quem recebia parou: a conexão caiu?) · 7 outra captura com a PRU\n"
           "(--sem-fila, ou o --esperar-no-maximo venceu)\n"
           "\n"
           "%sExemplos%s\n"
           "  sudo ./%s                       # 400 kS/s no canal 1, 1 bloco\n"
           "  sudo ./%s --blocos 0            # até Ctrl+C\n"
           "  sudo ./%s 400000 1 --faixa-adc 1:5.12 --duracao 30s -o s0.bin -t \"S0 60 Hz\"\n"
           "  sudo ./%s 200000 0,1 --grandeza 0:corrente --sonda 0:sct013_100a_sn001 --blocos 4\n"
           "  sudo ./%s 20000 1 --duracao 10s   # 40 blocos de 0,25 s: o 1º aparece logo\n",
           ansi(stdout, NEGRITO), fim_ansi(stdout), programa,
           ansi(stdout, NEGRITO), fim_ansi(stdout), FREQUENCIA_PADRAO_HZ, CANAL_PADRAO,
           ansi(stdout, NEGRITO), fim_ansi(stdout), BLOCOS_PADRAO, SAMPLES_PER_BUFFER, AMOSTRAS_POR_BUFFER_MIN,
           SAMPLES_PER_BUFFER, SAMPLES_PER_BUFFER,
           ansi(stdout, NEGRITO), fim_ansi(stdout), CABECALHO_TITULO_TAMANHO - 1u, CABECALHO_DESCRICAO_TAMANHO - 1u,
           CABECALHO_SONDA_ID_TAMANHO - 1u,
           ansi(stdout, NEGRITO), fim_ansi(stdout), ATRASO_CS_SETUP_PADRAO, ATRASO_CS_HOLD_PADRAO,
           ATRASO_CS_ALTO_PADRAO,
           ansi(stdout, NEGRITO), fim_ansi(stdout),          // uma captura por vez
           ansi(stdout, NEGRITO), fim_ansi(stdout),
           ansi(stdout, NEGRITO), fim_ansi(stdout), programa, programa, programa, programa,
           ansi(stdout, NEGRITO), fim_ansi(stdout),
           ansi(stdout, NEGRITO), fim_ansi(stdout), programa, programa, programa, programa, programa);
}

// =====================================================================================================================
// Argumentos
// =====================================================================================================================

static const char *nome_da_grandeza(uint8_t grandeza) {
    switch (grandeza) {
        case GRANDEZA_TENSAO:      return "tensão";
        case GRANDEZA_CORRENTE:    return "corrente";
        case GRANDEZA_TEMPERATURA: return "temperatura";
        default:                   return "?";
    }
}

static char fase_do_modo_spi(uint32_t modo) {
    return modo == MODO_SPI_RAPIDO_A ? 'A' : (modo == MODO_SPI_RAPIDO_C ? 'C' : 'B');
}

// Lê a frequência total conferindo o texto inteiro ("400k" e "4e5" são erros, não 400 e 4 Hz). Devolve 0 ou -1.
static int analisar_frequencia(const char *texto, uint32_t *frequencia) {
    char *fim;
    errno = 0;
    unsigned long valor = strtoul(texto, &fim, 10);
    if (fim == texto || *fim != '\0' || errno != 0 || valor < 1 || valor > FREQUENCIA_MAXIMA_HZ) {
        erro("frequência inválida '%s': use um inteiro em Hz, de 1 a %u (ex.: 400000; sufixos como '400k' não são "
             "aceitos).", texto, FREQUENCIA_MAXIMA_HZ);
        return -1;
    }
    *frequencia = (uint32_t)valor;
    return 0;
}

// Lista de canais ("0,1,3"), sem repetições, devolvida em ORDEM CRESCENTE: é a ordem em que o ADS8688 os varre em
// modo automático, qualquer que seja a digitada. Devolve o nº de canais ou -1.
static int analisar_lista_canais(const char *texto, int *canais) {
    char copia[256];
    snprintf(copia, sizeof(copia), "%s", texto);
    int total = 0;
    for (char *token = strtok(copia, ","); token != NULL; token = strtok(NULL, ",")) {
        char *fim;
        long valor = strtol(token, &fim, 10);
        if (fim == token || *fim != '\0' || valor < 0 || valor >= ADS8688_MAX_CANAIS) {
            erro("canal '%s' inválido em '%s': o ADS8688 tem os canais 0 a %d.", token, texto, ADS8688_MAX_CANAIS - 1);
            return -1;
        }
        for (int i = 0; i < total; i++) {
            if (canais[i] == (int)valor) {
                erro("o canal %ld aparece duas vezes em '%s'.", valor, texto);
                return -1;
            }
        }
        canais[total++] = (int)valor;
    }
    if (total == 0) {
        erro("lista de canais vazia: '%s'.", texto);
        return -1;
    }
    for (int i = 1; i < total; i++) {           // ordenação por inserção: são no máximo 8
        int chave = canais[i], j = i - 1;
        while (j >= 0 && canais[j] > chave) {
            canais[j + 1] = canais[j];
            j--;
        }
        canais[j + 1] = chave;
    }
    return total;
}

static int posicao_do_canal(const int *canais, int num_canais, int canal) {
    for (int i = 0; i < num_canais; i++) {
        if (canais[i] == canal) {
            return i;
        }
    }
    return -1;
}

// Um par "canal:valor" das opções por canal (--grandeza, --sonda, --faixa-adc). Separa o texto em 'token' (que é
// modificado), confere o canal e devolve a sua POSIÇÃO na captura (a indexação do cabeçalho), ou -1.
static int canal_do_par(char *token, const char *opcao, const char *exemplo, const int *canais, int num_canais,
                        const char **valor) {
    char *dois_pontos = strchr(token, ':');
    if (dois_pontos == NULL) {
        erro("'%s' em %s: use o formato 'canal:valor' (ex.: '%s').", token, opcao, exemplo);
        return -1;
    }
    *dois_pontos = '\0';
    *valor = dois_pontos + 1;
    char *fim;
    long canal = strtol(token, &fim, 10);
    if (fim == token || *fim != '\0') {
        erro("'%s' não é um número de canal em %s.", token, opcao);
        return -1;
    }
    int posicao = posicao_do_canal(canais, num_canais, (int)canal);
    if (posicao < 0) {
        erro("%s cita o canal %ld, que não está na captura.", opcao, canal);
        return -1;
    }
    return posicao;
}

static int analisar_lista_grandezas(const char *texto, const int *canais, int num_canais, uint8_t *grandezas) {
    char copia[512];
    snprintf(copia, sizeof(copia), "%s", texto);
    for (char *token = strtok(copia, ","); token != NULL; token = strtok(NULL, ",")) {
        const char *valor;
        int posicao = canal_do_par(token, "--grandeza", "0:tensao", canais, num_canais, &valor);
        if (posicao < 0) {
            return -1;
        }
        if (strcmp(valor, "tensao") == 0) {
            grandezas[posicao] = GRANDEZA_TENSAO;
        } else if (strcmp(valor, "corrente") == 0) {
            grandezas[posicao] = GRANDEZA_CORRENTE;
        } else if (strcmp(valor, "temperatura") == 0) {
            grandezas[posicao] = GRANDEZA_TEMPERATURA;
        } else {
            erro("grandeza '%s' desconhecida em --grandeza: use tensao, corrente ou temperatura.", valor);
            return -1;
        }
    }
    return 0;
}

// --sonda grava só o id (a chave do perfil); quem o resolve e corrige o sinal é o adc_tool.py. Um id longo demais é
// recusado, não truncado: cortado, ele poderia apontar para outra sonda.
static int analisar_lista_sondas(const char *texto, const int *canais, int num_canais,
                                 char sondas[][CABECALHO_SONDA_ID_TAMANHO]) {
    char copia[512];
    snprintf(copia, sizeof(copia), "%s", texto);
    for (char *token = strtok(copia, ","); token != NULL; token = strtok(NULL, ",")) {
        const char *valor;
        int posicao = canal_do_par(token, "--sonda", "1:sct013_100a_sn001", canais, num_canais, &valor);
        if (posicao < 0) {
            return -1;
        }
        size_t tamanho = strlen(valor);
        if (tamanho == 0 || tamanho > CABECALHO_SONDA_ID_TAMANHO - 1u) {
            erro("id de sonda '%s' em --sonda: precisa ter de 1 a %u bytes.", valor, CABECALHO_SONDA_ID_TAMANHO - 1u);
            return -1;
        }
        memcpy(sondas[posicao], valor, tamanho + 1);
    }
    return 0;
}

// A faixa tem de ser uma das três bipolares do ADS8688; outro número é recusado (gravar uma faixa diferente da que o
// ADC usa corromperia toda leitura).
static int analisar_lista_faixas(const char *texto, const int *canais, int num_canais, uint8_t *faixas) {
    char copia[512];
    snprintf(copia, sizeof(copia), "%s", texto);
    int citado[ADS8688_MAX_CANAIS] = {0};
    for (char *token = strtok(copia, ","); token != NULL; token = strtok(NULL, ",")) {
        const char *valor;
        int posicao = canal_do_par(token, "--faixa-adc", "1:5.12", canais, num_canais, &valor);
        if (posicao < 0) {
            return -1;
        }
        if (citado[posicao]) {
            erro("o canal %d aparece duas vezes em --faixa-adc.", canais[posicao]);
            return -1;
        }
        citado[posicao] = 1;
        char *fim;
        double volts = strtod(valor, &fim);
        int codigo = -1;
        for (int c = 0; fim != valor && *fim == '\0' && c < FAIXA_ADC_NUM_CODIGOS; c++) {
            double diferenca = volts - FAIXA_ADC_ESPAN_V[c];
            if (diferenca < 0.005 && diferenca > -0.005) {
                codigo = c;
            }
        }
        if (codigo < 0) {
            erro("faixa '%s' em --faixa-adc: use 20.48 (±10,24 V), 10.24 (±5,12 V) ou 5.12 (±2,56 V).", valor);
            return -1;
        }
        faixas[posicao] = (uint8_t)codigo;
    }
    return 0;
}

// [v9] --ganho C:G: o fator que leva volts no pino à grandeza física do canal (o --ganho da análise). Só é gravado no
// cabeçalho: o ler_adc não o usa. Tem de ser um número positivo e finito.
static int analisar_lista_ganhos(const char *texto, const int *canais, int num_canais, double *ganhos) {
    char copia[512];
    snprintf(copia, sizeof(copia), "%s", texto);
    for (char *token = strtok(copia, ","); token != NULL; token = strtok(NULL, ",")) {
        const char *valor;
        int posicao = canal_do_par(token, "--ganho", "1:19.357", canais, num_canais, &valor);
        if (posicao < 0) {
            return -1;
        }
        char *fim;
        double ganho = strtod(valor, &fim);
        if (fim == valor || *fim != '\0' || !(ganho > 0.0) || ganho > 1e12) {
            erro("ganho '%s' em --ganho: use um número positivo (ex.: 19.357).", valor);
            return -1;
        }
        ganhos[posicao] = ganho;
    }
    return 0;
}

static int analisar_modo_spi(const char *texto) {
    if (strcmp(texto, "rapido") == 0 || strcmp(texto, "rápido") == 0 || strcmp(texto, "rapido:b") == 0) {
        return (int)MODO_SPI_RAPIDO_B;
    }
    if (strcmp(texto, "rapido:a") == 0) {
        return (int)MODO_SPI_RAPIDO_A;
    }
    if (strcmp(texto, "rapido:c") == 0) {
        return (int)MODO_SPI_RAPIDO_C;
    }
    if (strcmp(texto, "lenta") == 0 || strcmp(texto, "lento") == 0) {
        return (int)MODO_SPI_LENTO;
    }
    erro("--spi '%s': use rapido, rapido:a, rapido:c ou lenta%s.", texto,
         strncmp(texto, "padr", 4) == 0 ? " (desde 22/10/2026 o padrão é o rápido)" : "");
    return -1;
}

// "S,H,A": três inteiros de 1 a 10000 (iterações de 10 ns). 0 não serve: a espera da PRU conta para baixo até 0.
static int analisar_atrasos_cs(const char *texto, uint32_t atrasos[3]) {
    const char *p = texto;
    for (int k = 0; k < 3; k++) {
        char *fim;
        long valor = strtol(p, &fim, 10);
        if (fim == p || valor < 1 || valor > 10000 || (k < 2 && *fim != ',') || (k == 2 && *fim != '\0')) {
            erro("--atraso-cs '%s': use três inteiros de 1 a 10000 separados por vírgula (ex.: 3,1,3).", texto);
            return -1;
        }
        atrasos[k] = (uint32_t)valor;
        p = fim + 1;
    }
    return 0;
}

// Duração com sufixo opcional s, m ou h (sem sufixo = segundos). Devolve os segundos, ou -1.
static double analisar_duracao_em_segundos(const char *texto) {
    char *fim;
    double valor = strtod(texto, &fim);
    double multiplicador = 0.0;
    if (fim != texto) {
        if (*fim == '\0' || ((fim[0] == 's' || fim[0] == 'S') && fim[1] == '\0')) {
            multiplicador = 1.0;
        } else if ((fim[0] == 'm' || fim[0] == 'M') && fim[1] == '\0') {
            multiplicador = 60.0;
        } else if ((fim[0] == 'h' || fim[0] == 'H') && fim[1] == '\0') {
            multiplicador = 3600.0;
        }
    }
    if (multiplicador == 0.0 || valor * multiplicador <= 0.0) {
        erro("--duracao '%s': use um número positivo, com s, m ou h (ex.: 600, 10m, 1.5h).", texto);
        return -1.0;
    }
    return valor * multiplicador;
}

// Blocos inteiros que cobrem a duração pedida (arredonda para cima; pelo menos 1).
static unsigned long long calcular_blocos_para_duracao(double segundos, uint32_t frequencia,
                                                       uint32_t amostras_por_bloco) {
    double exatos = segundos * (double)frequencia / (double)amostras_por_bloco;
    unsigned long long blocos = (unsigned long long)exatos;
    if ((double)blocos < exatos) {
        blocos++;
    }
    return blocos < 1 ? 1 : blocos;
}

// [BLOCO CONFIGURÁVEL, 05/12/2026] O tamanho do bloco (o buffer da PRU) em quadros inteiros dos canais (a amostra i é
// do canal da posição i % N: um bloco que termina no meio de um quadro deixaria a captura de 1 bloco sem o último
// quadro inteiro), dentro dos limites (de AMOSTRAS_POR_BUFFER_MIN a SAMPLES_PER_BUFFER): para cima, e o maior quadro
// inteiro que cabe no máximo. sh_placa/pedido.py faz a mesma conta (tests/firmware/test_ler_adc_host.py confere).
static uint32_t ajustar_aos_canais(unsigned long long amostras, int num_canais) {
    unsigned long long c = num_canais > 0 ? (unsigned long long)num_canais : 1ull;
    unsigned long long minimo = (AMOSTRAS_POR_BUFFER_MIN + c - 1ull) / c * c;
    unsigned long long maximo = SAMPLES_PER_BUFFER / c * c;
    amostras = (amostras + c - 1ull) / c * c;
    return (uint32_t)(amostras < minimo ? minimo : amostras > maximo ? maximo : amostras);
}

// O bloco automático: ~1/4 de segundo à taxa pedida (o 1º bloco chega em ~0,25 s, a 20 kS/s como a 400 kS/s; com o
// bloco fixo de 1.048.576 amostras, eram 52 s a 20 kS/s). Com uma duração, os blocos são iguais e somam a duração
// (a 20 kS/s, 10 s viravam 1 bloco de 52 s): o número de blocos de ~1/4 de segundo que a cobre, e o tamanho que a
// divide entre eles. Contas em inteiros (e o ceil da duração em amostras), iguais às de sh_placa/pedido.py.
static uint32_t amostras_por_bloco_automatico(uint32_t frequencia, int num_canais, double duracao) {
    unsigned long long alvo = ((unsigned long long)frequencia + 2ull) / 4ull;
    if (alvo < AMOSTRAS_POR_BUFFER_MIN) {
        alvo = AMOSTRAS_POR_BUFFER_MIN;
    } else if (alvo > SAMPLES_PER_BUFFER) {
        alvo = SAMPLES_PER_BUFFER;
    }
    if (duracao > 0.0) {
        double exatas = ceil(duracao * (double)frequencia);
        unsigned long long total = exatas < 1.0 ? 1ull : (unsigned long long)exatas;
        unsigned long long blocos = (total + alvo - 1ull) / alvo;
        alvo = (total + blocos - 1ull) / blocos;
    }
    return ajustar_aos_canais(alvo, num_canais);
}

// O menor período (ticks) com todas as amostras na grade, para o SPI e as esperas de CS desta captura. Cada iteração
// de setup ou de hold além do padrão soma 2 ciclos ao quadro; a espera de CS alto só roda a partir de 10 iterações
// (abaixo disso o próprio caminho a garante, ver spi_core.asm) e então soma 2·A + 1. tests/firmware/test_ler_adc_host.py
// confere a conta contra o simulador da PRU.
static uint32_t teto_ticks_da_pru(uint32_t modo_spi, const uint32_t atrasos[3]) {
    long teto = (modo_spi == MODO_SPI_LENTO) ? (long)TETO_TICKS_SPI_LENTO : (long)TETO_TICKS_SPI_RAPIDO;
    teto += 2L * ((long)atrasos[0] - (long)ATRASO_CS_SETUP_PADRAO) + 2L * ((long)atrasos[1] - (long)ATRASO_CS_HOLD_PADRAO);
    if (atrasos[2] >= 10u) {
        teto += 2L * (long)atrasos[2] + 1L;
    }
    return (uint32_t)teto;
}

// Recusa uma taxa acima do teto da PRU (devolve -1); com --forcar-taxa, só avisa.
static int conferir_teto_da_taxa(uint32_t frequencia, uint32_t modo_spi, const uint32_t atrasos[3], int forcar) {
    uint32_t ticks = PRU_CLOCK_HZ / frequencia;
    uint32_t teto = teto_ticks_da_pru(modo_spi, atrasos);
    if (ticks >= teto) {
        return 0;
    }
    const char *spi = (modo_spi == MODO_SPI_LENTO) ? "lento" : "rápido";
    if (forcar) {
        aviso("%u Hz (%u ticks) passam do teto da PRU com o SPI %s e estas esperas de CS (%u ticks = %u Hz): as "
              "amostras vão atrasar e a taxa real sairá menor que a do cabeçalho (--forcar-taxa).",
              frequencia, ticks, spi, teto, PRU_CLOCK_HZ / teto);
        return 0;
    }
    erro("%u Hz pedem %u ticks por amostra, abaixo do teto da PRU com o SPI %s e estas esperas de CS (%u ticks): as "
         "amostras atrasariam e a taxa real sairia menor que a do cabeçalho. Use até %u Hz, ou --forcar-taxa para "
         "varrer o teto.", frequencia, ticks, spi, teto, PRU_CLOCK_HZ / teto);
    return -1;
}

// "captura_AAAAMMDD_HHMMSS.bin" pela hora local (a placa não tem RTC: confira a hora antes de um ensaio).
static void gerar_nome_arquivo_automatico(time_t instante, char *nome, size_t tamanho) {
    struct tm local;
    char data_hora[32];
    if (localtime_r(&instante, &local) == NULL || strftime(data_hora, sizeof(data_hora), "%Y%m%d_%H%M%S", &local) == 0) {
        snprintf(nome, tamanho, "captura_sem_timestamp.bin");
        return;
    }
    snprintf(nome, tamanho, "captura_%s.bin", data_hora);
}

// Tudo o que a captura precisa, já validado: nada aqui toca a placa nem o disco.
struct configuracao {
    uint32_t frequencia;
    uint32_t ticks;
    int canais[ADS8688_MAX_CANAIS];                       // em ordem crescente
    int num_canais;
    uint32_t mascara;                                     // AUTO_SEQ_EN
    uint8_t grandezas[ADS8688_MAX_CANAIS];                // por posição de canais[]
    char sondas[ADS8688_MAX_CANAIS][CABECALHO_SONDA_ID_TAMANHO];
    uint8_t faixas[ADS8688_MAX_CANAIS];
    double ganhos[ADS8688_MAX_CANAIS];                    // [v9] --ganho por posição de canais[]; 0 = não declarado
    uint32_t range_sel;                                   // 4 bits por canal, indexado pelo NÚMERO do canal
    uint32_t atrasos_cs[3];
    uint32_t modo_spi;
    unsigned long long blocos;                            // 0 = até Ctrl+C
    double duracao_pedida;                                // 0 sem --duracao
    uint32_t amostras_por_bloco;                          // [05/12/2026] o tamanho de cada bloco (o buffer da PRU)
    int bloco_automatico;                                 // o amostras_por_bloco veio da conta automática
    const char *titulo;
    const char *descricao;
    const char *arquivo;
    int continua;                                         // -o -: a captura no stdout
    char arquivo_automatico[64];
    time_t instante;
    uint32_t instante_ns;
    int forcar_taxa;
    int sem_fila;                                         // --sem-fila: com a PRU ocupada, sai na hora (SAIDA_OCUPADA)
    double espera_maxima_s;                               // --esperar-no-maximo: o limite da fila (< 0: sem limite)
};

// Opção com valor: devolve-o e avança o índice, ou NULL com o erro impresso.
static const char *valor_da_opcao(int argc, char *argv[], int *i) {
    if (*i + 1 >= argc) {
        erro("%s precisa de um valor (veja --help).", argv[*i]);
        return NULL;
    }
    return argv[++*i];
}

// [BLOCO CONFIGURÁVEL, 05/12/2026] O --amostras-por-bloco (NULL: a opção não veio), com a taxa, os canais e a duração
// já lidos. Sem a opção: com --duracao, o automático; com --blocos (ou nada), o bloco de antes, SAMPLES_PER_BUFFER, para
// os roteiros que contam blocos (o coletar.sh) gravarem o mesmo que sempre. 0, ou -1 com o erro impresso.
static int analisar_amostras_por_bloco(const char *texto, struct configuracao *c) {
    if (texto == NULL && c->duracao_pedida <= 0.0) {
        c->amostras_por_bloco = SAMPLES_PER_BUFFER;
        return 0;
    }
    if (texto == NULL || strcmp(texto, "auto") == 0) {
        c->amostras_por_bloco = amostras_por_bloco_automatico(c->frequencia, c->num_canais, c->duracao_pedida);
        c->bloco_automatico = 1;
        return 0;
    }
    char *fim;
    errno = 0;
    unsigned long long valor = strtoull(texto, &fim, 10);
    if (fim == texto || *fim != '\0' || texto[0] == '-' || errno != 0 || valor < AMOSTRAS_POR_BUFFER_MIN ||
        valor > SAMPLES_PER_BUFFER) {
        erro("--amostras-por-bloco '%s': use um inteiro de %u a %u (as amostras de todos os canais) ou auto.", texto,
             AMOSTRAS_POR_BUFFER_MIN, SAMPLES_PER_BUFFER);
        return -1;
    }
    c->amostras_por_bloco = ajustar_aos_canais(valor, c->num_canais);
    if (c->amostras_por_bloco != valor) {
        aviso("--amostras-por-bloco %llu: ficou %u, em quadros inteiros dos %d canais.", valor, c->amostras_por_bloco,
              c->num_canais);
    }
    return 0;
}

// Devolve SAIDA_OK ou SAIDA_USO (com o erro impresso).
static int analisar_argumentos(int argc, char *argv[], struct configuracao *c) {
    const char *texto_canais = NULL, *texto_blocos = NULL, *texto_duracao = NULL, *texto_grandeza = NULL;
    const char *texto_sonda = NULL, *texto_faixa = NULL, *texto_atraso = NULL, *texto_spi = NULL, *texto_ganho = NULL;
    const char *texto_bloco = NULL, *texto_espera = NULL;

    memset(c, 0, sizeof(*c));
    c->frequencia = FREQUENCIA_PADRAO_HZ;
    c->espera_maxima_s = -1.0;
    struct timespec agora;
    if (clock_gettime(CLOCK_REALTIME, &agora) == 0) {
        c->instante = agora.tv_sec;
        c->instante_ns = (uint32_t)agora.tv_nsec;
    } else {
        c->instante = time(NULL);
    }
    int i = 1;
    if (argc > 1 && argv[1][0] != '-') {        // a frequência é o 1º argumento, quando há
        if (analisar_frequencia(argv[1], &c->frequencia) < 0) {
            return SAIDA_USO;
        }
        i = 2;
    }
    for (; i < argc; i++) {
        const char *a = argv[i];
        const char **destino = NULL;
        if (strcmp(a, "--blocos") == 0) {
            destino = &texto_blocos;
        } else if (strcmp(a, "--duracao") == 0) {
            destino = &texto_duracao;
        } else if (strcmp(a, "--amostras-por-bloco") == 0) {
            destino = &texto_bloco;
        } else if (strcmp(a, "-o") == 0 || strcmp(a, "--saida") == 0) {
            destino = &c->arquivo;
        } else if (strcmp(a, "-t") == 0 || strcmp(a, "--titulo") == 0) {
            destino = &c->titulo;
        } else if (strcmp(a, "-d") == 0 || strcmp(a, "--descricao") == 0) {
            destino = &c->descricao;
        } else if (strcmp(a, "--grandeza") == 0) {
            destino = &texto_grandeza;
        } else if (strcmp(a, "--sonda") == 0) {
            destino = &texto_sonda;
        } else if (strcmp(a, "--ganho") == 0) {
            destino = &texto_ganho;
        } else if (strcmp(a, "--faixa-adc") == 0) {
            destino = &texto_faixa;
        } else if (strcmp(a, "--atraso-cs") == 0) {
            destino = &texto_atraso;
        } else if (strcmp(a, "--spi") == 0) {
            destino = &texto_spi;
        } else if (strcmp(a, "--forcar-taxa") == 0) {
            c->forcar_taxa = 1;
        } else if (strcmp(a, "--sem-fila") == 0) {
            c->sem_fila = 1;
        } else if (strcmp(a, "--esperar-no-maximo") == 0) {
            destino = &texto_espera;
        } else if (strcmp(a, "-v") == 0 || strcmp(a, "--verbose") == 0 || strcmp(a, "--verboso") == 0) {
            verboso = 1;
        } else if (strcmp(a, "--progresso-json") == 0) {
            progresso_json = 1;
        } else if (a[0] == '-') {
            erro("opção desconhecida '%s' (veja %s --help).", a, argv[0]);
            return SAIDA_USO;
        } else if (texto_canais == NULL) {
            texto_canais = a;
        } else {
            erro("argumento a mais: '%s' (os canais já são '%s'; a frequência vem antes deles).", a, texto_canais);
            return SAIDA_USO;
        }
        if (destino != NULL && (*destino = valor_da_opcao(argc, argv, &i)) == NULL) {
            return SAIDA_USO;
        }
    }

    if (texto_espera != NULL) {
        char *fim = NULL;
        errno = 0;
        double t = strtod(texto_espera, &fim);
        if (errno != 0 || fim == texto_espera || (*fim != '\0' && strcmp(fim, "s") != 0) || !isfinite(t) || t < 0.0) {
            erro("--esperar-no-maximo '%s': use os segundos (ex.: 30 ou 30s).", texto_espera);
            return SAIDA_USO;
        }
        c->espera_maxima_s = t;
    }
    if (texto_canais != NULL) {
        c->num_canais = analisar_lista_canais(texto_canais, c->canais);
        if (c->num_canais < 0) {
            return SAIDA_USO;
        }
    } else {
        c->num_canais = 1;
        c->canais[0] = CANAL_PADRAO;
    }
    memset(c->grandezas, GRANDEZA_NAO_USADA, sizeof(c->grandezas));
    memset(c->faixas, FAIXA_ADC_NAO_USADA, sizeof(c->faixas));
    for (int k = 0; k < c->num_canais; k++) {
        c->grandezas[k] = GRANDEZA_PADRAO;
        c->faixas[k] = FAIXA_ADC_PADRAO;
        c->mascara |= 1u << c->canais[k];
    }
    if ((texto_grandeza && analisar_lista_grandezas(texto_grandeza, c->canais, c->num_canais, c->grandezas) < 0) ||
        (texto_sonda && analisar_lista_sondas(texto_sonda, c->canais, c->num_canais, c->sondas) < 0) ||
        (texto_faixa && analisar_lista_faixas(texto_faixa, c->canais, c->num_canais, c->faixas) < 0) ||
        (texto_ganho && analisar_lista_ganhos(texto_ganho, c->canais, c->num_canais, c->ganhos) < 0)) {
        return SAIDA_USO;
    }
    for (int k = 0; k < c->num_canais; k++) {
        c->range_sel |= ((uint32_t)c->faixas[k] & 0xFu) << (4 * c->canais[k]);
    }

    c->atrasos_cs[0] = ATRASO_CS_SETUP_PADRAO;
    c->atrasos_cs[1] = ATRASO_CS_HOLD_PADRAO;
    c->atrasos_cs[2] = ATRASO_CS_ALTO_PADRAO;
    if (texto_atraso && analisar_atrasos_cs(texto_atraso, c->atrasos_cs) < 0) {
        return SAIDA_USO;
    }
    c->modo_spi = MODO_SPI_RAPIDO_B;
    if (texto_spi) {
        int modo = analisar_modo_spi(texto_spi);
        if (modo < 0) {
            return SAIDA_USO;
        }
        c->modo_spi = (uint32_t)modo;
    }
    if (conferir_teto_da_taxa(c->frequencia, c->modo_spi, c->atrasos_cs, c->forcar_taxa) < 0) {
        return SAIDA_USO;
    }
    c->ticks = PRU_CLOCK_HZ / c->frequencia;

    if (texto_blocos && texto_duracao) {
        erro("--blocos e --duracao não podem ser usados juntos.");
        return SAIDA_USO;
    }
    c->blocos = BLOCOS_PADRAO;
    if (texto_blocos) {
        char *fim;
        long long valor = strtoll(texto_blocos, &fim, 10);
        if (fim == texto_blocos || *fim != '\0' || valor < 0) {
            erro("--blocos '%s': use um inteiro >= 0 (0 = até Ctrl+C).", texto_blocos);
            return SAIDA_USO;
        }
        c->blocos = (unsigned long long)valor;
    } else if (texto_duracao) {
        c->duracao_pedida = analisar_duracao_em_segundos(texto_duracao);
        if (c->duracao_pedida < 0.0) {
            return SAIDA_USO;
        }
    }
    if (analisar_amostras_por_bloco(texto_bloco, c) < 0) {
        return SAIDA_USO;
    }
    if (texto_duracao) {
        c->blocos = calcular_blocos_para_duracao(c->duracao_pedida, c->frequencia, c->amostras_por_bloco);
    }

    // Texto longo demais é recusado, não truncado: cortar UTF-8 num limite de bytes pode partir um caractere.
    if (c->titulo && strlen(c->titulo) > CABECALHO_TITULO_TAMANHO - 1u) {
        erro("--titulo tem %zu bytes; o limite é %u.", strlen(c->titulo), CABECALHO_TITULO_TAMANHO - 1u);
        return SAIDA_USO;
    }
    if (c->descricao && strlen(c->descricao) > CABECALHO_DESCRICAO_TAMANHO - 1u) {
        erro("--descricao tem %zu bytes; o limite é %u.", strlen(c->descricao), CABECALHO_DESCRICAO_TAMANHO - 1u);
        return SAIDA_USO;
    }
    if (c->arquivo != NULL && c->arquivo[0] == '\0') {
        erro("nome de arquivo vazio em -o.");
        return SAIDA_USO;
    }
    if (c->arquivo == NULL) {
        gerar_nome_arquivo_automatico(c->instante, c->arquivo_automatico, sizeof(c->arquivo_automatico));
        c->arquivo = c->arquivo_automatico;
    }
    c->continua = strcmp(c->arquivo, "-") == 0;
    if (c->continua && isatty(STDOUT_FILENO)) {
        erro("-o - escreve a captura (binária) no stdout, e ele é um terminal: mande-a para um pipe ou um arquivo "
             "(ler_adc -o - | ...), ou use -o ARQUIVO.");
        return SAIDA_USO;
    }
    return SAIDA_OK;
}

// =====================================================================================================================
// Placa: memória reservada, pinos da PRU, reinício da PRU
// =====================================================================================================================

// Os buffers ficam nos últimos 16 MB da DDR, fora do Linux só com 'mem=496M' no /boot/uEnv.txt: sem isso, o Linux e a
// PRU escreveriam na mesma memória, em silêncio. Confere no /proc/iomem (``caminho``; os testes passam outro) que
// nenhuma "System RAM" cobre [inicio, fim). Sem root o arquivo mostra só zeros: avisa e segue. Devolve -1 no conflito.
static int conferir_ddr_reservada(const char *caminho, unsigned long long inicio, unsigned long long fim) {
    FILE *iomem = fopen(caminho, "r");
    if (iomem == NULL) {
        aviso("não deu para ler %s (%s): a reserva da DDR para a PRU não foi conferida.", caminho, strerror(errno));
        return 0;
    }
    char linha[256];
    int enderecos_visiveis = 0, conflito = 0;
    while (fgets(linha, sizeof(linha), iomem) != NULL) {
        unsigned long long a, b;
        char nome[200];
        if (linha[0] == ' ' || sscanf(linha, "%llx-%llx : %199[^\n]", &a, &b, nome) != 3) {
            continue;                       // só o nível de cima; as sub-faixas vêm indentadas
        }
        enderecos_visiveis |= (a != 0 || b != 0);
        if (strcmp(nome, "System RAM") == 0 && a < fim && b >= inicio) {
            erro("a memória dos buffers da PRU (0x%llX-0x%llX) é RAM do Linux (/proc/iomem: %llX-%llX : System RAM): a "
                 "PRU escreveria por cima do sistema. Ponha 'mem=496M' na linha cmdline= do /boot/uEnv.txt e reinicie "
                 "a placa.", inicio, fim - 1, a, b);
            conflito = 1;
        }
    }
    fclose(iomem);
    if (!enderecos_visiveis) {
        aviso("o /proc/iomem não mostra endereços (rode com sudo): a reserva da DDR não foi conferida.");
        return 0;
    }
    return conflito ? -1 : 0;
}

// Os pinos do SPI na PRU0 (os mesmos do setup.sh; tests/firmware/test_ler_adc_host.py confere). O config-pin não sobrevive a um
// reinício da placa: sem ele, a PRU chaveia pinos desligados e lê o SDO parado em 0 (uma captura toda zerada que passa
// em todas as outras checagens).
struct pino_pru {
    const char *pino;
    const char *modo;
    const char *sinal;
};
static const struct pino_pru PINOS_PRU[] = {
    {"P9_31", "pruout", "SCLK"},
    {"P9_29", "pruout", "SDI"},
    {"P9_30", "pruin", "SDO"},
    {"P9_28", "pruout", "CS"},
};
#define NUM_PINOS_PRU (sizeof(PINOS_PRU) / sizeof(PINOS_PRU[0]))

static void caminho_do_pino(const char *base, const char *pino, char *caminho, size_t tamanho) {
    snprintf(caminho, tamanho, "%s/ocp:%s_pinmux/state", base, pino);
}

static int ler_modo_do_pino(const char *base, const char *pino, char *modo, size_t tamanho) {
    char caminho[256];
    caminho_do_pino(base, pino, caminho, sizeof(caminho));
    FILE *f = fopen(caminho, "r");
    if (f == NULL) {
        return -1;
    }
    if (fgets(modo, (int)tamanho, f) == NULL) {
        modo[0] = '\0';
    }
    fclose(f);
    modo[strcspn(modo, " \t\r\n")] = '\0';
    return 0;
}

// Escreve o modo como o config-pin (echo MODO > state). O sysfs só acusa um modo inválido no fclose.
static int escrever_modo_do_pino(const char *base, const char *pino, const char *modo) {
    char caminho[256];
    caminho_do_pino(base, pino, caminho, sizeof(caminho));
    FILE *f = fopen(caminho, "w");
    if (f == NULL) {
        return -1;
    }
    int falhou = fprintf(f, "%s\n", modo) < 0;
    return (fclose(f) != 0 || falhou) ? -1 : 0;
}

// Confere o modo de cada pino do SPI e, se a placa reiniciou (ou alguém mexeu), põe de volta o da PRU. Devolve 0 com
// os pinos certos, 1 se não deu para conferir (imagem sem o pinmux do config-pin: só avisa) e -1 se não deu para
// configurar (erro impresso).
static int preparar_pinos_da_pru(const char *base) {
    char modos[NUM_PINOS_PRU][32];
    for (size_t i = 0; i < NUM_PINOS_PRU; i++) {
        if (ler_modo_do_pino(base, PINOS_PRU[i].pino, modos[i], sizeof(modos[i])) != 0) {
            aviso("não deu para conferir os pinos da PRU (%s/ocp:%s_pinmux/state: %s). Se a captura sair zerada, rode "
                  "sudo ./setup.sh.", base, PINOS_PRU[i].pino, strerror(errno));
            return 1;
        }
    }
    char errados[256] = "";
    size_t usado = 0;
    for (size_t i = 0; i < NUM_PINOS_PRU; i++) {
        if (strcmp(modos[i], PINOS_PRU[i].modo) != 0 && usado < sizeof(errados)) {
            usado += (size_t)snprintf(errados + usado, sizeof(errados) - usado, "%s%s (%s) em '%s'",
                                      usado ? ", " : "", PINOS_PRU[i].pino, PINOS_PRU[i].sinal,
                                      modos[i][0] ? modos[i] : "?");
        }
    }
    if (usado == 0) {
        detalhe("pinos da PRU no modo do SPI (P9_28 a P9_31)");
        return 0;
    }
    aviso("os pinos da PRU não estavam no modo do SPI: %s. A placa foi reiniciada? Configurando agora, como o "
          "config-pin do setup.sh.", errados);
    for (size_t i = 0; i < NUM_PINOS_PRU; i++) {
        if (strcmp(modos[i], PINOS_PRU[i].modo) == 0) {
            continue;
        }
        char lido[32] = "";
        errno = 0;
        if (escrever_modo_do_pino(base, PINOS_PRU[i].pino, PINOS_PRU[i].modo) != 0 ||
            ler_modo_do_pino(base, PINOS_PRU[i].pino, lido, sizeof(lido)) != 0 || strcmp(lido, PINOS_PRU[i].modo) != 0) {
            erro("não deu para pôr o %s em '%s' (%s): rode sudo ./setup.sh e confira o overlay da PRU no "
                 "/boot/uEnv.txt.", PINOS_PRU[i].pino, PINOS_PRU[i].modo, errno ? strerror(errno) : "modo não aceito");
            return -1;
        }
    }
    feito("pinos da PRU configurados (P9_28 a P9_31)");
    return 0;
}

static int escrever_estado_remoteproc(const char *comando) {
    int fd = open(REMOTEPROC_PRU0_ESTADO, O_WRONLY);
    if (fd < 0) {
        return -1;
    }
    size_t tamanho = strlen(comando);
    ssize_t escrito = write(fd, comando, tamanho);
    close(fd);
    return (escrito == (ssize_t)tamanho) ? 0 : -1;
}

// A PRU lê a configuração uma vez por boot (espera_configuracao em spi_core.asm) e depois só amostra: sem reiniciá-la a
// cada captura, os canais e a faixa da captura anterior continuariam valendo. Com a PRU parada, zera config_ready e
// marca versao_protocolo_pru; depois do start, espera o pru_main.c trocar a marca por 0 ("pronta, esperando a
// configuração") antes de o ARM escrevê-la.
static int reiniciar_pru_antes_da_captura(volatile struct shared_control *ctrl) {
    escrever_estado_remoteproc("stop");     // falha se ela já estava parada: não é erro
    usleep(50000);

    ctrl->config_ready = 0;
    ctrl->versao_protocolo_pru = PRU_AINDA_NAO_INICIOU;

    if (escrever_estado_remoteproc("start") != 0) {
        erro("não deu para ligar a PRU por %s: rode sudo ./setup.sh para carregar o firmware (em algumas imagens a "
             "PRU0 é o remoteproc0).", REMOTEPROC_PRU0_ESTADO);
        return -1;
    }
    for (int espera_ms = 0; espera_ms < 500 && ctrl->versao_protocolo_pru != 0; espera_ms++) {
        usleep(1000);
    }
    if (ctrl->versao_protocolo_pru != 0) {
        erro("a PRU não ficou pronta em 500 ms (versao_protocolo_pru = 0x%08X). O fw_pru.out carregado é anterior a "
             "23/10/2026 ou a PRU não iniciou: recompile e recarregue os dois com sudo ./setup.sh.",
             ctrl->versao_protocolo_pru);
        escrever_estado_remoteproc("stop");
        return -1;
    }
    return 0;
}

// A RAM compartilhada da PRU e os dois buffers da DDR, mapeados pelo /dev/mem (a captura e o verificar).
struct placa {
    int mem_fd;
    void *ctrl_map;
    void *ddr_map;
    size_t bytes_por_buffer;
    volatile struct shared_control *ctrl;
};

// Confere a PRU0 no remoteproc, a reserva da DDR e os pinos da PRU e mapeia a RAM compartilhada e os buffers. 0, ou -1
// com o erro impresso.
static int abrir_placa(struct placa *p) {
    // Sem o driver da PRU, o PRU-ICSS fica sem clock, e a primeira escrita na RAM dela pelo /dev/mem derruba o processo
    // com SIGBUS (o código 135, sem mensagem). Acontece logo depois de ligar: na placa de verdade, o driver aparece
    // perto de 70 s depois do boot (19/11/2026), e o SSH já responde antes disso.
    if (access(REMOTEPROC_PRU0_ESTADO, F_OK) != 0) {
        erro("a PRU0 ainda não está no remoteproc (%s não existe): a placa está terminando o boot (o driver da PRU "
             "aparece perto de 70 s depois de ligar: espere e tente de novo) ou o overlay da PRU não está carregado "
             "(o uboot_overlay_pru do /boot/uEnv.txt).", REMOTEPROC_PRU0_ESTADO);
        return -1;
    }
    p->bytes_por_buffer = (size_t)SAMPLES_PER_BUFFER * sizeof(uint16_t);
    unsigned long long fim_ddr = (unsigned long long)DDR_RESERVED_PHYS + p->bytes_por_buffer * BUFFERS_PING_PONG;
    if (conferir_ddr_reservada(CAMINHO_IOMEM, DDR_RESERVED_PHYS, fim_ddr) != 0) {
        return -1;
    }
    detalhe("DDR dos buffers fora do Linux (0x%X-0x%llX)", DDR_RESERVED_PHYS, fim_ddr - 1);
    if (preparar_pinos_da_pru(BASE_PINMUX) < 0) {
        return -1;
    }
    p->mem_fd = open(CAMINHO_DEV_MEM, O_RDWR | O_SYNC);
    if (p->mem_fd < 0) {
        erro("não deu para abrir %s: %s.", CAMINHO_DEV_MEM, strerror(errno));
        return -1;
    }
    p->ctrl_map = mmap(0, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, p->mem_fd, PRU_SHARED_RAM_PHYS);
    if (p->ctrl_map == MAP_FAILED) {
        erro("não deu para mapear a RAM compartilhada da PRU: %s.", strerror(errno));
        close(p->mem_fd);
        return -1;
    }
    p->ctrl = (volatile struct shared_control *)p->ctrl_map;
    p->ddr_map = mmap(0, p->bytes_por_buffer * BUFFERS_PING_PONG, PROT_READ, MAP_SHARED, p->mem_fd, DDR_RESERVED_PHYS);
    if (p->ddr_map == MAP_FAILED) {
        erro("não deu para mapear a DDR reservada: %s.", strerror(errno));
        munmap(p->ctrl_map, 4096);
        close(p->mem_fd);
        return -1;
    }
    return 0;
}

static void fechar_placa(struct placa *p) {
    munmap(p->ddr_map, p->bytes_por_buffer * BUFFERS_PING_PONG);
    munmap(p->ctrl_map, 4096);
    close(p->mem_fd);
}

// A configuração de uma captura na RAM compartilhada, com a PRU já reiniciada (reiniciar_pru_antes_da_captura). Ela
// só a lê depois do config_ready = 1, que fica com quem chama (a captura marca o instante da largada logo antes).
// bytes_por_buffer: o espaço de cada buffer na DDR (o máximo, sempre); amostras_por_buffer: quanto dele a PRU enche
// antes de trocar (o bloco desta captura, desde 05/12/2026).
static void escrever_configuracao_da_pru(volatile struct shared_control *ctrl, size_t bytes_por_buffer, uint32_t ticks,
                                         uint32_t mascara, uint32_t range_sel, const uint32_t atrasos_cs[3],
                                         uint32_t modo_spi, uint32_t amostras_por_buffer) {
    ctrl->buffer_0_addr = DDR_RESERVED_PHYS;
    ctrl->buffer_1_addr = DDR_RESERVED_PHYS + (uint32_t)bytes_por_buffer;
    ctrl->amostras_por_buffer = amostras_por_buffer;
    ctrl->buffer_0_ready = 0;
    ctrl->buffer_1_ready = 0;
    ctrl->sample_period_ticks = ticks;
    ctrl->auto_seq_mask = mascara;
    ctrl->range_sel = range_sel;
    ctrl->amostras_atrasadas = 0;
    ctrl->buffers_sobrescritos = 0;
    ctrl->quadros_preambulo_ruim = 0;
    ctrl->atraso_cs_setup = atrasos_cs[0];
    ctrl->atraso_cs_hold = atrasos_cs[1];
    ctrl->atraso_cs_alto = atrasos_cs[2];
    ctrl->modo_spi = modo_spi;
    ctrl->divergencias_fase_a = 0;
    ctrl->divergencias_fase_c = 0;
    ctrl->folga_minima_ciclos = 0;
    ctrl->atraso_maximo_ciclos = 0;
    ctrl->ciclos_rebase = 0;
}

// Depois do config_ready = 1: a PRU escreve a versão do protocolo depois de configurar o ADS8688 e de esperá-lo
// acomodar (~2 ms). Outro valor = o fw_pru.out carregado não é o deste ler_adc (o 'make' foi feito, mas a PRU não
// recebeu o firmware novo, ou o contrário). 0, ou -1 com o erro impresso (quem chama para a PRU).
static int esperar_protocolo_da_pru(volatile struct shared_control *ctrl) {
    for (int espera_ms = 0; espera_ms < 500 && ctrl->versao_protocolo_pru == 0; espera_ms++) {
        usleep(1000);
    }
    if (ctrl->versao_protocolo_pru != VERSAO_PROTOCOLO_PRU) {
        erro("o firmware da PRU não é o deste ler_adc (protocolo %u; este espera %u): recompile e recarregue os dois "
             "com sudo ./setup.sh.", ctrl->versao_protocolo_pru, VERSAO_PROTOCOLO_PRU);
        return -1;
    }
    return 0;
}

// Saída com erro depois de a PRU ser ligada: para a PRU (senão ela seguiria escrevendo na DDR até a próxima captura),
// fecha o arquivo, se aberto, e desfaz os mapeamentos.
static int abortar_captura(FILE *arquivo, void *ddr_map, size_t bytes_ddr, void *ctrl_map, int mem_fd) {
    escrever_estado_remoteproc("stop");
    if (arquivo != NULL) {
        fclose(arquivo);
    }
    munmap(ddr_map, bytes_ddr);
    munmap(ctrl_map, 4096);
    close(mem_fd);
    return SAIDA_ERRO;
}

// 1 se as n amostras são todas iguais: o ADC não respondeu (SDO parado) ou a entrada está saturada.
static int amostras_todas_iguais(const volatile uint16_t *amostras, size_t n) {
    for (size_t i = 1; i < n; i++) {
        if (amostras[i] != amostras[0]) {
            return 0;
        }
    }
    return 1;
}

// =====================================================================================================================
// Captura
// =====================================================================================================================

static volatile sig_atomic_t manter_execucao = 1;
static volatile sig_atomic_t sinal_recebido = 0;

// SIGINT (Ctrl+C), SIGTERM e SIGHUP (o ssh caiu): o laço sai entre dois blocos e o cabeçalho final é reescrito.
static void lidar_interrupcao(int sinal) {
    sinal_recebido = sinal;
    manter_execucao = 0;
}

// [11/11/2026] Um SIGHUP que já chega IGNORADO continua ignorado, como manda o costume (nohup): é assim que o
// coletar.sh ('trap "" HUP') pede que a captura em curso termine mesmo se a conexão cair. Até aqui o ler_adc instalava
// o seu tratador por cima, a queda do ssh cortava a captura no bloco seguinte e ela saía com o código 0, como se
// estivesse inteira.
static void instalar_sinais(void) {
    signal(SIGINT, lidar_interrupcao);
    signal(SIGTERM, lidar_interrupcao);
    if (signal(SIGHUP, lidar_interrupcao) == SIG_IGN) {
        signal(SIGHUP, SIG_IGN);
    }
    signal(SIGPIPE, SIG_IGN);       // um '| tee' que morreu com o ssh não pode matar o ler_adc antes do cabeçalho final
}

static double segundos_monotonicos(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec + (double)t.tv_nsec * 1e-9;
}

// =====================================================================================================================
// Uma captura por vez (AQ-01 do docs/master-plan.md; a F16 do docs/improvement-proposals.md)
// =====================================================================================================================
// Em 12/11/2026, dois ler_adc na mesma PRU gravaram blocos um do outro, com "Captura concluída". Cada um reinicia e
// reconfigura a PRU e lê as mesmas flags de buffer pronto. A trava é um flock em CAMINHO_DA_TRAVA, pego antes de tocar
// na PRU e solto pelo sistema quando o processo acaba (também num kill -9 ou numa queda: não sobra trava velha). Dentro
// do arquivo, quem a tem: o pid, o arquivo e o instante, para a mensagem de quem espera e para a interface.

static void progresso(const char *evento, const char *formato, ...);     // mais abaixo, com os outros eventos

// "pid 1234, X.bin, desde 02:27:07", de quem está com a trava (o que o arquivo dela diz).
static void descrever_o_dono_da_trava(int fd, char *texto, size_t tamanho) {
    char bruto[512] = "";
    ssize_t n = pread(fd, bruto, sizeof(bruto) - 1u, 0);
    bruto[n > 0 ? n : 0] = '\0';
    long pid = 0;
    long long desde = 0;
    char arquivo[256] = "";
    for (char *linha = strtok(bruto, "\n"); linha != NULL; linha = strtok(NULL, "\n")) {
        if (strncmp(linha, "pid=", 4) == 0) {
            pid = strtol(linha + 4, NULL, 10);
        } else if (strncmp(linha, "desde=", 6) == 0) {
            desde = strtoll(linha + 6, NULL, 10);
        } else if (strncmp(linha, "arquivo=", 8) == 0) {
            const char *nome = strrchr(linha + 8, '/');
            snprintf(arquivo, sizeof(arquivo), "%s", nome != NULL ? nome + 1 : linha + 8);
        }
    }
    char hora[16] = "?";
    time_t instante = (time_t)desde;
    struct tm local;
    if (desde > 0 && localtime_r(&instante, &local) != NULL) {
        strftime(hora, sizeof(hora), "%H:%M:%S", &local);
    }
    if (pid > 0) {
        snprintf(texto, tamanho, "pid %ld, %s, desde %s", pid, arquivo[0] ? arquivo : "?", hora);
    } else {
        snprintf(texto, tamanho, "o dono não se identificou");
    }
}

// Pega a trava (esperando na fila, por padrão) e devolve o descritor, que fica aberto até o fim do processo; -1 sem a
// trava, com *codigo dizendo se a captura segue (SAIDA_OK: o arquivo da trava não abriu, e ela segue com um aviso) ou
// para (SAIDA_OCUPADA, SAIDA_INTERROMPIDA). "o_que" é o arquivo da captura, gravado para quem esperar.
static int pegar_a_trava(int sem_fila, double espera_maxima_s, const char *o_que, int *codigo) {
    *codigo = SAIDA_OK;
    int fd = open(CAMINHO_DA_TRAVA, O_RDWR | O_CREAT | O_CLOEXEC, 0644);
    if (fd < 0) {
        aviso("não deu para abrir a trava '%s' (%s): a captura segue sem ela, e outra ao mesmo tempo misturaria os "
              "blocos das duas.", CAMINHO_DA_TRAVA, strerror(errno));
        return -1;
    }
    if (flock(fd, LOCK_EX | LOCK_NB) != 0) {
        if (errno != EWOULDBLOCK) {
            aviso("a trava '%s' não funcionou (%s): a captura segue sem ela.", CAMINHO_DA_TRAVA, strerror(errno));
            close(fd);
            return -1;
        }
        char dono[320];
        descrever_o_dono_da_trava(fd, dono, sizeof(dono));
        if (sem_fila) {
            erro("outra captura está com a PRU (%s): com o --sem-fila, esta não espera.", dono);
            progresso("fim", ",\"codigo\":%d,\"motivo\":\"ocupada\"", SAIDA_OCUPADA);
            close(fd);
            *codigo = SAIDA_OCUPADA;
            return -1;
        }
        if (espera_maxima_s >= 0.0) {
            aviso("outra captura em andamento (%s): esperando ela terminar, no máximo %.0f s.", dono, espera_maxima_s);
        } else {
            aviso("outra captura em andamento (%s): esperando ela terminar (Ctrl+C desiste).", dono);
        }
        progresso("fila", ",\"espera_maxima_s\":%.1f", espera_maxima_s);
        double limite = espera_maxima_s >= 0.0 ? segundos_monotonicos() + espera_maxima_s : INFINITY;
        while (flock(fd, LOCK_EX | LOCK_NB) != 0) {
            if (errno != EWOULDBLOCK && errno != EINTR) {
                aviso("a trava '%s' não funcionou (%s): a captura segue sem ela.", CAMINHO_DA_TRAVA, strerror(errno));
                close(fd);
                return -1;
            }
            if (!manter_execucao) {
                erro("interrompida na fila: a PRU não foi tocada.");
                close(fd);
                *codigo = SAIDA_INTERROMPIDA;
                return -1;
            }
            if (segundos_monotonicos() >= limite) {
                erro("a outra captura não terminou em %.0f s (--esperar-no-maximo): esta desistiu.", espera_maxima_s);
                progresso("fim", ",\"codigo\":%d,\"motivo\":\"ocupada\"", SAIDA_OCUPADA);
                close(fd);
                *codigo = SAIDA_OCUPADA;
                return -1;
            }
            struct timespec passo = {0, 100 * 1000 * 1000};    // 100 ms: a fila não precisa de mais
            nanosleep(&passo, NULL);
        }
        detalhe("a outra captura terminou: a PRU é desta");
    }
    // Quem está com a trava, para quem chegar depois (e para a interface). O arquivo só muda com a trava na mão.
    char dono[512];
    int n = snprintf(dono, sizeof(dono), "pid=%ld\narquivo=%s\ndesde=%lld\n", (long)getpid(), o_que,
                     (long long)time(NULL));
    size_t tamanho = n < 0 ? 0u : (size_t)n < sizeof(dono) ? (size_t)n : sizeof(dono) - 1u;
    if (ftruncate(fd, 0) != 0 || pwrite(fd, dono, tamanho, 0) < 0) {
        detalhe("não deu para escrever quem está com a trava (%s)", strerror(errno));
    }
    return fd;
}

// =====================================================================================================================
// A saída contínua (-o -) e o progresso para programas (--progresso-json)
// =====================================================================================================================
// [16/11/2026] Na saída contínua a captura vai pelo stdout de quem chamou (o ssh do aplicativo, um pipe), e nenhum texto
// do ler_adc pode entrar nela. Em vez de cada printf escolher o seu destino, o fluxo segue numa cópia do fd 1 e o fd 1
// passa a ser o stderr: o que qualquer função imprimir no stdout vai para o stderr, e o fluxo só recebe o cabeçalho e
// os blocos. O fluxo: o cabeçalho provisório, os blocos à medida que ficam prontos e o cabeçalho final DEPOIS do
// último bloco (um pipe não volta ao começo); quem recebe põe o final no offset 0 e tira os 4096 bytes do fim, e o
// arquivo é o que o ler_adc gravaria no cartão.
//
// O fluxo é escrito direto no fd, sem o stdio, e sem bloquear: quem recebe pelo ssh e some sem aviso (o cabo USB que
// sai) não fecha o pipe, que só daria o EPIPE quando o TCP desistisse, uns 15 min depois. Até lá um write bloqueado
// não sai nem com o Ctrl+C (o glibc retoma a chamada), e a PRU segue sobrescrevendo os buffers. Aqui, sem nada andar
// por ESPERA_DA_SAIDA_S, quem recebia é dado por perdido, como no EPIPE (o código 6); com a parada pedida (o SIGINT
// do aplicativo que voltou depois da queda), bastam ESPERA_DA_SAIDA_PARANDO_S.
#ifndef ESPERA_DA_SAIDA_S
#define ESPERA_DA_SAIDA_S 10.0          // um enlace vivo esvazia o pipe sem parar: 2 MB levam ~0,4 s pelo USB
#endif
#define ESPERA_DA_SAIDA_PARANDO_S 2.0

static int flags_do_fluxo = 0;          // as do stdout de quem chamou, devolvidas no fim: o pipe é dele também

// Devolve o fd do fluxo, ou -1 com o errno.
static int abrir_saida_continua(void) {
    fflush(stdout);
    int fd = fcntl(STDOUT_FILENO, F_DUPFD_CLOEXEC, 3);
    if (fd < 0) {
        return -1;
    }
    int flags = fcntl(fd, F_GETFL);
    if (flags < 0 || dup2(STDERR_FILENO, STDOUT_FILENO) < 0 || fcntl(fd, F_SETFL, flags | O_NONBLOCK) < 0) {
        int erro_de_antes = errno;
        close(fd);
        errno = erro_de_antes;
        return -1;
    }
    flags_do_fluxo = flags;
    terminal_stdout = isatty(STDOUT_FILENO);
    cor_stdout = pode_usar_cor(STDOUT_FILENO);
    return fd;
}

static void fechar_saida_continua(int fd) {
    fcntl(fd, F_SETFL, flags_do_fluxo);
    close(fd);
}

// Manda tudo pelo fluxo. Devolve 0, ou -1 com o errno: EPIPE (quem recebia fechou), ETIMEDOUT (parou de receber: nada
// andou por ESPERA_DA_SAIDA_S) ou o erro do write.
static int enviar(int fd, const void *dados, size_t tamanho) {
    const uint8_t *resto = (const uint8_t *)dados;
    double ultimo_avanco = segundos_monotonicos();
    while (tamanho > 0) {
        ssize_t n = write(fd, resto, tamanho);
        if (n > 0) {
            resto += n;
            tamanho -= (size_t)n;
            ultimo_avanco = segundos_monotonicos();
            continue;
        }
        if (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR) {
            return -1;
        }
        double espera = manter_execucao ? ESPERA_DA_SAIDA_S : ESPERA_DA_SAIDA_PARANDO_S;
        double falta = ultimo_avanco + espera - segundos_monotonicos();
        if (falta <= 0.0) {
            errno = ETIMEDOUT;
            return -1;
        }
        // [05/12/2026] De 100 em 100 ms no máximo: quem envia é a thread de gravação, que não recebe o sinal (o poll
        // não volta com EINTR no Ctrl+C): é assim que ela vê o manter_execucao mudar e passa à espera curta.
        int espera_ms = (int)(1e3 * falta) + 1;
        struct pollfd saida = {.fd = fd, .events = POLLOUT, .revents = 0};
        if (poll(&saida, 1, espera_ms < 100 ? espera_ms : 100) < 0 && errno != EINTR) {
            return -1;
        }
    }
    return 0;
}

// A saída fechou ou parou de receber: quem recebia a captura se foi (o código 6, e não um erro de escrita).
static int saida_se_foi(int erro_da_escrita) {
    return erro_da_escrita == EPIPE || erro_da_escrita == ETIMEDOUT;
}

// --progresso-json: uma linha por evento no stderr ({"evento":"inicio"|"bloco"|"fim", ...}), escrita de uma vez (o
// stderr não tem buffer) e depois do texto pendente do stdout (na saída contínua os dois vão para o mesmo lugar). Só
// números, listas de números e palavras fixas: nada a escapar.
#define PROGRESSO_FORMATO 1u              // a versão das linhas: um campo novo não a muda; um que mude de sentido, sim
__attribute__((format(printf, 2, 3)))
static void progresso(const char *evento, const char *formato, ...) {
    if (!progresso_json) {
        return;
    }
    char linha[1024];
    int n = snprintf(linha, sizeof(linha), "{\"evento\":\"%s\",\"formato\":%u", evento, PROGRESSO_FORMATO);
    va_list args;
    va_start(args, formato);
    int resto = vsnprintf(linha + n, sizeof(linha) - (size_t)n - 2u, formato, args);
    va_end(args);
    if (resto < 0 || (size_t)(n + resto) >= sizeof(linha) - 2u) {
        return;                         // não cabe: nunca acontece com os campos de hoje, e meia linha não é JSON
    }
    memcpy(linha + n + resto, "}\n", 3);
    fflush(stdout);
    fputs(linha, stderr);
}

// Uma lista JSON de números ("[1,0]"), em texto, para os campos de progresso().
static const char *lista_json(char *texto, size_t tamanho, const unsigned long long *valores, int n) {
    size_t usado = (size_t)snprintf(texto, tamanho, "[");
    for (int k = 0; k < n && usado < tamanho; k++) {
        usado += (size_t)snprintf(texto + usado, tamanho - usado, "%s%llu", k ? "," : "", valores[k]);
    }
    if (usado < tamanho) {
        snprintf(texto + usado, tamanho - usado, "]");
    }
    return texto;
}

// Os contadores que a PRU publica depois de cada troca de buffer (memoria_pru.h).
struct contadores_integridade {
    uint32_t amostras_atrasadas;
    uint32_t buffers_sobrescritos;
    uint32_t quadros_preambulo_ruim;
    uint32_t folga_minima_ciclos;
    uint32_t atraso_maximo_ciclos;
    uint32_t divergencias_fase_a;
    uint32_t divergencias_fase_c;
};

static struct contadores_integridade ler_contadores_integridade(volatile struct shared_control *ctrl) {
    struct contadores_integridade c = {
        ctrl->amostras_atrasadas, ctrl->buffers_sobrescritos, ctrl->quadros_preambulo_ruim,
        ctrl->folga_minima_ciclos, ctrl->atraso_maximo_ciclos, ctrl->divergencias_fase_a, ctrl->divergencias_fase_c
    };
    return c;
}

// Avisa do que aumentou desde a última leitura e guarda a nova.
static void conferir_integridade(const struct contadores_integridade *agora, struct contadores_integridade *vistos) {
    if (agora->buffers_sobrescritos > vistos->buffers_sobrescritos) {
        erro("%u buffer(s) reescrito(s) pela PRU antes de gravado(s): há amostras PERDIDAS (o ARM atrasou: disco lento "
             "ou sistema ocupado).", agora->buffers_sobrescritos - vistos->buffers_sobrescritos);
    }
    if (agora->amostras_atrasadas > vistos->amostras_atrasadas) {
        aviso("%u amostra(s) fora da grade (até %u ciclos de 5 ns): a PRU não acompanhou a taxa; o período entre elas "
              "não é o do cabeçalho.", agora->amostras_atrasadas - vistos->amostras_atrasadas,
              agora->atraso_maximo_ciclos);
    }
    if (agora->quadros_preambulo_ruim > vistos->quadros_preambulo_ruim) {
        aviso("%u quadro(s) SPI com ruído no SDO: confira a ligação ADC <-> BeagleBone; essas amostras são suspeitas.",
              agora->quadros_preambulo_ruim - vistos->quadros_preambulo_ruim);
    }
    *vistos = *agora;
}

#define LARGURA_BARRA 24

static void mostrar_progresso(unsigned long long feitos, unsigned long long total, double segundos_por_bloco) {
    if (!terminal_stdout || progresso_json) {
        return;
    }
    printf("\r\033[K  %sCapturando%s  ", ansi(stdout, NEGRITO), fim_ansi(stdout));
    if (total > 0) {
        unsigned long long cheios = feitos * LARGURA_BARRA / total;
        fputs(ansi(stdout, CIANO), stdout);
        for (unsigned long long k = 0; k < LARGURA_BARRA; k++) {
            fputs(k < cheios ? "█" : "░", stdout);
        }
        printf("%s  %llu/%llu %s · %.1f de %.1f s", fim_ansi(stdout), feitos, total, plural(total, "bloco", "blocos"),
               (double)feitos * segundos_por_bloco, (double)total * segundos_por_bloco);
    } else {
        printf("%llu %s · %.1f s %s(Ctrl+C para parar e salvar)%s", feitos, plural(feitos, "bloco", "blocos"),
               (double)feitos * segundos_por_bloco, ansi(stdout, FRACO), fim_ansi(stdout));
    }
    fflush(stdout);
    progresso_ativo = 1;
}

// =====================================================================================================================
// O sistema, a placa e o disco (cabeçalho v8)
// =====================================================================================================================
// Lidos uma vez, antes de a PRU começar: o que explica uma captura depois (qual imagem e kernel; qual placa, porque o
// erro do cristal, e da taxa, é de cada uma; se a data do cabeçalho é confiável; quanto disco havia). O que não der
// para ler fica vazio ou VALOR_DESCONHECIDO: nada aqui impede uma captura.

#ifndef SI_LOAD_SHIFT
#define SI_LOAD_SHIFT 16                // a escala de sysinfo.loads (linux/sysinfo.h)
#endif

struct sistema {
    char sistema_operacional[CABECALHO_SISTEMA_TAMANHO];
    char kernel[CABECALHO_KERNEL_TAMANHO];
    char hostname[CABECALHO_HOSTNAME_TAMANHO];            // [v9]
    char placa[CABECALHO_PLACA_TAMANHO];
    uint32_t relogio_sincronizado;
    uint32_t uptime_s;
    uint32_t carga_1min_milesimos;
    uint32_t memoria_disponivel_kib;
    uint32_t disco_programa_total_kib;
    uint32_t disco_programa_livre_kib;
};

// Copia até n bytes de 'origem' (para no '\0' ou no fim da linha), com '?' no que não é ASCII imprimível e sem os
// espaços do fim: o texto vai para um campo de tamanho fixo do cabeçalho.
static void copiar_texto(char *destino, size_t tamanho, const char *origem, size_t n) {
    size_t k = 0;
    for (size_t i = 0; i < n && origem[i] != '\0' && origem[i] != '\n' && k + 1 < tamanho; i++) {
        unsigned char ch = (unsigned char)origem[i];
        destino[k++] = (ch >= 0x20 && ch < 0x7F) ? (char)ch : '?';
    }
    while (k > 0 && destino[k - 1] == ' ') {
        k--;
    }
    destino[k] = '\0';
}

// A imagem da BeagleBone (a 1ª linha do /etc/dogtag, ex.: "BeagleBoard.org Debian Bullseye IoT Image 2023-09-02") ou,
// sem ela, o PRETTY_NAME do /etc/os-release.
static void ler_sistema_operacional(const char *dogtag, const char *os_release, char *destino, size_t tamanho) {
    char linha[256];
    destino[0] = '\0';
    FILE *f = fopen(dogtag, "r");
    if (f != NULL) {
        if (fgets(linha, sizeof(linha), f) != NULL) {
            copiar_texto(destino, tamanho, linha, sizeof(linha));
        }
        fclose(f);
        if (destino[0] != '\0') {
            return;
        }
    }
    f = fopen(os_release, "r");
    if (f == NULL) {
        return;
    }
    while (fgets(linha, sizeof(linha), f) != NULL) {
        if (strncmp(linha, "PRETTY_NAME=", 12) == 0) {
            const char *valor = linha + 12 + (linha[12] == '"');
            copiar_texto(destino, tamanho, valor, strcspn(valor, "\"\n"));
            break;
        }
    }
    fclose(f);
}

// A EEPROM da placa (AM335x): 0xAA 0x55 0x33 0xEE, o nome (8 bytes; "A335BNLT" é a Black), a revisão (4) e o nº de
// série (12), como "A335BNLT 00C0 3714BBBK1234". Sem ela, o modelo pelo device tree.
static void ler_placa(const char *const eeproms[], size_t n_eeproms, const char *modelo, char *destino,
                      size_t tamanho) {
    char texto[64];
    destino[0] = '\0';
    for (size_t i = 0; i < n_eeproms; i++) {
        unsigned char e[28];
        FILE *f = fopen(eeproms[i], "rb");
        if (f == NULL) {
            continue;
        }
        size_t lidos = fread(e, 1, sizeof(e), f);
        fclose(f);
        if (lidos == sizeof(e) && e[0] == 0xAA && e[1] == 0x55 && e[2] == 0x33 && e[3] == 0xEE) {
            snprintf(texto, sizeof(texto), "%.8s %.4s %.12s", (const char *)e + 4, (const char *)e + 12,
                     (const char *)e + 16);
            copiar_texto(destino, tamanho, texto, sizeof(texto));
            return;
        }
    }
    FILE *f = fopen(modelo, "r");
    if (f != NULL) {
        size_t lidos = fread(texto, 1, sizeof(texto) - 1, f);
        texto[lidos] = '\0';
        fclose(f);
        copiar_texto(destino, tamanho, texto, sizeof(texto));
    }
}

// 1 = o relógio do sistema está sincronizado (NTP) e a data do cabeçalho vale; 0 = não. A BeagleBone não tem RTC com
// bateria: sem rede, a data pode estar errada.
static uint32_t relogio_sincronizado(void) {
    struct timex t;
    memset(&t, 0, sizeof(t));           // modes = 0: só lê
    int estado = adjtimex(&t);
    if (estado < 0) {
        return VALOR_DESCONHECIDO;
    }
    return (estado == TIME_ERROR || (t.status & STA_UNSYNC)) ? 0u : 1u;
}

static uint32_t memoria_disponivel_kib(const char *meminfo) {
    uint32_t kib = VALOR_DESCONHECIDO;
    FILE *f = fopen(meminfo, "r");
    if (f == NULL) {
        return kib;
    }
    char linha[128];
    unsigned long valor;
    while (fgets(linha, sizeof(linha), f) != NULL) {
        if (sscanf(linha, "MemAvailable: %lu kB", &valor) == 1) {
            kib = valor >= VALOR_DESCONHECIDO ? VALOR_DESCONHECIDO - 1u : (uint32_t)valor;
            break;
        }
    }
    fclose(f);
    return kib;
}

// Total e livre (o livre do df: o que um usuário comum ainda pode gravar) de um sistema de arquivos, em KiB. 'ok' é o
// retorno do statvfs/fstatvfs: sem ele, os dois ficam VALOR_DESCONHECIDO.
static void espaco_em_disco(int ok, const struct statvfs *s, uint32_t *total_kib, uint32_t *livre_kib) {
    *total_kib = *livre_kib = VALOR_DESCONHECIDO;
    if (!ok) {
        return;
    }
    unsigned long long bloco = s->f_frsize ? s->f_frsize : s->f_bsize;
    unsigned long long total = (unsigned long long)s->f_blocks * bloco / 1024u;
    unsigned long long livre = (unsigned long long)s->f_bavail * bloco / 1024u;
    *total_kib = total >= VALOR_DESCONHECIDO ? VALOR_DESCONHECIDO - 1u : (uint32_t)total;
    *livre_kib = livre >= VALOR_DESCONHECIDO ? VALOR_DESCONHECIDO - 1u : (uint32_t)livre;
}

static void ler_sistema(struct sistema *s) {
    static const char *const eeproms[] = {"/sys/bus/nvmem/devices/0-00500/nvmem", "/sys/bus/i2c/devices/0-0050/eeprom"};
    memset(s, 0, sizeof(*s));
    ler_sistema_operacional("/etc/dogtag", "/etc/os-release", s->sistema_operacional, sizeof(s->sistema_operacional));
    struct utsname u;
    if (uname(&u) == 0) {
        copiar_texto(s->kernel, sizeof(s->kernel), u.release, sizeof(u.release));
        copiar_texto(s->hostname, sizeof(s->hostname), u.nodename, sizeof(u.nodename));
    }
    ler_placa(eeproms, sizeof(eeproms) / sizeof(eeproms[0]), "/proc/device-tree/model", s->placa, sizeof(s->placa));
    s->relogio_sincronizado = relogio_sincronizado();
    struct sysinfo si;
    if (sysinfo(&si) == 0) {
        s->uptime_s = si.uptime < 0 ? 0u : (uint32_t)si.uptime;
        s->carga_1min_milesimos = (uint32_t)(((unsigned long long)si.loads[0] * 1000u) >> SI_LOAD_SHIFT);
    } else {
        s->uptime_s = s->carga_1min_milesimos = VALOR_DESCONHECIDO;
    }
    s->memoria_disponivel_kib = memoria_disponivel_kib("/proc/meminfo");
    char programa[PATH_MAX];
    ssize_t n = readlink("/proc/self/exe", programa, sizeof(programa) - 1);
    struct statvfs disco;
    if (n > 0) {
        programa[n] = '\0';
    }
    espaco_em_disco(n > 0 && statvfs(programa, &disco) == 0, &disco, &s->disco_programa_total_kib,
                    &s->disco_programa_livre_kib);
}

static double gib(uint32_t kib) {
    return (double)kib / (1024.0 * 1024.0);
}

static void imprimir_configuracao(const struct configuracao *c, const struct sistema *s, double segundos_por_bloco) {
    printf("%sler_adc%s · SH-Analyzer · firmware %s\n", ansi(stdout, NEGRITO), fim_ansi(stdout), VERSAO_FIRMWARE);
    if (c->continua) {
        campo("Saída", "contínua, no stdout (o cabeçalho final vai depois do último bloco)");
    } else {
        campo("Arquivo", "%s", c->arquivo);
    }
    if (c->titulo) {
        campo("Título", "%s", c->titulo);
    }
    if (c->descricao && verboso) {
        campo("Descrição", "%s", c->descricao);
    }
    double taxa_real = (double)PRU_CLOCK_HZ / (double)c->ticks;
    char spi[48];
    if (c->modo_spi == MODO_SPI_LENTO) {
        snprintf(spi, sizeof(spi), "SPI lento");
    } else {
        snprintf(spi, sizeof(spi), "SPI rápido, fase %c", fase_do_modo_spi(c->modo_spi));
    }
    char real[64] = "";             // fora dos divisores de 200 MHz, a PRU arredonda o período (o adc_tool.py usa o real)
    if (taxa_real != (double)c->frequencia) {
        snprintf(real, sizeof(real), "; a PRU gera %.2f S/s", taxa_real);
    }
    if (c->num_canais > 1) {
        campo("Taxa", "%u S/s no total, %.0f S/s por canal (%s%s)", c->frequencia, taxa_real / c->num_canais, spi,
              real);
    } else {
        campo("Taxa", "%u S/s (%s%s)", c->frequencia, spi, real);
    }
    for (int k = 0; k < c->num_canais; k++) {
        char rotulo[16], sonda[48] = "";
        snprintf(rotulo, sizeof(rotulo), "Canal %d", c->canais[k]);
        if (c->sondas[k][0]) {
            snprintf(sonda, sizeof(sonda), ", sonda %s", c->sondas[k]);
        }
        char ganho[48] = "";
        if (c->ganhos[k] > 0.0) {
            snprintf(ganho, sizeof(ganho), ", ganho %g", c->ganhos[k]);
        }
        campo(rotulo, "%s, ±%.2f V%s%s", nome_da_grandeza(c->grandezas[k]), FAIXA_ADC_ESPAN_V[c->faixas[k]] / 2.0, sonda,
              ganho);
    }
    char duracao_do_bloco[24];
    texto_de_duracao(duracao_do_bloco, sizeof(duracao_do_bloco), segundos_por_bloco);
    campo("Bloco", "%u amostras = %s%s", c->amostras_por_bloco, duracao_do_bloco,
          c->bloco_automatico ? " (automático)" : c->amostras_por_bloco == SAMPLES_PER_BUFFER ? " (o máximo)" : "");
    if (c->blocos == 0) {
        campo("Duração", "até Ctrl+C (blocos de %s)", duracao_do_bloco);
    } else if (c->duracao_pedida > 0.0) {
        campo("Duração", "%llu %s = %.2f s (pedida: %g s)", c->blocos, plural(c->blocos, "bloco", "blocos"),
              (double)c->blocos * segundos_por_bloco, c->duracao_pedida);
    } else {
        campo("Duração", "%llu %s = %.2f s", c->blocos, plural(c->blocos, "bloco", "blocos"),
              (double)c->blocos * segundos_por_bloco);
    }
    if (c->atrasos_cs[0] != ATRASO_CS_SETUP_PADRAO || c->atrasos_cs[1] != ATRASO_CS_HOLD_PADRAO ||
        c->atrasos_cs[2] != ATRASO_CS_ALTO_PADRAO) {
        campo("Esperas CS", "%u/%u/%u iterações (%u/%u/%u ns; padrão %u/%u/%u)", c->atrasos_cs[0], c->atrasos_cs[1],
              c->atrasos_cs[2], 10 * c->atrasos_cs[0], 10 * c->atrasos_cs[1], 10 * c->atrasos_cs[2],
              ATRASO_CS_SETUP_PADRAO, ATRASO_CS_HOLD_PADRAO, ATRASO_CS_ALTO_PADRAO);
    }
    detalhe("período de %u ticks de 5 ns; blocos de %u amostras brutas (%s) em %u buffers ping-pong na DDR",
            c->ticks, c->amostras_por_bloco, duracao_do_bloco, BUFFERS_PING_PONG);
    if (c->num_canais > 1) {
        detalhe("amostras intercaladas na ordem dos canais acima: a amostra i é do canal da posição i %% %d",
                c->num_canais);
    }
    detalhe("placa %s; %s; kernel %s", s->placa[0] ? s->placa : "desconhecida",
            s->sistema_operacional[0] ? s->sistema_operacional : "sistema desconhecido",
            s->kernel[0] ? s->kernel : "desconhecido");
    detalhe("relógio %s; ligada há %u min; disco do ler_adc: %.2f de %.2f GiB livres",
            s->relogio_sincronizado == 1u ? "sincronizado (NTP)"
            : s->relogio_sincronizado == 0u ? "NÃO sincronizado (a data do cabeçalho pode estar errada)" : "?",
            s->uptime_s == VALOR_DESCONHECIDO ? 0u : s->uptime_s / 60u,
            gib(s->disco_programa_livre_kib), gib(s->disco_programa_total_kib));
    putchar('\n');
}

// [v9] O sinal de cada canal, acumulado em TODAS as amostras gravadas: mínimo, máximo, saturadas, média e desvio padrão.
// Vai para o cabeçalho e para o resumo: a saturação ou um nível absurdo aparecem no fim de toda captura, e não só na
// análise. A soma é exata (inteira, em torno do meio da escala); a dos quadrados, em double.
struct estatistica_canal {
    uint16_t minimo, maximo;
    uint64_t saturadas, n;
    int64_t soma;                           // de (código - 32768)
    double soma2;
};

// Acumula um bloco. As amostras vêm intercaladas e o bloco não tem um número inteiro de varreduras (1.048.576 não é
// múltiplo de 3, 5, 6 nem 7 canais): a posição de cada amostra é a do ARQUIVO, (ja_gravadas + i) % num_canais.
static void acumular_estatisticas(const uint16_t *amostras, size_t n, int num_canais, unsigned long long ja_gravadas,
                                  struct estatistica_canal *e) {
    size_t fase = (size_t)(ja_gravadas % (unsigned long long)num_canais);
    for (int p = 0; p < num_canais; p++) {
        uint16_t minimo = e[p].minimo, maximo = e[p].maximo;
        uint64_t saturadas = 0, contadas = 0;
        int64_t soma = 0;
        double soma2 = 0.0;
        for (size_t i = ((size_t)p + (size_t)num_canais - fase) % (size_t)num_canais; i < n; i += (size_t)num_canais) {
            uint16_t codigo = amostras[i];
            minimo = codigo < minimo ? codigo : minimo;
            maximo = codigo > maximo ? codigo : maximo;
            saturadas += (codigo == 0u) | (codigo == 0xFFFFu);
            int32_t x = (int32_t)codigo - 32768;
            soma += x;
            soma2 += (double)x * (double)x;
            contadas++;
        }
        e[p].minimo = minimo;
        e[p].maximo = maximo;
        e[p].saturadas += saturadas;
        e[p].n += contadas;
        e[p].soma += soma;
        e[p].soma2 += soma2;
    }
}

static double media_dos_codigos(const struct estatistica_canal *e) {
    return e->n ? 32768.0 + (double)e->soma / (double)e->n : 0.0;
}

static double desvio_dos_codigos(const struct estatistica_canal *e) {
    if (e->n == 0) {
        return 0.0;
    }
    double media = (double)e->soma / (double)e->n;
    double variancia = e->soma2 / (double)e->n - media * media;
    double raiz = variancia > 0.0 ? variancia : 0.0;
    // Newton: o <math.h> pediria -lm no Makefile só para esta raiz.
    if (raiz > 0.0) {
        double x = raiz > 1.0 ? raiz : 1.0;
        for (int k = 0; k < 60; k++) {
            x = 0.5 * (x + raiz / x);
        }
        raiz = x;
    }
    return raiz;
}

// O que a captura deixou: um resultado e os números, sempre no mesmo formato (o varrer_taxa.sh lê as linhas
// Integridade, Grade, SPI e Taxa medida).
struct resultado {
    unsigned long long blocos;
    unsigned long long amostras;
    double taxa_medida;                     // 0 = não medida (menos de 2 blocos)
    double pior_gravacao_s;
    double soma_gravacao_s;                 // para a média por bloco
    unsigned fila_maior, fila_capacidade;   // a fila de gravação: quantos blocos esperaram juntos, de quantos
    int erro_escrita;
    int saida_fechada;                      // -o -: quem recebia parou (EPIPE)
    int adc_mudo;
    int interrompida;                       // um sinal parou a captura antes dos blocos pedidos
    struct estatistica_canal canais[ADS8688_MAX_CANAIS];    // [v9] o sinal de cada canal (por posição)
};

static void imprimir_resultado(const struct configuracao *c, volatile struct shared_control *ctrl,
                               const struct contadores_integridade *n, const struct resultado *r) {
    const char *simbolo, *texto;
    enum estilo cor;
    if (r->adc_mudo) {
        simbolo = "✗"; cor = VERMELHO; texto = "Captura interrompida: o ADC não respondeu";
    } else if (r->erro_escrita) {
        simbolo = "✗"; cor = VERMELHO; texto = "Captura interrompida: erro de escrita";
    } else if (r->saida_fechada) {
        simbolo = "✗"; cor = VERMELHO; texto = "Captura interrompida: a saída fechou";
    } else if (n->buffers_sobrescritos) {
        simbolo = "✗"; cor = VERMELHO; texto = "Captura com amostras perdidas";
    } else if (r->interrompida) {
        simbolo = "!"; cor = AMARELO; texto = "Captura interrompida antes do fim";
    } else if (n->amostras_atrasadas || n->quadros_preambulo_ruim) {
        simbolo = "!"; cor = AMARELO; texto = "Captura concluída, com avisos";
    } else {
        simbolo = "✓"; cor = VERDE; texto = "Captura concluída";
    }
    limpar_progresso();
    printf("\n%s%s%s %s%s\n", ansi(stdout, NEGRITO), ansi(stdout, cor), simbolo, texto, fim_ansi(stdout));

    double segundos = (double)r->amostras * (double)c->ticks / (double)PRU_CLOCK_HZ;
    double mib = (double)(CABECALHO_TAMANHO_TOTAL + r->amostras * sizeof(uint16_t)) / (1024.0 * 1024.0);
    campo(c->continua ? "Saída" : "Arquivo", "%s (%llu %s, %.2f s, %.1f MiB)", c->continua ? "contínua, no stdout"
          : c->arquivo, r->blocos, plural(r->blocos, "bloco", "blocos"), segundos, mib);

    int integro = !(n->amostras_atrasadas | n->buffers_sobrescritos | n->quadros_preambulo_ruim);
    campo("Integridade", "%s%s%s: %u %s, %u %s, %u %s", ansi(stdout, integro ? VERDE : AMARELO),
          integro ? "tudo certo" : "PROBLEMAS", fim_ansi(stdout),
          n->amostras_atrasadas, plural(n->amostras_atrasadas, "amostra atrasada", "amostras atrasadas"),
          n->buffers_sobrescritos, plural(n->buffers_sobrescritos, "buffer sobrescrito", "buffers sobrescritos"),
          n->quadros_preambulo_ruim, plural(n->quadros_preambulo_ruim, "quadro com ruído no SDO",
                                             "quadros com ruído no SDO"));

    uint32_t periodo = ctrl->sample_period_ticks;
    if (r->blocos == 0 || (n->amostras_atrasadas == 0 && n->folga_minima_ciclos >= periodo)) {
        campo("Grade", "folga ainda não publicada (a PRU a publica depois de cada bloco)");
    } else if (n->amostras_atrasadas == 0) {
        campo("Grade", "exata: folga mínima %u %s (%u ns), período constante até %.0f S/s", n->folga_minima_ciclos,
              plural(n->folga_minima_ciclos, "ciclo", "ciclos"), 5u * n->folga_minima_ciclos,
              (double)PRU_CLOCK_HZ / (double)(periodo - n->folga_minima_ciclos));
    } else {
        campo("Grade", "%u %s fora da grade, a pior %u %s (%u ns) atrasada", n->amostras_atrasadas,
              plural(n->amostras_atrasadas, "amostra", "amostras"), n->atraso_maximo_ciclos,
              plural(n->atraso_maximo_ciclos, "ciclo", "ciclos"), 5u * n->atraso_maximo_ciclos);
    }

    if (c->modo_spi == MODO_SPI_LENTO) {
        campo("SPI", "lento (~10,7 MHz)");
    } else {
        campo("SPI", "rápido, fase %c gravada; divergências de leitura: %u na fase A e %u na C",
              fase_do_modo_spi(c->modo_spi), n->divergencias_fase_a, n->divergencias_fase_c);
        if (n->divergencias_fase_a || n->divergencias_fase_c) {
            aviso("%s", n->divergencias_fase_c == 0
                  ? "o SDO volta perto de 60 ns depois da borda: a fase B (75 ns) tem margem só de um lado."
                  : n->divergencias_fase_a == 0
                  ? "o bit seguinte chega antes de 90 ns: a fase B (75 ns) tem margem só de um lado."
                  : "as fases A e C discordam da B: a janela do bit é estreita; compare o SINAD com --spi lenta.");
        }
    }

    // [v9] O sinal de cada canal, em volts no pino (e na grandeza física, com --ganho).
    for (int k = 0; k < c->num_canais && r->canais[k].n > 0; k++) {
        const struct estatistica_canal *e = &r->canais[k];
        double lsb = FAIXA_ADC_ESPAN_V[c->faixas[k]] / 65536.0;
        double minimo = ((double)e->minimo - 32768.0) * lsb, maximo = ((double)e->maximo - 32768.0) * lsb;
        char rotulo[16], fisico[64] = "";
        snprintf(rotulo, sizeof(rotulo), "Canal %d", c->canais[k]);
        if (c->ganhos[k] > 0.0) {
            snprintf(fisico, sizeof(fisico), " = %.4g %s pico a pico", (maximo - minimo) * c->ganhos[k],
                     c->grandezas[k] == GRANDEZA_CORRENTE ? "A" : c->grandezas[k] == GRANDEZA_TENSAO ? "V" : "un.");
        }
        campo(rotulo, "de %+.4f a %+.4f V no pino (%.4f Vpp%s), média %+.2f mV, %.3f mV rms sem o DC", minimo, maximo,
              maximo - minimo, fisico, 1e3 * (media_dos_codigos(e) - 32768.0) * lsb, 1e3 * desvio_dos_codigos(e) * lsb);
        if (e->saturadas > 0) {
            aviso("o canal %d SATUROU: %llu %s (%.4f %%) no fundo de escala de ±%.2f V. %s", c->canais[k],
                  (unsigned long long)e->saturadas, plural(e->saturadas, "amostra", "amostras"),
                  100.0 * (double)e->saturadas / (double)e->n, FAIXA_ADC_ESPAN_V[c->faixas[k]] / 2.0,
                  c->faixas[k] == ADS8688_FAIXA_2_5_VREF ? "É a maior faixa do ADC: reduza o sinal na entrada."
                  : "Use uma faixa maior (--faixa-adc) ou reduza o sinal.");
        }
    }

    if (r->taxa_medida > 0.0) {
        double desvio = 100.0 * (r->taxa_medida / c->frequencia - 1.0);
        campo("Taxa medida", "%.0f S/s pelo relógio do ARM (%+.2f %% da pedida)%s", r->taxa_medida, desvio,
              (desvio < -0.5 || desvio > 0.5) ? " -- DIFERENTE da pedida, confira" : "");
    }
    double segundos_por_bloco = (double)c->amostras_por_bloco * (double)c->ticks / (double)PRU_CLOCK_HZ;
    if (r->blocos > 0) {
        // Com a fila, um bloco lento não perde amostras: o que importa é a média ficar abaixo do tempo de encher um
        // bloco e a fila não chegar perto do fim.
        double media = r->soma_gravacao_s / (double)r->blocos;
        double folga = (double)(r->fila_capacidade - r->fila_maior) * segundos_por_bloco;
        char texto_media[24], texto_pior[24], texto_bloco[24];
        texto_de_duracao(texto_media, sizeof(texto_media), media);
        texto_de_duracao(texto_pior, sizeof(texto_pior), r->pior_gravacao_s);
        texto_de_duracao(texto_bloco, sizeof(texto_bloco), segundos_por_bloco);
        detalhe("rebase do contador: %u ciclos entre as leituras", ctrl->ciclos_rebase);
        detalhe("gravação no ARM (a thread da fila): %s por bloco em média, o pior %s; cada bloco enche em %s",
                texto_media, texto_pior, texto_bloco);
        detalhe("a fila de gravação chegou a %u de %u blocos (folga de %.1f s)", r->fila_maior, r->fila_capacidade,
                folga);
        if (media * 1.5 > segundos_por_bloco || 2u * r->fila_maior > r->fila_capacidade) {
            aviso("o ARM gravou cada bloco em %s em média, e um bloco enche em %s; a fila chegou a %u de %u blocos: "
                  "pouca margem antes de perder amostras (disco lento ou sistema ocupado?).", texto_media, texto_bloco,
                  r->fila_maior, r->fila_capacidade);
        }
    }
}

// =====================================================================================================================
// verificar: há supraharmônicos no sinal? (sudo ./ler_adc verificar)
// =====================================================================================================================
// Um testador rápido: captura 1 bloco em cada taxa (400 e 312,5 kS/s por padrão), procura as bandas de 200 Hz (as da
// IEC 61000-4-7, de 2 a 150 kHz) que fiquem LIMIAR dB acima do piso local e escreve no stdout só 1 (há) ou 0 (não há);
// o relatório vai para o stderr. Uma componente só conta se aparecer na mesma frequência em todas as taxas: uma que muda
// de lugar com a taxa é a imagem (aliasing) de um sinal acima da Nyquist, e o relatório diz de qual frequência.
//
// O espectro: o bloco sem a média, um passa-alta Butterworth de 4ª ordem em --de / 2 (tira a fundamental e os
// harmônicos baixos, cujo vazamento pela janela subiria o piso perto de 2 kHz com a rede no fundo de escala), as
// primeiras amostras descartadas (o filtro acomodando) e a média de |FFT|² em segmentos de 16384 amostras com a janela
// Blackman-Harris de 4 termos. O piso de cada banda é a mediana das 50 vizinhas de cada lado (±10 kHz): o piso do ADC
// cai ~15 dB de 2 a 130 kHz (o filtro de ~15 kHz do ADS8688 molda o ruído do PGA), e um piso único acusaria o começo
// da faixa.
//
// Calibrado nas capturas de 23/10/2026 (±2,56 V, 400 kS/s): 60 Hz limpo dá no máximo +3,6 dB acima do piso; o gerador
// desligado ligado ao divisor, +8,8 dB em 18 kHz (captação); 9 kHz com 5 mVpp na entrada do divisor (−70 dBc), +21 dB;
// e um tom de 270 kHz aparece em 130 kHz a 400 kS/s e em 50 kHz a 320 kS/s. Daí o limiar padrão de 15 dB.

#define VERIFICAR_N_FFT 16384u
#define VERIFICAR_BINS (VERIFICAR_N_FFT / 2u + 1u)
#define VERIFICAR_LARGURA_BANDA_HZ 200.0
#define VERIFICAR_MAX_BANDAS 1300                 // até a Nyquist de 500 kS/s (250 kHz), em bandas de 200 Hz
#define VERIFICAR_VIZINHAS 50                     // bandas de cada lado na mediana do piso local (±10 kHz)
#define VERIFICAR_DESCARTE 8192u                  // amostras do começo: o passa-alta e o ADC acomodando (20 ms a 400 kS/s)
#define VERIFICAR_MAX_TAXAS 4
#define VERIFICAR_MAX_COMPONENTES 48
#define VERIFICAR_MAIS_ALTAS 5                    // as bandas mais altas de cada taxa, no -v
#define VERIFICAR_LIMIAR_PADRAO_DB 15.0
#define VERIFICAR_DE_PADRAO_HZ 2000.0
#define VERIFICAR_ATE_PADRAO_HZ 150000.0
#define VERIFICAR_ALIAS_MAX_HZ 1000000.0          // até onde procurar a frequência verdadeira de uma imagem
#define VERIFICAR_FOLGA_HZ 400.0                  // a mesma componente em duas taxas: as bandas se tocam com esta folga
// O filtro do ADS8688 (T3f, bench-results.md): 2ª ordem com f0 = 22,811 kHz e Q = 0,5, e um polo em 800 kHz. Só para o
// relatório estimar o nível na entrada; a decisão não depende dele.
#define FILTRO_ADC_F0_HZ 22811.0
#define FILTRO_ADC_Q 0.5001
#define FILTRO_ADC_POLO_HZ 800000.0

enum situacao_componente { COMPONENTE_FORA = 0, COMPONENTE_CONFIRMADA, COMPONENTE_IMAGEM, COMPONENTE_SO_NESTA_TAXA };

struct componente_espectral {
    double f_inicio, f_fim;             // as bordas das bandas acima do limiar (Hz)
    double f_pico;                      // o bin mais forte entre elas
    double excesso_db;                  // a banda mais forte, acima do piso local
    double rms_lsb;                     // as bandas somadas, em LSB rms no pino
    int situacao;                       // enum situacao_componente
    double f_verdadeira;                // [imagem] a frequência que explica a componente em todas as taxas
};

struct analise_espectral {
    uint32_t taxa;
    double fs, nyquist;
    int segmentos;
    int num_bandas;
    double piso_mediano_lsb;            // a mediana do piso local, em LSB rms por banda
    int num_componentes;
    int componentes_demais;             // as que passaram do limiar mas não couberam
    struct componente_espectral componentes[VERIFICAR_MAX_COMPONENTES];
    double mais_altas_hz[VERIFICAR_MAIS_ALTAS], mais_altas_db[VERIFICAR_MAIS_ALTAS];   // o centro e o excesso
};

static double janela_bh[VERIFICAR_N_FFT];
static double soma_janela2;
static double cos_tab[VERIFICAR_N_FFT / 2u], sin_tab[VERIFICAR_N_FFT / 2u];   // cos e sen de 2πi/N

static void preparar_tabelas_fft(void) {
    static int prontas = 0;
    if (prontas) {
        return;
    }
    const double n = (double)VERIFICAR_N_FFT;
    soma_janela2 = 0.0;
    for (unsigned i = 0; i < VERIFICAR_N_FFT; i++) {
        double x = 2.0 * M_PI * (double)i / n;
        janela_bh[i] = 0.35875 - 0.48829 * cos(x) + 0.14128 * cos(2.0 * x) - 0.01168 * cos(3.0 * x);
        soma_janela2 += janela_bh[i] * janela_bh[i];
    }
    for (unsigned i = 0; i < VERIFICAR_N_FFT / 2u; i++) {
        cos_tab[i] = cos(2.0 * M_PI * (double)i / n);
        sin_tab[i] = sin(2.0 * M_PI * (double)i / n);
    }
    prontas = 1;
}

// FFT complexa iterativa, no lugar, de tamanho m (potência de 2, até VERIFICAR_N_FFT / 2): e^(-j2πk/m) é a tabela de
// N em k·N/m.
static void fft_complexa(double *re, double *im, unsigned m) {
    for (unsigned i = 1, j = 0; i < m; i++) {
        unsigned bit = m >> 1;
        for (; j & bit; bit >>= 1) {
            j ^= bit;
        }
        j ^= bit;
        if (i < j) {
            double t = re[i]; re[i] = re[j]; re[j] = t;
            t = im[i]; im[i] = im[j]; im[j] = t;
        }
    }
    for (unsigned tamanho = 2; tamanho <= m; tamanho <<= 1) {
        unsigned meio = tamanho / 2u, passo = VERIFICAR_N_FFT / tamanho;
        for (unsigned inicio = 0; inicio < m; inicio += tamanho) {
            for (unsigned k = 0; k < meio; k++) {
                double wr = cos_tab[k * passo], wi = -sin_tab[k * passo];
                unsigned a = inicio + k, b = a + meio;
                double tr = re[b] * wr - im[b] * wi, ti = re[b] * wi + im[b] * wr;
                re[b] = re[a] - tr;
                im[b] = im[a] - ti;
                re[a] += tr;
                im[a] += ti;
            }
        }
    }
}

// Soma |X[k]|² (k = 0 a N/2) da FFT real de N amostras: as pares e as ímpares viram uma complexa de N/2 pontos, e a
// separação no fim dá o espectro de N (o dobro de rápido que uma FFT complexa de N com a parte imaginária nula).
static void acumular_potencia(const double *x, double *potencia) {
    static double re[VERIFICAR_N_FFT / 2u], im[VERIFICAR_N_FFT / 2u];
    const unsigned m = VERIFICAR_N_FFT / 2u;
    for (unsigned i = 0; i < m; i++) {
        re[i] = x[2u * i];
        im[i] = x[2u * i + 1u];
    }
    fft_complexa(re, im, m);
    for (unsigned k = 0; k <= m; k++) {
        unsigned a = k % m, b = (m - k) % m;
        double zr = re[a], zi = im[a], cr = re[b], ci = -im[b];           // Z[k] e conj(Z[m-k])
        double er = 0.5 * (zr + cr), ei = 0.5 * (zi + ci);                // a FFT das pares
        double orr = 0.5 * (zi - ci), oi = -0.5 * (zr - cr);              // a das ímpares: (Z[k] - conj(Z[m-k])) / 2j
        double wr = k < m ? cos_tab[k] : -1.0, wi = k < m ? -sin_tab[k] : 0.0;   // e^(-j2πk/N)
        double xr = er + wr * orr - wi * oi, xi = ei + wr * oi + wi * orr;
        potencia[k] += xr * xr + xi * xi;
    }
}

struct biquad {
    double b0, b1, b2, a1, a2, z1, z2;
};

// Passa-alta de 2ª ordem (bilinear, o do "Audio EQ Cookbook"); dois em série com Q 0,5412 e 1,3066 = Butterworth de 4ª.
static void preparar_passa_alta(struct biquad *f, double fc, double fs, double q) {
    double w0 = 2.0 * M_PI * fc / fs, c = cos(w0), alfa = sin(w0) / (2.0 * q), a0 = 1.0 + alfa;
    f->b0 = (1.0 + c) / 2.0 / a0;
    f->b1 = -(1.0 + c) / a0;
    f->b2 = f->b0;
    f->a1 = -2.0 * c / a0;
    f->a2 = (1.0 - alfa) / a0;
    f->z1 = f->z2 = 0.0;
}

static double filtrar(struct biquad *f, double x) {      // forma direta II transposta
    double y = f->b0 * x + f->z1;
    f->z1 = f->b1 * x - f->a1 * y + f->z2;
    f->z2 = f->b2 * x - f->a2 * y;
    return y;
}

static int comparar_double(const void *a, const void *b) {
    double x = *(const double *)a, y = *(const double *)b;
    return (x > y) - (x < y);
}

static double mediana(double *v, int n) {                 // reordena v
    qsort(v, (size_t)n, sizeof(double), comparar_double);
    return n % 2 ? v[n / 2] : 0.5 * (v[n / 2 - 1] + v[n / 2]);
}

// O espectro de n códigos de UM canal tomados a fs, em bandas de 200 Hz de 'de' até a Nyquist, e as componentes: as
// bandas vizinhas que ficam limiar_db acima do piso local, agrupadas. Preenche tudo de 'a' menos a taxa.
static void analisar_bloco(const uint16_t *amostras, size_t n, double fs, double de, double limiar_db,
                           struct analise_espectral *a) {
    static double potencia[VERIFICAR_BINS];
    static double segmento[VERIFICAR_N_FFT];
    static double soma[VERIFICAR_MAX_BANDAS], nivel_db[VERIFICAR_MAX_BANDAS], piso_db[VERIFICAR_MAX_BANDAS];
    static int bins[VERIFICAR_MAX_BANDAS];
    static double vizinhas[2 * VERIFICAR_VIZINHAS + 1];

    preparar_tabelas_fft();
    memset(potencia, 0, sizeof(potencia));
    double media = 0.0;
    for (size_t i = 0; i < n; i++) {
        media += amostras[i];
    }
    media /= (double)(n ? n : 1u);
    struct biquad f1, f2;
    preparar_passa_alta(&f1, de / 2.0, fs, 0.54119610);
    preparar_passa_alta(&f2, de / 2.0, fs, 1.30656296);
    unsigned cheio = 0;
    int segmentos = 0;
    for (size_t i = 0; i < n; i++) {
        double y = filtrar(&f2, filtrar(&f1, (double)amostras[i] - media));
        if (i < VERIFICAR_DESCARTE) {
            continue;
        }
        segmento[cheio] = y * janela_bh[cheio];
        if (++cheio == VERIFICAR_N_FFT) {
            acumular_potencia(segmento, potencia);
            cheio = 0;
            segmentos++;
        }
    }

    a->fs = fs;
    a->nyquist = fs / 2.0;
    a->segmentos = segmentos;
    a->num_componentes = a->componentes_demais = 0;
    // LSB² rms por bin: um tom de amplitude A soma A²/2 nos bins dele (Parseval com a janela).
    double escala = segmentos ? 2.0 / ((double)VERIFICAR_N_FFT * soma_janela2 * (double)segmentos) : 0.0;
    double resolucao = fs / (double)VERIFICAR_N_FFT;
    int nb = (int)floor((a->nyquist - de) / VERIFICAR_LARGURA_BANDA_HZ);
    nb = nb < 0 ? 0 : nb > VERIFICAR_MAX_BANDAS ? VERIFICAR_MAX_BANDAS : nb;
    a->num_bandas = nb;
    memset(soma, 0, sizeof(soma));
    memset(bins, 0, sizeof(bins));
    for (unsigned k = 1; k + 1u < VERIFICAR_BINS; k++) {
        double f = (double)k * resolucao;
        if (f < de) {
            continue;
        }
        int b = (int)((f - de) / VERIFICAR_LARGURA_BANDA_HZ);
        if (b >= nb) {
            break;
        }
        soma[b] += potencia[k] * escala;
        bins[b]++;
    }
    for (int b = 0; b < nb; b++) {       // a potência média por bin (as bandas têm 8 ou 9 bins)
        double p = bins[b] ? soma[b] / bins[b] : 0.0;
        nivel_db[b] = 10.0 * log10(p > 1e-30 ? p : 1e-30);
    }
    for (int b = 0; b < nb; b++) {
        int c = 0;
        for (int j = b - VERIFICAR_VIZINHAS; j <= b + VERIFICAR_VIZINHAS; j++) {
            if (j != b && j >= 0 && j < nb) {
                vizinhas[c++] = nivel_db[j];
            }
        }
        piso_db[b] = c ? mediana(vizinhas, c) : nivel_db[b];
    }
    for (int i = 0; i < VERIFICAR_MAIS_ALTAS; i++) {
        a->mais_altas_hz[i] = 0.0;
        a->mais_altas_db[i] = -1e9;
    }
    for (int b = 0; b < nb; b++) {        // as mais altas, em ordem (para o -v)
        double e = nivel_db[b] - piso_db[b];
        for (int i = 0; i < VERIFICAR_MAIS_ALTAS; i++) {
            if (e > a->mais_altas_db[i]) {
                for (int j = VERIFICAR_MAIS_ALTAS - 1; j > i; j--) {
                    a->mais_altas_db[j] = a->mais_altas_db[j - 1];
                    a->mais_altas_hz[j] = a->mais_altas_hz[j - 1];
                }
                a->mais_altas_db[i] = e;
                a->mais_altas_hz[i] = de + ((double)b + 0.5) * VERIFICAR_LARGURA_BANDA_HZ;
                break;
            }
        }
    }
    if (nb > 0) {
        static double copia[VERIFICAR_MAX_BANDAS];
        memcpy(copia, piso_db, (size_t)nb * sizeof(double));
        double bins_por_banda = VERIFICAR_LARGURA_BANDA_HZ / resolucao;
        a->piso_mediano_lsb = sqrt(pow(10.0, mediana(copia, nb) / 10.0) * bins_por_banda);
    } else {
        a->piso_mediano_lsb = 0.0;
    }

    for (int b = 0; b < nb;) {
        if (nivel_db[b] - piso_db[b] < limiar_db) {
            b++;
            continue;
        }
        int fim = b;
        while (fim + 1 < nb && nivel_db[fim + 1] - piso_db[fim + 1] >= limiar_db) {
            fim++;
        }
        if (a->num_componentes == VERIFICAR_MAX_COMPONENTES) {
            a->componentes_demais++;
            b = fim + 1;
            continue;
        }
        struct componente_espectral *c = &a->componentes[a->num_componentes++];
        memset(c, 0, sizeof(*c));
        c->f_inicio = de + b * VERIFICAR_LARGURA_BANDA_HZ;
        c->f_fim = de + (fim + 1) * VERIFICAR_LARGURA_BANDA_HZ;
        c->excesso_db = -1e9;
        double total = 0.0;
        for (int j = b; j <= fim; j++) {
            total += soma[j];
            c->excesso_db = fmax(c->excesso_db, nivel_db[j] - piso_db[j]);
        }
        c->rms_lsb = sqrt(total);
        unsigned k0 = (unsigned)ceil(c->f_inicio / resolucao), k1 = (unsigned)(c->f_fim / resolucao), pico = k0;
        for (unsigned k = k0; k <= k1 && k < VERIFICAR_BINS; k++) {
            pico = potencia[k] > potencia[pico] ? k : pico;
        }
        // O vértice da parábola pelos 3 bins em dB: o pico entre os bins (com a Blackman-Harris, erro de ~1 Hz).
        double delta = 0.0;
        if (pico > 0 && pico + 1u < VERIFICAR_BINS && potencia[pico - 1] > 0.0 && potencia[pico + 1] > 0.0) {
            double esq = log(potencia[pico - 1]), meio = log(potencia[pico]), dir = log(potencia[pico + 1]);
            double curva = esq - 2.0 * meio + dir;
            delta = curva < 0.0 ? fmin(0.5, fmax(-0.5, 0.5 * (esq - dir) / curva)) : 0.0;
        }
        c->f_pico = ((double)pico + delta) * resolucao;
        b = fim + 1;
    }
}

// Onde a frequência f aparece amostrada a fs (de 0 a fs/2).
static double dobrar_na_nyquist(double f, double fs) {
    double r = fmod(f, fs);
    return r > fs / 2.0 ? fs - r : r;
}

static int tem_componente_entre(const struct analise_espectral *a, double f_inicio, double f_fim) {
    for (int k = 0; k < a->num_componentes; k++) {
        const struct componente_espectral *c = &a->componentes[k];
        if (c->f_fim + VERIFICAR_FOLGA_HZ > f_inicio && c->f_inicio - VERIFICAR_FOLGA_HZ < f_fim) {
            return 1;
        }
    }
    return 0;
}

// Classifica as componentes de cada taxa que tocam [de, ate]: confirmada (na mesma frequência em todas as taxas),
// imagem (um sinal acima da Nyquist desta taxa, em k·fs ± f, cai onde há componente em cada uma das outras) ou só
// nesta taxa. Devolve quantas confirmadas a 1ª taxa tem (as mesmas das outras, contadas uma vez).
static int classificar_componentes(struct analise_espectral *a, int num, double de, double ate) {
    int confirmadas = 0;
    for (int i = 0; i < num; i++) {
        for (int k = 0; k < a[i].num_componentes; k++) {
            struct componente_espectral *c = &a[i].componentes[k];
            c->situacao = COMPONENTE_FORA;
            if (c->f_fim <= de || c->f_inicio >= ate) {
                continue;
            }
            int em_todas = 1;
            for (int j = 0; j < num; j++) {
                em_todas = em_todas && (j == i || tem_componente_entre(&a[j], c->f_inicio, c->f_fim));
            }
            if (em_todas) {
                c->situacao = COMPONENTE_CONFIRMADA;
                confirmadas += i == 0;
                continue;
            }
            c->situacao = COMPONENTE_SO_NESTA_TAXA;
            // fs - f < fs + f < 2fs - f < ...: a primeira que explica é a menor frequência possível.
            for (int m = 1; c->situacao == COMPONENTE_SO_NESTA_TAXA && m * a[i].fs - c->f_pico <= VERIFICAR_ALIAS_MAX_HZ;
                 m++) {
                for (int s = -1; s <= 1; s += 2) {
                    double ft = m * a[i].fs + s * c->f_pico;
                    if (ft <= a[i].nyquist || ft > VERIFICAR_ALIAS_MAX_HZ) {
                        continue;
                    }
                    int explica = 1;
                    for (int j = 0; j < num && explica; j++) {
                        double fj = dobrar_na_nyquist(ft, a[j].fs);
                        explica = j == i || tem_componente_entre(&a[j], fj - VERIFICAR_LARGURA_BANDA_HZ / 2.0,
                                                                 fj + VERIFICAR_LARGURA_BANDA_HZ / 2.0);
                    }
                    if (explica) {
                        c->situacao = COMPONENTE_IMAGEM;
                        c->f_verdadeira = ft;
                        break;
                    }
                }
            }
        }
    }
    return confirmadas;
}

// O ganho do filtro do ADS8688 em f (o modelo do T3f).
static double ganho_do_filtro_do_adc(double f) {
    double u = f / FILTRO_ADC_F0_HZ, p = f / FILTRO_ADC_POLO_HZ;
    return 1.0 / sqrt(((1.0 - u * u) * (1.0 - u * u) + (u / FILTRO_ADC_Q) * (u / FILTRO_ADC_Q)) * (1.0 + p * p));
}

struct opcoes_verificar {
    int canal;
    uint8_t faixa;
    double ganho;                       // unidades na entrada por volt no pino (0 = só no pino)
    uint32_t taxas[VERIFICAR_MAX_TAXAS];
    int num_taxas;
    double de, ate, limiar_db;
    uint32_t modo_spi;
    uint32_t atrasos_cs[3];
};

static void imprimir_ajuda_verificar(const char *argv0) {
    const char *programa = strrchr(argv0, '/') ? strrchr(argv0, '/') + 1 : argv0;
    printf("%sUso:%s sudo ./%s verificar [opções]\n"
           "\n"
           "Há supraharmônicos no sinal? Captura 1 bloco em cada taxa, procura as bandas de 200 Hz de 2 a\n"
           "150 kHz que ficam acima do piso de ruído e escreve no stdout só %s1%s (há) ou %s0%s (não há). O\n"
           "relatório vai para o stderr: no terminal aparecem os dois; em x=$(sudo ./%s verificar), só o número.\n"
           "\n"
           "Uma componente só conta se aparecer na mesma frequência em todas as taxas. Se ela muda de lugar com\n"
           "a taxa, é a imagem (aliasing) de um sinal acima da Nyquist: não conta, e o relatório diz de onde vem.\n"
           "\n"
           "%sOpções%s\n"
           "  --canal N             canal do ADS8688 (padrão: %d, o de tensão)\n"
           "  --faixa-adc V         faixa total: 20.48 (±10,24 V, padrão; a rede de 127 V pelo divisor), 10.24\n"
           "                        ou 5.12 (a sonda de corrente)\n"
           "  --taxas F,F[,...]     taxas TOTAIS em Hz (padrão: 400000,312500); cada uma com a Nyquist acima de\n"
           "                        --ate. Com uma taxa só, não há a conferência de aliasing\n"
           "  --de HZ, --ate HZ     a faixa analisada (padrão: 2000 e 150000; aceita 2k, 150k)\n"
           "  --limiar DB           quanto uma banda tem de ficar acima do piso local (padrão: %.0f). Menor =\n"
           "                        mais sensível; 10 já acusa captação da bancada\n"
           "  --ganho G             unidades na entrada por volt no pino (ex.: 19.357 no divisor): o relatório\n"
           "                        estima o nível de cada componente na entrada\n"
           "  --spi MODO, --atraso-cs S,H,A   como na captura\n"
           "  -v, --verbose         mostra também as bandas mais altas de cada taxa e os detalhes da placa\n"
           "  -h, --help            esta ajuda\n"
           "\n"
           "%sCódigos de saída%s  0 verificação feita (o resultado está no stdout) · 1 erro (inclusive a\n"
           "entrada saturada: os cortes criariam falsos supraharmônicos) · 2 argumento inválido · 4 ADC sem\n"
           "resposta · 5 interrompida. Fora o 0, o stdout fica vazio.\n"
           "\n"
           "%sExemplos%s\n"
           "  sudo ./%s verificar                                  # a rede pelo divisor, no canal 1\n"
           "  sudo ./%s verificar --ganho 19.357                   # com o nível na entrada do divisor\n"
           "  sudo ./%s verificar --canal 0 --faixa-adc 5.12        # a sonda de corrente\n"
           "  sudo ./%s verificar --de 9k                          # só de 9 a 150 kHz\n",
           ansi(stdout, NEGRITO), fim_ansi(stdout), programa, ansi(stdout, NEGRITO), fim_ansi(stdout),
           ansi(stdout, NEGRITO), fim_ansi(stdout), programa,
           ansi(stdout, NEGRITO), fim_ansi(stdout), CANAL_PADRAO, VERIFICAR_LIMIAR_PADRAO_DB,
           ansi(stdout, NEGRITO), fim_ansi(stdout),
           ansi(stdout, NEGRITO), fim_ansi(stdout), programa, programa, programa, programa);
}

// "2000", "2k", "150k", "2.5k": em Hz, positivo. -1 com o erro impresso.
static int analisar_hz(const char *texto, const char *opcao, double *valor) {
    char *fim;
    errno = 0;
    double v = strtod(texto, &fim);
    if (fim != texto && (*fim == 'k' || *fim == 'K')) {
        v *= 1e3;
        fim++;
    }
    if (fim == texto || *fim != '\0' || errno != 0 || !(v > 0.0) || !isfinite(v)) {
        erro("%s '%s': use uma frequência positiva em Hz (2000 ou 2k).", opcao, texto);
        return -1;
    }
    *valor = v;
    return 0;
}

// Devolve SAIDA_OK ou SAIDA_USO (com o erro impresso). argv[0] é "verificar".
static int analisar_opcoes_verificar(int argc, char *argv[], struct opcoes_verificar *o) {
    memset(o, 0, sizeof(*o));
    o->canal = CANAL_PADRAO;
    o->faixa = FAIXA_ADC_PADRAO;
    o->taxas[0] = FREQUENCIA_PADRAO_HZ;
    o->taxas[1] = 312500u;
    o->num_taxas = 2;
    o->de = VERIFICAR_DE_PADRAO_HZ;
    o->ate = VERIFICAR_ATE_PADRAO_HZ;
    o->limiar_db = VERIFICAR_LIMIAR_PADRAO_DB;
    o->modo_spi = MODO_SPI_RAPIDO_B;
    o->atrasos_cs[0] = ATRASO_CS_SETUP_PADRAO;
    o->atrasos_cs[1] = ATRASO_CS_HOLD_PADRAO;
    o->atrasos_cs[2] = ATRASO_CS_ALTO_PADRAO;
    for (int i = 1; i < argc; i++) {
        const char *a = argv[i], *v = NULL;
        if (strcmp(a, "-v") == 0 || strcmp(a, "--verbose") == 0 || strcmp(a, "--verboso") == 0) {
            verboso = 1;
            continue;
        }
        if (a[0] != '-') {
            erro("argumento a mais: '%s' (o verificar só tem opções; veja verificar --help).", a);
            return SAIDA_USO;
        }
        static const char *const com_valor[] = {"--canal", "--faixa-adc", "--taxas", "--de", "--ate", "--limiar",
                                                "--ganho", "--spi", "--atraso-cs"};
        int conhecida = 0;
        for (size_t k = 0; k < sizeof(com_valor) / sizeof(com_valor[0]); k++) {
            conhecida = conhecida || strcmp(a, com_valor[k]) == 0;
        }
        if (!conhecida) {
            erro("opção desconhecida '%s' para o verificar (veja verificar --help).", a);
            return SAIDA_USO;
        }
        if ((v = valor_da_opcao(argc, argv, &i)) == NULL) {
            return SAIDA_USO;
        }
        if (strcmp(a, "--canal") == 0) {
            char *fim;
            long c = strtol(v, &fim, 10);
            if (fim == v || *fim != '\0' || c < 0 || c >= ADS8688_MAX_CANAIS) {
                erro("--canal '%s': use um canal de 0 a %d.", v, ADS8688_MAX_CANAIS - 1);
                return SAIDA_USO;
            }
            o->canal = (int)c;
        } else if (strcmp(a, "--faixa-adc") == 0) {
            char *fim;
            double span = strtod(v, &fim);
            int codigo = -1;
            for (int k = 0; fim != v && *fim == '\0' && k < FAIXA_ADC_NUM_CODIGOS; k++) {
                codigo = fabs(span - FAIXA_ADC_ESPAN_V[k]) < 1e-6 ? k : codigo;
            }
            if (codigo < 0) {
                erro("--faixa-adc '%s': use 20.48, 10.24 ou 5.12 (a faixa total; no verificar, sem o canal).", v);
                return SAIDA_USO;
            }
            o->faixa = (uint8_t)codigo;
        } else if (strcmp(a, "--taxas") == 0) {
            char copia[128];
            if (strlen(v) >= sizeof(copia)) {
                erro("--taxas '%s': longa demais.", v);
                return SAIDA_USO;
            }
            strcpy(copia, v);
            o->num_taxas = 0;
            for (char *salvo = NULL, *t = strtok_r(copia, ",", &salvo); t; t = strtok_r(NULL, ",", &salvo)) {
                if (o->num_taxas == VERIFICAR_MAX_TAXAS) {
                    erro("--taxas: no máximo %d taxas.", VERIFICAR_MAX_TAXAS);
                    return SAIDA_USO;
                }
                if (analisar_frequencia(t, &o->taxas[o->num_taxas]) < 0) {
                    return SAIDA_USO;
                }
                for (int k = 0; k < o->num_taxas; k++) {
                    if (o->taxas[k] == o->taxas[o->num_taxas]) {
                        erro("--taxas: %u repetida.", o->taxas[k]);
                        return SAIDA_USO;
                    }
                }
                o->num_taxas++;
            }
            if (o->num_taxas == 0) {
                erro("--taxas '%s': nenhuma taxa.", v);
                return SAIDA_USO;
            }
        } else if (strcmp(a, "--de") == 0 || strcmp(a, "--ate") == 0) {
            if (analisar_hz(v, a, strcmp(a, "--de") == 0 ? &o->de : &o->ate) < 0) {
                return SAIDA_USO;
            }
        } else if (strcmp(a, "--limiar") == 0 || strcmp(a, "--ganho") == 0) {
            char *fim;
            double x = strtod(v, &fim);
            if (fim == v || *fim != '\0' || !(x > 0.0) || !isfinite(x)) {
                erro("%s '%s': use um número positivo.", a, v);
                return SAIDA_USO;
            }
            *(strcmp(a, "--limiar") == 0 ? &o->limiar_db : &o->ganho) = x;
        } else if (strcmp(a, "--spi") == 0) {
            int modo = analisar_modo_spi(v);
            if (modo < 0) {
                return SAIDA_USO;
            }
            o->modo_spi = (uint32_t)modo;
        } else if (strcmp(a, "--atraso-cs") == 0) {
            if (analisar_atrasos_cs(v, o->atrasos_cs) < 0) {
                return SAIDA_USO;
            }
        } else {
            erro("opção desconhecida '%s' para o verificar (veja verificar --help).", a);
            return SAIDA_USO;
        }
    }
    if (o->de < 500.0 || o->ate <= o->de + 4.0 * VERIFICAR_LARGURA_BANDA_HZ) {
        erro("a faixa analisada (--de %.0f a --ate %.0f Hz) precisa começar em 500 Hz ou mais e ter ao menos 800 Hz.",
             o->de, o->ate);
        return SAIDA_USO;
    }
    for (int k = 0; k < o->num_taxas; k++) {
        if (conferir_teto_da_taxa(o->taxas[k], o->modo_spi, o->atrasos_cs, 0) < 0) {
            return SAIDA_USO;
        }
        double nyquist = (double)PRU_CLOCK_HZ / (double)(PRU_CLOCK_HZ / o->taxas[k]) / 2.0;
        if (nyquist < o->ate) {
            erro("a %u S/s, a Nyquist (%.0f Hz) fica abaixo de --ate (%.0f Hz): o que estiver acima dela apareceria "
                 "dobrado. Use uma taxa de pelo menos %.0f S/s.", o->taxas[k], nyquist, o->ate, 2.0 * o->ate);
            return SAIDA_USO;
        }
    }
    return SAIDA_OK;
}

// Reinicia a PRU na taxa pedida (só o canal da verificação), copia o 1º bloco em destino e para a PRU. Um bloco que
// não chega em 3 vezes o tempo dele + 5 s é erro (a PRU parada por outro ler_adc, por exemplo). Devolve SAIDA_OK,
// SAIDA_ERRO, SAIDA_ADC_MUDO ou SAIDA_INTERROMPIDA.
static int capturar_um_bloco(struct placa *p, const struct opcoes_verificar *o, uint32_t ticks, uint16_t *destino) {
    volatile struct shared_control *ctrl = p->ctrl;
    if (reiniciar_pru_antes_da_captura(ctrl) != 0) {
        return SAIDA_ERRO;
    }
    uint32_t range_sel = ((uint32_t)o->faixa & 0xFu) << (4 * o->canal);
    escrever_configuracao_da_pru(ctrl, p->bytes_por_buffer, ticks, 1u << o->canal, range_sel, o->atrasos_cs,
                                 o->modo_spi, SAMPLES_PER_BUFFER);
    ctrl->config_ready = 1;
    if (esperar_protocolo_da_pru(ctrl) != 0) {
        escrever_estado_remoteproc("stop");
        return SAIDA_ERRO;
    }
    const volatile uint16_t *buffers[BUFFERS_PING_PONG] = {
        (const volatile uint16_t *)p->ddr_map, (const volatile uint16_t *)p->ddr_map + SAMPLES_PER_BUFFER
    };
    volatile uint32_t *prontos[BUFFERS_PING_PONG] = {&ctrl->buffer_0_ready, &ctrl->buffer_1_ready};
    double segundos_por_bloco = (double)SAMPLES_PER_BUFFER * (double)ticks / (double)PRU_CLOCK_HZ;
    double limite = segundos_monotonicos() + 3.0 * segundos_por_bloco + 5.0;
    while (manter_execucao) {
        for (unsigned b = 0; b < BUFFERS_PING_PONG; b++) {
            if (*prontos[b]) {
                memcpy(destino, (const void *)buffers[b], p->bytes_por_buffer);
                *prontos[b] = 0;
                escrever_estado_remoteproc("stop");
                int mudo = amostras_todas_iguais(destino, AMOSTRAS_CONFERIDAS_ADC_MUDO);
                if (mudo) {
                    erro("o ADC não está respondendo: as %u primeiras amostras valem todas 0x%04X. A placa de aquisição "
                         "está na fonte de 5 V (pelo USB ela fica desligada)? Os pinos da PRU estão configurados "
                         "(sudo ./setup.sh)?", AMOSTRAS_CONFERIDAS_ADC_MUDO, destino[0]);
                }
                return mudo ? SAIDA_ADC_MUDO : SAIDA_OK;
            }
        }
        if (segundos_monotonicos() > limite) {
            erro("nenhum bloco chegou em %.0f s (um bloco enche em %.1f s). A PRU está em '%s'? Outro ler_adc pode tê-la "
                 "parado: confira com pgrep ler_adc.", 3.0 * segundos_por_bloco + 5.0, segundos_por_bloco,
                 REMOTEPROC_PRU0_ESTADO);
            escrever_estado_remoteproc("stop");
            return SAIDA_ERRO;
        }
        usleep(2000);
    }
    escrever_estado_remoteproc("stop");
    return SAIDA_INTERROMPIDA;
}

static const char *taxa_legivel(uint32_t taxa, char *texto, size_t tamanho) {
    snprintf(texto, tamanho, "%g kS/s", (double)taxa / 1e3);
    return texto;
}

static void imprimir_relatorio_verificar(const struct opcoes_verificar *o, struct analise_espectral *a, int confirmadas) {
    double lsb = FAIXA_ADC_ESPAN_V[o->faixa] / 65536.0;
    char t[32], t2[32];
    if (confirmadas > 0) {
        printf("\n%s%s● Há supraharmônicos:%s %d %s de %.1f a %.1f kHz\n", ansi(stdout, NEGRITO), ansi(stdout, AMARELO),
               fim_ansi(stdout), confirmadas, plural((unsigned long long)confirmadas, "componente", "componentes"),
               o->de / 1e3, o->ate / 1e3);
        for (int k = 0; k < a[0].num_componentes; k++) {
            const struct componente_espectral *c = &a[0].componentes[k];
            if (c->situacao != COMPONENTE_CONFIRMADA) {
                continue;
            }
            double pino = c->rms_lsb * lsb;
            printf("    %9.3f kHz  %+5.0f dB acima do piso  %8.3f mV rms no pino", c->f_pico / 1e3, c->excesso_db,
                   1e3 * pino);
            if (c->f_fim - c->f_inicio > 2.0 * VERIFICAR_LARGURA_BANDA_HZ + 1.0) {
                printf(" (de %.1f a %.1f kHz)", c->f_inicio / 1e3, c->f_fim / 1e3);
            }
            if (o->ganho > 0.0) {
                double h = ganho_do_filtro_do_adc(c->f_pico);
                printf(", ~%.3g rms na entrada (o filtro do ADC tira %.1f dB aqui)", pino * o->ganho / h,
                       -20.0 * log10(h));
            }
            putchar('\n');
        }
        if (a[0].componentes_demais > 0) {
            printf("    e mais %d (só cabem %d no relatório)\n", a[0].componentes_demais, VERIFICAR_MAX_COMPONENTES);
        }
        if (o->ganho > 0.0) {
            printf("  %s(\"na entrada\": o pino × --ganho %g, na unidade dele, com o filtro do ADC descontado pelo modelo "
                   "do T3f)%s\n", ansi(stdout, FRACO), o->ganho, fim_ansi(stdout));
        }
    } else {
        printf("\n%s%s✓ Sem supraharmônicos%s de %.1f a %.1f kHz (nenhuma banda %.0f dB acima do piso em todas as taxas)\n",
               ansi(stdout, NEGRITO), ansi(stdout, VERDE), fim_ansi(stdout), o->de / 1e3, o->ate / 1e3, o->limiar_db);
    }

    double ja_explicadas[VERIFICAR_MAX_TAXAS * VERIFICAR_MAX_COMPONENTES];
    int n_explicadas = 0, cabecalho_imagem = 0, cabecalho_so = 0;
    for (int i = 0; i < o->num_taxas; i++) {
        for (int k = 0; k < a[i].num_componentes; k++) {
            const struct componente_espectral *c = &a[i].componentes[k];
            if (c->situacao != COMPONENTE_IMAGEM) {
                continue;
            }
            int repetida = 0;
            for (int j = 0; j < n_explicadas; j++) {
                repetida = repetida || fabs(ja_explicadas[j] - c->f_verdadeira) < 2.0 * VERIFICAR_FOLGA_HZ;
            }
            if (repetida) {
                continue;
            }
            ja_explicadas[n_explicadas++] = c->f_verdadeira;
            if (!cabecalho_imagem) {
                printf("  %sImagens de aliasing (não contam: um sinal acima da Nyquist, fora da faixa medida):%s\n",
                       ansi(stdout, FRACO), fim_ansi(stdout));
                cabecalho_imagem = 1;
            }
            printf("    um sinal de ~%.1f kHz:", c->f_verdadeira / 1e3);
            for (int j = 0; j < o->num_taxas; j++) {
                printf("%s %.1f kHz a %s", j ? "," : "", dobrar_na_nyquist(c->f_verdadeira, a[j].fs) / 1e3,
                       taxa_legivel(a[j].taxa, t, sizeof(t)));
            }
            putchar('\n');
        }
    }
    for (int i = 0; i < o->num_taxas; i++) {
        for (int k = 0; k < a[i].num_componentes; k++) {
            const struct componente_espectral *c = &a[i].componentes[k];
            if (c->situacao != COMPONENTE_SO_NESTA_TAXA) {
                continue;
            }
            if (!cabecalho_so) {
                printf("  %sSó numa das taxas (não contam: intermitentes, ou imagens que estas taxas não explicam; "
                       "repita):%s\n", ansi(stdout, FRACO), fim_ansi(stdout));
                cabecalho_so = 1;
            }
            printf("    %.3f kHz a %s, %+.0f dB acima do piso\n", c->f_pico / 1e3, taxa_legivel(a[i].taxa, t2, sizeof(t2)),
                   c->excesso_db);
        }
    }
    if (o->num_taxas == 1) {
        aviso("com uma taxa só, uma imagem de aliasing (um sinal acima de %.0f kHz) contaria como supraharmônico.",
              a[0].nyquist / 1e3);
    }
}

// sudo ./ler_adc verificar [opções]: argv[0] é "verificar".
static int executar_verificacao(int argc, char *argv[], const char *programa) {
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "-h") == 0 || strcmp(argv[i], "--help") == 0) {
            imprimir_ajuda_verificar(programa);
            return SAIDA_OK;
        }
    }
    struct opcoes_verificar o;
    int codigo = analisar_opcoes_verificar(argc, argv, &o);
    if (codigo != SAIDA_OK) {
        return codigo;
    }
    if (geteuid() != 0) {
        erro("o ler_adc precisa de root (a PRU, os pinos e /dev/mem): rode com sudo.");
        return SAIDA_ERRO;
    }
    int codigo_da_trava;                  // a verificação também reinicia a PRU: entra na mesma fila
    pegar_a_trava(0, -1.0, "verificar", &codigo_da_trava);
    if (codigo_da_trava != SAIDA_OK) {
        return codigo_da_trava;
    }
    // O stdout é só do resultado: todo o texto (inclusive o -v da placa) vai para o stderr.
    fflush(stdout);
    int fd_resultado = dup(STDOUT_FILENO);
    if (fd_resultado < 0 || dup2(STDERR_FILENO, STDOUT_FILENO) < 0) {
        erro("não deu para separar o stdout do relatório: %s.", strerror(errno));
        return SAIDA_ERRO;
    }
    cor_stdout = cor_stderr;
    terminal_stdout = 0;

    char t[32];
    printf("%sler_adc verificar%s · firmware %s · canal %d, ±%.2f V · ", ansi(stdout, NEGRITO), fim_ansi(stdout),
           VERSAO_FIRMWARE, o.canal, FAIXA_ADC_ESPAN_V[o.faixa] / 2.0);
    for (int k = 0; k < o.num_taxas; k++) {
        printf("%s%s", k == 0 ? "" : k + 1 == o.num_taxas ? " e " : ", ", taxa_legivel(o.taxas[k], t, sizeof(t)));
    }
    printf(" · %.1f a %.1f kHz · limiar %.0f dB\n", o.de / 1e3, o.ate / 1e3, o.limiar_db);

    struct placa placa;
    if (abrir_placa(&placa) != 0) {
        close(fd_resultado);
        return SAIDA_ERRO;
    }
    static uint16_t bloco[SAMPLES_PER_BUFFER];
    static struct analise_espectral analises[VERIFICAR_MAX_TAXAS];
    for (int k = 0; k < o.num_taxas && codigo == SAIDA_OK; k++) {
        uint32_t ticks = PRU_CLOCK_HZ / o.taxas[k];
        double fs = (double)PRU_CLOCK_HZ / (double)ticks;
        double inicio = segundos_monotonicos();
        codigo = capturar_um_bloco(&placa, &o, ticks, bloco);
        if (codigo != SAIDA_OK) {
            break;
        }
        unsigned long long saturadas = 0;
        for (size_t i = VERIFICAR_DESCARTE; i < SAMPLES_PER_BUFFER; i++) {
            saturadas += bloco[i] == 0u || bloco[i] == 0xFFFFu;
        }
        if (saturadas > 0) {
            erro("o canal %d saturou a %u S/s: %llu %s no fundo de escala de ±%.2f V. Os cortes criam harmônicos que "
                 "pareceriam supraharmônicos: %s", o.canal, o.taxas[k], saturadas, plural(saturadas, "amostra", "amostras"),
                 FAIXA_ADC_ESPAN_V[o.faixa] / 2.0, o.faixa == ADS8688_FAIXA_2_5_VREF
                 ? "é a maior faixa do ADC, reduza o sinal na entrada." : "use uma faixa maior (--faixa-adc).");
            codigo = SAIDA_ERRO;
            break;
        }
        double capturado = segundos_monotonicos();
        analisar_bloco(bloco, SAMPLES_PER_BUFFER, fs, o.de, o.limiar_db, &analises[k]);
        analises[k].taxa = o.taxas[k];
        double piso_pino = analises[k].piso_mediano_lsb * FAIXA_ADC_ESPAN_V[o.faixa] / 65536.0;
        printf("  %s: 1 bloco (%.2f s; captura em %.1f s, análise em %.1f s), piso de %.3f LSB rms por banda de 200 Hz "
               "(%.1f µV no pino), %d %s\n", taxa_legivel(o.taxas[k], t, sizeof(t)),
               (double)SAMPLES_PER_BUFFER / fs, capturado - inicio, segundos_monotonicos() - capturado,
               analises[k].piso_mediano_lsb, 1e6 * piso_pino, analises[k].num_componentes + analises[k].componentes_demais,
               plural((unsigned long long)(analises[k].num_componentes + analises[k].componentes_demais),
                      "banda ou grupo acima do limiar", "bandas ou grupos acima do limiar"));
        if (verboso) {
            for (int i = 0; i < VERIFICAR_MAIS_ALTAS && analises[k].mais_altas_db[i] > -1e8; i++) {
                printf("      %s%8.1f kHz  %+5.1f dB acima do piso%s\n", ansi(stdout, FRACO),
                       analises[k].mais_altas_hz[i] / 1e3, analises[k].mais_altas_db[i], fim_ansi(stdout));
            }
        }
    }
    fechar_placa(&placa);
    if (codigo != SAIDA_OK) {
        close(fd_resultado);
        return codigo;
    }

    int confirmadas = classificar_componentes(analises, o.num_taxas, o.de, o.ate);
    imprimir_relatorio_verificar(&o, analises, confirmadas);
    fflush(stdout);
    char resultado[4];
    int n = snprintf(resultado, sizeof(resultado), "%d\n", confirmadas > 0);
    if (write(fd_resultado, resultado, (size_t)n) != n) {
        erro("não deu para escrever o resultado: %s.", strerror(errno));
        close(fd_resultado);
        return SAIDA_ERRO;
    }
    close(fd_resultado);
    return SAIDA_OK;
}

// =====================================================================================================================
// main
// =====================================================================================================================

// =====================================================================================================================
// resumo: o sinal de cada canal de uma captura (./ler_adc resumo ARQUIVO.bin), sem a placa e sem root
// =====================================================================================================================
// Lê o cabeçalho e as primeiras N amostras brutas do .bin e escreve uma linha por canal, na ordem do cabeçalho:
//     canal mínimo máximo média rms_ac vpp saturadas constante frequência
// em volts no pino e em Hz. A frequência vem das subidas pelo meio do sinal (entre o mínimo e o máximo), com 10 % do
// pico a pico de histerese e interpoladas entre duas amostras; "nan" sem um sinal periódico claro (menos de 16 LSB de
// pico a pico ou menos de 4 subidas). São os números do medir_sinal e do estatisticas_do_canal do coleta/comum.sh (o
// od e o awk, ~0,6 s por captura no computador e bem mais no Cortex-A8), em duas passadas pelo arquivo, sem guardar as
// amostras. tests/firmware/test_ler_adc_resumo.py confere os dois contra o NumPy.
#define RESUMO_AMOSTRAS_PADRAO 262144ull
#define RESUMO_LOTE 65536u               // amostras brutas lidas de uma vez

struct canal_do_resumo {
    uint64_t n, saturadas;
    int minimo, maximo;
    double soma, soma2;
    // a segunda passada: as subidas pelo meio
    double meio, histerese, t0, t1;
    int anterior, armado;
    uint64_t subidas, indice;
};

static void imprimir_ajuda_resumo(const char *argv0) {
    const char *programa = strrchr(argv0, '/') ? strrchr(argv0, '/') + 1 : argv0;
    printf("%sUso:%s ./%s resumo ARQUIVO.bin [opções]\n"
           "\n"
           "O sinal de cada canal de uma captura, sem a placa: uma linha por canal, na ordem do cabeçalho,\n"
           "  canal mínimo máximo média rms_ac vpp saturadas constante frequência\n"
           "em volts no pino e em Hz (\"nan\" sem um sinal periódico claro; constante = 1: o ADC mudo).\n"
           "\n"
           "%sOpções%s\n"
           "  --amostras N   as primeiras N amostras brutas, de todos os canais (padrão: %llu; 0 = todas)\n"
           "  --canal C      só o canal C\n"
           "  --faixa V      a faixa total em volts, no lugar da do cabeçalho (20.48, 10.24 ou 5.12)\n"
           "  --taxa HZ      a taxa total, no lugar da pedida no cabeçalho\n"
           "  -h, --help     esta ajuda\n",
           ansi(stdout, NEGRITO), fim_ansi(stdout), programa, ansi(stdout, NEGRITO), fim_ansi(stdout),
           RESUMO_AMOSTRAS_PADRAO);
}

// Uma passada pelas primeiras ``limite`` amostras brutas (0 = todas): a primeira junta o mínimo, o máximo e as somas;
// a segunda, as subidas. Devolve 0, ou -1 com o erro impresso.
static int passar_pelo_resumo(FILE *f, long inicio, uint64_t limite, uint32_t nc, struct canal_do_resumo *c,
                              int segunda, const char *caminho) {
    static uint16_t lote[RESUMO_LOTE];
    if (fseek(f, inicio, SEEK_SET) != 0) {
        erro("não deu para ler %s: %s.", caminho, strerror(errno));
        return -1;
    }
    uint64_t k = 0;
    while (limite == 0 || k < limite) {
        size_t pedir = RESUMO_LOTE;
        if (limite != 0 && limite - k < pedir) {
            pedir = (size_t)(limite - k);
        }
        size_t lidas = fread(lote, sizeof(uint16_t), pedir, f);
        for (size_t j = 0; j < lidas; j++, k++) {
            struct canal_do_resumo *x = &c[k % nc];
            int v = lote[j];
            if (!segunda) {
                if (x->n == 0 || v < x->minimo) x->minimo = v;
                if (x->n == 0 || v > x->maximo) x->maximo = v;
                x->soma += v;
                x->soma2 += (double)v * v;
                x->saturadas += (v == 0 || v == 65535);
                x->n++;
                continue;
            }
            if (x->histerese > 0 && x->indice > 0) {
                if (x->anterior < x->meio - x->histerese) x->armado = 1;
                if (x->armado && x->anterior < x->meio && v >= x->meio) {
                    double t = (double)(x->indice - 1) + (x->meio - x->anterior) / (double)(v - x->anterior);
                    if (x->subidas == 0) x->t0 = t;
                    x->t1 = t;
                    x->subidas++;
                    x->armado = 0;
                }
            }
            x->anterior = v;
            x->indice++;
        }
        if (lidas < pedir) {
            if (ferror(f)) {
                erro("não deu para ler %s: %s.", caminho, strerror(errno));
                return -1;
            }
            break;                         // o fim do arquivo (uma captura mais curta que N)
        }
    }
    return 0;
}

static int executar_resumo(int argc, char *argv[], const char *programa) {
    const char *caminho = NULL;
    uint64_t limite = RESUMO_AMOSTRAS_PADRAO;
    int so_canal = -1;
    double faixa = 0.0, taxa = 0.0;
    for (int i = 1; i < argc; i++) {
        const char *a = argv[i], *v = NULL;
        if (strcmp(a, "-h") == 0 || strcmp(a, "--help") == 0) {
            imprimir_ajuda_resumo(programa);
            return SAIDA_OK;
        }
        if (a[0] != '-') {
            if (caminho != NULL) {
                erro("argumento a mais: '%s' (o resumo lê um .bin só; veja resumo --help).", a);
                return SAIDA_USO;
            }
            caminho = a;
            continue;
        }
        if (strcmp(a, "--amostras") != 0 && strcmp(a, "--canal") != 0 && strcmp(a, "--faixa") != 0
            && strcmp(a, "--taxa") != 0) {
            erro("opção desconhecida '%s' para o resumo (veja resumo --help).", a);
            return SAIDA_USO;
        }
        if ((v = valor_da_opcao(argc, argv, &i)) == NULL) {
            return SAIDA_USO;
        }
        char *fim;
        if (strcmp(a, "--amostras") == 0) {
            errno = 0;
            unsigned long long n = strtoull(v, &fim, 10);
            if (fim == v || *fim != '\0' || errno != 0 || v[0] == '-') {
                erro("--amostras '%s': use um inteiro (0 = todas).", v);
                return SAIDA_USO;
            }
            limite = n;
        } else if (strcmp(a, "--canal") == 0) {
            long n = strtol(v, &fim, 10);
            if (fim == v || *fim != '\0' || n < 0 || n >= ADS8688_MAX_CANAIS) {
                erro("--canal '%s': use um canal de 0 a %d.", v, ADS8688_MAX_CANAIS - 1);
                return SAIDA_USO;
            }
            so_canal = (int)n;
        } else {
            double x = strtod(v, &fim);
            if (fim == v || *fim != '\0' || !(x > 0) || !isfinite(x)) {
                erro("%s '%s': use um número positivo.", a, v);
                return SAIDA_USO;
            }
            *(strcmp(a, "--faixa") == 0 ? &faixa : &taxa) = x;
        }
    }
    if (caminho == NULL) {
        erro("falta o .bin (./ler_adc resumo ARQUIVO.bin; veja resumo --help).");
        return SAIDA_USO;
    }
    FILE *f = fopen(caminho, "rb");
    if (f == NULL) {
        erro("não deu para abrir %s: %s.", caminho, strerror(errno));
        return SAIDA_ERRO;
    }
    struct cabecalho_arquivo_campos cab;
    if (fread(&cab, sizeof(cab), 1, f) != 1 || memcmp(cab.magic, CABECALHO_MAGIC, 4) != 0) {
        erro("%s não é um .bin do ler_adc (o cabeçalho não começa com SHAN).", caminho);
        fclose(f);
        return SAIDA_ERRO;
    }
    uint32_t tamanho = cab.versao_cabecalho >= 9 ? cab.tamanho_cabecalho : CABECALHO_TAMANHO_V8;
    uint32_t nc = cab.num_canais;
    if (nc < 1 || nc > ADS8688_MAX_CANAIS || tamanho < CABECALHO_TAMANHO_V8 || tamanho > (1u << 20)) {
        erro("%s: o cabeçalho não vale (%u canais, %u bytes).", caminho, nc, tamanho);
        fclose(f);
        return SAIDA_ERRO;
    }
    int posicao = -1;
    for (uint32_t k = 0; k < nc; k++) {
        posicao = (int)cab.lista_canais[k] == so_canal ? (int)k : posicao;
    }
    if (so_canal >= 0 && posicao < 0) {
        erro("o canal %d não está na captura %s.", so_canal, caminho);
        fclose(f);
        return SAIDA_USO;
    }
    struct canal_do_resumo c[ADS8688_MAX_CANAIS];
    memset(c, 0, sizeof(c));
    int codigo = SAIDA_OK;
    if (passar_pelo_resumo(f, (long)tamanho, limite, nc, c, 0, caminho) != 0) {
        codigo = SAIDA_ERRO;
    } else {
        for (uint32_t k = 0; k < nc; k++) {
            int pp = c[k].maximo - c[k].minimo;
            c[k].meio = (c[k].minimo + c[k].maximo) / 2.0;
            c[k].histerese = c[k].n > 0 && pp >= 16 ? 0.1 * pp : 0.0;
        }
        if (passar_pelo_resumo(f, (long)tamanho, limite, nc, c, 1, caminho) != 0) {
            codigo = SAIDA_ERRO;
        }
    }
    fclose(f);
    if (codigo != SAIDA_OK) {
        return codigo;
    }
    double taxa_por_canal = (taxa > 0 ? taxa : (double)cab.frequencia_hz) / nc;
    for (uint32_t k = 0; k < nc; k++) {
        if (posicao >= 0 && (int)k != posicao) {
            continue;
        }
        struct canal_do_resumo *x = &c[k];
        double span = faixa;
        if (span <= 0) {
            uint8_t cf = cab.versao_cabecalho >= 3 ? cab.faixa_adc_por_canal[k] : FAIXA_ADC_NAO_USADA;
            span = cf < FAIXA_ADC_NUM_CODIGOS ? FAIXA_ADC_ESPAN_V[cf] : FAIXA_ADC_ESPAN_V[FAIXA_ADC_PADRAO];
        }
        if (x->n == 0) {
            printf("%u nan nan nan nan nan 0 1 nan\n", cab.lista_canais[k]);
            continue;
        }
        double lsb = span / 65536.0, media = x->soma / (double)x->n;
        double var = x->soma2 / (double)x->n - media * media;
        if (var < 0) var = 0;
        printf("%u %.6f %.6f %.6f %.6f %.6f %llu %d ", cab.lista_canais[k], (x->minimo - 32768) * lsb,
               (x->maximo - 32768) * lsb, (media - 32768) * lsb, sqrt(var) * lsb, (x->maximo - x->minimo) * lsb,
               (unsigned long long)x->saturadas, x->maximo == x->minimo);
        if (x->subidas >= 4 && x->t1 > x->t0 && taxa_por_canal > 0) {
            printf("%.3f\n", (double)(x->subidas - 1) * taxa_por_canal / (x->t1 - x->t0));
        } else {
            printf("nan\n");
        }
    }
    return SAIDA_OK;
}

// =====================================================================================================================
// A fila de blocos na RAM e a thread de gravação [BLOCO CONFIGURÁVEL, 05/12/2026]
// =====================================================================================================================
// A thread principal só COPIA: vê o buffer pronto, copia-o da DDR para uma vaga da fila, lê os contadores e devolve o
// buffer à PRU. Gravar (no cartão, ou no stdout da saída contínua) é de outra thread, que esvazia a fila. Um cartão ou
// um cabo USB que trave por alguns segundos enche a fila, e não o buffer da PRU. Antes, a folga contra essa trava era o
// outro buffer (~2 blocos: 5 s a 400 kS/s com o bloco de 1.048.576 amostras); com o bloco de 0,25 s ela seria de meio
// segundo. A fila tem até FILA_BYTES (~40 s a 400 kS/s; ~14 min a 20 kS/s), qualquer que seja o tamanho do bloco.
#define FILA_BYTES (32u * 1024u * 1024u)
#define FILA_BLOCOS_MIN 4u
#define FILA_BLOCOS_MAX 4096u

struct bloco_da_fila {
    uint16_t *amostras;
    double visto;                              // segundos_monotonicos() quando o bloco foi visto pronto
    struct timespec visto_no_relogio;          // o mesmo instante, no relógio do sistema
    struct contadores_integridade contadores;  // lidos com a cópia, antes de devolver o buffer à PRU
    unsigned buffer;                           // 0 ou 1 (o A ou o B)
};

struct fila_de_blocos {
    pthread_mutex_t trava;
    pthread_cond_t mudou;
    struct bloco_da_fila *blocos;
    uint16_t *memoria;
    unsigned capacidade, primeiro, quantos, maior_ocupacao;
    int sem_mais_blocos;      // a thread principal não põe mais nada: a gravação esvazia a fila e termina
    int gravacao_parou;       // a gravação falhou (o disco, a saída, o ADC mudo): a thread principal para de copiar
    int encheu;               // a thread principal esperou uma vaga (a gravação não acompanhou): o aviso, uma vez
};

// A fila, com a memória tocada (alocada de verdade antes de a PRU começar: nada de faltar memória no meio da
// captura). Com pouca memória livre, uma fila menor. 0, ou -1 com o erro impresso.
static int abrir_fila(struct fila_de_blocos *f, size_t bytes_por_bloco, uint32_t memoria_disponivel_kib) {
    memset(f, 0, sizeof(*f));
    size_t teto = FILA_BYTES;
    if (memoria_disponivel_kib != VALOR_DESCONHECIDO && (size_t)memoria_disponivel_kib / 4u * 1024u < teto) {
        teto = (size_t)memoria_disponivel_kib / 4u * 1024u;      // no máximo 1/4 da memória livre
    }
    size_t capacidade = teto / bytes_por_bloco;
    capacidade = capacidade < FILA_BLOCOS_MIN ? FILA_BLOCOS_MIN : capacidade > FILA_BLOCOS_MAX ? FILA_BLOCOS_MAX : capacidade;
    for (; capacidade >= 2u && f->memoria == NULL; capacidade /= 2u) {
        f->memoria = malloc(capacidade * bytes_por_bloco);
        if (f->memoria != NULL) {
            f->capacidade = (unsigned)capacidade;
        }
    }
    f->blocos = f->memoria != NULL ? calloc(f->capacidade, sizeof(*f->blocos)) : NULL;
    if (f->blocos == NULL) {
        erro("não deu para reservar a memória da fila de gravação (%zu bytes por bloco).", bytes_por_bloco);
        free(f->memoria);
        return -1;
    }
    memset(f->memoria, 0, (size_t)f->capacidade * bytes_por_bloco);
    for (unsigned k = 0; k < f->capacidade; k++) {
        f->blocos[k].amostras = f->memoria + (size_t)k * (bytes_por_bloco / sizeof(uint16_t));
    }
    pthread_mutex_init(&f->trava, NULL);
    pthread_cond_init(&f->mudou, NULL);
    return 0;
}

static void fechar_fila(struct fila_de_blocos *f) {
    pthread_cond_destroy(&f->mudou);
    pthread_mutex_destroy(&f->trava);
    free(f->blocos);
    free(f->memoria);
}

// A próxima vaga (a thread principal copia o bloco nela e chama publicar_na_fila), esperando a gravação liberar uma
// se a fila está cheia. NULL: a captura vai parar (a gravação parou, ou um sinal chegou durante a espera).
static struct bloco_da_fila *vaga_da_fila(struct fila_de_blocos *f) {
    pthread_mutex_lock(&f->trava);
    while (f->quantos == f->capacidade && !f->gravacao_parou && manter_execucao) {
        f->encheu = 1;
        struct timespec ate;
        clock_gettime(CLOCK_REALTIME, &ate);
        ate.tv_nsec += 50000000L;                    // de 50 em 50 ms, para ver um sinal
        if (ate.tv_nsec >= 1000000000L) {
            ate.tv_sec++;
            ate.tv_nsec -= 1000000000L;
        }
        pthread_cond_timedwait(&f->mudou, &f->trava, &ate);
    }
    struct bloco_da_fila *vaga = NULL;
    if (!f->gravacao_parou && f->quantos < f->capacidade) {
        vaga = &f->blocos[(f->primeiro + f->quantos) % f->capacidade];
    }
    pthread_mutex_unlock(&f->trava);
    return vaga;
}

static void publicar_na_fila(struct fila_de_blocos *f) {
    pthread_mutex_lock(&f->trava);
    f->quantos++;
    if (f->quantos > f->maior_ocupacao) {
        f->maior_ocupacao = f->quantos;
    }
    pthread_cond_broadcast(&f->mudou);
    pthread_mutex_unlock(&f->trava);
}

static int a_gravacao_parou(struct fila_de_blocos *f) {
    pthread_mutex_lock(&f->trava);
    int parou = f->gravacao_parou;
    pthread_mutex_unlock(&f->trava);
    return parou;
}

static void nada_mais_na_fila(struct fila_de_blocos *f) {
    pthread_mutex_lock(&f->trava);
    f->sem_mais_blocos = 1;
    pthread_cond_broadcast(&f->mudou);
    pthread_mutex_unlock(&f->trava);
}

// O bloco mais antigo da fila, esperando um chegar. NULL: a fila acabou (vazia e sem mais blocos). ocupacao: os
// blocos na fila agora (com este); encheu: a thread principal esperou uma vaga desde a última vez (zerado aqui).
static struct bloco_da_fila *proximo_da_fila(struct fila_de_blocos *f, unsigned *ocupacao, int *encheu) {
    pthread_mutex_lock(&f->trava);
    while (f->quantos == 0 && !f->sem_mais_blocos) {
        pthread_cond_wait(&f->mudou, &f->trava);
    }
    struct bloco_da_fila *bloco = f->quantos > 0 ? &f->blocos[f->primeiro] : NULL;
    *ocupacao = f->quantos;
    *encheu = f->encheu;
    f->encheu = 0;
    pthread_mutex_unlock(&f->trava);
    return bloco;
}

static void liberar_da_fila(struct fila_de_blocos *f) {
    pthread_mutex_lock(&f->trava);
    f->primeiro = (f->primeiro + 1u) % f->capacidade;
    f->quantos--;
    pthread_cond_broadcast(&f->mudou);
    pthread_mutex_unlock(&f->trava);
}

static void parar_a_gravacao(struct fila_de_blocos *f) {
    pthread_mutex_lock(&f->trava);
    f->gravacao_parou = 1;
    pthread_cond_broadcast(&f->mudou);
    pthread_mutex_unlock(&f->trava);
}

// O que a thread de gravação recebe e o que ela produz (a thread principal só lê o produto depois do join).
struct gravacao {
    struct fila_de_blocos *fila;
    const struct configuracao *config;
    volatile struct shared_control *ctrl;
    int fluxo;
    FILE *arquivo;
    size_t bytes_por_bloco;
    double segundos_por_bloco, instante_da_largada;
    struct resultado *resultado;
    struct contadores_integridade *integridade;
    uint32_t crc_amostras;
    struct timespec fim_captura;
    double instante_primeiro, instante_ultimo;
    uint16_t valor_mudo;
};

// A thread de gravação: cada bloco da fila vai para o disco (ou para o stdout), na ordem, com as estatísticas, o CRC,
// a conferência da integridade e a linha de progresso. Um erro para a captura inteira (parar_a_gravacao). Depois de um
// sinal, ela esvazia a fila: os blocos já copiados são da captura e vão para o arquivo.
static void *gravar_os_blocos(void *argumento) {
    struct gravacao *g = argumento;
    sigset_t todos;
    sigfillset(&todos);
    pthread_sigmask(SIG_BLOCK, &todos, NULL);        // os sinais (Ctrl+C, o Parar) ficam com a thread principal
    const struct configuracao *config = g->config;
    struct resultado *r = g->resultado;
    struct bloco_da_fila *bloco;
    unsigned ocupacao;
    int encheu;
    while ((bloco = proximo_da_fila(g->fila, &ocupacao, &encheu)) != NULL) {
        if (encheu) {
            aviso("a fila de gravação encheu (%u blocos, %.0f s): o %s não acompanhou a captura. Se a PRU encher os "
                  "dois buffers antes de uma vaga, o fim acusa os buffers sobrescritos.", g->fila->capacidade,
                  g->fila->capacidade * g->segundos_por_bloco, config->continua ? "envio" : "disco");
        }
        const uint16_t *amostras = bloco->amostras;
        int mudo = amostras_todas_iguais(amostras, AMOSTRAS_CONFERIDAS_ADC_MUDO);
        size_t gravadas = config->amostras_por_bloco;
        double comeco = segundos_monotonicos();
        int falhou = config->continua
                     ? enviar(g->fluxo, amostras, g->bytes_por_bloco) != 0
                     : (gravadas = fwrite(amostras, sizeof(uint16_t), config->amostras_por_bloco, g->arquivo))
                       != config->amostras_por_bloco;
        int erro_da_gravacao = errno;
        double gasto = segundos_monotonicos() - comeco;
        r->pior_gravacao_s = gasto > r->pior_gravacao_s ? gasto : r->pior_gravacao_s;
        r->soma_gravacao_s += gasto;
        if (falhou && config->continua && saida_se_foi(erro_da_gravacao)) {
            if (erro_da_gravacao == EPIPE) {
                erro("a saída fechou no bloco %llu: quem recebia a captura parou (a conexão caiu?). A captura "
                     "foi encerrada; do outro lado, ela vai até o último bloco que chegou inteiro.", r->blocos + 1);
            } else {
                erro("a saída não andou por %.0f s no bloco %llu: quem recebia a captura sumiu (a conexão caiu "
                     "sem aviso?). A captura foi encerrada; do outro lado, ela vai até o último bloco que chegou "
                     "inteiro.", manter_execucao ? ESPERA_DA_SAIDA_S : ESPERA_DA_SAIDA_PARANDO_S, r->blocos + 1);
            }
            r->saida_fechada = 1;
            manter_execucao = 0;
            parar_a_gravacao(g->fila);
            break;
        }
        if (falhou) {
            erro("a gravação do bloco %llu parou em %zu de %u amostras (%s): disco cheio? A captura foi "
                 "encerrada.", r->blocos + 1, gravadas, config->amostras_por_bloco, strerror(erro_da_gravacao));
            r->erro_escrita = 1;
            manter_execucao = 0;
            parar_a_gravacao(g->fila);
            break;
        }
        acumular_estatisticas(amostras, config->amostras_por_bloco, config->num_canais, r->amostras, r->canais);
        r->blocos++;
        r->amostras += gravadas;
        g->crc_amostras = atualizar_crc32(g->crc_amostras, amostras, g->bytes_por_bloco);
        g->fim_captura = bloco->visto_no_relogio;
        // [11/11/2026] O relógio da taxa medida é o do instante em que o bloco foi VISTO pronto (a thread principal o
        // marca antes da cópia), e não o de depois da gravação.
        g->instante_ultimo = bloco->visto;
        if (r->blocos == 1) {
            g->instante_primeiro = bloco->visto;
        }
        conferir_integridade(&bloco->contadores, g->integridade);
        if (progresso_json) {
            char saturadas_json[200];
            unsigned long long saturadas[ADS8688_MAX_CANAIS];
            for (int k = 0; k < config->num_canais; k++) {
                saturadas[k] = (unsigned long long)r->canais[k].saturadas;
            }
            const struct contadores_integridade *c = g->integridade;
            progresso("bloco", ",\"bloco\":%llu,\"blocos\":%llu,\"amostras\":%llu,\"t_s\":%.6f,"
                      "\"gravacao_ms\":%.1f,\"fila\":%u,\"amostras_atrasadas\":%u,\"buffers_sobrescritos\":%u,"
                      "\"quadros_preambulo_ruim\":%u,\"folga_minima_ciclos\":%u,\"atraso_maximo_ciclos\":%u,"
                      "\"divergencias_fase_a\":%u,\"divergencias_fase_c\":%u,\"ciclos_rebase\":%u,"
                      "\"saturadas\":%s",
                      r->blocos, config->blocos, r->amostras, bloco->visto - g->instante_da_largada,
                      1e3 * gasto, ocupacao, c->amostras_atrasadas, c->buffers_sobrescritos,
                      c->quadros_preambulo_ruim, c->folga_minima_ciclos, c->atraso_maximo_ciclos,
                      c->divergencias_fase_a, c->divergencias_fase_c, g->ctrl->ciclos_rebase,
                      lista_json(saturadas_json, sizeof(saturadas_json), saturadas, config->num_canais));
        }
        if (mudo) {
            g->valor_mudo = amostras[0];
            r->adc_mudo = 1;
            manter_execucao = 0;
            parar_a_gravacao(g->fila);
            break;
        }
        if (!terminal_stdout) {
            detalhe("bloco %llu gravado (buffer %c, %.0f ms; %u na fila)", r->blocos, 'A' + bloco->buffer,
                    1e3 * gasto, ocupacao - 1u);
        }
        mostrar_progresso(r->blocos, config->blocos, g->segundos_por_bloco);
        liberar_da_fila(g->fila);
    }
    return NULL;
}

int main(int argc, char *argv[]) {
    instalar_sinais();
    setvbuf(stdout, NULL, _IOLBF, 0);   // num log (2>&1), stdout e stderr na ordem em que aconteceram

    terminal_stdout = isatty(STDOUT_FILENO);
    cor_stdout = pode_usar_cor(STDOUT_FILENO);
    cor_stderr = pode_usar_cor(STDERR_FILENO);

    if (argc > 1 && strcmp(argv[1], "verificar") == 0) {
        return executar_verificacao(argc - 1, argv + 1, argv[0]);
    }
    if (argc > 1 && (strcmp(argv[1], "resumo") == 0 || strcmp(argv[1], "--resumo") == 0)) {
        return executar_resumo(argc - 1, argv + 1, argv[0]);
    }
    for (int i = 1; i < argc; i++) {
        if (strcmp(argv[i], "-h") == 0 || strcmp(argv[i], "--help") == 0) {
            imprimir_ajuda(argv[0]);
            return SAIDA_OK;
        }
    }

    struct configuracao config;
    int codigo = analisar_argumentos(argc, argv, &config);
    if (codigo != SAIDA_OK) {
        return codigo;
    }
    if (geteuid() != 0) {
        erro("o ler_adc precisa de root (a PRU, os pinos e /dev/mem): rode com sudo.");
        return SAIDA_ERRO;
    }
    // Uma captura por vez: a trava antes de tocar na PRU, aberta até o fim (o sistema a solta quando o processo acaba).
    int codigo_da_trava;
    pegar_a_trava(config.sem_fila, config.espera_maxima_s, config.continua ? "-" : config.arquivo, &codigo_da_trava);
    if (codigo_da_trava != SAIDA_OK) {
        return codigo_da_trava;
    }
    // -o -: daqui em diante o fd 1 é o stderr, e a captura vai pela cópia do stdout de quem chamou.
    int fluxo = -1;
    if (config.continua && (fluxo = abrir_saida_continua()) < 0) {
        erro("não deu para preparar a saída contínua no stdout (%s).", strerror(errno));
        return SAIDA_ERRO;
    }
    double segundos_por_bloco = (double)config.amostras_por_bloco * (double)config.ticks / (double)PRU_CLOCK_HZ;
    size_t bytes_por_bloco = (size_t)config.amostras_por_bloco * sizeof(uint16_t);
    struct sistema sistema;
    ler_sistema(&sistema);
    imprimir_configuracao(&config, &sistema, segundos_por_bloco);

    // --- Placa --------------------------------------------------------------------------------------------------------
    struct placa placa;
    if (abrir_placa(&placa) != 0) {
        return SAIDA_ERRO;
    }
    size_t bytes_por_buffer = placa.bytes_por_buffer;
    int mem_fd = placa.mem_fd;
    void *ctrl_map = placa.ctrl_map, *ddr_map = placa.ddr_map;
    volatile struct shared_control *ctrl = placa.ctrl;
    const volatile uint16_t *buffers[BUFFERS_PING_PONG] = {
        (const volatile uint16_t *)ddr_map, (const volatile uint16_t *)ddr_map + SAMPLES_PER_BUFFER
    };
    volatile uint32_t *prontos[BUFFERS_PING_PONG] = {&ctrl->buffer_0_ready, &ctrl->buffer_1_ready};

    // A fila de gravação, antes de a PRU começar (a memória tocada: nada de faltar no meio da captura).
    struct fila_de_blocos fila;
    if (abrir_fila(&fila, bytes_por_bloco, sistema.memoria_disponivel_kib) != 0) {
        fechar_placa(&placa);
        return SAIDA_ERRO;
    }
    detalhe("fila de gravação: %u blocos (%.1f MiB, %.1f s)", fila.capacidade,
            (double)fila.capacidade * (double)bytes_por_bloco / 1048576.0, fila.capacidade * segundos_por_bloco);

    if (reiniciar_pru_antes_da_captura(ctrl) != 0) {
        fechar_placa(&placa);
        return SAIDA_ERRO;
    }

    // A PRU lê a configuração só depois de config_ready = 1. O versao_protocolo_pru já está em 0 (o aviso de "pronta").
    escrever_configuracao_da_pru(ctrl, bytes_por_buffer, config.ticks, config.mascara, config.range_sel,
                                 config.atrasos_cs, config.modo_spi, config.amostras_por_bloco);
    // [11/11/2026] O instante do cabeçalho é o de agora, quando o ARM solta a PRU: a 1ª amostra sai poucos ms depois
    // (a configuração do ADC e a espera de acomodação da PRU). Até aqui era o do começo do programa, antes de a PRU ser
    // reiniciada: de 60 a 600 ms adiantado, mais que a fração de segundo que o cabeçalho v8 guarda.
    struct timespec inicio_captura = {config.instante, (long)config.instante_ns};
    clock_gettime(CLOCK_REALTIME, &inicio_captura);     // se falhar, fica o instante do começo do programa
    double instante_da_largada = segundos_monotonicos();
    ctrl->config_ready = 1;

    if (esperar_protocolo_da_pru(ctrl) != 0) {
        return abortar_captura(NULL, ddr_map, bytes_por_buffer * BUFFERS_PING_PONG, ctrl_map, mem_fd);
    }
    detalhe("PRU reiniciada e configurada (protocolo %u)", VERSAO_PROTOCOLO_PRU);

    // --- Arquivo -------------------------------------------------------------------------------------------------------
    // Na saída contínua o disco é o de quem recebe, que o ler_adc não vê: os campos do disco ficam "desconhecido".
    FILE *arquivo = NULL;
    if (!config.continua && (arquivo = fopen(config.arquivo, "wb")) == NULL) {
        erro("não deu para criar '%s': %s%s.", config.arquivo, strerror(errno),
             errno == ENOENT ? " (a pasta existe? crie-a com mkdir -p)" : "");
        return abortar_captura(NULL, ddr_map, bytes_por_buffer * BUFFERS_PING_PONG, ctrl_map, mem_fd);
    }
    struct statvfs disco;
    uint32_t disco_total_kib = VALOR_DESCONHECIDO, disco_livre_kib = VALOR_DESCONHECIDO;
    if (!config.continua) {
        espaco_em_disco(fstatvfs(fileno(arquivo), &disco) == 0, &disco, &disco_total_kib, &disco_livre_kib);
        detalhe("disco da captura: %.2f de %.2f GiB livres", gib(disco_livre_kib), gib(disco_total_kib));
    }
    if (config.blocos != 0 && disco_livre_kib != VALOR_DESCONHECIDO) {
        double precisa_kib = ((double)CABECALHO_TAMANHO_TOTAL +
                              (double)config.blocos * (double)bytes_por_bloco) / 1024.0;
        if ((double)disco_livre_kib < precisa_kib) {
            aviso("a captura precisa de %.0f MiB e o disco de '%s' tem %.0f MiB livres: ela vai parar quando ele "
                  "encher.", precisa_kib / 1024.0, config.arquivo, (double)disco_livre_kib / 1024.0);
        }
    }

    struct cabecalho_arquivo cabecalho;
    memset(&cabecalho, 0, sizeof(cabecalho));     // padding e campos não usados determinísticos (o CRC também)
    struct cabecalho_arquivo_campos *h = &cabecalho.campos;
    memcpy(h->magic, CABECALHO_MAGIC, sizeof(h->magic));
    h->versao_cabecalho = CABECALHO_VERSAO;
    h->tamanho_cabecalho = (uint32_t)sizeof(cabecalho);
    h->timestamp_unix = (uint64_t)inicio_captura.tv_sec;
    h->timestamp_ns = (uint32_t)inicio_captura.tv_nsec;
    h->frequencia_hz = config.frequencia;
    h->auto_seq_mask = config.mascara;
    h->num_canais = (uint32_t)config.num_canais;
    memset(h->lista_canais, 0xFF, sizeof(h->lista_canais));
    for (int k = 0; k < config.num_canais; k++) {
        h->lista_canais[k] = (uint8_t)config.canais[k];
    }
    h->samples_per_buffer = config.amostras_por_bloco;
    h->bytes_por_amostra = (uint32_t)sizeof(uint16_t);
    h->pru_clock_hz = PRU_CLOCK_HZ;
    h->sample_period_ticks = config.ticks;
    h->primeira_amostra_descartada = 0u;
    h->duracao_pedida_segundos = config.duracao_pedida;
    if (config.titulo) {
        memcpy(h->titulo, config.titulo, strlen(config.titulo) + 1);
    }
    if (config.descricao) {
        memcpy(h->descricao, config.descricao, strlen(config.descricao) + 1);
    }
    memcpy(h->grandeza_por_canal, config.grandezas, sizeof(h->grandeza_por_canal));
    memcpy(h->sonda_id_por_canal, config.sondas, sizeof(h->sonda_id_por_canal));
    memcpy(h->faixa_adc_por_canal, config.faixas, sizeof(h->faixa_adc_por_canal));
    memcpy(h->atraso_cs_iteracoes, config.atrasos_cs, sizeof(h->atraso_cs_iteracoes));
    snprintf(h->versao_firmware, sizeof(h->versao_firmware), "%s", VERSAO_FIRMWARE);
    h->buffers_ping_pong = BUFFERS_PING_PONG;
    h->modo_spi = config.modo_spi;
    memcpy(h->kernel, sistema.kernel, sizeof(h->kernel));
    memcpy(h->sistema_operacional, sistema.sistema_operacional, sizeof(h->sistema_operacional));
    memcpy(h->placa, sistema.placa, sizeof(h->placa));
    h->relogio_sincronizado = sistema.relogio_sincronizado;
    h->uptime_s = sistema.uptime_s;
    h->carga_1min_milesimos = sistema.carga_1min_milesimos;
    h->memoria_disponivel_kib = sistema.memoria_disponivel_kib;
    h->disco_programa_total_kib = sistema.disco_programa_total_kib;
    h->disco_programa_livre_kib = sistema.disco_programa_livre_kib;
    h->disco_saida_total_kib = disco_total_kib;
    h->disco_saida_livre_kib = disco_livre_kib;
    h->disco_saida_livre_fim_kib = VALOR_DESCONHECIDO;   // [final]
    // [v9] A extensão: o que identifica a captura já vai no cabeçalho inicial; o resto, no final.
    struct cabecalho_extensao_campos *x = &cabecalho.extensao;
    FILE *aleatorio = fopen("/dev/urandom", "rb");
    if (aleatorio == NULL || fread(x->id_captura, 1, sizeof(x->id_captura), aleatorio) != sizeof(x->id_captura)) {
        // sem /dev/urandom: o instante, o processo e a taxa bastam para não repetir
        uint64_t semente[2] = {(uint64_t)inicio_captura.tv_sec * 1000000000ull + (uint64_t)inicio_captura.tv_nsec,
                               ((uint64_t)getpid() << 32) ^ config.frequencia};
        memcpy(x->id_captura, semente, sizeof(x->id_captura));
    }
    if (aleatorio != NULL) {
        fclose(aleatorio);
    }
    memcpy(x->hostname, sistema.hostname, sizeof(x->hostname));
    size_t usado = 0;
    for (int k = 1; k < argc && usado + 1 < sizeof(x->linha_de_comando); k++) {
        int escrito = snprintf(x->linha_de_comando + usado, sizeof(x->linha_de_comando) - usado, "%s%s", k > 1 ? " " : "",
                               argv[k]);
        usado += escrito > 0 ? (size_t)escrito : 0;
    }
    memcpy(x->ganho_por_canal, config.ganhos, sizeof(x->ganho_por_canal));
    h->header_crc32 = calcular_crc32(&cabecalho, sizeof(cabecalho));
    if (config.continua ? enviar(fluxo, &cabecalho, sizeof(cabecalho)) != 0
                        : fwrite(&cabecalho, sizeof(cabecalho), 1, arquivo) != 1) {
        int erro_do_cabecalho = errno;
        if (config.continua) {
            fechar_saida_continua(fluxo);
        }
        if (config.continua && saida_se_foi(erro_do_cabecalho)) {
            erro("a saída %s antes do cabeçalho: ninguém estava recebendo o stdout.",
                 erro_do_cabecalho == EPIPE ? "fechou" : "não andou");
            abortar_captura(NULL, ddr_map, bytes_por_buffer * BUFFERS_PING_PONG, ctrl_map, mem_fd);
            return SAIDA_FECHADA;
        }
        erro("não deu para gravar o cabeçalho em '%s' (%s).", config.continua ? "stdout" : config.arquivo,
             strerror(erro_do_cabecalho));
        return abortar_captura(arquivo, ddr_map, bytes_por_buffer * BUFFERS_PING_PONG, ctrl_map, mem_fd);
    }
    detalhe("cabeçalho v%u gravado (%u bytes, CRC 0x%08X, início %llu)", CABECALHO_VERSAO, CABECALHO_TAMANHO_TOTAL,
            h->header_crc32, (unsigned long long)h->timestamp_unix);
    char canais_json[64], id_json[2 * CABECALHO_ID_TAMANHO + 1];
    unsigned long long canais_da_lista[ADS8688_MAX_CANAIS];
    for (int k = 0; k < config.num_canais; k++) {
        canais_da_lista[k] = (unsigned long long)config.canais[k];
    }
    for (unsigned k = 0; k < CABECALHO_ID_TAMANHO; k++) {
        snprintf(id_json + 2 * k, 3, "%02x", x->id_captura[k]);
    }
    progresso("inicio", ",\"id_captura\":\"%s\",\"continua\":%s,\"frequencia_hz\":%u,\"taxa_real_hz\":%.6f,"
              "\"canais\":%s,\"blocos\":%llu,\"amostras_por_bloco\":%u,\"bytes_por_bloco\":%zu,"
              "\"bytes_do_cabecalho\":%u,\"segundos_por_bloco\":%.6f,\"versao_protocolo_pru\":%u,"
              "\"bloco_automatico\":%s,\"fila_blocos\":%u", id_json,
              config.continua ? "true" : "false", config.frequencia, (double)PRU_CLOCK_HZ / (double)config.ticks,
              lista_json(canais_json, sizeof(canais_json), canais_da_lista, config.num_canais), config.blocos,
              config.amostras_por_bloco, bytes_por_bloco, CABECALHO_TAMANHO_TOTAL, segundos_por_bloco,
              ctrl->versao_protocolo_pru, config.bloco_automatico ? "true" : "false", fila.capacidade);

    // --- Laço de blocos --------------------------------------------------------------------------------------------
    // Sem descarte de amostra: no AUTO_RST, o quadro do próprio AUTO_RST (na configuração, nunca gravado) é o que traz
    // lixo; a 1ª amostra do laço já é do canal de menor número, e a amostra i é do canal da posição i % N.
    // Os do cabeçalho: os lidos com o último bloco gravado. Sem bloco nenhum, o que a PRU escreve antes da 1ª amostra
    // (a folga começa no período: "ainda não publicada" para o resumo e para o Python).
    struct contadores_integridade integridade = {0, 0, 0, config.ticks, 0, 0, 0};
    struct resultado resultado;
    memset(&resultado, 0, sizeof(resultado));
    for (int k = 0; k < ADS8688_MAX_CANAIS; k++) {
        resultado.canais[k].minimo = 0xFFFFu;
    }
    // [BLOCO CONFIGURÁVEL, 05/12/2026] Duas threads: esta só copia cada bloco pronto da DDR (mapeada sem cache: a parte
    // lenta, ~150 ms por 2 MB) para uma vaga da fila e devolve o buffer à PRU; a de gravação (gravar_os_blocos) grava,
    // na ordem, e faz as contas de cada bloco. Desde a v9 (11/11/2026) o buffer já era devolvido antes da gravação; a
    // fila estende isso a muitos blocos: um cartão que trave por segundos não vira sobrescrita.
    struct gravacao gravacao = {
        .fila = &fila, .config = &config, .ctrl = ctrl, .fluxo = fluxo, .arquivo = arquivo,
        .bytes_por_bloco = bytes_por_bloco, .segundos_por_bloco = segundos_por_bloco,
        .instante_da_largada = instante_da_largada, .resultado = &resultado, .integridade = &integridade,
        .crc_amostras = 0u, .fim_captura = inicio_captura, .instante_primeiro = 0.0, .instante_ultimo = 0.0,
        .valor_mudo = 0,
    };
    mostrar_progresso(0, config.blocos, segundos_por_bloco);
    pthread_t gravadora;
    if (pthread_create(&gravadora, NULL, gravar_os_blocos, &gravacao) != 0) {
        erro("não deu para criar a thread de gravação.");
        fechar_fila(&fila);
        return abortar_captura(arquivo, ddr_map, bytes_por_buffer * BUFFERS_PING_PONG, ctrl_map, mem_fd);
    }
    unsigned long long copiados = 0;
    while (manter_execucao && !a_gravacao_parou(&fila) && (config.blocos == 0 || copiados < config.blocos)) {
        for (unsigned b = 0; b < BUFFERS_PING_PONG && manter_execucao; b++) {
            if (!*prontos[b] || (config.blocos != 0 && copiados >= config.blocos)) {
                continue;
            }
            struct bloco_da_fila *vaga = vaga_da_fila(&fila);
            if (vaga == NULL) {
                break;
            }
            vaga->visto = segundos_monotonicos();     // o bloco foi visto pronto: no máximo uma volta (2 ms) depois
            clock_gettime(CLOCK_REALTIME, &vaga->visto_no_relogio);
            memcpy(vaga->amostras, (const void *)buffers[b], bytes_por_bloco);
            // [13/11/2026] Os contadores que valem até este bloco: lidos com a cópia, antes de liberar o buffer (eles
            // saem 3 a 6 amostras depois da marca de pronto, evento 4 de spi_core.asm: depois da cópia, já saíram).
            vaga->contadores = ler_contadores_integridade(ctrl);
            *prontos[b] = 0;
            vaga->buffer = b;
            publicar_na_fila(&fila);
            copiados++;
        }
        usleep(2000);
    }
    nada_mais_na_fila(&fila);
    pthread_join(gravadora, NULL);
    uint32_t crc_amostras = gravacao.crc_amostras;
    struct timespec fim_captura = gravacao.fim_captura;
    double instante_primeiro = gravacao.instante_primeiro, instante_ultimo = gravacao.instante_ultimo;
    uint16_t valor_mudo = gravacao.valor_mudo;
    resultado.fila_maior = fila.maior_ocupacao;
    resultado.fila_capacidade = fila.capacidade;
    fechar_fila(&fila);
    if (progresso_ativo) {
        putchar('\n');
        progresso_ativo = 0;
    }
    if (resultado.adc_mudo) {
        erro("o ADC não está respondendo: as %u primeiras amostras do bloco %llu valem todas 0x%04X. %s A captura foi "
             "interrompida.", AMOSTRAS_CONFERIDAS_ADC_MUDO, resultado.blocos, valor_mudo,
             valor_mudo == 0
             ? "Causas prováveis: a placa de aquisição sem alimentação (a BeagleBone tem de estar na fonte de 5 V do "
               "conector: pelo USB, a placa fica desligada) ou os pinos da PRU sem configuração (sudo ./setup.sh)."
             : "A entrada está saturada (fundo de escala) ou o ADC travou.");
    }

    // --- Fim ----------------------------------------------------------------------------------------------------------
    // [13/11/2026] Os contadores NÃO são relidos aqui: a PRU continua rodando, e esta leitura trazia os eventos de
    // amostras que não estão no arquivo (o bloco seguinte, um bloco que um sinal deixou sem gravar, o da gravação que
    // falhou). Os do cabeçalho são os lidos com o último bloco gravado.
    // Com --blocos 0 (até Ctrl+C), parar por um sinal é o fim normal; com os blocos contados, é uma captura cortada.
    resultado.interrompida = sinal_recebido != 0 && config.blocos != 0 && resultado.blocos < config.blocos;
    if (resultado.blocos >= 2 && instante_ultimo > instante_primeiro) {
        // Entre o 1º e o último bloco, pelo relógio do ARM: cada instante tem até 2 ms de atraso (o passo do laço),
        // ~0,1 % com 2 blocos de 2,6 s e proporcionalmente menos com mais blocos.
        resultado.taxa_medida = (double)(resultado.blocos - 1) * config.amostras_por_bloco /
                                (instante_ultimo - instante_primeiro);
    }
    if (resultado.blocos == 0 && !resultado.adc_mudo) {
        aviso("nenhum bloco gravado: '%s' tem só o cabeçalho.", config.continua ? "stdout" : config.arquivo);
    }

    h->blocos_gravados = resultado.blocos;
    h->total_amostras_gravadas = resultado.amostras;
    x->crc32_amostras = crc_amostras;
    if (resultado.blocos > 0) {
        x->timestamp_fim_unix = (uint64_t)fim_captura.tv_sec;
        x->timestamp_fim_ns = (uint32_t)fim_captura.tv_nsec;
        x->duracao_monotonica_s = instante_ultimo - instante_da_largada;
        x->pior_bloco_ms = (uint32_t)(1e3 * resultado.pior_gravacao_s + 0.5);
        for (int k = 0; k < config.num_canais; k++) {
            x->codigo_minimo[k] = resultado.canais[k].minimo;
            x->codigo_maximo[k] = resultado.canais[k].maximo;
            x->amostras_saturadas[k] = resultado.canais[k].saturadas;
            x->media_codigos[k] = media_dos_codigos(&resultado.canais[k]);
            x->desvio_codigos[k] = desvio_dos_codigos(&resultado.canais[k]);
        }
    }
    h->amostras_atrasadas = integridade.amostras_atrasadas;
    h->buffers_sobrescritos = integridade.buffers_sobrescritos;
    h->quadros_preambulo_ruim = integridade.quadros_preambulo_ruim;
    h->taxa_medida_hz = resultado.taxa_medida;
    h->folga_minima_ciclos = integridade.folga_minima_ciclos;
    h->atraso_maximo_ciclos = integridade.atraso_maximo_ciclos;
    h->ciclos_rebase = ctrl->ciclos_rebase;
    h->versao_protocolo_pru = ctrl->versao_protocolo_pru;
    h->divergencias_fase_a = integridade.divergencias_fase_a;
    h->divergencias_fase_c = integridade.divergencias_fase_c;
    uint32_t disco_livre_fim_kib = VALOR_DESCONHECIDO;
    if (!config.continua) {
        fflush(arquivo);
        espaco_em_disco(fstatvfs(fileno(arquivo), &disco) == 0, &disco, &disco_total_kib, &disco_livre_fim_kib);
    }
    h->disco_saida_livre_fim_kib = disco_livre_fim_kib;
    h->header_crc32 = 0;
    h->header_crc32 = calcular_crc32(&cabecalho, sizeof(cabecalho));
    if (config.continua) {
        // O cabeçalho final vai DEPOIS do último bloco. Com a saída fechada, não há para quem mandá-lo: quem recebeu
        // fecha o arquivo com o que chegou.
        if (resultado.saida_fechada) {
            detalhe("o cabeçalho final não foi enviado: a saída fechou");
        } else if (enviar(fluxo, &cabecalho, sizeof(cabecalho)) != 0) {
            if (saida_se_foi(errno)) {
                erro("a saída %s antes do cabeçalho final: do outro lado, as amostras estão inteiras e o cabeçalho "
                     "é o provisório (quem recebeu fecha o arquivo).", errno == EPIPE ? "fechou" : "parou de andar");
                resultado.saida_fechada = 1;
            } else {
                erro("não deu para enviar o cabeçalho final (%s).", strerror(errno));
                resultado.erro_escrita = 1;
            }
        } else {
            detalhe("cabeçalho final enviado depois do último bloco (%llu blocos, %llu amostras)", resultado.blocos,
                    resultado.amostras);
        }
        fechar_saida_continua(fluxo);
    } else if (fseek(arquivo, 0, SEEK_SET) != 0 || fwrite(&cabecalho, sizeof(cabecalho), 1, arquivo) != 1) {
        aviso("não deu para reescrever o cabeçalho final de '%s' (%s): as amostras estão íntegras, mas os blocos, os "
              "contadores e a taxa medida ficaram em 0 no cabeçalho.", config.arquivo, strerror(errno));
    } else {
        detalhe("cabeçalho final reescrito (%llu blocos, %llu amostras)", resultado.blocos, resultado.amostras);
    }
    // [11/11/2026] "Captura concluída" tem de valer mesmo se a placa for desligada logo depois, e um erro de disco no
    // fim tem de aparecer: até aqui o fclose não era conferido (o cabeçalho final fica no buffer do stdio até ele) e
    // nada mandava os dados da memória para o cartão. O fsync devolve EINVAL num arquivo que não o aceita (um pipe).
    // O fluxo não tem buffer: o que não saiu foi dito acima.
    if (!config.continua) {
        errno = 0;
        int falha_ao_fechar = fflush(arquivo) != 0 || (fsync(fileno(arquivo)) != 0 && errno != EINVAL);
        int erro_ao_fechar = errno;
        if (fclose(arquivo) != 0 && !falha_ao_fechar) {
            falha_ao_fechar = 1;
            erro_ao_fechar = errno;
        }
        if (falha_ao_fechar) {
            erro("não deu para terminar de gravar '%s' (%s): o arquivo pode estar incompleto.", config.arquivo,
                 strerror(erro_ao_fechar));
            resultado.erro_escrita = 1;
        }
    }

    imprimir_resultado(&config, ctrl, &integridade, &resultado);

    munmap(ddr_map, bytes_por_buffer * BUFFERS_PING_PONG);
    munmap(ctrl_map, 4096);
    close(mem_fd);
    if (escrever_estado_remoteproc("stop") == 0) {   // a PRU não fica escrevendo na DDR depois da captura
        detalhe("PRU parada (a próxima captura a liga de novo)");
    }

    // [11/11/2026] Até aqui uma captura cortada por um sinal saía com 0: o coletar.sh a dava por feita (e o
    // --continuar não a refazia), com menos blocos que os do plano.
    int codigo_de_saida = resultado.erro_escrita ? SAIDA_ERRO
                          : resultado.saida_fechada ? SAIDA_FECHADA
                          : resultado.adc_mudo ? SAIDA_ADC_MUDO
                          : integridade.buffers_sobrescritos ? SAIDA_SOBRESCRITO
                          : resultado.interrompida ? SAIDA_INTERROMPIDA : SAIDA_OK;
    static const char *const MOTIVOS[] = {"ok", "erro", "uso", "sobrescrito", "adc_mudo", "interrompida",
                                          "saida_fechada", "ocupada"};
    progresso("fim", ",\"codigo\":%d,\"motivo\":\"%s\",\"blocos\":%llu,\"amostras\":%llu,\"crc32_amostras\":%u,"
              "\"taxa_medida_hz\":%.3f,\"amostras_atrasadas\":%u,\"buffers_sobrescritos\":%u,"
              "\"quadros_preambulo_ruim\":%u", codigo_de_saida, MOTIVOS[codigo_de_saida], resultado.blocos,
              resultado.amostras, crc_amostras, resultado.taxa_medida, integridade.amostras_atrasadas,
              integridade.buffers_sobrescritos, integridade.quadros_preambulo_ruim);
    return codigo_de_saida;
}
