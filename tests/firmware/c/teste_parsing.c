/* A linha de comando (firmware/modulos/parsing.c): o que vira número, o que é recusado e a configuração pronta. */
#include "modulos/parsing.h"

#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "conferir.h"
#include "memoria_pru.h"
#include "modulos/cabecalho.h"
#include "modulos/constantes.h"

static int analisar(struct configuracao *c, int n, const char *const args[]) {
    char copias[24][256], *argv[25] = {copias[0]};
    snprintf(copias[0], sizeof(copias[0]), "ler_adc");
    static const char *guardados[24];               // a configuração aponta para os textos de quem chamou
    for (int i = 0; i < n; i++) {
        guardados[i] = args[i];
        argv[i + 1] = (char *)guardados[i];
    }
    return analisar_argumentos(n + 1, argv, c);
}
#define ANALISAR(c, ...) \
    analisar((c), (int)(sizeof((const char *[]){__VA_ARGS__}) / sizeof(char *)), (const char *const[]){__VA_ARGS__})

static void frequencia(void) {
    uint32_t f = 7;
    CONFERIR(analisar_frequencia("400000", &f) == 0 && f == 400000);
    CONFERIR(analisar_frequencia("1", &f) == 0 && f == 1);
    CONFERIR(analisar_frequencia("500000", &f) == 0 && f == FREQUENCIA_MAXIMA_HZ);
    static const char *const ruins[] = {"", "0", "-1", "400k", "4e5", "500001", "99999999999999999999", " ", "1 "};
    for (size_t i = 0; i < sizeof(ruins) / sizeof(ruins[0]); i++) {
        f = 7;
        CONFERIR(analisar_frequencia(ruins[i], &f) == -1 && f == 7);
    }
}

static void canais(void) {
    int c[ADS8688_MAX_CANAIS];
    CONFERIR(analisar_lista_canais("3,0,1", c) == 3 && c[0] == 0 && c[1] == 1 && c[2] == 3);
    CONFERIR(analisar_lista_canais("7,6,5,4,3,2,1,0", c) == 8 && c[0] == 0 && c[7] == 7);
    CONFERIR(analisar_lista_canais("0,1,0", c) == -1);
    CONFERIR(analisar_lista_canais("8", c) == -1);
    CONFERIR(analisar_lista_canais("-1", c) == -1);
    CONFERIR(analisar_lista_canais("", c) == -1);
    CONFERIR(analisar_lista_canais(",,", c) == -1);
    CONFERIR(analisar_lista_canais("1x", c) == -1);
}

static void opcoes_por_canal(void) {
    const int c[] = {1, 4};
    uint8_t grandezas[2] = {9, 9}, faixas[2] = {9, 9};
    char sondas[2][CABECALHO_SONDA_ID_TAMANHO] = {"", ""};
    double ganhos[2] = {0, 0};
    CONFERIR(analisar_lista_grandezas("4:corrente", c, 2, grandezas) == 0 && grandezas[0] == 9
             && grandezas[1] == GRANDEZA_CORRENTE);
    CONFERIR(analisar_lista_grandezas("1:amperes", c, 2, grandezas) == -1);
    CONFERIR(analisar_lista_grandezas("2:tensao", c, 2, grandezas) == -1);          // o canal não está na captura
    CONFERIR(analisar_lista_grandezas("tensao", c, 2, grandezas) == -1);
    CONFERIR(analisar_lista_faixas("1:5.12,4:20.48", c, 2, faixas) == 0 && faixas[0] == 2 && faixas[1] == 0);
    CONFERIR(analisar_lista_faixas("1:5", c, 2, faixas) == -1);
    CONFERIR(analisar_lista_faixas("1:nan", c, 2, faixas) == -1);
    CONFERIR(analisar_lista_faixas("1:5.12,1:10.24", c, 2, faixas) == -1);
    CONFERIR(analisar_lista_sondas("1:fluke_80i_110s_sn1", c, 2, sondas) == 0
             && strcmp(sondas[0], "fluke_80i_110s_sn1") == 0 && sondas[1][0] == '\0');
    CONFERIR(analisar_lista_sondas("1:1234567890123456789012345678901", c, 2, sondas) == 0);   // 31 bytes: o limite
    CONFERIR(analisar_lista_sondas("1:12345678901234567890123456789012", c, 2, sondas) == -1);
    CONFERIR(analisar_lista_sondas("1:", c, 2, sondas) == -1);
    CONFERIR(analisar_lista_ganhos("4:19.357", c, 2, ganhos) == 0 && ganhos[0] == 0.0 && ganhos[1] == 19.357);
    CONFERIR(analisar_lista_ganhos("1:0", c, 2, ganhos) == -1);
    CONFERIR(analisar_lista_ganhos("1:nan", c, 2, ganhos) == -1);
    CONFERIR(analisar_lista_ganhos("1:inf", c, 2, ganhos) == -1);
}

static void tempos(void) {
    uint32_t atrasos[3];
    CONFERIR(analisar_atrasos_cs("3,1,3", atrasos) == 0 && atrasos[0] == 3 && atrasos[1] == 1 && atrasos[2] == 3);
    CONFERIR(analisar_atrasos_cs("3,1", atrasos) == -1);
    CONFERIR(analisar_atrasos_cs("3,1,3,4", atrasos) == -1);
    CONFERIR(analisar_atrasos_cs("0,1,3", atrasos) == -1);
    CONFERIR(analisar_atrasos_cs("3,1,10001", atrasos) == -1);
    CONFERIR(analisar_duracao_em_segundos("600") == 600.0);
    CONFERIR(analisar_duracao_em_segundos("10m") == 600.0);
    CONFERIR(analisar_duracao_em_segundos("1.5H") == 5400.0);
    static const char *const ruins[] = {"", "0", "-1", "10x", "10ms", "nan", "inf", "infinity", "1e300", "1e9h", "nanm"};
    for (size_t i = 0; i < sizeof(ruins) / sizeof(ruins[0]); i++) {
        CONFERIR(analisar_duracao_em_segundos(ruins[i]) == -1.0);
    }
    CONFERIR(calcular_blocos_para_duracao(10.0, 400000, 100000) == 40);
    CONFERIR(calcular_blocos_para_duracao(10.1, 400000, 100000) == 41);
    CONFERIR(calcular_blocos_para_duracao(1e-9, 400000, 100000) == 1);
}

static void blocos(void) {
    CONFERIR(ajustar_aos_canais(100000, 3) == 100002);
    CONFERIR(ajustar_aos_canais(0, 3) % 3 == 0 && ajustar_aos_canais(0, 3) >= AMOSTRAS_POR_BUFFER_MIN);
    CONFERIR(ajustar_aos_canais(1ull << 40, 7) % 7 == 0 && ajustar_aos_canais(1ull << 40, 7) <= SAMPLES_PER_BUFFER);
    for (int n = 1; n <= ADS8688_MAX_CANAIS; n++) {
        for (uint32_t f = 1; f <= FREQUENCIA_MAXIMA_HZ; f += 49999) {
            uint32_t b = amostras_por_bloco_automatico(f, n, 10.0);
            CONFERIR(b % (uint32_t)n == 0 && b >= AMOSTRAS_POR_BUFFER_MIN && b <= SAMPLES_PER_BUFFER);
        }
    }
    const uint32_t padrao[3] = {ATRASO_CS_SETUP_PADRAO, ATRASO_CS_HOLD_PADRAO, ATRASO_CS_ALTO_PADRAO};
    CONFERIR(teto_ticks_da_pru(MODO_SPI_LENTO, padrao) == TETO_TICKS_SPI_LENTO);
    CONFERIR(teto_ticks_da_pru(MODO_SPI_RAPIDO_B, padrao) == TETO_TICKS_SPI_RAPIDO);
    CONFERIR(conferir_teto_da_taxa(400000, MODO_SPI_RAPIDO_B, padrao, 0) == 0);
    CONFERIR(conferir_teto_da_taxa(400000, MODO_SPI_LENTO, padrao, 0) == -1);
    CONFERIR(conferir_teto_da_taxa(400000, MODO_SPI_LENTO, padrao, 1) == 0);
}

static void linha_inteira(void) {
    struct configuracao c;
    char *so_o_nome[] = {(char *)"ler_adc"};
    CONFERIR(analisar_argumentos(1, so_o_nome, &c) == SAIDA_OK);
    CONFERIR(c.frequencia == FREQUENCIA_PADRAO_HZ && c.ticks == 500 && c.num_canais == 1 && c.canais[0] == CANAL_PADRAO);
    CONFERIR(c.blocos == BLOCOS_PADRAO && c.amostras_por_bloco == SAMPLES_PER_BUFFER && c.espera_maxima_s < 0.0);
    CONFERIR(strncmp(c.arquivo, "captura_", 8) == 0 && !c.continua);

    CONFERIR(ANALISAR(&c, "200000", "4,1", "--duracao", "10s", "--grandeza", "4:corrente", "--faixa-adc", "4:20.48",
                      "--spi", "lenta", "--sem-fila", "-t", "título", "-o", "x.bin") == SAIDA_OK);
    CONFERIR(c.num_canais == 2 && c.canais[0] == 1 && c.canais[1] == 4 && c.mascara == ((1u << 1) | (1u << 4)));
    CONFERIR(c.grandezas[0] == GRANDEZA_TENSAO && c.grandezas[1] == GRANDEZA_CORRENTE
             && c.grandezas[2] == GRANDEZA_NAO_USADA);
    CONFERIR(c.range_sel == ((uint32_t)FAIXA_ADC_PADRAO << 4 | 0u << 16));          // por número do canal
    CONFERIR(c.modo_spi == MODO_SPI_LENTO && c.sem_fila && strcmp(c.titulo, "título") == 0);
    CONFERIR(c.blocos * c.amostras_por_bloco >= 2000000ull);

    CONFERIR(ANALISAR(&c, "--blocos", "2", "--duracao", "10") == SAIDA_USO);
    CONFERIR(ANALISAR(&c, "--blocos", "-1") == SAIDA_USO);
    CONFERIR(ANALISAR(&c, "--blocos", "0", "-o", "x") == SAIDA_OK && c.blocos == 0);
    CONFERIR(ANALISAR(&c, "--duracao") == SAIDA_USO);                               // sem o valor
    CONFERIR(ANALISAR(&c, "--duracao", "nan") == SAIDA_USO);
    CONFERIR(ANALISAR(&c, "--esperar-no-maximo", "inf") == SAIDA_USO);
    CONFERIR(ANALISAR(&c, "--nao-existe") == SAIDA_USO);
    CONFERIR(ANALISAR(&c, "400000", "1", "2") == SAIDA_USO);
    CONFERIR(ANALISAR(&c, "-o", "") == SAIDA_USO);
    CONFERIR(ANALISAR(&c, "480000") == SAIDA_USO);                                  // acima do teto da PRU
    CONFERIR(ANALISAR(&c, "480000", "--forcar-taxa", "-o", "x") == SAIDA_OK && c.ticks == 416);
    char longo[CABECALHO_TITULO_TAMANHO + 1];
    memset(longo, 'a', sizeof(longo) - 1);
    longo[sizeof(longo) - 1] = '\0';
    CONFERIR(ANALISAR(&c, "-t", longo) == SAIDA_USO);
    CONFERIR(ANALISAR(&c, "-t", longo + 1, "-o", "x") == SAIDA_OK);                 // 127 bytes: o limite
}

int main(void) {
    frequencia();
    canais();
    opcoes_por_canal();
    tempos();
    blocos();
    linha_inteira();
    return resultado_dos_testes();
}
