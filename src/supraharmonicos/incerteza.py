"""A incerteza de medida de cada número (CIE-02), pelo GUM (JCGM 100) e pelo Monte Carlo do Suplemento 1 (JCGM 101).

Depende de: ``espectro``, ``sonda``.

Cada grandeza tem um **orçamento** (:class:`Orcamento`): as componentes, cada uma com a incerteza padrão na unidade da
grandeza e de onde ela sai, somadas em quadratura; a expandida é a combinada vezes ``k = 2`` (~95 %). O que não se sabe
(a incerteza da sonda, quase sempre) não vira zero em silêncio: vai para ``faltando``, e quem mostra o número o diz.

A conta, grandeza a grandeza, as hipóteses e o exemplo feito à mão estão em ``docs/uncertainty.md``. Em resumo, para
``y = escala · (1 + g) · (v + o) + ruído``:

* um limite ``±a`` do datasheet é uma distribuição retangular: ``u = a/√3``;
* o ganho, a referência e a deriva deles são **relativos**: pesam em toda leitura na proporção dela;
* o offset pesa inteiro na média, na proporção ``média/RMS`` no RMS, e nada no que não tem o nível constante;
* o ruído do conversor (o da SNR, que já tem a quantização) entra duas vezes: a flutuação, que cai com √N, e o que ele
  soma ao RMS, ``√(S² + σ²) − S``, que não cai;
* a resposta em frequência da cadeia **não é incerteza**: corrige-se com o perfil (``sonda``). A incerteza do perfil, sim.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import cached_property, lru_cache
from typing import Any

import numpy as np

from .espectro import (
    graus_de_liberdade_do_welch,
    obter_janela,
    refinar_pico_de_um_tom,
    resolver_nome_janela,
    tamanho_segmento_welch,
    tapers,
)
from .sonda import PerfilSonda

K = 2.0
"""O fator de abrangência da expandida (~95 % numa normal)."""
RAIZ_DE_3 = math.sqrt(3.0)
VARIACAO_DE_TEMPERATURA_C = 10.0
"""Quanto a temperatura da placa pode estar longe dos 25 °C do datasheet, sem outra informação."""


@dataclass(frozen=True)
class EspecificacaoDoADC:
    """Os limites de erro de um conversor. ``ganho``, ``referencia`` e ``relogio``: frações da leitura; as derivas, por °C
    (a do offset, fração da faixa); ``offset_v`` e ``snr_db``, por faixa total; ``fonte``: de onde saem."""

    nome: str
    bits: int
    ganho: float
    referencia: float
    deriva_do_ganho: float
    deriva_do_offset: float
    offset_v: Mapping[float, float]
    inl_lsb: float
    snr_db: Mapping[float, float]
    thd_db: float
    relogio: float
    fonte: str


ADS8688 = EspecificacaoDoADC(
    nome="ADS8688",
    bits=16,
    ganho=0.05e-2,
    referencia=1e-3 / 4.096,
    deriva_do_ganho=(4 + 10 + 1.5) * 1e-6,
    deriva_do_offset=3e-6,
    offset_v={20.48: 0.75e-3, 10.24: 1.0e-3, 5.12: 1.5e-3},
    inl_lsb=2.0,
    snr_db={20.48: 90.0, 10.24: 89.0, 5.12: 87.5},
    thd_db=-102.0,
    relogio=50e-6,
    fonte="datasheet SBAS582C, Electrical Characteristics (os máximos, e a THD típica); o relógio, do ensaio T4",
)
"""O conversor da placa. Os máximos do datasheet (``docs/datasheets/ads8688.pdf``, p. 8 a 10): o ganho ±0,05 % da faixa, a
referência interna ±1 mV em 4,096 V, as derivas de 4 (ganho), 10 (referência) e 1,5 ppm/°C (o buffer dela), o offset de
±0,75, ±1 e ±1,5 mV por faixa e 3 ppm/°C, a INL de ±2 LSB e a SNR mínima de 90, 89 e 87,5 dB. A THD só tem o valor típico. O
relógio é o cristal da BeagleBone: −43 ppm somado ao do gerador no T4 (``docs/bench-results.md``), com ±50 ppm de limite."""


@dataclass(frozen=True)
class Componente:
    """Uma linha do orçamento. ``tipo``: "A" (da dispersão dos dados) ou "B" (de um datasheet, de uma calibração)."""

    nome: str
    u: float
    tipo: str
    como: str


@dataclass(frozen=True)
class Orcamento:
    """O orçamento de ``valor``: as componentes e o que falta saber."""

    valor: float
    componentes: tuple[Componente, ...]
    faltando: tuple[str, ...] = ()

    @property
    def u(self) -> float:
        """A incerteza padrão combinada, na unidade do valor."""
        return math.sqrt(sum(c.u**2 for c in self.componentes))

    @property
    def expandida(self) -> float:
        return K * self.u

    @property
    def relativa(self) -> float:
        """A expandida, em fração do valor (infinita para um valor nulo)."""
        return self.expandida / abs(self.valor) if self.valor else math.inf

    @property
    def em_db(self) -> tuple[float, float]:
        """Quanto o intervalo de ~95 % passa do nível, em dB, para baixo e para cima (o primeiro é negativo). O logaritmo não
        é linear, então os dois lados são diferentes: são os do intervalo em unidade física, levados para dB, o mesmo que o
        Monte Carlo do Suplemento 1 dá para uma função monotônica. Para baixo, −∞ quando o intervalo chega a zero."""
        r = self.relativa
        return (20 * math.log10(1 - r) if r < 1 else -math.inf, 20 * math.log10(1 + r) if r < math.inf else math.inf)


@dataclass(frozen=True)
class CadeiaDeMedida:
    """De onde vem o número: o conversor, a faixa, a escala (unidades físicas por volt no pino) e a taxa do canal.
    ``incerteza_do_sensor(freqs_hz)``: a padrão relativa do ganho da sonda ou do divisor; ``None``: ninguém a informou.
    Sem sensor (o valor é a tensão no pino), use :func:`sem_sensor`. ``somado``: uma constante exata somada depois da
    conversão (o offset de um traço), na qual os erros relativos não pesam. ``sem_dc``: um passa-altas ou a média tirada
    levaram o offset do conversor junto. ``correcao(freqs_hz)``: quanto a correção da sonda multiplica cada frequência: o ruído
    e a distorção do conversor, que entram depois da sonda, são multiplicados junto."""

    adc: EspecificacaoDoADC
    faixa_v: float
    escala: float
    taxa_hz: float
    incerteza_do_sensor: Callable[[np.ndarray], np.ndarray | None] | None = None
    variacao_c: float = VARIACAO_DE_TEMPERATURA_C
    descricao_do_sensor: str = ""
    somado: float = 0.0
    sem_dc: bool = False
    correcao: Callable[[np.ndarray], np.ndarray] | None = None

    # ------------------------------------------------------------------ as partes

    @property
    def lsb(self) -> float:
        """Um código, na unidade do canal."""
        return self.faixa_v / 2**self.adc.bits * abs(self.escala)

    @property
    def ruido(self) -> float:
        """O RMS do ruído do conversor, com a quantização, na unidade do canal: o que falta para a senoide de fundo de escala
        na SNR mínima da faixa."""
        fundo_de_escala = self.faixa_v / (2 * math.sqrt(2)) * abs(self.escala)
        do_adc = max(fundo_de_escala * 10 ** (-_da_faixa(self.adc.snr_db, self.faixa_v) / 20), self.lsb / math.sqrt(12))
        return do_adc * self._multiplica(0.0, self.taxa_hz / 2)

    def _multiplica(self, f_min_hz: float, f_max_hz: float) -> float:
        """O quanto a correção da sonda multiplica o RMS de um ruído branco entre as duas frequências."""
        if self.correcao is None:
            return 1.0
        return float(np.sqrt(np.mean(np.square(self.correcao(np.linspace(f_min_hz, f_max_hz, 257))))))

    @property
    def offset(self) -> float:
        """O limite do offset, com a deriva, na unidade do canal."""
        if self.sem_dc:
            return 0.0
        deriva = self.adc.deriva_do_offset * self.variacao_c * self.faixa_v
        return (_da_faixa(self.adc.offset_v, self.faixa_v) + deriva) * abs(self.escala)

    def _relativas(self, valor: float, freqs_hz: np.ndarray | None) -> tuple[list[Componente], tuple[str, ...]]:
        v, adc = abs(valor), self.adc
        partes = [
            Componente("ganho do ADC", v * adc.ganho / RAIZ_DE_3, "B", f"±{adc.ganho:.2%} da leitura, retangular"),
            Componente(
                "referência do ADC",
                v * adc.referencia / RAIZ_DE_3,
                "B",
                f"±{adc.referencia:.3%} da leitura, retangular",
            ),
            Componente(
                "temperatura",
                v * adc.deriva_do_ganho * self.variacao_c / RAIZ_DE_3,
                "B",
                f"±{self.variacao_c:g} °C de 25 °C, a {adc.deriva_do_ganho * 1e6:g} ppm/°C",
            ),
        ]
        freqs = np.array([0.0]) if freqs_hz is None else np.atleast_1d(np.asarray(freqs_hz, dtype=float))
        do_sensor = self.incerteza_do_sensor(freqs) if self.incerteza_do_sensor is not None else None
        if do_sensor is None:
            return partes, ("a incerteza da sonda ou do divisor",)
        relativa = float(np.max(do_sensor))
        if relativa > 0:
            partes.append(
                Componente("sonda", v * relativa, "B", self.descricao_do_sensor or f"{relativa:.2%} do ganho")
            )
        return partes, ()

    def _ruido_no_nivel(self, nivel: float, ruido: float) -> Componente:
        """O que o ruído (RMS) soma a um nível lido: ``S = √(M² − σ²)``, e o erro é ``M − S``."""
        soma = nivel - math.sqrt(max(nivel**2 - ruido**2, 0.0))
        return Componente("ruído somado ao nível", soma, "B", "o RMS do sinal com o ruído é √(S² + σ²)")

    # ------------------------------------------------------------------ as grandezas

    def da_media(self, media: float, n: int) -> Orcamento:
        partes, faltando = self._relativas(media - self.somado, None)
        partes += [
            Componente("offset do ADC", self.offset / RAIZ_DE_3, "B", "o limite da faixa e a deriva, retangular"),
            self._linearidade(),
            self._flutuacao(n),
        ]
        return Orcamento(media, tuple(partes), faltando)

    def do_rms(self, rms: float, media: float, n: int) -> Orcamento:
        """O RMS com o nível constante (``media`` no mesmo trecho). Do RMS sem ele, passe ``media=0``."""
        lido = (rms**2 - self.somado * media) / rms if rms > 0 else 0.0  # a derivada do RMS pelo ganho
        partes, faltando = self._relativas(lido, None)
        if rms > 0 and media:
            peso = min(abs(media) / rms, 1.0)
            partes.append(Componente("offset do ADC", peso * self.offset / RAIZ_DE_3, "B", "na proporção média/RMS"))
        partes += [self._linearidade(), self._flutuacao(n), self._ruido_no_nivel(rms, self.ruido)]
        return Orcamento(rms, tuple(partes), faltando)

    def do_pico(self, pico: float) -> Orcamento:
        """Uma amostra só: o ruído entra inteiro."""
        partes, faltando = self._relativas(abs(pico) + abs(self.somado), None)
        partes += [
            Componente("offset do ADC", self.offset / RAIZ_DE_3, "B", "o limite da faixa e a deriva, retangular"),
            self._linearidade(),
            self._flutuacao(1),
        ]
        return Orcamento(pico, tuple(partes), faltando)

    def do_pico_a_pico(self, valor: float) -> Orcamento:
        """A diferença de duas amostras: o offset se cancela."""
        partes, faltando = self._relativas(valor, None)
        for c in (self._linearidade(), self._flutuacao(1)):
            partes.append(Componente(c.nome, c.u * math.sqrt(2), c.tipo, c.como + ", em duas amostras"))
        return Orcamento(valor, tuple(partes), faltando)

    def da_fundamental(self, f_hz: float, rms: float, duracao_s: float) -> Orcamento:
        """A frequência pelos cruzamentos por zero do primeiro ao último ciclo."""
        partes = [
            Componente(
                "relógio",
                f_hz * self.adc.relogio / RAIZ_DE_3,
                "B",
                f"±{self.adc.relogio * 1e6:g} ppm, o cristal da placa",
            )
        ]
        if rms > 0 and duracao_s > 0:
            instante = self.ruido / (2 * math.pi * f_hz * rms * math.sqrt(2))  # o ruído sobre a inclinação no zero
            u = f_hz * math.sqrt(2) * instante / duracao_s
            partes.append(
                Componente("ruído nos cruzamentos", u, "B", "o do conversor, no primeiro e no último cruzamento")
            )
        return Orcamento(f_hz, tuple(partes))

    def do_tom(
        self,
        nivel: float,
        f_hz: float,
        *,
        resolucao_hz: float,
        janela: str = "hann",
        kaiser_beta: float = 0.0,
        refinado: bool = False,
        sincronizado: bool = False,
        vizinho: float | None = None,
        piso: float = 0.0,
        n_medias: float = 1.0,
        maior: tuple[float, float] | None = None,
    ) -> Orcamento:
        """O nível (RMS) de um tom lido num bin de um espectro de resolução ``resolucao_hz`` (a distância entre os bins).

        ``refinado``: pela forma da janela nos três bins do pico (``espectro.refinar_pico_de_um_tom``); ``sincronizado``: num número inteiro de ciclos, o tom cai no
        centro do bin. ``vizinho``: o maior dos dois níveis ao lado sobre o do bin, que diz onde o tom está entre os dois, e
        quanto o bin perde (:func:`perda_no_bin`); sem ele, o tom pode estar em qualquer lugar. ``piso``: o RMS do ruído por bin em volta do tom, lido no próprio espectro; ``n_medias``: os
        segmentos independentes da média do Welch. ``maior``: a frequência e o RMS da maior componente (a rede), que vaza
        e distorce."""
        partes, faltando = self._relativas(nivel, np.array([f_hz]))
        if not sincronizado:
            if vizinho is not None and not refinado:
                erro, como = perda_no_bin(janela, kaiser_beta, vizinho), "o que o bin perde, pelo nível do vizinho"
            else:
                erro = erro_de_escalonamento(janela, kaiser_beta, refinado)
                como = "entre os bins" + (", com a forma da janela nos três do pico" if refinado else "")
            partes.append(Componente("escalonamento da janela", nivel * erro, "B", como))
        if maior is not None and abs(maior[0] - f_hz) > 2 * resolucao_hz:
            f_maior, nivel_maior = maior
            if not sincronizado:
                vaza = vazamento(janela, kaiser_beta, abs(f_hz - f_maior) / resolucao_hz)
                partes.append(
                    Componente("vazamento da rede", nivel_maior * vaza / RAIZ_DE_3, "B", "os lóbulos da janela")
                )
            relativa = self._multiplica(f_hz, f_hz) / self._multiplica(f_maior, f_maior)
            partes.append(
                Componente(
                    "distorção do ADC",
                    nivel_maior * 10 ** (self.adc.thd_db / 20) * relativa / RAIZ_DE_3,
                    "B",
                    f"até {self.adc.thd_db:g} dB da maior componente",
                )
            )
        if piso > 0:
            flutua = piso / math.sqrt(2 * max(n_medias, 1.0))
            partes.append(Componente("ruído no bin", flutua, "A", "o piso em volta do tom, e as médias do Welch"))
            partes.append(self._ruido_no_nivel(nivel, piso))
        return Orcamento(nivel, tuple(partes), faltando)

    def do_tom_ajustado(
        self, f_hz: float, rms: float, duracao_s: float, piso: float, maior: tuple[float, float] | None = None
    ) -> tuple[Orcamento, Orcamento]:
        """``(a frequência, o RMS)`` de um tom medido sozinho no seu lugar (``tons``: a DFT interpolada e o ajuste com a Hann), sem
        o erro de um bin. ``piso``: o RMS do ruído por bin da Hann. Não vale para a frequência de dois tons a menos de ~4/T
        um do outro: a deles depende do quanto estão perto."""
        partes = [
            Componente(
                "relógio",
                f_hz * self.adc.relogio / RAIZ_DE_3,
                "B",
                f"±{self.adc.relogio * 1e6:g} ppm, o cristal da placa",
            )
        ]
        if rms > 0 and duracao_s > 0:
            # 2,3 vezes o desvio do limite de Cramér e Rao com a ENBW da Hann (entre 1,9 no centro do bin e 2,6 entre dois).
            u = 2.3 * piso / (math.pi * rms * duracao_s)
            partes.append(Componente("ruído no bin", u, "A", "o piso em volta do tom"))
        nivel = self.do_tom(rms, f_hz, resolucao_hz=1 / duracao_s, sincronizado=True, piso=piso, maior=maior)
        return Orcamento(f_hz, tuple(partes)), nivel

    def da_banda(
        self,
        nivel: float,
        f_min_hz: float,
        f_max_hz: float,
        *,
        bins_independentes: float,
        n_medias: float = 1.0,
        maior: tuple[float, float] | None = None,
        janela: str = "hann",
        kaiser_beta: float = 0.0,
        resolucao_hz: float = 0.0,
    ) -> Orcamento:
        """O nível (RMS) de uma banda somada de um espectro. ``bins_independentes``: a largura sobre a resolução vezes a ENBW
        da janela. A parte estatística é a de um sinal aleatório: um tom puro na banda flutua menos."""
        partes, faltando = self._relativas(nivel, np.linspace(f_min_hz, f_max_hz, 9))
        graus = max(bins_independentes * n_medias, 1.0)
        partes.append(
            Componente(
                "estatística", nivel / (2 * math.sqrt(graus)), "A", f"{graus:.0f} estimativas independentes da potência"
            )
        )
        sem_correcao = self.ruido / self._multiplica(0.0, self.taxa_hz / 2)
        largura = max(f_max_hz - f_min_hz, 0.0) / (self.taxa_hz / 2)
        do_conversor = sem_correcao * self._multiplica(f_min_hz, f_max_hz) * math.sqrt(largura)
        partes.append(self._ruido_no_nivel(nivel, do_conversor))
        if maior is not None and resolucao_hz > 0 and not f_min_hz <= maior[0] <= f_max_hz:
            longe = min(abs(f_min_hz - maior[0]), abs(f_max_hz - maior[0])) / resolucao_hz
            vaza = vazamento(janela, kaiser_beta, longe) * math.sqrt(max(bins_independentes, 1.0))
            soma = math.sqrt(nivel**2 + (maior[1] * vaza) ** 2) - nivel
            partes.append(Componente("vazamento da rede", soma, "B", "os lóbulos da janela, somados na banda"))
        return Orcamento(nivel, tuple(partes), faltando)

    def _linearidade(self) -> Componente:
        u = self.adc.inl_lsb * self.lsb / RAIZ_DE_3
        return Componente("linearidade do ADC", u, "B", f"INL de ±{self.adc.inl_lsb:g} LSB, retangular")

    def _flutuacao(self, n: int) -> Componente:
        u = self.ruido / math.sqrt(max(n, 1))
        return Componente("ruído e quantização", u, "B", "a SNR mínima da faixa, pela raiz das amostras")


def do_canal(
    canal: Any, *, perfil: PerfilSonda | None = None, ganho: float = 1.0, somado: float = 0.0, sem_dc: bool = False
) -> CadeiaDeMedida | None:
    """A cadeia de medida de um canal de uma captura (``api.CanalDaCaptura``), com o ganho e o offset de quem o mostra e o
    ``perfil`` que corrige o sinal (None: sem a correção). ``None`` sem a faixa do conversor registrada. A incerteza da sonda
    é a do perfil aplicado; num canal na tensão do pino (nenhum ganho declarado), não há sonda; no resto, ninguém a disse."""
    if not canal.faixa_confiavel or not canal.ganho:
        return None
    if perfil is not None:
        sensor = perfil.incerteza_em if perfil.incerteza_estimada is not None else None
    else:
        sensor = sem_sensor if not canal.ganho_declarado and ganho == 1.0 and canal.perfil is None else None
    return CadeiaDeMedida(
        ADS8688,
        faixa_v=canal.escala / canal.ganho * 2**ADS8688.bits,
        escala=canal.ganho * ganho,
        taxa_hz=canal.taxa_hz,
        incerteza_do_sensor=sensor,
        somado=somado,
        sem_dc=sem_dc,
        correcao=None if perfil is None else lambda f: 1.0 / perfil.ganho_em(f),
    )


def sem_sensor(freqs_hz: np.ndarray) -> np.ndarray:
    """O valor é a tensão no pino do conversor: nenhum sensor na conta."""
    return np.zeros(len(freqs_hz))


def _da_faixa(tabela: Mapping[float, float], faixa_v: float) -> float:
    """O valor da faixa, ou o da mais próxima (uma faixa declarada à mão)."""
    return tabela[min(tabela, key=lambda f: abs(math.log(f / faixa_v)))]


# ------------------------------------------------------------------ a janela


_AMOSTRAS_DA_JANELA = 4096


@lru_cache(maxsize=64)
def _resposta_da_janela(janela: str, kaiser_beta: float, desvios: tuple[float, ...]) -> np.ndarray:
    """O módulo da resposta da janela a ``desvios`` bins do tom, relativo ao centro."""
    n = np.arange(_AMOSTRAS_DA_JANELA)
    fase = np.exp(-2j * np.pi * np.outer(np.asarray(desvios), n) / _AMOSTRAS_DA_JANELA)
    if janela.startswith("dpss:"):
        # O multitaper (``api.Espectro.janela``): no patamar, a potência média das janelas; longe dele, os pesos adaptativos
        # só deixam as que vazam menos, e vale a primeira.
        nw = float(janela[5:])
        w = tapers(_AMOSTRAS_DA_JANELA, nw)[0]
        somas, respostas = np.sum(w, axis=1), np.abs(fase @ w.T)
        patamar = np.sqrt(np.mean(respostas**2, axis=1) / np.mean(somas**2))
        return np.where(np.abs(np.asarray(desvios)) <= nw, patamar, respostas[:, 0] / abs(somas[0]))
    w = obter_janela(resolver_nome_janela(janela), _AMOSTRAS_DA_JANELA, kaiser_beta)
    return np.abs(fase @ w) / float(np.sum(w))


@lru_cache(maxsize=32)
def erro_de_escalonamento(janela: str, kaiser_beta: float = 0.0, refinado: bool = False) -> float:
    """O erro quadrático médio relativo do nível de um tom em qualquer lugar entre dois bins (o desvio uniforme em ±½ bin):
    o do bin mais alto, ou o que sobra depois de o pico ser refinado pela forma da janela (``refinado``)."""
    desvios = np.linspace(-0.5, 0.5, 41)
    lidos = []
    for d in desvios:
        esquerda, centro, direita = _resposta_da_janela(janela, kaiser_beta, (-1.0 - d, -d, 1.0 - d))
        if refinado:
            tres = 20 * np.log10(np.maximum([esquerda, centro, direita], 1e-300))
            centro = 10 ** (refinar_pico_de_um_tom(tres, 1, resolver_nome_janela(janela), kaiser_beta)[1] / 20)
        lidos.append(centro)
    return float(np.sqrt(np.mean((np.array(lidos) - 1.0) ** 2)))


@lru_cache(maxsize=32)
def _perda_pelo_vizinho(janela: str, kaiser_beta: float) -> tuple[np.ndarray, np.ndarray]:
    """``(vizinho sobre o bin, perda do bin)`` de um tom de 0 a ½ bin do centro, com o primeiro crescente."""
    desvios = np.linspace(0.0, 0.5, 51)
    centro = _resposta_da_janela(janela, kaiser_beta, tuple(desvios))
    ao_lado = _resposta_da_janela(janela, kaiser_beta, tuple(1.0 - desvios))
    return np.maximum.accumulate(ao_lado / centro), np.abs(1.0 - centro)


def perda_no_bin(janela: str, kaiser_beta: float, vizinho: float) -> float:
    """O quanto o bin mais alto de um tom lê a menos que ele, em fração, pelo nível do maior vizinho sobre o dele: os dois
    iguais, o tom está no meio do caminho (a perda máxima); o vizinho no nível que a janela dá a um tom centrado, nenhuma."""
    razoes, perdas = _perda_pelo_vizinho(janela, kaiser_beta)
    return float(np.interp(vizinho, razoes, perdas))


@lru_cache(maxsize=1024)
def vazamento(janela: str, kaiser_beta: float, bins: float) -> float:
    """O maior nível, relativo ao tom, que a janela deixa a ``bins`` de distância dele (o pior em ±1 bin). Longe demais para a
    janela de prova, vale o do limite dela: os lóbulos só caem."""
    longe = min(max(bins, 1.0), _AMOSTRAS_DA_JANELA / 4)
    return float(np.max(_resposta_da_janela(janela, kaiser_beta, tuple(longe + d for d in np.linspace(-1.0, 1.0, 9)))))


# ------------------------------------------------------------------ um espectro


BINS_DO_PISO = (6, 60)
"""O piso em volta de um tom: a mediana dos bins a estas distâncias dele, dos dois lados."""


class NiveisDoEspectro:
    """Os orçamentos dos níveis de um espectro (``api.Espectro``) no modo tom: a maior componente é procurada uma vez, e cada
    pedido só lê os bins em volta dele."""

    def __init__(self, medida: CadeiaDeMedida, espectro: Any):
        self.medida, self.espectro = medida, espectro
        # O zoom põe vários pontos em cada bin do trecho: os vizinhos e o piso se leem de bin em bin, e não de ponto em ponto.
        do_trecho = espectro.taxa_hz / espectro.n_amostras if espectro.parametros.metodo == "zoom" else 0.0
        self.resolucao_hz = max(espectro.resolucao_hz, do_trecho)
        self.passo = max(1, round(self.resolucao_hz / espectro.resolucao_hz))
        k = 1 + int(np.argmax(espectro.db[1:])) if len(espectro.db) > 1 else 0
        self.maior = (float(espectro.freqs_hz[k]), self.rms_em(k))

    def medias_em(self, k: int) -> float:
        """As médias independentes do bin ``k`` (ν/2): no multitaper, elas mudam com os pesos de cada um."""
        graus = self.espectro.graus_por_bin
        return self.medias if graus is None else float(graus[k]) / 2

    @cached_property
    def medias(self) -> float:
        """As médias independentes do Welch (ν/2); 1 na FFT."""
        e = self.espectro
        if e.n_segmentos <= 1:
            return 1.0
        n = tamanho_segmento_welch(e.taxa_hz, e.parametros.resolucao_hz)
        passo = max(1, int(round(n * (1.0 - e.parametros.sobreposicao))))
        janela = obter_janela(e.janela, n, e.parametros.kaiser_beta)
        return graus_de_liberdade_do_welch(janela, passo, e.n_segmentos) / 2

    def bin_de(self, f_hz: float) -> int:
        e = self.espectro
        return int(min(max(round((f_hz - float(e.freqs_hz[0])) / e.resolucao_hz), 0), len(e.db) - 1))

    def rms_em(self, k: int) -> float:
        return 10 ** (float(self.espectro.db[k]) / 20) / math.sqrt(2)

    def piso_em(self, k: int) -> float:
        """O RMS do ruído por bin em volta do bin ``k`` (a mediana da potência, levada à média dela)."""
        perto, longe = (b * self.passo for b in BINS_DO_PISO)
        db = self.espectro.db
        vizinhos = np.concatenate((db[max(1, k - longe) : max(1, k - perto)], db[k + perto : k + longe]))
        if not len(vizinhos):
            return 0.0
        media_da_potencia = (1 - 1 / (9 * self.medias_em(k))) ** -3  # a mediana do χ², por Wilson e Hilferty
        return 10 ** (float(np.median(vizinhos)) / 20) / math.sqrt(2) * math.sqrt(media_da_potencia)

    def no_bin(self, f_hz: float) -> Orcamento:
        """O orçamento do nível (RMS) lido no bin mais perto de ``f_hz``."""
        e, k = self.espectro, self.bin_de(f_hz)
        p = self.passo
        ao_lado = max((float(e.db[j]) for j in (max(k - p, 1), min(k + p, len(e.db) - 1)) if j != k), default=-math.inf)
        return self.medida.do_tom(
            self.rms_em(k),
            float(e.freqs_hz[k]),
            resolucao_hz=self.resolucao_hz,
            janela=e.janela,
            kaiser_beta=e.parametros.kaiser_beta if e.janela == "kaiser" else 0.0,
            # No patamar do multitaper, os vizinhos têm o nível do tom e não dizem onde ele está.
            vizinho=None if e.janela.startswith("dpss:") else 10 ** ((ao_lado - float(e.db[k])) / 20),
            piso=self.piso_em(k),
            n_medias=self.medias_em(k),
            maior=self.maior,
        )


# ------------------------------------------------------------------ o Monte Carlo do Suplemento 1


@dataclass(frozen=True)
class ResultadoDoMonteCarlo:
    media: float
    u: float
    intervalo: tuple[float, float]  # o de 95 %, com a mesma probabilidade de cada lado
    amostras: np.ndarray = field(repr=False, compare=False)


Sorteio = Callable[["np.random.Generator", int], np.ndarray]  # entre aspas: o numpy.random só entra quando há sorteio


def retangular(semilargura: float, centro: float = 0.0) -> Sorteio:
    return lambda rng, n: rng.uniform(centro - semilargura, centro + semilargura, n)


def normal(u: float, centro: float = 0.0) -> Sorteio:
    return lambda rng, n: rng.normal(centro, u, n)


def monte_carlo(
    modelo: Callable[..., np.ndarray], entradas: Mapping[str, Sorteio], n: int = 200_000, semente: int | None = None
) -> ResultadoDoMonteCarlo:
    """A propagação das distribuições (JCGM 101): ``n`` sorteios de cada entrada passam pelo ``modelo``, que recebe os vetores
    pelo nome e devolve o das saídas. Para o que a propagação linear não alcança: um nível em dB perto do piso, uma razão."""
    rng = np.random.default_rng(semente)
    saidas = np.asarray(modelo(**{nome: sorteio(rng, n) for nome, sorteio in entradas.items()}), dtype=np.float64)
    baixo, alto = np.percentile(saidas, (2.5, 97.5))
    return ResultadoDoMonteCarlo(
        float(np.mean(saidas)), float(np.std(saidas, ddof=1)), (float(baixo), float(alto)), saidas
    )
