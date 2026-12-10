#include "pru.h"

#include <errno.h>
#include <fcntl.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#include "../memoria_pru.h"
#include "constantes.h"
#include "terminal.h"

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

int escrever_estado_remoteproc(const char *comando) {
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
int reiniciar_pru_antes_da_captura(volatile struct shared_control *ctrl) {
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

// Confere a PRU0 no remoteproc, a reserva da DDR e os pinos da PRU e mapeia a RAM compartilhada e os buffers. 0, ou -1
// com o erro impresso.
int abrir_placa(struct placa *p) {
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

void fechar_placa(struct placa *p) {
    munmap(p->ddr_map, p->bytes_por_buffer * BUFFERS_PING_PONG);
    munmap(p->ctrl_map, 4096);
    close(p->mem_fd);
}

// A configuração de uma captura na RAM compartilhada, com a PRU já reiniciada (reiniciar_pru_antes_da_captura). Ela
// só a lê depois do config_ready = 1, que fica com quem chama (a captura marca o instante da largada logo antes).
// bytes_por_buffer: o espaço de cada buffer na DDR (o máximo, sempre); amostras_por_buffer: quanto dele a PRU enche
// antes de trocar (o bloco desta captura, desde 05/12/2026).
void escrever_configuracao_da_pru(volatile struct shared_control *ctrl, size_t bytes_por_buffer, uint32_t ticks,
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
int esperar_protocolo_da_pru(volatile struct shared_control *ctrl) {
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

// 1 se as n amostras são todas iguais: o ADC não respondeu (SDO parado) ou a entrada está saturada.
int amostras_todas_iguais(const volatile uint16_t *amostras, size_t n) {
    for (size_t i = 1; i < n; i++) {
        if (amostras[i] != amostras[0]) {
            return 0;
        }
    }
    return 1;
}

struct contadores_integridade ler_contadores_integridade(volatile struct shared_control *ctrl) {
    struct contadores_integridade c = {
        ctrl->amostras_atrasadas, ctrl->buffers_sobrescritos, ctrl->quadros_preambulo_ruim,
        ctrl->folga_minima_ciclos, ctrl->atraso_maximo_ciclos, ctrl->divergencias_fase_a, ctrl->divergencias_fase_c
    };
    return c;
}

// Avisa do que aumentou desde a última leitura e guarda a nova.
void conferir_integridade(const struct contadores_integridade *agora, struct contadores_integridade *vistos) {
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
