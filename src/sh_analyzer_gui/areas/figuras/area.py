"""A área Figuras (a F5.3; o F1 de docs/gui-plan.md, 10.1): à esquerda, as figuras do projeto (o + começa uma; a
seta dele, numa página escolhida, com a miniatura de cada); no centro, a página da figura escolhida, inteira na área
("caber", o padrão) ou no tamanho real; à direita, as propriedades em abas (a figura, o painel, os elementos e a
exportação).

**Uma vista vira figura com um clique** (FG-01, :meth:`AreaDeFiguras.figura_da_vista`): uma figura IEEE de uma
coluna com um painel ligado à vista. **O painel ligado acompanha a vista:** os traços, as opções e a janela que ela
mostra (a Análise avisa, ``exibicaoMudou``) refazem a página. **Congelar** guarda a cópia da vista e a janela do
momento; religar volta a acompanhar as duas. Toda edição é um passo de desfazer (``MudarFigura`` e companhia).

**A prévia é o próprio desenho da exportação** (``dados/desenho_da_figura.py``), no dpi da tela: os dados saem das
capturas na thread da interface (:func:`colher`, que só junta referências) e o Matplotlib desenha numa de trabalho;
um pedido que chega com outro desenhando espera o fim dele, e só a página mais nova aparece. Com a área escondida,
nada se desenha: o pedido fica para quando ela aparecer.
"""

from __future__ import annotations

import atexit
import json
import math
import shutil
import tempfile
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QMimeData, QPointF, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (
    QAction,
    QColor,
    QDrag,
    QGuiApplication,
    QIcon,
    QImage,
    QKeySequence,
    QPainter,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QSplitter,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from ... import idioma
from ...componentes import area_de_transferencia
from ...componentes.numeros import decimal, formatar_bytes, formatar_campo
from ...componentes.painel import EstadoVazio, TituloDoPainel
from ...componentes.paleta import normalizar
from ...componentes.toast import Toast
from ...configuracao import gravar, ler_texto
from ...dados import figura as fig
from ...dados import figura_pronta, tipos_de_vista
from ...dados.desenho.colhidos import mesmos_dados
from ...dados.desenho_da_figura import colher, pontos, vista_do_painel
from ...dados.exportar_figura import OpcoesDeExportacao, OpcoesInvalidas, em_bytes, nome_do_arquivo
from ...dados.exportar_figura import exportar as exportar_figura
from ...dados.figura import Figura, Painel
from ...dados.formas_prontas import pronta
from ...dados.pacote import empacotar as empacotar_figura
from ...dados.pagina_viva import comparar
from ...dados.perfis_de_exportacao import plano_da_exportacao
from ...dados.proveniencia import da_figura
from ...dados.verificador import Aviso, corrigir, verificar
from ...modelo.comandos import AdicionarFigura, MoverFigura, MudarAnotacoes, MudarFigura, RemoverFigura
from ...modelo.objetos import Projeto, Vista, novo_id
from ...modelo.persistencia import descrever_vista
from ...servicos.tarefas import Tarefa
from ...tema.aplicar import aparencia
from ...tema.icones import IconeDoTema
from ...tema.tokens import CLARO, cor_do_traco
from ..analise.barra_de_anotacao import amostra_de_cor
from . import edicao_na_pagina as edicao
from .barra_de_ferramentas import BarraDeFerramentas
from .barra_do_escolhido import BarraDoEscolhido
from .camadas_na_tela import Desenhista, PaginaPronta
from .conferencia import ConferenciaDaFigura
from .dados_do_projeto import DadosDoProjeto
from .editor_de_itens import EditorDeItens
from .elementos import TracoDoPainel
from .lista_de_camadas import PainelDeCamadas, camadas
from .pagina import PaginaDaFigura
from .painel_de_inserir import PainelDeInserir
from .propriedades import PropriedadesDaFigura

ESPERA_MS = 120  # junta os pedidos de desenho de uma rajada (girar a altura, o zoom da vista)
ESPERA_DA_MANTIDA_MS = 1500  # a exportação mantida espera a rajada de mudanças acabar
LARGURA_DAS_LATERAIS = 260
LADO_DA_COPIA_PX = 6000
LARGURA_DAS_PROPRIEDADES = 340


def _versao() -> str:
    """A versão do aplicativo (a que ``app.criar_aplicacao`` registra), para a proveniência."""
    return QCoreApplication.applicationVersion() or "dev"


def miniatura_da_pagina(largura_mm: float, altura_mm: float, lado: int = 32) -> QIcon:
    """A miniatura de uma página: a folha na proporção dela, com três linhas de "gráfico", na cor do tema."""
    t = aparencia().tema
    razao = QGuiApplication.primaryScreen().devicePixelRatio() if QGuiApplication.primaryScreen() else 1.0
    imagem = QPixmap(round(lado * razao), round(lado * razao))
    imagem.setDevicePixelRatio(razao)
    imagem.fill(Qt.GlobalColor.transparent)
    escala = (lado - 4) / max(largura_mm, altura_mm)
    w, h = max(4.0, largura_mm * escala), max(4.0, altura_mm * escala)
    folha = QRectF((lado - w) / 2, (lado - h) / 2, w, h)
    p = QPainter(imagem)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(t.texto2), 1.0))
    p.setBrush(QColor(t.afundada))
    p.drawRect(folha)
    p.setPen(QPen(QColor(t.acento), 1.2))
    m = min(w, h) * 0.2
    pontos = [
        QPointF(folha.left() + m + k * (w - 2 * m) / 6, folha.center().y() + (m * 0.8 if k % 2 else -m * 0.8))
        for k in range(7)
    ]
    p.drawPolyline(pontos)
    p.end()
    return QIcon(imagem)


def dpi_da_copia(f: Figura) -> float:
    """O dpi do PNG copiado: 300, ou menos numa página grande (até ~6 000 px no lado maior; 150 no mínimo)."""
    lado = max(f.largura_mm, f.altura_mm) / 25.4
    return float(max(150, min(300, math.floor(LADO_DA_COPIA_PX / lado))))


def descricao_da_pagina(f: Figura) -> str:
    """ "IEEE, 1 coluna · 2 painéis"."""
    n = len(f.paineis)
    return f"{f.pagina.nome} · {n} {'painel' if n == 1 else 'painéis'}"


TIPOS_COM_FIGURA = tipos_de_vista.COM_FIGURA  # os do registro com desenhista: o tempo, o espectro e os genéricos
DPI_MINIMO_DA_PREVIA = 48.0  # a primeira passada não desce disto (o dpi da tela dividido por 2)

CHAVE_DOS_MODELOS_DE_FIGURA = "figuras/modelos_de_figura"

LADO_DA_MINIATURA = 40
"""O lado (px) da miniatura de cada figura na lista."""


def miniatura_da_imagem(imagem: QImage, lado: int = LADO_DA_MINIATURA, razao: float = 1.0) -> QIcon:
    """A miniatura da página desenhada: na proporção dela, com a borda da folha."""
    n = max(1, round(lado * razao))
    pequena = imagem.scaled(
        n - 2, n - 2, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
    )
    pequena.setDevicePixelRatio(1.0)
    quadro = QPixmap(n, n)
    quadro.fill(Qt.GlobalColor.transparent)
    p = QPainter(quadro)
    x, y = (n - pequena.width()) // 2, (n - pequena.height()) // 2
    p.drawImage(x, y, pequena)
    p.setPen(QPen(QColor(aparencia().tema.borda), 1.0))
    p.drawRect(x, y, pequena.width() - 1, pequena.height() - 1)
    p.end()
    quadro.setDevicePixelRatio(razao)
    return QIcon(quadro)


def miniatura_do_painel(imagem: QImage, tamanho: QSize, razao: float = 1.0) -> QIcon:
    """O último desenho de um painel, encolhido, no branco da página: a miniatura da vista dele."""
    pequena = imagem.scaled(
        tamanho * razao, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation
    )
    pequena.setDevicePixelRatio(1.0)
    quadro = QPixmap(pequena.size())
    quadro.fill(QColor("#ffffff"))
    p = QPainter(quadro)
    p.drawImage(0, 0, pequena)
    p.end()
    quadro.setDevicePixelRatio(razao)
    return QIcon(quadro)


class ListaDeFiguras(QListWidget):
    """As figuras do projeto: a miniatura da última página desenhada de cada uma, e a ordem arrastando (5.7)."""

    figuraMovida = Signal(str, int)  # o id e a posição nova

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setIconSize(QSize(LADO_DA_MINIATURA, LADO_DA_MINIATURA))
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setTextElideMode(Qt.TextElideMode.ElideRight)

    def ids(self) -> list[str]:
        return [self.item(k).data(Qt.ItemDataRole.UserRole) for k in range(self.count())]

    def dropEvent(self, evento) -> None:
        antes = self.ids()
        super().dropEvent(evento)
        self.reordenou(antes)

    def reordenou(self, antes: list[str]) -> None:
        """Depois do arrasto (a lista já na ordem nova): a figura que mudou de lugar sai em ``figuraMovida``, fora do
        evento (o projeto refaz a lista, e o arrasto ainda está nela)."""
        depois = self.ids()
        if depois == antes or sorted(depois) != sorted(antes):
            return
        movida = next((i for i in depois if [x for x in antes if x != i] == [x for x in depois if x != i]), None)
        if movida is not None:
            QTimer.singleShot(0, lambda: self.figuraMovida.emit(movida, depois.index(movida)))


class PaginaDasFiguras(QWidget):
    """A aba das figuras do projeto no painel de inserir: o título com o + e a lista, ou o aviso de que não há nenhuma."""

    def __init__(self, titulo: QWidget, lista: ListaDeFiguras, vazio: QWidget):
        super().__init__()
        self.lista = lista
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(0)
        for w in (titulo, vazio):
            coluna.addWidget(w)
        coluna.addWidget(lista, 1)
        coluna.addStretch(0)

    def filtrar(self, busca: str) -> None:
        palavras = normalizar(busca).split()
        for k in range(self.lista.count()):
            item = self.lista.item(k)
            item.setHidden(not all(p in normalizar(item.text()) for p in palavras))


class AreaDeFiguras(QWidget):
    resumoMudou = Signal(str)  # a linha da barra de status
    desenhada = Signal()  # uma página nova apareceu (os testes esperam por ela)
    exportada = Signal(object)  # o caminho da figura exportada
    empacotada = Signal(object)  # o caminho do pacote reproduzível
    copiada = Signal()
    vistaPedida = Signal(str, object)  # "Ir para a vista": o id dela e o trecho do painel (ou None)
    loteExportado = Signal(object, object)  # os arquivos feitos e os que falharam ((caminho, erro))
    analisePedida = Signal()  # o "Ir para a Análise" da página vazia

    def __init__(
        self,
        analise,
        tarefas,
        materializacoes,
        vista_ativa=lambda: None,
        dialogos_de=lambda: None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setObjectName("area_figuras")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.analise, self.tarefas, self.materializacoes = analise, tarefas, materializacoes
        self.vista_ativa, self.dialogos_de = vista_ativa, dialogos_de
        self._pasta_da_exportacao: Path | None = None
        self._miniaturas_das_vistas: dict[str, QIcon] = {}  # a do último painel desenhado com cada vista
        # None só até a janela trocar o projeto, ainda na montagem: daí em diante há sempre um.
        self.projeto: Projeto = None  # pyright: ignore[reportAttributeAccessIssue]
        self.dados: DadosDoProjeto | None = None
        self.figura_id: str | None = None
        self.painel_id: str | None = None
        self._geracao = 0
        self._desenhando = None  # a tarefa em curso
        self._de_novo = False
        self._pendente = False
        self._fontes_ouvidas: set = set()
        self._mudadas: set[str] = set()  # as figuras cujo conteúdo mudou desde o último desenho
        self._ultima_vista: dict[str, Figura] = {}  # cada figura como foi desenhada pela última vez
        self._desenhista: Desenhista | None = (
            None  # a página viva do último desenho (com a thread, enquanto ela desenha)
        )
        self._assinatura: tuple | None = None  # as vistas e os dados dela
        self._dados_velhos = True  # algo que não é a figura mudou: os dados se colhem de novo
        self._na_mao: Figura | None = None  # a figura do gesto em curso, ainda fora do projeto
        self._continua = False  # a última mudança foi um ajuste contínuo (as duas passadas)
        self.passadas: list[str] = []  # "meia" ou "inteira", de cada desenho (os testes leem)
        self._caminhos: dict[str, Path] = {}  # o último arquivo exportado de cada figura (o Ctrl+E repete)
        self._pasta_do_arrasto: Path | None = None
        self.iniciar_arrasto = self._iniciar_arrasto  # os testes trocam (o QDrag espera o mouse soltar)
        self.espera_da_mantida = QTimer(self)
        self.espera_da_mantida.setSingleShot(True)
        self.espera_da_mantida.setInterval(ESPERA_DA_MANTIDA_MS)
        self.espera_da_mantida.timeout.connect(self.exportar_a_mantida)

        self.espera = QTimer(self)
        self.espera.setSingleShot(True)
        self.espera.setInterval(ESPERA_MS)
        self.espera.timeout.connect(self._desenhar)

        # A esquerda: as figuras e os modelos
        lateral = QWidget(self)
        lateral.setObjectName("lateral_figuras")
        lateral.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        lateral.setFixedWidth(LARGURA_DAS_LATERAIS)
        titulo = TituloDoPainel(self.tr("Figuras do projeto"))
        acao_nova = QAction(self.tr("Nova figura (com a vista aberta na Análise, se houver)"), self)
        IconeDoTema(acao_nova, "mais")
        acao_nova.triggered.connect(lambda: self.nova_figura())
        self.nova = titulo.adicionar_botao(acao_nova)
        self.nova.setObjectName("nova_figura")
        # Os modelos de página na seta do + (não numa lista na lateral: um clique nela trocava a página da figura
        # escolhida sem querer). A página da figura escolhida muda no campo "Modelo" da aba Figura.
        self.menu_de_modelos = QMenu(self.nova)
        self.menu_de_modelos.setObjectName("modelos_de_pagina")
        # As receitas (docs/gui-plano-v1.1.md, C.2): as figuras mais comuns num clique.
        self.menu_de_modelos.addAction(
            self.tr("Receita: o tempo e o espectro, um embaixo do outro"), lambda: self.receita_tempo_e_espectro()
        )
        self.menu_de_modelos.addAction(
            self.tr("Receita: as vistas abertas numa grade"), lambda: self.receita_das_vistas()
        )
        self.menu_de_modelos.addSeparator()
        for m in fig.MODELOS:
            a = self.menu_de_modelos.addAction(
                miniatura_da_pagina(m.largura_mm, m.altura_mm),
                self.tr("Nova figura: {} ({} mm)").format(idioma.t(m.nome), decimal(f"{m.largura_mm:g}")),
            )
            a.setData(m.id)
            a.triggered.connect(lambda _=False, i=m.id: self.nova_figura(i))
        self._do_modelo: list = []  # as ações dos modelos de figura (refeitas ao abrir)
        self.menu_de_modelos.aboutToShow.connect(self._encher_os_modelos_de_figura)
        self.nova.setMenu(self.menu_de_modelos)
        self.nova.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.nova.setFixedSize(QSize(40, 28))
        titulo.adicionar_ajuda("figuras")
        self.lista = ListaDeFiguras()
        self.lista.setObjectName("lista_de_figuras")
        self.lista.setAccessibleName(self.tr("Figuras"))
        self.lista.currentRowChanged.connect(self._lista_mudou)
        self.lista.figuraMovida.connect(self.mover_figura)
        self._miniaturas: dict[str, QIcon] = {}  # a da última página desenhada de cada figura
        # Sem figura, o estado vazio no lugar da lista, só com a altura dele (VIS-04: sem a metade vazia).
        self.sem_figuras = EstadoVazio(
            self.tr("Nenhuma figura"),
            self.tr(
                "O + cria uma, com três ciclos e o espectro da vista aberta na Análise; a aba Modelos, a partir de uma página pronta."
            ),
            icone_nome="pagina",
            compacto=True,
        )
        self.sem_figuras.setObjectName("sem_figuras")
        # O painel de inserir em cima (FIG-06) e as camadas da página embaixo, com a divisão que se arrasta.
        self.inserir = PainelDeInserir(
            PaginaDasFiguras(titulo, self.lista, self.sem_figuras), tarefas, miniatura_da_pagina
        )
        self.camadas = PainelDeCamadas()
        self.divisao = QSplitter(Qt.Orientation.Vertical)
        self.divisao.setObjectName("divisao_da_lateral")
        self.divisao.setChildrenCollapsible(False)
        self.divisao.addWidget(self.inserir)
        self.divisao.addWidget(self.camadas)
        self.divisao.setStretchFactor(0, 3)
        self.divisao.setStretchFactor(1, 2)
        self.divisao.setSizes([360, 240])
        coluna = QVBoxLayout(lateral)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.addWidget(self.divisao)

        # O centro e a direita
        self.pagina = PaginaDaFigura(self)
        self.pagina.painelClicado.connect(self.escolher_painel)
        self.pagina.painelClicado.connect(lambda _id: self.propriedades.abrir_aba("painel"))
        self.pagina.zoomMudou.connect(self._zoom_mudou)
        self.pagina.elementoEscolhido.connect(self._elemento_escolhido)
        self.pagina.elementoArrastado.connect(self.arrastar_elemento)
        self.pagina.zoomPedido.connect(self.ampliar_eixo)
        self.pagina.textoEditado.connect(self.editar_texto)
        self.pagina.menuPedido.connect(self.menu_do_elemento)
        self.pagina.vistaSolta.connect(self.soltar_vista)
        self.pagina.painelSolto.connect(self.soltar_painel)
        folha = self.pagina.folha
        folha.figuraMudada.connect(self._a_mao_mudou)
        folha.previaPedida.connect(self._previa_da_mao)
        folha.selecaoMudou.connect(self._selecao_mudou)
        self.itens = EditorDeItens(self)
        folha.formaSolta.connect(lambda id_, onde: self.itens.por_a_forma(pronta(id_), onde))
        folha.imagensSoltas.connect(self._soltaram_imagens)
        folha.ferramentaMudou.connect(self._ferramenta_mudou)
        self.ferramentas = BarraDeFerramentas(self.itens, self.pagina)
        self.pagina.lugar_das_ferramentas.addWidget(self.ferramentas, 0, Qt.AlignmentFlag.AlignHCenter)
        self.barra = BarraDoEscolhido(self)
        self._ligar_a_lateral()
        self.pagina.lupaPedida.connect(self.lupa)
        self.pagina.automaticoPedido.connect(self.limites_automaticos)
        self.pagina.novaFiguraPedida.connect(lambda: self.nova_figura())
        self.pagina.analisePedida.connect(self.analisePedida)
        # O teclado da página (docs/gui-plano-v1.1.md, C.2): duplicar e tirar o painel, copiar e colar o estilo.
        self._estilo_copiado: dict | None = None
        for tecla, texto, fazer in (
            ("Ctrl+D", self.tr("Duplicar o painel"), self.duplicar_painel),
            (
                QKeySequence.StandardKey.Delete,
                self.tr("Tirar o painel (ou esconder o elemento)"),
                self.tirar_o_escolhido,
            ),
            ("Ctrl+Shift+C", self.tr("Copiar o estilo do painel"), self.copiar_estilo),
            ("Ctrl+Shift+V", self.tr("Colar o estilo no painel"), self.colar_estilo),
        ):
            acao = QAction(texto, self.pagina)
            acao.setShortcut(QKeySequence(tecla))
            acao.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            acao.triggered.connect(lambda _=False, f=fazer: f())
            self.pagina.addAction(acao)
        self.pagina.folha.texto_para_editar = self._texto_para_editar
        self._dpi_da_previa = 96.0
        self.propriedades = PropriedadesDaFigura(self)
        self.propriedades.setFixedWidth(LARGURA_DAS_PROPRIEDADES)
        self.propriedades.paginaPedida.connect(self._escolher_a_pagina)
        self.propriedades.imagemDeFundoPedida.connect(self._por_a_imagem_de_fundo)
        self.propriedades.objeto.itens = self.propriedades.objeto.arranjo.itens = self.itens
        self.propriedades.arranjo.itens = self.itens
        self.propriedades.lugar.valorMudou.connect(
            lambda n, v: self.itens.quadro(self.tr("Mudar o painel de lugar"), True, id_=self.painel_id or "", **{n: v})
        )
        folha.paginaClicada.connect(lambda: self.propriedades.abrir_aba("figura"))
        folha.itemClicado.connect(lambda _id: self.propriedades.mostrar_o_escolhido())
        self.propriedades.mudar.connect(self._mudar)
        self.propriedades.congelarPedido.connect(self.congelar)
        self.propriedades.acrescentarPedido.connect(self.acrescentar_painel)
        self.propriedades.apagarPedido.connect(self.apagar_figura)
        self.propriedades.estiloParaTodasPedido.connect(lambda: self.aplicar_o_estilo_a_todas())
        self.propriedades.salvarModeloPedido.connect(lambda: self.salvar_modelo_de_figura())
        self.propriedades.imagemPedida.connect(lambda id_, por: self.imagem_no_painel(id_, None if por else ""))
        self.propriedades.pranchetaPedida.connect(self.compor_livre)
        self.pedir_nome = self._pedir_nome  # os testes trocam (o diálogo do sistema)
        self.propriedades.tracos_de = self.tracos_do_painel
        self.propriedades.secao_das_anotacoes.anotacoes_de = self.anotacoes_do_painel
        self.propriedades.secao_das_anotacoes.mudar_anotacoes = self.mudar_anotacoes
        self.exportacao = self.propriedades.exportacao
        self.exportacao.exportarPedido.connect(self.exportar)
        self.exportacao.exportarVariasPedido.connect(lambda saidas: self.exportar_varias(saidas))
        self.exportacao.exportarTodasPedido.connect(lambda: self.exportar_todas())
        self.exportacao.copiarPedido.connect(self.copiar)
        self.exportacao.empacotarPedido.connect(self.empacotar)
        self.exportacao.manterPedido.connect(lambda manter: self.manter_exportada(manter))
        # O vetorial num gesto: Ctrl+E exporta de novo (sem o diálogo, depois da primeira vez); Ctrl+Shift+E abre as
        # opções; a alça da barra da página arrasta o arquivo para fora.
        self.acao_exportar = QAction(self.tr("Exportar a figura de novo"), self)
        self.acao_exportar.setObjectName("exportar_a_figura_de_novo")
        self.acao_exportar.setShortcut(QKeySequence("Ctrl+E"))
        self.acao_exportar.setToolTip(
            self.tr(
                "Exportar a figura no último formato e na última pasta, sem o diálogo "
                "(Ctrl+E; a primeira vez pergunta onde)"
            )
        )
        self.acao_exportar.triggered.connect(lambda: self.exportar_de_novo())
        self.addAction(self.acao_exportar)
        self.acao_opcoes = QAction(self.tr("As opções da exportação da figura"), self)
        self.acao_opcoes.setObjectName("opcoes_da_exportacao")
        self.acao_opcoes.setShortcut(QKeySequence("Ctrl+Shift+E"))
        self.acao_opcoes.triggered.connect(self.mostrar_as_opcoes)
        self.addAction(self.acao_opcoes)
        self.pagina.botao_exportar.setToolTip(self.acao_exportar.toolTip())
        self.pagina.botao_exportar.clicked.connect(lambda: self.exportar_de_novo())
        saidas = QMenu(self.pagina.botao_exportar)
        saidas.setObjectName("menu_de_exportar")
        saidas.addAction(self.acao_opcoes)
        saidas.addSeparator()
        saidas.addAction(self.tr("Copiar como imagem"), lambda: self.copiar())
        saidas.addAction(self.tr("Exportar todas as figuras…"), lambda: self.exportar_todas())
        saidas.addAction(self.tr("Pacote reproduzível…"), self.exportacao.empacotar.click)
        self.pagina.botao_exportar.setMenu(saidas)
        self.pagina.botao_exportar.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.pagina.alca_do_arrasto.setToolTip(
            self.tr(
                "Arraste para fora do aplicativo (o gerenciador de arquivos, o "
                "Inkscape, o LibreOffice, o Overleaf): leva a figura em PDF, "
                "ou no formato vetorial escolhido na exportação"
            )
        )
        self.pagina.alca_do_arrasto.arrastoPedido.connect(self.arrastar_para_fora)
        self.exportacao.contar_pontos = self._contar_pontos
        # 5.6: a conferência embaixo da página (refeita a cada desenho inteiro, e o raster quando a exportação muda).
        self.conferencia = ConferenciaDaFigura(self)
        self.conferencia.corrigirPedido.connect(self.corrigir_aviso)
        self.conferencia.mostrarPedido.connect(self._mostrar_o_aviso)
        self.exportacao.opcoesMudaram.connect(lambda: self.espera_da_conferencia.start())
        self.espera_da_conferencia = QTimer(self)
        self.espera_da_conferencia.setSingleShot(True)
        self.espera_da_conferencia.setInterval(150)
        self.espera_da_conferencia.timeout.connect(self.reconferir)
        centro = QVBoxLayout()
        centro.setContentsMargins(0, 0, 0, 0)
        centro.setSpacing(0)
        centro.addWidget(self.pagina, 1)
        centro.addWidget(self.conferencia)

        linha = QHBoxLayout(self)
        linha.setContentsMargins(0, 0, 0, 0)
        linha.setSpacing(0)
        linha.addWidget(lateral)
        linha.addLayout(centro, 1)
        linha.addWidget(self.propriedades)

        aparencia().mudou.connect(self._tema_mudou)
        self._tema_mudou(aparencia().tema)
        analise.exibicaoMudou.connect(self._vista_mudou)
        materializacoes.mudou.connect(self._materializacao_mudou)

    def _ligar_a_lateral(self) -> None:
        inserir, itens, lista = self.inserir, self.itens, self.camadas.lista
        inserir.formas.formaEscolhida.connect(lambda f: itens.usar_a_forma(f))
        inserir.formas.formaPosta.connect(lambda f: itens.por_a_forma(f))
        inserir.vistas.vistaPosta.connect(self.por_a_vista)
        inserir.imagens.imagemPosta.connect(lambda c: itens.por_uma_imagem(c))
        inserir.imagens.abrirPedido.connect(lambda: itens.pedir_uma_imagem())
        inserir.modelos.paginaPedida.connect(lambda m: self.nova_figura(m))
        inserir.modelos.modeloPedido.connect(lambda n: self.nova_do_modelo(n))
        inserir.modelos.receitaPedida.connect(
            lambda r: self.receita_das_vistas() if r == "vistas" else self.receita_tempo_e_espectro()
        )
        inserir.abaMudou.connect(self._encher_a_aba)
        lista.escolheu.connect(self._escolheram_camadas)
        lista.mudouAOrdem.connect(itens.levar_na_ordem)
        lista.olhoClicado.connect(lambda i: itens.esconder([i]))
        lista.cadeadoClicado.connect(lambda i: itens.travar([i]))
        lista.renomeou.connect(itens.renomear)
        lista.menuPedido.connect(lambda onde: itens.abrir_o_menu(onde) if self.pagina.folha.selecao else None)
        self.camadas.ordemPedida.connect(itens.na_ordem)

    def _encher_a_aba(self, chave: str) -> None:
        """O que só se procura com a aba à vista: os arquivos das imagens e os modelos salvos."""
        if chave == "imagens":
            figuras = self.projeto.figuras if self.projeto is not None else ()
            usadas = [o.arquivo for f in figuras for o in f.objetos if o.arquivo]
            usadas += [p.imagem for f in figuras for p in f.paineis if p.imagem]
            self.inserir.imagens.mostrar(usadas)
        elif chave == "modelos":
            self.inserir.modelos.mostrar(self.modelos_de_figura())

    def _soltaram_imagens(self, caminhos: list[str], onde: tuple[float, float]) -> None:
        for k, caminho in enumerate(caminhos):  # várias de uma vez: uma ao lado da outra, em escada
            self.itens.por_uma_imagem(Path(caminho), (onde[0] + 8.0 * k, onde[1] + 8.0 * k))

    def _ferramenta_mudou(self, ferramenta) -> None:
        if ferramenta is None:
            self.inserir.formas.soltar()

    def _escolheram_camadas(self, ids: list[str]) -> None:
        """A escolha feita na lista: na página livre, os painéis também são da mão; na grade, um é o das propriedades."""
        figura = self.figura
        if figura is None:
            return
        paineis = {p.id for p in figura.paineis}
        if not figura.livre and (na_grade := [i for i in ids if i in paineis]):
            self.escolher_painel(na_grade[-1])
            self.propriedades.abrir_aba("painel")
            ids = [i for i in ids if i not in paineis]
        self.pagina.folha.mao.escolher(ids)

    def _mostrar_as_camadas(self) -> None:
        figura = self.figura
        self.camadas.setVisible(figura is not None)
        if figura is None:
            return
        self.camadas.mostrar(camadas(figura, self._nome_do_painel, self._icone_do_painel), self._camadas_escolhidas())

    def _camadas_escolhidas(self) -> list[str]:
        """As da mão ou, na grade, o painel das propriedades."""
        figura, selecao = self.figura, self.pagina.folha.selecao
        if selecao or figura is None or figura.livre or self.painel_id is None:
            return selecao
        return [self.painel_id]

    def _vista_do_painel(self, painel) -> tuple[str, str]:
        """O nome e o tipo da vista de um painel (da congelada, a cópia dela)."""
        if painel.congelado is not None:
            return painel.congelado.nome, painel.congelado.tipo
        vista = next((v for v in self.projeto.vistas if v.id == painel.vista), None)
        return (vista.nome, vista.tipo) if vista is not None else ("", "")

    def _nome_do_painel(self, painel) -> str:
        """ "(a) Tensão e corrente"."""
        rotulo = self._aberta.rotulos()[painel.id]
        nome = painel.titulo or self._vista_do_painel(painel)[0]
        if not nome:
            nome = self.tr("Imagem") if painel.imagem else self.tr("Painel vazio")
        return f"{rotulo} {nome}".strip()

    def _icone_do_painel(self, painel) -> str:
        return "imagem" if painel.imagem else tipos_de_vista.ICONES.get(self._vista_do_painel(painel)[1], "onda")

    def por_a_vista(self, id_da_vista: str) -> None:
        """O duplo clique numa vista: num painel vazio da figura ou num painel novo dela; sem figura, uma figura nova."""
        figura = self.figura
        vazio = next((p for p in figura.paineis if p.vazio), None) if figura is not None else None
        if figura is None or figura.livre:
            self.soltar_vista(id_da_vista, 0.5, 0.5)
        elif vazio is not None:
            self._mudar(
                fig.trocar_painel(figura, replace(vazio, vista=id_da_vista)), self.tr("Pôr a vista na figura"), False
            )
        else:
            novo = novo_id()
            try:
                nova = fig.acrescentar_painel(figura, novo)
                painel = next(p for p in nova.paineis if p.id == novo)
                nova = fig.trocar_painel(nova, replace(painel, vista=id_da_vista))
            except fig.FiguraInvalida as erro:
                Toast.mostrar(self.window(), str(erro), "aviso")
                return
            self.painel_id = novo
            self._mudar(nova, self.tr("Pôr a vista na figura"), False)

    def _tema_mudou(self, tema) -> None:
        if isValid(self):
            ids = {m.id for m in fig.MODELOS}
            for a in self.menu_de_modelos.actions():
                if a.data() in ids:  # os modelos de página (os de figura não têm miniatura)
                    m = fig.modelo(a.data())
                    a.setIcon(miniatura_da_pagina(m.largura_mm, m.altura_mm))

    # ------------------------------------------------------------------ o projeto

    def acompanhar(self, projeto: Projeto) -> None:
        anterior = self.projeto
        if anterior is not None and isValid(anterior):
            for sinal, alvo in self._ligacoes(anterior):
                sinal.disconnect(alvo)
        self.projeto = projeto
        self._miniaturas.clear()
        self.dados = DadosDoProjeto(projeto, self.analise, self.materializacoes)
        self._fontes_ouvidas = set()
        self._dados_velhos, self._na_mao = True, None
        for sinal, alvo in self._ligacoes(projeto):
            sinal.connect(alvo)
        for fonte in projeto.fontes:
            self._ouvir_a_fonte(fonte)
        self.figura_id = projeto.figuras[0].id if projeto.figuras else None
        self.painel_id = None
        self._encher_as_vistas()
        self._figuras_mudaram()

    def _ligacoes(self, projeto: Projeto):
        return [
            (projeto.figurasMudaram, self._figuras_mudaram),
            (projeto.vistaEntrou, self._vistas_mudaram),
            (projeto.vistaSaiu, self._vistas_mudaram),
            (projeto.vistaMudou, self._vistas_mudaram),
            (projeto.tracoEntrou, self._tracos_mudaram),
            (projeto.tracoSaiu, self._tracos_mudaram),
            (projeto.tracoMudou, self._traco_mudou),
            (projeto.fonteEntrou, self._fonte_entrou),
            (projeto.vistaMoveu, self._vistas_mudaram),
        ]

    def _fonte_entrou(self, fonte, _indice: int) -> None:
        self._ouvir_a_fonte(fonte)
        self._os_dados_mudaram()

    def _ouvir_a_fonte(self, fonte) -> None:
        """A pirâmide de uma captura chega depois de abrir o projeto: a página se refaz com ela."""
        if fonte not in self._fontes_ouvidas:
            self._fontes_ouvidas.add(fonte)
            fonte.piramidesProntas.connect(lambda *_a: self._os_dados_mudaram())

    @property
    def _dados(self) -> DadosDoProjeto:
        """Os dados do projeto aberto (há sempre um quando há figura)."""
        assert self.dados is not None
        return self.dados

    @property
    def _aberta(self) -> Figura:
        """A figura aberta, para o que só existe com uma (o menu do elemento)."""
        figura = self.figura
        assert figura is not None
        return figura

    @property
    def figura(self) -> Figura | None:
        if self.projeto is None or self.figura_id is None:
            return None
        return next((f for f in self.projeto.figuras if f.id == self.figura_id), None)

    def _figuras_mudaram(self) -> None:
        figuras = self.projeto.figuras if self.projeto is not None else ()
        atual = self.figura
        ultima = self._ultima_vista.get(atual.id) if atual is not None else None
        # Ligar ou desligar a exportação mantida não muda a página: ela seria gravada duas vezes.
        if atual is not None and (ultima is None or replace(atual, mantida=None) != replace(ultima, mantida=None)):
            self._mudadas.add(atual.id)
        if self.figura_id not in {f.id for f in figuras}:
            self.figura_id = figuras[0].id if figuras else None
        if self._na_mao is not None and self._na_mao.id != self.figura_id:
            self._na_mao = None  # o gesto era na figura que deixou de ser a escolhida
        figura = self.figura
        if figura is not None and self.painel_id not in {p.id for p in figura.paineis}:
            self.painel_id = figura.em_ordem()[0].id if figura.paineis else None
        self._encher_a_lista(figuras)
        self._mostrar_os_vazios()
        self._mostrar()

    def _encher_a_lista(self, figuras: Sequence[Figura]) -> None:
        """As linhas da lista de figuras: só se refazem quando uma é outra (a cada edição, a página é quem tem pressa)."""
        linhas = [(f.id, f"{f.nome}\n{descricao_da_pagina(f)}") for f in figuras]
        self.lista.blockSignals(True)
        agora = [self.lista.item(k) for k in range(self.lista.count())]
        if linhas != [(i.data(Qt.ItemDataRole.UserRole), i.text()) for i in agora]:
            self.lista.clear()
            for f, (id_, texto) in zip(figuras, linhas, strict=True):
                item = QListWidgetItem(texto)
                item.setData(Qt.ItemDataRole.UserRole, id_)
                item.setIcon(
                    self._miniaturas.get(id_) or miniatura_da_pagina(f.largura_mm, f.altura_mm, LADO_DA_MINIATURA)
                )
                item.setToolTip(self.tr('Arraste para mudar a ordem (a do "Exportar todas")'))
                self.lista.addItem(item)
        ids = [f.id for f in figuras]
        linha = ids.index(self.figura_id) if self.figura_id in ids else -1
        if self.lista.currentRow() != linha:
            self.lista.setCurrentRow(linha)
        self.lista.blockSignals(False)

    def _mostrar_os_vazios(self) -> None:
        """A lista de figuras vazia dá lugar ao estado vazio dela."""
        self.lista.setVisible(self.lista.count() > 0)
        self.sem_figuras.setVisible(not self.lista.count())

    def _encher_as_vistas(self) -> None:
        """As vistas que viram painel, com a miniatura do último desenho de cada uma (ou o ícone do tipo)."""
        self.inserir.vistas.mostrar(self._vistas_de_dados(), self._miniaturas_das_vistas)

    def _vistas_mudaram(self, *_a) -> None:
        self._encher_as_vistas()
        self._dados_velhos = True
        self._mostrar()

    def _tracos_mudaram(self, vista: Vista, _traco, _posicao: int) -> None:
        if self.figura is None:
            self._mostrar_o_vazio()  # o primeiro gráfico: a página vazia oferece a figura
        if self._usa(vista.id):
            self._conteudo_mudou()

    def _traco_mudou(self, traco, _campos) -> None:
        if any(self._usa(v.id) for v in self.projeto.vistas if traco in v.tracos):
            self._conteudo_mudou()

    def _vista_mudou(self, vista: Vista) -> None:
        if self._usa(vista.id):
            self._conteudo_mudou()

    def _materializacao_mudou(self, estado) -> None:
        if self.dados is not None and self.dados.esperando and estado.pronta is not None:
            self._conteudo_mudou()

    def _conteudo_mudou(self) -> None:
        """O que a figura escolhida mostra mudou (não só o zoom ou a escolha): a exportação mantida se refaz depois do
        próximo desenho."""
        if self.figura_id is not None:
            self._mudadas.add(self.figura_id)
        self._os_dados_mudaram()

    def _os_dados_mudaram(self) -> None:
        """Os números, os traços ou o nome de uma vista podem ser outros: o próximo desenho colhe tudo de novo."""
        self._dados_velhos = True
        self.pedir_desenho()

    def _usa(self, id_da_vista: str | None) -> bool:
        """Se a figura escolhida tem um painel ligado à vista (o congelado não muda com ela)."""
        figura = self.figura
        return figura is not None and id_da_vista in figura.vistas_ligadas()

    # ------------------------------------------------------------------ mostrar

    def _mostrar(self) -> None:
        figura = self.figura
        vistas = [(v.id, v.nome, v.tipo) for v in self._vistas_de_dados()] if self.projeto is not None else []
        self.propriedades.mostrar(figura, self.painel_id, vistas)
        self.pagina.escolher(self.painel_id)
        self.pagina.folha.figura = figura
        self._mostrar_o_vazio()
        self._mostrar_as_camadas()
        self._mostrar_os_itens()
        if self.inserir.aba == "imagens":
            self._encher_a_aba("imagens")
        self.resumoMudou.emit(self.resumo())
        self.pedir_desenho()

    def tem_graficos(self) -> bool:
        """Se alguma vista do projeto que vira painel tem um traço (o que a figura sem dados não tem)."""
        return self.projeto is not None and any(v.tracos for v in self._vistas_de_dados())

    def _mostrar_o_vazio(self) -> None:
        """Sem figura, a página dá o passo seguinte (plotar na Análise, ou a figura nova); a conferência some."""
        sem_figura = self.figura is None
        self.pagina.mostrar_vazio(sem_figura, self.tem_graficos())
        self.conferencia.setVisible(not sem_figura)

    def resumo(self) -> str:
        """A linha da barra de status: "Afundamento · 88 × 66 mm · 2 painéis · ligada a «V e I»"."""
        figura = self.figura
        if figura is None:
            return self.tr("Nenhuma figura")
        tamanho = f"{formatar_campo(figura.largura_mm, 'g')} × {formatar_campo(figura.altura_mm, 'g')} mm"
        n = len(figura.paineis)
        partes = [figura.nome, tamanho, self.tr("{} painel").format(n) if n == 1 else self.tr("{} painéis").format(n)]
        nomes = [v.nome for v in self.projeto.vistas if v.id in figura.vistas_ligadas()]
        if nomes:
            partes.append(self.tr("ligada a {}").format(", ".join(f"“{n}”" for n in nomes)))
        if any(p.congelado is not None for p in figura.paineis):
            partes.append(self.tr("com painel congelado"))
        return " · ".join(partes)

    def escolher_figura(self, id_: str) -> None:
        if id_ != self.figura_id:
            self.figura_id, self.painel_id = id_, None
            self._figuras_mudaram()

    def escolher_painel(self, id_: str) -> None:
        if id_ != self.painel_id:
            self.painel_id = id_
            self.propriedades.mostrar(self.figura, id_, [(v.id, v.nome, v.tipo) for v in self._vistas_de_dados()])
            self.pagina.escolher(id_)
            self.camadas.escolher(self._camadas_escolhidas())

    def _lista_mudou(self, linha: int) -> None:
        item = self.lista.item(linha)
        if item is not None:
            self.escolher_figura(item.data(Qt.ItemDataRole.UserRole))

    # ------------------------------------------------------------------ editar

    def _empilhar(self, comando) -> None:
        self.projeto.pilha.push(comando)

    def _mudar(self, nova: Figura, texto: str, juntar: bool) -> None:
        self._continua = (
            juntar and not self.pagina.folha.selecao
        )  # um ajuste contínuo (girar um número, arrastar): a prévia em duas passadas
        self._empilhar(MudarFigura(self.projeto, nova, texto, juntar=juntar))

    def figura_da_vista(self, vista: Vista, id_do_modelo: str = "ieee_1") -> Figura:
        """FG-01: a vista vira uma figura (de uma coluna da IEEE, um painel ligado a ela), que fica escolhida."""
        figura = fig.nova(novo_id(), vista.nome, id_do_modelo, vista=vista.id, id_do_painel=novo_id())
        figura = self._com_a_grade_da(vista, figura)
        self._empilhar(AdicionarFigura(self.projeto, figura))
        self.escolher_figura(figura.id)
        return figura

    def _com_a_grade_da(self, vista: Vista, figura: Figura) -> Figura:
        """A figura herda a grade de leitura da vista."""
        grade = self.analise.grade_da_vista(vista) if self.analise is not None else 0
        if not grade:
            return figura
        return figura.com(estilo=replace(figura.estilo, grade=True, grade_secundaria=grade == 2))

    # ------------------------------------------------------------------ reaproveitar o estilo (5.4)

    def aplicar_o_estilo_a_todas(self) -> int:
        """O estilo da figura escolhida nas outras do projeto, num passo de desfazer; devolve quantas mudaram."""
        figura = self.figura
        if figura is None or self.projeto is None:
            return 0
        outras = [f for f in self.projeto.figuras if f.id != figura.id and f.estilo != figura.estilo]
        if not outras:
            Toast.mostrar(self.window(), self.tr("As outras figuras já têm este estilo."), "info")
            return 0
        pilha = self.projeto.pilha
        pilha.beginMacro(self.tr("Aplicar o estilo de {} a todas as figuras").format(figura.nome))
        try:
            for f in outras:
                pilha.push(MudarFigura(self.projeto, f.com(estilo=figura.estilo), self.tr("Aplicar o estilo")))
        finally:
            pilha.endMacro()
        Toast.mostrar(self.window(), self.tr("O estilo foi para {} figuras.").format(len(outras)), "sucesso")
        return len(outras)

    def modelos_de_figura(self) -> list[tuple[str, Figura]]:
        try:
            return fig.modelos_de_figura_de_json(json.loads(ler_texto(CHAVE_DOS_MODELOS_DE_FIGURA, "") or "[]"))
        except ValueError:
            return []

    def _gravar_os_modelos(self, modelos: list[tuple[str, Figura]]) -> None:
        gravar(CHAVE_DOS_MODELOS_DE_FIGURA, json.dumps(fig.modelos_de_figura_para_json(modelos), ensure_ascii=False))

    def salvar_modelo_de_figura(self, nome: str | None = None) -> str | None:
        """A figura escolhida (sem os dados) como modelo de figura, com um nome (o de mesmo nome é trocado)."""
        figura = self.figura
        if figura is None:
            return None
        if nome is None:
            nome = self.pedir_nome(self.tr("Salvar o modelo de figura"), self.tr("O nome do modelo:"), figura.nome)
        if not nome or not nome.strip():
            return None
        nome = nome.strip()
        modelos = [(n, m) for n, m in self.modelos_de_figura() if n != nome] + [(nome, fig.modelo_de_figura(figura))]
        self._gravar_os_modelos(modelos)
        Toast.mostrar(
            self.window(), self.tr("Modelo de figura “{}” salvo: o + das figuras o oferece.").format(nome), "sucesso"
        )
        return nome

    def apagar_modelo_de_figura(self, nome: str) -> None:
        self._gravar_os_modelos([(n, m) for n, m in self.modelos_de_figura() if n != nome])

    def nova_do_modelo(self, nome: str) -> Figura | None:
        """Uma figura nova do modelo ``nome``, com a vista aberta na Análise (se houver) no primeiro painel."""
        modelo = next((m for n, m in self.modelos_de_figura() if n == nome), None)
        if modelo is None or self.projeto is None:
            return None
        vista = self.vista_ativa()
        ligada = vista.id if vista is not None and vista.tipo in TIPOS_COM_FIGURA else None
        titulo = (
            vista.nome if vista is not None and ligada else self.tr("Figura {}").format(len(self.projeto.figuras) + 1)
        )
        figura = fig.figura_do_modelo(modelo, novo_id(), titulo, novo_id, ligada)
        self._empilhar(AdicionarFigura(self.projeto, figura))
        self.escolher_figura(figura.id)
        return figura

    def _encher_os_modelos_de_figura(self) -> None:
        for acao in self._do_modelo:
            self.menu_de_modelos.removeAction(acao)
        self._do_modelo = []
        modelos = self.modelos_de_figura()
        if modelos:
            self._do_modelo.append(self.menu_de_modelos.addSeparator())
        for nome, _m in modelos:
            a = self.menu_de_modelos.addAction(self.tr("Nova figura do modelo “{}”").format(nome))
            a.triggered.connect(lambda _=False, n=nome: self.nova_do_modelo(n))
            self._do_modelo.append(a)
        if modelos:
            apagar = QMenu(self.tr("Apagar um modelo de figura"), self.menu_de_modelos)
            for nome, _m in modelos:
                apagar.addAction(nome, lambda n=nome: self.apagar_modelo_de_figura(n))
            self._do_modelo.append(self.menu_de_modelos.addMenu(apagar))

    def _pedir_nome(self, titulo: str, rotulo: str, texto: str) -> str | None:
        valor, ok = QInputDialog.getText(self.window(), titulo, rotulo, QLineEdit.EchoMode.Normal, texto)
        return valor if ok else None

    def pedir_o_arquivo_da_imagem(self) -> Path | None:
        """O diálogo de abrir uma imagem, na pasta do projeto."""
        dialogos = self.dialogos_de()
        if not dialogos:
            return None
        inicio = self.projeto.caminho.parent if self.projeto is not None and self.projeto.caminho else Path.home()
        filtro = self.tr("Imagens (*.png *.jpg *.jpeg *.tif *.tiff)")
        escolhido = dialogos.abrir_arquivo(self.tr("A imagem da figura"), filtro, str(inicio))
        return Path(escolhido) if escolhido is not None else None

    def imagem_no_painel(self, id_do_painel: str, caminho: Path | str | None = None) -> None:
        """O painel de imagem (5.5): ``caminho`` (``None``: pergunta o arquivo; ``""``: tira a imagem)."""
        figura = self.figura
        painel = next((p for p in figura.paineis if p.id == id_do_painel), None) if figura is not None else None
        if figura is None or painel is None:
            return
        if caminho is None:
            caminho = self.pedir_o_arquivo_da_imagem()
            if caminho is None:
                return
        novo = (
            replace(
                painel,
                imagem=str(caminho),
                vista=None,
                congelado=None,
                limites_x=None,
                limites_y=None,
                tracos=(),
                inset=None,
            )
            if caminho
            else replace(painel, imagem="")
        )
        self._mudar(
            fig.trocar_painel(figura, novo),
            self.tr("Pôr uma imagem no painel") if caminho else self.tr("Tirar a imagem do painel"),
            False,
        )

    def _vistas_de_dados(self) -> list:
        """As vistas que viram painel (a dos perfis de sonda ainda não: o desenho da figura não faz o Bode)."""
        return [v for v in self.projeto.vistas if v.tipo in TIPOS_COM_FIGURA]

    def nova_figura(self, id_do_modelo: str = "ieee_1") -> Figura:
        """O + da lista: com uma vista de tempo aberta na Análise (ou o espectro de uma), três ciclos dela e o espectro
        (FIG-07); com outra, a figura dela; sem nenhuma, uma figura com o painel vazio."""
        vista = self.vista_ativa()
        tempo = self._tempo_de(vista) if vista is not None else None
        if tempo is not None and tempo.tracos:
            return self._figura_pronta(tempo, id_do_modelo, vista if vista is not tempo else None)
        if vista is not None and vista.tipo in TIPOS_COM_FIGURA:
            return self.figura_da_vista(vista, id_do_modelo)
        n = len(self.projeto.figuras) + 1
        figura = fig.nova(novo_id(), self.tr("Figura {}").format(n), id_do_modelo, id_do_painel=novo_id())
        self._empilhar(AdicionarFigura(self.projeto, figura))
        self.escolher_figura(figura.id)
        return figura

    # ------------------------------------------------------------------ as receitas (C.2)

    def _nova_com_paineis(self, nome: str, vistas: list[Vista], colunas: int = 1) -> Figura:
        """Uma figura com um painel por vista, em ``colunas`` colunas, a página alta o bastante para as linhas."""
        n = len(vistas)
        linhas = max(1, math.ceil(n / colunas))
        pagina = fig.modelo("ieee_1")
        altura = min(
            max(pagina.altura_mm, pagina.altura_mm * linhas * (0.8 if colunas == 1 else 1.0)), pagina.altura_maxima_mm
        )
        paineis = tuple(fig.Painel(novo_id(), i // colunas, i % colunas, vista=v.id) for i, v in enumerate(vistas))
        figura = fig.Figura(
            novo_id(),
            nome,
            "ieee_1",
            altura_mm=altura,
            linhas=linhas,
            colunas=colunas,
            paineis=paineis,
            eixos_x_compartilhados=colunas == 1 and n > 1 and len({v.tipo for v in vistas}) == 1,
        )
        self._empilhar(AdicionarFigura(self.projeto, figura))
        self.escolher_figura(figura.id)
        return figura

    def _tempo_de(self, vista: Vista) -> Vista | None:
        """A própria vista de tempo ou, num espectro, a que ele segue."""
        if vista.tipo == "tempo":
            return vista
        if vista.tipo != "espectro":
            return None
        de_tempo = [v for v in self.projeto.vistas if v.tipo == "tempo"]
        segue = vista.opcoes.vista_de_tempo
        return next((v for v in de_tempo if segue is None or v.id == segue), None)

    def _figura_pronta(self, tempo: Vista, id_do_modelo: str = "ieee_1", espectro: Vista | None = None) -> Figura:
        """Três ciclos da vista de ``tempo`` e o ``espectro`` dela, com os títulos. Sem um espectro no projeto, abre-se o
        de Welch na Análise (o painel o acompanha), no mesmo passo de desfazer."""
        pilha = self.projeto.pilha
        pilha.beginMacro(self.tr("Nova figura"))
        try:
            espectro = espectro or self._espectro_da(tempo)
            paineis = [(fig.Painel(novo_id(), vista=tempo.id, limites_x=self._tres_ciclos(tempo)), "tempo")]
            if espectro is not None:
                titulo = espectro.opcoes.metodo if espectro.opcoes.metodo in ("fft", "welch") else ""
                paineis.append((fig.Painel(novo_id(), vista=espectro.id), titulo))
            nome = self.tr("{} e o espectro").format(tempo.nome) if espectro is not None else tempo.nome
            figura = figura_pronta.montar(novo_id(), nome, id_do_modelo, figura_pronta.com_os_titulos(paineis))
            figura = self._com_a_grade_da(tempo, figura)
            pilha.push(AdicionarFigura(self.projeto, figura))
        finally:
            pilha.endMacro()
        self.escolher_figura(figura.id)
        return figura

    def _espectro_da(self, tempo: Vista) -> Vista | None:
        """O espectro que segue a vista de ``tempo``; sem um, o de Welch, aberto agora (a vista ativa continua a mesma)."""
        for v in self.projeto.vistas:
            if v.tipo == "espectro" and self._tempo_de(v) is tempo:
                return v
        if self.analise is None:
            return None
        self.analise.ativar_vista(tempo)
        espectro = self.analise.abrir_analise("espectro", metodo="welch")
        self.analise.ativar_vista(tempo)
        return espectro

    def _tres_ciclos(self, tempo: Vista) -> tuple[float, float] | None:
        """Os limites de três ciclos da rede, do começo do que a vista mostra (``None``: o que ela mostra)."""
        janela = self.analise.janela_da_vista(tempo) if self.analise is not None else None
        if janela is None:
            return None
        receita = tempo.tracos[0].receita
        try:
            canal = self.projeto.fonte(receita.fonte).canal(receita.canal)
        except KeyError:
            return None
        de = max(0, round((janela[0] - receita.deslocamento_s) * canal.taxa_hz))
        trecho = canal.amostras[de : de + math.ceil(figura_pronta.BUSCA_S * canal.taxa_hz) + 1]
        return figura_pronta.tres_ciclos(janela, figura_pronta.rede_do_trecho(trecho, canal.taxa_hz))

    def receita_tempo_e_espectro(self) -> Figura | None:
        """A figura pronta da vista de tempo aberta na Análise ou, com outra aberta, da primeira que tem traços."""
        if self.projeto is None:
            return None
        ativa = self.vista_ativa()
        tempo = (
            ativa
            if ativa is not None and ativa.tipo == "tempo"
            else next((v for v in self.projeto.vistas if v.tipo == "tempo" and v.tracos), None)
        )
        if tempo is None:
            Toast.mostrar(self.window(), self.tr("Plote um canal na Análise primeiro."), "aviso")
            return None
        return self._figura_pronta(tempo)

    def receita_das_vistas(self) -> Figura | None:
        """As vistas do projeto que viram figura (até seis), numa grade de uma coluna (até duas) ou de duas."""
        if self.projeto is None:
            return None
        vistas = [v for v in self.projeto.vistas if v.tipo in TIPOS_COM_FIGURA][:6]
        if not vistas:
            Toast.mostrar(self.window(), self.tr("Nenhuma vista para pôr na figura: plote um canal."), "aviso")
            return None
        n = len(self.projeto.figuras) + 1
        return self._nova_com_paineis(self.tr("Figura {}").format(n), vistas, 1 if len(vistas) <= 2 else 2)

    def acrescentar_painel(self) -> None:
        figura = self.figura
        if figura is None:
            return
        id_ = novo_id()
        try:
            nova = fig.acrescentar_painel(figura, id_)
        except fig.FiguraInvalida as erro:
            self.propriedades.acrescentar.setToolTip(str(erro))
            return
        self.painel_id = id_
        self._mudar(nova, self.tr("Pôr um painel"), False)

    def congelar(self, id_do_painel: str, congelar: bool) -> None:
        """Congela o painel (a cópia da vista e a janela que ela mostra agora) ou o religa à vista."""
        figura = self.figura
        painel = next((p for p in figura.paineis if p.id == id_do_painel), None) if figura is not None else None
        if figura is None or painel is None or (painel.congelado is not None) == congelar:
            return
        if congelar:
            viva = next((v for v in self.projeto.vistas if v.id == painel.vista), None)
            if viva is None:
                return
            novo = replace(
                painel,
                congelado=descrever_vista(viva),
                limites_x=painel.limites_x or self.analise.janela_da_vista(viva),
            )
            texto = self.tr("Congelar o painel")
        else:
            if painel.vista not in {v.id for v in self.projeto.vistas}:
                return
            novo = replace(painel, congelado=None, limites_x=None)
            texto = self.tr("Religar o painel à vista")
        self._mudar(fig.trocar_painel(figura, novo), texto, False)

    def apagar_figura(self) -> None:
        figura = self.figura
        if figura is not None:
            self._empilhar(RemoverFigura(self.projeto, figura.id))

    # ------------------------------------------------------------------ desenhar

    def pedir_desenho(self) -> None:
        """O desenho da figura como está: na hora, se só uma parte dela mudou; senão, juntando os pedidos da rajada."""
        figura = self._na_mao or self.figura
        if figura is not None and self.isVisible() and self.pagina.folha.pronta is None:
            self.pagina.definir_tamanho(figura.largura_mm, figura.altura_mm, coluna_mm=figura.pagina.largura_mm)
            self._folha_em_branco(figura)  # na hora do clique, e não depois da espera
        if self._desenhando is not None and self._na_mao is not None:
            self._de_novo = True
        elif figura is not None and self._desenhando is None and self._leve(figura):
            self.espera.stop()
            self._desenhar()
        else:
            self.espera.start()

    def _leve(self, figura: Figura) -> bool:
        """Se o desenho refaz só o que mudou: não há por que esperar a rajada acabar (o pedido que chega com outro
        desenhando já espera por ele)."""
        d = self._desenhista
        if d is None or self._dados_velhos or not self.isVisible() or d.viva.dpi != self.pagina.dpi_do_desenho():
            return False
        return comparar(d.viva.figura, figura) is not None

    def _zoom_mudou(self) -> None:
        """A página estica na hora; o desenho no dpi novo vem depois."""
        self.pagina.ajustar_ao_zoom()
        self.pedir_desenho()

    # ------------------------------------------------------------------ a mão

    def _a_mao_mudou(self, nova: Figura, texto: str, juntar: bool) -> None:
        """Um gesto terminou: um passo de desfazer."""
        self._na_mao = None
        self._mudar(nova, texto, juntar)

    def _selecao_mudou(self, ids: list[str]) -> None:
        """A escolha da mão: um painel dela é também o painel das propriedades."""
        figura = self.figura
        if figura is not None and len(ids) == 1 and any(p.id == ids[0] for p in figura.paineis):
            self.escolher_painel(ids[0])
        self.camadas.escolher(self._camadas_escolhidas())
        self._mostrar_os_itens()
        self.propriedades.mostrar_o_escolhido()

    def _mostrar_os_itens(self) -> None:
        """As propriedades dos itens da mão, com a caixa que eles têm agora."""
        mao = self.pagina.folha.mao
        self.propriedades.mostrar_os_itens(mao.itens(), mao.caixa_da_selecao())

    def _escolher_a_pagina(self) -> None:
        self.pagina.folha.mao.escolher([])
        self.pagina.folha.escolher_elemento(None)
        self.propriedades.abrir_aba("figura")

    def _por_a_imagem_de_fundo(self) -> None:
        caminho, figura = self.pedir_o_arquivo_da_imagem(), self.figura
        if caminho is not None and figura is not None:
            self._mudar(figura.com(imagem_de_fundo=str(caminho)), self.tr("Pôr uma imagem de fundo"), False)

    def _previa_da_mao(self, figura: Figura | None) -> None:
        """O gesto em curso muda o desenho de um item: a prévia acompanha, sempre com o último pedido."""
        self._na_mao = figura
        if figura is not None or (self._desenhista is not None and self._desenhando is None):
            if figura is None and self._desenhista is not None and self._desenhista.viva.figura == self.figura:
                return
            self.pedir_desenho()

    def showEvent(self, evento) -> None:
        super().showEvent(evento)
        if self._pendente:
            self.pedir_desenho()

    def _colher(self, figura: Figura):
        """As vistas como estão e os dados da figura, colhidos aqui (na thread da interface)."""
        vistas = {v.id: descrever_vista(v) for v in self.projeto.vistas}
        dados = self._dados
        dados.comecar()
        colhidos = colher(figura, vistas, dados)
        dados.terminar()
        return vistas, colhidos

    def tracos_do_painel(self, painel: Painel) -> list[TracoDoPainel]:
        """Os traços que o painel desenha, como a vista os mostra (o espectro: os da vista de tempo ligada a ele)."""
        if self.projeto is None:
            return []
        vista = vista_do_painel(painel, {v.id: descrever_vista(v) for v in self.projeto.vistas})
        if vista is None:
            return []
        if vista.tipo == "espectro":
            return (
                [TracoDoPainel(s.traco, s.nome, s.cor, s.tracejado) for s in self.dados.espectros(vista)]
                if self.dados is not None and painel.congelado is None
                else []
            )
        tracos = []
        for t in vista.tracos:
            if t.receita.visivel:
                cor, tracejado = cor_do_traco(t.receita.tinta, CLARO)
                area = t.receita.aparencia.desenho == "area"
                tracos.append(TracoDoPainel(t.id, t.receita.nome, cor, tracejado, area))
        return tracos

    def anotacoes_do_painel(self, painel: Painel) -> tuple:
        """As anotações que o painel desenha: as da vista ligada, ou as da cópia congelada."""
        if painel.congelado is not None:
            return painel.congelado.anotacoes
        vista = next((v for v in self.projeto.vistas if v.id == painel.vista), None) if self.projeto else None
        return vista.anotacoes if vista is not None else ()

    def mudar_anotacoes(self, painel: Painel, anotacoes: tuple, texto: str) -> None:
        """As anotações do painel trocadas: na vista ligada (um passo dela, que a Análise também mostra) ou na cópia
        congelada (um passo da figura)."""
        figura = self.figura
        if self.projeto is None or figura is None:
            return
        if painel.congelado is not None:
            novo = replace(painel, congelado=replace(painel.congelado, anotacoes=tuple(anotacoes)))
            self._mudar(fig.trocar_painel(figura, novo), texto, False)
            return
        vista = next((v for v in self.projeto.vistas if v.id == painel.vista), None)
        if vista is not None:
            self._empilhar(MudarAnotacoes(vista, anotacoes, texto=texto))

    # ------------------------------------------------------------------ a edição pela página (5.2)

    def _elemento_escolhido(self, e) -> None:
        """O clique num elemento da página abre a aba dele e mostra o campo (sem tirar o foco da página: as setas
        continuam movendo o escolhido)."""
        if e is None:
            return
        aba, campo = edicao.ONDE.get(e.tipo, ("painel", ""))
        self.propriedades.abrir_aba(aba)
        if e.tipo in ("entrada", "curva"):
            tracos = self.propriedades.secao_dos_tracos.traco
            k = tracos.findData(e.chave)
            if k >= 0 and k != tracos.currentIndex():
                tracos.setCurrentIndex(k)
        elif e.tipo == "anotacao":
            secao = self.propriedades.secao_das_anotacoes
            ids = [a.id for a in secao.anotacoes]
            if e.chave in ids:
                secao.lista.setCurrentRow(ids.index(e.chave))
        if campo:
            self.propriedades.mostrar_o_campo(campo)

    def _pagina_px(self) -> tuple[float, float]:
        pronta = self.pagina.folha.pronta
        return (float(pronta.largura), float(pronta.altura)) if pronta is not None else (1.0, 1.0)

    def _aplicar(self, m, juntar: bool = False) -> None:
        if m is None:
            return
        if m.figura is not None:
            self._mudar(m.figura, self.tr(m.texto), juntar)
        elif m.painel is not None:
            self.mudar_anotacoes(m.painel, m.anotacoes, self.tr(m.texto))

    def lupa(self, e, px0: float, py0: float, px1: float, py1: float) -> None:
        """O Ctrl + arrasto nos dados: o trecho vira o inset do painel (a lupa), num passo de desfazer."""
        figura = self.figura
        if figura is None:
            return
        try:
            self._aplicar(edicao.lupa(figura, e, px0, py0, px1, py1))
        except (fig.FiguraInvalida, ValueError) as erro:
            Toast.mostrar(self.window(), str(erro), "erro")

    def limites_automaticos(self, e) -> None:
        """O duplo clique nos dados: os limites do painel voltam aos da vista."""
        figura = self.figura
        if figura is not None and edicao.pode_voltar(figura, e):
            self._aplicar(edicao.como_na_vista(figura, e))

    def duplicar_painel(self) -> None:
        """O Ctrl+D: os itens escolhidos ou, na grade, o painel."""
        if self.itens.duplicar():
            return
        figura = self.figura
        if figura is None or not self.painel_id:
            return
        id_ = novo_id()
        try:
            m = edicao.duplicar_painel(figura, self.painel_id, id_)
        except fig.FiguraInvalida as erro:
            Toast.mostrar(self.window(), str(erro), "aviso")
            return
        if m is not None:
            self._aplicar(m)
            self.painel_id = id_

    def tirar_o_escolhido(self) -> None:
        """O Delete: o elemento escolhido some (se pode); sem ele, o painel escolhido sai."""
        figura = self.figura
        if figura is None or self.itens.apagar():
            return
        e = self.pagina.folha.elemento
        if e is not None and e.tipo != "eixo":
            if edicao.pode_esconder(figura, e):
                self._aplicar(edicao.esconder(figura, e, self.anotacoes_do_painel))
            return
        if self.painel_id and len(figura.paineis) > 1:
            self._aplicar(edicao.tirar_o_painel(figura, self.painel_id))

    def copiar_estilo(self) -> None:
        figura = self.figura
        painel = next((p for p in figura.paineis if p.id == self.painel_id), None) if figura is not None else None
        if painel is not None:
            self._estilo_copiado = edicao.estilo_do_painel(painel)
            Toast.mostrar(self.window(), self.tr("O estilo do painel foi copiado: Ctrl+Shift+V cola em outro."), "info")

    def colar_estilo(self) -> None:
        figura = self.figura
        if figura is not None and self.painel_id and self._estilo_copiado:
            self._aplicar(edicao.colar_estilo(figura, self.painel_id, self._estilo_copiado))

    def arrastar_elemento(self, e, dx: float, dy: float, modo: str = "mover") -> None:
        """O elemento solto depois de arrastado (ou movido pelas setas): um passo de desfazer."""
        figura = self.figura
        if figura is None:
            return
        try:
            m = edicao.arrastar(
                figura,
                e,
                dx,
                dy,
                modo,
                dpi=self._dpi_da_previa,
                pagina_px=self._pagina_px(),
                anotacoes_de=self.anotacoes_do_painel,
            )
        except (fig.FiguraInvalida, ValueError) as erro:
            Toast.mostrar(self.window(), str(erro), "erro")
            return
        self._aplicar(m)

    def ampliar_eixo(self, e, px: float, py: float, fator: float) -> None:
        figura = self.figura
        if figura is not None:
            try:
                self._aplicar(edicao.ampliar(figura, e, px, py, fator), juntar=True)
            except (fig.FiguraInvalida, ValueError):
                return

    def _texto_para_editar(self, e) -> str:
        figura = self.figura
        return edicao.texto_para_editar(figura, e, self.anotacoes_do_painel) if figura is not None else e.texto

    def editar_texto(self, e, texto: str) -> None:
        figura = self.figura
        if figura is not None:
            try:
                self._aplicar(edicao.editar_texto(figura, e, texto, self.anotacoes_do_painel))
            except (fig.FiguraInvalida, ValueError) as erro:
                Toast.mostrar(self.window(), str(erro), "erro")

    # ------------------------------------------------------------------ o menu do elemento e os arrastos (5.2)

    def menu_do_elemento(self, e, id_do_painel: str, posicao) -> QMenu | None:
        """O clique direito na página: o estilo do elemento, esconder, "Como na vista" e "Ir para a vista"."""
        figura = self.figura
        if figura is None:
            return None
        menu = QMenu(self)
        menu.setObjectName("menu_do_elemento")
        if e is not None:
            menu.addAction(self.tr("O estilo…"), lambda: self._elemento_escolhido(e))
            esconder = menu.addAction(
                self.tr("Esconder"), lambda: self._aplicar(edicao.esconder(self._aberta, e, self.anotacoes_do_painel))
            )
            esconder.setEnabled(edicao.pode_esconder(figura, e))
            voltar = menu.addAction(
                self.tr("Como na vista"), lambda: self._aplicar(edicao.como_na_vista(self._aberta, e))
            )
            voltar.setEnabled(edicao.pode_voltar(figura, e))
            voltar.setToolTip(self.tr("Volta ao automático: o que vem da vista"))
            if e.tipo in ("entrada", "curva"):
                self._menu_da_curva(menu, e)
        painel = next((p for p in figura.paineis if p.id == id_do_painel), None)
        vista = (
            next((v for v in self.projeto.vistas if painel is not None and v.id == painel.vista), None)
            if self.projeto is not None
            else None
        )
        if menu.actions():
            menu.addSeparator()
        ir = menu.addAction(self.tr("Ir para a vista"), lambda: self.ir_para_a_vista(id_do_painel))
        ir.setEnabled(vista is not None)
        if vista is None and painel is not None and painel.congelado is not None:
            ir.setToolTip(self.tr("O painel é uma cópia congelada; a vista de onde ele veio não está mais no projeto"))
        self._menu_do_elemento = menu
        if posicao is not None:
            menu.popup(posicao)
        return menu

    def _menu_da_curva(self, menu: QMenu, e) -> None:
        """A cor, a espessura, o tracejado e o marcador da curva, direto no clique direito do nome dela na legenda
        (docs/gui-plano-v1.1.md, C.2): sem abrir a aba dos traços."""
        painel = next((p for p in self._aberta.paineis if p.id == e.painel), None)
        if painel is None:
            return
        atual = dict(painel.tracos).get(e.chave, fig.EstiloDoTraco())
        menu.addSeparator()
        opcoes = (
            (self.tr("Cor"), "cor", [(c, c) for c in fig.OKABE_ITO]),
            (self.tr("Espessura"), "espessura_pt", [(decimal(f"{v:g} pt"), v) for v in (0.5, 0.8, 1.2, 2.0)]),
            (self.tr("Tracejado"), "tracejado", [(self.tr(t), k) for k, t in fig.TRACEJADOS.items()]),
            (self.tr("Marcador"), "marcador", [(self.tr(t), k) for k, t in fig.MARCADORES.items()]),
        )
        for titulo, campo, valores in opcoes:
            sub = menu.addMenu(titulo)
            sub.setObjectName(f"curva_{campo}")
            for texto, valor in valores:
                a = sub.addAction(texto, lambda c=campo, v=valor: self.estilo_da_curva(e, **{c: v}))
                a.setCheckable(True)
                a.setChecked(getattr(atual, campo) == valor)
                if campo == "cor":
                    a.setIcon(amostra_de_cor(str(valor), "#000000"))

    def estilo_da_curva(self, e, **campos) -> None:
        """Muda o estilo da curva ``e`` (uma entrada da legenda) no painel: um passo de desfazer."""
        figura = self.figura
        painel = next((p for p in figura.paineis if p.id == e.painel), None) if figura is not None else None
        if figura is None or painel is None:
            return
        atual = dict(painel.tracos).get(e.chave, fig.EstiloDoTraco())
        try:
            novo = painel.com_estilo_do_traco(e.chave, replace(atual, **campos))
            self._mudar(fig.trocar_painel(figura, novo), self.tr("Mudar o estilo da curva"), False)
        except (fig.FiguraInvalida, ValueError) as erro:
            Toast.mostrar(self.window(), str(erro), "erro")

    def ir_para_a_vista(self, id_do_painel: str) -> None:
        """A Análise, na vista do painel e no trecho dele (os limites do x, se o painel os tem)."""
        figura = self.figura
        painel = next((p for p in figura.paineis if p.id == id_do_painel), None) if figura is not None else None
        if painel is not None and painel.vista:
            self.vistaPedida.emit(painel.vista, painel.limites_x)

    def soltar_vista(self, vista_id: str, fx: float, fy: float) -> None:
        """Uma vista solta na página: na célula vazia, um painel novo; num painel, a vista dele troca."""
        if self.projeto is None or not any(v.id == vista_id for v in self.projeto.vistas):
            return
        figura = self.figura
        if figura is None:
            vista = next(v for v in self.projeto.vistas if v.id == vista_id)
            if vista.tipo in TIPOS_COM_FIGURA:
                self.figura_da_vista(vista)
            return
        id_ = novo_id()
        try:
            m = (
                edicao.soltar_vista_na_prancheta(figura, vista_id, fx, fy, id_)
                if figura.livre
                else edicao.soltar_vista(figura, vista_id, edicao.celula_em(figura, fx, fy), id_)
            )
        except fig.FiguraInvalida as erro:
            Toast.mostrar(self.window(), str(erro), "aviso")
            return
        if m is not None and m.figura is not None and any(p.id == id_ for p in m.figura.paineis):
            self.painel_id = id_
        self._aplicar(m)

    def soltar_painel(self, id_do_painel: str, fx: float, fy: float, modo: str) -> None:
        """O painel solto (o Shift+arrasto): troca de lugar, muda de célula ou, pelo canto, ocupa mais células."""
        figura = self.figura
        if figura is None:
            return
        celula = edicao.celula_em(figura, fx, fy)
        try:
            m = (
                edicao.esticar_painel(figura, id_do_painel, celula)
                if modo == "esticar"
                else edicao.levar_painel(figura, id_do_painel, celula)
            )
        except fig.FiguraInvalida as erro:
            Toast.mostrar(self.window(), str(erro), "aviso")
            return
        self._aplicar(m)

    def compor_livre(self, ligada: bool) -> None:
        """Liga a prancheta (cada painel fica onde está na página desenhada) ou volta à grade."""
        figura = self.figura
        if figura is None or figura.livre == ligada:
            return
        self._aplicar(
            edicao.para_a_prancheta(figura, self.areas_dos_dados()) if ligada else edicao.para_a_grade(figura)
        )

    def areas_dos_dados(self) -> dict[str, tuple[float, float, float, float]]:
        """A área dos dados de cada painel na página desenhada agora (a união dos eixos dele, sem os números e os
        nomes), em fração da página, o y de cima para baixo."""
        folha = self.pagina.folha
        if folha.pronta is None:
            return {}
        largura, altura = float(folha.pronta.largura), float(folha.pronta.altura)
        uniao: dict[str, list[float]] = {}
        for e in folha.elementos:
            if e.tipo != "eixo" or not e.painel:
                continue
            x0, y0, x1, y1 = e.caixa
            u = uniao.setdefault(e.painel, [x0, y0, x1, y1])
            u[:] = [min(u[0], x0), min(u[1], y0), max(u[2], x1), max(u[3], y1)]
        return {
            pid: (x0 / largura, y0 / altura, (x1 - x0) / largura, (y1 - y0) / altura)
            for pid, (x0, y0, x1, y1) in uniao.items()
        }

    def _contar_pontos(self) -> int:
        figura = self.figura
        if figura is None:
            return 0
        vistas, colhidos = self._colher(figura)
        return pontos(figura, vistas, colhidos)

    # ------------------------------------------------------------------ exportar e copiar

    def exportar(self, opcoes: OpcoesDeExportacao, caminho: Path | None = None) -> Tarefa | None:
        """Exporta a figura escolhida (pergunta onde, sem ``caminho``) numa tarefa, com o progresso na seção e no
        painel das tarefas; no fim, o aviso na janela."""
        return self._exportar(opcoes, caminho, pacote=False)

    def empacotar(self, opcoes: OpcoesDeExportacao, caminho: Path | None = None) -> Tarefa | None:
        """FG-08: o pacote reproduzível (um ``.zip`` com a figura no formato de ``opcoes``, os dados dela, o script
        que a refaz e a proveniência), como a exportação: numa tarefa, perguntando onde sem ``caminho``."""
        return self._exportar(opcoes, caminho, pacote=True)

    # ------------------------------------------------------------------ vários arquivos de uma vez (5.3)

    def exportar_varias(self, saidas: list[OpcoesDeExportacao], pasta: Path | None = None) -> list[Tarefa]:
        """A figura escolhida em vários arquivos (o perfil, ou o formato e os "junto"), numa pasta, com o nome pelo
        modelo da seção."""
        figura = self.figura
        if figura is None or not saidas:
            return []
        return self._exportar_lote([(figura, o) for o in saidas], pasta, self.tr("Exportar a figura em"))

    def exportar_todas(self, pasta: Path | None = None) -> list[Tarefa]:
        """As figuras do projeto numa pasta, cada uma pelas escolhas da seção Exportar (o perfil do modelo dela, um
        perfil para todas, ou o formato e os "junto")."""
        if self.projeto is None or not self.projeto.figuras:
            return []
        pedidos = []
        for figura in self.projeto.figuras:
            pedidos += [(figura, o) for o in self.exportacao.saidas_para(figura) or []]
        return self._exportar_lote(pedidos, pasta, self.tr("Exportar todas as figuras em"))

    def _exportar_lote(self, pedidos, pasta: Path | None, titulo: str) -> list[Tarefa]:
        if not pedidos:
            return []
        if pasta is None:
            inicio = self._pasta_da_exportacao or (self.projeto.caminho.parent if self.projeto.caminho else Path.home())
            dialogos = self.dialogos_de()
            pasta = dialogos.escolher_pasta(titulo, str(inicio)) if dialogos else None
            if pasta is None:
                return []
        pasta = Path(pasta)
        numeros = {f.id: k + 1 for k, f in enumerate(self.projeto.figuras)}
        try:
            plano = plano_da_exportacao(
                pedidos, pasta, self.exportacao.modelo_do_nome(), projeto=self.projeto.nome, numeros=numeros
            )
        except OpcoesInvalidas as erro:
            Toast.mostrar(self.window(), str(erro).capitalize(), "erro")
            return []
        self._pasta_da_exportacao = pasta
        lote = {"faltam": len(plano), "feitos": [], "falhas": [], "pasta": pasta}
        tarefas = []
        for figura, opcoes, caminho in plano:
            tarefa = self._exportar(opcoes, caminho, pacote=False, figura=figura, lote=lote)
            if tarefa is not None:
                tarefas.append(tarefa)
        return tarefas

    def _exportar(
        self,
        opcoes: OpcoesDeExportacao,
        caminho: Path | None,
        *,
        pacote: bool,
        automatica: bool = False,
        figura: Figura | None = None,
        lote: dict | None = None,
    ) -> Tarefa | None:
        figura = figura or self.figura
        if figura is None:
            return None
        formato = opcoes.dados_do_formato
        extensao = ".zip" if pacote else formato.extensao
        if caminho is None:
            pasta = self._pasta_da_exportacao or (self.projeto.caminho.parent if self.projeto.caminho else Path.home())
            dialogos = self.dialogos_de()
            sugestao = nome_do_arquivo(figura, opcoes).removesuffix(formato.extensao) + extensao
            titulo, filtro = (
                (self.tr("Exportar o pacote reproduzível"), self.tr("Pacote reproduzível (*.zip)"))
                if pacote
                else (self.tr("Exportar a figura"), f"{formato.nome} (*{formato.extensao})")
            )
            caminho = dialogos.salvar_arquivo(titulo, filtro, str(pasta / sugestao)) if dialogos else None
            if caminho is None:
                return None
        caminho = Path(caminho)
        if caminho.suffix.lower() not in {extensao, ".tiff" if formato.id == "tiff" and not pacote else extensao}:
            caminho = caminho.with_name(caminho.name + extensao)
        if not automatica:
            self._pasta_da_exportacao = caminho.parent
            if not pacote:
                self._caminhos[figura.id] = caminho
        vistas, colhidos = self._colher(figura)
        proveniencia = da_figura(figura, vistas, self._dados.fontes_da_proveniencia(), aplicativo=_versao())
        andamento = self.tr("Empacotando…") if pacote else self.tr("Exportando…")
        self.exportacao.definir_ocupada(True, andamento)

        def trabalho(progresso, cancelado):
            gravar = empacotar_figura if pacote else exportar_figura
            gravar(
                figura,
                vistas,
                colhidos,
                caminho,
                opcoes,
                proveniencia=proveniencia,
                aplicativo=_versao(),
                progresso=progresso,
                cancelado=cancelado,
            )
            return caminho

        nome = (self.tr("Empacotar a figura {} ({})") if pacote else self.tr("Exportar a figura {} ({})")).format(
            figura.nome, formato.nome
        )
        return self.tarefas.iniciar(
            nome,
            trabalho,
            "figuras",
            pesada=True,
            ao_progredir=lambda _t, f: self._exportando(f"{andamento} {round(100 * f)} %"),
            ao_terminar=lambda tarefa: self._exportou(tarefa, pacote, automatica, lote, caminho),
        )

    def _exportando(self, texto: str) -> None:
        """O andamento de uma exportação; a tarefa pode avisar depois de a janela fechar (a "Manter exportada" que
        grava sozinha), e aí não há o que mostrar."""
        if isValid(self) and isValid(self.exportacao):
            self.exportacao.definir_ocupada(True, texto)

    def _exportou(
        self,
        tarefa: Tarefa,
        pacote: bool,
        automatica: bool = False,
        lote: dict | None = None,
        caminho: Path | None = None,
    ) -> None:
        if not isValid(self):
            return
        if lote is not None:
            lote["faltam"] -= 1
            if tarefa.estado == "concluida":
                lote["feitos"].append(tarefa.resultado)
            else:
                lote["falhas"].append((caminho, tarefa.erro or tarefa.estado))
            if lote["faltam"] > 0:
                return
            self.exportacao.definir_ocupada(False)
            feitos, falhas = lote["feitos"], lote["falhas"]
            texto = self.tr("{} arquivos exportados em {}").format(len(feitos), lote["pasta"].name or lote["pasta"])
            if falhas:
                texto += self.tr("; {} não saíram ({}: {})").format(len(falhas), falhas[0][0].name, falhas[0][1])
            Toast.mostrar(self.window(), texto, "aviso" if falhas else "sucesso")
            self.loteExportado.emit(list(feitos), list(falhas))
            return
        self.exportacao.definir_ocupada(False)
        if tarefa.estado == "concluida":
            gravado: Path = tarefa.resultado
            texto = self.tr("Pacote reproduzível: {} ({})") if pacote else self.tr("Figura exportada: {} ({})")
            if automatica:
                texto = self.tr("Figura atualizada em {} ({})")
            Toast.mostrar(self.window(), texto.format(gravado.name, formatar_bytes(gravado.stat().st_size)), "sucesso")
            (self.empacotada if pacote else self.exportada).emit(gravado)
        elif tarefa.estado == "falhou":
            texto = self.tr("O pacote não foi feito: {}") if pacote else self.tr("A figura não foi exportada: {}")
            Toast.mostrar(self.window(), texto.format(tarefa.erro), "erro")

    # ------------------------------------------------------------------ o vetorial num gesto

    def exportar_de_novo(self) -> Tarefa | None:
        """Ctrl+E: a figura no formato escolhido na exportação, no último arquivo dela (ou, na primeira vez, na última
        pasta, com o nome da figura); sem pasta nenhuma ainda, o diálogo pergunta onde."""
        figura = self.figura
        if figura is None:
            return None
        opcoes = self.exportacao.opcoes()
        if opcoes is None:
            self.mostrar_as_opcoes()
            return None
        anterior = self._caminhos.get(figura.id)
        if anterior is not None:
            caminho = anterior.with_suffix(opcoes.dados_do_formato.extensao)
        elif self._pasta_da_exportacao is not None:
            caminho = self._pasta_da_exportacao / nome_do_arquivo(figura, opcoes)
        else:
            caminho = None
        return self.exportar(opcoes, caminho)

    def mostrar_as_opcoes(self) -> None:
        """Ctrl+Shift+E: a aba Exportar das propriedades."""
        self.propriedades.abrir_aba("exportar")
        self.exportacao.formato.setFocus()

    def _opcoes_do_arrasto(self) -> OpcoesDeExportacao:
        """O arquivo que o arrasto leva: o do formato escolhido, se for vetorial; senão, o PDF."""
        escolhidas = self.exportacao.opcoes()
        if (
            escolhidas is not None
            and escolhidas.dados_do_formato.vetorial
            and escolhidas.formato not in ("pgf", "pgfplots")
        ):
            return escolhidas
        return OpcoesDeExportacao("pdf")

    def arquivo_do_arrasto(self) -> Path | None:
        """A figura gravada agora numa pasta temporária (que some quando o aplicativo fecha), para o arrasto."""
        figura = self.figura
        if figura is None:
            return None
        if self._pasta_do_arrasto is None:
            self._pasta_do_arrasto = Path(tempfile.mkdtemp(prefix="sh-analyzer-arrasto-"))
            atexit.register(shutil.rmtree, self._pasta_do_arrasto, True)
        opcoes = self._opcoes_do_arrasto()
        caminho = self._pasta_do_arrasto / nome_do_arquivo(figura, opcoes)
        vistas, colhidos = self._colher(figura)
        proveniencia = da_figura(figura, vistas, self._dados.fontes_da_proveniencia(), aplicativo=_versao())
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            exportar_figura(figura, vistas, colhidos, caminho, opcoes, proveniencia=proveniencia, aplicativo=_versao())
        except Exception as erro:  # noqa: BLE001 -- o arrasto falha com o aviso, sem cair
            Toast.mostrar(self.window(), self.tr("A figura não foi gravada para o arrasto: {}").format(erro), "erro")
            return None
        finally:
            QApplication.restoreOverrideCursor()
        return caminho

    def arrastar_para_fora(self) -> Path | None:
        caminho = self.arquivo_do_arrasto()
        if caminho is None:
            return None
        dados = QMimeData()
        dados.setUrls([QUrl.fromLocalFile(str(caminho))])
        if caminho.suffix == ".pdf":
            dados.setData("application/pdf", caminho.read_bytes())
        elif caminho.suffix == ".svg":
            dados.setData("image/svg+xml", caminho.read_bytes())
        self.iniciar_arrasto(dados)
        return caminho

    def _iniciar_arrasto(self, dados: QMimeData) -> None:
        arrasto = QDrag(self.pagina.alca_do_arrasto)
        arrasto.setMimeData(dados)
        figura = self.figura
        if figura is not None:
            arrasto.setPixmap(miniatura_da_pagina(figura.largura_mm, figura.altura_mm, lado=48).pixmap(48, 48))
        arrasto.exec(Qt.DropAction.CopyAction)

    def manter_exportada(self, manter: bool, caminho: Path | None = None) -> bool:
        """Liga a figura a um arquivo (pergunta onde, se ``caminho`` é ``None``) e a exporta já; desligar desfaz a
        ligação (o arquivo fica). As duas são passos de desfazer."""
        figura = self.figura
        if figura is None:
            return False
        if not manter:
            if figura.mantida is not None:
                self._mudar(replace(figura, mantida=None), self.tr("Não manter mais a figura exportada"), False)
            return True
        opcoes = self.exportacao.opcoes()
        if opcoes is None:
            self.exportacao.mostrar(figura)
            return False
        if caminho is None:
            dialogos = self.dialogos_de()
            pasta = self._pasta_da_exportacao or (self.projeto.caminho.parent if self.projeto.caminho else Path.home())
            caminho = (
                dialogos.salvar_arquivo(
                    self.tr("Manter a figura exportada em"),
                    f"{opcoes.dados_do_formato.nome} (*{opcoes.dados_do_formato.extensao})",
                    str(pasta / nome_do_arquivo(figura, opcoes)),
                )
                if dialogos
                else None
            )
            if caminho is None:
                self.exportacao.mostrar(figura)  # a caixa volta a desmarcada
                return False
        mantida = fig.ExportacaoMantida(
            str(Path(caminho)),
            opcoes.formato,
            float(opcoes.dpi_efetivo),
            opcoes.texto_editavel,
            opcoes.rasterizar_curvas,
        )
        self._mudar(
            replace(figura, mantida=mantida),
            self.tr("Manter a figura exportada em {}").format(Path(caminho).name),
            False,
        )
        self.exportar_a_mantida()
        return True

    def exportar_a_mantida(self) -> Tarefa | None:
        figura = self.figura
        if figura is None or figura.mantida is None:
            return None
        m = figura.mantida
        try:
            opcoes = OpcoesDeExportacao(
                m.formato, m.dpi, texto_editavel=m.texto_editavel, rasterizar_curvas=m.rasterizar_curvas
            )
        except Exception as erro:  # noqa: BLE001 -- um projeto editado à mão
            Toast.mostrar(self.window(), self.tr("A exportação mantida não vale: {}").format(erro), "erro")
            return None
        return self._exportar(opcoes, Path(m.caminho), pacote=False, automatica=True)

    def copiar(self) -> Tarefa | None:
        """FG-09: a figura na área de transferência, em PNG (:func:`dpi_da_copia`), em SVG (o texto editável) e em PDF
        (o vetor que o LibreOffice e o Inkscape colam)."""
        figura = self.figura
        if figura is None:
            return None
        vistas, colhidos = self._colher(figura)
        proveniencia = da_figura(figura, vistas, self._dados.fontes_da_proveniencia(), aplicativo=_versao())

        def trabalho(progresso, cancelado):
            kw = {"proveniencia": proveniencia, "aplicativo": _versao(), "cancelado": cancelado}
            png = em_bytes(
                figura,
                vistas,
                colhidos,
                OpcoesDeExportacao("png", dpi_da_copia(figura)),
                progresso=lambda f: progresso(f / 3),
                **kw,
            )
            svg = em_bytes(
                figura, vistas, colhidos, OpcoesDeExportacao("svg"), progresso=lambda f: progresso(1 / 3 + f / 3), **kw
            )
            pdf = em_bytes(
                figura, vistas, colhidos, OpcoesDeExportacao("pdf"), progresso=lambda f: progresso(2 / 3 + f / 3), **kw
            )
            return png, svg, pdf, area_de_transferencia.imagem_do_png(png)

        self.exportacao.definir_ocupada(True, self.tr("Copiando…"))
        return self.tarefas.iniciar(
            self.tr("Copiar a figura {}").format(figura.nome),
            trabalho,
            "figuras",
            pesada=True,
            ao_terminar=self._copiou,
        )

    def _copiou(self, tarefa: Tarefa) -> None:
        if not isValid(self):
            return
        self.exportacao.definir_ocupada(False)
        if tarefa.estado != "concluida":
            if tarefa.estado == "falhou":
                Toast.mostrar(self.window(), self.tr("A figura não foi copiada: {}").format(tarefa.erro), "erro")
            return
        png, svg, pdf, imagem = tarefa.resultado
        # O PDF é o que o LibreOffice e o Inkscape colam como vetor (o SVG, o Inkscape também).
        area_de_transferencia.copiar({"image/png": png, "image/svg+xml": svg, "application/pdf": pdf}, imagem)
        Toast.mostrar(self.window(), self.tr("Figura copiada (PNG, SVG e PDF)"), "sucesso")
        self.copiada.emit()

    def _desenhar(self) -> None:
        """Colhe os dados aqui e desenha a página numa thread de trabalho: só o que mudou, se a página do último desenho
        serve (``dados/pagina_viva.py``)."""
        figura = self._na_mao or self.figura
        if figura is None or self.projeto is None:
            return
        if not self.isVisible():
            self._pendente = True
            return
        if self._desenhando is not None:
            self._de_novo = True
            return
        self._pendente = False
        self.pagina.definir_tamanho(figura.largura_mm, figura.altura_mm, coluna_mm=figura.pagina.largura_mm)
        self._folha_em_branco(figura)
        dpi = self.pagina.dpi_do_desenho()
        self._geracao += 1
        geracao = self._geracao
        desenhista, mudanca = self._desenhista, None
        if desenhista is not None and desenhista.viva.dpi == dpi:
            mudanca = comparar(desenhista.viva.figura, figura)
        leve = desenhista is not None and mudanca is not None and mudanca.leve and not self._dados_velhos
        if leve and desenhista is not None:
            vistas, dados, assinatura = desenhista.viva.vistas, desenhista.viva.dados, self._assinatura
        else:
            vistas, dados = self._colher(figura)
            antes, assinatura = self._assinatura, (vistas, dados.assinatura())
            if antes is None or antes[0] != vistas or not mesmos_dados(antes[1], assinatura[1]):
                mudanca = None
        self._dados_velhos = False
        self._desenhista = None  # até o desenho voltar: a página viva está com a thread
        # As duas passadas: num ajuste contínuo que refaz a página toda, primeiro na metade do dpi (logo), depois no dpi
        # da tela.
        meia = self._continua and mudanca is None and dpi >= 2 * DPI_MINIMO_DA_PREVIA
        em_gesto = self._na_mao is not None
        # Só o desenho inteiro traz a conferência; depois das mudanças em partes, ela espera a mão parar.
        conferir = None if meia or mudanca is not None or em_gesto else self._pedido_da_conferencia(figura)
        self._continua = False
        if meia:
            dpi = dpi / 2

        def trabalho(_progresso, _cancelado):
            d = desenhista
            if d is None or mudanca is None or not d.atualizar(figura, vistas, dados):
                d = Desenhista(figura, vistas, dados, dpi)
            pronta = d.pronta()
            avisos = None if conferir is None else _conferir(d.viva.pagina, figura, *conferir)
            return d, assinatura, pronta, avisos

        self._desenhando = self.tarefas.iniciar(
            self.tr("Desenhar a figura {}").format(figura.nome),
            trabalho,
            "figuras",
            mostrar=False,
            ao_terminar=lambda t: self._desenhou(t, geracao, meia, em_gesto),
        )

    def _folha_em_branco(self, figura: Figura) -> None:
        """Sem nenhuma página à vista, a folha em branco, já no tamanho dela (FIG-08). Trocar de figura mantém a de antes até a
        nova chegar: com o Matplotlib aquecido são ~50 ms, e a folha piscaria."""
        if self.pagina.folha.pronta is None:
            self.pagina.esperar([fig.caixa_do_painel(figura, p) for p in figura.paineis])

    def _desenhou(self, tarefa, geracao: int, meia: bool = False, em_gesto: bool = False) -> None:
        if not isValid(self):
            return
        self._desenhando = None
        self.passadas.append("meia" if meia else "inteira")
        del self.passadas[:-20]
        if tarefa.estado == "concluida":
            self._desenhista, self._assinatura = tarefa.resultado[:2]  # a página viva, para a próxima mudança
        else:
            self._dados_velhos = True
        if self._de_novo:
            self._de_novo = False
            self.pedir_desenho()
        elif meia and geracao == self._geracao and tarefa.estado == "concluida":
            self.espera.start()  # a segunda passada, no dpi da tela
        if tarefa.estado == "falhou" and self.pagina.folha.esperando:  # o motivo está nas Tarefas e no log
            self.pagina.folha.parar_de_esperar()
            self.pagina.zoom.setText(self.tr("A figura não foi desenhada"))
        if tarefa.estado != "concluida" or (geracao != self._geracao and not em_gesto):
            return
        _desenhista, _assinatura, pronta, avisos = tarefa.resultado
        if pronta.figura.id != self.figura_id:  # a prévia de um gesto na figura que era a escolhida
            return
        self._mostrar_o_desenho(pronta, avisos, em_gesto)
        if avisos is None and not meia and not em_gesto:
            self.espera_da_conferencia.start()  # a conferência depois, com a mão parada

    def _mostrar_o_desenho(self, pronta: PaginaPronta, avisos: list[Aviso] | None, em_gesto: bool = False) -> None:
        self._dpi_da_previa = pronta.dpi
        figura = self.figura
        if em_gesto:  # a figura do projeto ainda é a de antes
            self.pagina.mostrar(pronta)
            return
        if figura is not None:
            self._ultima_vista[figura.id] = figura
            if figura.id in self._mudadas:
                self._mudadas.discard(figura.id)
                if figura.mantida is not None:
                    self.espera_da_mantida.start()
        livre = figura is not None and figura.livre
        self.pagina.folha.vazias = edicao.celulas_vazias(figura) if figura is not None and not livre else []
        self.pagina.mostrar(pronta)
        self.propriedades.definir_eixos(dict(pronta.eixos))
        self.pagina.escolher(self.painel_id)
        if avisos is not None:
            self._mostrar_a_conferencia(avisos)
        self.desenhada.emit()

    def _mostrar_a_conferencia(self, avisos: list[Aviso]) -> None:
        self.conferencia.mostrar(avisos)
        imagem = self.pagina.folha.imagem
        if self.figura is not None and imagem is not None:
            self._por_a_miniatura(self.figura.id, imagem)

        pronta = self.pagina.folha.pronta
        if self.figura is not None and pronta is not None:
            self._por_as_miniaturas_das_vistas(self.figura, pronta)

    def _por_as_miniaturas_das_vistas(self, figura: Figura, pronta: PaginaPronta) -> None:
        razao, lista = self.devicePixelRatioF(), self.inserir.vistas.lista
        for painel in figura.paineis:
            camada = pronta.camadas.get(painel.id)
            if painel.vista and painel.congelado is None and camada is not None and not camada.imagem.isNull():
                icone = miniatura_do_painel(camada.imagem, lista.iconSize(), razao)
                self._miniaturas_das_vistas[painel.vista] = icone
                lista.por_o_icone(painel.vista, icone)

    def _por_a_miniatura(self, id_da_figura: str, imagem: QImage) -> None:
        icone = miniatura_da_imagem(imagem, razao=self.devicePixelRatioF())
        self._miniaturas[id_da_figura] = icone
        for k in range(self.lista.count()):
            if self.lista.item(k).data(Qt.ItemDataRole.UserRole) == id_da_figura:
                self.lista.item(k).setIcon(icone)

    def mover_figura(self, id_da_figura: str, indice: int) -> None:
        """A figura noutra posição da lista (um passo do desfazer)."""
        ids = [f.id for f in self.projeto.figuras] if self.projeto is not None else []
        if id_da_figura in ids and ids.index(id_da_figura) != indice:
            self.projeto.pilha.push(MoverFigura(self.projeto, id_da_figura, indice))

    # ------------------------------------------------------------------ a conferência (5.6)

    def _pedido_da_conferencia(self, figura: Figura) -> tuple[list[OpcoesDeExportacao], str]:
        return self.exportacao.saidas_para(figura) or [], self.exportacao.id_do_perfil

    def reconferir(self) -> None:
        """Os avisos da última página desenhada, sem a desenhar de novo, com a mão parada: um objeto mudou, ou a
        exportação (o raster)."""
        desenhista, figura = self._desenhista, self.figura
        if figura is None or not self.isVisible():
            return
        if self._desenhando is not None or self._na_mao is not None or self.espera.isActive():
            self.espera_da_conferencia.start()
            return
        if desenhista is None or desenhista.viva.figura != figura:
            return
        pedido = self._pedido_da_conferencia(figura)
        self._desenhista = None  # com a thread
        self._desenhando = self.tarefas.iniciar(
            self.tr("Conferir a figura {}").format(figura.nome),
            lambda _progresso, _cancelado: (desenhista, _conferir(desenhista.viva.pagina, figura, *pedido)),
            "figuras",
            mostrar=False,
            ao_terminar=self._conferiu,
        )

    def _conferiu(self, tarefa) -> None:
        if not isValid(self):
            return
        self._desenhando = None
        if tarefa.estado == "concluida":
            desenhista, avisos = tarefa.resultado
            self._desenhista = desenhista
            if desenhista.viva.figura == self.figura:
                self._mostrar_a_conferencia(avisos)
        if self._de_novo:
            self._de_novo = False
            self.pedir_desenho()

    def corrigir_aviso(self, aviso: Aviso) -> None:
        """O "Corrigir" de um aviso: a figura consertada (um passo do desfazer), ou o dpi da exportação."""
        figura = self.figura
        if figura is None:
            return
        if aviso.conserto == "exportacao":
            self.propriedades.abrir_aba("exportar")
            if self.exportacao.id_do_perfil:  # o perfil manda no dpi: volta ao pedido à mão
                self.exportacao.perfil.setCurrentIndex(max(0, self.exportacao.perfil.findData("")))
            self.exportacao.dpi.setValue(max(self.exportacao.dpi.value(), int(aviso.dados[0])))
            return
        nova = corrigir(figura, aviso)
        if nova is not None and nova != figura:
            self._mudar(nova, self.tr("Corrigir: {}").format(aviso.texto.split(":")[0].lower()), False)

    def _mostrar_o_aviso(self, painel: str) -> None:
        if self.figura is not None and any(p.id == painel for p in self.figura.paineis):
            self.escolher_painel(painel)
            self.propriedades.abrir_aba("painel")


def _conferir(pagina, figura: Figura, saidas: list, perfil: str) -> list[Aviso]:
    """O verificador, sem derrubar a prévia: um erro nele vira um aviso só."""
    try:
        return verificar(pagina, figura, saidas, perfil)
    except Exception as erro:  # noqa: BLE001 — a conferência é um extra da página
        return [Aviso("erro", QCoreApplication.translate("AreaDeFiguras", "A conferência falhou: {}").format(erro))]
