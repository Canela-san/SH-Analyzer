"""A página "Sobre" das configurações: a versão, os créditos, o repositório, a licença, a citação e as versões das
bibliotecas (para relatar um problema).

Abre na tela de configurações (a última seção), pela paleta de comandos ("Sobre o SH-Analyzer") e pelo clique na
versão, no canto da barra de status. Os links abrem no navegador pelo :attr:`PaginaSobre.abrir_url` (os testes trocam
por um que só anota).
"""

from __future__ import annotations

import platform
import re
import sys
from importlib import metadata

from PySide6.QtCore import QCoreApplication, Qt, QUrl, qVersion
from PySide6.QtGui import QDesktopServices, QGuiApplication, QIcon
from PySide6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from ..componentes.basicos import Botao
from ..componentes.toast import Toast
from ..tema.lucide import VERSAO as VERSAO_DO_LUCIDE
from ..tema.tokens import TAMANHOS

AUTOR = "Gabriel Canela"
USUARIO_DO_GITHUB = "Canela-san"
URL_DO_GITHUB = f"https://github.com/{USUARIO_DO_GITHUB}"
URL_DO_REPOSITORIO = f"{URL_DO_GITHUB}/SH-Analyzer"
URL_DOS_PROBLEMAS = f"{URL_DO_REPOSITORIO}/issues"
LICENCA = "PolyForm Noncommercial 1.0.0"
PROJETO = (
    "Iniciação Científica na Unicamp (FAPESP, processo 2025/22891-1), orientada pelo Prof. Dr. José Antenor Pomilio."
)
TITULO_DA_CITACAO = "SH-Analyzer: aquisição e análise de supraharmônicos com BeagleBone Black (PRU) e ADS8688"
BIBLIOTECAS = ("PySide6", "pyqtgraph", "numpy", "scipy", "matplotlib", "h5py", "asyncssh")


def versao() -> str:
    return QCoreApplication.applicationVersion() or "dev"


def url_das_notas(versao_: str) -> str | None:
    """A página da release desta versão (``None`` fora de uma versão publicada). A versão tem sempre os três números
    (``X.Y.Z``), e a tag é ela com o ``v``: a 1.1.0 é a ``v1.1.0`` (``empacotamento/LANCAR.md``)."""
    if not re.fullmatch(r"\d+\.\d+\.\d+", versao_):
        return None
    return f"{URL_DO_REPOSITORIO}/releases/tag/v{versao_}"


def citacao(versao_: str) -> str:
    """A citação do software (a do ``CITATION.cff``), pronta para colar na bibliografia."""
    return f"CANELA, Gabriel. {TITULO_DA_CITACAO}. Versão {versao_}. {URL_DO_REPOSITORIO}"


def _versao_de(pacote: str) -> str:
    try:
        return metadata.version(pacote)
    except metadata.PackageNotFoundError:
        return "—"


def informacoes_do_sistema(versao_: str) -> str:
    """As versões que um relato de problema precisa: o aplicativo, o sistema, o Python, o Qt e as bibliotecas."""
    linhas = [
        f"SH-Analyzer {versao_}",
        f"Sistema: {platform.system()} {platform.release()} ({platform.machine()})",
        f"Python: {platform.python_version()} ({sys.executable})",
        f"Qt: {qVersion()} (plataforma {QGuiApplication.platformName() or '—'})",
    ]
    linhas += [f"{nome}: {_versao_de(nome)}" for nome in BIBLIOTECAS]
    return "\n".join(linhas)


def _rotulo(
    texto: str, nome: str | None = None, *, tamanho: str | None = None, negrito: bool = False, secundario: bool = False
) -> QLabel:
    rotulo = QLabel(texto)
    if nome:
        rotulo.setObjectName(nome)
    elif secundario:
        rotulo.setObjectName("subtitulo_inspetor")
    rotulo.setWordWrap(True)
    rotulo.setTextInteractionFlags(
        Qt.TextInteractionFlag.TextSelectableByMouse | Qt.TextInteractionFlag.LinksAccessibleByMouse
    )
    if tamanho or negrito:
        fonte = rotulo.font()
        if tamanho:
            fonte.setPixelSize(TAMANHOS[tamanho])
        if negrito:
            fonte.setWeight(fonte.Weight.DemiBold)
        rotulo.setFont(fonte)
    return rotulo


class PaginaSobre(QWidget):
    """A página "Sobre": o cabeçalho com o ícone, os créditos e os links, e os botões."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("pagina_sobre")
        self.abrir_url = lambda url: QDesktopServices.openUrl(QUrl(url))
        self.versao = versao()

        icone = QLabel()
        icone.setObjectName("icone_sobre")
        icone.setPixmap(QIcon(QGuiApplication.windowIcon()).pixmap(64, 64))
        icone.setFixedSize(64, 64)
        nome = _rotulo("SH-Analyzer", "nome_sobre", tamanho="tela", negrito=True)
        self.rotulo_versao = _rotulo(self.tr("Versão {}").format(self.versao), "versao_sobre", negrito=True)
        resumo = _rotulo(
            self.tr(
                "A aquisição e a análise de supraharmônicos (2 a 150 kHz) com a BeagleBone Black: "
                "a captura pela PRU, as vistas de tempo e de frequência, a qualidade de energia e "
                "as figuras para publicação."
            ),
            secundario=True,
        )
        textos = QVBoxLayout()
        textos.setSpacing(2)
        textos.addWidget(nome)
        textos.addWidget(self.rotulo_versao)
        textos.addSpacing(4)
        textos.addWidget(resumo)
        cabecalho = QHBoxLayout()
        cabecalho.setSpacing(16)
        cabecalho.addWidget(icone, 0, Qt.AlignmentFlag.AlignTop)
        cabecalho.addLayout(textos, 1)

        def link(url: str, texto: str | None = None) -> str:
            return f'<a href="{url}">{texto or url.removeprefix("https://")}</a>'

        self.creditos = QGridLayout()
        self.creditos.setHorizontalSpacing(16)
        self.creditos.setVerticalSpacing(8)
        self.creditos.setColumnStretch(1, 1)
        linhas = [
            (self.tr("Criado por"), AUTOR, "autor_sobre"),
            (self.tr("GitHub"), link(URL_DO_GITHUB, f"@{USUARIO_DO_GITHUB}"), "github_sobre"),
            (self.tr("Repositório"), link(URL_DO_REPOSITORIO), "repositorio_sobre"),
            (self.tr("Projeto"), self.tr(PROJETO), "projeto_sobre"),
            (
                self.tr("Licença"),
                self.tr(
                    "{} (livre para pesquisa, ensino e uso pessoal; o uso comercial pede a licença do autor)"
                ).format(LICENCA),
                "licenca_sobre",
            ),
            (
                self.tr("Ícones"),
                self.tr("{}, sob a licença ISC").format(link("https://lucide.dev", f"Lucide {VERSAO_DO_LUCIDE}")),
                "icones_sobre",
            ),
        ]
        self.rotulos: dict[str, QLabel] = {}
        for k, (titulo, texto, nome_do_rotulo) in enumerate(linhas):
            self.creditos.addWidget(_rotulo(titulo, secundario=True), k, 0, Qt.AlignmentFlag.AlignTop)
            rotulo = _rotulo(texto, nome_do_rotulo)
            rotulo.linkActivated.connect(self._abrir)
            self.creditos.addWidget(rotulo, k, 1)
            self.rotulos[nome_do_rotulo] = rotulo

        self.botao_repositorio = Botao(self.tr("Abrir o repositório"), "secundario", "link")
        self.botao_repositorio.setObjectName("abrir_repositorio")
        self.botao_repositorio.clicked.connect(lambda: self._abrir(URL_DO_REPOSITORIO))
        self.botao_problema = Botao(self.tr("Relatar um problema"), "secundario", "alerta")
        self.botao_problema.setObjectName("relatar_problema")
        self.botao_problema.setToolTip(
            self.tr("Abre as issues do repositório; cole nelas as informações do sistema (o botão ao lado as copia)")
        )
        self.botao_problema.clicked.connect(lambda: self._abrir(URL_DOS_PROBLEMAS))
        self.botao_notas = Botao(self.tr("Notas desta versão"), "fantasma", "livro")
        self.botao_notas.setObjectName("notas_da_versao")
        notas = url_das_notas(self.versao)
        self.botao_notas.setVisible(notas is not None)
        self.botao_notas.clicked.connect(lambda: notas and self._abrir(notas))
        primeira = QHBoxLayout()
        primeira.setSpacing(8)
        for botao in (self.botao_repositorio, self.botao_problema, self.botao_notas):
            primeira.addWidget(botao)
        primeira.addStretch(1)
        self.botao_citacao = Botao(self.tr("Copiar a citação"), "fantasma", "copiar")
        self.botao_citacao.setObjectName("copiar_citacao")
        self.botao_citacao.setToolTip(citacao(self.versao))
        self.botao_citacao.clicked.connect(self.copiar_citacao)
        self.botao_informacoes = Botao(self.tr("Copiar as informações do sistema"), "fantasma", "copiar")
        self.botao_informacoes.setObjectName("copiar_informacoes")
        self.botao_informacoes.setToolTip(
            self.tr(
                "As versões do aplicativo, do sistema, do Python, do Qt e das "
                "bibliotecas, para colar num relato de problema"
            )
        )
        self.botao_informacoes.clicked.connect(self.copiar_informacoes)
        segunda = QHBoxLayout()
        segunda.setSpacing(8)
        segunda.addWidget(self.botao_citacao)
        segunda.addWidget(self.botao_informacoes)
        segunda.addStretch(1)

        coluna = QVBoxLayout(self)
        coluna.setContentsMargins(0, 0, 0, 0)
        coluna.setSpacing(16)
        coluna.addLayout(cabecalho)
        coluna.addLayout(self.creditos)
        coluna.addLayout(primeira)
        coluna.addLayout(segunda)
        coluna.addStretch(1)
        rodape = _rotulo(
            self.tr("Feito com Python, Qt (PySide6), PyQtGraph, NumPy, SciPy e Matplotlib."), secundario=True
        )
        coluna.addWidget(rodape)

    def _abrir(self, url: str) -> None:
        self.abrir_url(url)

    def copiar_citacao(self) -> str:
        texto = citacao(self.versao)
        QGuiApplication.clipboard().setText(texto)
        Toast.mostrar(self.window(), self.tr("A citação foi copiada"))
        return texto

    def copiar_informacoes(self) -> str:
        texto = informacoes_do_sistema(self.versao)
        QGuiApplication.clipboard().setText(texto)
        Toast.mostrar(self.window(), self.tr("As informações do sistema foram copiadas"))
        return texto
