/*
 * Para onde a captura vai quando não é um arquivo (-o -) e as linhas que um programa lê (--progresso-json).
 */
#ifndef LER_ADC_SAIDA_H
#define LER_ADC_SAIDA_H

#include <stddef.h>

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

int abrir_saida_continua(void);
void fechar_saida_continua(int fd);
int enviar(int fd, const void *dados, size_t tamanho);
int saida_se_foi(int erro_da_escrita);
__attribute__((format(printf, 2, 3)))
void progresso(const char *evento, const char *formato, ...);
const char *lista_json(char *texto, size_t tamanho, const unsigned long long *valores, int n);
void mostrar_progresso(unsigned long long feitos, unsigned long long total, double segundos_por_bloco);

#endif
