#include "relatorio.h"

#include <stdint.h>
#include <stdio.h>

#include "../memoria_pru.h"
#include "cabecalho.h"
#include "constantes.h"
#include "estatistica.h"
#include "parsing.h"
#include "pru.h"
#include "sistema.h"
#include "terminal.h"

double gib(uint32_t kib) {
    return (double)kib / (1024.0 * 1024.0);
}

void imprimir_configuracao(const struct configuracao *c, const struct sistema *s, double segundos_por_bloco) {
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

void imprimir_resultado(const struct configuracao *c, volatile struct shared_control *ctrl,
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
