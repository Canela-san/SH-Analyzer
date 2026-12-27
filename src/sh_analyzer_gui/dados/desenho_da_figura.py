"""A página de uma figura: desenhar os painéis com o Matplotlib e a redução exata às colunas de pixel (o m4
e a memória das reduções). Os desenhistas de cada tipo de painel, o estilo, os planos, os eixos, as legendas e
as anotações estão em ``dados/desenho/`` (EST-04 do docs/master-plan.md: nenhum com mais de 400 linhas), e
este módulo os reexporta. O Matplotlib é importado dentro das funções que o usam: importar a área das Figuras
não o carrega (a partida da janela).

A visão geral do desenho está em ``dados/desenho/__init__.py``."""

from __future__ import annotations

import threading
import weakref
from collections import OrderedDict
from collections.abc import Callable, Mapping
from typing import Any

import numpy as np
from supraharmonicos.api import Cancelado

from .desenho import aquecimento
from .desenho.anotacoes import girar_as_formas
from .desenho.aparencia import encher, encher_o_log
from .desenho.base import (  # noqa: F401 (reexportados)
    COLUNAS_POR_PIXEL,
    DPI_DO_LEIAUTE,
    FAMILIAS_DO_MATPLOTLIB,
    GRANDEZAS_EM_INGLES,
    LUGARES_DA_LEGENDA,
    PASTA_DAS_FONTES,
    TEXTOS,
    _Curva,
)
from .desenho.colhidos import (  # noqa: F401 (reexportados)
    DadosDaFigura,
    SerieDoEspectro,
    SerieDoTempo,
    colher,
    vista_do_painel,
)
from .desenho.eixos import (  # noqa: F401 (reexportados)
    _desenhar_a_imagem,
    _eixos_das_faixas,
    _eixos_do_plano,
    _eixos_soltos,
    _folgas,
    _so_os_de_fora,
)
from .desenho.espectro import (  # noqa: F401 (reexportados)
    _desenhar_o_espectro,
)
from .desenho.estilo import (  # noqa: F401 (reexportados)
    _aviso_no_eixo,
    _grade_secundaria,
    _seguro,
    erro_no_texto,
    latex_instalado,
    para_o_latex,
    parametros_do_estilo,
    registrar_as_fontes,
)
from .desenho.generico import (  # noqa: F401 (reexportados)
    _desenhar_o_generico,
    desenhar_barras_de_erro,
)
from .desenho.legendas import (  # noqa: F401 (reexportados)
    _assentar_as_legendas,
    _assentar_as_legendas_livres,
    _deslocar_os_textos,
    _estilizar_os_textos,
    _legenda_unica,
    deslocar_o_texto,
    textos_deslocaveis,
    titulo_do_eixo,
)
from .desenho.montagem import Montagem
from .desenho.objetos import contexto_da_figura, ordenar_as_camadas, por_o_fundo, por_os_objetos
from .desenho.pagina import (  # noqa: F401 (reexportados)
    TRAVA_DO_MATPLOTLIB,
    EixosDoPainel,
    PaginaDesenhada,
    no_estilo,
)
from .desenho.planos import (  # noqa: F401 (reexportados)
    _compartilhar,
    _plano,
    extremos,
    pontos,
)
from .desenho.reducao import (  # noqa: F401 (reexportados)
    _argextremos,
    _colunas_e_janela,
    _envoltoria_nas_colunas,
    _Leitura,
)
from .desenho.tempo import (  # noqa: F401 (reexportados)
    _desenhar_o_tempo,
)
from .espectros import envoltoria_log
from .figura import Figura
from .piramide import Piramide
from .projeto import VistaSalva

LOTE_DO_M4 = 1 << 23  # amostras lidas de uma vez na redução exata (~64 MB em float64)


def m4(
    valores: np.ndarray,
    bordas: np.ndarray,
    *,
    piramide: Piramide | None = None,
    ler: Callable[[int], None] | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """O M4 das colunas ``[bordas[c], bordas[c + 1])`` (posições em ``valores``): as posições (em ordem, sem repetir)
    da primeira, da mínima, da máxima e da última amostra de cada coluna, e os valores delas. Com ``piramide``, a
    mínima e a máxima vêm da envoltória dela, no meio da coluna (a prévia: sem ler as amostras do meio). ``ler(n)``
    sai depois de cada lote lido (o progresso; ele pode interromper levantando uma exceção)."""
    bordas = np.asarray(bordas, dtype=np.int64)
    bordas = bordas[np.concatenate([[True], bordas[1:] > bordas[:-1]])]
    if len(bordas) < 2:
        return np.zeros(0), np.zeros(0)
    primeiros, ultimos = bordas[:-1], bordas[1:] - 1
    if piramide is not None:
        mn, mx = _envoltoria_nas_colunas(piramide, valores, bordas)
        meio = (primeiros + ultimos) / 2.0
        posicoes = np.stack([primeiros, meio - 0.25, meio + 0.25, ultimos], axis=1).astype(np.float64)
        saida = np.stack(
            [np.asarray(valores[primeiros], np.float64), mn, mx, np.asarray(valores[ultimos], np.float64)], axis=1
        )
        largas = (ultimos - primeiros) >= 3  # as de 1 a 3 amostras saem com elas mesmas, sem o meio
        estreitas = np.flatnonzero(~largas)
        posicoes, saida = posicoes[largas].ravel(), saida[largas].ravel()
        if len(estreitas):
            soltas = np.concatenate([np.arange(primeiros[c], ultimos[c] + 1) for c in estreitas]).astype(np.float64)
            posicoes = np.concatenate([posicoes, soltas])
            saida = np.concatenate([saida, np.asarray(valores[soltas.astype(np.int64)], np.float64)])
            ordem = np.argsort(posicoes, kind="stable")
            posicoes, saida = posicoes[ordem], saida[ordem]
        return posicoes, saida
    i_min, i_max = _argextremos(valores, bordas, LOTE_DO_M4, ler)
    indices = np.sort(np.stack([primeiros, i_min, i_max, ultimos], axis=1), axis=1)
    distintos = np.ones(indices.shape, dtype=bool)
    distintos[:, 1:] = indices[:, 1:] != indices[:, :-1]
    indices = indices[distintos]
    return indices.astype(np.float64), np.asarray(valores[indices], np.float64)


def desenhar(
    figura: Figura,
    vistas: Mapping[str, VistaSalva],
    dados: DadosDaFigura,
    *,
    dpi: float = 300.0,
    exato: bool = True,
    todos_os_pontos: bool = False,
    suavizar: bool = True,
    progresso: Callable[[float], None] | None = None,
    cancelado: Callable[[], bool] | None = None,
    pixels_inteiros: bool = False,
) -> PaginaDesenhada:
    """A página desenhada (:func:`_desenhar`). Com o LaTeX de verdade pedido: sem ele instalado, ou com um texto que
    ele recusa, a página sai pelo mathtext, com o aviso (:attr:`PaginaDesenhada.aviso_do_latex`)."""
    opcoes: dict[str, Any] = {
        "dpi": dpi,
        "exato": exato,
        "todos_os_pontos": todos_os_pontos,
        "suavizar": suavizar,
        "progresso": progresso,
        "cancelado": cancelado,
        "pixels_inteiros": pixels_inteiros,
    }
    if not figura.estilo.latex:
        return _desenhar(figura, vistas, dados, latex=False, **opcoes)
    falta = latex_instalado()
    if falta is None:
        try:
            pagina = _desenhar(figura, vistas, dados, latex=True, **opcoes)
            with no_estilo(pagina.rc):
                pagina.mpl.canvas.draw()  # o dvipng de cada texto (a prévia e o PNG rasterizam)
            return pagina
        except Cancelado:
            raise
        except Exception as erro:  # noqa: BLE001 - o LaTeX recusa de muitos jeitos (RuntimeError, OSError...)
            aviso = f"o LaTeX recusou um texto da figura ({_primeira_linha(erro)}); ela saiu pelo mathtext"
    else:
        aviso = f"o LaTeX não está instalado (falta: {falta}); a figura saiu pelo mathtext"
    pagina = _desenhar(figura, vistas, dados, latex=False, **opcoes)
    pagina.aviso_do_latex = aviso
    return pagina


def _primeira_linha(erro: Exception) -> str:
    """A linha do erro do LaTeX que diz o que houve (a que começa com ``!``), ou a primeira."""
    linhas = [linha.strip() for linha in str(erro).splitlines() if linha.strip()]
    marcada = next((linha for linha in linhas if linha.startswith("!")), None)
    return (marcada or (linhas[0] if linhas else type(erro).__name__))[:160]


def _desenhar(
    figura: Figura,
    vistas: Mapping[str, VistaSalva],
    dados: DadosDaFigura,
    *,
    latex: bool,
    dpi: float,
    exato: bool,
    todos_os_pontos: bool,
    suavizar: bool,
    progresso: Callable[[float], None] | None,
    cancelado: Callable[[], bool] | None,
    pixels_inteiros: bool,
) -> PaginaDesenhada:
    """A figura no tamanho da página (``figura.largura_mm`` × ``figura.altura_mm``) e em ``dpi`` (o da exportação,
    ou o da tela na prévia). ``suavizar=False`` desliga o antisserrilhado das curvas (o teste de fidelidade).

    O leiaute é achado em no máximo :data:`DPI_DO_LEIAUTE` (ele é em polegadas: não depende do dpi), e só a redução
    usa o ``dpi``: um pôster A0 a 1 200 dpi não aloca a página inteira em pixels para isso. ``progresso(fração)`` sai
    a cada lote de amostras lido pela redução exata; ``cancelado()`` verdadeiro a interrompe (``Cancelado``).
    ``pixels_inteiros``: a página com um número inteiro de pixels em ``dpi``, o mais perto do tamanho do modelo (as
    imagens: o Matplotlib truncaria 519,7 px em 519)."""
    aquecimento.garantir()  # o Matplotlib sob demanda (EST-04), sem duas threads importando ao mesmo tempo
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure as FiguraDoMatplotlib
    from matplotlib.text import Text

    rc = parametros_do_estilo(figura.estilo, latex=latex)
    textos = TEXTOS[figura.idioma]
    planos = [_plano(p, vistas, dados) for p in figura.em_ordem() if not p.oculto]
    _compartilhar(planos, figura)
    with no_estilo(rc):
        dpi_do_leiaute = min(dpi, DPI_DO_LEIAUTE)
        tamanho = (figura.largura_mm / 25.4, figura.altura_mm / 25.4)
        if pixels_inteiros:
            tamanho = ((round(tamanho[0] * dpi) + 1e-6) / dpi, (round(tamanho[1] * dpi) + 1e-6) / dpi)
        mpl = FiguraDoMatplotlib(figsize=tamanho, dpi=dpi_do_leiaute, layout=None if figura.livre else "constrained")
        canvas = FigureCanvasAgg(mpl)
        montagem = Montagem(mpl, figura, textos, suavizar)
        for plano in planos:
            montagem.por(plano)
        montagem.terminar()
        curvas, eixos_do_painel = montagem.curvas, montagem.eixos_do_painel
        primeiros = eixos_do_painel[planos[0].painel.id] if planos else []
        if figura.legenda_unica and primeiros:
            _legenda_unica(mpl, figura, [eixos_do_painel[pl.painel.id] for pl in planos])
        _assentar_as_legendas_livres(mpl)
        if latex:
            _para_o_latex(mpl.findobj(Text))
        # A segunda passada: com o leiaute feito, cada curva reduzida nas colunas dos pixels do eixo dela, no dpi
        # de saída.
        mpl.draw_without_rendering()
        # O leiaute fica o desta passada: a redução se alinha aos pixels destes eixos, e as gravações seguintes (o
        # PDF, a PNG de referência do pacote) não o refazem com as medidas de outro renderizador (o inset e as
        # linhas de ligação dele, desenhadas antes dele, ficariam com posições de gravações diferentes).
        mpl.set_layout_engine("none")
        girar_as_formas(mpl)
        # Os textos arrastados (o rótulo e os nomes dos eixos) saem do lugar depois do leiaute: o resto da página
        # não se mexe por eles.
        for plano in planos:
            _deslocar_os_textos(mpl, eixos_do_painel[plano.painel.id], plano.painel)
        fundo = por_o_fundo(mpl, figura)
        objetos = por_os_objetos(mpl, figura, contexto_da_figura(figura, eixos_do_painel, latex))
        ordenar_as_camadas(figura, eixos_do_painel, objetos)
        caixas = _as_caixas(canvas, eixos_do_painel, dpi / dpi_do_leiaute)
        mpl.set_dpi(dpi)
        leitura = _Leitura(curvas, exato=exato, todos=todos_os_pontos, progresso=progresso, cancelado=cancelado)
        for curva in curvas:
            _reduzir(curva, exato=exato, todos=todos_os_pontos, ler=leitura.leu)
        _assentar_as_legendas(mpl)
        if progresso is not None:
            progresso(1.0)
    return PaginaDesenhada(
        mpl,
        rc,
        caixas,
        [c.linha for c in curvas],
        {p.painel.id: e for p in planos if (e := _eixos_do_plano(p, figura, textos)) is not None},
        grupos=eixos_do_painel,
        celulas={p.id: (p.linha, p.coluna, p.linhas, p.colunas) for p in figura.paineis if not p.oculto},
        grade=(1, 1) if figura.livre else (figura.linhas, figura.colunas),
        objetos=objetos,
        fundo=fundo,
    )


def _para_o_latex(artistas) -> None:
    from matplotlib.text import Text

    for texto in (t for t in artistas if isinstance(t, Text)):
        texto.set_text(para_o_latex(texto.get_text()))


REDUZIDAS_GUARDADAS = 48


_REDUZIDAS: OrderedDict = OrderedDict()
"""A redução M4 de cada curva, guardada entre os desenhos (docs/gui-melhorias.md, 5.8): pelas amostras (o mesmo vetor:
uma referência fraca fica junto: a chave não se confunde com um vetor novo no mesmo endereço, e o vetor não fica vivo
por causa dela) e pelas bordas das colunas.
Mudar o estilo, um texto ou a legenda não lê as amostras de novo; o zoom, o tamanho do eixo ou o dpi, sim."""


_TRAVA_DAS_REDUZIDAS = threading.Lock()


def _as_caixas(canvas, eixos_do_painel: Mapping[str, list], escala: float) -> dict[str, tuple]:
    """A caixa de cada painel, com os textos dos eixos, em pixels do dpi de saída (o y de cima para baixo)."""
    from matplotlib.transforms import Bbox

    renderizador, altura = canvas.get_renderer(), canvas.figure.bbox.height
    caixas = {}
    for id_, eixos in eixos_do_painel.items():
        b = Bbox.union([e.get_tightbbox(renderizador) for e in eixos])
        caixas[id_] = (b.x0 * escala, (altura - b.y1) * escala, b.x1 * escala, (altura - b.y0) * escala)
    return caixas


def _reduzir(curva: _Curva, *, exato: bool, todos: bool, ler: Callable[[int], None] | None = None) -> None:
    """Os dados da linha: os pontos que pintam a janela do eixo (o M4 nas colunas dos pixels, ou todos)."""
    eixo = curva.eixo
    xa, xb = sorted(v / curva.fator_x for v in eixo.get_xlim())
    k0, k1, i0, i1 = _colunas_e_janela(curva)
    if curva.desenho_log is not None:
        x, y = envoltoria_log(curva.desenho_log, xa, xb, max(2, k1 - k0))
        encher_o_log(curva, np.asarray(x) * curva.fator_x, np.asarray(y))
        return
    if i1 <= i0:
        curva.linha.set_data([], [])
        return
    denso = i1 - i0 > 4 * (k1 - k0)
    if todos or not denso:
        posicoes = np.arange(i0, i1, dtype=np.float64)
        valores = np.asarray(curva.valores[i0:i1], np.float64)
    else:
        # As bordas das colunas: as dos meios pixels do eixo na tela, levadas ao x dos dados e daí às posições
        # (arredondadas para cima: a amostra na borda fica na coluna da direita, como a rasterização a põe).
        tela = np.column_stack([np.arange(k0, k1 + 1) / COLUNAS_POR_PIXEL, np.zeros(k1 - k0 + 1)])
        x_das_bordas = eixo.transData.inverted().transform(tela)[:, 0] / curva.fator_x
        bordas = np.ceil((x_das_bordas - curva.x0) / curva.passo)
        bordas = np.clip(np.concatenate([[i0], bordas, [i1]]), i0, i1).astype(np.int64)
        bordas = np.maximum.accumulate(bordas)
        piramide = None if exato else curva.piramide
        chave = (id(curva.valores), len(curva.valores), id(piramide), hash(bordas.tobytes()), len(bordas))
        guardada = _REDUZIDAS.get(chave)
        if guardada is not None and guardada[0]() is curva.valores and np.array_equal(guardada[1], bordas):
            _REDUZIDAS.move_to_end(chave)
            posicoes, valores = guardada[2], guardada[3]
        else:
            posicoes, valores = m4(curva.valores, bordas, piramide=piramide, ler=ler)
            try:
                referencia = weakref.ref(curva.valores)
            except TypeError:
                referencia = None
            with _TRAVA_DAS_REDUZIDAS:
                if referencia is not None:
                    _REDUZIDAS[chave] = (referencia, bordas, posicoes, valores)
                while len(_REDUZIDAS) > REDUZIDAS_GUARDADAS:
                    _REDUZIDAS.popitem(last=False)
    encher(curva, posicoes, valores, denso=denso)
