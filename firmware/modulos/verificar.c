#include "verificar.h"

#include <errno.h>
#include <math.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

#include "../memoria_pru.h"
#include "cabecalho.h"
#include "constantes.h"
#include "espectro.h"
#include "execucao.h"
#include "parsing.h"
#include "pru.h"
#include "terminal.h"
#include "trava.h"

// Um testador rápido: captura 1 bloco em cada taxa (400 e 312,5 kS/s por padrão), procura as bandas de 200 Hz (as da
// IEC 61000-4-7, de 2 a 150 kHz) que fiquem LIMIAR dB acima do piso local e escreve no stdout só 1 (há) ou 0 (não há);
// o relatório vai para o stderr. Uma componente só conta se aparecer na mesma frequência em todas as taxas: uma que muda
// de lugar com a taxa é a imagem (aliasing) de um sinal acima da Nyquist, e o relatório diz de qual frequência.

#define VERIFICAR_MAX_TAXAS 4
#define VERIFICAR_LIMIAR_PADRAO_DB 15.0
#define VERIFICAR_DE_PADRAO_HZ 2000.0
#define VERIFICAR_ATE_PADRAO_HZ 150000.0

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
            memcpy(copia, v, strlen(v) + 1);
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
int executar_verificacao(int argc, char *argv[], const char *programa) {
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
