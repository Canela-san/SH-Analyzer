"""A tela de configurações (docs/gui-plan.md, GE-05): as seções à esquerda (Aparência, Números, Unidades, Pastas,
Cache, Atualizações e Sobre: a versão e os créditos, ``sobre.py``) e a página de cada uma à direita. Cada mudança vale na hora e fica gravada (``preferencias.py``): não há "Aplicar" nem
"Cancelar".

Abre pelo botão de ajustes da barra superior, por Ctrl+, e pela paleta de comandos. É uma janela só por janela
principal (:meth:`JanelaPrincipal.abrir_configuracoes`), não modal: dá para ver o efeito de uma mudança no gráfico
com ela aberta.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QIcon, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QKeySequenceEdit,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QSpinBox,
    QStackedWidget,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from shiboken6 import isValid

from .. import idioma, preferencias
from .. import tela_de_carregamento as carregamento
from ..ajuda import botao_de_ajuda
from ..componentes.barra_da_vista import avisos as avisos_da_barra
from ..componentes.barra_da_vista import mudar_nomes_nas_ferramentas, nomes_nas_ferramentas
from ..componentes.basicos import Botao, Segmentado
from ..componentes.numeros import formatar_bytes, formatar_duracao, formatar_si
from ..componentes.toast import Toast
from ..dados import unidades
from ..graficos.faixa import prefixos_nos_eixos
from ..graficos.opengl import opengl_disponivel
from ..tema.aplicar import DENSIDADES, MODOS, MOVIMENTOS, aparencia
from ..tema.fontes import familias_disponiveis, fonte_escolhida
from ..tema.icones import icone
from ..tema.tokens import ACENTOS, CONTRASTES, NOMES_DOS_ACENTOS, TAMANHOS, TEMAS, variante
from .sobre import PaginaSobre

GIB = 1024**3
LIMITE_MAXIMO_GIB = 4096


def _amostra(cor: str, borda: str) -> QIcon:
    """O quadradinho da cor de acento na lista."""
    pixmap = QPixmap(14, 14)
    pixmap.fill(QColor(0, 0, 0, 0))
    pintor = QPainter(pixmap)
    pintor.setRenderHint(QPainter.RenderHint.Antialiasing)
    pintor.setPen(QColor(borda))
    pintor.setBrush(QColor(cor))
    pintor.drawRoundedRect(1, 1, 12, 12, 3, 3)
    pintor.end()
    return QIcon(pixmap)


def _dica(texto: str) -> QLabel:
    """O texto que explica uma configuração, embaixo dela, na cor secundária."""
    rotulo = QLabel(texto)
    rotulo.setObjectName("subtitulo_inspetor")
    rotulo.setWordWrap(True)
    return rotulo


class DialogoDeConfiguracoes(QDialog):
    """``janela``: a ``JanelaPrincipal`` (os serviços do cache e as perguntas ao usuário)."""

    SECOES = ("aparencia", "numeros", "unidades", "atalhos", "pastas", "cache", "atualizacoes", "sobre")

    def __init__(self, janela):
        super().__init__(janela)
        self.janela = janela
        self.setObjectName("dialogo_configuracoes")
        self.setWindowTitle(self.tr("Configurações"))
        self.resize(760, 520)

        self.secoes = QListWidget()
        self.secoes.setObjectName("secoes_configuracoes")
        self.secoes.setIconSize(QSize(16, 16))
        self.paginas = QStackedWidget()
        paginas = {"aparencia": (self.tr("Aparência"), "sol", self._pagina_aparencia()),
                   "numeros": (self.tr("Números"), "regua", self._pagina_numeros()),
                   "unidades": (self.tr("Unidades"), "chip", self._pagina_unidades()),
                   "atalhos": (self.tr("Atalhos"), "raio", self._pagina_atalhos()),
                   "pastas": (self.tr("Pastas"), "pasta", self._pagina_pastas()),
                   "cache": (self.tr("Cache"), "disco", self._pagina_cache()),
                   "atualizacoes": (self.tr("Atualizações"), "baixar", self._pagina_atualizacoes()),
                   "sobre": (self.tr("Sobre"), "info", self._pagina_sobre())}
        self._icones: list[tuple[QListWidgetItem, str]] = []
        for nome in self.SECOES:
            titulo, nome_do_icone, pagina = paginas[nome]
            item = QListWidgetItem(titulo)
            item.setData(Qt.ItemDataRole.UserRole, nome)
            self.secoes.addItem(item)
            self._icones.append((item, nome_do_icone))
            self.paginas.addWidget(pagina)
        self.secoes.currentRowChanged.connect(self.paginas.setCurrentIndex)
        self.secoes.currentRowChanged.connect(self._pagina_mudou)

        fechar = Botao(self.tr("Fechar"), "secundario")
        fechar.setObjectName("fechar_configuracoes")
        fechar.clicked.connect(self.close)
        rodape = QHBoxLayout()
        rodape.addWidget(botao_de_ajuda("configuracoes"))
        rodape.addStretch(1)
        rodape.addWidget(fechar)
        corpo = QHBoxLayout()
        corpo.setSpacing(16)
        corpo.addWidget(self.secoes)
        corpo.addWidget(self.paginas, 1)
        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(16, 16, 16, 12)
        coluna.addLayout(corpo, 1)
        coluna.addLayout(rodape)

        aparencia().mudou.connect(self._tema_mudou)
        self._tema_mudou()
        self.secoes.setCurrentRow(0)

    def mostrar_secao(self, nome: str) -> None:
        self.secoes.setCurrentRow(self.SECOES.index(nome))

    @property
    def secao(self) -> str:
        return self.SECOES[self.secoes.currentRow()]

    # ------------------------------------------------------------------ as páginas

    def _pagina(self, titulo: str) -> tuple[QWidget, QFormLayout]:
        pagina = QWidget()
        coluna = QVBoxLayout(pagina)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(12)
        cabecalho = QLabel(titulo)
        fonte = cabecalho.font()
        fonte.setPixelSize(TAMANHOS["titulo_painel"])
        fonte.setWeight(fonte.Weight.DemiBold)
        cabecalho.setFont(fonte)
        coluna.addWidget(cabecalho)
        formulario = QFormLayout()
        formulario.setLabelAlignment(Qt.AlignmentFlag.AlignLeft)
        formulario.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        formulario.setHorizontalSpacing(16)
        formulario.setVerticalSpacing(10)
        coluna.addLayout(formulario)
        coluna.addStretch(1)
        return pagina, formulario

    @staticmethod
    def _com_dica(campo: QWidget, dica: str) -> QWidget:
        caixa = QWidget()
        coluna = QVBoxLayout(caixa)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(4)
        linha = QHBoxLayout()
        linha.setContentsMargins(0, 0, 0, 0)
        linha.addWidget(campo)
        linha.addStretch(1)
        coluna.addLayout(linha)
        coluna.addWidget(_dica(dica))
        return caixa

    def _tela_de_carregamento_escolhida(self, _indice: int) -> None:
        estilo = self.tela_de_carregamento.currentData()
        preferencias.mudar_tela_de_carregamento(estilo)
        self.ver_a_tela.setEnabled(estilo != "nenhuma")
        self._ver_a_tela_de_carregamento()

    def _ver_a_tela_de_carregamento(self) -> None:
        """A prévia do estilo escolhido, sobre a janela (a de antes, se ainda aberta, fecha)."""
        anterior = getattr(self, "previa_da_tela", None)
        if anterior is not None and isValid(anterior):
            anterior.close()
        self.previa_da_tela = carregamento.mostrar_previa(self.tela_de_carregamento.currentData(), self.window())

    def _pagina_aparencia(self) -> QWidget:
        pagina, formulario = self._pagina(self.tr("Aparência"))
        self.tema = Segmentado([self.tr("Do sistema"), self.tr("Escuro"), self.tr("Claro")],
                               MODOS.index(aparencia().modo))
        self.tema.escolhaMudou.connect(lambda i: preferencias.mudar_tema(MODOS[i]))
        formulario.addRow(self.tr("Tema"), self._com_dica(
            self.tema, self.tr("O do sistema segue o claro ou o escuro do sistema operacional.")))
        self.tela_de_carregamento = QComboBox()
        self.tela_de_carregamento.setObjectName("tela_de_carregamento")
        for estilo in carregamento.ESTILOS:
            self.tela_de_carregamento.addItem(self.tr(carregamento.NOMES[estilo]), estilo)
        self.tela_de_carregamento.setCurrentIndex(
            carregamento.ESTILOS.index(preferencias.tela_de_carregamento_salva()))
        self.tela_de_carregamento.activated.connect(self._tela_de_carregamento_escolhida)
        self.ver_a_tela = Botao(self.tr("Ver"), "fantasma", "olho")
        self.ver_a_tela.setObjectName("ver_a_tela_de_carregamento")
        self.ver_a_tela.setToolTip(self.tr("Mostra a tela de carregamento escolhida por alguns segundos (um clique "
                                           "a fecha)"))
        self.ver_a_tela.clicked.connect(self._ver_a_tela_de_carregamento)
        self.ver_a_tela.setEnabled(preferencias.tela_de_carregamento_salva() != "nenhuma")
        escolha = QWidget()
        linha_da_tela = QHBoxLayout(escolha)
        linha_da_tela.setContentsMargins(0, 0, 0, 0)
        linha_da_tela.setSpacing(8)
        linha_da_tela.addWidget(self.tela_de_carregamento)
        linha_da_tela.addWidget(self.ver_a_tela)
        formulario.addRow(self.tr("Tela de carregamento"), self._com_dica(
            escolha, self.tr("A animação enquanto o aplicativo carrega, na partida: a janela aparece já pronta. "
                             "Segue o tema e o movimento. Nenhuma: a janela na hora, terminando de carregar já na "
                             "tela. Vale na próxima partida.")))
        self.acento = QComboBox()
        self.acento.setObjectName("cor_de_acento")
        for nome in ACENTOS:
            self.acento.addItem(self.tr(NOMES_DOS_ACENTOS[nome]), nome)
        self.acento.setCurrentIndex(list(ACENTOS).index(aparencia().acento))
        self.acento.activated.connect(lambda _i: preferencias.mudar_acento(self.acento.currentData()))
        formulario.addRow(self.tr("Cor de acento"), self._com_dica(
            self.acento, self.tr("A cor da seleção, do foco e da ação principal, nos dois temas (os traços dos "
                                 "gráficos ficam com as cores deles).")))
        self.contraste = Segmentado([self.tr("Do sistema"), self.tr("Normal"), self.tr("Alto")],
                                    CONTRASTES.index(aparencia().contraste))
        self.contraste.setObjectName("contraste")
        self.contraste.escolhaMudou.connect(lambda i: preferencias.mudar_contraste(CONTRASTES[i]))
        formulario.addRow(self.tr("Contraste"), self._com_dica(
            self.contraste, self.tr("Alto: o fundo preto (ou branco, no tema claro), o texto branco (ou preto) e as "
                                    "bordas e a grade bem marcadas. O do sistema segue a opção de acessibilidade do "
                                    "sistema operacional.")))
        self.fontes: dict[str, QComboBox] = {}
        for papel, rotulo, dica in (
                ("interface", self.tr("Fonte da interface"), self.tr("Os textos, os menus e os painéis.")),
                ("mono", self.tr("Fonte dos números"), self.tr("Os números dos eixos dos gráficos."))):
            caixa = QComboBox()
            caixa.setObjectName(f"fonte_{papel}")
            familias = familias_disponiveis(papel)
            caixa.addItems(familias)
            if fonte_escolhida(papel) in familias:
                caixa.setCurrentText(fonte_escolhida(papel))
            caixa.setEnabled(bool(familias))
            caixa.textActivated.connect(lambda familia, p=papel: preferencias.mudar_fonte(p, familia))
            self.fontes[papel] = caixa
            formulario.addRow(rotulo, self._com_dica(caixa, dica))
        largura = max(c.sizeHint().width() for c in self.fontes.values())    # as duas da mesma largura
        for caixa in self.fontes.values():
            caixa.setMinimumWidth(largura)
        self.movimento = Segmentado([self.tr("Do sistema"), self.tr("Reduzido"), self.tr("Normal")],
                                    MOVIMENTOS.index(aparencia().movimento))
        self.movimento.escolhaMudou.connect(lambda i: preferencias.mudar_movimento(MOVIMENTOS[i]))
        formulario.addRow(self.tr("Movimento"), self._com_dica(
            self.movimento, self.tr("Reduzido: nada desliza nem esmaece (as mensagens aparecem e somem de uma vez). "
                                    "O do sistema segue a opção de acessibilidade do sistema operacional.")))
        self.densidade = Segmentado([self.tr("Confortável"), self.tr("Compacta")],
                                    DENSIDADES.index(aparencia().densidade))
        self.densidade.escolhaMudou.connect(lambda i: preferencias.mudar_densidade(DENSIDADES[i]))
        formulario.addRow(self.tr("Densidade"), self._com_dica(
            self.densidade, self.tr("Compacta: os controles com menos espaço em cima e embaixo, para caber mais na "
                                    "tela (num notebook, por exemplo). Vale na hora.")))
        self.nomes_nas_ferramentas = QCheckBox(self.tr("Nomes ao lado dos ícones"))
        self.nomes_nas_ferramentas.setObjectName("nomes_nas_ferramentas")
        self.nomes_nas_ferramentas.setChecked(nomes_nas_ferramentas())
        self.nomes_nas_ferramentas.toggled.connect(mudar_nomes_nas_ferramentas)
        avisos_da_barra().nomesMudaram.connect(self._mostrar_os_nomes)
        formulario.addRow(self.tr("Ferramentas das vistas"), self._com_dica(
            self.nomes_nas_ferramentas, self.tr("O padrão é só o ícone (o nome aparece na dica). Também no clique "
                                                "direito na barra de uma vista. Vale na hora.")))
        self.escala = QComboBox()
        self.escala.setObjectName("escala_da_interface")
        for e in preferencias.ESCALAS:
            self.escala.addItem(f"{e} %", e)
        self.escala.setCurrentIndex(preferencias.ESCALAS.index(preferencias.escala_salva()))
        self.escala.activated.connect(lambda _i: self._mudar_escala(self.escala.currentData()))
        self.reabrir = Botao(self.tr("Reabrir agora"), "secundario")
        self.reabrir.setObjectName("reabrir_o_aplicativo")
        self.reabrir.clicked.connect(lambda: self.janela.reabrir())
        linha = QHBoxLayout()
        linha.setContentsMargins(0, 0, 0, 0)
        linha.addWidget(self.escala)
        linha.addWidget(self.reabrir)
        linha.addStretch(1)
        caixa = QWidget()
        caixa.setLayout(linha)
        formulario.addRow(self.tr("Escala"), self._com_dica(
            caixa, self.tr("O tamanho de tudo na interface: maior no projetor ou num monitor 4K. Vale ao reabrir o "
                           "aplicativo (Ctrl+= e Ctrl+− também mudam).")))
        self.idioma = QComboBox()
        self.idioma.setObjectName("idioma_da_interface")
        for chave, nome in idioma.IDIOMAS.items():
            self.idioma.addItem(self.tr("O do sistema") if chave == "sistema" else nome, chave)
        self.idioma.setCurrentIndex(max(0, self.idioma.findData(idioma.escolha_gravada())))
        self.idioma.activated.connect(lambda _i: self._mudar_idioma(self.idioma.currentData()))
        formulario.addRow(self.tr("Idioma"), self._com_dica(
            self.idioma, self.tr("A língua dos textos, dos menus e dos painéis. Vale ao reabrir o aplicativo; o do "
                                 "sistema usa o português num sistema em português e o inglês nos outros.")))
        self._mostrar_a_escala()
        return pagina

    def _mostrar_os_nomes(self, ligados: bool) -> None:
        if isValid(self.nomes_nas_ferramentas) and self.nomes_nas_ferramentas.isChecked() != ligados:
            self.nomes_nas_ferramentas.blockSignals(True)
            self.nomes_nas_ferramentas.setChecked(ligados)
            self.nomes_nas_ferramentas.blockSignals(False)

    def _mudar_escala(self, escala: int) -> None:
        preferencias.mudar_escala(escala)
        self._mostrar_a_escala()

    def _mudar_idioma(self, escolha: str) -> None:
        idioma.mudar_idioma(escolha)
        self._mostrar_a_escala()

    def _mostrar_a_escala(self) -> None:
        """O "Reabrir agora" aparece quando a escala ou o idioma gravados não são os que a interface usa."""
        self.reabrir.setVisible(preferencias.escala_salva() != preferencias.escala_em_uso()
                                or idioma.muda_ao_reabrir())

    # ------------------------------------------------------------------ os atalhos

    def _pagina_atalhos(self) -> QWidget:
        """Os atalhos de cada ação da janela: o campo grava a tecla apertada; um atalho de outra ação avisa e
        oferece trocar; "Padrão" volta o de fábrica (componentes/atalhos.py)."""
        pagina = QWidget()
        coluna = QVBoxLayout(pagina)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(8)
        cabecalho = QLabel(self.tr("Atalhos"))
        fonte = cabecalho.font()
        fonte.setPixelSize(TAMANHOS["titulo_painel"])
        fonte.setWeight(fonte.Weight.DemiBold)
        cabecalho.setFont(fonte)
        coluna.addWidget(cabecalho)
        self.busca_de_atalhos = QLineEdit()
        self.busca_de_atalhos.setObjectName("busca_de_atalhos")
        self.busca_de_atalhos.setPlaceholderText(self.tr("Buscar um comando…"))
        self.busca_de_atalhos.textChanged.connect(self._filtrar_atalhos)
        coluna.addWidget(self.busca_de_atalhos)
        gerente = self.janela.gerente_de_atalhos
        nomes = sorted(gerente.acoes, key=lambda n: gerente.acoes[n].text().replace("&", "").lower())
        nomes = [n for n in nomes if gerente.acoes[n].text().strip()]
        self.tabela_de_atalhos = QTableWidget(len(nomes), 3)
        self.tabela_de_atalhos.setObjectName("tabela_de_atalhos_editaveis")
        self.tabela_de_atalhos.setHorizontalHeaderLabels([self.tr("Comando"), self.tr("Atalho"), ""])
        self.tabela_de_atalhos.verticalHeader().hide()
        self.tabela_de_atalhos.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.tabela_de_atalhos.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        cabecalho_da_tabela = self.tabela_de_atalhos.horizontalHeader()
        cabecalho_da_tabela.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        cabecalho_da_tabela.setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        cabecalho_da_tabela.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.tabela_de_atalhos.setColumnWidth(1, 170)
        self.campos_de_atalho: dict[str, QKeySequenceEdit] = {}
        for i, nome in enumerate(nomes):
            acao = gerente.acoes[nome]
            item = QTableWidgetItem(acao.text().replace("&", ""))
            item.setData(Qt.ItemDataRole.UserRole, nome)
            item.setToolTip(acao.property("dica_sem_atalho") or "")
            self.tabela_de_atalhos.setItem(i, 0, item)
            campo = QKeySequenceEdit(acao.shortcut())
            campo.setObjectName(f"atalho_{nome}")
            campo.setMaximumSequenceLength(1)
            campo.setClearButtonEnabled(True)
            campo.editingFinished.connect(lambda n=nome: self._mudar_atalho(n))
            self.campos_de_atalho[nome] = campo
            self.tabela_de_atalhos.setCellWidget(i, 1, campo)
            padrao = QPushButton(self.tr("Padrão"))
            padrao.setObjectName(f"atalho_padrao_{nome}")
            padrao.setFlat(True)
            padrao.clicked.connect(lambda _=False, n=nome: self._atalho_padrao(n))
            self.tabela_de_atalhos.setCellWidget(i, 2, padrao)
        coluna.addWidget(self.tabela_de_atalhos, 1)
        self.aviso_de_atalho = QLabel()
        self.aviso_de_atalho.setObjectName("aviso_de_atalho")
        self.aviso_de_atalho.setWordWrap(True)
        self.trocar_atalho = Botao(self.tr("Trocar"), "secundario")
        self.trocar_atalho.setObjectName("trocar_atalho")
        self.trocar_atalho.clicked.connect(self._trocar_atalho)
        linha = QHBoxLayout()
        linha.addWidget(self.aviso_de_atalho, 1)
        linha.addWidget(self.trocar_atalho)
        coluna.addLayout(linha)
        todos = Botao(self.tr("Voltar todos ao padrão"), "fantasma")
        todos.setObjectName("atalhos_todos_padrao")
        todos.clicked.connect(self._todos_os_atalhos_padrao)
        rodape = QHBoxLayout()
        rodape.addStretch(1)
        rodape.addWidget(todos)
        coluna.addLayout(rodape)
        self._pendente: tuple[str, QKeySequence] | None = None
        self._mostrar_aviso_de_atalho(None)
        gerente.mudou.connect(self._atalho_mudou)
        return pagina

    def _filtrar_atalhos(self, texto: str) -> None:
        alvo = texto.strip().lower()
        for i in range(self.tabela_de_atalhos.rowCount()):
            nome = self.tabela_de_atalhos.item(i, 0).text().lower()
            atalho = self.campos_de_atalho[self.tabela_de_atalhos.item(i, 0).data(Qt.ItemDataRole.UserRole)]
            self.tabela_de_atalhos.setRowHidden(
                i, bool(alvo) and alvo not in nome and alvo not in atalho.keySequence().toString().lower())

    def _mudar_atalho(self, nome: str) -> None:
        gerente = self.janela.gerente_de_atalhos
        sequencia = self.campos_de_atalho[nome].keySequence()
        if sequencia.toString() == gerente.atalho(nome).toString():
            return
        outro = gerente.definir(nome, sequencia)
        if outro is not None:
            self._pendente = (nome, sequencia)
            self._mostrar_aviso_de_atalho(self.tr("{0} já é o atalho de \"{1}\". Trocar deixa \"{1}\" sem atalho.")
                                          .format(sequencia.toString(QKeySequence.SequenceFormat.NativeText),
                                                  gerente.acoes[outro].text().replace("&", "")))
            self.campos_de_atalho[nome].setKeySequence(gerente.atalho(nome))
        else:
            self._mostrar_aviso_de_atalho(None)

    def _trocar_atalho(self) -> None:
        if self._pendente is not None:
            nome, sequencia = self._pendente
            self.janela.gerente_de_atalhos.definir(nome, sequencia, trocar=True)
        self._mostrar_aviso_de_atalho(None)

    def _atalho_padrao(self, nome: str) -> None:
        outro = self.janela.gerente_de_atalhos.definir(nome, None)
        if outro is not None:
            self._pendente = (nome, self.janela.gerente_de_atalhos.padroes[nome][0])
            self._mostrar_aviso_de_atalho(self.tr("O padrão agora é o atalho de \"{}\".").format(
                self.janela.gerente_de_atalhos.acoes[outro].text().replace("&", "")))

    def _todos_os_atalhos_padrao(self) -> None:
        self.janela.gerente_de_atalhos.voltar_todos()
        self._mostrar_aviso_de_atalho(None)

    def _atalho_mudou(self, nome: str) -> None:
        campo = self.campos_de_atalho.get(nome)
        if campo is not None and isValid(campo):
            campo.setKeySequence(self.janela.gerente_de_atalhos.atalho(nome))

    def _mostrar_aviso_de_atalho(self, texto: str | None) -> None:
        if texto is None:
            self._pendente = None
        self.aviso_de_atalho.setText(texto or "")
        self.aviso_de_atalho.setVisible(bool(texto))
        self.trocar_atalho.setVisible(bool(texto))

    def _pagina_numeros(self) -> QWidget:
        pagina, formulario = self._pagina(self.tr("Números"))
        separadores = (",", ".")
        self.separador = Segmentado([self.tr("Vírgula"), self.tr("Ponto")],
                                    separadores.index(preferencias.separador_salvo()))
        self.separador.escolhaMudou.connect(lambda i: self._mudar_separador(separadores[i]))
        formulario.addRow(self.tr("Separador decimal"), self._com_dica(
            self.separador, self.tr("Como os números aparecem na tela e são copiados para uma planilha (a vírgula, "
                                    "para uma em português; o ponto, para uma em inglês). Os campos aceitam os "
                                    "dois.")))
        self.exemplo = QLabel()
        self.exemplo.setObjectName("exemplo_numeros")
        formulario.addRow(self.tr("Exemplo"), self.exemplo)
        self.prefixos = Segmentado([self.tr("Automáticos"), self.tr("Desligados")], 0 if prefixos_nos_eixos() else 1)
        self.prefixos.escolhaMudou.connect(lambda i: preferencias.mudar_prefixos_nos_eixos(i == 0))
        formulario.addRow(self.tr("Prefixos nos eixos"), self._com_dica(
            self.prefixos, self.tr("Os eixos dos gráficos escolhem o prefixo do SI pela faixa visível (a tensão em "
                                   "mV, a frequência em kHz); desligados, os números ficam na unidade (0,0012 V). O "
                                   "tempo vai até o segundo.")))
        self.opengl = Segmentado([self.tr("Desligado"), self.tr("Ligado")], 1 if preferencias.opengl_salvo() else 0)
        self.opengl.setObjectName("opengl_dos_graficos")
        self.opengl.escolhaMudou.connect(lambda i: preferencias.mudar_opengl(i == 1))
        disponivel = opengl_disponivel()
        dica = self.tr("Os gráficos desenhados pela placa de vídeo: ajuda com muitos traços ao vivo. Desligue se o "
                       "gráfico piscar ou ficar preto (um driver de vídeo antigo). Vale na hora.")
        if not disponivel:
            self.opengl.setEnabled(preferencias.opengl_salvo())          # ligado e sem OpenGL: dá para desligar
            dica = self.tr("Este computador não abriu um contexto OpenGL (sem placa de vídeo, ou numa sessão "
                           "remota): os gráficos desenham sem ele.")
        formulario.addRow(self.tr("OpenGL nos gráficos"), self._com_dica(self.opengl, dica))
        self._escrever_exemplo()
        return pagina

    def _pagina_unidades(self) -> QWidget:
        pagina, _formulario = self._pagina(self.tr("Unidades"))
        coluna = pagina.layout()
        coluna.takeAt(coluna.count() - 1)                     # sem o espaço do fim: as tabelas esticam
        coluna.addWidget(_dica(self.tr(
            "Um traço aceita qualquer unidade digitada no inspetor. As suas, daqui, entram na lista com a grandeza "
            "e dizem se levam o prefixo do SI na escrita (1,5 mV) ou não (23,5 °C).")))

        self.tabela_unidades = self._tabela([self.tr("Símbolo"), self.tr("Grandeza"), self.tr("Prefixo do SI")], 1)
        self.tabela_unidades.setObjectName("tabela_unidades")
        self.tabela_unidades.itemSelectionChanged.connect(
            lambda: self.remover_unidade.setEnabled(bool(self.tabela_unidades.selectionModel().selectedRows())))
        coluna.addWidget(QLabel(self.tr("As suas")))
        coluna.addWidget(self.tabela_unidades, 1)

        self.novo_simbolo = QLineEdit()
        self.novo_simbolo.setObjectName("novo_simbolo")
        self.novo_simbolo.setPlaceholderText(self.tr("símbolo (ppm)"))
        self.novo_simbolo.setMaxLength(unidades.TAMANHO_MAXIMO)
        self.nova_grandeza = QLineEdit()
        self.nova_grandeza.setObjectName("nova_grandeza")
        self.nova_grandeza.setPlaceholderText(self.tr("grandeza (concentração)"))
        self.nova_grandeza.setMaxLength(unidades.TAMANHO_MAXIMO_DA_GRANDEZA)
        self.novo_com_prefixo = QCheckBox(self.tr("Leva prefixo do SI"))
        self.adicionar_unidade = Botao(self.tr("Adicionar"), "secundario")
        self.adicionar_unidade.setObjectName("adicionar_unidade")
        self.adicionar_unidade.clicked.connect(self._adicionar_unidade)
        for campo in (self.novo_simbolo, self.nova_grandeza):
            campo.returnPressed.connect(self._adicionar_unidade)
            campo.textEdited.connect(lambda _t: self._avisar_unidade(""))
            # O exemplo da dica inteiro, em qualquer fonte e língua.
            campo.setMinimumWidth(campo.fontMetrics().horizontalAdvance(campo.placeholderText()) + 24)
        self.remover_unidade = Botao(self.tr("Remover"), "secundario")
        self.remover_unidade.setObjectName("remover_unidade")
        self.remover_unidade.setEnabled(False)
        self.remover_unidade.clicked.connect(self._remover_unidades)
        linha = QHBoxLayout()
        linha.setSpacing(8)
        linha.addWidget(self.novo_simbolo, 1)
        linha.addWidget(self.nova_grandeza, 2)
        linha.addWidget(self.novo_com_prefixo)
        linha.addWidget(self.adicionar_unidade)
        linha.addWidget(self.remover_unidade)
        coluna.addLayout(linha)
        self.motivo_unidade = QLabel()
        self.motivo_unidade.setObjectName("aviso_inspetor")
        self.motivo_unidade.setWordWrap(True)
        self.motivo_unidade.hide()
        coluna.addWidget(self.motivo_unidade)

        self.tabela_catalogo = self._tabela([self.tr("Símbolo"), self.tr("Grandeza"), self.tr("Converte em")], 2)
        self.tabela_catalogo.setObjectName("tabela_catalogo")
        coluna.addWidget(QLabel(self.tr("Do catálogo (e os múltiplos das que levam prefixo: mV, mA, kPa)")))
        coluna.addWidget(self.tabela_catalogo, 2)
        self._mostrar_catalogo()
        self._mostrar_unidades()
        return pagina

    @staticmethod
    def _tabela(colunas: list[str], que_estica: int) -> QTableWidget:
        """Uma tabela só de leitura, de linhas inteiras; as colunas na largura do conteúdo, menos ``que_estica``."""
        tabela = QTableWidget(0, len(colunas))
        tabela.setHorizontalHeaderLabels(colunas)
        tabela.verticalHeader().hide()
        tabela.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        tabela.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        tabela.setShowGrid(False)
        cabecalho = tabela.horizontalHeader()
        cabecalho.setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        cabecalho.setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
        cabecalho.setSectionResizeMode(que_estica, QHeaderView.ResizeMode.Stretch)
        return tabela

    def _preencher(self, tabela: QTableWidget, linhas) -> None:
        tabela.setRowCount(0)
        for linha in linhas:
            i = tabela.rowCount()
            tabela.insertRow(i)
            for j, texto in enumerate(linha):
                tabela.setItem(i, j, QTableWidgetItem(texto))

    def _mostrar_catalogo(self) -> None:
        self._preencher(self.tabela_catalogo, ((u.simbolo, u.grandeza, ", ".join(unidades.da_mesma_familia(u.simbolo)))
                                               for u in unidades.CATALOGO))

    def _mostrar_unidades(self) -> None:
        self._preencher(self.tabela_unidades, ((u.simbolo, u.grandeza, self.tr("sim") if u.prefixos else self.tr("não"))
                                               for u in unidades.proprias()))
        self.remover_unidade.setEnabled(False)

    def _adicionar_unidade(self) -> None:
        try:
            nova = unidades.propria(self.novo_simbolo.text(), self.nova_grandeza.text(), self.novo_com_prefixo.isChecked())
        except unidades.UnidadeInvalida as e:
            self._avisar_unidade(str(e))
            return
        if unidades.procurar(nova.simbolo) is not None:
            self._avisar_unidade(self.tr("{} já está nas suas").format(nova.simbolo))
            return
        preferencias.mudar_unidades((*unidades.proprias(), nova))
        self.novo_simbolo.clear()
        self.nova_grandeza.clear()
        self.novo_com_prefixo.setChecked(False)
        self._avisar_unidade("")
        self._mostrar_unidades()

    def _avisar_unidade(self, motivo: str) -> None:
        """O motivo de uma unidade recusada, embaixo dos campos (sem um, a linha some)."""
        self.motivo_unidade.setText(motivo)
        self.motivo_unidade.setVisible(bool(motivo))

    def _remover_unidades(self) -> None:
        """Tira as selecionadas da lista; os traços que as usam ficam com elas (o símbolo vale sem estar na lista),
        só sem a grandeza."""
        linhas = {i.row() for i in self.tabela_unidades.selectionModel().selectedRows()}
        preferencias.mudar_unidades(u for i, u in enumerate(unidades.proprias()) if i not in linhas)
        self._mostrar_unidades()

    def _pagina_pastas(self) -> QWidget:
        pagina, formulario = self._pagina(self.tr("Pastas"))
        dicas = {
            "dados": self.tr("Onde o diálogo de abrir começa quando não há um projeto aberto ($DADOS). Sem uma "
                             "escolhida, vale a do recente mais novo."),
            "sondas": self.tr("Onde ficam os perfis das sondas registradas nas capturas (<id>.json). Vale para as "
                              "capturas abertas daqui em diante: as já abertas mantêm o perfil que acharam."),
            "cache": self.tr("As pirâmides das capturas e os traços transformados (refeitos quando faltam). Os "
                             "arquivos da pasta antiga ficam lá: limpe o cache antes de trocar, se quiser apagá-los."),
        }
        rotulos = {"dados": self.tr("Dados"), "sondas": self.tr("Sondas"), "cache": self.tr("Cache")}
        self.reabrir_o_ultimo = QCheckBox(self.tr("Reabrir o último projeto ao abrir o SH-Analyzer"))
        self.reabrir_o_ultimo.setObjectName("reabrir_o_ultimo_projeto")
        self.reabrir_o_ultimo.setChecked(preferencias.reabrir_o_ultimo_projeto())
        self.reabrir_o_ultimo.toggled.connect(preferencias.mudar_reabrir_o_ultimo_projeto)
        formulario.addRow(self.tr("Na partida"), self._com_dica(
            self.reabrir_o_ultimo,
            self.tr("O recente mais novo, se ele ainda existir. Abrir por um arquivo (o duplo clique num .shproj) e "
                    "a recuperação depois de uma queda vêm antes.")))
        self.campos_de_pasta: dict[str, QLineEdit] = {}
        self.botoes_de_padrao: dict[str, Botao] = {}
        for nome in preferencias.PASTAS:
            campo = QLineEdit()
            campo.setObjectName(f"pasta_{nome}")
            campo.setReadOnly(True)
            escolher = Botao(self.tr("Escolher…"), "secundario", "pasta")
            escolher.setObjectName(f"escolher_pasta_{nome}")
            escolher.clicked.connect(lambda _=False, n=nome: self._escolher_pasta(n))
            padrao = Botao(self.tr("Padrão"), "fantasma")
            padrao.setObjectName(f"padrao_pasta_{nome}")
            padrao.clicked.connect(lambda _=False, n=nome: self._mudar_pasta(n, None))
            self.campos_de_pasta[nome], self.botoes_de_padrao[nome] = campo, padrao
            caixa = QWidget()
            coluna = QVBoxLayout(caixa)
            coluna.setContentsMargins(0, 0, 0, 0)
            coluna.setSpacing(4)
            linha = QHBoxLayout()
            linha.setContentsMargins(0, 0, 0, 0)
            linha.addWidget(campo, 1)
            linha.addWidget(escolher)
            linha.addWidget(padrao)
            coluna.addLayout(linha)
            coluna.addWidget(_dica(dicas[nome]))
            formulario.addRow(rotulos[nome], caixa)
            self._mostrar_pasta(nome)
        return pagina

    def _pagina_cache(self) -> QWidget:
        pagina, formulario = self._pagina(self.tr("Cache"))
        dicas = {"piramides": self.tr("Os resumos das capturas que deixam a navegação imediata."),
                 "materializacoes": self.tr("Os traços com transformações, calculados na captura inteira."),
                 "pacotes": self.tr("As capturas extraídas dos pacotes .zpaq.tar abertos.")}
        rotulos = {"piramides": self.tr("Pirâmides"), "materializacoes": self.tr("Traços transformados"),
                   "pacotes": self.tr("Pacotes extraídos")}
        self.usos: dict[str, QLabel] = {}
        self.limites: dict[str, QSpinBox] = {}
        self.botoes_de_limpar: dict[str, Botao] = {}
        for nome in preferencias.CACHES:
            limite = QSpinBox()
            limite.setObjectName(f"limite_{nome}")
            limite.setRange(max(1, -(-preferencias.LIMITE_MINIMO_BYTES // GIB)), LIMITE_MAXIMO_GIB)
            limite.setSuffix(" GiB")
            limite.setKeyboardTracking(False)        # o limite vale ao confirmar, não a cada algarismo digitado
            limite.setValue(max(1, round(preferencias.limite(nome) / GIB)))
            limite.valueChanged.connect(lambda gib, n=nome: self._mudar_limite(n, gib))
            uso = QLabel()
            uso.setObjectName(f"uso_{nome}")
            limpar = Botao(self.tr("Limpar"), "secundario")
            limpar.setObjectName(f"limpar_{nome}")
            limpar.setToolTip(self.tr("Apaga o que está guardado, menos o que está aberto agora"))
            limpar.clicked.connect(lambda _=False, n=nome: self._limpar(n))
            self.usos[nome], self.limites[nome], self.botoes_de_limpar[nome] = uso, limite, limpar
            caixa = QWidget()
            coluna = QVBoxLayout(caixa)
            coluna.setContentsMargins(0, 0, 0, 0)
            coluna.setSpacing(4)
            linha = QHBoxLayout()
            linha.setContentsMargins(0, 0, 0, 0)
            linha.addWidget(QLabel(self.tr("Limite")))
            linha.addWidget(limite)
            linha.addSpacing(12)
            linha.addWidget(uso)
            linha.addStretch(1)
            linha.addWidget(limpar)
            coluna.addLayout(linha)
            coluna.addWidget(_dica(dicas[nome]))
            formulario.addRow(rotulos[nome], caixa)
        divisoria = QFrame()
        divisoria.setObjectName("divisoria")
        divisoria.setFixedHeight(1)
        formulario.addRow(divisoria)
        formulario.addRow(_dica(self.tr("Passar do limite apaga os menos usados; o que está aberto fica sempre. "
                                        "A pasta do cache fica em Pastas.")))
        return pagina

    # ------------------------------------------------------------------ as mudanças

    def _mudar_separador(self, separador: str) -> None:
        preferencias.mudar_separador(separador)
        self._escrever_exemplo()

    def _escrever_exemplo(self) -> None:
        self.exemplo.setText(" · ".join((formatar_si(2500, "Hz"), formatar_si(127.34, "V"), formatar_si(0.0015, "A"),
                                         formatar_duracao(4.2))))

    def _mostrar_pasta(self, nome: str) -> None:
        escolhida = preferencias.pasta_escolhida(nome)
        campo = self.campos_de_pasta[nome]
        campo.setText(str(escolhida) if escolhida is not None else "")
        campo.setPlaceholderText(self.tr("Padrão: {}").format(preferencias.pasta_padrao(nome)))
        campo.setToolTip(str(preferencias.pasta(nome)))
        self.botoes_de_padrao[nome].setEnabled(escolhida is not None)

    def _escolher_pasta(self, nome: str) -> None:
        titulos = {"dados": self.tr("A pasta dos dados"), "sondas": self.tr("A pasta das sondas"),
                   "cache": self.tr("A pasta do cache")}
        caminho = self.janela.controle.dialogos.escolher_pasta(titulos[nome], str(preferencias.pasta(nome)))
        if caminho is not None:
            self._mudar_pasta(nome, caminho)

    def _mudar_pasta(self, nome: str, caminho: Path | None) -> None:
        preferencias.mudar_pasta(nome, caminho)
        self._mostrar_pasta(nome)
        if nome == "cache":
            self.janela.aplicar_cache()
            self._mostrar_usos()

    def _mudar_limite(self, nome: str, gib: int) -> None:
        preferencias.mudar_limite(nome, gib * GIB)
        self.janela.aplicar_cache()
        self._mostrar_usos()

    def _servico(self, nome: str):
        return {"piramides": self.janela.servico_de_fontes, "materializacoes": self.janela.materializacoes,
                "pacotes": self.janela.pacotes}[nome]

    def _limpar(self, nome: str) -> None:
        liberados = self._servico(nome).limpar_cache()
        self._mostrar_usos()
        Toast.mostrar(self, self.tr("{} liberados").format(formatar_bytes(liberados)), "sucesso")

    def _mostrar_usos(self) -> None:
        for nome, rotulo in self.usos.items():
            rotulo.setText(self.tr("em uso: {}").format(formatar_bytes(self._servico(nome).cache.tamanho_bytes)))

    def _pagina_atualizacoes(self) -> QWidget:
        """O aviso de versão nova (``servicos/versao_nova.py``): ligar ou desligar, e procurar agora."""
        pagina, formulario = self._pagina(self.tr("Atualizações"))
        self.procurar_versoes = QCheckBox(self.tr("Procurar uma versão nova ao abrir (no máximo uma vez por dia)"))
        self.procurar_versoes.setObjectName("procurar_versoes_novas")
        self.procurar_versoes.setChecked(preferencias.procurar_versoes_novas())
        self.procurar_versoes.toggled.connect(preferencias.mudar_procurar_versoes_novas)
        formulario.addRow(self.tr("Versões novas"), self._com_dica(
            self.procurar_versoes,
            self.tr("A consulta pergunta ao GitHub qual é a última versão publicada do SH-Analyzer e não envia nada "
                    "seu. Com uma versão nova, um aviso no canto oferece instalá-la: no Windows, com um clique; no "
                    "Linux instalado pelo apt, ela chega pelo Atualizador de Programas do sistema.")))
        procurar_agora = Botao(self.tr("Procurar agora"), "secundario", "baixar")
        procurar_agora.setObjectName("procurar_versao_agora")
        procurar_agora.clicked.connect(lambda: self.janela.consultar_versao_nova(forcar=True))
        formulario.addRow("", procurar_agora)
        return pagina

    def _pagina_sobre(self) -> QWidget:
        """A versão, os créditos, o repositório, a licença e a citação (``sobre.py``)."""
        self.sobre = PaginaSobre()
        return self.sobre

    def _pagina_mudou(self, linha: int) -> None:
        if 0 <= linha < len(self.SECOES) and self.SECOES[linha] == "cache":
            self._mostrar_usos()                     # medir a pasta só quando a página aparece

    def _ajustar_a_lista(self) -> None:
        """A lista das seções só tão larga quanto o nome mais comprido, com o ícone e o espaço do estilo (em
        qualquer fonte e língua)."""
        self.secoes.ensurePolished()
        self.secoes.setFixedWidth(self.secoes.sizeHintForColumn(0) + 2 * self.secoes.frameWidth() + 8)

    def _tema_mudou(self, _tema=None) -> None:
        """O tema mudou (também pelo botão da barra), o separador ou a fonte: os ícones, a escolha mostrada, os
        números e a largura da lista."""
        t = aparencia().tema
        for item, nome_do_icone in self._icones:
            item.setIcon(icone(nome_do_icone, t.texto2))
        base = TEMAS["escuro" if t.escuro else "claro"]
        for i, nome in enumerate(ACENTOS):
            self.acento.setItemIcon(i, _amostra(variante(base, nome).acento, t.borda_forte))
        self._ajustar_a_lista()
        if self.tema.escolhida != MODOS.index(aparencia().modo):
            self.tema.blockSignals(True)
            self.tema.escolher(MODOS.index(aparencia().modo))
            self.tema.blockSignals(False)
        self._escrever_exemplo()
        if self.secoes.currentRow() >= 0 and self.secao == "cache":
            self._mostrar_usos()

    def showEvent(self, evento) -> None:
        for nome in preferencias.PASTAS:              # o $DADOS pode ter mudado; a escolhida, não
            self._mostrar_pasta(nome)
        super().showEvent(evento)
