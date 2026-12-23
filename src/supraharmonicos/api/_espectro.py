"""O espectro (a FFT, o Welch, o multitaper e o zoom) e os picos dele."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from typing import Any

import numpy as np

from ..constantes import (
    CORTE_SUPRAHARMONICOS_PADRAO,
    DISTANCIA_MINIMA_PICOS_PADRAO,
    FREQ_MAX_FUNDAMENTAL,
    FREQ_MIN_FUNDAMENTAL,
    JANELA_PADRAO_FFT,
    JANELA_PADRAO_WELCH,
    RESOLUCAO_WELCH_PADRAO,
    SOBREPOSICAO_WELCH_PADRAO,
)
from ..erros import ErroSHAN
from ..espectro import (
    NW_PADRAO,
    agrupar_em_bandas,
    calcular_espectro,
    calcular_espectro_welch,
    calcular_multitaper,
    calcular_zoom,
    enbw_bins,
    encontrar_picos_espectro,
    resolver_nome_janela,
    rotulo_dos_tapers,
    rotulo_janela_completo,
    tamanho_segmento_welch,
)
from ..fundamental import AMOSTRAS_DA_FFT_UNICA, recortar_ciclos_inteiros
from ..sinal_em_blocos import SinalEmBlocos
from ..trechos_ruins import Trechos
from ._avisos import Aviso, capturar_avisos
from ._comum import Cancelar, Progresso, _sinal_float, _validar_fundamental, _validar_taxa

KAISER_BETA_PADRAO = 8.6  # o padrão do --kaiser-beta
METODOS_DO_ESPECTRO = ("fft", "welch", "multitaper", "zoom")
MODOS_DO_ESPECTRO = ("tom", "ruido")
ESCALAS_DO_ESPECTRO = ("db", "linear", "rms", "dbc")


@dataclass(frozen=True)
class ParametrosEspectro:
    """Como calcular um espectro (os padrões são os do ``adc_tool``).

    * ``metodo``: ``"welch"`` (a média de segmentos: o ruído e os supraharmônicos, ``--welch``), ``"fft"`` (um
      segmento só, ``--fft``), ``"multitaper"`` (a média de várias janelas do mesmo segmento: o ruído num trecho curto)
      ou ``"zoom"`` (uma faixa do segmento só, numa grade fina);
    * ``janela``: o nome (``retangular``, ``hann``, ``blackmanharris``, ``flattop``, ``kaiser``); None é a padrão do
      método: a retangular na FFT sincronizada (os harmônicos caem exatamente nos bins), a Hann no Welch e na FFT sem
      sincronizar;
    * ``modo``: ``"tom"`` (a amplitude de pico corrigida pelo ganho coerente da janela, em dB re 1 unidade) ou
      ``"ruido"`` (a densidade espectral de potência, em dB re unidade²/Hz), o ``--modo-espectro``;
    * ``resolucao_hz`` e ``sobreposicao``: o segmento do Welch (``--resolucao-welch``, ``--sobreposicao-welch``); o
      multitaper usa a mesma resolução, com segmentos sem sobreposição;
    * ``nw``: a meia largura, em bins, do patamar do multitaper (``2·NW − 1`` janelas); ele não usa ``janela``;
    * ``faixa_hz``: o começo e o fim da faixa do zoom;
    * ``sincronizar``: a FFT recorta o trecho num número inteiro de ciclos da fundamental, alinhado ao primeiro
      cruzamento por zero (o ``--fft`` da CLI faz sempre assim); ``n_ciclos`` limita aos N primeiros (None: todos);
      a fundamental é buscada entre ``freq_min_fundamental`` e ``freq_max_fundamental``;
    * ``largura_bandas_hz``: também o espectro agrupado em bandas dessa largura (``--agrupar-bandas``)."""

    metodo: str = "welch"
    janela: str | None = None
    kaiser_beta: float = KAISER_BETA_PADRAO
    modo: str = "tom"
    resolucao_hz: float = RESOLUCAO_WELCH_PADRAO
    sobreposicao: float = SOBREPOSICAO_WELCH_PADRAO
    sincronizar: bool = True
    n_ciclos: int | None = None
    freq_min_fundamental: float = FREQ_MIN_FUNDAMENTAL
    freq_max_fundamental: float = FREQ_MAX_FUNDAMENTAL
    largura_bandas_hz: float | None = None
    nw: float = NW_PADRAO
    faixa_hz: tuple[float, float] | None = None

    @property
    def sincronizada(self) -> bool:
        return self.metodo == "fft" and self.sincronizar

    @property
    def um_segmento(self) -> bool:
        """O trecho inteiro vai para a memória, sem média (a FFT e o zoom)."""
        return self.metodo in ("fft", "zoom")

    @property
    def janela_canonica(self) -> str:
        """O nome canônico da janela (o padrão do método, se ``janela`` é None). Levanta ``ErroSHAN`` para um nome
        desconhecido."""
        padrao = JANELA_PADRAO_FFT if self.sincronizada else JANELA_PADRAO_WELCH
        return resolver_nome_janela(self.janela or padrao)

    def _validar_o_welch(self, taxa_hz: float) -> None:
        if not (math.isfinite(self.resolucao_hz) and self.resolucao_hz > 0):
            raise ErroSHAN(f"a resolução do Welch precisa ser positiva (recebido {self.resolucao_hz:g} Hz).")
        if not 0.0 <= self.sobreposicao < 1.0:
            raise ErroSHAN(f"a sobreposição do Welch precisa estar em [0, 1) (recebido {self.sobreposicao:g}).")
        if taxa_hz / self.resolucao_hz < 16:
            raise ErroSHAN(
                f"a resolução de {self.resolucao_hz:g} Hz dá um segmento de Welch menor que 16 "
                f"amostras a {taxa_hz:g} Hz: use uma resolução menor."
            )

    def _validar_o_zoom(self, taxa_hz: float) -> None:
        if self.faixa_hz is None:
            raise ErroSHAN("o zoom precisa da faixa de frequência (faixa_hz).")
        de, ate = self.faixa_hz
        if not 0 <= de < ate <= taxa_hz / 2:
            raise ErroSHAN(
                f"a faixa do zoom precisa estar entre 0 e a Nyquist ({taxa_hz / 2:g} Hz), com o começo antes do fim "
                f"(recebido {de:g} a {ate:g} Hz)."
            )
        if self.largura_bandas_hz is not None:
            raise ErroSHAN("o zoom não soma em bandas: use o Welch.")

    def validar(self, taxa_hz: float) -> None:
        """Confere os parâmetros para um sinal amostrado a ``taxa_hz``; levanta ``ErroSHAN`` com o motivo."""
        _validar_taxa(taxa_hz)
        if self.metodo not in METODOS_DO_ESPECTRO:
            aceitos = ", ".join(repr(m) for m in METODOS_DO_ESPECTRO)
            raise ErroSHAN(f"método de espectro desconhecido: {self.metodo!r} (use {aceitos}).")
        if self.modo not in MODOS_DO_ESPECTRO:
            raise ErroSHAN(f"modo de espectro desconhecido: {self.modo!r} (use 'tom' ou 'ruido').")
        janela = self.janela_canonica
        if janela == "kaiser" and not (math.isfinite(self.kaiser_beta) and self.kaiser_beta >= 0):
            raise ErroSHAN(f"o beta da janela Kaiser precisa ser >= 0 (recebido {self.kaiser_beta:g}).")
        if self.metodo in ("welch", "multitaper"):
            self._validar_o_welch(taxa_hz)
        if self.metodo == "multitaper" and not 1 <= self.nw <= 32:
            raise ErroSHAN(f"o NW do multitaper vai de 1 a 32 (recebido {self.nw:g}).")
        if self.metodo == "zoom":
            self._validar_o_zoom(taxa_hz)
        if self.sincronizada:
            _validar_fundamental(self.freq_min_fundamental, self.freq_max_fundamental)
            if self.n_ciclos is not None and self.n_ciclos < 1:
                raise ErroSHAN(f"o número de ciclos da FFT precisa ser >= 1 (recebido {self.n_ciclos}).")
        if self.largura_bandas_hz is not None and not (
            math.isfinite(self.largura_bandas_hz) and self.largura_bandas_hz > 0
        ):
            raise ErroSHAN(f"a largura das bandas precisa ser positiva (recebido {self.largura_bandas_hz:g} Hz).")


@dataclass(frozen=True, eq=False)
class Espectro:
    """Um espectro de um lado: ``db[i]`` é o nível em ``freqs_hz[i]``, na convenção de ``parametros.modo`` (a mesma
    das colunas ``amplitude_db*`` e ``psd_db*`` do ``adc_tool --exportar``)."""

    freqs_hz: np.ndarray
    db: np.ndarray
    parametros: ParametrosEspectro
    taxa_hz: float
    janela: str  # o nome canônico da janela usada
    rotulo_janela: str  # o nome para mostrar ("Hann", "Kaiser (beta=8.6)")
    n_amostras: int  # as amostras usadas (na FFT sincronizada, as dos ciclos inteiros)
    inicio_local: int  # onde elas começam no sinal recebido (a FFT sincronizada pula até um cruzamento)
    n_segmentos: int  # os segmentos médios (1 na FFT)
    enbw_bins: float  # a largura de banda equivalente de ruído da janela, em bins
    f0_hz: float | None = None  # a fundamental que sincronizou a FFT
    n_ciclos: int | None = None  # os ciclos inteiros da FFT sincronizada
    centros_bandas_hz: np.ndarray | None = None  # com ``largura_bandas_hz``: os centros das bandas
    db_bandas: np.ndarray | None = None  # e o nível RMS de cada uma, em dB re 1 unidade
    avisos: tuple[Aviso, ...] = ()
    graus_por_bin: np.ndarray | None = None  # no multitaper, os graus de liberdade de cada bin (os pesos mudam com ele)

    @property
    def resolucao_hz(self) -> float:
        """O espaçamento entre os bins."""
        return float(self.freqs_hz[1] - self.freqs_hz[0]) if len(self.freqs_hz) > 1 else self.taxa_hz

    def rotulo(self, unidade: str, *, bandas: bool = False) -> str:
        """O rótulo do eixo, como o do gráfico da CLI: ``Magnitude (dBV)``, ``PSD (dB re A²/Hz)``, ``Nível RMS por
        banda de 200 Hz (dBV)``."""
        if bandas:
            return f"Nível RMS por banda de {self.parametros.largura_bandas_hz:g} Hz (dB{unidade})"
        return f"Magnitude (dB{unidade})" if self.parametros.modo == "tom" else f"PSD (dB re {unidade}²/Hz)"

    def piso(self, freq_min: float = CORTE_SUPRAHARMONICOS_PADRAO, freq_max: float | None = None) -> float:
        """O piso de ruído entre ``freq_min`` e ``freq_max`` (a Nyquist, por padrão): a mediana dos níveis dos bins,
        em ``db``. A mediana não sente os picos (os tons ocupam poucos bins), e é a mesma em dB e na escala linear.
        NaN sem bins na faixa."""
        freq_max = self.taxa_hz / 2.0 if freq_max is None else freq_max
        dentro = (self.freqs_hz >= freq_min) & (self.freqs_hz <= freq_max)
        return float(np.median(self.db[dentro])) if np.any(dentro) else math.nan

    def nivel_em(self, frequencia_hz: float) -> float:
        """O nível (em ``db``) do bin mais perto de ``frequencia_hz``."""
        return float(self.db[int(np.argmin(np.abs(self.freqs_hz - frequencia_hz)))])

    def niveis(self, escala: str = "db", *, referencia_hz: float | None = None) -> np.ndarray:
        """Os níveis numa escala:

        * ``"db"``: os de ``db`` (os da CLI);
        * ``"linear"``: no modo tom, a amplitude de pico (na unidade do sinal); no modo ruído, a PSD (unidade²/Hz);
        * ``"rms"``: no modo tom, o valor RMS do tom de cada bin (o pico ÷ √2; o DC é o próprio nível);
        * ``"dbc"``: em dB relativos ao bin de ``referencia_hz`` (por padrão a fundamental que sincronizou a FFT, ou,
          sem ela, o bin mais alto fora do DC)."""
        if escala not in ESCALAS_DO_ESPECTRO:
            raise ErroSHAN(f"escala desconhecida: {escala!r} (use {', '.join(ESCALAS_DO_ESPECTRO)}).")
        if escala == "db":
            return self.db.copy()
        tom = self.parametros.modo == "tom"
        if escala == "linear":
            return 10.0 ** (self.db / (20.0 if tom else 10.0))
        if escala == "rms":
            if not tom:
                raise ErroSHAN(
                    "o valor RMS por bin só existe no modo tom (no modo ruído, cada bin é uma densidade).",
                    o_que_fazer="Use o modo tom, ou a densidade.",
                    ajuda="espectro",
                )
            rms = 10.0 ** (self.db / 20.0) / math.sqrt(2.0)
            if self.freqs_hz[0] <= 0:
                rms[0] *= math.sqrt(2.0)
            return rms
        if referencia_hz is None:
            referencia_hz = self.f0_hz
        if referencia_hz is None:
            referencia = float(np.max(self.db[1:])) if len(self.db) > 1 else float(self.db[0])
        else:
            referencia = self.nivel_em(referencia_hz)
        return self.db - referencia


def _na_memoria(sinal: SinalEmBlocos) -> np.ndarray:
    if len(sinal) > AMOSTRAS_DA_FFT_UNICA:
        raise ErroSHAN(
            f"a FFT de {len(sinal)} amostras não cabe na memória (até {AMOSTRAS_DA_FFT_UNICA}): use o Welch ou um trecho menor"
        )
    return np.asarray(sinal)


def espectro(
    sinal,
    taxa_hz: float,
    parametros: ParametrosEspectro = ParametrosEspectro(),
    *,
    progresso: Progresso | None = None,
    cancelado: Cancelar | None = None,
    ignorar: Trechos = (),
) -> Espectro:
    """O espectro de ``sinal`` (na unidade física, amostrado a ``taxa_hz``), pelas contas do ``adc_tool --fft`` e
    ``--welch`` (``espectro.calcular_espectro``, ``calcular_espectro_welch``).

    O Welch e o multitaper leem o sinal um lote de segmentos por vez: ``sinal`` pode ser um memmap de uma captura inteira ou um
    ``SinalEmBlocos`` (:func:`sinal_do_canal_em_blocos`), com ``progresso`` e ``cancelado``. A FFT é um segmento só, e
    o trecho inteiro vai para a memória: de um ``SinalEmBlocos`` longo, a sincronizada usa os primeiros ciclos que
    cabem (``fundamental.AMOSTRAS_DA_FFT_UNICA``), com um aviso. Levanta ``ErroSHAN``
    para parâmetros inválidos, um trecho curto demais ou, na FFT sincronizada, um trecho sem a fundamental.

    ``ignorar``: os trechos ruins, em amostras (``trechos_ruins``): os segmentos do Welch que tocam num deles ficam fora da
    média. A FFT é um segmento só, e quem a chama escolhe uma parte sem eles."""
    p = parametros
    p.validar(taxa_hz)
    if ignorar and p.um_segmento:
        raise ErroSHAN("a FFT é um segmento só, e não tem como pular um trecho: escolha uma parte sem os ruins.")
    andar: dict[str, Any] = {"progresso": progresso, "cancelado": cancelado, "ignorar": ignorar}
    with capturar_avisos() as avisos:
        if p.um_segmento:
            e = _espectro_de_um_segmento(sinal, taxa_hz, p)
        elif p.metodo == "multitaper":
            e = _espectro_do_multitaper(sinal, taxa_hz, p, andar)
        else:
            e = _espectro_do_welch(sinal, taxa_hz, p, andar)
        if p.largura_bandas_hz is not None and e.centros_bandas_hz is None:
            centros, db = agrupar_em_bandas(e.freqs_hz, e.db, p.largura_bandas_hz, p.modo, enbw=e.enbw_bins)
            e = replace(e, centros_bandas_hz=centros, db_bandas=db)
    return replace(e, avisos=tuple(avisos))


def _espectro_do_welch(sinal, taxa_hz: float, p: ParametrosEspectro, andar: dict[str, Any]) -> Espectro:
    janela = p.janela_canonica
    freqs, db, n_segmentos = calcular_espectro_welch(
        sinal, taxa_hz, janela, p.kaiser_beta, p.resolucao_hz, p.sobreposicao, p.modo, **andar
    )
    enbw = enbw_bins(janela, tamanho_segmento_welch(taxa_hz, p.resolucao_hz), p.kaiser_beta)
    rotulo = rotulo_janela_completo(janela, p.kaiser_beta)
    return Espectro(freqs, db, p, float(taxa_hz), janela, rotulo, len(sinal), 0, n_segmentos, enbw)


def _espectro_do_multitaper(sinal, taxa_hz: float, p: ParametrosEspectro, andar: dict[str, Any]) -> Espectro:
    m = calcular_multitaper(sinal, taxa_hz, p.nw, p.resolucao_hz, **andar)
    centros = bandas = None
    if p.largura_bandas_hz is not None:  # pela densidade: a largura equivalente muda com os pesos de cada bin
        centros, bandas = agrupar_em_bandas(m.freqs, m.em_db("ruido"), p.largura_bandas_hz, "ruido")
    enbw = float(np.median(m.tom[1:-1])) / 2 / float(m.freqs[1])
    return Espectro(
        m.freqs,
        m.em_db(p.modo),
        p,
        float(taxa_hz),
        f"dpss:{p.nw:g}",
        rotulo_dos_tapers(p.nw),
        len(sinal),
        0,
        m.segmentos,
        enbw,
        centros_bandas_hz=centros,
        db_bandas=bandas,
        graus_por_bin=m.graus,
    )


def _espectro_de_um_segmento(sinal, taxa_hz: float, p: ParametrosEspectro) -> Espectro:
    """A FFT (sincronizada ou do trecho inteiro) e o zoom."""
    janela = p.janela_canonica
    f0 = n_ciclos = None
    inicio = 0
    trecho = _sinal_float(sinal)
    if p.sincronizada:
        trecho, inicio, _, f0, n_ciclos = recortar_ciclos_inteiros(
            trecho, taxa_hz, p.freq_min_fundamental, p.freq_max_fundamental, p.n_ciclos
        )
    elif isinstance(trecho, SinalEmBlocos):
        trecho = _na_memoria(trecho)
    n = len(trecho)
    if n < 2:
        raise ErroSHAN(f"a FFT precisa de pelo menos 2 amostras (o trecho tem {n}).")
    if p.metodo == "zoom" and p.faixa_hz is not None:
        freqs, db = calcular_zoom(trecho, taxa_hz, janela, p.kaiser_beta, p.faixa_hz, p.modo)
    else:
        freqs, db = calcular_espectro(trecho, taxa_hz, janela, p.kaiser_beta, p.modo)
    enbw, rotulo = enbw_bins(janela, n, p.kaiser_beta), rotulo_janela_completo(janela, p.kaiser_beta)
    return Espectro(freqs, db, p, float(taxa_hz), janela, rotulo, n, inicio, 1, enbw, f0, n_ciclos)


@dataclass(frozen=True)
class Pico:
    """Um pico do espectro, refinado entre os bins pela forma da janela (``espectro.refinar_pico_de_um_tom``)."""

    frequencia_hz: float
    db: float


ACIMA_DO_PISO_DB = 20.0
PROEMINENCIA_DOS_PICOS_DB = 10.0


def picos_principais(espectro_: Espectro, maximo: int) -> tuple[Pico, ...]:
    """Os ``maximo`` picos mais altos, 20 dB acima do piso e com 10 dB de proeminência, de 2 kHz à Nyquist: os que a vista
    de espectro marca."""
    nyquist, de = espectro_.taxa_hz / 2.0, CORTE_SUPRAHARMONICOS_PADRAO
    if not maximo or nyquist <= de or not math.isfinite(piso := espectro_.piso(de)):
        return ()
    # No zoom, os tons separados são os que o trecho separa, por perto que estejam.
    zoom = espectro_.parametros.metodo == "zoom"
    perto = 3 * espectro_.taxa_hz / espectro_.n_amostras if zoom else DISTANCIA_MINIMA_PICOS_PADRAO
    limiar = piso + ACIMA_DO_PISO_DB
    return picos(espectro_, limiar, maximo=maximo, proeminencia_db=PROEMINENCIA_DOS_PICOS_DB, distancia_minima_hz=perto)


def picos(
    espectro_: Espectro,
    limiar_db: float,
    *,
    freq_min: float = CORTE_SUPRAHARMONICOS_PADRAO,
    freq_max: float | None = None,
    distancia_minima_hz: float = DISTANCIA_MINIMA_PICOS_PADRAO,
    maximo: int | None = None,
    proeminencia_db: float | None = None,
) -> tuple[Pico, ...]:
    """Os picos de ``espectro_`` acima de ``limiar_db`` entre ``freq_min`` e ``freq_max`` (a Nyquist, por padrão),
    afastados de pelo menos ``distancia_minima_hz``: o ``--picos`` da CLI (``espectro.encontrar_picos_espectro``),
    com os mesmos padrões. ``maximo``: só os N mais altos. ``proeminencia_db``: só os que sobem pelo menos isso acima do
    vale que os separa de um pico maior (o ombro de um pico, ou o ruído, não contam). Em ordem de frequência."""
    nyquist = espectro_.taxa_hz / 2.0
    freq_max = nyquist if freq_max is None else freq_max
    if not freq_min < freq_max:
        raise ErroSHAN(f"a busca dos picos precisa de mínimo < máximo (recebido {freq_min:g} a {freq_max:g} Hz).")
    if not distancia_minima_hz >= 0:
        raise ErroSHAN(
            f"a distância mínima entre os picos não pode ser negativa ({distancia_minima_hz:g} Hz).",
            o_que_fazer="Use zero ou mais.",
            ajuda="espectro",
        )
    if maximo is not None and maximo < 1:
        raise ErroSHAN(f"o número de picos precisa ser >= 1 (recebido {maximo}).")
    # O multitaper dá um patamar, e o zoom já tem uma grade bem mais fina que a raia: a forma da janela não se aplica.
    janela = espectro_.janela if espectro_.parametros.metodo in ("fft", "welch") else None
    achados = [
        Pico(a["frequencia_hz"], a["amplitude_db"])
        for a in encontrar_picos_espectro(
            espectro_.freqs_hz,
            espectro_.db,
            freq_min,
            freq_max,
            limiar_db,
            distancia_minima_hz,
            proeminencia_db,
            janela=janela,
            kaiser_beta=espectro_.parametros.kaiser_beta,
        )
    ]
    if maximo is not None and len(achados) > maximo:
        achados = sorted(sorted(achados, key=lambda pico: -pico.db)[:maximo], key=lambda pico: pico.frequencia_hz)
    return tuple(achados)
