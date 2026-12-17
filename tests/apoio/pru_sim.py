"""Mini-simulador do subconjunto de assembly PRU (sintaxe TI ``clpru``) usado em ``firmware/spi_core.asm``.

Para que serve
    O assembly da PRU só roda no BeagleBone, e o ``clpru`` (compilador da TI) não existe no CI. Este módulo lê o
    ``spi_core.asm`` de verdade, expande os macros e executa as instruções num modelo simples (registradores de 32
    bits, memória compartilhada, contador de ciclos e os pinos SCLK/MOSI/CS em ``r30``). Com isso dá para conferir,
    sem hardware, a **lógica**: quais palavras de 16 bits seguem pelo MOSI em cada transação SPI (configuração do
    ADS8688), em que ordem, com quantos ciclos de SCLK, e se o laço principal grava amostras.

O contador de ciclos (``0x2200C``) TRAVA em 0xFFFFFFFF, como o da PRU de verdade (não dá a volta), e uma escrita
nele o ZERA, qualquer que seja o valor escrito, como na BeagleBone com a PRU rodando (medido em 21/10/2026: o firmware
que escrevia CYCLE - 2^31 atrasava a grade em 5 a 13 µs a cada 10,74 s; até então o simulador gravava o valor e não
via o defeito). O instante de cada descida do CS fica em ``instantes_cs`` -- dá para conferir a grade de tempo.

Latências de memória (:class:`Latencias`)
    Por padrão cada instrução vale 1 ciclo. Na PRU de verdade ``LBBO``/``SBBO`` custam mais, a leitura do contador
    acontece em algum ciclo DENTRO do ``LBBO``, o zero do contador vale algum tempo depois do ``SBBO`` começar, e uma
    escrita na DDR pode esperar o barramento. :class:`Latencias` modela tudo isso, para os testes conferirem que a
    grade de tempo não depende desses números (que não se conhecem sem bancada).

O que NÃO garante
    * Temporização real (os números de :class:`Latencias` são hipóteses, não medidas).
    * Que o ``clpru`` aceita a sintaxe (o simulador é mais tolerante em alguns pontos). Compilar no BeagleBone
      (``make`` em ``firmware/``) continua obrigatório.
    * O comportamento do ADS8688: o MISO é um modelo mínimo (ver :class:`ModeloADC`).

Verificações estáticas feitas ao carregar: tamanho em instruções (a IMEM da PRU0 tem 2048) e alcance dos
desvios ``QB*`` (10 bits com sinal: +-511 instruções; desvios mais longos têm que usar ``JMP``).

Laços de espera
    Um laço ``SUB rX, rX, 1`` / ``QBNE (o próprio SUB), rX, 0`` é adiantado de uma vez (o registrador vai a 2 e os
    ciclos pulados são somados): o resultado é o mesmo, ciclo a ciclo, e a espera de 2 ms do começo da captura
    (400.000 ciclos) não custa 400.000 passos do simulador a cada teste. ``atalho_nas_esperas=False`` desliga.

Instruções suportadas: ``LDI MOV ADD SUB OR AND XOR LSL LSR MIN MAX SET CLR NOP LBBO SBBO QBA QBBC QBBS QBEQ QBNE
QBGT QBGE QBLT QBLE JMP``. Uma instrução fora dessa lista levanta :class:`ErroSimulacao` -- amplie ``_EXECUTORES`` se
precisar de outra. Nas comparações ``QBGT/QBGE/QBLT/QBLE rótulo, REG1, OP`` o operando da DIREITA é o primeiro da
comparação, como no manual da TI (SPRUIJ2): ``QBGT x, r1, 5`` desvia se 5 > r1. Comparações e ``MIN``/``MAX`` sem
sinal.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

MASCARA32 = 0xFFFFFFFF
LIMITE_DESVIO_QB = 511  # QB*: deslocamento de 10 bits com sinal, em instruções
INSTRUCOES_IMEM_PRU = 2048  # 8 KB / 4 bytes

PINO_SCLK = 0
PINO_MOSI = 1
PINO_CS = 3
BIT_MISO_R31 = 2

ENDERECO_CONTADOR_CICLOS = 0x0002200C
ENDERECO_SHARED_RAM = 0x00010000


@dataclass
class Latencias:
    """Custos extras das instruções de memória (o padrão, tudo 0, é 1 ciclo por instrução).

    ``efeito_escrita`` não pode passar de ``1 + escrita + amostra_leitura``: a leitura seguinte do contador tem de ver
    o zero (no hardware, uma escrita e uma leitura no mesmo registrador saem em ordem)."""

    leitura: int = 0  # ciclos a mais de todo LBBO
    amostra_leitura: int = 0  # em que ciclo de um LBBO o contador é lido (0 = o 1º)
    escrita: int = 0  # ciclos a mais de todo SBBO fora da DDR
    efeito_escrita: int = 0  # ciclos depois do começo do SBBO em que o zero do contador passa a valer
    ddr: Callable[[], int] | None = None  # ciclos a mais de cada SBBO na DDR (None = ``escrita``)
    # Na RAM compartilhada (shared_control), se diferente dos registradores de controle (None = ``leitura``/``escrita``)
    leitura_compartilhada: int | None = None
    escrita_compartilhada: int | None = None


# [F12] Latências que reproduzem a PRU de verdade (BeagleBone, medidas em 22/10/2026 com o firmware anterior, o da
# leitura do bit com desvio): o simulador com elas dá a mesma folga que a placa publicou.
#   * LBBO do contador + SBBO no bloco de controle = 7 ciclos entre as leituras (``ciclos_rebase`` de toda captura).
#   * Quadro comum = 605 + (bits 1 da amostra) ciclos entre duas 1ªs leituras do contador: folga de exatamente 20
#     ciclos a 640 nas 43 capturas de calibração de 22/10 (o tom cruza o meio da escala: 0x7FFF, 15 bits 1) e a
#     fração de amostras atrasadas da varredura J do T7f. Com 1 ciclo por instrução o simulador dava 616.
#   * Troca de buffer (5 acessos à RAM compartilhada de uma vez): folga de 11 a 13 ciclos no T1 de 22/10 (entrada em
#     curto, ~3 bits 1 por amostra) e de 3 a 5 nas capturas longas com o tom (o pior de 17 a 90 trocas).
LATENCIAS_PRU_REAL = Latencias(leitura=3, escrita=2, ddr=lambda: 1, leitura_compartilhada=2, escrita_compartilhada=2)


class ErroSimulacao(Exception):
    """Instrução não suportada, operando inválido ou limite de ciclos excedido."""


@dataclass
class Instrucao:
    mnemonico: str
    operandos: list[str]
    linha: int
    texto: str


@dataclass
class Transacao:
    """Uma transação SPI (CS baixo -> CS alto): palavra enviada pelo MOSI, amostrada na borda de descida do SCLK."""

    bits_mosi: list[int] = field(default_factory=list)

    @property
    def ciclos_sclk(self) -> int:
        return len(self.bits_mosi)

    @property
    def palavra16(self) -> int:
        """Os 16 primeiros bits (o comando), MSB primeiro."""
        valor = 0
        for bit in self.bits_mosi[:16]:
            valor = (valor << 1) | bit
        return valor


class ModeloADC:
    """MISO mínimo: devolve, bit a bit, uma palavra fixa por quadro de dados (só para o laço principal rodar).

    Nas 16 primeiras bordas o SDO fica em 0, como o ADS8688 de verdade (datasheet 8.4.1.1.4); ``ruido_no_quadro``
    (número do quadro, a partir de 0) põe um 1 nessa fase -- o que um reflexo na linha faria.

    ``atraso_ciclos``: o caminho de volta do SDO (o SCLK pelo isolador, o atraso de saída do ADC e o SDO de volta
    pelo isolador). O bit lançado numa borda de descida do SCLK só aparece em ``r31`` ``atraso_ciclos`` ciclos depois
    dela (0 = na instrução seguinte à da borda). É o que o SPI rápido precisa para ser conferido."""

    def __init__(self, palavra: int = 0x8000, ruido_no_quadro: set[int] | None = None, atraso_ciclos: int = 0) -> None:
        self.palavra = palavra
        self.ruido_no_quadro = ruido_no_quadro or set()
        self.atraso_ciclos = atraso_ciclos
        self._indice = 0
        self._quadro = -1

    def novo_quadro(self) -> None:
        self._indice = 0
        self._quadro += 1

    def proximo_bit(self, clocks_no_quadro: int) -> int:
        if clocks_no_quadro < 16:
            return 1 if self._quadro in self.ruido_no_quadro and clocks_no_quadro == 7 else 0
        indice = clocks_no_quadro - 16
        return (self.palavra >> (15 - indice)) & 1 if indice < 16 else 0


# ---------------------------------------------------------------------------
# Leitura do fonte
# ---------------------------------------------------------------------------
_RE_ROTULO = re.compile(r"^([A-Za-z_][\w?]*):\s*(.*)$")


def _sem_comentario(linha: str) -> str:
    return linha.split(";", 1)[0].strip()


def _expandir(texto: str) -> list[tuple[int, str]]:
    """Expande ``.macro``/``.endm`` e devolve [(número_da_linha, linha)] só com rótulos e instruções."""
    macros: dict[str, list[tuple[int, str]]] = {}
    saida_bruta: list[tuple[int, str]] = []
    dentro: str | None = None
    corpo: list[tuple[int, str]] = []
    for numero, linha_original in enumerate(texto.splitlines(), start=1):
        linha = _sem_comentario(linha_original)
        if not linha:
            continue
        m = re.match(r"^(\w+)\s+\.macro\b", linha)
        if m:
            dentro, corpo = m.group(1), []
            continue
        if linha.startswith(".endm"):
            assert dentro is not None
            macros[dentro] = corpo
            dentro = None
            continue
        if dentro is not None:
            corpo.append((numero, linha))
        else:
            saida_bruta.append((numero, linha))

    saida: list[tuple[int, str]] = []
    contador = 0
    for numero, linha in saida_bruta:
        if linha.startswith("."):
            continue  # .global, .sect...
        if linha in macros:
            contador += 1
            for n_macro, l_macro in macros[linha]:
                saida.append((n_macro, l_macro.replace("?", f"__m{contador}")))
        else:
            saida.append((numero, linha))
    return saida


def carregar_programa(caminho: Path) -> tuple[list[Instrucao], dict[str, int]]:
    """Devolve (instruções, rótulo -> índice da instrução)."""
    instrucoes: list[Instrucao] = []
    rotulos: dict[str, int] = {}
    for numero, linha in _expandir(caminho.read_text(encoding="utf-8")):
        while True:
            m = _RE_ROTULO.match(linha)
            if not m:
                break
            nome, linha = m.group(1), m.group(2).strip()
            if nome in rotulos:
                raise ErroSimulacao(f"rótulo duplicado '{nome}' (linha {numero})")
            rotulos[nome] = len(instrucoes)
        if not linha:
            continue
        partes = linha.split(None, 1)
        operandos = [o.strip() for o in partes[1].split(",")] if len(partes) > 1 else []
        instrucoes.append(Instrucao(partes[0].upper(), operandos, numero, linha))
    return instrucoes, rotulos


# ---------------------------------------------------------------------------
# Máquina
# ---------------------------------------------------------------------------
_RE_REG = re.compile(r"^&?r(\d+)(?:\.(b[0-3]|w[0-2]))?$", re.IGNORECASE)
_CAMPOS = {"b0": (0, 8), "b1": (8, 8), "b2": (16, 8), "b3": (24, 8), "w0": (0, 16), "w1": (8, 16), "w2": (16, 16)}


class PRU:
    def __init__(
        self,
        caminho_asm: Path,
        memoria_inicial: dict[int, int] | None = None,
        adc: ModeloADC | None = None,
        latencias: Latencias | None = None,
        atalho_nas_esperas: bool = True,
    ):
        self.instrucoes, self.rotulos = carregar_programa(caminho_asm)
        self._esperas = self._lacos_de_espera() if atalho_nas_esperas else {}
        self.regs = [0] * 32
        self.memoria: dict[int, int] = {}
        self.latencias = latencias or Latencias()
        self.ciclo = 0
        self.base_contador = 0
        self._zero_em: int | None = None  # ciclo em que um zero do contador já pedido passa a valer
        self._custo = 1
        for endereco, valor32 in (memoria_inicial or {}).items():
            self.escrever_mem(endereco, valor32, 4)
        self.regs[14] = ENDERECO_SHARED_RAM  # ABI do C: 1º argumento em r14
        self.pc = self.rotulos.get("ler_ads8688_asm", 0)
        self.adc = adc or ModeloADC()
        self.transacoes: list[Transacao] = []
        self.instantes_cs: list[int] = []  # ciclo de cada descida do CS (o instante da amostra)
        self.instantes_cs_sobe: list[int] = []  # ciclo de cada subida do CS (fim da transação)
        self.escritas_ddr: list[tuple[int, int]] = []
        self.acessos_compartilhada: list[int] = []  # ciclo de cada LBBO/SBBO no shared_control
        self._atual: Transacao | None = None
        self._r30_anterior = 0
        self._clocks_quadro = 0
        self._bordas_quadro: list[int] = []  # ciclo de cada descida do SCLK no quadro atual
        self.violacoes_desvio: list[str] = []
        self._verificar_estaticamente()

    # -- verificações estáticas ---------------------------------------------
    @property
    def total_instrucoes(self) -> int:
        return len(self.instrucoes)

    def _verificar_estaticamente(self) -> None:
        for indice, ins in enumerate(self.instrucoes):
            if ins.mnemonico.startswith("QB") and ins.operandos:
                alvo = ins.operandos[0]
                if alvo not in self.rotulos:
                    raise ErroSimulacao(f"linha {ins.linha}: rótulo '{alvo}' não existe")
                distancia = self.rotulos[alvo] - indice
                if abs(distancia) > LIMITE_DESVIO_QB:
                    self.violacoes_desvio.append(
                        f"linha {ins.linha}: '{ins.texto}' salta {distancia:+d} instruções (limite +-{LIMITE_DESVIO_QB}); use JMP"
                    )

    def _lacos_de_espera(self) -> dict[int, int]:
        """Índice do SUB -> número do registrador, para cada laço ``X: SUB r, r, 1`` / ``QBNE X, r, 0``."""
        lacos = {}
        for indice, (sub, qbne) in enumerate(zip(self.instrucoes, self.instrucoes[1:])):
            if sub.mnemonico != "SUB" or qbne.mnemonico != "QBNE":
                continue
            m = re.fullmatch(r"r(\d+)", sub.operandos[0], re.IGNORECASE)
            if (
                m
                and sub.operandos[1:] == [sub.operandos[0], "1"]
                and qbne.operandos[1:] == [sub.operandos[0], "0"]
                and self.rotulos.get(qbne.operandos[0]) == indice
            ):
                lacos[indice] = int(m.group(1))
        return lacos

    # -- registradores -------------------------------------------------------
    def _decodificar(self, operando: str) -> tuple[int, int, int] | None:
        m = _RE_REG.match(operando)
        if not m:
            return None
        numero = int(m.group(1))
        campo = m.group(2)
        inicio, largura = _CAMPOS[campo.lower()] if campo else (0, 32)
        return numero, inicio, largura

    def _ler(self, operando: str) -> int:
        decod = self._decodificar(operando)
        if decod is None:
            return int(operando, 0) & MASCARA32
        numero, inicio, largura = decod
        valor = self.regs[numero] if numero != 31 else self._r31()
        return (valor >> inicio) & ((1 << largura) - 1)

    def _escrever(self, operando: str, valor: int) -> None:
        decod = self._decodificar(operando)
        if decod is None:
            raise ErroSimulacao(f"destino inválido: {operando}")
        numero, inicio, largura = decod
        mascara = ((1 << largura) - 1) << inicio
        self.regs[numero] = (self.regs[numero] & ~mascara & MASCARA32) | ((valor << inicio) & mascara)

    def _r31(self) -> int:
        # as bordas de descida deste quadro que já "voltaram" pelo caminho do SDO (ModeloADC.atraso_ciclos)
        visiveis = sum(1 for borda in self._bordas_quadro if borda + self.adc.atraso_ciclos <= self.ciclo)
        miso = self.adc.proximo_bit(visiveis)
        return (miso & 1) << BIT_MISO_R31

    # -- memória -------------------------------------------------------------
    def _base(self, instante: int) -> int:
        if self._zero_em is not None and instante >= self._zero_em:
            self.base_contador, self._zero_em = self._zero_em, None
        return self.base_contador

    def ler_mem(self, endereco: int, n: int) -> int:
        if endereco == ENDERECO_CONTADOR_CICLOS:
            instante = self.ciclo + self.latencias.amostra_leitura
            return min(max(instante - self._base(instante), 0), MASCARA32)  # trava em 0xFFFFFFFF, como na PRU
        return sum(self.memoria.get(endereco + i, 0) << (8 * i) for i in range(n))

    def escrever_mem(self, endereco: int, valor: int, n: int) -> None:
        if endereco == ENDERECO_CONTADOR_CICLOS:
            self._zero_em = self.ciclo + self.latencias.efeito_escrita  # zera, qualquer que seja o valor (ver o topo)
            return
        for i in range(n):
            self.memoria[endereco + i] = (valor >> (8 * i)) & 0xFF

    # -- pinos -----------------------------------------------------------------
    def _observar_pinos(self) -> None:
        r30 = self.regs[30]
        mudou = r30 ^ self._r30_anterior
        if mudou:
            cs_antes = (self._r30_anterior >> PINO_CS) & 1
            cs_agora = (r30 >> PINO_CS) & 1
            if mudou & (1 << PINO_CS):
                if cs_antes == 1 and cs_agora == 0:  # CS desceu: começa a transação
                    self.instantes_cs.append(self.ciclo)
                    self._atual = Transacao()
                    self._clocks_quadro = 0
                    self._bordas_quadro = []
                    self.adc.novo_quadro()
                elif cs_antes == 0 and cs_agora == 1 and self._atual is not None:
                    self.instantes_cs_sobe.append(self.ciclo)
                    self.transacoes.append(self._atual)
                    self._atual = None
            if mudou & (1 << PINO_SCLK) and not (r30 >> PINO_SCLK) & 1 and self._atual is not None:
                self._atual.bits_mosi.append((r30 >> PINO_MOSI) & 1)  # SDI é lido na borda de descida
                self._clocks_quadro += 1
                self._bordas_quadro.append(self.ciclo)
        self._r30_anterior = r30

    # -- execução --------------------------------------------------------------
    def executar(self, max_transacoes: int | None = None, max_ciclos: int = 5_000_000) -> None:
        """Roda até ``max_transacoes`` transações SPI completas (ou ``max_ciclos``)."""
        while self.ciclo < max_ciclos:
            if max_transacoes is not None and len(self.transacoes) >= max_transacoes:
                return
            if self.pc >= len(self.instrucoes):
                raise ErroSimulacao("PC fora do programa")
            ins = self.instrucoes[self.pc]
            registrador = self._esperas.get(self.pc)
            if registrador is not None and self.regs[registrador] > 2:
                # Um laço de espera com v voltas pela frente (2 ciclos cada): pula v - 2 e deixa as 2 últimas rodarem.
                self.ciclo += 2 * (self.regs[registrador] - 2)
                self.regs[registrador] = 2
            executor = _EXECUTORES.get(ins.mnemonico)
            if executor is None:
                raise ErroSimulacao(f"linha {ins.linha}: instrução não suportada: {ins.texto}")
            self._custo = 1
            proximo = executor(self, ins)
            self.pc = self.pc + 1 if proximo is None else proximo
            self.ciclo += self._custo
            self._observar_pinos()
        raise ErroSimulacao(f"limite de {max_ciclos} ciclos excedido (PC na linha {self.instrucoes[self.pc].linha})")


def _alvo(maq: PRU, nome: str) -> int:
    return maq.rotulos[nome]


def _ex_ldi(m: PRU, i: Instrucao):
    destino, valor = i.operandos
    if m._decodificar(destino)[2] == 32:  # LDI sem subcampo zera o resto do registrador
        m._escrever(destino, int(valor, 0) & 0xFFFF)
    else:
        m._escrever(destino, int(valor, 0))


def _ex_mov(m: PRU, i: Instrucao):
    m._escrever(i.operandos[0], m._ler(i.operandos[1]))


def _aritmetica(operacao):
    def executor(m: PRU, i: Instrucao):
        destino, a, b = i.operandos
        m._escrever(destino, operacao(m._ler(a), m._ler(b)) & MASCARA32)

    return executor


def _ex_set(m: PRU, i: Instrucao):
    destino, origem, bit = i.operandos
    m._escrever(destino, m._ler(origem) | (1 << m._ler(bit)))


def _ex_clr(m: PRU, i: Instrucao):
    destino, origem, bit = i.operandos
    m._escrever(destino, m._ler(origem) & ~(1 << m._ler(bit)))


def _ex_nop(m: PRU, i: Instrucao):
    return None


def _compartilhada(endereco: int) -> bool:
    """A RAM compartilhada da PRU (12 KB a partir de 0x10000), onde fica o shared_control."""
    return ENDERECO_SHARED_RAM <= endereco < ENDERECO_SHARED_RAM + 0x3000


def _ex_lbbo(m: PRU, i: Instrucao):
    destino, base, deslocamento, n = i.operandos
    if m._decodificar(deslocamento) is not None:
        raise ErroSimulacao(f"linha {i.linha}: este simulador só aceita deslocamento imediato em LBBO")
    endereco = (m._ler(base) + int(deslocamento, 0)) & MASCARA32
    quantidade = int(n, 0)
    decodificado = m._decodificar(destino)
    assert decodificado is not None
    numero, inicio, _ = decodificado
    lat = m.latencias
    if _compartilhada(endereco):
        m.acessos_compartilhada.append(m.ciclo)
    m._custo += (
        lat.leitura_compartilhada if _compartilhada(endereco) and lat.leitura_compartilhada is not None else lat.leitura
    )
    if quantidade > 4:  # vários registradores seguidos (LBBO &r9, ..., 12)
        if inicio or quantidade % 4:
            raise ErroSimulacao(
                f"linha {i.linha}: LBBO de vários registradores precisa de registrador inteiro e n múltiplo de 4"
            )
        for k in range(quantidade // 4):
            m.regs[numero + k] = m.ler_mem(endereco + 4 * k, 4)
        return
    valor = m.ler_mem(endereco, quantidade)
    mascara = ((1 << (8 * quantidade)) - 1) << inicio
    m.regs[numero] = (m.regs[numero] & ~mascara & MASCARA32) | ((valor << inicio) & mascara)


def _ex_sbbo(m: PRU, i: Instrucao):
    origem, base, deslocamento, n = i.operandos
    if m._decodificar(deslocamento) is not None:
        raise ErroSimulacao(f"linha {i.linha}: este simulador só aceita deslocamento imediato em SBBO")
    endereco = (m._ler(base) + int(deslocamento, 0)) & MASCARA32
    quantidade = int(n, 0)
    decodificado = m._decodificar(origem)
    assert decodificado is not None
    numero, inicio, _ = decodificado
    ddr = endereco >= 0x90000000
    lat = m.latencias
    if _compartilhada(endereco):
        m.acessos_compartilhada.append(m.ciclo)
    if ddr and lat.ddr is not None:
        m._custo += lat.ddr()
    elif _compartilhada(endereco) and lat.escrita_compartilhada is not None:
        m._custo += lat.escrita_compartilhada
    else:
        m._custo += lat.escrita
    if quantidade > 4:  # vários registradores seguidos (SBBO &r6, ..., 12)
        if inicio or quantidade % 4:
            raise ErroSimulacao(
                f"linha {i.linha}: SBBO de vários registradores precisa de registrador inteiro e n múltiplo de 4"
            )
        for k in range(quantidade // 4):
            m.escrever_mem(endereco + 4 * k, m.regs[numero + k], 4)
        return
    valor = (m.regs[numero] >> inicio) & ((1 << (8 * quantidade)) - 1)
    m.escrever_mem(endereco, valor, quantidade)
    if ddr:
        m.escritas_ddr.append((endereco, valor))


def _desvio_se(condicao):
    def executor(m: PRU, i: Instrucao):
        alvo, a, b = i.operandos
        if condicao(m._ler(a), m._ler(b)):
            return _alvo(m, alvo)

    return executor


def _ex_qba(m: PRU, i: Instrucao):
    return _alvo(m, i.operandos[0])


def _ex_jmp(m: PRU, i: Instrucao):
    destino = i.operandos[0]
    if destino in m.rotulos:
        return m.rotulos[destino]
    return m._ler(destino)


_EXECUTORES = {
    "LDI": _ex_ldi,
    "MOV": _ex_mov,
    "ADD": _aritmetica(lambda a, b: a + b),
    "SUB": _aritmetica(lambda a, b: a - b),
    "OR": _aritmetica(lambda a, b: a | b),
    "AND": _aritmetica(lambda a, b: a & b),
    "XOR": _aritmetica(lambda a, b: a ^ b),
    "LSL": _aritmetica(lambda a, b: a << (b & 31)),
    "LSR": _aritmetica(lambda a, b: a >> (b & 31)),
    "MIN": _aritmetica(min),
    "MAX": _aritmetica(max),
    "SET": _ex_set,
    "CLR": _ex_clr,
    "NOP": _ex_nop,
    "LBBO": _ex_lbbo,
    "SBBO": _ex_sbbo,
    "QBA": _ex_qba,
    "JMP": _ex_jmp,
    "QBBC": _desvio_se(lambda valor, bit: not (valor >> bit) & 1),
    "QBBS": _desvio_se(lambda valor, bit: (valor >> bit) & 1),
    "QBEQ": _desvio_se(lambda a, b: a == b),
    "QBNE": _desvio_se(lambda a, b: a != b),
    "QBGT": _desvio_se(lambda reg, op: op > reg),  # SPRUIJ2: if (OP > REG1) goto
    "QBGE": _desvio_se(lambda reg, op: op >= reg),
    "QBLT": _desvio_se(lambda reg, op: op < reg),
    "QBLE": _desvio_se(lambda reg, op: op <= reg),
}


# ---------------------------------------------------------------------------
# Atalho para os testes
# ---------------------------------------------------------------------------
# Offsets de struct shared_control (firmware/memoria_pru.h)
OFFSET_SAMPLE_PERIOD_TICKS = 0
OFFSET_BUFFER_0_ADDR = 16
OFFSET_BUFFER_1_ADDR = 20
OFFSET_CONFIG_READY = 24
OFFSET_AUTO_SEQ_MASK = 28
OFFSET_RANGE_SEL = 32
OFFSET_AMOSTRAS_ATRASADAS = 36
OFFSET_BUFFERS_SOBRESCRITOS = 40
OFFSET_QUADROS_PREAMBULO_RUIM = 44
OFFSET_ATRASO_CS_SETUP = 48  # + 4 = hold, + 8 = alto
OFFSET_FOLGA_MINIMA = 60  # grade de tempo (PRU -> ARM, 22/10/2026)
OFFSET_ATRASO_MAXIMO = 64
OFFSET_CICLOS_REBASE = 68
OFFSET_VERSAO_PROTOCOLO = 72
OFFSET_MODO_SPI = 76  # SPI rápido (22/10/2026, protocolo 3)
OFFSET_DIVERGENCIAS_FASE_A = 80
OFFSET_DIVERGENCIAS_FASE_C = 84
OFFSET_AMOSTRAS_POR_BUFFER = 88  # o tamanho do buffer, do ARM (05/12/2026, protocolo 6); 0 = o máximo
OFFSET_BUFFER_0_READY = 8
OFFSET_BUFFER_1_READY = 12


def memoria_configurada(mascara: int, range_sel: int | None = None, periodo_ticks: int = 2000) -> dict[int, int]:
    """Shared RAM como o ``ler_adc`` a deixa antes de sinalizar ``config_ready``. ``range_sel=None`` não escreve o
    campo (útil para o spi_core.asm antigo, que não o conhece)."""
    mem = {
        ENDERECO_SHARED_RAM + OFFSET_SAMPLE_PERIOD_TICKS: periodo_ticks,
        ENDERECO_SHARED_RAM + OFFSET_BUFFER_0_ADDR: 0x9F000000,
        ENDERECO_SHARED_RAM + OFFSET_BUFFER_1_ADDR: 0x9F200000,
        ENDERECO_SHARED_RAM + OFFSET_CONFIG_READY: 1,
        ENDERECO_SHARED_RAM + OFFSET_AUTO_SEQ_MASK: mascara,
    }
    if range_sel is not None:
        mem[ENDERECO_SHARED_RAM + OFFSET_RANGE_SEL] = range_sel
    return mem
