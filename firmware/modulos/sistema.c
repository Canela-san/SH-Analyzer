#include "sistema.h"

#include <limits.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/statvfs.h>
#include <sys/sysinfo.h>
#include <sys/timex.h>
#include <sys/types.h>
#include <sys/utsname.h>
#include <unistd.h>

#include "cabecalho.h"

// Lidos uma vez, antes de a PRU começar: o que explica uma captura depois (qual imagem e kernel; qual placa, porque o
// erro do cristal, e da taxa, é de cada uma; se a data do cabeçalho é confiável; quanto disco havia). O que não der
// para ler fica vazio ou VALOR_DESCONHECIDO: nada aqui impede uma captura.

#ifndef SI_LOAD_SHIFT
#define SI_LOAD_SHIFT 16                // a escala de sysinfo.loads (linux/sysinfo.h)
#endif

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
uint32_t relogio_sincronizado(void) {
    struct timex t;
    memset(&t, 0, sizeof(t));           // modes = 0: só lê
    int estado = adjtimex(&t);
    if (estado < 0) {
        return VALOR_DESCONHECIDO;
    }
    return (estado == TIME_ERROR || (t.status & STA_UNSYNC)) ? 0u : 1u;
}

uint32_t memoria_disponivel_kib(const char *meminfo) {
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
void espaco_em_disco(int ok, const struct statvfs *s, uint32_t *total_kib, uint32_t *livre_kib) {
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

void ler_sistema(struct sistema *s) {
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
