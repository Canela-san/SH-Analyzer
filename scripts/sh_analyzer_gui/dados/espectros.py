"""O espectro de um traço (docs/gui-plan.md, 9.5; ES-01 e ES-02), sem Qt: as opções da vista de espectro e a conta.

**A conta é a da ``api``** (``api.espectro``, a do ``adc_tool --fft`` e ``--welch``), sobre o trecho do traço:

* **sem cadeia**, o Welch roda direto nos códigos do ADC, lote a lote (uma captura inteira não vai para a memória), e
  o resultado sobe ``20·log10|escala|``: o Welch é linear (a média de cada segmento sai antes da janela), e o número
  é o do Welch sobre os volts a 1e-12. A FFT usa os volts do trecho (``api.sinal_do_canal``), até
  :data:`LIMITE_DA_FFT` amostras;
* **com cadeia**, o trecho passa pela cadeia como o traço da tela (com a margem, em ``float64``: ``Cadeia.previa``),
  até :data:`LIMITE_DA_CADEIA` amostras; num trecho maior, a conta lê a materialização, e espera por ela
  se ainda não ficou pronta (:class:`AguardandoMaterializacao`). **Uma diferença deliberada da CLI:** o ``adc_tool``
  filtra só o trecho pedido, e as bordas dele têm o transitório do filtro; aqui o trecho é o do traço transformado
  inteiro, sem transitório nas bordas. Sem cadeia, os números são os da CLI.

O ganho do traço multiplica o espectro (``20·log10|ganho|``); o offset é só o DC, que o espectro tira.

**A FFT é o método padrão** (o que os pesquisadores de qualidade de energia usam), sincronizada aos ciclos da
fundamental como o ``adc_tool --fft``; num trecho sem a fundamental de 45 a 65 Hz (um tom de teste de 130 kHz sozinho,
por exemplo), a FFT é do trecho inteiro, sem sincronizar, com a janela Hann, e um aviso diz isso.

**A janela e os ciclos** (o inspetor): a janela é a da ``api`` (None: a padrão do método, a retangular na FFT
sincronizada e a Hann no Welch e na FFT sem sincronizar); ``ciclos`` limita a FFT sincronizada aos N primeiros ciclos
inteiros do trecho. **O preset da IEC 61000-4-7** (:data:`IEC_61000_4_7`) põe a janela de medição da norma: 10
ciclos numa rede de 50 Hz, 12 numa de 60 Hz (~200 ms), retangular e sincronizada com a fundamental; sem sincronismo,
a norma admite a Hann, que é o que a FFT faz quando não acha a fundamental.

**Os picos** (ES-02) são os ``picos`` mais altos acima do piso de ruído + :data:`ACIMA_DO_PISO_DB` e com
:data:`PROEMINENCIA_DOS_PICOS_DB` de proeminência, de 2 kHz à Nyquist: numa FFT só, de milhões de bins, o ruído tem
flutuações de mais de 10 dB acima do piso, e o ombro de um tom forte também. **Os harmônicos de f₁** só com a FFT
sincronizada (o Welch de 200 Hz não separa harmônicos de 50 Hz).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, fields, replace

import numpy as np
import supraharmonicos.api as api

from . import tipos_de_vista
from .cadeia import Cadeia, ContextoDaCadeia
from .limites import CurvaLimite, LimiteInvalido
from .materializacao import leitor_do_canal
from .piramide import Piramide, construir


def N_(texto: str) -> str:
    """Marca um texto desta camada (sem o Qt) para a tradução: a lista do ``idioma.textos_do_codigo`` o acha, e a
    interface o traduz na hora de mostrar (o ``idioma.t``)."""
    return texto


def _o_mesmo(texto: str) -> str:
    return texto


METODOS = ("welch", "fft", "multitaper", "zoom")
ESCALAS = ("db", "rms", "dbc")
TRECHOS = ("janela", "cursores", "captura")
MODOS = ("tom", "ruido")
LIMITE_DA_FFT = 1 << 24
"""A FFT de um segmento só vai inteira para a memória: até 16 M amostras (~6 GB menos que uma hora de captura)."""
LIMITE_DA_CADEIA = 1 << 23
"""Até 8 M amostras, o trecho de um traço com cadeia é transformado na hora, em ``float64``; acima, a materialização."""
ACIMA_DO_PISO_DB = 20.0
PROEMINENCIA_DOS_PICOS_DB = 10.0
CORTE_DOS_PICOS = api.CORTE_SUPRAHARMONICOS_PADRAO


NOME_DA_RETANGULAR_DO_MOTOR = N_("Retangular (sem janela)")
"""O rótulo da janela retangular no ``supraharmonicos`` (``constantes.NOMES_EXIBICAO_JANELA``), que chega na
``rotulo_janela`` do espectro: a interface o traduz na hora de mostrar."""

JANELAS = {
    None: N_("Padrão do método"),
    "retangular": N_("Retangular"),
    "hann": "Hann",
    "blackmanharris": "Blackman-Harris",
    "flattop": "Flat-top",
    "kaiser": f"Kaiser (β = {api.KAISER_BETA_PADRAO:g})",
}
"""As janelas da ``api`` (os nomes canônicos), com o nome para mostrar (o número, com o ponto: quem mostra põe o
separador das configurações, ``componentes.numeros.decimal``)."""
MAXIMO_DE_CICLOS = 100_000
FOLGA_DE_CICLOS = 10
"""Com ``ciclos``, a FFT sincronizada lê só o começo do trecho: os ciclos pedidos mais esta folga, no período mais
longo da busca da fundamental. O motor recorta o mesmo começo com uma folga menor (5 ciclos), e o resultado é o da
conta sobre o trecho inteiro."""


class OpcoesInvalidas(ValueError):
    """Uma opção da vista de espectro fora do que ela aceita; a mensagem diz qual e por quê."""


class AguardandoMaterializacao(Exception):
    """O trecho é grande demais para transformar na hora, e a materialização do traço ainda não ficou pronta."""


@dataclass(frozen=True)
class OpcoesDoEspectro:
    """O que a vista de espectro mostra (vai para o projeto)."""

    metodo: str = "fft"
    resolucao_hz: float = api.RESOLUCAO_WELCH_PADRAO
    janela: str | None = None  # o nome canônico (JANELAS); None: a padrão do método
    ciclos: int | None = None  # a FFT sincronizada só nos N primeiros ciclos do trecho; None: todos
    modo: str = "tom"
    escala: str = "db"
    frequencia_log: bool = False
    trecho: str = "cursores"  # os cursores da vista de tempo; sem eles, a janela visível
    vista_de_tempo: str | None = None  # o id da vista de tempo ligada (None: a primeira do projeto)
    picos: int = 5
    harmonicos: bool = False  # as linhas dos harmônicos de f₁ (desligadas ao abrir: v1.1)
    diferenca: bool = False  # os outros traços menos o primeiro, em dB (comparar capturas)
    faixas_cenelec: bool = False  # marca as faixas A a D da EN 50065-1 (só no desenho)
    faixa_da_sonda: bool = True  # sombreia a faixa válida do perfil de cada traço com a sonda (idem)
    nw: float = api.NW_PADRAO  # o multitaper: a meia largura do patamar, em bins
    zoom_hz: tuple[float, float] | None = None  # a faixa do zoom (a que estava à vista quando ele foi escolhido)

    def __post_init__(self) -> None:
        for nome, aceitos in (("metodo", METODOS), ("escala", ESCALAS), ("trecho", TRECHOS), ("modo", MODOS)):
            if getattr(self, nome) not in aceitos:
                raise OpcoesInvalidas(f"{nome} inválido: {getattr(self, nome)!r} (use {', '.join(aceitos)})")
        self._conferir_a_resolucao_e_os_picos()
        if self.escala == "rms" and self.modo == "ruido":
            raise OpcoesInvalidas("o valor RMS por bin só existe no modo tom (no modo ruído, cada bin é uma densidade)")
        for nome in ("frequencia_log", "harmonicos", "diferenca", "faixas_cenelec", "faixa_da_sonda"):
            if not isinstance(getattr(self, nome), bool):
                raise OpcoesInvalidas(f"{nome} tem de ser verdadeiro ou falso")
        if self.janela not in JANELAS:
            raise OpcoesInvalidas(f"janela inválida: {self.janela!r} (use {', '.join(n for n in JANELAS if n)})")
        self._conferir_os_ciclos_e_a_vista()
        self._conferir_o_multitaper_e_o_zoom()

    def _conferir_a_resolucao_e_os_picos(self) -> None:
        if not (
            isinstance(self.resolucao_hz, (int, float)) and math.isfinite(self.resolucao_hz) and self.resolucao_hz > 0
        ):
            raise OpcoesInvalidas(f"resolução inválida: {self.resolucao_hz!r} (Hz, positiva)")
        if not (isinstance(self.picos, int) and not isinstance(self.picos, bool) and 0 <= self.picos <= 50):
            raise OpcoesInvalidas(f"número de picos inválido: {self.picos!r} (de 0 a 50)")

    def _conferir_os_ciclos_e_a_vista(self) -> None:
        if self.ciclos is not None and not (
            isinstance(self.ciclos, int) and not isinstance(self.ciclos, bool) and 1 <= self.ciclos <= MAXIMO_DE_CICLOS
        ):
            raise OpcoesInvalidas(f"ciclos inválidos: {self.ciclos!r} (de 1 a {MAXIMO_DE_CICLOS}, ou todos)")
        if self.vista_de_tempo is not None and not isinstance(self.vista_de_tempo, str):
            raise OpcoesInvalidas(f"vista de tempo inválida: {self.vista_de_tempo!r}")

    def _conferir_o_multitaper_e_o_zoom(self) -> None:
        if isinstance(self.nw, bool) or not isinstance(self.nw, (int, float)) or not 1 <= self.nw <= 32:
            raise OpcoesInvalidas(f"NW inválido: {self.nw!r} (de 1 a 32)")
        if self.zoom_hz is not None:
            object.__setattr__(self, "zoom_hz", tuple(self.zoom_hz))  # o projeto guarda uma lista
            de, ate = self.zoom_hz if len(self.zoom_hz) == 2 else (math.nan, math.nan)
            if not (math.isfinite(de) and math.isfinite(ate) and 0 <= de < ate):
                raise OpcoesInvalidas(f"faixa do zoom inválida: {self.zoom_hz!r} (o começo antes do fim, em Hz)")
        elif self.metodo == "zoom":
            raise OpcoesInvalidas("o zoom precisa de uma faixa de frequência")

    def com(self, **mudancas) -> OpcoesDoEspectro:
        return replace(self, **mudancas)

    @property
    def parametros(self) -> api.ParametrosEspectro:
        return api.ParametrosEspectro(
            self.metodo,
            self.janela,
            modo=self.modo,
            resolucao_hz=float(self.resolucao_hz),
            n_ciclos=self.ciclos if self.metodo == "fft" else None,
            nw=float(self.nw),
            faixa_hz=self.zoom_hz if self.metodo == "zoom" else None,
        )

    def para_dict(self) -> dict:
        dados = {f.name: getattr(self, f.name) for f in fields(self)}
        for nome in ("diferenca", "faixas_cenelec"):
            if not dados[nome]:  # só quando ligadas: um projeto sem elas abre na v0.9
                del dados[nome]
        if dados["faixa_da_sonda"]:  # só quando escondida: um projeto com ela à mostra abre na v1.1.1
            del dados["faixa_da_sonda"]
        if dados["nw"] == api.NW_PADRAO:  # estes dois, só quando usados: um projeto sem eles abre na v1.4.1
            del dados["nw"]
        if dados["zoom_hz"] is None:
            del dados["zoom_hz"]
        return dados

    @classmethod
    def de_dict(cls, dados) -> OpcoesDoEspectro:
        if not isinstance(dados, dict):
            raise OpcoesInvalidas("as opções do espectro são um objeto")
        nomes = {f.name for f in fields(cls)}
        desconhecidas = set(dados) - nomes
        if desconhecidas:
            raise OpcoesInvalidas(f"opções desconhecidas: {', '.join(sorted(desconhecidas))}")
        return cls(**dados)


@dataclass(frozen=True)
class PresetDoEspectro:
    """Um conjunto de opções com nome (o começo de um lugar de presets): ``aplicar(opcoes, f1_hz)`` devolve as
    opções com o preset; ``segue(opcoes, f1_hz)`` diz se elas já são as dele. ``f1_hz`` é a fundamental medida (None
    se ainda não se sabe)."""

    nome: str
    descricao: Callable[..., str]  # (f1_hz, traduzir=o mesmo texto) -> a descrição, já traduzida
    aplicar: Callable[[OpcoesDoEspectro, float | None], OpcoesDoEspectro]
    segue: Callable[[OpcoesDoEspectro, float | None], bool]
    dica: str = ""


REDE_PADRAO_HZ = 60.0
"""A rede suposta enquanto a fundamental não foi medida: a brasileira."""


def ciclos_da_iec(f1_hz: float | None) -> int:
    """Os ciclos da janela de medição da IEC 61000-4-7 (~200 ms): 10 numa rede de 50 Hz, 12 numa de 60 Hz. Sem a
    fundamental medida, os da rede de :data:`REDE_PADRAO_HZ`."""
    f1 = f1_hz if f1_hz is not None and math.isfinite(f1_hz) else REDE_PADRAO_HZ
    return 10 if f1 < 55.0 else 12


def _aplicar_iec(opcoes: OpcoesDoEspectro, f1_hz: float | None) -> OpcoesDoEspectro:
    return opcoes.com(metodo="fft", modo="tom", janela=None, ciclos=ciclos_da_iec(f1_hz))


def _segue_a_iec(opcoes: OpcoesDoEspectro, f1_hz: float | None) -> bool:
    return (opcoes.metodo, opcoes.modo, opcoes.janela, opcoes.ciclos) == ("fft", "tom", None, ciclos_da_iec(f1_hz))


def _descrever_iec(f1_hz: float | None, traduzir: Callable[[str], str] = _o_mesmo) -> str:
    n = ciclos_da_iec(f1_hz)
    return traduzir(N_("{} ciclos de {} Hz (~200 ms), janela retangular sincronizada")).format(n, 50 if n == 10 else 60)


IEC_61000_4_7 = PresetDoEspectro(
    "IEC 61000-4-7",
    _descrever_iec,
    _aplicar_iec,
    _segue_a_iec,
    dica=N_(
        "A janela de medição da IEC 61000-4-7 (a mesma da IEC 61000-4-30 classe A): 10 ciclos numa rede de 50 "
        "Hz, 12 numa de 60 Hz (~200 ms), retangular e sincronizada com a fundamental, a partir do começo do "
        "trecho. Sem sincronismo, a norma admite a Hann, e é o que a FFT faz quando não acha a fundamental (com "
        "um aviso)."
    ),
)
PRESETS_DO_ESPECTRO = (IEC_61000_4_7,)


@dataclass(frozen=True, eq=False)
class TrechoDoTraco:
    """O que a conta do espectro de um traço precisa: o canal, a cadeia, o trecho em amostras do canal e o ganho."""

    captura: api.Captura
    numero: int
    cadeia: Cadeia
    contexto: ContextoDaCadeia
    inicio: int
    fim: int
    ganho: float = 1.0
    materializada: np.ndarray | None = None  # as amostras transformadas do canal inteiro, se já prontas
    offset: float = 0.0  # o do traço (as contas lineares o ignoram; as estatísticas, não)
    ruins: tuple[tuple[int, int], ...] = ()  # os trechos marcados como ruins na captura, em amostras do canal

    @property
    def n_amostras(self) -> int:
        return self.fim - self.inicio

    @property
    def ruins_dentro(self) -> tuple[tuple[int, int], ...]:
        """Os trechos ruins que caem neste, em amostras desde o começo dele."""
        dentro = api.trechos_ruins.dentro(self.ruins, self.inicio, self.fim)
        return tuple((a - self.inicio, b - self.inicio) for a, b in dentro)

    def partes_boas(self) -> list[TrechoDoTraco]:
        """Este trecho sem os ruins: ele mesmo, se não tem nenhum."""
        if not self.ruins_dentro:
            return [self]
        return [replace(self, inicio=a, fim=b) for a, b in api.trechos_ruins.fora(self.ruins, self.inicio, self.fim)]

    def maior_parte_boa(self) -> TrechoDoTraco:
        """Onde fazer uma conta de um segmento só, que não tem como pular um trecho. Levanta ``api.ErroSHAN`` com tudo
        marcado como ruim."""
        partes = self.partes_boas()
        if not partes:
            raise api.ErroSHAN("o trecho inteiro está marcado como ruim")
        return max(partes, key=lambda parte: parte.n_amostras)


PISO_DO_MOTOR_DB = {"tom": -240.0, "ruido": -200.0}
"""O nível mínimo que o motor escreve (``espectro._normalizar_espectro``: amplitude de 1e-12, PSD de 1e-20); o das
bandas é -240 dB (``agrupar_em_bandas``)."""


def _subir(espectro: api.Espectro, fator: float) -> api.Espectro:
    """O espectro de ``fator · sinal``: os níveis sobem ``20·log10|fator|`` (nos dois modos), com o mesmo piso que o
    motor teria escrito sobre o sinal escalado (um bin zerado fica no piso, e não no piso escalado)."""
    if fator == 1.0:
        return espectro
    d = 20.0 * math.log10(abs(fator))
    db = np.maximum(espectro.db + d, PISO_DO_MOTOR_DB[espectro.parametros.modo])
    bandas = None if espectro.db_bandas is None else np.maximum(espectro.db_bandas + d, -240.0)
    return replace(espectro, db=db, db_bandas=bandas)


def espectro_do_trecho(
    trecho: TrechoDoTraco,
    parametros: api.ParametrosEspectro,
    *,
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
) -> api.Espectro:
    """O espectro do traço no trecho (ver o começo do módulo). A FFT sincronizada num trecho sem a fundamental vira a
    FFT do trecho inteiro, sem sincronizar (com um aviso). Com trechos ruins, o Welch pula os segmentos deles, e a FFT usa
    a maior parte boa (com um aviso). Levanta ``api.ErroSHAN`` com o motivo, e :class:`AguardandoMaterializacao`."""
    if parametros.um_segmento and trecho.ruins_dentro:
        boa = trecho.maior_parte_boa()
        espectro = espectro_do_trecho(replace(boa, ruins=()), parametros, progresso=progresso, cancelado=cancelado)
        return replace(espectro, avisos=(*espectro.avisos, _aviso_da_parte_boa(boa, trecho)))
    try:
        return _espectro_do_trecho(trecho, parametros, progresso=progresso, cancelado=cancelado)
    except api.ErroSHAN:
        if not parametros.sincronizada or trecho.n_amostras < 2 or trecho.ganho == 0:
            raise
    livre = replace(parametros, sincronizar=False)
    espectro = _espectro_do_trecho(trecho, livre, progresso=progresso, cancelado=cancelado)
    aviso = api.Aviso(
        "aviso",
        f"sem a fundamental de {parametros.freq_min_fundamental:g} a "
        f"{parametros.freq_max_fundamental:g} Hz no trecho para sincronizar: a FFT do trecho "
        f"inteiro, com a janela {espectro.rotulo_janela}",
    )
    return replace(espectro, avisos=(*espectro.avisos, aviso))


def _aviso_da_parte_boa(boa: TrechoDoTraco, trecho: TrechoDoTraco) -> api.Aviso:
    taxa = trecho.captura.canal(trecho.numero).taxa_hz
    return api.Aviso(
        "aviso",
        f"há um trecho marcado como ruim: a conta usou a maior parte sem ele, de {boa.inicio / taxa:.6g} a "
        f"{boa.fim / taxa:.6g} s da captura",
    )


def _espectro_do_trecho(trecho: TrechoDoTraco, parametros: api.ParametrosEspectro, *, progresso, cancelado):
    canal = trecho.captura.canal(trecho.numero)
    if parametros.sincronizada and parametros.n_ciclos:
        # Os 12 ciclos da IEC numa captura de uma hora: o começo do trecho basta (e cabe na FFT).
        basta = math.ceil((parametros.n_ciclos + FOLGA_DE_CICLOS) * canal.taxa_hz / parametros.freq_min_fundamental)
        trecho = replace(trecho, fim=min(trecho.fim, trecho.inicio + basta))
    n = trecho.n_amostras
    if trecho.ganho == 0:
        raise api.ErroSHAN("o ganho do traço é zero")
    if n < 2:
        raise api.ErroSHAN(f"o trecho tem {n} amostra(s): aproxime menos o zoom ou afaste os cursores")
    if parametros.faixa_hz is not None:  # um canal mais lento que os outros: a faixa dele vai até a Nyquist
        de, ate = parametros.faixa_hz
        parametros = replace(parametros, faixa_hz=(de, min(ate, canal.taxa_hz / 2)))
    if parametros.um_segmento and n > LIMITE_DA_FFT:
        raise api.ErroSHAN(
            f"a FFT de {n} amostras não cabe na memória (até {LIMITE_DA_FFT}): use o Welch ou um trecho menor"
        )
    a, b = trecho.inicio, trecho.fim
    opcoes = {"progresso": progresso, "cancelado": cancelado, "ignorar": trecho.ruins_dentro}
    if trecho.cadeia.vazia:
        if not parametros.um_segmento:
            esp = api.espectro(canal.amostras[a:b], canal.taxa_hz, parametros, **opcoes)
            return _subir(esp, canal.escala * trecho.ganho)
        return api.espectro(
            api.sinal_do_canal(trecho.captura, trecho.numero, a, b) * trecho.ganho, canal.taxa_hz, parametros
        )
    if n <= LIMITE_DA_CADEIA:
        sinal = (
            trecho.cadeia.previa(
                leitor_do_canal(trecho.captura, trecho.numero), len(canal.amostras), a, b, trecho.contexto
            ).valores
            * trecho.ganho
        )
        return api.espectro(sinal, canal.taxa_hz, parametros, **opcoes)
    if trecho.materializada is None:
        raise AguardandoMaterializacao()
    esp = api.espectro(trecho.materializada[a:b], canal.taxa_hz, parametros, **opcoes)
    return _subir(esp, trecho.ganho)


@dataclass(frozen=True)
class Marcas:
    """O que a vista marca num espectro: os picos, o piso de ruído e as frequências dos harmônicos de f₁."""

    picos: tuple[api.Pico, ...]
    piso_db: float
    harmonicos_hz: tuple[float, ...]


def marcas(espectro: api.Espectro, n_picos: int, harmonicos: bool, ordem_maxima: int = 50) -> Marcas:
    """Os ``n_picos`` mais altos acima do piso + 20 dB e com 10 dB de proeminência (de 2 kHz à Nyquist), o piso e, com
    a FFT sincronizada, os harmônicos de f₁ até ``ordem_maxima`` abaixo da Nyquist."""
    nyquist = espectro.taxa_hz / 2.0
    piso = espectro.piso(CORTE_DOS_PICOS) if nyquist > CORTE_DOS_PICOS else espectro.piso(0.0)
    achados: tuple[api.Pico, ...] = ()
    if n_picos and math.isfinite(piso) and nyquist > CORTE_DOS_PICOS:
        # No zoom, os tons separados são os que o trecho separa, por perto que estejam.
        perto = 3 * espectro.taxa_hz / espectro.n_amostras if espectro.parametros.metodo == "zoom" else None
        achados = api.picos(
            espectro,
            piso + ACIMA_DO_PISO_DB,
            maximo=n_picos,
            proeminencia_db=PROEMINENCIA_DOS_PICOS_DB,
            **({} if perto is None else {"distancia_minima_hz": perto}),
        )
    f0 = espectro.f0_hz
    frequencias = tuple(h * f0 for h in range(2, ordem_maxima + 1) if h * f0 < nyquist) if harmonicos and f0 else ()
    return Marcas(achados, piso, frequencias)


# ---------------------------------------------------------------------------
# O desenho de um espectro: os níveis na escala, a pirâmide e as marcas, preparados fora da tela
# ---------------------------------------------------------------------------


@dataclass(frozen=True, eq=False)
class Desenho:
    """O que a vista precisa para desenhar um espectro de qualquer tamanho sem custo por quadro: os níveis na escala
    mostrada, a pirâmide mín/máx deles (a mesma da vista de tempo: os bins são uniformes em frequência, e um pico de
    um bin aparece em qualquer zoom), as marcas e a grade (o bin ``i`` está em ``f0 + i·df``). ``primeiro_bin``: o bin
    do motor que é o ``niveis[0]`` (1 quando o DC ficou de fora, :func:`preparar_desenho`)."""

    niveis: np.ndarray
    piramide: Piramide
    marcas: Marcas
    f0: float
    df: float
    primeiro_bin: int = 0

    @property
    def primeira_positiva(self) -> float:
        """A frequência do primeiro bin acima de 0 Hz (onde a frequência logarítmica começa)."""
        return self.f0 if self.f0 > 0 else self.f0 + self.df

    def indice(self, frequencia_hz: float) -> int:
        """O bin mais perto de ``frequencia_hz`` (sem procurar: a grade é uniforme)."""
        return int(min(max(round((frequencia_hz - self.f0) / self.df), 0), len(self.niveis) - 1))

    def nivel_em(self, frequencia_hz: float) -> float:
        return float(self.niveis[self.indice(frequencia_hz)])


def preparar_desenho(espectro: api.Espectro, escala: str, n_picos: int, harmonicos: bool) -> Desenho:
    """Os níveis de ``espectro`` na ``escala``, a pirâmide deles e as marcas: as contas que custam O(bins), feitas uma
    vez (na thread de trabalho), e não a cada quadro.

    **Sem o 0 Hz:** o motor tira a média antes da FFT e do Welch, e o bin do DC não mede o DC: na FFT sincronizada, é o
    piso do motor (a amplitude de 1e-12, os −240 dB), com ou sem o "remover o DC" da cadeia, uma linha do primeiro
    ponto até o fundo do gráfico (o relato de 03/12/2026); com uma janela, é o vazamento dela."""
    freqs = espectro.freqs_hz
    primeiro = 1 if len(freqs) > 1 and freqs[0] <= 0.0 else 0
    niveis = np.ascontiguousarray(espectro.niveis(escala)[primeiro:], dtype=np.float64)
    df = float(freqs[1] - freqs[0]) if len(freqs) > 1 else 1.0
    return Desenho(
        niveis, construir(niveis)[0], marcas(espectro, n_picos, harmonicos), float(freqs[primeiro]), df, primeiro
    )


def envoltoria_log(desenho: Desenho, f_min: float, f_max: float, colunas: int) -> tuple[np.ndarray, np.ndarray]:
    """O traço de um espectro na frequência logarítmica entre ``f_min`` e ``f_max``, em ``colunas`` colunas de
    pixel: as colunas com um bin só passam por ele; as com vários, pelo mínimo e pelo máximo deles (nada some, nem um
    pico de um bin). Sem o DC. Custa O(bins visíveis), e não depende do zoom."""
    n = len(desenho.niveis)
    f_min, f_max = max(f_min, desenho.primeira_positiva), max(f_max, f_min * (1 + 1e-9))
    bordas_f = np.geomspace(f_min, f_max, max(2, colunas) + 1)
    bordas = np.clip(np.ceil((bordas_f - desenho.f0) / desenho.df).astype(np.int64), 0 if desenho.f0 > 0 else 1, n)
    bordas = np.unique(bordas)
    if len(bordas) < 2:
        i = desenho.indice(f_min)
        return np.array([desenho.f0 + i * desenho.df]), desenho.niveis[i : i + 1].copy()
    trecho = desenho.niveis[bordas[0] : bordas[-1]]
    relativas = bordas[:-1] - bordas[0]
    minimos = np.minimum.reduceat(trecho, relativas)
    maximos = np.maximum.reduceat(trecho, relativas)
    tamanhos = np.diff(bordas)
    centros = desenho.f0 + desenho.df * (bordas[:-1] + (tamanhos - 1) / 2.0)
    um = tamanhos == 1
    x = np.repeat(centros, np.where(um, 1, 2))
    y = np.empty(len(x))
    posicao = np.concatenate([[0], np.cumsum(np.where(um, 1, 2))[:-1]])
    y[posicao] = np.where(um, maximos, minimos)
    varios = ~um
    y[posicao[varios] + 1] = maximos[varios]
    return x, y


# ---------------------------------------------------------------------------
# As bandas IEC e o espectrograma (ES-03, ES-04)
# ---------------------------------------------------------------------------

ESTATISTICAS = ("rms", "p95", "maximo", "minimo")


def _validar_comum(opcoes) -> None:
    if opcoes.trecho not in TRECHOS:
        raise OpcoesInvalidas(f"trecho inválido: {opcoes.trecho!r} (use {', '.join(TRECHOS)})")
    if not (isinstance(opcoes.traco, int) and not isinstance(opcoes.traco, bool) and opcoes.traco >= 0):
        raise OpcoesInvalidas(f"traço inválido: {opcoes.traco!r} (a posição na vista de tempo)")
    if opcoes.vista_de_tempo is not None and not isinstance(opcoes.vista_de_tempo, str):
        raise OpcoesInvalidas(f"vista de tempo inválida: {opcoes.vista_de_tempo!r}")


class _OpcoesComDicionario:
    def com(self, **mudancas):
        return replace(self, **mudancas)

    def para_dict(self) -> dict:
        return {f.name: getattr(self, f.name) for f in fields(self)}

    @classmethod
    def de_dict(cls, dados):
        if not isinstance(dados, dict):
            raise OpcoesInvalidas("as opções da vista são um objeto")
        desconhecidas = set(dados) - {f.name for f in fields(cls)}
        if desconhecidas:
            raise OpcoesInvalidas(f"opções desconhecidas: {', '.join(sorted(desconhecidas))}")
        return cls(**dados)


@dataclass(frozen=True)
class OpcoesDasBandas(_OpcoesComDicionario):
    """A vista das bandas IEC 61000-4-7 (anexo B): de qual traço (a posição na vista de tempo), o trecho, a faixa, a
    estatística do mapa de calor, as janelas sincronizadas e a curva de limite para a margem (``dados/limites.py``;
    vai inteira no projeto, e só quando escolhida: um projeto sem ela abre na v0.9)."""

    traco: int = 0
    trecho: str = "captura"
    vista_de_tempo: str | None = None
    freq_min: float = 2000.0
    freq_max: float | None = None
    estatistica: str = "p95"
    sincronizar: bool = False
    limite: CurvaLimite | None = None

    def __post_init__(self) -> None:
        _validar_comum(self)
        if self.limite is not None and not isinstance(self.limite, CurvaLimite):
            raise OpcoesInvalidas(f"limite inválido: {self.limite!r}")
        if self.estatistica not in ESTATISTICAS:
            raise OpcoesInvalidas(f"estatística inválida: {self.estatistica!r} (use {', '.join(ESTATISTICAS)})")
        if not isinstance(self.sincronizar, bool):
            raise OpcoesInvalidas("sincronizar tem de ser verdadeiro ou falso")
        for nome in ("freq_min", "freq_max"):
            valor = getattr(self, nome)
            if valor is not None and not (isinstance(valor, (int, float)) and math.isfinite(valor) and valor >= 0):
                raise OpcoesInvalidas(f"{nome} inválida: {valor!r} (Hz)")

    @property
    def parametros(self) -> api.ParametrosBandasIEC:
        return api.ParametrosBandasIEC(
            float(self.freq_min), None if self.freq_max is None else float(self.freq_max), sincronizar=self.sincronizar
        )

    def para_dict(self) -> dict:
        dados = super().para_dict()
        if self.limite is None:
            del dados["limite"]
        else:
            dados["limite"] = self.limite.para_dict()
        return dados

    @classmethod
    def de_dict(cls, dados) -> OpcoesDasBandas:
        if isinstance(dados, dict) and dados.get("limite") is not None:
            try:
                dados = {**dados, "limite": CurvaLimite.de_dict(dados["limite"])}
            except LimiteInvalido as e:
                raise OpcoesInvalidas(f"limite inválido: {e}") from None
        return super().de_dict(dados)


@dataclass(frozen=True)
class OpcoesDaCrista(_OpcoesComDicionario):
    """A emissão seguida no espectrograma (``api.seguir_crista``): a faixa onde ela é procurada, a largura dela, e se o nível que
    cada frequência tem quase sempre sai antes (as linhas fixas não prendem o caminho)."""

    faixa_hz: tuple[float, float]
    largura_hz: float
    so_o_que_muda: bool = False

    def __post_init__(self) -> None:
        faixa = tuple(self.faixa_hz) if isinstance(self.faixa_hz, (tuple, list)) else ()
        if not (len(faixa) == 2 and all(isinstance(v, (int, float)) and math.isfinite(v) for v in faixa)):
            raise OpcoesInvalidas(f"faixa da crista inválida: {self.faixa_hz!r}")
        object.__setattr__(self, "faixa_hz", faixa)  # o projeto guarda uma lista
        if not 0 <= faixa[0] < faixa[1]:
            raise OpcoesInvalidas(f"faixa da crista inválida: {faixa[0]:g} a {faixa[1]:g} Hz (o começo antes do fim)")
        if not (isinstance(self.largura_hz, (int, float)) and math.isfinite(self.largura_hz) and self.largura_hz > 0):
            raise OpcoesInvalidas(f"largura da crista inválida: {self.largura_hz!r} (Hz)")
        if not isinstance(self.so_o_que_muda, bool):
            raise OpcoesInvalidas("so_o_que_muda tem de ser verdadeiro ou falso")


def crista_do_espectrograma(espectrograma: api.Espectrograma, opcoes: OpcoesDaCrista) -> api.cristas.Crista:
    return api.seguir_crista(
        espectrograma, opcoes.faixa_hz, largura_hz=opcoes.largura_hz, ignorar_o_parado=opcoes.so_o_que_muda
    )


@dataclass(frozen=True)
class OpcoesDoEspectrograma(_OpcoesComDicionario):
    """A vista do espectrograma: de qual traço, o trecho, a resolução, o modo, a faixa dinâmica do mapa de cores e a crista (só vai
    para o projeto quando ligada: um projeto sem ela abre nas versões anteriores)."""

    traco: int = 0
    trecho: str = "captura"
    vista_de_tempo: str | None = None
    resolucao_hz: float = api.RESOLUCAO_WELCH_PADRAO
    modo: str = "tom"
    faixa_dinamica_db: float = 80.0
    crista: OpcoesDaCrista | None = None

    def __post_init__(self) -> None:
        _validar_comum(self)
        if self.crista is not None and not isinstance(self.crista, OpcoesDaCrista):
            raise OpcoesInvalidas(f"crista inválida: {self.crista!r}")
        if self.modo not in MODOS:
            raise OpcoesInvalidas(f"modo inválido: {self.modo!r} (use {', '.join(MODOS)})")
        for nome in ("resolucao_hz", "faixa_dinamica_db"):
            valor = getattr(self, nome)
            if not (isinstance(valor, (int, float)) and math.isfinite(valor) and valor > 0):
                raise OpcoesInvalidas(f"{nome} inválida: {valor!r}")

    @property
    def parametros(self) -> api.ParametrosEspectrograma:
        return api.ParametrosEspectrograma(modo=self.modo, resolucao_hz=float(self.resolucao_hz))

    def para_dict(self) -> dict:
        dados = super().para_dict()
        if self.crista is None:
            del dados["crista"]
        else:
            dados["crista"] = {**self.crista.para_dict(), "faixa_hz": list(self.crista.faixa_hz)}
        return dados

    @classmethod
    def de_dict(cls, dados) -> OpcoesDoEspectrograma:
        if isinstance(dados, dict) and dados.get("crista") is not None:
            dados = {**dados, "crista": OpcoesDaCrista.de_dict(dados["crista"])}
        return super().de_dict(dados)


GRANDEZAS_HARMONICAS = ("subgrupo", "grupo", "componente")
ESCALAS_HARMONICAS = ("pct", "rms")


@dataclass(frozen=True)
class OpcoesDosHarmonicos(_OpcoesComDicionario):
    """A vista dos harmônicos (IEC 61000-4-7): de qual traço, o trecho, a ordem máxima, a grandeza das barras (o
    subgrupo, que a IEC 61000-4-30 classe A pede; o grupo; ou a componente) e a escala (% da fundamental ou o valor
    RMS)."""

    traco: int = 0
    trecho: str = "janela"
    vista_de_tempo: str | None = None
    ordem_maxima: int = api.ORDEM_MAXIMA_IEC
    grandeza: str = "subgrupo"
    escala: str = "pct"

    def __post_init__(self) -> None:
        _validar_comum(self)
        if self.grandeza not in GRANDEZAS_HARMONICAS:
            raise OpcoesInvalidas(f"grandeza inválida: {self.grandeza!r} (use {', '.join(GRANDEZAS_HARMONICAS)})")
        if self.escala not in ESCALAS_HARMONICAS:
            raise OpcoesInvalidas(f"escala inválida: {self.escala!r} (use {', '.join(ESCALAS_HARMONICAS)})")
        if not (
            isinstance(self.ordem_maxima, int)
            and not isinstance(self.ordem_maxima, bool)
            and 2 <= self.ordem_maxima <= 200
        ):
            raise OpcoesInvalidas(f"ordem máxima inválida: {self.ordem_maxima!r} (de 2 a 200)")

    @property
    def parametros(self) -> api.ParametrosHarmonicos:
        return api.ParametrosHarmonicos(self.ordem_maxima)


def harmonicos_do_trecho(trecho: TrechoDoTraco, parametros: api.ParametrosHarmonicos) -> api.ResultadoHarmonicos:
    """Os harmônicos do traço no trecho (``api.harmonicos``: o ``adc_tool --fft --harmonicos``, com a janela
    retangular sincronizada pelos cruzamentos por zero da fundamental). A FFT é um segmento só, nos volts do trecho
    na memória: até :data:`LIMITE_DA_FFT` amostras. Sem cadeia, os números são os da CLI."""
    if trecho.ganho == 0:
        raise api.ErroSHAN("o ganho do traço é zero")
    if trecho.ruins_dentro:
        boa = trecho.maior_parte_boa()
        resultado = harmonicos_do_trecho(replace(boa, ruins=()), parametros)
        return replace(resultado, avisos=(*resultado.avisos, _aviso_da_parte_boa(boa, trecho)))
    if trecho.n_amostras > LIMITE_DA_FFT:
        raise api.ErroSHAN(
            f"os harmônicos são uma FFT do trecho inteiro, na memória: até {LIMITE_DA_FFT} amostras "
            f"(o trecho tem {trecho.n_amostras}); use a janela visível ou os cursores"
        )
    canal = trecho.captura.canal(trecho.numero)
    if trecho.cadeia.vazia:
        volts = api.sinal_do_canal(trecho.captura, trecho.numero, trecho.inicio, trecho.fim) * trecho.ganho
    else:
        sinal, fator = _sinal_do_trecho(trecho, None, None)
        volts = np.asarray(sinal, dtype=np.float64) * fator
    return api.harmonicos(volts, canal.taxa_hz, parametros)


@dataclass(frozen=True)
class OpcoesDoTempo(_OpcoesComDicionario):
    """A vista de tempo (AN-03): ``sobrepor`` põe todos os traços numa faixa só (o número da faixa de cada um fica
    guardado e volta quando ela deixa de sobrepor)."""

    sobrepor: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.sobrepor, bool):
            raise OpcoesInvalidas("sobrepor tem de ser verdadeiro ou falso")


@dataclass(frozen=True)
class OpcoesDaSonda(_OpcoesComDicionario):
    """A vista dos perfis de sonda (ES-07): os perfis no Bode, pelo caminho do ``.json``. ``None``: ainda sem
    escolha (vêm os que o projeto usa); ``()``: nenhum."""

    perfis: tuple[str, ...] | None = None

    def __post_init__(self) -> None:
        if self.perfis is None:
            return
        if not isinstance(self.perfis, (list, tuple)) or not all(isinstance(c, str) and c for c in self.perfis):
            raise OpcoesInvalidas(f"perfis inválidos: {self.perfis!r} (os caminhos dos .json)")
        object.__setattr__(self, "perfis", tuple(dict.fromkeys(self.perfis)))

    def para_dict(self) -> dict:
        return {"perfis": None if self.perfis is None else list(self.perfis)}


def _inteiro_em(valor, minimo: int, maximo: int, nome: str) -> None:
    if not (isinstance(valor, int) and not isinstance(valor, bool) and minimo <= valor <= maximo):
        raise OpcoesInvalidas(f"{nome} inválido: {valor!r} (de {minimo} a {maximo})")


@dataclass(frozen=True)
class OpcoesDoXY(_OpcoesComDicionario):
    """A vista XY (F7.3): o traço do eixo horizontal (``traco``: a tensão, na potência), o do vertical
    (``traco_y``: a corrente), o trecho e se mostra a potência da IEEE 1459."""

    traco: int = 0
    trecho: str = "janela"
    vista_de_tempo: str | None = None
    traco_y: int = 1
    potencia: bool = True

    def __post_init__(self) -> None:
        _validar_comum(self)
        _inteiro_em(self.traco_y, 0, 10_000, "traço do eixo vertical")
        if not isinstance(self.potencia, bool):
            raise OpcoesInvalidas("potência tem de ser verdadeiro ou falso")


ESCALAS_DO_HISTOGRAMA = ("linear", "log")


@dataclass(frozen=True)
class OpcoesDoHistograma(_OpcoesComDicionario):
    """A vista do histograma (F7.4): o traço, o trecho, quantas colunas, a escala das contagens e a curva acumulada."""

    traco: int = 0
    trecho: str = "janela"
    vista_de_tempo: str | None = None
    colunas: int = 200
    escala: str = "linear"
    acumulada: bool = False

    def __post_init__(self) -> None:
        _validar_comum(self)
        _inteiro_em(self.colunas, 2, 100_000, "número de colunas")
        if self.escala not in ESCALAS_DO_HISTOGRAMA:
            raise OpcoesInvalidas(f"escala inválida: {self.escala!r} (use {', '.join(ESCALAS_DO_HISTOGRAMA)})")
        if not isinstance(self.acumulada, bool):
            raise OpcoesInvalidas("acumulada tem de ser verdadeiro ou falso")


def _numero_em(valor, minimo: float, maximo: float, nome: str) -> None:
    if (
        isinstance(valor, bool)
        or not isinstance(valor, (int, float))
        or not math.isfinite(valor)
        or not minimo <= valor <= maximo
    ):
        raise OpcoesInvalidas(f"{nome} inválido: {valor!r} (de {minimo:g} a {maximo:g})")


def _booleano(valor, nome: str) -> None:
    if not isinstance(valor, bool):
        raise OpcoesInvalidas(f"{nome} tem de ser verdadeiro ou falso")


@dataclass(frozen=True)
class OpcoesDosEventos(_OpcoesComDicionario):
    """A vista dos eventos (F7.5): o traço, o trecho (a captura inteira, por padrão: um clique num evento aproxima a
    vista de tempo, e a lista não muda com isso), se o traço é uma tensão (os afundamentos, as elevações e as
    interrupções), a tensão de referência (0: a mediana do trecho) e se procura os picos de supraharmônicos."""

    traco: int = 0
    trecho: str = "captura"
    vista_de_tempo: str | None = None
    tensao: bool = True
    referencia: float = 0.0
    supraharmonicos: bool = True

    def __post_init__(self) -> None:
        _validar_comum(self)
        _booleano(self.tensao, "tensão")
        _numero_em(self.referencia, 0.0, 1e12, "tensão de referência")
        _booleano(self.supraharmonicos, "supraharmônicos")


INDICES_DE_QUALIDADE = ("frequencia", "rms", "thd", "fator_k", "crista", "forma", "supra_2_9k", "supra_9_150k")
"""Os índices da vista de qualidade (``dados/qualidade.py``), na ordem do seletor."""


@dataclass(frozen=True)
class OpcoesDaQualidade(_OpcoesComDicionario):
    """A vista da qualidade de energia (F7.6): o traço, o trecho, o índice no gráfico, se mostra os agregados de
    150/180 ciclos por cima das janelas e se marca as janelas com afundamento, elevação ou interrupção (o *flagging*
    da IEC 61000-4-30: fora das estatísticas; num traço de corrente, desligue)."""

    traco: int = 0
    trecho: str = "captura"
    vista_de_tempo: str | None = None
    indice: str = "thd"
    agregados: bool = True
    marcar: bool = True

    def __post_init__(self) -> None:
        _validar_comum(self)
        if self.indice not in INDICES_DE_QUALIDADE:
            raise OpcoesInvalidas(f"índice inválido: {self.indice!r} (use {', '.join(INDICES_DE_QUALIDADE)})")
        _booleano(self.agregados, "agregados")
        _booleano(self.marcar, "marcar")


@dataclass(frozen=True)
class OpcoesDaTransferencia(_OpcoesComDicionario):
    """A vista da transferência (F7.7): o traço da entrada (``traco``), o da saída (``traco_y``), o trecho e a
    resolução em frequência do Welch."""

    traco: int = 0
    trecho: str = "captura"
    vista_de_tempo: str | None = None
    traco_y: int = 1
    resolucao_hz: float = 100.0

    def __post_init__(self) -> None:
        _validar_comum(self)
        _inteiro_em(self.traco_y, 0, 10_000, "traço da saída")
        _numero_em(self.resolucao_hz, 0.01, 1e6, "resolução")


@dataclass(frozen=True)
class OpcoesDasMetricas(_OpcoesComDicionario):
    """A vista das métricas de bancada (F7.8): o traço, o trecho (a captura inteira, como no ``medir_captura``) e
    quantos harmônicos entram no THD."""

    traco: int = 0
    trecho: str = "captura"
    vista_de_tempo: str | None = None
    harmonicos: int = 9

    def __post_init__(self) -> None:
        _validar_comum(self)
        _inteiro_em(self.harmonicos, 2, 50, "número de harmônicos")


BORDAS_DO_DISPARO = ("subindo", "descendo")


@dataclass(frozen=True)
class OpcoesDoInstrumento(_OpcoesComDicionario):
    """A vista Instrumento (F7.9): o traço de disparo (``traco``), o nível, a borda e a histerese (0: 2 % da faixa
    do traço), o tempo por divisão (0: dois ciclos na tela), a posição do disparo (a fração da tela antes dele), a
    persistência, a escala de cada traço (``escalas``: ``(unidade por divisão, offset)`` na ordem da vista de
    tempo; a unidade por divisão 0 é a automática) e o "rejeitar AF" (``rejeitar_af``: o disparo num passa-baixa do
    traço de disparo, sem atraso; os traços não mudam)."""

    traco: int = 0
    trecho: str = "captura"
    vista_de_tempo: str | None = None
    nivel: float = 0.0
    borda: str = "subindo"
    histerese: float = 0.0
    tempo_por_divisao: float = 0.0
    posicao_do_disparo: float = 0.1
    persistencia: bool = True
    escalas: tuple[tuple[float, float], ...] = ()
    rejeitar_af: bool = False

    def __post_init__(self) -> None:
        _validar_comum(self)
        _numero_em(self.nivel, -1e12, 1e12, "nível do disparo")
        _booleano(self.rejeitar_af, "rejeitar AF")
        if self.borda not in BORDAS_DO_DISPARO:
            raise OpcoesInvalidas(f"borda inválida: {self.borda!r} (use {', '.join(BORDAS_DO_DISPARO)})")
        _numero_em(self.histerese, 0.0, 1e12, "histerese")
        _numero_em(self.tempo_por_divisao, 0.0, 3600.0, "tempo por divisão")
        _numero_em(self.posicao_do_disparo, 0.0, 0.9, "posição do disparo")
        _booleano(self.persistencia, "persistência")
        escalas = tuple(tuple(e) for e in self.escalas) if isinstance(self.escalas, (list, tuple)) else None
        if escalas is None or any(len(e) != 2 for e in escalas):
            raise OpcoesInvalidas("as escalas são pares (unidade por divisão, offset)")
        for por_divisao, offset in escalas:
            _numero_em(por_divisao, 0.0, 1e12, "escala por divisão")
            _numero_em(offset, -1e12, 1e12, "offset")
        object.__setattr__(self, "escalas", tuple((float(a), float(b)) for a, b in escalas))

    def escala(self, posicao: int) -> tuple[float, float]:
        """A escala do traço da ``posicao`` (``(0, 0)``: a automática, sem offset)."""
        return self.escalas[posicao] if posicao < len(self.escalas) else (0.0, 0.0)

    def com_escala(self, posicao: int, por_divisao: float, offset: float) -> OpcoesDoInstrumento:
        escalas = list(self.escalas) + [(0.0, 0.0)] * max(0, posicao + 1 - len(self.escalas))
        escalas[posicao] = (float(por_divisao), float(offset))
        return self.com(escalas=tuple(escalas))


OPCOES_DO_TIPO = tipos_de_vista.OPCOES
"""A classe das opções de cada tipo de vista. As de um projeto de antes da vista de tempo ter opções (``{}``) são as
padrão."""


def _escalar_bandas(resultado: api.ResultadoBandasIEC, fator: float) -> api.ResultadoBandasIEC:
    """As bandas de ``fator · sinal``: os níveis (RMS de cada banda) multiplicados por ``|fator|``."""
    if fator == 1.0:
        return resultado
    f = abs(fator)
    b = resultado.bandas
    agregados = {nome: replace(serie, niveis=serie.niveis * f) for nome, serie in b.agregados.items()}
    return replace(resultado, bandas=replace(b, niveis=b.niveis * f, agregados=agregados))


def _sinal_do_trecho(trecho: TrechoDoTraco, progresso, cancelado):
    """O sinal do trecho para as contas lineares e o fator que falta aplicar: os códigos do ADC (sem cadeia), o
    traço transformado na hora (até 8 M amostras) ou a materialização."""
    canal = trecho.captura.canal(trecho.numero)
    a, b = trecho.inicio, trecho.fim
    if trecho.cadeia.vazia:
        return canal.amostras[a:b], canal.escala * trecho.ganho
    if trecho.n_amostras <= LIMITE_DA_CADEIA:
        return trecho.cadeia.previa(
            leitor_do_canal(trecho.captura, trecho.numero), len(canal.amostras), a, b, trecho.contexto
        ).valores, trecho.ganho
    if trecho.materializada is None:
        raise AguardandoMaterializacao()
    return trecho.materializada[a:b], trecho.ganho


def _volts_em_blocos(trecho: TrechoDoTraco, progresso, cancelado) -> api.SinalEmBlocos:
    """O traço no trecho, na unidade dele e com o ganho, lido aos pedaços; ``cancelado`` vale a cada leitura."""
    if trecho.cadeia.vazia:  # os volts de verdade (o código uint16 tem o zero em 32 768)
        sinal = api.sinal_do_canal_em_blocos(trecho.captura, trecho.numero, trecho.inicio, trecho.fim)
        fator = trecho.ganho
    else:
        sinal, fator = _sinal_do_trecho(trecho, progresso, cancelado)

    def ler(a: int, b: int) -> np.ndarray:
        if cancelado is not None and cancelado():
            raise api.Cancelado()
        return np.asarray(sinal[a:b], dtype=np.float64) * fator

    return api.SinalEmBlocos(ler, trecho.n_amostras)


def bandas_do_trecho(
    trecho: TrechoDoTraco, parametros: api.ParametrosBandasIEC, *, progresso=None, cancelado=None
) -> api.ResultadoBandasIEC:
    """As bandas IEC do traço no trecho (``api.bandas_iec``, a do ``adc_tool --bandas-iec``). Sem cadeia, em cima dos
    códigos do ADC, multiplicadas pela escala (as bandas são lineares: a média de cada janela sai antes da FFT).
    Sincronizadas, as janelas seguem a fundamental do próprio traço, nos volts do trecho: um trecho longo é lido em
    blocos (``api.SinalEmBlocos``), duas passadas para achar os ciclos e uma para as bandas."""
    if trecho.ganho == 0:
        raise api.ErroSHAN("o ganho do traço é zero")
    canal = trecho.captura.canal(trecho.numero)
    opcoes = {"progresso": progresso, "cancelado": cancelado, "ignorar": trecho.ruins_dentro}
    if parametros.sincronizar:
        volts = api.na_memoria_ou_em_blocos(_volts_em_blocos(trecho, progresso, cancelado))
        return api.bandas_iec(volts, canal.taxa_hz, parametros, **opcoes)
    sinal, fator = _sinal_do_trecho(trecho, progresso, cancelado)
    return _escalar_bandas(api.bandas_iec(sinal, canal.taxa_hz, parametros, **opcoes), fator)


def espectrograma_do_trecho(
    trecho: TrechoDoTraco, parametros: api.ParametrosEspectrograma, *, progresso=None, cancelado=None
) -> api.Espectrograma:
    """O espectrograma do traço no trecho (``api.espectrograma``, o ``adc_tool --espectrograma``). Sem cadeia, em
    cima dos códigos, subindo ``20·log10|escala|`` (com o piso do motor)."""
    if trecho.ganho == 0:
        raise api.ErroSHAN("o ganho do traço é zero")
    canal = trecho.captura.canal(trecho.numero)
    sinal, fator = _sinal_do_trecho(trecho, progresso, cancelado)
    resultado = api.espectrograma(
        sinal, canal.taxa_hz, parametros, progresso=progresso, cancelado=cancelado, ignorar=trecho.ruins_dentro
    )
    if fator == 1.0:
        return resultado
    d = 20.0 * math.log10(abs(fator))
    return replace(resultado, db=np.maximum(resultado.db + d, PISO_DO_MOTOR_DB[parametros.modo]))


def em_diferenca(desenhos: Sequence[Desenho | None]) -> list[Desenho | None]:
    """Os desenhos menos o primeiro (os níveis em dB): cada um, na grade dele, menos o primeiro interpolado nela; o
    primeiro vira o zero. Os bins sem os dois (fora da faixa comum, o −∞ do DC) ficam no zero; as marcas somem (os
    picos da diferença não são tons)."""
    referencia = next((d for d in desenhos if d is not None), None)
    if referencia is None:
        return list(desenhos)
    f_ref = referencia.f0 + referencia.df * np.arange(len(referencia.niveis))
    sem_marcas = Marcas((), float("nan"), ())
    saida = []
    for d in desenhos:
        if d is None:
            saida.append(None)
            continue
        if d is referencia:
            niveis = np.zeros(len(d.niveis))
        else:
            f = d.f0 + d.df * np.arange(len(d.niveis))
            ref = np.interp(f, f_ref, referencia.niveis, left=np.nan, right=np.nan)
            with np.errstate(invalid="ignore"):
                niveis = np.nan_to_num(np.asarray(d.niveis, dtype=np.float64) - ref, nan=0.0, posinf=0.0, neginf=0.0)
        saida.append(Desenho(niveis, construir(niveis)[0], sem_marcas, d.f0, d.df, d.primeiro_bin))
    return saida
