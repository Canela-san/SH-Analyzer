#include "parsing.h"

#include <errno.h>
#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>

#include "../memoria_pru.h"
#include "cabecalho.h"
#include "constantes.h"
#include "terminal.h"

void imprimir_ajuda(const char *argv0) {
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
           "%sDuração%s (uma das duas; padrão: %d bloco de %d amostras)\n"
           "  --blocos N            N blocos e para; 0 = até Ctrl+C\n"
           "  --duracao T           tempo com sufixo s, m ou h (30s, 10m, 1.5h), em blocos inteiros\n"
           "  --amostras-por-bloco N|auto\n"
           "                        o tamanho do bloco: de %d a %d amostras (as de todos os canais), em\n"
           "                        quadros inteiros. auto: ~0,25 s por bloco (o 1º bloco chega logo em\n"
           "                        qualquer taxa) e, com --duracao, blocos iguais que somam a duração.\n"
           "                        Padrão: auto com --duracao; com --blocos, %d (o bloco de antes)\n"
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

const char *nome_da_grandeza(uint8_t grandeza) {
    switch (grandeza) {
        case GRANDEZA_TENSAO:      return "tensão";
        case GRANDEZA_CORRENTE:    return "corrente";
        case GRANDEZA_TEMPERATURA: return "temperatura";
        default:                   return "?";
    }
}

char fase_do_modo_spi(uint32_t modo) {
    return modo == MODO_SPI_RAPIDO_A ? 'A' : (modo == MODO_SPI_RAPIDO_C ? 'C' : 'B');
}

// Lê a frequência total conferindo o texto inteiro ("400k" e "4e5" são erros, não 400 e 4 Hz). Devolve 0 ou -1.
int analisar_frequencia(const char *texto, uint32_t *frequencia) {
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
int analisar_lista_canais(const char *texto, int *canais) {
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

int analisar_lista_grandezas(const char *texto, const int *canais, int num_canais, uint8_t *grandezas) {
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
int analisar_lista_sondas(const char *texto, const int *canais, int num_canais,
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
int analisar_lista_faixas(const char *texto, const int *canais, int num_canais, uint8_t *faixas) {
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
int analisar_lista_ganhos(const char *texto, const int *canais, int num_canais, double *ganhos) {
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

int analisar_modo_spi(const char *texto) {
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
int analisar_atrasos_cs(const char *texto, uint32_t atrasos[3]) {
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
double analisar_duracao_em_segundos(const char *texto) {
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
    if (multiplicador == 0.0 || !(valor * multiplicador > 0.0) || valor * multiplicador > DURACAO_MAXIMA_S) {
        erro("--duracao '%s': use um número positivo, com s, m ou h, de até 8760h (ex.: 600, 10m, 1.5h).", texto);
        return -1.0;
    }
    return valor * multiplicador;
}

// Blocos inteiros que cobrem a duração pedida (arredonda para cima; pelo menos 1).
unsigned long long calcular_blocos_para_duracao(double segundos, uint32_t frequencia,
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
uint32_t ajustar_aos_canais(unsigned long long amostras, int num_canais) {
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
uint32_t amostras_por_bloco_automatico(uint32_t frequencia, int num_canais, double duracao) {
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
uint32_t teto_ticks_da_pru(uint32_t modo_spi, const uint32_t atrasos[3]) {
    long teto = (modo_spi == MODO_SPI_LENTO) ? (long)TETO_TICKS_SPI_LENTO : (long)TETO_TICKS_SPI_RAPIDO;
    teto += 2L * ((long)atrasos[0] - (long)ATRASO_CS_SETUP_PADRAO) + 2L * ((long)atrasos[1] - (long)ATRASO_CS_HOLD_PADRAO);
    if (atrasos[2] >= 10u) {
        teto += 2L * (long)atrasos[2] + 1L;
    }
    return (uint32_t)teto;
}

// Recusa uma taxa acima do teto da PRU (devolve -1); com --forcar-taxa, só avisa.
int conferir_teto_da_taxa(uint32_t frequencia, uint32_t modo_spi, const uint32_t atrasos[3], int forcar) {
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

// Opção com valor: devolve-o e avança o índice, ou NULL com o erro impresso.
const char *valor_da_opcao(int argc, char *argv[], int *i) {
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
        erro("--amostras-por-bloco '%s': use um inteiro de %d a %d (as amostras de todos os canais) ou auto.", texto,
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
int analisar_argumentos(int argc, char *argv[], struct configuracao *c) {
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
