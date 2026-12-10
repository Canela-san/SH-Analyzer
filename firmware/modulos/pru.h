/*
 * A PRU0 vista do ARM: a memória reservada e os pinos conferidos, o remoteproc, o mmap, a configuração e os contadores
 * que ela publica. O contrato está em memoria_pru.h; o programa dela, em pru_main.c e spi_core.asm.
 */
#ifndef LER_ADC_PRU_H
#define LER_ADC_PRU_H

#include <stddef.h>
#include <stdint.h>

#include "../memoria_pru.h"

// Os caminhos da placa podem ser trocados na compilação (os #ifndef daqui, do pru.c e do trava.c):
// tests/firmware/test_ler_adc_captura.py compila o ler_adc com eles apontando para uma placa falsa (um arquivo no lugar
// do /dev/mem e uma PRU em Python) e roda a captura inteira no computador.
#ifndef REMOTEPROC_PRU0_ESTADO
#define REMOTEPROC_PRU0_ESTADO "/sys/class/remoteproc/remoteproc1/state"
#endif

// Com o ruído do ADC (~0,8 LSB rms), tantas amostras iguais seguidas só acontecem com o ADC mudo (SDO parado em 0: a
// placa de aquisição sem alimentação ou os pinos da PRU sem configuração) ou com a entrada saturada.
#define AMOSTRAS_CONFERIDAS_ADC_MUDO 65536u

// A RAM compartilhada da PRU e os dois buffers da DDR, mapeados pelo /dev/mem (a captura e o verificar).
struct placa {
    int mem_fd;
    void *ctrl_map;
    void *ddr_map;
    size_t bytes_por_buffer;
    volatile struct shared_control *ctrl;
};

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

int escrever_estado_remoteproc(const char *comando);
int reiniciar_pru_antes_da_captura(volatile struct shared_control *ctrl);
int abrir_placa(struct placa *p);
void fechar_placa(struct placa *p);
void escrever_configuracao_da_pru(volatile struct shared_control *ctrl, size_t bytes_por_buffer, uint32_t ticks,
                                  uint32_t mascara, uint32_t range_sel, const uint32_t atrasos_cs[3],
                                  uint32_t modo_spi, uint32_t amostras_por_buffer);
int esperar_protocolo_da_pru(volatile struct shared_control *ctrl);
int amostras_todas_iguais(const volatile uint16_t *amostras, size_t n);
struct contadores_integridade ler_contadores_integridade(volatile struct shared_control *ctrl);
void conferir_integridade(const struct contadores_integridade *agora, struct contadores_integridade *vistos);

#endif
