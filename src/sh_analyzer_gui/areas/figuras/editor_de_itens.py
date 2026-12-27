"""Os comandos dos itens escolhidos na página das Figuras (docs/plan-v1.5.md, FIG-03 a FIG-06): alinhar, distribuir,
igualar, a ordem, agrupar, travar, copiar e colar, pôr um objeto e editar o texto dele. Cada um é um passo de desfazer.

O teclado, a barra do que se clicou, o menu do clique direito, a lista de camadas e as propriedades chamam os mesmos
métodos. As contas são de ``dados/arrumar.py``.
"""

from __future__ import annotations

from collections.abc import Callable, Collection
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, QPoint, QPointF, QSize, Qt
from PySide6.QtGui import QAction, QGuiApplication, QImageReader, QKeySequence
from PySide6.QtWidgets import QMenu

from ...componentes.arrastar_vista import imagens_dos_dados
from ...componentes.toast import Toast
from ...dados import arrumar, no_mouse
from ...dados.figura import Figura, FiguraInvalida
from ...dados.formas_prontas import FormaPronta
from ...dados.objetos_da_pagina import DE_TEXTO, TIPOS, Objeto, juntar_trechos
from ...idioma import N_
from ...modelo.objetos import novo_id
from ...tema.icones import IconeDoTema
from .editor_de_texto import EditorDeTexto
from .mao import Ferramenta

if TYPE_CHECKING:
    from .area import AreaDeFiguras

PASSO_DA_COPIA_MM = 5.0
LARGURA_DE_UMA_IMAGEM = 0.4
"""A imagem nova ocupa esta parte da largura da página."""
ALINHAR = {
    "esquerda": N_("Alinhar à esquerda"),
    "centro": N_("Centralizar na horizontal"),
    "direita": N_("Alinhar à direita"),
    "cima": N_("Alinhar em cima"),
    "meio": N_("Centralizar na vertical"),
    "baixo": N_("Alinhar embaixo"),
}
DISTRIBUIR = {"x": N_("Distribuir na horizontal"), "y": N_("Distribuir na vertical")}
IGUALAR = {"largura": N_("A mesma largura"), "altura": N_("A mesma altura"), "ambos": N_("O mesmo tamanho")}
ORDENAR = {
    "frente": N_("Trazer para a frente"),
    "avancar": N_("Avançar uma camada"),
    "recuar": N_("Recuar uma camada"),
    "tras": N_("Enviar para trás"),
}
TECLAS = {
    "copiar": "Ctrl+C",
    "recortar": "Ctrl+X",
    "colar": "Ctrl+V",
    "tudo": "Ctrl+A",
    "agrupar": "Ctrl+G",
    "desagrupar": "Ctrl+Shift+G",
    "avancar": "Ctrl+]",
    "recuar": "Ctrl+[",
    "frente": "Ctrl+Shift+]",
    "tras": "Ctrl+Shift+[",
    "travar": "Ctrl+L",
}
ICONES = {
    "copiar": "copiar",
    "colar": "copiar",
    "duplicar": "copiar",
    "frente": "frente",
    "tras": "tras",
    "travar": "cadeado",
    "esconder": "olho",
    "apagar": "lixeira",
}


class EditorDeItens(QObject):
    def __init__(self, area: AreaDeFiguras):
        super().__init__(area)
        self.area, self.folha = area, area.pagina.folha
        self.editor: EditorDeTexto | None = None
        self._coladas = 0  # quantas vezes a mesma cópia já foi colada: cada uma cai mais adiante
        self._copiado = ""
        self.folha.edicaoPedida.connect(self.editar_o_texto)
        self.folha.menuDosItensPedido.connect(self.abrir_o_menu)
        self.acoes: dict[str, QAction] = {}
        nomes = {
            "copiar": self.tr("Copiar"),
            "recortar": self.tr("Recortar"),
            "colar": self.tr("Colar"),
            "tudo": self.tr("Escolher tudo"),
            "agrupar": self.tr("Agrupar"),
            "desagrupar": self.tr("Desagrupar"),
            "travar": self.tr("Travar ou destravar"),
            **{como: self.tr(texto) for como, texto in ORDENAR.items()},
        }
        fazer: dict[str, Callable[[], object]] = {
            "copiar": self.copiar,
            "recortar": self.recortar,
            "colar": self.colar,
            "tudo": self.escolher_tudo,
            "agrupar": self.agrupar,
            "desagrupar": self.desagrupar,
            "travar": self.travar,
            **{como: lambda c=como: self.na_ordem(c) for como in ORDENAR},
        }
        for nome, texto in nomes.items():
            acao = QAction(texto, area.pagina)
            acao.setObjectName(f"itens_{nome}")
            acao.setShortcut(QKeySequence(TECLAS[nome]))
            acao.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            acao.triggered.connect(lambda _=False, f=fazer[nome]: f())
            area.pagina.addAction(acao)
            self.acoes[nome] = acao

    # ------------------------------------------------------------------ o que há

    @property
    def figura(self) -> Figura | None:
        return self.area.figura

    @property
    def selecao(self) -> list[str]:
        return self.folha.selecao

    def objetos(self) -> list[Objeto]:
        """Os objetos livres da escolha."""
        figura = self.figura
        return [o for i in self.selecao if isinstance(o := figura.item(i), Objeto)] if figura is not None else []

    def _fazer(self, criar: Callable[[Figura], Figura | None], texto: str, juntar: bool = False) -> bool:
        """Um passo de desfazer com a figura que ``criar`` devolve; o que não vale vira um aviso."""
        figura = self.figura
        if figura is None:
            return False
        try:
            nova = criar(figura)
        except (FiguraInvalida, ValueError) as erro:
            Toast.mostrar(self.area.window(), str(erro), "aviso")
            return False
        if nova is None or nova == figura:
            return False
        self.folha.figura = nova
        self.area._a_mao_mudou(nova, texto, juntar)
        return True

    def _quadros(self, figura: Figura):
        return self.folha.quadros(figura)

    # ------------------------------------------------------------------ mudar os objetos

    def mudar(self, funcao: Callable[[Objeto], Objeto], texto: str, juntar: bool = False) -> bool:
        """``funcao(objeto)`` em cada objeto da escolha que não está travado."""

        def criar(figura: Figura) -> Figura:
            novos = {o.id: funcao(o) for o in self.objetos() if not o.travado}
            return arrumar.com_os_itens(figura, novos)

        return self._fazer(criar, texto, juntar)

    def campos(self, texto: str, juntar: bool = False, **campos) -> bool:
        return self.mudar(lambda o: o.com(**campos), texto, juntar)

    def estilo_do_texto(self, nome: str, ligado: bool) -> bool:
        """O ``negrito`` ou o ``italico`` do objeto inteiro: os trechos que diferem dele voltam ao dele."""

        def mudar(o: Objeto) -> Objeto:
            return o.com(**{nome: ligado}, trechos=juntar_trechos(replace(t, **{nome: None}) for t in o.trechos))

        return self.mudar(mudar, self.tr("Mudar o estilo do texto"))

    def caixa_do_texto(self, automatica: bool) -> bool:
        """A caixa do tamanho do texto, ou da largura que ele tem agora (e o texto passa a quebrar a linha nela)."""
        figura = self.figura
        quadros = self._quadros(figura) if figura is not None else {}
        return self.mudar(
            lambda o: o.com(largura=0.0, altura=0.0) if automatica else o.com(largura=round(quadros[o.id].largura, 1)),
            self.tr("Mudar a caixa do texto"),
        )

    def quadro(self, texto: str, juntar: bool = False, id_: str = "", **campos) -> bool:
        """O lugar, o tamanho ou o giro de um item só (``id_``, ou o escolhido), escrito nas propriedades."""
        figura = self.figura
        if figura is None or not (id_ or len(self.selecao) == 1):
            return False
        id_ = id_ or self.selecao[0]
        antes = self._quadros(figura)[id_]
        depois = antes._replace(**campos)

        def criar(f: Figura) -> Figura:
            item = f.item(id_)
            if isinstance(item, Objeto) and "giro" in campos:
                return arrumar.com_os_itens(f, {id_: item.com(giro=campos["giro"])})
            if depois[:2] != antes[:2]:
                return arrumar.mover(f, {id_}, depois.x - antes.x, depois.y - antes.y)
            alca = (1, 0) if depois.altura == antes.altura else (0, 1)
            return arrumar.com_a_caixa(f, id_, antes, depois, alca)

        return self._fazer(criar, texto, juntar)

    # ------------------------------------------------------------------ arrumar

    def alinhar(self, como: str, na_pagina: bool = False) -> None:
        self._fazer(
            lambda f: arrumar.alinhar(f, self.selecao, como, self._quadros(f), na_pagina=na_pagina),
            self.tr(ALINHAR[como]),
        )

    def distribuir(self, eixo: str) -> None:
        self._fazer(lambda f: arrumar.distribuir(f, self.selecao, eixo, self._quadros(f)), self.tr(DISTRIBUIR[eixo]))

    def igualar(self, o_que: str) -> None:
        """O tamanho do primeiro escolhido nos outros."""
        self._fazer(lambda f: arrumar.igualar(f, self.selecao, o_que, self._quadros(f)), self.tr(IGUALAR[o_que]))

    def na_ordem(self, como: str) -> None:
        self._fazer(lambda f: arrumar.na_ordem(f, set(self.selecao), como), self.tr(ORDENAR[como]))

    def levar_na_ordem(self, id_: str, indice: int) -> None:
        self._fazer(lambda f: arrumar.levar_na_ordem(f, id_, indice), self.tr("Mudar a ordem das camadas"))

    def agrupar(self) -> None:
        if len(self.selecao) > 1:
            self._fazer(lambda f: arrumar.agrupar(f, self.selecao, novo_id()), self.tr("Agrupar"))

    def desagrupar(self) -> None:
        self._fazer(lambda f: arrumar.desagrupar(f, self.selecao), self.tr("Desagrupar"))

    def travar(self, ids: Collection[str] | None = None) -> None:
        """Trava os itens, ou os destrava, se todos já estão."""
        ids = list(self.selecao if ids is None else ids)
        figura = self.figura
        if figura is None or not ids:
            return
        travar = not all(i is not None and i.travado for i in map(figura.item, ids))
        texto = self.tr("Travar") if travar else self.tr("Destravar")
        self._fazer(lambda f: arrumar.marcar(f, ids, travado=travar), texto)

    def esconder(self, ids: Collection[str] | None = None) -> None:
        """Esconde os itens, ou os mostra, se todos já estão escondidos."""
        ids = list(self.selecao if ids is None else ids)
        figura = self.figura
        if figura is None or not ids:
            return
        ocultar = not all(i is not None and i.oculto for i in map(figura.item, ids))
        texto = self.tr("Esconder") if ocultar else self.tr("Mostrar")
        if self._fazer(lambda f: arrumar.marcar(f, ids, oculto=ocultar), texto) and ocultar:
            self.folha.mao.escolher([i for i in self.selecao if i not in ids])

    def renomear(self, id_: str, nome: str) -> None:
        self._fazer(lambda f: arrumar.marcar(f, {id_}, nome=nome.strip()), self.tr("Renomear a camada"))

    # ------------------------------------------------------------------ apagar, duplicar, copiar

    def escolher_tudo(self) -> None:
        figura = self.figura
        if figura is None:
            return
        itens = [*(figura.paineis if figura.livre else ()), *figura.objetos]
        self.folha.mao.escolher([i.id for i in itens if not i.travado and not i.oculto])

    def apagar(self) -> bool:
        ids = set(self.selecao)
        if not ids or not self._fazer(lambda f: arrumar.apagar(f, ids), self.tr("Apagar")):
            return False
        self.folha.mao.escolher([])
        return True

    def duplicar(self) -> bool:
        novos: list[str] = []

        def criar(f: Figura) -> Figura:
            nova, ids = arrumar.duplicar(f, set(self.selecao), novo_id, PASSO_DA_COPIA_MM, PASSO_DA_COPIA_MM)
            novos.extend(ids)
            return nova

        if not self.selecao or not self._fazer(criar, self.tr("Duplicar")):
            return False
        self.folha.mao.escolher(novos)
        return True

    def copiar(self) -> bool:
        """Os objetos escolhidos na área de transferência; sem nenhum, a figura inteira (como o botão Copiar)."""
        figura = self.figura
        if figura is None:
            return False
        if not self.objetos():
            self.area.copiar()
            return False
        self._copiado, self._coladas = arrumar.copiar(figura, set(self.selecao)), 0
        QGuiApplication.clipboard().setText(self._copiado)
        return True

    def recortar(self) -> None:
        if self.objetos() and self.copiar():
            self.apagar()

    def colar(self) -> None:
        dados = QGuiApplication.clipboard().mimeData()
        imagens = imagens_dos_dados(dados)
        if imagens:
            for caminho in imagens:
                self.por_uma_imagem(Path(caminho))
            return
        texto = dados.text() if dados is not None else ""  # sem nada copiado, o sistema pode não dar os dados
        self._coladas = self._coladas + 1 if texto == self._copiado else 1
        novos: list[str] = []

        def criar(f: Figura) -> Figura | None:
            colada = arrumar.colar(f, texto, novo_id, PASSO_DA_COPIA_MM * self._coladas)
            if colada is None:
                return None
            novos.extend(colada[1])
            return colada[0]

        if self._fazer(criar, self.tr("Colar")):
            self.folha.mao.escolher(novos)

    # ------------------------------------------------------------------ pôr na página

    def usar(self, tipo: str, **campos) -> None:
        """A ferramenta do próximo gesto na página (a mesma de novo a larga)."""
        nova = Ferramenta(tipo, campos)
        self.folha.mao.usar(None if self.folha.mao.ferramenta == nova else nova)

    def usar_a_forma(self, f: FormaPronta) -> None:
        """A forma pronta na mão; a imagem pede o arquivo na hora."""
        if self.figura is None:
            return
        if f.tipo == "imagem":
            self.pedir_uma_imagem()
        else:
            self.usar(f.tipo, **f.campos_na(self.figura))

    def por_a_forma(self, f: FormaPronta, onde: tuple[float, float] | None = None) -> None:
        if self.figura is not None:
            self.por(f.tipo, onde, **f.campos_na(self.figura))

    def meio_da_vista(self) -> tuple[float, float]:
        """O meio do que se vê da página (mm)."""
        rolagem, folha = self.area.pagina.rolagem, self.folha
        meio = QPointF(folha.mapFrom(rolagem.viewport(), rolagem.viewport().rect().center()))
        x, y = folha.mao.mm(meio)
        figura = self.figura
        assert figura is not None
        return min(max(x, 0.0), figura.largura_mm), min(max(y, 0.0), figura.altura_mm)

    def por(self, tipo: str, onde: tuple[float, float] | None = None, **campos) -> None:
        """Um objeto de tamanho de fábrica com o meio em ``onde`` (``None``: no meio do que se vê)."""
        if self.figura is None:
            return
        if tipo == "imagem" and "arquivo" not in campos:
            self.pedir_uma_imagem(onde)
            return
        try:
            escala = no_mouse.escala_da(self.figura)
            self.folha.mao.por(no_mouse.do_clique(tipo, "novo", onde or self.meio_da_vista(), escala=escala, **campos))
        except FiguraInvalida as erro:
            Toast.mostrar(self.area.window(), str(erro), "aviso")

    def pedir_uma_imagem(self, onde: tuple[float, float] | None = None) -> None:
        caminho = self.area.pedir_o_arquivo_da_imagem()
        if caminho is not None:
            self.por_uma_imagem(caminho, onde)

    def por_uma_imagem(self, caminho: Path, onde: tuple[float, float] | None = None) -> None:
        """A imagem na proporção dela, numa parte da largura da página."""
        figura = self.figura
        if figura is None:
            return
        tamanho = tamanho_da_imagem(caminho)
        if tamanho.isEmpty():
            texto = self.tr("Não consegui ler a imagem {}").format(caminho.name)
            Toast.mostrar(self.area.window(), texto, "erro")
            return
        largura = figura.largura_mm * LARGURA_DE_UMA_IMAGEM
        altura = largura * tamanho.height() / tamanho.width()
        limite = figura.altura_mm * 0.8
        if altura > limite:
            largura, altura = largura * limite / altura, limite
        self.area.inserir.imagens.lembrar(caminho)
        self.por("imagem", onde, arquivo=str(caminho), largura=round(largura, 2), altura=round(altura, 2))

    def trocar_a_imagem(self) -> None:
        """Outro arquivo na imagem escolhida: a largura fica, e a altura segue a proporção."""
        caminho = self.area.pedir_o_arquivo_da_imagem()
        if caminho is None or (tamanho := tamanho_da_imagem(caminho)).isEmpty():
            return
        self.mudar(
            lambda o: o.com(
                arquivo=str(caminho),
                corte=(0.0, 0.0, 0.0, 0.0),
                altura=round(o.largura * tamanho.height() / tamanho.width(), 2),
            ),
            self.tr("Trocar a imagem"),
        )

    def imagem_na_proporcao(self) -> None:
        """A altura que a imagem (com o corte dela) pede na largura de agora."""

        def mudar(o: Objeto) -> Objeto:
            tamanho = tamanho_da_imagem(Path(o.arquivo))
            if tamanho.isEmpty():
                return o
            e, c, d, b = o.corte
            fica = tamanho.height() * (1 - c - b) / (tamanho.width() * (1 - e - d))
            return o.com(altura=round(o.largura * fica, 2))

        self.mudar(mudar, self.tr("Voltar à proporção da imagem"))

    # ------------------------------------------------------------------ o texto

    def editar_o_texto(self, id_: str, novo: bool = False) -> None:
        """Abre o editor em cima do objeto. ``novo``: ele acabou de nascer, e desistir o apaga."""
        figura = self.figura
        o = figura.item(id_) if figura is not None else None
        if figura is None or not isinstance(o, Objeto) or o.tipo not in (*DE_TEXTO, "qr") or o.travado:
            return
        self.fechar_o_editor()
        letra = arrumar.letra_da_figura(figura, o)
        editor = EditorDeTexto(
            self.folha, o, self._quadros(figura)[id_], self.folha.por_mm, figura.estilo.familia, letra
        )
        self.editor = editor
        if not editor.codigo:
            self.folha.em_edicao = id_
        editor.terminou.connect(lambda trechos: self._editou(editor, id_, trechos, novo))
        if editor.codigo:
            editor.textoMudou.connect(lambda trechos: self._previa_do_texto(id_, trechos))
        self.folha.atualizar()

    def _previa_do_texto(self, id_: str, trechos) -> None:
        figura = self.figura
        o = figura.item(id_) if figura is not None else None
        if figura is None or not isinstance(o, Objeto) or not trechos:
            return
        self.folha.figura = previa = arrumar.com_os_itens(figura, {id_: o.com(trechos=trechos)})
        self.area._previa_da_mao(previa)

    def _editou(self, editor: EditorDeTexto, id_: str, trechos, novo: bool) -> None:
        if self.editor is editor:
            self.editor = None
            self.folha.em_edicao = ""
        if editor.codigo:
            self.folha.figura = self.figura
            self.area._previa_da_mao(None)
        vazio = trechos is not None and not "".join(t.texto for t in trechos).strip()
        figura = self.figura
        o = figura.item(id_) if figura is not None else None
        if isinstance(o, Objeto):
            if vazio and o.tipo in ("texto", "equacao", "qr"):
                self._fazer(lambda f: arrumar.apagar(f, {id_}), self.tr("Apagar"))
            elif trechos is not None and trechos != o.trechos:
                texto = self.tr("Mudar o texto")
                self._fazer(lambda f: arrumar.com_os_itens(f, {id_: o.com(trechos=trechos)}), texto, juntar=novo)
        self.folha.atualizar()

    def fechar_o_editor(self) -> None:
        if self.editor is not None:
            self.editor.gravar()

    # ------------------------------------------------------------------ o menu do clique direito

    def abrir_o_menu(self, onde: QPoint) -> QMenu:
        menu = self.menu()
        self._menu = menu
        menu.popup(onde)
        return menu

    def _o_menu_de_varios(self, por: Callable[..., QAction], alinhar: QMenu) -> None:
        alinhar.addSeparator()
        for eixo, texto in DISTRIBUIR.items():
            por(eixo, self.tr(texto), lambda e=eixo: self.distribuir(e), "", alinhar, len(self.selecao) > 2)
        for o_que, texto in IGUALAR.items():
            por(o_que, self.tr(texto), lambda q=o_que: self.igualar(q), "", alinhar)
        por("agrupar", self.tr("Agrupar"), self.agrupar)

    def menu(self) -> QMenu:
        menu = QMenu(self.area)
        menu.setObjectName("menu_dos_itens")
        objetos, varios = self.objetos(), len(self.selecao) > 1

        def por(nome: str, texto: str, fazer, icone: str = "", dono: QMenu | None = None, vale: bool = True) -> QAction:
            acao = (dono or menu).addAction(texto)
            acao.setObjectName(f"menu_{nome}")
            if nome in TECLAS:
                acao.setShortcut(QKeySequence(TECLAS[nome]))
            if icone:
                IconeDoTema(acao, icone)
            acao.setEnabled(vale)
            acao.triggered.connect(lambda _=False: fazer())
            return acao

        if len(objetos) == 1 and objetos[0].tipo in (*DE_TEXTO, "qr"):
            por("editar", self.tr("Editar o texto"), lambda: self.editar_o_texto(objetos[0].id), "texto")
        if len(objetos) == 1 and objetos[0].tipo == "imagem":
            por("trocar", self.tr("Trocar a imagem…"), self.trocar_a_imagem, "imagem")
        por("copiar", self.tr("Copiar"), self.copiar, "copiar", vale=bool(objetos))
        por("colar", self.tr("Colar"), self.colar)
        por("duplicar", self.tr("Duplicar"), self.duplicar)
        menu.addSeparator()
        ordem = menu.addMenu(self.tr("Ordem"))
        for como, texto in ORDENAR.items():
            por(como, self.tr(texto), lambda c=como: self.na_ordem(c), ICONES.get(como, ""), ordem)
        alinhar = menu.addMenu(self.tr("Alinhar") if varios else self.tr("Alinhar na página"))
        for como, texto in ALINHAR.items():
            por(como, self.tr(texto), lambda c=como: self.alinhar(c), "", alinhar)
        if varios:
            self._o_menu_de_varios(por, alinhar)
        if any(i is not None and i.grupo for i in (map(self.figura.item, self.selecao) if self.figura else ())):
            por("desagrupar", self.tr("Desagrupar"), self.desagrupar)
        menu.addSeparator()
        por("travar", self.tr("Travar"), self.travar, "cadeado")
        por("esconder", self.tr("Esconder"), self.esconder, "olho")
        por("apagar", self.tr("Apagar"), self.apagar, "lixeira")
        return menu


def tamanho_da_imagem(caminho: Path) -> QSize:
    """Em pixels; vazio: não é uma imagem que se leia."""
    leitor = QImageReader(str(caminho))
    leitor.setAutoTransform(True)
    return leitor.size() if leitor.canRead() else QSize()


__all__ = ["ALINHAR", "DISTRIBUIR", "IGUALAR", "ORDENAR", "TIPOS", "EditorDeItens", "tamanho_da_imagem"]
