#include "captura.h"

#include <errno.h>
#include <pthread.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/statvfs.h>
#include <time.h>
#include <unistd.h>

#include "../memoria_pru.h"
#include "cabecalho.h"
#include "constantes.h"
#include "estatistica.h"
#include "execucao.h"
#include "gravacao.h"
#include "parsing.h"
#include "pru.h"
#include "relatorio.h"
#include "saida.h"
#include "sistema.h"
#include "terminal.h"
#include "trava.h"

// O que os passos da captura dividem.
struct captura {
    const struct configuracao *config;
    size_t bytes_por_bloco;
    double segundos_por_bloco;
    struct sistema sistema;
    struct placa placa;
    struct fila_de_blocos fila;
    FILE *arquivo;                             // NULL na saída contínua (-o -)
    int fluxo;                                 // -o -: a cópia do stdout de quem chamou; -1 com um arquivo
    struct timespec inicio;                    // o ARM soltou a PRU, no relógio do sistema
    double instante_da_largada;                // o mesmo instante, em segundos_monotonicos()
    struct cabecalho_arquivo cabecalho;
    struct contadores_integridade integridade; // os lidos com o último bloco gravado
    struct resultado resultado;
};

// =====================================================================================================================
// O começo: a PRU solta, o arquivo e o cabeçalho provisório
// =====================================================================================================================

// A PRU lê a configuração só depois de config_ready = 1. O versao_protocolo_pru já está em 0 (o aviso de "pronta").
static void soltar_a_pru(struct captura *c) {
    const struct configuracao *config = c->config;
    volatile struct shared_control *ctrl = c->placa.ctrl;
    escrever_configuracao_da_pru(ctrl, c->placa.bytes_por_buffer, config->ticks, config->mascara, config->range_sel,
                                 config->atrasos_cs, config->modo_spi, config->amostras_por_bloco);
    // [11/11/2026] O instante do cabeçalho é o de agora, quando o ARM solta a PRU: a 1ª amostra sai poucos ms depois
    // (a configuração do ADC e a espera de acomodação da PRU). Até aqui era o do começo do programa, antes de a PRU ser
    // reiniciada: de 60 a 600 ms adiantado, mais que a fração de segundo que o cabeçalho v8 guarda.
    c->inicio = (struct timespec){config->instante, (long)config->instante_ns};
    clock_gettime(CLOCK_REALTIME, &c->inicio);     // se falhar, fica o instante do começo do programa
    c->instante_da_largada = segundos_monotonicos();
    ctrl->config_ready = 1;
}

// Cria o arquivo e lê o disco dele, para os campos do cabeçalho e para o aviso de que não vai caber. Na saída contínua
// o disco é o de quem recebe, que o ler_adc não vê: os campos ficam "desconhecido". Devolve 0 ou -1.
static int criar_o_arquivo(struct captura *c) {
    const struct configuracao *config = c->config;
    struct cabecalho_arquivo_campos *h = &c->cabecalho.campos;
    uint32_t total_kib = VALOR_DESCONHECIDO, livre_kib = VALOR_DESCONHECIDO;
    if (!config->continua) {
        c->arquivo = fopen(config->arquivo, "wb");
        if (c->arquivo == NULL) {
            erro("não deu para criar '%s': %s%s.", config->arquivo, strerror(errno),
                 errno == ENOENT ? " (a pasta existe? crie-a com mkdir -p)" : "");
            return -1;
        }
        struct statvfs disco;
        espaco_em_disco(fstatvfs(fileno(c->arquivo), &disco) == 0, &disco, &total_kib, &livre_kib);
        detalhe("disco da captura: %.2f de %.2f GiB livres", gib(livre_kib), gib(total_kib));
    }
    if (config->blocos != 0 && livre_kib != VALOR_DESCONHECIDO) {
        double precisa_kib = ((double)CABECALHO_TAMANHO_TOTAL +
                              (double)config->blocos * (double)c->bytes_por_bloco) / 1024.0;
        if ((double)livre_kib < precisa_kib) {
            aviso("a captura precisa de %.0f MiB e o disco de '%s' tem %.0f MiB livres: ela vai parar quando ele "
                  "encher.", precisa_kib / 1024.0, config->arquivo, (double)livre_kib / 1024.0);
        }
    }
    h->disco_saida_total_kib = total_kib;
    h->disco_saida_livre_kib = livre_kib;
    h->disco_saida_livre_fim_kib = VALOR_DESCONHECIDO;   // [final]
    return 0;
}

// Os campos do sistema e da configuração (os da v8, nos primeiros 1024 bytes).
static void preencher_os_campos(struct captura *c) {
    const struct configuracao *config = c->config;
    const struct sistema *s = &c->sistema;
    struct cabecalho_arquivo_campos *h = &c->cabecalho.campos;
    memcpy(h->magic, CABECALHO_MAGIC, sizeof(h->magic));
    h->versao_cabecalho = CABECALHO_VERSAO;
    h->tamanho_cabecalho = (uint32_t)sizeof(c->cabecalho);
    h->timestamp_unix = (uint64_t)c->inicio.tv_sec;
    h->timestamp_ns = (uint32_t)c->inicio.tv_nsec;
    h->frequencia_hz = config->frequencia;
    h->auto_seq_mask = config->mascara;
    h->num_canais = (uint32_t)config->num_canais;
    memset(h->lista_canais, 0xFF, sizeof(h->lista_canais));
    for (int k = 0; k < config->num_canais; k++) {
        h->lista_canais[k] = (uint8_t)config->canais[k];
    }
    h->samples_per_buffer = config->amostras_por_bloco;
    h->bytes_por_amostra = (uint32_t)sizeof(uint16_t);
    h->pru_clock_hz = PRU_CLOCK_HZ;
    h->sample_period_ticks = config->ticks;
    h->primeira_amostra_descartada = 0u;
    h->duracao_pedida_segundos = config->duracao_pedida;
    if (config->titulo) {
        memcpy(h->titulo, config->titulo, strlen(config->titulo) + 1);
    }
    if (config->descricao) {
        memcpy(h->descricao, config->descricao, strlen(config->descricao) + 1);
    }
    memcpy(h->grandeza_por_canal, config->grandezas, sizeof(h->grandeza_por_canal));
    memcpy(h->sonda_id_por_canal, config->sondas, sizeof(h->sonda_id_por_canal));
    memcpy(h->faixa_adc_por_canal, config->faixas, sizeof(h->faixa_adc_por_canal));
    memcpy(h->atraso_cs_iteracoes, config->atrasos_cs, sizeof(h->atraso_cs_iteracoes));
    snprintf(h->versao_firmware, sizeof(h->versao_firmware), "%s", VERSAO_FIRMWARE);
    h->buffers_ping_pong = BUFFERS_PING_PONG;
    h->modo_spi = config->modo_spi;
    memcpy(h->kernel, s->kernel, sizeof(h->kernel));
    memcpy(h->sistema_operacional, s->sistema_operacional, sizeof(h->sistema_operacional));
    memcpy(h->placa, s->placa, sizeof(h->placa));
    h->relogio_sincronizado = s->relogio_sincronizado;
    h->uptime_s = s->uptime_s;
    h->carga_1min_milesimos = s->carga_1min_milesimos;
    h->memoria_disponivel_kib = s->memoria_disponivel_kib;
    h->disco_programa_total_kib = s->disco_programa_total_kib;
    h->disco_programa_livre_kib = s->disco_programa_livre_kib;
}

// [v9] A extensão: o que identifica a captura já vai no cabeçalho inicial; o resto, no final.
static void preencher_a_extensao(struct captura *c, int argc, char *argv[]) {
    struct cabecalho_extensao_campos *x = &c->cabecalho.extensao;
    FILE *aleatorio = fopen("/dev/urandom", "rb");
    if (aleatorio == NULL || fread(x->id_captura, 1, sizeof(x->id_captura), aleatorio) != sizeof(x->id_captura)) {
        // sem /dev/urandom: o instante, o processo e a taxa bastam para não repetir
        uint64_t semente[2] = {(uint64_t)c->inicio.tv_sec * 1000000000ull + (uint64_t)c->inicio.tv_nsec,
                               ((uint64_t)getpid() << 32) ^ c->config->frequencia};
        memcpy(x->id_captura, semente, sizeof(x->id_captura));
    }
    if (aleatorio != NULL) {
        fclose(aleatorio);
    }
    memcpy(x->hostname, c->sistema.hostname, sizeof(x->hostname));
    size_t usado = 0;
    for (int k = 1; k < argc && usado + 1 < sizeof(x->linha_de_comando); k++) {
        int escrito = snprintf(x->linha_de_comando + usado, sizeof(x->linha_de_comando) - usado, "%s%s", k > 1 ? " " : "",
                               argv[k]);
        usado += escrito > 0 ? (size_t)escrito : 0;
    }
    memcpy(x->ganho_por_canal, c->config->ganhos, sizeof(x->ganho_por_canal));
}

static void atualizar_o_crc_do_cabecalho(struct cabecalho_arquivo *cabecalho) {
    cabecalho->campos.header_crc32 = 0;                  // o CRC cobre o cabeçalho inteiro com o próprio campo zerado
    cabecalho->campos.header_crc32 = calcular_crc32(cabecalho, sizeof(*cabecalho));
}

// O cabeçalho provisório, antes do primeiro bloco. Devolve SAIDA_OK, SAIDA_FECHADA ou SAIDA_ERRO (com o erro impresso).
static int gravar_o_cabecalho_inicial(struct captura *c) {
    const struct configuracao *config = c->config;
    atualizar_o_crc_do_cabecalho(&c->cabecalho);
    int falhou = config->continua ? enviar(c->fluxo, &c->cabecalho, sizeof(c->cabecalho)) != 0
                                  : fwrite(&c->cabecalho, sizeof(c->cabecalho), 1, c->arquivo) != 1;
    if (falhou) {
        int erro_do_cabecalho = errno;
        if (config->continua) {
            fechar_saida_continua(c->fluxo);
        }
        if (config->continua && saida_se_foi(erro_do_cabecalho)) {
            erro("a saída %s antes do cabeçalho: ninguém estava recebendo o stdout.",
                 erro_do_cabecalho == EPIPE ? "fechou" : "não andou");
            return SAIDA_FECHADA;
        }
        erro("não deu para gravar o cabeçalho em '%s' (%s).", config->continua ? "stdout" : config->arquivo,
             strerror(erro_do_cabecalho));
        return SAIDA_ERRO;
    }
    detalhe("cabeçalho v%u gravado (%u bytes, CRC 0x%08X, início %llu)", CABECALHO_VERSAO, CABECALHO_TAMANHO_TOTAL,
            c->cabecalho.campos.header_crc32, (unsigned long long)c->cabecalho.campos.timestamp_unix);
    return SAIDA_OK;
}

static void anunciar_o_inicio(const struct captura *c) {
    const struct configuracao *config = c->config;
    char canais_json[64], id_json[2 * CABECALHO_ID_TAMANHO + 1];
    unsigned long long canais_da_lista[ADS8688_MAX_CANAIS];
    for (int k = 0; k < config->num_canais; k++) {
        canais_da_lista[k] = (unsigned long long)config->canais[k];
    }
    for (unsigned k = 0; k < CABECALHO_ID_TAMANHO; k++) {
        snprintf(id_json + 2 * k, 3, "%02x", c->cabecalho.extensao.id_captura[k]);
    }
    progresso("inicio", ",\"id_captura\":\"%s\",\"continua\":%s,\"frequencia_hz\":%u,\"taxa_real_hz\":%.6f,"
              "\"canais\":%s,\"blocos\":%llu,\"amostras_por_bloco\":%u,\"bytes_por_bloco\":%zu,"
              "\"bytes_do_cabecalho\":%u,\"segundos_por_bloco\":%.6f,\"versao_protocolo_pru\":%u,"
              "\"bloco_automatico\":%s,\"fila_blocos\":%u", id_json,
              config->continua ? "true" : "false", config->frequencia, (double)PRU_CLOCK_HZ / (double)config->ticks,
              lista_json(canais_json, sizeof(canais_json), canais_da_lista, config->num_canais), config->blocos,
              config->amostras_por_bloco, c->bytes_por_bloco, CABECALHO_TAMANHO_TOTAL, c->segundos_por_bloco,
              c->placa.ctrl->versao_protocolo_pru, config->bloco_automatico ? "true" : "false", c->fila.capacidade);
}

// =====================================================================================================================
// Os blocos
// =====================================================================================================================

// [BLOCO CONFIGURÁVEL, 05/12/2026] Duas threads: esta só copia cada bloco pronto da DDR (mapeada sem cache: a parte
// lenta, ~150 ms por 2 MB) para uma vaga da fila e devolve o buffer à PRU; a de gravação (gravar_os_blocos) grava,
// na ordem, e faz as contas de cada bloco. Desde a v9 (11/11/2026) o buffer já era devolvido antes da gravação; a
// fila estende isso a muitos blocos: um cartão que trave por segundos não vira sobrescrita.
//
// Sem descarte de amostra: no AUTO_RST, o quadro do próprio AUTO_RST (na configuração, nunca gravado) é o que traz
// lixo; a 1ª amostra do laço já é do canal de menor número, e a amostra i é do canal da posição i % N.
static void copiar_os_blocos(struct captura *c) {
    volatile struct shared_control *ctrl = c->placa.ctrl;
    const volatile uint16_t *ddr = c->placa.ddr_map;
    const volatile uint16_t *buffers[BUFFERS_PING_PONG] = {ddr, ddr + SAMPLES_PER_BUFFER};
    volatile uint32_t *prontos[BUFFERS_PING_PONG] = {&ctrl->buffer_0_ready, &ctrl->buffer_1_ready};
    unsigned long long pedidos = c->config->blocos, copiados = 0;
    while (manter_execucao && !a_gravacao_parou(&c->fila) && (pedidos == 0 || copiados < pedidos)) {
        for (unsigned b = 0; b < BUFFERS_PING_PONG && manter_execucao; b++) {
            if (!*prontos[b] || (pedidos != 0 && copiados >= pedidos)) {
                continue;
            }
            struct bloco_da_fila *vaga = vaga_da_fila(&c->fila);
            if (vaga == NULL) {
                break;
            }
            vaga->visto = segundos_monotonicos();     // o bloco foi visto pronto: no máximo uma volta (2 ms) depois
            clock_gettime(CLOCK_REALTIME, &vaga->visto_no_relogio);
            memcpy(vaga->amostras, (const void *)buffers[b], c->bytes_por_bloco);
            // [13/11/2026] Os contadores que valem até este bloco: lidos com a cópia, antes de liberar o buffer (eles
            // saem 3 a 6 amostras depois da marca de pronto, evento 4 de spi_core.asm: depois da cópia, já saíram).
            vaga->contadores = ler_contadores_integridade(ctrl);
            *prontos[b] = 0;
            vaga->buffer = b;
            publicar_na_fila(&c->fila);
            copiados++;
        }
        usleep(2000);
    }
}

// Todos os blocos, da DDR para o arquivo ou para a saída contínua. Devolve 0, ou -1 se a thread de gravação não nasceu.
static int gravar_a_captura(struct captura *c, struct gravacao *gravacao) {
    // Os contadores do cabeçalho: os lidos com o último bloco gravado. Sem bloco nenhum, o que a PRU escreve antes da 1ª
    // amostra (a folga começa no período: "ainda não publicada" para o resumo e para o Python).
    c->integridade = (struct contadores_integridade){0, 0, 0, c->config->ticks, 0, 0, 0};
    for (int k = 0; k < ADS8688_MAX_CANAIS; k++) {
        c->resultado.canais[k].minimo = 0xFFFFu;
    }
    *gravacao = (struct gravacao){
        .fila = &c->fila, .config = c->config, .ctrl = c->placa.ctrl, .fluxo = c->fluxo, .arquivo = c->arquivo,
        .bytes_por_bloco = c->bytes_por_bloco, .segundos_por_bloco = c->segundos_por_bloco,
        .instante_da_largada = c->instante_da_largada, .resultado = &c->resultado, .integridade = &c->integridade,
        .fim_captura = c->inicio,
    };
    mostrar_progresso(0, c->config->blocos, c->segundos_por_bloco);
    pthread_t gravadora;
    if (pthread_create(&gravadora, NULL, gravar_os_blocos, gravacao) != 0) {
        erro("não deu para criar a thread de gravação.");
        return -1;
    }
    copiar_os_blocos(c);
    nada_mais_na_fila(&c->fila);
    pthread_join(gravadora, NULL);
    c->resultado.fila_maior = c->fila.maior_ocupacao;
    c->resultado.fila_capacidade = c->fila.capacidade;
    if (progresso_ativo) {
        putchar('\n');
        progresso_ativo = 0;
    }
    return 0;
}

// =====================================================================================================================
// O fim: o resultado e o cabeçalho final
// =====================================================================================================================

static void conferir_o_resultado(struct captura *c, const struct gravacao *g) {
    const struct configuracao *config = c->config;
    struct resultado *r = &c->resultado;
    if (r->adc_mudo) {
        erro("o ADC não está respondendo: as %u primeiras amostras do bloco %llu valem todas 0x%04X. %s A captura foi "
             "interrompida.", AMOSTRAS_CONFERIDAS_ADC_MUDO, r->blocos, g->valor_mudo,
             g->valor_mudo == 0
             ? "Causas prováveis: a placa de aquisição sem alimentação (a BeagleBone tem de estar na fonte de 5 V do "
               "conector: pelo USB, a placa fica desligada) ou os pinos da PRU sem configuração (sudo ./setup.sh)."
             : "A entrada está saturada (fundo de escala) ou o ADC travou.");
    }
    // Com --blocos 0 (até Ctrl+C), parar por um sinal é o fim normal; com os blocos contados, é uma captura cortada.
    r->interrompida = sinal_recebido != 0 && config->blocos != 0 && r->blocos < config->blocos;
    if (r->blocos >= 2 && g->instante_ultimo > g->instante_primeiro) {
        // Entre o 1º e o último bloco, pelo relógio do ARM: cada instante tem até 2 ms de atraso (o passo do laço),
        // ~0,1 % com 2 blocos de 2,6 s e proporcionalmente menos com mais blocos.
        r->taxa_medida = (double)(r->blocos - 1) * config->amostras_por_bloco /
                         (g->instante_ultimo - g->instante_primeiro);
    }
    if (r->blocos == 0 && !r->adc_mudo) {
        aviso("nenhum bloco gravado: '%s' tem só o cabeçalho.", config->continua ? "stdout" : config->arquivo);
    }
}

// Os campos [final] do cabeçalho.
static void completar_o_cabecalho(struct captura *c, const struct gravacao *g) {
    struct cabecalho_arquivo_campos *h = &c->cabecalho.campos;
    struct cabecalho_extensao_campos *x = &c->cabecalho.extensao;
    const struct resultado *r = &c->resultado;
    // [13/11/2026] Os contadores NÃO são relidos aqui: a PRU continua rodando, e esta leitura trazia os eventos de
    // amostras que não estão no arquivo (o bloco seguinte, um bloco que um sinal deixou sem gravar, o da gravação que
    // falhou). Os do cabeçalho são os lidos com o último bloco gravado.
    const struct contadores_integridade *n = &c->integridade;
    h->blocos_gravados = r->blocos;
    h->total_amostras_gravadas = r->amostras;
    x->crc32_amostras = g->crc_amostras;
    if (r->blocos > 0) {
        x->timestamp_fim_unix = (uint64_t)g->fim_captura.tv_sec;
        x->timestamp_fim_ns = (uint32_t)g->fim_captura.tv_nsec;
        x->duracao_monotonica_s = g->instante_ultimo - c->instante_da_largada;
        x->pior_bloco_ms = (uint32_t)(1e3 * r->pior_gravacao_s + 0.5);
        for (int k = 0; k < c->config->num_canais; k++) {
            x->codigo_minimo[k] = r->canais[k].minimo;
            x->codigo_maximo[k] = r->canais[k].maximo;
            x->amostras_saturadas[k] = r->canais[k].saturadas;
            x->media_codigos[k] = media_dos_codigos(&r->canais[k]);
            x->desvio_codigos[k] = desvio_dos_codigos(&r->canais[k]);
        }
    }
    h->amostras_atrasadas = n->amostras_atrasadas;
    h->buffers_sobrescritos = n->buffers_sobrescritos;
    h->quadros_preambulo_ruim = n->quadros_preambulo_ruim;
    h->taxa_medida_hz = r->taxa_medida;
    h->folga_minima_ciclos = n->folga_minima_ciclos;
    h->atraso_maximo_ciclos = n->atraso_maximo_ciclos;
    h->ciclos_rebase = c->placa.ctrl->ciclos_rebase;
    h->versao_protocolo_pru = c->placa.ctrl->versao_protocolo_pru;
    h->divergencias_fase_a = n->divergencias_fase_a;
    h->divergencias_fase_c = n->divergencias_fase_c;
    if (!c->config->continua) {
        struct statvfs disco;
        uint32_t total_kib, livre_kib;
        fflush(c->arquivo);
        espaco_em_disco(fstatvfs(fileno(c->arquivo), &disco) == 0, &disco, &total_kib, &livre_kib);
        h->disco_saida_livre_fim_kib = livre_kib;
    }
    atualizar_o_crc_do_cabecalho(&c->cabecalho);
}

// -o -: o cabeçalho final vai DEPOIS do último bloco. Com a saída fechada, não há para quem mandá-lo: quem recebeu
// fecha o arquivo com o que chegou.
static void terminar_a_saida_continua(struct captura *c) {
    struct resultado *r = &c->resultado;
    if (r->saida_fechada) {
        detalhe("o cabeçalho final não foi enviado: a saída fechou");
    } else if (enviar(c->fluxo, &c->cabecalho, sizeof(c->cabecalho)) != 0) {
        if (saida_se_foi(errno)) {
            erro("a saída %s antes do cabeçalho final: do outro lado, as amostras estão inteiras e o cabeçalho "
                 "é o provisório (quem recebeu fecha o arquivo).", errno == EPIPE ? "fechou" : "parou de andar");
            r->saida_fechada = 1;
        } else {
            erro("não deu para enviar o cabeçalho final (%s).", strerror(errno));
            r->erro_escrita = 1;
        }
    } else {
        detalhe("cabeçalho final enviado depois do último bloco (%llu blocos, %llu amostras)", r->blocos, r->amostras);
    }
    fechar_saida_continua(c->fluxo);
}

static void terminar_o_arquivo(struct captura *c) {
    struct resultado *r = &c->resultado;
    const char *nome = c->config->arquivo;
    if (fseek(c->arquivo, 0, SEEK_SET) != 0 || fwrite(&c->cabecalho, sizeof(c->cabecalho), 1, c->arquivo) != 1) {
        aviso("não deu para reescrever o cabeçalho final de '%s' (%s): as amostras estão íntegras, mas os blocos, os "
              "contadores e a taxa medida ficaram em 0 no cabeçalho.", nome, strerror(errno));
    } else {
        detalhe("cabeçalho final reescrito (%llu blocos, %llu amostras)", r->blocos, r->amostras);
    }
    // [11/11/2026] "Captura concluída" tem de valer mesmo se a placa for desligada logo depois, e um erro de disco no
    // fim tem de aparecer: até aqui o fclose não era conferido (o cabeçalho final fica no buffer do stdio até ele) e
    // nada mandava os dados da memória para o cartão. O fsync devolve EINVAL num arquivo que não o aceita (um pipe).
    errno = 0;
    int falha_ao_fechar = fflush(c->arquivo) != 0 || (fsync(fileno(c->arquivo)) != 0 && errno != EINVAL);
    int erro_ao_fechar = errno;
    if (fclose(c->arquivo) != 0 && !falha_ao_fechar) {
        falha_ao_fechar = 1;
        erro_ao_fechar = errno;
    }
    c->arquivo = NULL;
    if (falha_ao_fechar) {
        erro("não deu para terminar de gravar '%s' (%s): o arquivo pode estar incompleto.", nome,
             strerror(erro_ao_fechar));
        r->erro_escrita = 1;
    }
}

// [11/11/2026] Até aqui uma captura cortada por um sinal saía com 0: o coletar.sh a dava por feita (e o
// --continuar não a refazia), com menos blocos que os do plano.
static int codigo_da_captura(const struct captura *c) {
    const struct resultado *r = &c->resultado;
    return r->erro_escrita ? SAIDA_ERRO
           : r->saida_fechada ? SAIDA_FECHADA
           : r->adc_mudo ? SAIDA_ADC_MUDO
           : c->integridade.buffers_sobrescritos ? SAIDA_SOBRESCRITO
           : r->interrompida ? SAIDA_INTERROMPIDA : SAIDA_OK;
}

static void anunciar_o_fim(const struct captura *c, uint32_t crc_amostras, int codigo) {
    static const char *const MOTIVOS[] = {"ok", "erro", "uso", "sobrescrito", "adc_mudo", "interrompida",
                                          "saida_fechada", "ocupada"};
    const struct resultado *r = &c->resultado;
    const struct contadores_integridade *n = &c->integridade;
    progresso("fim", ",\"codigo\":%d,\"motivo\":\"%s\",\"blocos\":%llu,\"amostras\":%llu,\"crc32_amostras\":%u,"
              "\"taxa_medida_hz\":%.3f,\"amostras_atrasadas\":%u,\"buffers_sobrescritos\":%u,"
              "\"quadros_preambulo_ruim\":%u", codigo, MOTIVOS[codigo], r->blocos, r->amostras, crc_amostras,
              r->taxa_medida, n->amostras_atrasadas, n->buffers_sobrescritos, n->quadros_preambulo_ruim);
}

// =====================================================================================================================
// A captura, passo a passo
// =====================================================================================================================

// Com a PRU ligada, até o arquivo fechado. Devolve o código de saída; *gravou diz se a captura chegou aos blocos (o
// resultado impresso e a linha "fim"). Não para a PRU: quem chamou a para, em qualquer caminho.
static int capturar(struct captura *c, struct gravacao *gravacao, int argc, char *argv[], int *gravou) {
    *gravou = 0;
    if (esperar_protocolo_da_pru(c->placa.ctrl) != 0) {
        return SAIDA_ERRO;
    }
    detalhe("PRU reiniciada e configurada (protocolo %u)", VERSAO_PROTOCOLO_PRU);
    if (criar_o_arquivo(c) != 0) {
        return SAIDA_ERRO;
    }
    preencher_os_campos(c);
    preencher_a_extensao(c, argc, argv);
    int codigo = gravar_o_cabecalho_inicial(c);
    if (codigo != SAIDA_OK) {
        return codigo;
    }
    anunciar_o_inicio(c);
    if (gravar_a_captura(c, gravacao) != 0) {
        return SAIDA_ERRO;
    }
    *gravou = 1;
    conferir_o_resultado(c, gravacao);
    completar_o_cabecalho(c, gravacao);
    if (c->config->continua) {
        terminar_a_saida_continua(c);
    } else {
        terminar_o_arquivo(c);
    }
    imprimir_resultado(c->config, c->placa.ctrl, &c->integridade, &c->resultado);
    return codigo_da_captura(c);
}

int executar_captura(const struct configuracao *config, int argc, char *argv[]) {
    if (geteuid() != 0) {
        erro("o ler_adc precisa de root (a PRU, os pinos e /dev/mem): rode com sudo.");
        return SAIDA_ERRO;
    }
    // Uma captura por vez: a trava antes de tocar na PRU, aberta até o fim (o sistema a solta quando o processo acaba).
    int codigo_da_trava;
    pegar_a_trava(config->sem_fila, config->espera_maxima_s, config->continua ? "-" : config->arquivo, &codigo_da_trava);
    if (codigo_da_trava != SAIDA_OK) {
        return codigo_da_trava;
    }
    struct captura c;
    memset(&c, 0, sizeof(c));       // o padding e os campos não usados do cabeçalho determinísticos (o CRC também)
    c.config = config;
    c.bytes_por_bloco = (size_t)config->amostras_por_bloco * sizeof(uint16_t);
    c.segundos_por_bloco = (double)config->amostras_por_bloco * (double)config->ticks / (double)PRU_CLOCK_HZ;
    // -o -: daqui em diante o fd 1 é o stderr, e a captura vai pela cópia do stdout de quem chamou.
    c.fluxo = config->continua ? abrir_saida_continua() : -1;
    if (config->continua && c.fluxo < 0) {
        erro("não deu para preparar a saída contínua no stdout (%s).", strerror(errno));
        return SAIDA_ERRO;
    }
    ler_sistema(&c.sistema);
    imprimir_configuracao(config, &c.sistema, c.segundos_por_bloco);

    if (abrir_placa(&c.placa) != 0) {
        return SAIDA_ERRO;
    }
    // A fila de gravação, antes de a PRU começar (a memória tocada: nada de faltar no meio da captura).
    if (abrir_fila(&c.fila, c.bytes_por_bloco, c.sistema.memoria_disponivel_kib) != 0) {
        fechar_placa(&c.placa);
        return SAIDA_ERRO;
    }
    detalhe("fila de gravação: %u blocos (%.1f MiB, %.1f s)", c.fila.capacidade,
            (double)c.fila.capacidade * (double)c.bytes_por_bloco / 1048576.0, c.fila.capacidade * c.segundos_por_bloco);
    if (reiniciar_pru_antes_da_captura(c.placa.ctrl) != 0) {
        fechar_fila(&c.fila);
        fechar_placa(&c.placa);
        return SAIDA_ERRO;
    }

    // Com a PRU ligada há um caminho só de saída, e ele a para: senão ela seguiria escrevendo na DDR até a próxima.
    soltar_a_pru(&c);
    struct gravacao gravacao;
    int gravou;
    int codigo = capturar(&c, &gravacao, argc, argv, &gravou);
    if (escrever_estado_remoteproc("stop") == 0) {
        detalhe("PRU parada (a próxima captura a liga de novo)");
    }
    if (c.arquivo != NULL) {        // só num erro: no fim normal, o terminar_o_arquivo já o fechou
        fclose(c.arquivo);
    }
    fechar_fila(&c.fila);
    fechar_placa(&c.placa);
    if (gravou) {
        anunciar_o_fim(&c, gravacao.crc_amostras, codigo);
    }
    return codigo;
}
