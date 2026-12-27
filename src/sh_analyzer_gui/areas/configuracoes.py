"""A tela de configurações (docs/gui-plan.md, GE-05): as seções à esquerda (Aparência, Números, Unidades, Pastas,
Cache, Atualizações e Sobre: a versão e os créditos, ``sobre.py``) e a página de cada uma à direita. Cada mudança vale na hora e fica gravada (``preferencias.py``): não há "Aplicar" nem
"Cancelar".

Abre pelo botão de ajustes da barra superior, por Ctrl+, e pela paleta de comandos. É uma janela só por janela
principal (:meth:`JanelaPrincipal.abrir_configuracoes`), não modal: dá para ver o efeito de uma mudança no gráfico
com ela aberta.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QKeySequence, QPainter, QPixmap
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDialog,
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

from .. import configuracao, idioma, preferencias
from .. import tela_de_carregamento as carregamento
from ..ajuda import botao_de_ajuda
from ..componentes.barra_da_vista import avisos as avisos_da_barra
from ..componentes.barra_da_vista import mudar_nomes_nas_ferramentas, nomes_nas_ferramentas
from ..componentes.basicos import Botao, Interruptor, RolagemVertical, Segmentado
from ..componentes.miniaturas_da_tela import GradeDasTelas
from ..componentes.numeros import formatar_bytes, formatar_duracao, formatar_si
from ..componentes.toast import Toast
from ..dados import unidades
from ..graficos.faixa import prefixos_nos_eixos
from ..graficos.opengl import opengl_disponivel
from ..tema import movimento
from ..tema.aplicar import DENSIDADES, MODOS, MOVIMENTOS, aparencia
from ..tema.fontes import familias_disponiveis, fonte_escolhida
from ..tema.icones import icone
from ..tema.movimento import AparecerEsmaecendo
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


def _fonte(widget: QWidget, tamanho: str, peso: QFont.Weight | None = None) -> None:
    """O tamanho (``TAMANHOS``) e o peso de um texto; a família continua a da interface."""
    fonte = widget.font()
    fonte.setPixelSize(TAMANHOS[tamanho])
    if peso is not None:
        fonte.setWeight(peso)
    widget.setFont(fonte)


def no_windows() -> bool:
    """Se o aplicativo roda no Windows (a opção da escala do Windows só aparece nele)."""
    return sys.platform == "win32"


class _Linha(QWidget):
    """Uma linha das Configurações. Com uma caixa de marcar, o clique em qualquer lugar da linha a marca (o nome é o
    texto dela)."""

    def __init__(self, caixa: QCheckBox | None = None):
        super().__init__()
        self.setObjectName("linha_de_configuracao")
        self._caixa = caixa
        if caixa is not None:
            self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, evento) -> None:
        if self._caixa is not None:
            evento.accept()
            return
        super().mousePressEvent(evento)

    def mouseReleaseEvent(self, evento) -> None:
        if (
            self._caixa is not None
            and self._caixa.isEnabled()
            and evento.button() == Qt.MouseButton.LeftButton
            and self.rect().contains(evento.position().toPoint())
        ):
            self._caixa.toggle()
        super().mouseReleaseEvent(evento)


@dataclass(frozen=True)
class _Padrao:
    """O "voltar ao padrão" de uma opção: ``nome`` (o do botão, ``voltar_<nome>``), se ela já está no padrão, e o
    que a volta (o controle e a preferência juntos)."""

    nome: str
    e_padrao: Callable[[], bool]
    voltar: Callable[[], None]


class _Formulario:
    """As linhas de uma página, em cartões (os grupos, com o nome em cima): o nome e a explicação de cada opção à
    esquerda, o controle à direita (ou embaixo, nos campos largos, como os das pastas), uma divisória entre as linhas.
    As explicações quebram a linha na largura que sobra e a página rola: nada fica espremido (antes, um formulário só,
    mais alto que a janela, apertava as linhas e cortava os textos; o relato de 03/12/2026, a linha do Contraste)."""

    def __init__(self, coluna: QVBoxLayout, padroes: list | None = None):
        self._coluna = coluna
        self._linhas: QVBoxLayout | None = None
        self._padroes = padroes if padroes is not None else []

    def adicionar(self, widget: QWidget) -> None:
        """Um widget entre os grupos (um aviso, por exemplo)."""
        self._coluna.addWidget(widget)
        self._coluna.addSpacing(16)

    def grupo(self, titulo: str = "") -> QFrame:
        if self._linhas is not None:
            self._coluna.addSpacing(22)
        if titulo:
            rotulo = QLabel(titulo)
            rotulo.setObjectName("titulo_do_grupo")
            _fonte(rotulo, "secundario", QFont.Weight.DemiBold)
            self._coluna.addWidget(rotulo)
            self._coluna.addSpacing(6)
        cartao = QFrame()
        cartao.setObjectName("grupo_de_configuracoes")
        self._linhas = QVBoxLayout(cartao)
        self._linhas.setContentsMargins(0, 0, 0, 0)
        self._linhas.setSpacing(0)
        self._coluna.addWidget(cartao)
        return cartao

    @staticmethod
    def _acessibilidade_da_linha(controle: QWidget, nome: QLabel, titulo: str, dica: str) -> None:
        """O rótulo, o nome e a descrição do controle para o teclado e o leitor de tela."""
        if controle.focusPolicy() != Qt.FocusPolicy.NoFocus:
            nome.setBuddy(controle)
        if isinstance(controle, QCheckBox) and not controle.text():
            controle.setAccessibleName(titulo)
        if dica and not controle.accessibleDescription():
            controle.setAccessibleDescription(dica)

    def linha(
        self,
        titulo: str,
        controle: QWidget | None = None,
        dica: str = "",
        *,
        embaixo: bool = False,
        padrao: _Padrao | None = None,
        abaixo: QWidget | None = None,
    ) -> QWidget:
        """Uma opção no grupo de agora: ``titulo`` e ``dica`` à esquerda; ``controle`` à direita (``embaixo``: na
        largura toda, embaixo do texto). ``abaixo``: o que vem embaixo da linha, na largura toda. Com ``padrao``, o botão de voltar ao padrão ao lado do controle, só quando a
        opção está fora dele."""
        if self._linhas is None:
            self.grupo()
        linhas = self._linhas
        assert linhas is not None  # o do grupo() de cima
        if linhas.count():
            divisoria = QFrame()
            divisoria.setObjectName("divisoria_de_configuracoes")
            divisoria.setFixedHeight(1)
            linhas.addWidget(divisoria)
        linha = _Linha(controle if isinstance(controle, QCheckBox) else None)
        texto = QVBoxLayout()
        texto.setContentsMargins(0, 0, 0, 0)
        texto.setSpacing(3)
        nome = QLabel(titulo)
        nome.setObjectName("titulo_da_linha")
        nome.setWordWrap(True)
        _fonte(nome, "corpo", QFont.Weight.Medium)
        texto.addWidget(nome)
        if dica:
            explicacao = _dica(dica)
            _fonte(explicacao, "secundario")
            texto.addWidget(explicacao)
        if controle is not None:
            self._acessibilidade_da_linha(controle, nome, titulo, dica)
        if embaixo:
            caixa = QVBoxLayout(linha)
            caixa.setSpacing(10)
            caixa.addLayout(texto)
            if controle is not None:
                caixa.addWidget(controle)
        else:
            fora = QVBoxLayout(linha)
            fora.setContentsMargins(0, 0, 0, 0)
            caixa = QHBoxLayout()
            fora.addLayout(caixa)
            if abaixo is not None:
                abaixo.setContentsMargins(16, 0, 16, 12)
                fora.addWidget(abaixo)
            caixa.setSpacing(24)
            caixa.addLayout(texto, 1)
            if padrao is not None:
                caixa.addWidget(self._botao_do_padrao(padrao, titulo), 0, Qt.AlignmentFlag.AlignVCenter)
                caixa.addSpacing(-18)  # o botão perto do controle que ele volta
            if controle is not None:
                caixa.addWidget(controle, 0, Qt.AlignmentFlag.AlignVCenter)
        caixa.setContentsMargins(16, 12, 16, 12)
        linhas.addWidget(linha)
        return linha

    def _botao_do_padrao(self, padrao: _Padrao, titulo: str) -> Botao:
        botao = Botao("", "fantasma", "desfazer")
        botao.setObjectName(f"voltar_{padrao.nome}")
        botao.setFixedSize(QSize(28, 28))
        botao.setToolTip(idioma.t("Voltar ao padrão"))
        botao.setAccessibleName(idioma.t("{}: voltar ao padrão").format(titulo))
        politica = botao.sizePolicy()
        politica.setRetainSizeWhenHidden(True)  # o controle não anda quando o botão aparece
        botao.setSizePolicy(politica)
        botao.clicked.connect(lambda _marcado=False: padrao.voltar())  # sem o "marcado" do clicked
        self._padroes.append((botao, padrao))
        return botao

    def nota(self, texto: str) -> QLabel:
        """Uma observação da página, embaixo dos grupos."""
        self._coluna.addSpacing(12)
        rotulo = _dica(texto)
        _fonte(rotulo, "secundario")
        self._coluna.addWidget(rotulo)
        return rotulo

    def fim(self) -> None:
        self._coluna.addStretch(1)


def _lado_a_lado(*widgets: QWidget, espaco: int = 8) -> QWidget:
    """Os ``widgets`` numa linha, como um controle só."""
    caixa = QWidget()
    linha = QHBoxLayout(caixa)
    linha.setContentsMargins(0, 0, 0, 0)
    linha.setSpacing(espaco)
    for w in widgets:
        linha.addWidget(w)
    return caixa


class DialogoDeConfiguracoes(AparecerEsmaecendo, QDialog):
    """``janela``: a ``JanelaPrincipal`` (os serviços do cache e as perguntas ao usuário)."""

    SECOES = (
        "aparencia",
        "numeros",
        "unidades",
        "atalhos",
        "pastas",
        "cache",
        "extensoes",
        "atualizacoes",
        "redefinir",
        "sobre",
    )

    def __init__(self, janela):
        super().__init__(janela)
        self.janela = janela
        self.setObjectName("dialogo_configuracoes")
        self.setWindowTitle(self.tr("Configurações"))
        self.resize(880, 660)
        self.setMinimumSize(720, 420)

        self.secoes = QListWidget(self)
        self.secoes.setObjectName("secoes_configuracoes")
        self.secoes.setAccessibleName(self.tr("Seções das configurações"))
        self.secoes.setIconSize(QSize(16, 16))
        self.paginas = QStackedWidget(self)
        self._padroes: list[tuple[Botao, _Padrao]] = []  # os "voltar ao padrão" das linhas
        titulos = {
            "aparencia": (self.tr("Aparência"), "sol"),
            "numeros": (self.tr("Números"), "regua"),
            "unidades": (self.tr("Unidades"), "chip"),
            "atalhos": (self.tr("Atalhos"), "raio"),
            "pastas": (self.tr("Pastas"), "pasta"),
            "cache": (self.tr("Cache"), "disco"),
            "extensoes": (self.tr("Extensões"), "pacote"),
            "atualizacoes": (self.tr("Atualizações"), "baixar"),
            "redefinir": (self.tr("Redefinir"), "desfazer"),
            "sobre": (self.tr("Sobre"), "info"),
        }
        # Cada página é montada na primeira vez que aparece (DES-05): até lá, um lugar vazio na pilha.
        self._fabricas = {
            "aparencia": self._pagina_aparencia,
            "numeros": self._pagina_numeros,
            "unidades": self._pagina_unidades,
            "atalhos": self._pagina_atalhos,
            "pastas": self._pagina_pastas,
            "cache": self._pagina_cache,
            "extensoes": self._pagina_extensoes,
            "atualizacoes": self._pagina_atualizacoes,
            "redefinir": self._pagina_redefinir,
            "sobre": self._pagina_sobre,
        }
        self._icones: list[tuple[QListWidgetItem, str]] = []
        for nome in self.SECOES:
            titulo, nome_do_icone = titulos[nome]
            item = QListWidgetItem(titulo)
            item.setData(Qt.ItemDataRole.UserRole, nome)
            self.secoes.addItem(item)
            self._icones.append((item, nome_do_icone))
            self.paginas.addWidget(QWidget(self.paginas))
        self.montar("aparencia")
        self.secoes.currentRowChanged.connect(self._mostrar_a_pagina)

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
        configuracao.avisos().mudou.connect(self._configuracao_mudou)
        self.mostrar_os_padroes()

    def montada(self, nome: str) -> bool:
        return nome not in self._fabricas

    def montar(self, nome: str) -> None:
        """A página ``nome``, se ainda não foi montada, no lugar vazio dela."""
        fabrica = self._fabricas.pop(nome, None)
        if fabrica is None:
            return
        i = self.SECOES.index(nome)
        vazia, pagina = self.paginas.widget(i), fabrica()
        assert vazia is not None  # uma por seção, desde o começo
        a_vista = self.paginas.currentIndex() == i
        self.paginas.insertWidget(i, pagina)
        if a_vista:
            self.paginas.setCurrentWidget(pagina)
        self.paginas.removeWidget(vazia)
        vazia.deleteLater()
        self.mostrar_os_padroes()

    def _mostrar_a_pagina(self, linha: int) -> None:
        if not 0 <= linha < len(self.SECOES):
            return
        nome = self.SECOES[linha]
        self.montar(nome)
        pagina = self.paginas.widget(linha)
        assert pagina is not None
        movimento.trocar_pagina(self.paginas, pagina, linha - self.paginas.currentIndex())  # MOV-02
        if nome == "cache":
            self._mostrar_usos()  # medir a pasta só quando a página aparece

    def mostrar_secao(self, nome: str) -> None:
        self.secoes.setCurrentRow(self.SECOES.index(nome))

    @property
    def secao(self) -> str:
        return self.SECOES[self.secoes.currentRow()]

    # ------------------------------------------------------------------ as páginas

    def _cabecalho(self, titulo: str) -> QLabel:
        cabecalho = QLabel(titulo)
        cabecalho.setObjectName("titulo_da_pagina")
        _fonte(cabecalho, "secao", QFont.Weight.DemiBold)
        return cabecalho

    def _pagina(self, titulo: str) -> tuple[QWidget, _Formulario]:
        """Uma página de opções (:class:`_Formulario`), que rola quando não cabe."""
        pagina = RolagemVertical(self.paginas)  # já no lugar: mudar de pai uma página pronta refaz o estilo dela
        conteudo = QWidget(pagina)
        conteudo.setObjectName("conteudo_das_configuracoes")
        coluna = QVBoxLayout(conteudo)
        coluna.setContentsMargins(0, 0, 12, 8)  # o lugar da barra de rolagem
        coluna.setSpacing(0)
        coluna.addWidget(self._cabecalho(titulo))
        coluna.addSpacing(16)
        pagina.setObjectName("pagina_de_configuracoes")
        pagina.setAccessibleName(titulo)
        pagina.setWidget(conteudo)
        conteudo.setAutoFillBackground(False)
        return pagina, _Formulario(coluna, self._padroes)

    def _pagina_simples(self, titulo: str) -> tuple[QWidget, QVBoxLayout]:
        """Uma página sem rolagem: as tabelas (as Unidades e os Atalhos) esticam na altura."""
        pagina = QWidget(self.paginas)
        coluna = QVBoxLayout(pagina)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(8)
        coluna.addWidget(self._cabecalho(titulo))
        coluna.addSpacing(8)
        return pagina, coluna

    def _tela_de_carregamento_escolhida(self, estilo: str) -> None:
        preferencias.mudar_tela_de_carregamento(estilo)
        self.ver_a_tela.setEnabled(estilo != "nenhuma")

    def _ver_a_tela_de_carregamento(self) -> None:
        """A prévia do estilo escolhido, sobre a janela (a de antes, se ainda aberta, fecha)."""
        anterior = getattr(self, "previa_da_tela", None)
        if anterior is not None and isValid(anterior):
            anterior.close()
        self.previa_da_tela = carregamento.mostrar_previa(self.tela_de_carregamento.estilo, self.window())

    def _pagina_aparencia(self) -> QWidget:
        pagina, formulario = self._pagina(self.tr("Aparência"))
        # A escala e o idioma valem ao reabrir: o aviso aparece quando os escolhidos não são os de agora.
        self.aviso_de_reabrir = QFrame()
        self.aviso_de_reabrir.setObjectName("aviso_de_reabrir")
        texto = QLabel(self.tr("A escala ou o idioma escolhidos valem ao reabrir o aplicativo."))
        texto.setWordWrap(True)
        self.reabrir = Botao(self.tr("Reabrir agora"), "primario")
        self.reabrir.setObjectName("reabrir_o_aplicativo")
        self.reabrir.clicked.connect(lambda: self.janela.reabrir())
        linha = QHBoxLayout(self.aviso_de_reabrir)
        linha.setContentsMargins(14, 10, 10, 10)
        linha.setSpacing(12)
        linha.addWidget(texto, 1)
        linha.addWidget(self.reabrir)
        formulario.adicionar(self.aviso_de_reabrir)

        formulario.grupo(self.tr("Cores"))
        self.tema = Segmentado(
            [self.tr("Do sistema"), self.tr("Escuro"), self.tr("Claro")], MODOS.index(aparencia().modo)
        )
        self.tema.escolhaMudou.connect(lambda i: preferencias.mudar_tema(MODOS[i]))
        formulario.linha(
            self.tr("Tema"),
            self.tema,
            self.tr("O do sistema segue o claro ou o escuro do sistema operacional."),
            padrao=_Padrao(
                "tema",
                lambda: preferencias.tema_salvo() == "sistema",
                lambda: self.tema.escolher(MODOS.index("sistema")),
            ),
        )
        self.acento = QComboBox()
        self.acento.setObjectName("cor_de_acento")
        for nome in ACENTOS:
            self.acento.addItem(self.tr(NOMES_DOS_ACENTOS[nome]), nome)
        self.acento.setCurrentIndex(list(ACENTOS).index(aparencia().acento))
        self.acento.activated.connect(lambda _i: preferencias.mudar_acento(self.acento.currentData()))
        formulario.linha(
            self.tr("Cor de acento"),
            self.acento,
            self.tr(
                "A cor da seleção, do foco e da ação principal, nos dois temas (os traços dos "
                "gráficos ficam com as cores deles)."
            ),
            padrao=_Padrao("acento", lambda: aparencia().acento == "ceu", self._voltar_acento),
        )
        self.contraste = Segmentado(
            [self.tr("Do sistema"), self.tr("Normal"), self.tr("Alto")], CONTRASTES.index(aparencia().contraste)
        )
        self.contraste.setObjectName("contraste")
        self.contraste.escolhaMudou.connect(lambda i: preferencias.mudar_contraste(CONTRASTES[i]))
        formulario.linha(
            self.tr("Contraste"),
            self.contraste,
            self.tr(
                "Alto: o fundo preto (ou branco, no tema claro), o texto e as bordas bem marcados. "
                "O do sistema segue a acessibilidade do sistema operacional."
            ),
            padrao=_Padrao(
                "contraste",
                lambda: aparencia().contraste == "sistema",
                lambda: self.contraste.escolher(CONTRASTES.index("sistema")),
            ),
        )

        formulario.grupo(self.tr("Texto"))
        self.fontes: dict[str, QComboBox] = {}
        for papel, rotulo, dica in (
            ("interface", self.tr("Fonte da interface"), self.tr("Os textos, os menus e os painéis.")),
            ("mono", self.tr("Fonte dos números"), self.tr("Os números dos eixos dos gráficos.")),
        ):
            caixa = QComboBox()
            caixa.setObjectName(f"fonte_{papel}")
            familias = familias_disponiveis(papel)
            caixa.addItems(familias)
            if fonte_escolhida(papel) in familias:
                caixa.setCurrentText(fonte_escolhida(papel))
            caixa.setEnabled(bool(familias))
            caixa.textActivated.connect(lambda familia, p=papel: preferencias.mudar_fonte(p, familia))
            self.fontes[papel] = caixa
            formulario.linha(
                rotulo,
                caixa,
                dica,
                padrao=_Padrao(
                    f"fonte_{papel}",
                    lambda p=papel: preferencias.fonte_salva_e_padrao(p),
                    lambda p=papel: self._voltar_fonte(p),
                ),
            )
        self.idioma = QComboBox()
        self.idioma.setObjectName("idioma_da_interface")
        for chave, nome in idioma.IDIOMAS.items():
            self.idioma.addItem(self.tr("O do sistema") if chave == "sistema" else nome, chave)
        self.idioma.setCurrentIndex(max(0, self.idioma.findData(idioma.escolha_gravada())))
        self.idioma.activated.connect(lambda _i: self._mudar_idioma(self.idioma.currentData()))
        formulario.linha(
            self.tr("Idioma"),
            self.idioma,
            self.tr(
                "A língua dos textos, dos menus e dos painéis; o do sistema usa o português num "
                "sistema em português e o inglês nos outros. Vale ao reabrir o aplicativo."
            ),
            padrao=_Padrao("idioma", lambda: idioma.escolha_gravada() == "sistema", self._voltar_idioma),
        )

        formulario.grupo(self.tr("Tamanho e espaço"))
        self.escala = QComboBox()
        self.escala.setObjectName("escala_da_interface")
        for e in preferencias.ESCALAS:
            self.escala.addItem(f"{e} %", e)
        self.escala.setCurrentIndex(preferencias.ESCALAS.index(preferencias.escala_salva()))
        self.escala.activated.connect(lambda _i: self._mudar_escala(self.escala.currentData()))
        formulario.linha(
            self.tr("Escala"),
            self.escala,
            self.tr(
                "O tamanho de tudo na interface: maior num projetor ou num monitor 4K. Vale ao "
                "reabrir o aplicativo (Ctrl+= e Ctrl+− também mudam)."
            ),
            padrao=_Padrao("escala", lambda: preferencias.escala_salva() == 100, self._voltar_escala),
        )
        # Só no Windows: a escala dele sai um degrau acima da do Linux na mesma tela (escala_da_tela.py).
        self.escala_do_sistema = None
        if no_windows():
            interruptor = self.escala_do_sistema = Interruptor()
            self.escala_do_sistema.setObjectName("seguir_a_escala_do_sistema")
            self.escala_do_sistema.setChecked(preferencias.segue_a_escala_do_sistema())
            self.escala_do_sistema.toggled.connect(self._mudar_seguir_a_escala)
            formulario.linha(
                self.tr("Seguir a escala do Windows"),
                self.escala_do_sistema,
                self.tr(
                    "Desligado, a interface tem o mesmo tamanho que no Linux na mesma tela (o Windows "
                    'costuma ampliar um degrau a mais, 125 % num notebook de 15"). Ligado, segue a '
                    "escala das Configurações de vídeo do Windows. Vale ao reabrir o aplicativo."
                ),
                padrao=_Padrao(
                    "seguir_a_escala_do_sistema",
                    lambda: not preferencias.segue_a_escala_do_sistema(),
                    lambda: interruptor.setChecked(False),
                ),
            )
        self.densidade = Segmentado(
            [self.tr("Confortável"), self.tr("Compacta")], DENSIDADES.index(aparencia().densidade)
        )
        self.densidade.escolhaMudou.connect(lambda i: preferencias.mudar_densidade(DENSIDADES[i]))
        formulario.linha(
            self.tr("Densidade"),
            self.densidade,
            self.tr(
                "Compacta: menos espaço em cima e embaixo dos controles, para caber mais numa tela "
                "pequena (a de um notebook, por exemplo)."
            ),
            padrao=_Padrao(
                "densidade",
                lambda: aparencia().densidade == "confortavel",
                lambda: self.densidade.escolher(DENSIDADES.index("confortavel")),
            ),
        )
        self.nomes_nas_ferramentas = Interruptor()
        self.nomes_nas_ferramentas.setObjectName("nomes_nas_ferramentas")
        self.nomes_nas_ferramentas.setChecked(nomes_nas_ferramentas())
        self.nomes_nas_ferramentas.toggled.connect(mudar_nomes_nas_ferramentas)
        avisos_da_barra().nomesMudaram.connect(self._mostrar_os_nomes)
        formulario.linha(
            self.tr("Nomes nas ferramentas das vistas"),
            self.nomes_nas_ferramentas,
            self.tr(
                "O nome ao lado de cada ícone. Sem eles, o nome aparece na dica; também pelo clique "
                "direito na barra de uma vista."
            ),
            padrao=_Padrao(
                "nomes_nas_ferramentas",
                lambda: not nomes_nas_ferramentas(),
                lambda: self.nomes_nas_ferramentas.setChecked(False),
            ),
        )

        formulario.grupo(self.tr("Animação"))
        self.movimento = Segmentado(
            [self.tr("Do sistema"), self.tr("Reduzido"), self.tr("Normal")], MOVIMENTOS.index(aparencia().movimento)
        )
        self.movimento.escolhaMudou.connect(lambda i: preferencias.mudar_movimento(MOVIMENTOS[i]))
        formulario.linha(
            self.tr("Movimento"),
            self.movimento,
            self.tr(
                "Reduzido: nada desliza nem esmaece (as mensagens aparecem e somem de uma vez). O do "
                "sistema segue a acessibilidade do sistema operacional."
            ),
            padrao=_Padrao(
                "movimento",
                lambda: aparencia().movimento == "sistema",
                lambda: self.movimento.escolher(MOVIMENTOS.index("sistema")),
            ),
        )
        self.retencao_de_pico = Interruptor()
        self.retencao_de_pico.setObjectName("retencao_de_pico")
        self.retencao_de_pico.setChecked(preferencias.retencao_de_pico())
        self.retencao_de_pico.toggled.connect(preferencias.mudar_retencao_de_pico)
        formulario.linha(
            self.tr("Retenção de pico nos medidores"),
            self.retencao_de_pico,
            self.tr(
                "Durante a captura, a barra de cada canal sobe na hora e desce em 0,3 s, como nos instrumentos: dá para "
                "ver um pico curto. Desligada, ela mostra cada bloco como ele veio."
            ),
            padrao=_Padrao(
                "retencao_de_pico",
                lambda: preferencias.retencao_de_pico(),
                lambda: self.retencao_de_pico.setChecked(True),
            ),
        )
        self.barra_na_curva = Interruptor()
        self.barra_na_curva.setObjectName("barra_na_curva")
        self.barra_na_curva.setChecked(preferencias.barra_na_curva())
        self.barra_na_curva.toggled.connect(preferencias.mudar_barra_na_curva)
        formulario.linha(
            self.tr("Barra ao lado do que foi clicado"),
            self.barra_na_curva,
            self.tr(
                "O clique num traço da Análise ou em qualquer parte de uma figura abre, ao lado, uma barra pequena com as "
                "edições dele. Desligada, tudo se muda só nas propriedades, à direita."
            ),
            padrao=_Padrao(
                "barra_na_curva",
                lambda: preferencias.barra_na_curva(),
                lambda: self.barra_na_curva.setChecked(True),
            ),
        )
        self.tela_de_carregamento = GradeDasTelas(
            preferencias.tela_de_carregamento_salva(), preferencias.telas_do_sorteio()
        )
        self.tela_de_carregamento.escolhida.connect(self._tela_de_carregamento_escolhida)
        self.tela_de_carregamento.sorteioMudou.connect(preferencias.mudar_telas_do_sorteio)
        self.ver_a_tela = Botao(self.tr("Ver"), "fantasma", "olho")
        self.ver_a_tela.setObjectName("ver_a_tela_de_carregamento")
        self.ver_a_tela.setToolTip(
            self.tr("Mostra a tela de carregamento escolhida por alguns segundos (um clique a fecha)")
        )
        self.ver_a_tela.clicked.connect(self._ver_a_tela_de_carregamento)
        self.ver_a_tela.setEnabled(preferencias.tela_de_carregamento_salva() != "nenhuma")
        formulario.linha(
            self.tr("Tela de carregamento"),
            self.ver_a_tela,
            self.tr(
                "A animação enquanto o aplicativo carrega, na partida; segue o tema e o movimento. "
                "Aleatória: um dos desenhos marcados, sorteado a cada partida. Nenhuma: a janela aparece na hora e "
                "termina de carregar já na tela."
            ),
            padrao=_Padrao(
                "tela_de_carregamento",
                lambda: preferencias.tela_de_carregamento_salva() == carregamento.PADRAO,
                self._voltar_tela_de_carregamento,
            ),
            abaixo=self.tela_de_carregamento,
        )
        formulario.fim()
        # As caixas de escolha da página da mesma largura: os controles alinham na direita.
        caixas = [self.acento, *self.fontes.values(), self.idioma, self.escala]
        largura = max(c.sizeHint().width() for c in caixas)
        for caixa in caixas:
            caixa.setMinimumWidth(largura)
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

    def _mudar_seguir_a_escala(self, ligado: bool) -> None:
        preferencias.mudar_seguir_a_escala_do_sistema(ligado)
        self._mostrar_a_escala()

    def _mudar_idioma(self, escolha: str) -> None:
        idioma.mudar_idioma(escolha)
        self._mostrar_a_escala()

    def _mostrar_a_escala(self) -> None:
        """O aviso com o "Reabrir agora" aparece quando a escala ou o idioma gravados não são os que a interface usa."""
        mudou = preferencias.escala_muda_ao_reabrir() or idioma.muda_ao_reabrir()
        self.aviso_de_reabrir.setVisible(mudou)
        self.reabrir.setVisible(mudou)

    # ------------------------------------------------------------------ os atalhos

    def _pagina_atalhos(self) -> QWidget:
        """Os atalhos de cada ação da janela: o campo grava a tecla apertada; um atalho de outra ação avisa e
        oferece trocar; "Padrão" volta o de fábrica (componentes/atalhos.py)."""
        pagina, coluna = self._pagina_simples(self.tr("Atalhos"))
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
            celula = cast(QTableWidgetItem, self.tabela_de_atalhos.item(i, 0))
            nome = celula.text().lower()
            atalho = self.campos_de_atalho[celula.data(Qt.ItemDataRole.UserRole)]
            self.tabela_de_atalhos.setRowHidden(
                i, bool(alvo) and alvo not in nome and alvo not in atalho.keySequence().toString().lower()
            )

    def _mudar_atalho(self, nome: str) -> None:
        gerente = self.janela.gerente_de_atalhos
        sequencia = self.campos_de_atalho[nome].keySequence()
        if sequencia.toString() == gerente.atalho(nome).toString():
            return
        outro = gerente.definir(nome, sequencia)
        if outro is not None:
            self._pendente = (nome, sequencia)
            self._mostrar_aviso_de_atalho(
                self.tr('{0} já é o atalho de "{1}". Trocar deixa "{1}" sem atalho.').format(
                    sequencia.toString(QKeySequence.SequenceFormat.NativeText),
                    gerente.acoes[outro].text().replace("&", ""),
                )
            )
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
            self._mostrar_aviso_de_atalho(
                self.tr('O padrão agora é o atalho de "{}".').format(
                    self.janela.gerente_de_atalhos.acoes[outro].text().replace("&", "")
                )
            )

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
        formulario.grupo(self.tr("Escrita"))
        separadores = (",", ".")
        self.separador = Segmentado(
            [self.tr("Vírgula"), self.tr("Ponto")], separadores.index(preferencias.separador_salvo())
        )
        self.separador.escolhaMudou.connect(lambda i: self._mudar_separador(separadores[i]))
        formulario.linha(
            self.tr("Separador decimal"),
            self.separador,
            self.tr(
                "Como os números aparecem na tela e são copiados para uma planilha (a vírgula, para "
                "uma em português; o ponto, para uma em inglês). Os campos aceitam os dois."
            ),
            padrao=_Padrao(
                "separador",
                lambda: preferencias.separador_salvo() == preferencias.separador_padrao(),
                self._voltar_separador,
            ),
        )
        self.exemplo = QLabel()
        self.exemplo.setObjectName("exemplo_numeros")
        formulario.linha(self.tr("Exemplo"), self.exemplo)
        formulario.grupo(self.tr("Gráficos"))
        self.prefixos = Segmentado([self.tr("Automáticos"), self.tr("Desligados")], 0 if prefixos_nos_eixos() else 1)
        self.prefixos.escolhaMudou.connect(lambda i: preferencias.mudar_prefixos_nos_eixos(i == 0))
        formulario.linha(
            self.tr("Prefixos nos eixos"),
            self.prefixos,
            self.tr(
                "Os eixos escolhem o prefixo do SI pela faixa visível (a tensão em mV, a frequência "
                "em kHz); desligados, os números ficam na unidade (0,0012 V). O tempo vai até o "
                "segundo."
            ),
            padrao=_Padrao("prefixos", prefixos_nos_eixos, lambda: self.prefixos.escolher(0)),
        )
        self.opengl = Segmentado([self.tr("Desligado"), self.tr("Ligado")], 1 if preferencias.opengl_salvo() else 0)
        self.opengl.setObjectName("opengl_dos_graficos")
        self.opengl.escolhaMudou.connect(lambda i: preferencias.mudar_opengl(i == 1))
        disponivel = opengl_disponivel()
        dica = self.tr(
            "Os gráficos desenhados pela placa de vídeo: ajuda com muitos traços ao vivo. Desligue se o "
            "gráfico piscar ou ficar preto (um driver de vídeo antigo). Vale na hora."
        )
        if not disponivel:
            self.opengl.setEnabled(preferencias.opengl_salvo())  # ligado e sem OpenGL: dá para desligar
            dica = self.tr(
                "Este computador não abriu um contexto OpenGL (sem placa de vídeo, ou numa sessão "
                "remota): os gráficos desenham sem ele."
            )
        formulario.linha(
            self.tr("OpenGL nos gráficos"),
            self.opengl,
            dica,
            padrao=_Padrao("opengl", lambda: not preferencias.opengl_salvo(), lambda: self.opengl.escolher(0)),
        )
        formulario.fim()
        self._escrever_exemplo()
        return pagina

    def _pagina_unidades(self) -> QWidget:
        pagina, coluna = self._pagina_simples(self.tr("Unidades"))
        coluna.addWidget(
            _dica(
                self.tr(
                    "Um traço aceita qualquer unidade digitada no inspetor. As suas, daqui, entram na lista com a grandeza "
                    "e dizem se levam o prefixo do SI na escrita (1,5 mV) ou não (23,5 °C)."
                )
            )
        )

        self.tabela_unidades = self._tabela([self.tr("Símbolo"), self.tr("Grandeza"), self.tr("Prefixo do SI")], 1)
        self.tabela_unidades.setObjectName("tabela_unidades")
        self.tabela_unidades.itemSelectionChanged.connect(
            lambda: self.remover_unidade.setEnabled(bool(self.tabela_unidades.selectionModel().selectedRows()))
        )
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
        self._preencher(
            self.tabela_catalogo,
            ((u.simbolo, u.grandeza, ", ".join(unidades.da_mesma_familia(u.simbolo))) for u in unidades.CATALOGO),
        )

    def _mostrar_unidades(self) -> None:
        self._preencher(
            self.tabela_unidades,
            ((u.simbolo, u.grandeza, self.tr("sim") if u.prefixos else self.tr("não")) for u in unidades.proprias()),
        )
        self.remover_unidade.setEnabled(False)

    def _adicionar_unidade(self) -> None:
        try:
            nova = unidades.propria(
                self.novo_simbolo.text(), self.nova_grandeza.text(), self.novo_com_prefixo.isChecked()
            )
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
            "dados": self.tr(
                "Onde o diálogo de abrir começa quando não há um projeto aberto ($DADOS). Sem uma "
                "escolhida, vale a do recente mais novo."
            ),
            "sondas": self.tr(
                "Onde ficam os perfis das sondas registradas nas capturas (<id>.json). Vale para as "
                "capturas abertas daqui em diante: as já abertas mantêm o perfil que acharam."
            ),
            "cache": self.tr(
                "As pirâmides das capturas e os traços transformados (refeitos quando faltam). Os "
                "arquivos da pasta antiga ficam lá: limpe o cache antes de trocar, se quiser apagá-los."
            ),
        }
        rotulos = {"dados": self.tr("Dados"), "sondas": self.tr("Sondas"), "cache": self.tr("Cache")}
        formulario.grupo(self.tr("Na partida"))
        self.reabrir_o_ultimo = Interruptor()
        self.reabrir_o_ultimo.setObjectName("reabrir_o_ultimo_projeto")
        self.reabrir_o_ultimo.setChecked(preferencias.reabrir_o_ultimo_projeto())
        self.reabrir_o_ultimo.toggled.connect(preferencias.mudar_reabrir_o_ultimo_projeto)
        formulario.linha(
            self.tr("Reabrir o último projeto"),
            self.reabrir_o_ultimo,
            self.tr(
                "O recente mais novo, se ele ainda existir. Abrir por um arquivo (o duplo clique num .shproj) e "
                "a recuperação depois de uma queda vêm antes."
            ),
            padrao=_Padrao(
                "reabrir_o_ultimo_projeto",
                lambda: not preferencias.reabrir_o_ultimo_projeto(),
                lambda: self.reabrir_o_ultimo.setChecked(False),
            ),
        )
        formulario.grupo(self.tr("Pastas"))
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
            controles = _lado_a_lado(campo, escolher, padrao)
            cast(QHBoxLayout, controles.layout()).setStretch(0, 1)
            formulario.linha(rotulos[nome], controles, dicas[nome], embaixo=True)
            self._mostrar_pasta(nome)
        formulario.fim()
        return pagina

    def _pagina_cache(self) -> QWidget:
        pagina, formulario = self._pagina(self.tr("Cache"))
        dicas = {
            "piramides": self.tr("Os resumos das capturas que deixam a navegação imediata."),
            "materializacoes": self.tr("Os traços com transformações, calculados na captura inteira."),
            "pacotes": self.tr("As capturas extraídas dos pacotes .zpaq.tar abertos."),
            "resultados": self.tr("Os espectros e as análises já calculados: voltar a um deles é imediato."),
        }
        rotulos = {
            "piramides": self.tr("Pirâmides"),
            "materializacoes": self.tr("Traços transformados"),
            "pacotes": self.tr("Pacotes extraídos"),
            "resultados": self.tr("Resultados das vistas"),
        }
        self.usos: dict[str, QLabel] = {}
        self.limites: dict[str, QSpinBox] = {}
        self.botoes_de_limpar: dict[str, Botao] = {}
        formulario.grupo(self.tr("No disco"))
        for nome in (*preferencias.CACHES, "resultados"):
            if nome == "resultados":
                formulario.grupo(self.tr("Na memória"))
            limite = QSpinBox()
            limite.setObjectName(f"limite_{nome}")
            limite.setRange(max(1, -(-preferencias.LIMITE_MINIMO_BYTES // GIB)), LIMITE_MAXIMO_GIB)
            limite.setSuffix(" GiB")
            limite.setKeyboardTracking(False)  # o limite vale ao confirmar, não a cada algarismo digitado
            limite.setValue(max(1, round(preferencias.limite(nome) / GIB)))
            limite.valueChanged.connect(lambda gib, n=nome: self._mudar_limite(n, gib))
            limite.setToolTip(self.tr("O limite: passar dele apaga os menos usados"))
            uso = QLabel()
            uso.setObjectName(f"uso_{nome}")
            limpar = Botao(self.tr("Limpar"), "secundario")
            limpar.setObjectName(f"limpar_{nome}")
            limpar.setToolTip(self.tr("Apaga o que está guardado, menos o que está aberto agora"))
            limpar.clicked.connect(lambda _=False, n=nome: self._limpar(n))
            self.usos[nome], self.limites[nome], self.botoes_de_limpar[nome] = uso, limite, limpar
            formulario.linha(
                rotulos[nome],
                _lado_a_lado(uso, QLabel(self.tr("Limite")), limite, limpar),
                dicas[nome],
                padrao=_Padrao(
                    f"limite_{nome}",
                    lambda n=nome: preferencias.limite(n) == preferencias.LIMITES_PADRAO[n],
                    lambda n=nome: self._voltar_limite(n),
                ),
            )
        formulario.nota(
            self.tr(
                "Passar do limite apaga os menos usados; o que está aberto fica sempre. A pasta do "
                "cache fica em Pastas."
            )
        )
        formulario.fim()
        return pagina

    # ------------------------------------------------------------------ as mudanças

    def _mudar_separador(self, separador: str) -> None:
        preferencias.mudar_separador(separador)
        self._escrever_exemplo()

    def _escrever_exemplo(self) -> None:
        self.exemplo.setText(
            " · ".join(
                (formatar_si(2500, "Hz"), formatar_si(127.34, "V"), formatar_si(0.0015, "A"), formatar_duracao(4.2))
            )
        )

    def _mostrar_pasta(self, nome: str) -> None:
        escolhida = preferencias.pasta_escolhida(nome)
        campo = self.campos_de_pasta[nome]
        campo.setText(str(escolhida) if escolhida is not None else "")
        campo.setPlaceholderText(self.tr("Padrão: {}").format(preferencias.pasta_padrao(nome)))
        campo.setToolTip(str(preferencias.pasta(nome)))
        self.botoes_de_padrao[nome].setEnabled(escolhida is not None)

    def _escolher_pasta(self, nome: str) -> None:
        titulos = {
            "dados": self.tr("A pasta dos dados"),
            "sondas": self.tr("A pasta das sondas"),
            "cache": self.tr("A pasta do cache"),
        }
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
        return {
            "piramides": self.janela.servico_de_fontes,
            "materializacoes": self.janela.materializacoes,
            "pacotes": self.janela.pacotes,
        }[nome]

    def _limpar(self, nome: str) -> None:
        liberados = self.janela.memoria.limpar() if nome == "resultados" else self._servico(nome).limpar_cache()
        self._mostrar_usos()
        Toast.mostrar(self, self.tr("{} liberados").format(formatar_bytes(liberados)), "sucesso")

    def _mostrar_usos(self) -> None:
        if not self.montada("cache"):  # a pasta mudou por outra página: a do cache lê o tamanho quando aparecer
            return
        for nome, rotulo in self.usos.items():
            ocupado = self.janela.memoria.ocupado if nome == "resultados" else self._servico(nome).cache.tamanho_bytes
            rotulo.setText(self.tr("em uso: {}").format(formatar_bytes(ocupado)))

    def _pagina_extensoes(self) -> QWidget:
        from .extensoes import PaginaDasExtensoes

        pagina, formulario = self._pagina(self.tr("Extensões"))
        self.extensoes = PaginaDasExtensoes(self)
        self.extensoes.montar(formulario)
        formulario.fim()
        return pagina

    def _pagina_atualizacoes(self) -> QWidget:
        """O aviso de versão nova (``servicos/versao_nova.py``): ligar ou desligar, e procurar agora."""
        from .sobre import versao

        pagina, formulario = self._pagina(self.tr("Atualizações"))
        formulario.grupo()
        self.procurar_versoes = Interruptor()
        self.procurar_versoes.setObjectName("procurar_versoes_novas")
        self.procurar_versoes.setChecked(preferencias.procurar_versoes_novas())
        self.procurar_versoes.toggled.connect(preferencias.mudar_procurar_versoes_novas)
        formulario.linha(
            self.tr("Procurar versões novas ao abrir"),
            self.procurar_versoes,
            self.tr(
                "No máximo uma vez por dia. A consulta pergunta ao GitHub qual é a última versão publicada do "
                "SH-Analyzer e não envia nada seu."
            ),
            padrao=_Padrao(
                "procurar_versoes_novas",
                preferencias.procurar_versoes_novas,
                lambda: self.procurar_versoes.setChecked(True),
            ),
        )
        procurar_agora = Botao(self.tr("Procurar agora"), "secundario", "baixar")
        procurar_agora.setObjectName("procurar_versao_agora")
        procurar_agora.clicked.connect(lambda: self.janela.consultar_versao_nova(forcar=True))
        formulario.linha(
            self.tr("Esta é a versão {}").format(versao()),
            procurar_agora,
            self.tr(
                "Com uma versão nova, um aviso no canto oferece instalá-la: no Windows, com um clique; no Linux "
                "instalado pelo apt, ela chega pelo Atualizador de Programas do sistema."
            ),
        )
        formulario.fim()
        return pagina

    def _pagina_redefinir(self) -> QWidget:
        """Voltar tudo ao padrão de fábrica, e apagar os dados do aplicativo neste computador
        (``servicos/redefinir.py``)."""
        pagina, formulario = self._pagina(self.tr("Redefinir"))
        formulario.grupo(self.tr("Voltar ao padrão"))
        self.restaurar = Botao(self.tr("Restaurar…"), "perigo", "desfazer")
        self.restaurar.setObjectName("restaurar_de_fabrica")
        self.restaurar.clicked.connect(lambda: self.restaurar_de_fabrica())
        formulario.linha(
            self.tr("As configurações de fábrica"),
            self.restaurar,
            self.tr(
                "Todas as opções destas Configurações voltam ao padrão, e a janela e os painéis, à disposição de fábrica. "
                "Ficam os projetos e as capturas, os recentes, as suas unidades, os estilos e os modelos de figura "
                "salvos, as disposições e as placas conhecidas. O aplicativo reabre."
            ),
        )
        formulario.grupo(self.tr("Apagar"))
        self.apagar = Botao(self.tr("Apagar tudo…"), "perigo", "lixeira")
        self.apagar.setObjectName("apagar_os_dados")
        self.apagar.clicked.connect(lambda: self.apagar_os_dados())
        formulario.linha(
            self.tr("Os dados do aplicativo neste computador"),
            self.apagar,
            self.tr(
                "Para desinstalar sem deixar restos, ou reinstalar do zero: apaga a configuração inteira, o cache, o log, "
                "a recuperação automática, as curvas de limite salvas, a chave SSH da placa e as senhas dela no cofre do "
                "sistema. Os projetos, as capturas e as suas extensões ficam. O aplicativo fecha em seguida."
            ),
        )
        formulario.nota(
            self.tr(
                "Para voltar uma opção só, use o botão de voltar ao padrão ao lado dela, nas outras "
                "páginas: ele aparece quando a opção está fora do padrão."
            )
        )
        formulario.fim()
        return pagina

    def restaurar_de_fabrica(self) -> bool:
        """Pergunta e, com o sim, fecha a janela (o projeto não salvo pergunta antes): as preferências saem e o
        aplicativo reabre (``redefinir.executar_o_pedido``, no ``app.main``)."""
        from ..servicos import redefinir

        resposta = self.janela.controle.dialogos.perguntar(
            self.tr("Restaurar as configurações de fábrica?"),
            self.tr(
                "Todas as opções das Configurações, a janela e os painéis voltam ao padrão, e o aplicativo "
                "reabre. Ficam os projetos, as capturas, os recentes e o que você salvou (as unidades, os estilos "
                "e os modelos de figura, as disposições, as placas conhecidas)."
            ),
            {"restaurar": self.tr("Restaurar e reabrir")},
            "restaurar",
        )
        return resposta == "restaurar" and self._fechar_para(redefinir.RESTAURAR)

    def apagar_os_dados(self) -> bool:
        """Mostra o que sai (com o tamanho), pergunta e, com o sim, fecha a janela: os dados são apagados depois dela
        (``redefinir.executar_o_pedido``), e o aplicativo fica fechado."""
        from ..servicos import redefinir

        tamanhos: dict[str, int] = {}
        for alvo in redefinir.alvos():
            tamanhos[alvo.nome] = tamanhos.get(alvo.nome, 0) + redefinir.tamanho(alvo.caminho)
        itens = "\n".join(f"• {idioma.t(nome)} ({formatar_bytes(n)})" for nome, n in tamanhos.items())
        resposta = self.janela.controle.dialogos.perguntar(
            self.tr("Apagar os dados do aplicativo?"),
            self.tr(
                "Sai deste computador:\n{}\n• As senhas da placa no cofre do sistema\n\nOs projetos e as capturas "
                "ficam. Não se desfaz: o aplicativo fecha, e a próxima abertura começa do zero (a primeira "
                "conexão com a placa pede a senha dela de novo)."
            ).format(itens or "—"),
            {"apagar": self.tr("Apagar e fechar")},
            "",
        )
        return resposta == "apagar" and self._fechar_para(redefinir.APAGAR)

    def _fechar_para(self, acao: str) -> bool:
        from ..servicos import redefinir

        redefinir.pedir_ao_fechar(acao)
        self.close()
        if not self.janela.close():  # o projeto com mudanças, e a pessoa cancelou
            redefinir.cancelar_o_pedido()
            return False
        return True

    # ------------------------------------------------------------------ voltar ao padrão, opção por opção

    def mostrar_os_padroes(self) -> None:
        """O "voltar ao padrão" de cada linha, só onde a opção está fora do padrão."""
        for botao, padrao in self._padroes:
            if isValid(botao):
                botao.setVisible(not padrao.e_padrao())

    def _configuracao_mudou(self, _chave: str) -> None:
        if self.isVisible():  # escondida, ela confere ao abrir (o showEvent)
            self.mostrar_os_padroes()

    def _voltar_acento(self) -> None:
        preferencias.mudar_acento("ceu")
        self.acento.setCurrentIndex(list(ACENTOS).index("ceu"))

    def _voltar_fonte(self, papel: str) -> None:
        preferencias.voltar_fonte(papel)
        self.fontes[papel].setCurrentText(fonte_escolhida(papel))

    def _voltar_idioma(self) -> None:
        self._mudar_idioma("sistema")
        self.idioma.setCurrentIndex(max(0, self.idioma.findData("sistema")))

    def _voltar_escala(self) -> None:
        self._mudar_escala(100)
        self.escala.setCurrentIndex(preferencias.ESCALAS.index(100))

    def _voltar_tela_de_carregamento(self) -> None:
        preferencias.mudar_tela_de_carregamento(carregamento.PADRAO)
        preferencias.mudar_telas_do_sorteio(())
        self.tela_de_carregamento.definir(carregamento.PADRAO)
        self.ver_a_tela.setEnabled(True)

    def _voltar_separador(self) -> None:
        preferencias.voltar_separador()
        self.separador.blockSignals(True)
        self.separador.escolher((",", ".").index(preferencias.separador_salvo()))
        self.separador.blockSignals(False)
        self._escrever_exemplo()

    def _voltar_limite(self, nome: str) -> None:
        preferencias.voltar_limite(nome)
        caixa = self.limites[nome]
        caixa.blockSignals(True)
        caixa.setValue(round(preferencias.LIMITES_PADRAO[nome] / GIB))
        caixa.blockSignals(False)
        self.janela.aplicar_cache()
        self._mostrar_usos()

    def _pagina_sobre(self) -> QWidget:
        """A versão, os créditos, o repositório, a licença e a citação (``sobre.py``)."""
        self.sobre = PaginaSobre()
        return self.sobre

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
        if self.montada("numeros"):
            self._escrever_exemplo()
        if self.secoes.currentRow() >= 0 and self.secao == "cache":
            self._mostrar_usos()

    def showEvent(self, evento) -> None:
        if self.montada("pastas"):
            for nome in preferencias.PASTAS:  # o $DADOS pode ter mudado; a escolhida, não
                self._mostrar_pasta(nome)
        self.mostrar_os_padroes()
        super().showEvent(evento)
