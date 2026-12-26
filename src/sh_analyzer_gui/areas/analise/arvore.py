"""O painel do projeto (docs/gui-plan.md, 9.1; o mockup A1): a árvore das fontes com os seus canais, das vistas e
das notas.

* **O modelo** (:class:`ArvoreDoProjeto`) espelha o projeto e segue os sinais dele com inserções e remoções de linha
  (``beginInsertRows``...): a árvore não fecha nem perde a seleção quando algo muda.
* **O ponto colorido** de cada canal mostra em que cor ele está plotado (um ponto por traço, em qualquer vista); um
  círculo vazado, que ainda não está.
* **O delegado** (:class:`DelegadoDaArvore`) desenha cada linha com o tema: o ícone, o nome e, à direita, o detalhe
  (a taxa e a duração da captura, a grandeza do canal) e o estado (a integridade conferida, a pirâmide em
  construção).
* **O painel** (:class:`PainelDoProjeto`) junta o filtro, a árvore e o estado vazio. Um duplo clique num canal pede
  para plotá-lo (``canalAtivado``); um clique numa vista abre a aba dela (``vistaAtivada``: outro jeito de trocar de
  vista).
* **As notas** (a F4.5): os cadernos de bancada (o ``anotacoes.md``) das pastas das capturas do projeto, um por pasta
  que tem o arquivo, com o número de entradas. Calculadas das fontes (o projeto guarda receitas: nada disso vai para o
  ``.shproj``); :meth:`ArvoreDoProjeto.atualizar_as_notas` as refaz quando um caderno muda. Um clique mostra o caderno
  no inspetor; o duplo clique o abre no editor (``notaAtivada``).
"""

from __future__ import annotations

from pathlib import Path
from typing import cast

from PySide6.QtCore import QAbstractItemModel, QModelIndex, QRectF, QSize, QSortFilterProxyModel, Qt, Signal
from PySide6.QtGui import QAction, QColor, QFont, QFontMetrics, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QLineEdit,
    QMenu,
    QStackedWidget,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QTreeView,
    QVBoxLayout,
    QWidget,
)
from supraharmonicos.api import GRANDEZA_CORRENTE, GRANDEZA_TEMPERATURA, GRANDEZA_TENSAO

from ... import idioma
from ...componentes.arrastar_vista import MIME_DA_VISTA, dados_da_vista
from ...componentes.numeros import formatar_duracao, formatar_si
from ...componentes.painel import EstadoVazio
from ...dados import caderno, tipos_de_vista
from ...modelo.objetos import FonteDoProjeto, Projeto, Traco, Vista
from ...tema.aplicar import aparencia
from ...tema.icones import IconeDoTema, icone
from ...tema.tokens import TAMANHOS, Tema, cor_do_traco

PAPEL_TIPO = Qt.ItemDataRole.UserRole + 1  # "grupo", "fonte", "canal", "vista" ou "nota"
PAPEL_OBJETO = Qt.ItemDataRole.UserRole + 2  # a FonteDoProjeto, a Vista, (fonte, número do canal) ou o Path
PAPEL_DETALHE = Qt.ItemDataRole.UserRole + 3  # o texto discreto à direita
PAPEL_CORES = Qt.ItemDataRole.UserRole + 4  # as posições na paleta dos traços do canal
PAPEL_CHIP = Qt.ItemDataRole.UserRole + 5  # o chip curto do papel do canal ("V", "I"), com o nome na dica
PAPEL_ALCA = Qt.ItemDataRole.UserRole + 6  # a alça de arrastar à direita (a lista das vistas nas Figuras)

#: O símbolo da grandeza de cada canal, no chip da árvore (VIS-03): o nome inteiro ("corrente") não cabia a 1 280 px.
SIMBOLOS_DAS_GRANDEZAS = {GRANDEZA_TENSAO: "V", GRANDEZA_CORRENTE: "I", GRANDEZA_TEMPERATURA: "T"}
ALTURA_DA_LINHA = 26
_RAIZ = QModelIndex()  # o índice inválido (a raiz), como padrão dos argumentos


class _No:
    __slots__ = ("tipo", "objeto", "pai", "filhos")

    def __init__(self, tipo: str, objeto, pai: _No | None):
        self.tipo, self.objeto, self.pai, self.filhos = tipo, objeto, pai, []

    def linha(self) -> int:
        return self.pai.filhos.index(self) if self.pai is not None else 0


def _meta_da_fonte(fonte: FonteDoProjeto) -> str:
    if fonte.esta_ausente:
        return idioma.t("ausente")
    canais = fonte.canais
    if not canais:
        return idioma.t("sem canais")
    taxa = canais[0].taxa_hz * len(canais)
    return f"{formatar_si(taxa, 'S/s', 3)} · {quantos_canais(len(canais))} · {formatar_duracao(canais[0].duracao_s)}"


def quantos_canais(n: int) -> str:
    """ "1 canal", "2 canais", no idioma da interface."""
    return idioma.t("{} canal" if n == 1 else "{} canais").format(n)


def cadernos_das_fontes(fontes) -> list[Path]:
    """Os ``anotacoes.md`` que existem nas pastas das capturas de ``fontes``, sem repetir, em ordem."""
    achados = set()
    for fonte in fontes:
        if fonte.esta_ausente:
            continue
        arquivo = caderno.caminho_do_caderno(Path(fonte.caminho).parent)
        if arquivo.is_file():
            achados.add(arquivo)
    return sorted(achados)


class ArvoreDoProjeto(QAbstractItemModel):
    """As fontes (com os canais), as vistas e as notas de ``projeto``, em três grupos."""

    GRUPOS = (idioma.N_("Fontes"), idioma.N_("Vistas"), idioma.N_("Diário de bancada"))
    """Os nomes dos grupos em português (o que fica no nó); a janela mostra a tradução."""

    def __init__(self, projeto: Projeto, parent=None):
        super().__init__(parent)
        self.projeto = projeto
        self._raiz = _No("raiz", None, None)
        self._fontes = _No("grupo", "Fontes", self._raiz)
        self._vistas = _No("grupo", "Vistas", self._raiz)
        self._notas = _No("grupo", "Diário de bancada", self._raiz)
        self._raiz.filhos = [self._fontes, self._vistas, self._notas]
        self._entradas: dict[Path, int] = {}  # o número de entradas de cada caderno, lido em atualizar_as_notas
        for fonte in projeto.fontes:
            self._fontes.filhos.append(self._no_da_fonte(fonte))
        for vista in projeto.vistas:
            self._vistas.filhos.append(_No("vista", vista, self._vistas))
        for arquivo in cadernos_das_fontes(projeto.fontes):
            self._notas.filhos.append(_No("nota", arquivo, self._notas))
            self._entradas[arquivo] = len(caderno.ler(arquivo))
        projeto.fonteEntrou.connect(self._fonte_entrou)
        projeto.fonteSaiu.connect(self._fonte_saiu)
        projeto.vistaEntrou.connect(self._vista_entrou)
        projeto.vistaSaiu.connect(self._vista_saiu)
        projeto.vistaMoveu.connect(self._vista_moveu)
        projeto.vistaMudou.connect(self._vista_mudou)
        projeto.tracoEntrou.connect(self._traco_entrou_ou_saiu)
        projeto.tracoSaiu.connect(self._traco_entrou_ou_saiu)
        projeto.tracoMudou.connect(self._traco_mudou)

    # ------------------------------------------------------------------ estrutura

    def _no_da_fonte(self, fonte: FonteDoProjeto) -> _No:
        no = _No("fonte", fonte, self._fontes)
        no.filhos = [_No("canal", (fonte, c.numero), no) for c in fonte.canais]
        fonte.estadoMudou.connect(self._fonte_mudou)
        return no

    def index(self, linha: int, coluna: int, pai: QModelIndex = _RAIZ) -> QModelIndex:
        no_pai = pai.internalPointer() if pai.isValid() else self._raiz
        if coluna != 0 or not 0 <= linha < len(no_pai.filhos):
            return QModelIndex()
        return self.createIndex(linha, 0, no_pai.filhos[linha])

    def parent(self, indice: QModelIndex = _RAIZ) -> QModelIndex:
        if not indice.isValid():
            return QModelIndex()
        pai = indice.internalPointer().pai
        if pai is None or pai is self._raiz:
            return QModelIndex()
        return self.createIndex(pai.linha(), 0, pai)

    def rowCount(self, pai: QModelIndex = _RAIZ) -> int:
        if pai.isValid() and pai.column() != 0:
            return 0
        return len((pai.internalPointer() if pai.isValid() else self._raiz).filhos)

    def columnCount(self, pai: QModelIndex = _RAIZ) -> int:
        return 1

    def _indice(self, no: _No) -> QModelIndex:
        return self.createIndex(no.linha(), 0, no) if no.pai is not None else QModelIndex()

    def indice_da_fonte(self, fonte: FonteDoProjeto) -> QModelIndex:
        for no in self._fontes.filhos:
            if no.objeto is fonte:
                return self._indice(no)
        return QModelIndex()

    def indice_do_canal(self, fonte: FonteDoProjeto, numero: int) -> QModelIndex:
        pai = self.indice_da_fonte(fonte)
        if pai.isValid():
            for no in pai.internalPointer().filhos:
                if no.objeto[1] == numero:
                    return self._indice(no)
        return QModelIndex()

    def indice_da_nota(self, arquivo: Path) -> QModelIndex:
        for no in self._notas.filhos:
            if no.objeto == Path(arquivo):
                return self._indice(no)
        return QModelIndex()

    @property
    def notas(self) -> list[Path]:
        return [no.objeto for no in self._notas.filhos]

    def indice_da_vista(self, vista: Vista) -> QModelIndex:
        for no in self._vistas.filhos:
            if no.objeto is vista:
                return self._indice(no)
        return QModelIndex()

    # ------------------------------------------------------------------ dados

    def flags(self, indice: QModelIndex) -> Qt.ItemFlag:
        if not indice.isValid():
            return Qt.ItemFlag.NoItemFlags
        bandeiras = Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable
        if indice.internalPointer().tipo == "vista":  # a vista arrasta até a página de uma figura
            bandeiras |= Qt.ItemFlag.ItemIsDragEnabled
        return bandeiras

    def mimeTypes(self) -> list[str]:
        return [MIME_DA_VISTA]

    def mimeData(self, indices):
        vistas = [i.internalPointer().objeto for i in indices if i.isValid() and i.internalPointer().tipo == "vista"]
        return dados_da_vista(vistas[0].id) if vistas else None

    def supportedDragActions(self) -> Qt.DropAction:
        return Qt.DropAction.CopyAction

    def data(self, indice: QModelIndex, papel: int = Qt.ItemDataRole.DisplayRole):
        if not indice.isValid():
            return None
        no: _No = indice.internalPointer()
        if papel == PAPEL_TIPO:
            return no.tipo
        if papel == PAPEL_OBJETO:
            return no.objeto
        if no.tipo == "grupo":
            return {
                Qt.ItemDataRole.DisplayRole: idioma.t(no.objeto),
                PAPEL_DETALHE: str(len(no.filhos)) if no.filhos else "",
            }.get(papel)
        if no.tipo == "fonte":
            return self._da_fonte(no.objeto, papel)
        if no.tipo == "canal":
            fonte, numero = no.objeto
            return self._do_canal(fonte, numero, papel)
        if no.tipo == "nota":
            return self._da_nota(no.objeto, papel)
        return self._da_vista(no.objeto, papel)

    def _da_fonte(self, fonte: FonteDoProjeto, papel: int) -> str | None:
        if papel == Qt.ItemDataRole.DisplayRole:
            return fonte.nome
        if papel == PAPEL_DETALHE:
            return _meta_da_fonte(fonte)
        if papel == Qt.ItemDataRole.ToolTipRole:
            dica = f"{fonte.caminho}\n{_meta_da_fonte(fonte)}"
            if fonte.esta_ausente:
                dica += "\n" + idioma.t('O arquivo não foi achado: clique com o botão direito e "Localizar a captura…"')
            return dica
        return None

    def _do_canal(self, fonte: FonteDoProjeto, numero: int, papel: int):
        canal = fonte.canal(numero)
        if papel == Qt.ItemDataRole.DisplayRole:
            return canal.nome or idioma.t("canal {}").format(numero)
        if papel == PAPEL_DETALHE:
            return canal.sonda_id or ""
        if papel == PAPEL_CHIP:
            return canal.unidade_propria or SIMBOLOS_DAS_GRANDEZAS.get(canal.grandeza, "")
        if papel == PAPEL_CORES:
            return self.projeto.cores_do_canal(fonte.id, numero)
        if papel == Qt.ItemDataRole.ToolTipRole:
            return idioma.t("{}, canal {}: {}, {}. Duplo clique plota na vista ativa.").format(
                fonte.nome, numero, idioma.t(canal.nome_grandeza), formatar_si(canal.taxa_hz, "S/s")
            )
        return None

    def _da_nota(self, arquivo: Path, papel: int) -> str | None:
        if papel == Qt.ItemDataRole.DisplayRole:
            return arquivo.parent.name
        if papel == PAPEL_DETALHE:
            n = self._entradas.get(arquivo, 0)
            return idioma.t("{} entrada" if n == 1 else "{} entradas").format(n)
        if papel == Qt.ItemDataRole.ToolTipRole:
            return f"{arquivo}\n" + idioma.t(
                "O diário de bancada da sessão (o anotacoes.md): um clique o mostra, o duplo clique o abre no editor."
            )
        return None

    def _da_vista(self, vista: Vista, papel: int) -> str | None:
        if papel == Qt.ItemDataRole.DisplayRole:
            return vista.nome
        if papel == PAPEL_DETALHE:
            origem = self._vista_de_tempo_de(vista)
            if origem is not None:  # uma vista derivada: os traços são os da vista de tempo dela
                return f"← {origem.nome}"
            n = len(vista.tracos)
            return idioma.t("{} traço" if n == 1 else "{} traços").format(n)
        if papel == Qt.ItemDataRole.ToolTipRole:
            origem = self._vista_de_tempo_de(vista)
            if origem is None:
                return idioma.t("{}: um clique abre a aba dela.").format(vista.nome)
            return idioma.t('{}: um clique abre a aba dela. Mostra os traços de "{}".').format(vista.nome, origem.nome)
        return None

    def _vista_de_tempo_de(self, vista: Vista) -> Vista | None:
        """A vista de tempo que uma vista derivada (espectro, qualidade…) segue; None numa vista de tempo."""
        alvo = getattr(vista.opcoes, "vista_de_tempo", None)
        if vista.tipo == "tempo" or not alvo:
            return None
        return next((v for v in self.projeto.vistas if v.id == alvo), None)

    # ------------------------------------------------------------------ o projeto mudou

    def _fonte_entrou(self, fonte: FonteDoProjeto, i: int) -> None:
        self.beginInsertRows(self._indice(self._fontes), i, i)
        self._fontes.filhos.insert(i, self._no_da_fonte(fonte))
        self.endInsertRows()
        self._mudou(self._fontes)
        self.atualizar_as_notas()

    def _fonte_saiu(self, fonte: FonteDoProjeto, i: int) -> None:
        self.beginRemoveRows(self._indice(self._fontes), i, i)
        del self._fontes.filhos[i]
        self.endRemoveRows()
        fonte.estadoMudou.disconnect(self._fonte_mudou)
        self._mudou(self._fontes)
        self.atualizar_as_notas()

    def _vista_entrou(self, vista: Vista, i: int) -> None:
        self.beginInsertRows(self._indice(self._vistas), i, i)
        self._vistas.filhos.insert(i, _No("vista", vista, self._vistas))
        self.endInsertRows()
        self._mudou(self._vistas)
        self._canais_mudaram()

    def _vista_saiu(self, vista: Vista, i: int) -> None:
        self.beginRemoveRows(self._indice(self._vistas), i, i)
        del self._vistas.filhos[i]
        self.endRemoveRows()
        self._mudou(self._vistas)
        self._canais_mudaram()

    def _vista_moveu(self, _vista: Vista, de: int, para: int) -> None:
        pai = self._indice(self._vistas)
        if not self.beginMoveRows(pai, de, de, pai, para + 1 if para > de else para):
            return
        self._vistas.filhos.insert(para, self._vistas.filhos.pop(de))
        self.endMoveRows()

    def _vista_mudou(self, vista: Vista, _campos) -> None:
        indice = self.indice_da_vista(vista)
        if indice.isValid():
            self.dataChanged.emit(indice, indice)

    def _traco_entrou_ou_saiu(self, vista: Vista, traco: Traco, _i: int) -> None:
        self._vista_mudou(vista, None)
        self._canal_mudou(traco)

    def _traco_mudou(self, traco: Traco, campos) -> None:
        if campos & {"cor", "aparencia"}:
            self._canal_mudou(traco)

    def _canal_mudou(self, traco: Traco) -> None:
        for no in self._fontes.filhos:
            if no.objeto.id == traco.receita.fonte:
                indice = self.indice_do_canal(no.objeto, traco.receita.canal)
                if indice.isValid():
                    self.dataChanged.emit(indice, indice, [PAPEL_CORES])

    def _canais_mudaram(self) -> None:
        for no in self._fontes.filhos:
            if no.filhos:
                pai = self._indice(no)
                self.dataChanged.emit(self.index(0, 0, pai), self.index(len(no.filhos) - 1, 0, pai), [PAPEL_CORES])

    def _fonte_mudou(self, fonte: FonteDoProjeto) -> None:
        indice = self.indice_da_fonte(fonte)
        if indice.isValid():
            self.dataChanged.emit(indice, indice)

    def _mudou(self, no: _No) -> None:
        indice = self._indice(no)
        self.dataChanged.emit(indice, indice)

    def atualizar_as_notas(self) -> None:
        """Os cadernos das pastas das fontes de novo (uma fonte entrou ou saiu, um caderno mudou): as linhas que
        saem e as que entram, sem refazer as outras (a seleção fica)."""
        novos = cadernos_das_fontes(self.projeto.fontes)
        pai = self._indice(self._notas)
        for i in reversed(range(len(self._notas.filhos))):
            if self._notas.filhos[i].objeto not in novos:
                self.beginRemoveRows(pai, i, i)
                del self._notas.filhos[i]
                self.endRemoveRows()
        for i, arquivo in enumerate(novos):
            if i >= len(self._notas.filhos) or self._notas.filhos[i].objeto != arquivo:
                self.beginInsertRows(pai, i, i)
                self._notas.filhos.insert(i, _No("nota", arquivo, self._notas))
                self.endInsertRows()
        mudaram = []
        for no in self._notas.filhos:
            n = len(caderno.ler(no.objeto))
            if self._entradas.get(no.objeto) != n:
                self._entradas[no.objeto] = n
                mudaram.append(no)
        for no in mudaram:
            indice = self._indice(no)
            self.dataChanged.emit(indice, indice)
        self._mudou(self._notas)


ICONES = {"fonte": "arquivo", "vista": "onda", "nota": "livro"}
ICONE_DO_TIPO_DE_VISTA = tipos_de_vista.ICONES
"""O ícone de cada tipo de vista: o mesmo na aba e na árvore do projeto."""
INTEGRIDADE = {
    "confere": ("ok", "ok", "CRC das amostras conferido"),
    "nao_confere": ("alerta", "erro", "o CRC das amostras NÃO confere: o arquivo foi alterado"),
    "erro": ("alerta", "aviso", "não foi possível conferir o CRC"),
    "conferindo": ("relogio", "mudo", "conferindo o CRC das amostras…"),
}


class DelegadoDaArvore(QStyledItemDelegate):
    """Desenha cada linha da árvore com o tema (o mockup A1)."""

    def sizeHint(self, opcao: QStyleOptionViewItem, indice: QModelIndex) -> QSize:
        compacta = aparencia().densidade == "compacta"  # GE-05: mais linhas na tela
        return QSize(super().sizeHint(opcao, indice).width(), ALTURA_DA_LINHA - (4 if compacta else 0))

    @staticmethod
    def _fundo(p: QPainter, t, opcao: QStyleOptionViewItem, caixa: QRectF) -> None:
        """O realce da linha: a selecionada no acento, com a barrinha à esquerda; a do mouse, de leve."""
        selecionada = bool(opcao.state & QStyle.StateFlag.State_Selected)
        if not (selecionada or opcao.state & QStyle.StateFlag.State_MouseOver):
            return
        fundo = QColor(t.acento if selecionada else t.texto)
        fundo.setAlphaF(0.13 if selecionada else 0.05)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(fundo)
        p.drawRoundedRect(caixa, 5, 5)
        if selecionada:
            p.setBrush(QColor(t.acento))
            p.drawRect(QRectF(caixa.left(), caixa.top() + 3, 2, caixa.height() - 6))

    def _icone(self, p: QPainter, t, tipo, indice: QModelIndex, x: float, meio: float) -> float:
        """Os pontos das cores (um canal) ou o ícone do tipo; devolve onde o texto começa."""
        if tipo == "canal":
            return self._pontos(p, t, indice.data(PAPEL_CORES) or [], x, meio)
        if tipo not in ICONES:
            return x
        fonte = indice.data(PAPEL_OBJETO) if tipo == "fonte" else None
        papel = "erro" if fonte is not None and fonte.esta_ausente else "texto2"
        nome = ICONES[tipo]
        if tipo == "vista":
            nome = ICONE_DO_TIPO_DE_VISTA.get(getattr(indice.data(PAPEL_OBJETO), "tipo", ""), nome)
        p.drawPixmap(int(x), int(meio - 8), icone(nome, getattr(t, papel)).pixmap(16, 16))
        return x + 16 + 7

    def paint(self, p: QPainter, opcao: QStyleOptionViewItem, indice: QModelIndex) -> None:
        t = aparencia().tema
        tipo = indice.data(PAPEL_TIPO)
        caixa = QRectF(opcao.rect).adjusted(0, 1, -4, -1)
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._fundo(p, t, opcao, caixa)
        meio = caixa.center().y()
        x = self._icone(p, t, tipo, indice, caixa.left() + 6, meio)
        fonte_texto = QFont(opcao.font)
        if tipo == "grupo":
            fonte_texto.setWeight(QFont.Weight.DemiBold)
        p.setFont(fonte_texto)
        nome = indice.data(Qt.ItemDataRole.DisplayRole) or ""
        direita = caixa.right() - 6
        # O estado da fonte, à direita: a pirâmide em construção ou a integridade.
        if tipo == "fonte":
            direita = self._estado_da_fonte(p, t, indice.data(PAPEL_OBJETO), direita, meio)
        detalhe = indice.data(PAPEL_DETALHE) or ""
        menor = QFont(opcao.font)
        menor.setPixelSize(TAMANHOS["secundario"])
        metricas_menor = QFontMetrics(menor)
        chip = indice.data(PAPEL_CHIP) if tipo == "canal" else ""
        if chip:
            direita = self._chip(p, t, chip, menor, direita, meio)
        if indice.data(PAPEL_ALCA):
            direita = self._alca(p, t, direita, meio)
        metricas = QFontMetrics(fonte_texto)
        largura_nome = metricas.horizontalAdvance(nome)
        espaco = direita - x
        if detalhe and espaco > largura_nome + 40:
            detalhe = metricas_menor.elidedText(detalhe, Qt.TextElideMode.ElideRight, int(espaco - largura_nome - 12))
            p.setFont(menor)
            p.setPen(QColor(t.mudo))
            p.drawText(
                QRectF(x, caixa.top(), direita - x, caixa.height()),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                detalhe,
            )
            espaco -= metricas_menor.horizontalAdvance(detalhe) + 12
        p.setFont(fonte_texto)
        p.setPen(QColor(t.texto))
        p.drawText(
            QRectF(x, caixa.top(), max(0.0, espaco), caixa.height()),
            Qt.AlignmentFlag.AlignVCenter,
            metricas.elidedText(nome, Qt.TextElideMode.ElideMiddle, int(max(0.0, espaco))),
        )
        p.restore()

    @staticmethod
    def _alca(p: QPainter, t: Tema, direita: float, meio: float) -> float:
        """A alça de arrastar: duas colunas de três pontos, à direita (VIS-04)."""
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(t.mudo))
        for coluna in (0, 5):
            for linha in (-5, 0, 5):
                p.drawEllipse(QRectF(direita - 8 + coluna, meio + linha - 1, 2.2, 2.2))
        return direita - 16

    @staticmethod
    def _chip(p: QPainter, t: Tema, texto: str, fonte: QFont, direita: float, meio: float) -> float:
        """O chip do papel do canal ("V", "I"), encostado à direita; devolve a nova borda direita do texto."""
        largura = max(16.0, QFontMetrics(fonte).horizontalAdvance(texto) + 8.0)
        caixa = QRectF(direita - largura, meio - 8, largura, 16)
        p.setPen(QPen(QColor(t.borda_forte), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(caixa.adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)
        p.setFont(fonte)
        p.setPen(QColor(t.texto2))
        p.drawText(caixa, Qt.AlignmentFlag.AlignCenter, texto)
        return caixa.left() - 6

    @staticmethod
    def _pontos(p: QPainter, t: Tema, cores: list[int], x: float, meio: float) -> float:
        """Um ponto por traço do canal (até 4, sobrepostos); um círculo vazado se ele não está plotado."""
        lado = 9.0
        if not cores:
            p.setPen(QPen(QColor(t.borda_forte), 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QRectF(x, meio - lado / 2, lado, lado))
            return x + lado + 8
        for k, cor in enumerate(cores[:4]):
            p.setPen(QPen(QColor(t.superficie), 1.5))
            p.setBrush(QColor(cor_do_traco(cor, t)[0]))
            p.drawEllipse(QRectF(x + 6 * k, meio - lado / 2, lado, lado))
        return x + lado + 6 * (min(len(cores), 4) - 1) + 8

    @staticmethod
    def _estado_da_fonte(p: QPainter, t: Tema, fonte: FonteDoProjeto, direita: float, meio: float) -> float:
        if fonte.progresso_da_piramide is not None:
            largura = 36.0
            trilho = QRectF(direita - largura, meio - 2, largura, 4)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(t.borda))
            p.drawRoundedRect(trilho, 2, 2)
            p.setBrush(QColor(t.acento))
            p.drawRoundedRect(QRectF(trilho.left(), trilho.top(), largura * fonte.progresso_da_piramide, 4), 2, 2)
            return direita - largura - 8
        if fonte.integridade in INTEGRIDADE:
            nome, papel, _ = INTEGRIDADE[fonte.integridade]
            p.drawPixmap(int(direita - 14), int(meio - 7), icone(nome, getattr(t, papel), 14).pixmap(14, 14))
            return direita - 14 - 8
        return direita


class PainelDoProjeto(QWidget):
    """O filtro, a árvore e, sem nada aberto, o estado vazio.

    ``canalAtivado(fonte, numero)``: duplo clique num canal (plotar). ``vistaAtivada(vista)``: clique numa vista (abrir
    a aba dela). ``selecaoMudou(tipo, objeto)``: o que está
    selecionado na árvore (o inspetor mostra). ``fecharFontePedido(fonte)``: o menu de contexto."""

    canalAtivado = Signal(object, int)
    vistaAtivada = Signal(object)
    selecaoMudou = Signal(str, object)
    fecharFontePedido = Signal(object)
    corrigirFontePedido = Signal(object)  # "Corrigir os dados da captura…"
    localizarFontePedido = Signal(object)  # uma captura ausente: "Localizar…"
    notaAtivada = Signal(object)  # o Path do anotacoes.md: abrir no editor

    def __init__(self, acao_abrir: QAction, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("painel")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        self.filtro = QLineEdit()
        self.filtro.setObjectName("filtro_projeto")
        self.filtro.setAccessibleName(self.tr("Filtrar o projeto"))
        self.filtro.setPlaceholderText(self.tr("Filtrar"))
        self.filtro.setClearButtonEnabled(True)
        aparencia().mudou.connect(self._reescrever)
        lupa = QAction(self.filtro)
        IconeDoTema(lupa, "busca", "mudo")
        self.filtro.addAction(lupa, QLineEdit.ActionPosition.LeadingPosition)
        self.vazio = EstadoVazio(
            self.tr("Nenhuma captura aberta"),
            self.tr("Abra uma captura (Ctrl+O) ou arraste um .bin, .csv ou .h5 para a janela."),
            icone_nome="arquivo",
            compacto=True,
        )
        self.arvore = QTreeView()
        self.arvore.setObjectName("arvore_projeto")
        self.arvore.setAccessibleName(self.tr("Projeto"))
        self.arvore.setHeaderHidden(True)
        self.arvore.setUniformRowHeights(True)
        self.arvore.setMouseTracking(True)
        self.arvore.setIndentation(14)
        self.arvore.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.arvore.setDragEnabled(True)  # as vistas, até a página de uma figura
        self.arvore.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.arvore.setItemDelegate(DelegadoDaArvore(self.arvore))
        self.arvore.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.arvore.customContextMenuRequested.connect(self._menu)
        self.arvore.doubleClicked.connect(self._duplo_clique)
        self.arvore.clicked.connect(self._clique)
        self.arvore.activated.connect(self._clique)  # o Enter (e, em alguns sistemas, o clique)
        self.pilha = QStackedWidget()
        self.pilha.addWidget(self.vazio)
        self.pilha.addWidget(self.arvore)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(8, 0, 8, 8)
        coluna.setSpacing(6)
        coluna.addWidget(self.filtro)
        coluna.addWidget(self.pilha, 1)
        self.filtro.textChanged.connect(self._filtrar)
        self.modelo: ArvoreDoProjeto | None = None
        self.proxy = QSortFilterProxyModel(self)
        self.proxy.setRecursiveFilteringEnabled(True)
        self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
        self.arvore.setModel(self.proxy)
        self.arvore.selectionModel().currentChanged.connect(self._atual_mudou)
        self.proxy.rowsInserted.connect(self._linhas_entraram)
        self.proxy.rowsRemoved.connect(self._atualizar_vazio)
        self._acao_abrir = acao_abrir

    def adicionar_no_pe(self, widget: QWidget) -> None:
        """Põe ``widget`` embaixo da árvore, na largura do painel (os primeiros passos, VIS-01)."""
        cast(QVBoxLayout, self.layout()).addWidget(widget)

    def _reescrever(self, _tema=None) -> None:
        """A taxa e a duração de cada captura são escritas na pintura: pintar de novo (o separador decimal pode ter
        mudado)."""
        self.arvore.viewport().update()

    def mostrar(self, projeto: Projeto) -> None:
        """Passa a mostrar ``projeto`` (um modelo novo; o antigo some com o projeto antigo)."""
        antigo = self.modelo
        self.modelo = ArvoreDoProjeto(projeto, self)
        self.proxy.setSourceModel(self.modelo)
        if antigo is not None:
            antigo.deleteLater()
        self.arvore.expandAll()
        self._atualizar_vazio()

    def selecionar_fonte(self, fonte: FonteDoProjeto) -> None:
        if self.modelo is None:
            return
        indice = self.proxy.mapFromSource(self.modelo.indice_da_fonte(fonte))
        if indice.isValid():
            self.arvore.setCurrentIndex(indice)

    def _linhas_entraram(self, pai: QModelIndex, primeira: int, ultima: int) -> None:
        # Uma fonte nova (ou o grupo) aparece aberta, com os canais à vista.
        for linha in range(primeira, ultima + 1):
            self.arvore.expand(self.proxy.index(linha, 0, pai))
        if pai.isValid():
            self.arvore.expand(pai)
        self._atualizar_vazio()

    def _atualizar_vazio(self, *_) -> None:
        projeto = self.modelo.projeto if self.modelo is not None else None
        tem_algo = projeto is not None and bool(projeto.fontes or projeto.vistas)
        self.pilha.setCurrentWidget(self.arvore if tem_algo else self.vazio)

    def _filtrar(self, texto: str) -> None:
        self.proxy.setFilterFixedString(texto)
        self.arvore.expandAll()

    def _atual_mudou(self, atual: QModelIndex, _anterior: QModelIndex) -> None:
        self.selecaoMudou.emit(atual.data(PAPEL_TIPO) or "", atual.data(PAPEL_OBJETO))

    def _clique(self, indice: QModelIndex) -> None:
        if indice.data(PAPEL_TIPO) == "vista":
            self.vistaAtivada.emit(indice.data(PAPEL_OBJETO))

    def _duplo_clique(self, indice: QModelIndex) -> None:
        if indice.data(PAPEL_TIPO) == "canal":
            fonte, numero = indice.data(PAPEL_OBJETO)
            self.canalAtivado.emit(fonte, numero)
        elif indice.data(PAPEL_TIPO) == "nota":
            self.notaAtivada.emit(indice.data(PAPEL_OBJETO))

    def _menu(self, ponto) -> None:
        indice = self.arvore.indexAt(ponto)
        tipo, objeto = indice.data(PAPEL_TIPO), indice.data(PAPEL_OBJETO)
        menu = QMenu(self)
        if tipo == "canal":
            fonte, numero = objeto
            menu.addAction(self.tr("Plotar na vista ativa"), lambda: self.canalAtivado.emit(fonte, numero))
        elif tipo == "fonte":
            if objeto.esta_ausente:
                menu.addAction(self.tr("Localizar a captura…"), lambda: self.localizarFontePedido.emit(objeto))
            else:
                menu.addAction(self.tr("Corrigir os dados da captura…"), lambda: self.corrigirFontePedido.emit(objeto))
            menu.addAction(self.tr("Fechar a captura"), lambda: self.fecharFontePedido.emit(objeto))
        elif tipo == "nota":
            menu.addAction(self.tr("Abrir no editor"), lambda: self.notaAtivada.emit(objeto))
        else:
            menu.addAction(self._acao_abrir)
        menu.exec(self.arvore.viewport().mapToGlobal(ponto))
