"""A cadeia de transformações de um canal (docs/gui-plan.md, 7.2): as etapas, a prévia e o processamento em blocos.

**As etapas.** Cada uma é imutável, valida os seus parâmetros na criação (:class:`EtapaInvalida`, com o motivo) e
declara a sua classe:

* :class:`Filtro` (com memória): o Butterworth de fase zero do motor (passa-baixas, passa-altas, passa-faixa,
  rejeita-faixa), o ``--filtro-passa-*`` do ``adc_tool``;
* :class:`CorrecaoSonda` (com memória): o perfil de sonda pela divisão espectral do motor; automática (o perfil que a
  captura registra para o canal) ou com um perfil escolhido;
* :class:`RemoverDC` (afim): tira a média **do canal inteiro** (e não a de cada trecho, que mudaria a cada pan),
  passada pelo ganho em DC das etapas de antes. Sem a média do canal (``ContextoDaCadeia.media``), tira a do trecho.
* as da Fase 7 (TR-05 e TR-06; docs/history/gui-progress.md, F7.1 e F7.2): :class:`Derivar` (a diferença central),
  :class:`Integrar` (com um passa-altas de primeira ordem, para o DC não acumular), :class:`RMSMovel`,
  :class:`Envoltoria` (o módulo do sinal analítico, por um FIR de Hilbert), :class:`FrequenciaInstantanea` (pelos
  cruzamentos por zero, um valor por ciclo) e :class:`Expressao` (o traço e os outros canais da captura numa conta
  segura, lida por :mod:`..expressao`). As não lineares não têm ganho em DC: um "remover o DC" depois delas tira a média
  do trecho, e avisa.

**A unidade** que cada etapa dá à saída (:meth:`Etapa.unidade`): V → V/s, V·s, Hz; :meth:`Cadeia.unidade_de`.

**O vetor inteiro é a referência.** :meth:`Cadeia.aplicar` aplica as etapas ligadas, na ordem, a um trecho inteiro,
como a CLI faz com o ``--inicio``/``--fim``: a correção de sonda e depois os filtros dão os números do ``adc_tool``.

**A prévia e os blocos.** Uma etapa com memória mistura as amostras vizinhas até uma distância, a sua **margem**: a
de um filtro sai da sua resposta ao impulso (até a soma da cauda ficar abaixo de 1e-12 da soma inteira); a da
correção de sonda, do alcance da IFFT de 1/ganho(f) (``margem_da_correcao_sonda``). :meth:`Cadeia.previa` lê
a janela pedida com a margem da cadeia de cada lado, aplica a cadeia e descarta as bordas; :meth:`Cadeia.em_blocos`
faz o mesmo bloco a bloco, para a captura inteira (sobreposição e descarte, *overlap-save*). Longe das bordas da
captura, o resultado é o do vetor inteiro: a 1e-9 relativo com os filtros; com a correção de sonda, cuja resposta ao
impulso decai devagar, abaixo de 1e-6 do valor RMS (4e-7 medidos com a sonda de teste; ``tests/dados/test_gui_cadeia.py``).
Nas bordas da captura, onde não há margem para ler, a correção estende o sinal pela reflexão ímpar das pontas
(``aplicar_correcao_sonda``): sem o pico da FFT circular, que emendava o fim no começo.
"""

from __future__ import annotations

from ..erros import Cancelado
from ._avisos import Aviso
from ._avisos import capturar_avisos
from ._etapa import ContextoDaCadeia
from ._etapa import Etapa
from ._etapa import EtapaInvalida
from ._etapas import CorrecaoSonda
from ._etapas import Derivar
from ._etapas import Filtro
from ._etapas import Integrar
from ._etapas import RemoverDC
from ._etapas_nao_lineares import Envoltoria
from ._etapas_nao_lineares import Expressao
from ._etapas_nao_lineares import FrequenciaInstantanea
from ._etapas_nao_lineares import RMSMovel
from collections.abc import Callable
from collections.abc import Iterator
from collections.abc import Sequence
from dataclasses import dataclass
import math
import numpy as np

BLOCO_PADRAO = 1 << 22
"""As amostras de cada bloco de :meth:`Cadeia.em_blocos` (32 MB em ``float64``), fora as margens."""
TIPOS_DE_ETAPA: dict[str, type[Etapa]] = {
    c.tipo: c
    for c in (
        Filtro,
        CorrecaoSonda,
        RemoverDC,
        Derivar,
        Integrar,
        RMSMovel,
        Envoltoria,
        FrequenciaInstantanea,
        Expressao,
    )
}


def etapa_de_dict(dados) -> Etapa:
    """A etapa de um dicionário do projeto; levanta :class:`EtapaInvalida` com o motivo."""
    if not isinstance(dados, dict):
        raise EtapaInvalida(f"uma etapa é um objeto, não {type(dados).__name__}")
    tipo = dados.get("tipo")
    classe = TIPOS_DE_ETAPA.get(str(tipo))
    if classe is None:
        raise EtapaInvalida(f"etapa desconhecida: {tipo!r} (este aplicativo conhece {', '.join(TIPOS_DE_ETAPA)})")
    campos = {f for f in classe.__dataclass_fields__ if f not in ("tipo", "classe") and not f.startswith("_")}
    desconhecidos = set(dados) - campos - {"tipo"}
    if desconhecidos:
        raise EtapaInvalida(f"campos desconhecidos na etapa {tipo}: {', '.join(sorted(desconhecidos))}")
    valores = {k: dados[k] for k in campos if k in dados}
    if "cortes" in valores and isinstance(valores["cortes"], list):
        valores["cortes"] = tuple(valores["cortes"])
    try:
        return classe(**valores)
    except TypeError as e:
        raise EtapaInvalida(f"etapa {tipo} inválida: {e}") from None


@dataclass(frozen=True)
class SinalTransformado:
    """O trecho depois da cadeia e os avisos do motor no caminho."""

    valores: np.ndarray
    avisos: tuple[Aviso, ...] = ()


@dataclass(frozen=True)
class Cadeia:
    """As etapas de um traço, na ordem em que são aplicadas."""

    etapas: tuple[Etapa, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.etapas, tuple):
            object.__setattr__(self, "etapas", tuple(self.etapas))
        for etapa in self.etapas:
            if not isinstance(etapa, Etapa):
                raise EtapaInvalida(f"a cadeia só aceita etapas, não {etapa!r}")

    @property
    def ligadas(self) -> tuple[Etapa, ...]:
        return tuple(e for e in self.etapas if e.ligada)

    @property
    def vazia(self) -> bool:
        """Nenhuma etapa ligada: o traço é o canal como ele é."""
        return not self.ligadas

    @property
    def tem_memoria(self) -> bool:
        return any(e.classe == "memoria" for e in self.ligadas)

    def validar(self, contexto: ContextoDaCadeia) -> None:
        for etapa in self.ligadas:
            etapa.validar(contexto)

    def margem(self, contexto: ContextoDaCadeia) -> int:
        """A margem da cadeia: a soma das margens das etapas ligadas (cada uma precisa da sua entrada já acomodada)."""
        return sum(e.margem(contexto) for e in self.ligadas)

    def aplicar(self, sinal, contexto: ContextoDaCadeia, inicio: int | None = None) -> SinalTransformado:
        """As etapas ligadas sobre o trecho inteiro, em ``float64``; ``inicio`` é a posição de ``sinal[0]`` no canal
        (a expressão com outros canais precisa dela). Levanta ``ErroSHAN`` se uma etapa não serve para o canal
        (um corte acima da Nyquist, um perfil que falta)."""
        x = np.asarray(sinal, dtype=np.float64)
        media = contexto.media
        nao_linear = None  # a primeira etapa sem ganho em DC (a média do canal se perde nela)
        with capturar_avisos() as avisos:
            for etapa in self.ligadas:
                etapa.validar(contexto)
                if isinstance(etapa, RemoverDC) and nao_linear is not None:
                    avisos.append(
                        Aviso(
                            "aviso",
                            f"o −DC depois de {nao_linear} tira a média do trecho, e não a "
                            "do canal inteiro: ela muda com o trecho",
                        )
                    )
                x = etapa.aplicar_em(x, contexto, media, inicio)
                ganho = etapa.ganho_dc(contexto)
                if not math.isfinite(ganho) and nao_linear is None:
                    nao_linear = etapa.resumo()
                media = None if media is None or not math.isfinite(ganho) else media * ganho
                texto = etapa.aviso(contexto)
                if texto:
                    avisos.append(Aviso("aviso", texto))
        return SinalTransformado(x, tuple(avisos))

    def unidade_de(self, entrada: str) -> str:
        """A unidade na saída da cadeia, dada a do canal."""
        for etapa in self.ligadas:
            entrada = etapa.unidade(entrada)
        return entrada

    def previa(
        self, ler: Callable[[int, int], np.ndarray], n_total: int, inicio: int, fim: int, contexto: ContextoDaCadeia
    ) -> SinalTransformado:
        """As amostras ``[inicio, fim)`` depois da cadeia, lendo só a janela com a margem de cada lado:
        ``ler(a, b)`` dá as amostras ``[a, b)`` do canal, na unidade física."""
        if not 0 <= inicio <= fim <= n_total:
            raise ValueError(f"janela fora do sinal: [{inicio}, {fim}) em {n_total} amostras")
        m = self.margem(contexto)
        a, b = max(0, inicio - m), min(n_total, fim + m)
        r = self.aplicar(ler(a, b), contexto, a)
        return SinalTransformado(r.valores[inicio - a : fim - a], r.avisos)

    def em_blocos(
        self,
        ler: Callable[[int, int], np.ndarray],
        n_total: int,
        contexto: ContextoDaCadeia,
        *,
        bloco: int = BLOCO_PADRAO,
        progresso: Callable[[float], None] | None = None,
        cancelado: Callable[[], bool] | None = None,
    ) -> Iterator[tuple[int, np.ndarray]]:
        """O sinal inteiro depois da cadeia, bloco a bloco: ``(início, valores)`` de ``bloco`` amostras (o último,
        o que sobrar), cada um lido com a margem da cadeia e com as bordas descartadas. ``cancelado()`` é conferido
        antes de cada bloco (cancelado, levanta ``Cancelado``)."""
        if bloco < 1:
            raise ValueError(f"o bloco precisa de pelo menos 1 amostra (recebido {bloco})")
        self.validar(contexto)
        for inicio in range(0, n_total, bloco):
            if cancelado is not None and cancelado():
                raise Cancelado()
            fim = min(n_total, inicio + bloco)
            yield inicio, self.previa(ler, n_total, inicio, fim, contexto).valores
            if progresso is not None:
                progresso(fim / n_total)

    def resumo(self) -> str:
        """O resumo do chip: as etapas ligadas, na ordem (``sonda · PA 2 kHz · −DC``)."""
        return " · ".join(e.resumo() for e in self.ligadas)

    def para_lista(self) -> list[dict]:
        return [e.para_dict() for e in self.etapas]

    @classmethod
    def de_lista(cls, dados: Sequence) -> Cadeia:
        if not isinstance(dados, (list, tuple)):
            raise EtapaInvalida(f"as etapas são uma lista, não {type(dados).__name__}")
        return cls(tuple(etapa_de_dict(d) for d in dados))
