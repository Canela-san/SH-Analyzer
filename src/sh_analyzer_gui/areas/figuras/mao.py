"""A mão nas Figuras (docs/plan-v1.5.md, FIG-04, FIG-06 e ANG-02): escolher, mover, esticar, girar, alinhar e criar com o
mouse, na folha. As contas são de ``dados/arrumar.py``, ``dados/no_mouse.py`` e ``dados/encaixe.py``, em milímetros.

* **O gesto** guarda a figura de quando começou e calcula a de agora a cada movimento. A folha a mostra com as camadas que
  já tem (``camadas_na_tela.py``); só quando o desenho muda de forma (um balão, uma caixa de texto) ela pede outro
  (``previaPedida``). Soltar grava um passo de desfazer (``figuraMudada``); Esc desiste.
* **O ímã e o ângulo** são os da Análise (``graficos/ajustes_do_ima.py``): as chaves do rodapé valem aqui também. O ímã
  prende nas bordas, nos meios e nos vãos iguais; Ctrl durante o gesto inverte a chave dele.
* **Shift** soma à escolha, anda em linha reta e mantém a proporção; **Alt** leva uma cópia e, numa alça, estica do centro.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, NamedTuple

from PySide6.QtCore import QPointF, Qt

from ...componentes.numeros import decimal
from ...dados import arrumar, no_mouse
from ...dados.arrumar import Quadro
from ...dados.encaixe import Caixa, Encaixe, encaixar, encaixar_ponto
from ...dados.figura import Figura, FiguraInvalida, Painel
from ...dados.objetos_da_pagina import ABERTOS, DE_PONTOS, DE_TEXTO, Objeto
from ...graficos import angulo
from ...graficos.ajustes_do_ima import ajustes
from ...idioma import N_, t

if TYPE_CHECKING:
    from .folha import Folha

ARRASTO_MINIMO = 4  # px até o clique virar arrasto
RAIO_DA_ALCA = 9.0  # px
DISTANCIA_DO_GIRO = 24.0  # px acima da caixa
LADO_COM_ALCA_NO_MEIO = 28.0  # px: numa caixa menor, só os cantos
FOLGA_DO_CLIQUE = 4.0  # px em volta de uma linha
PASSO_DAS_SETAS_MM = {"": 1.0, "shift": 10.0, "ctrl": 0.1}
PASSO_COM_O_SHIFT = 15.0  # graus, com o passo de ângulo desligado
SETAS = {Qt.Key.Key_Left: (-1, 0), Qt.Key.Key_Right: (1, 0), Qt.Key.Key_Up: (0, -1), Qt.Key.Key_Down: (0, 1)}
MUDAM_DE_FORMA = ("balao", "chamada")
"""Os que, movidos, mudam de desenho: o que eles apontam fica no lugar."""
PASSOS_DO_DESFAZER = {
    "mover": N_("Mover"),
    "copiar": N_("Duplicar"),
    "alca": N_("Mudar o tamanho"),
    "girar": N_("Girar"),
    "ponto": N_("Mover o ponto"),
    "alvo": N_("Mudar o que ele aponta"),
}

Shift, Ctrl, Alt = (
    Qt.KeyboardModifier.ShiftModifier,
    Qt.KeyboardModifier.ControlModifier,
    Qt.KeyboardModifier.AltModifier,
)


class Alca(NamedTuple):
    """Uma alça na tela: ``tipo`` (canto, lado, giro, ponto ou alvo), o que ela muda e onde está (px da folha)."""

    tipo: str
    dado: tuple[int, int] | int
    onde: QPointF


@dataclass(frozen=True)
class Ferramenta:
    """O que o próximo gesto na página cria: o tipo de objeto e os campos em que ele difere do de fábrica."""

    tipo: str
    campos: dict = field(default_factory=dict)

    @property
    def por_pontos(self) -> bool:
        return self.tipo in ("polilinha", "poligono") and "pontos" not in self.campos


@dataclass
class Gesto:
    """Um gesto em andamento. ``de``: onde o mouse desceu (px); ``agora``: a figura como ficaria ao soltar."""

    tipo: str
    de: QPointF
    base: Figura
    quadros: dict[str, Quadro]
    ids: list[str]
    agora: Figura
    andou: bool = False
    alca: Alca | None = None
    pegou: str = ""  # o item em que o mouse desceu
    somava: bool = False  # com o Shift, num item já escolhido: solto sem andar, ele sai da escolha
    encaixe: Encaixe = field(default_factory=Encaixe)
    medida: str = ""
    ate: QPointF = field(default_factory=QPointF)
    emprestadas: dict[str, str] = field(default_factory=dict)
    pontos: list[tuple[float, float]] = field(default_factory=list)


def _mm(valor: float) -> str:
    return decimal(f"{valor:.1f}")


class Mao:
    """Os gestos da ``folha``. ``novo_id``: quem dá os ids (a janela usa ``modelo.objetos.novo_id``)."""

    def __init__(self, folha: Folha, novo_id: Callable[[], str]):
        self.folha, self.novo_id = folha, novo_id
        self.selecao: list[str] = []
        self.ferramenta: Ferramenta | None = None
        self.gesto: Gesto | None = None
        self.sobre = ""  # o item embaixo do mouse

    # ------------------------------------------------------------------ as medidas

    @property
    def figura(self) -> Figura | None:
        """A figura como a tela a mostra: a do gesto, ou a do projeto."""
        return self.gesto.agora if self.gesto is not None else self.folha.figura

    def quadros(self, figura: Figura | None = None) -> dict[str, Quadro]:
        figura = figura or self.figura
        return self.folha.quadros(figura) if figura is not None else {}

    def mm(self, ponto: QPointF) -> tuple[float, float]:
        return ponto.x() / self.folha.por_mm, ponto.y() / self.folha.por_mm

    def px(self, ponto: tuple[float, float]) -> QPointF:
        return QPointF(ponto[0] * self.folha.por_mm, ponto[1] * self.folha.por_mm)

    def _grude(self, mods) -> float:
        """A distância (mm) em que se encaixa; 0: o ímã desligado. O Ctrl inverte a chave, como na Análise."""
        return ajustes().raio / 2 / self.folha.por_mm if ajustes().ligado != bool(mods & Ctrl) else 0.0

    def _passo(self, mods) -> float:
        return ajustes().passo if ajustes().angulo_ligado else PASSO_COM_O_SHIFT if mods & Shift else 0.0

    def _vizinhas(self, figura: Figura, quadros: dict[str, Quadro], menos) -> list[Caixa]:
        """As caixas em que se encaixa: as dos outros itens à vista (de um painel da grade, a área dos dados)."""
        saida = [quadros[o.id].limites for o in figura.objetos if o.id not in menos and not o.oculto]
        for p in figura.paineis:
            if p.id in menos or p.oculto:
                continue
            area = None if figura.livre else self.folha.area_dos_dados(p.id)
            if area is None:
                saida.append(quadros[p.id].limites)
            else:
                saida.append((*self.mm(area.topLeft()), *self.mm(area.bottomRight())))
        return saida

    def itens(self) -> list[Painel | Objeto]:
        figura = self.figura
        return [i for id_ in self.selecao if (i := figura.item(id_)) is not None] if figura is not None else []

    # ------------------------------------------------------------------ escolher

    def escolher(self, ids) -> None:
        """A escolha, na ordem em que se clicou (o primeiro é o modelo de igualar os tamanhos)."""
        figura = self.figura
        ids = [i for i in dict.fromkeys(ids) if figura is not None and figura.item(i) is not None]
        if ids != self.selecao:
            self.selecao = ids
            self.folha.selecaoMudou.emit(list(ids))
        self.folha.atualizar()

    def do_grupo(self, id_: str) -> list[str]:
        figura = self.figura
        assert figura is not None
        juntos = arrumar.com_o_grupo(figura, {id_})
        return [id_, *(i for i in figura.em_camadas() if i in juntos and i != id_)]

    def item_em(self, ponto: QPointF) -> str:
        figura = self.figura
        if figura is None:
            return ""
        folga = FOLGA_DO_CLIQUE / self.folha.por_mm
        return no_mouse.item_em(figura, self.quadros(), *self.mm(ponto), folga)

    # ------------------------------------------------------------------ as alças

    def caixa_da_selecao(self) -> Quadro | None:
        """O quadro das alças: o do item escolhido ou o que envolve vários."""
        quadros = self.quadros()
        ids = [i for i in self.selecao if i in quadros]
        if not ids:
            return None
        if len(ids) == 1:
            return quadros[ids[0]]
        x0, y0, x1, y1 = arrumar.uniao(quadros[i].limites for i in ids)
        return Quadro(x0, y0, x1 - x0, y1 - y0)

    def alcas(self) -> list[Alca]:
        """As da escolha, as de cima primeiro (as que o mouse tenta antes)."""
        itens, q = self.itens(), self.caixa_da_selecao()
        if q is None or any(i.travado for i in itens) or (self.gesto is not None and self.gesto.andou):
            return []
        figura = self.figura
        assert figura is not None
        if any(isinstance(i, Painel) for i in itens) and not figura.livre:
            return []
        saida: list[Alca] = []
        um = itens[0] if len(itens) == 1 else None
        if isinstance(um, Objeto) and um.tipo in DE_PONTOS:
            saida += [Alca("ponto", k, self.px(p)) for k, p in enumerate(arrumar.pontos_na_pagina(um))]
        if isinstance(um, Objeto) and um.alvo is not None and um.ligacao != "nenhuma":
            saida.append(Alca("alvo", 0, self.px(um.alvo)))
        if not (isinstance(um, Objeto) and um.tipo in ABERTOS) and not any(isinstance(i, Painel) for i in itens):
            cima, meio = self.px(q.alca((0, -1))), self.px(q.centro)
            d = math.hypot(cima.x() - meio.x(), cima.y() - meio.y())
            g = math.radians(q.giro)
            fora = QPointF(-math.sin(g), -math.cos(g)) if d < 1 else (cima - meio) / d
            saida.append(Alca("giro", 0, cima + fora * DISTANCIA_DO_GIRO))
        if um is None:
            quais = arrumar.CANTOS
        else:
            quais = arrumar.alcas(um) if isinstance(um, Objeto) else arrumar.TODAS_AS_ALCAS
        largo = q.largura * self.folha.por_mm >= LADO_COM_ALCA_NO_MEIO
        alto = q.altura * self.folha.por_mm >= LADO_COM_ALCA_NO_MEIO
        for a in quais:
            if (a[0] == 0 and not largo) or (a[1] == 0 and not alto and isinstance(um, Objeto) and um.tipo != "texto"):
                continue
            saida.append(Alca("lado" if 0 in a else "canto", a, self.px(q.alca(a))))
        return saida

    def alca_em(self, ponto: QPointF) -> Alca | None:
        perto = [(d, k, a) for k, a in enumerate(self.alcas()) if (d := _distancia(a.onde, ponto)) <= RAIO_DA_ALCA]
        return min(perto, key=lambda p: (round(p[0] / 3), p[1]))[2] if perto else None

    # ------------------------------------------------------------------ o mouse

    def _comecar(self, tipo: str, ponto: QPointF, ids: list[str], **campos) -> Gesto:
        base = self.folha.figura
        assert base is not None
        self.gesto = Gesto(tipo, ponto, base, self.quadros(base), ids, base, ate=ponto, **campos)
        return self.gesto

    def _apertar_com_a_ferramenta(self, ponto: QPointF, mods) -> bool:
        """Começa a forma da ferramenta escolhida, ou põe mais um ponto na que se faz ponto a ponto."""
        if self.gesto is not None and self.gesto.tipo == "pontos":
            self.gesto.pontos.append(self._ponto_novo(ponto, mods))
        elif self.ferramenta is None:
            return False
        elif self.ferramenta.por_pontos:
            self._comecar("pontos", ponto, []).pontos.append(self._ponto_novo(ponto, mods))
        else:
            self._comecar("criar", ponto, [])
        return True

    def apertar(self, ponto: QPointF, mods, elemento=None) -> bool:
        """O botão desceu. ``elemento``: o que da página há ali (a legenda, um nome de eixo); ``False``: o gesto é dele."""
        figura = self.folha.figura
        if figura is None:
            return False
        if self._apertar_com_a_ferramenta(ponto, mods):
            return True
        if (alca := self.alca_em(ponto)) is not None:
            tipo = {"giro": "girar", "ponto": "ponto", "alvo": "alvo"}.get(alca.tipo, "alca")
            self._comecar(tipo, ponto, list(self.selecao), alca=alca)
            return True
        id_ = self.item_em(ponto)
        painel = isinstance(figura.item(id_), Painel)
        if painel and (elemento is not None or mods & Ctrl or id_ == self.folha.modo_dos_dados):
            return False
        if id_:
            ids = self.do_grupo(id_)
            somava = bool(mods & Shift) and id_ in self.selecao
            if mods & Shift:
                self.escolher([*self.selecao, *ids])
            elif id_ not in self.selecao:
                self.escolher(ids)
            self._comecar("mover", ponto, list(self.selecao), pegou=id_, somava=somava)
            return True
        if elemento is not None or self.folha.painel_em(ponto.x(), ponto.y()):
            self.escolher([])
            return False
        if not mods & Shift:
            self.escolher([])
        self._comecar("laco", ponto, list(self.selecao))
        return True

    def mexer(self, ponto: QPointF, mods) -> None:
        """O mouse andou com o gesto em curso."""
        g = self.gesto
        if g is None:
            return
        g.ate = ponto
        if g.tipo == "pontos":
            g.agora = self._com_o_criado(g, self._dos_pontos(g, self._ponto_novo(ponto, mods)))
            self._mostrar(g, desenhar=True)
            return
        if not g.andou and _distancia(g.de, ponto) < ARRASTO_MINIMO:
            return
        if not g.andou and g.tipo == "mover" and mods & Alt:
            self._levar_uma_copia(g)
        g.andou = True
        g.encaixe, g.medida = Encaixe(), ""
        try:
            getattr(self, f"_{g.tipo}")(g, ponto, mods)
        except (FiguraInvalida, ValueError):
            return  # um lado que não vale: fica como estava
        self._mostrar(g, desenhar=g.tipo not in ("mover", "laco") or self._muda_de_forma(g))

    def _mostrar(self, g: Gesto, desenhar: bool) -> None:
        if desenhar and g.agora is not g.base:
            self.folha.previaPedida.emit(g.agora)
        self.folha.atualizar()

    def _muda_de_forma(self, g: Gesto) -> bool:
        return any(isinstance(i, Objeto) and i.tipo in MUDAM_DE_FORMA and i.alvo for i in map(g.base.item, g.ids))

    def soltar(self, ponto: QPointF, mods) -> None:
        """O botão subiu: grava o que mudou, ou resolve o clique."""
        g = self.gesto
        if g is None or g.tipo == "pontos":
            return
        self.gesto = None
        if g.tipo == "laco":
            a, b = self.mm(g.de), self.mm(g.ate)
            dentro = no_mouse.no_laco(g.base, g.quadros, a, b) if g.andou else []
            self.escolher([*g.ids, *dentro])
            if not g.andou:
                self.folha.paginaClicada.emit()
        elif g.tipo == "criar":
            self._criou(g, mods)
        elif not g.andou:
            self._clicou(g, mods)
        elif g.agora != g.base:
            self._gravar(g.agora, t(PASSOS_DO_DESFAZER["copiar" if g.emprestadas else g.tipo]))
        self.folha.previaPedida.emit(None)
        self.folha.atualizar()

    def _gravar(self, nova: Figura, texto: str, juntar: bool = False) -> None:
        """A mudança, já na tela antes de o projeto a devolver."""
        self.folha.figura = nova
        self.folha.figuraMudada.emit(nova, texto, juntar)

    def _clicou(self, g: Gesto, mods) -> None:
        if g.tipo != "mover":
            return
        if g.somava:
            sai = arrumar.com_o_grupo(g.base, {g.pegou})
            self.escolher([i for i in self.selecao if i not in sai])
        elif not mods & Shift:
            self.escolher(self.do_grupo(g.pegou))
        self.folha.clicou_no_item(g.pegou, g.de)

    def desistir(self) -> bool:
        """O Esc: larga o gesto, a ferramenta ou a escolha, nesta ordem; ``False``: não havia nada."""
        if self.gesto is not None:
            copiava, self.gesto = bool(self.gesto.emprestadas), None
            if copiava:
                self.escolher([])
            self.folha.previaPedida.emit(None)
        elif self.ferramenta is not None:
            self.usar(None)
        elif self.selecao:
            self.escolher([])
        else:
            return False
        self.folha.atualizar()
        return True

    # ------------------------------------------------------------------ cada gesto

    def _levar_uma_copia(self, g: Gesto) -> None:
        g.base, novos = arrumar.duplicar(g.base, set(g.ids), self.novo_id, 0.0, 0.0)
        # A ordem das cópias é a dos objetos e, depois, a dos painéis (``arrumar.duplicar``).
        antes = [o.id for o in g.base.objetos if o.id in g.ids] + [p.id for p in g.base.paineis if p.id in g.ids]
        g.emprestadas = dict(zip(novos, antes, strict=False))
        for novo, velho in g.emprestadas.items():
            g.quadros[novo] = g.quadros[velho]
        g.ids, g.agora = novos, g.base
        self.selecao = list(novos)
        self.folha.selecaoMudou.emit(list(novos))

    def _mover(self, g: Gesto, ponto: QPointF, mods) -> None:
        (x0, y0), (x1, y1) = self.mm(g.de), self.mm(ponto)
        dx, dy = x1 - x0, y1 - y0
        presos = ""
        if mods & Shift:
            presos = "y" if abs(dx) >= abs(dy) else "x"
            dx, dy = (dx, 0.0) if presos == "y" else (0.0, dy)
        caixa = arrumar.uniao(g.quadros[i].limites for i in g.ids)
        movida = (caixa[0] + dx, caixa[1] + dy, caixa[2] + dx, caixa[3] + dy)
        grude = self._grude(mods)
        if grude:
            tamanho = (g.base.largura_mm, g.base.altura_mm)
            g.encaixe = encaixar(
                movida, self._vizinhas(g.base, g.quadros, set(g.ids)), tamanho, g.base.margens_mm, grude
            )
            guias = tuple(guia for guia in g.encaixe.guias if guia.eixo not in presos)
            vaos = tuple(v for v in g.encaixe.vaos if v.eixo not in presos)
            g.encaixe = Encaixe(
                0.0 if presos == "x" else g.encaixe.dx, 0.0 if presos == "y" else g.encaixe.dy, guias, vaos
            )
        eixos = {guia.eixo for guia in g.encaixe.guias} | {v.eixo for v in g.encaixe.vaos}
        dx = dx + g.encaixe.dx if "x" in eixos else dx if presos == "x" else round(caixa[0] + dx, 1) - caixa[0]
        dy = dy + g.encaixe.dy if "y" in eixos else dy if presos == "y" else round(caixa[1] + dy, 1) - caixa[1]
        g.agora = arrumar.mover(g.base, g.ids, dx, dy)
        g.medida = f"{_mm(caixa[0] + dx)} · {_mm(caixa[1] + dy)} mm"

    def _alca(self, g: Gesto, ponto: QPointF, mods) -> None:
        assert g.alca is not None and isinstance(g.alca.dado, tuple)
        alca = g.alca.dado
        itens = [i for i in map(g.base.item, g.ids) if i is not None]
        um = itens[0] if len(itens) == 1 else None
        if um is not None:
            q = g.quadros[um.id]
        else:
            x0, y0, x1, y1 = arrumar.uniao(g.quadros[i].limites for i in g.ids)
            q = Quadro(x0, y0, x1 - x0, y1 - y0)
        # A alça anda o que o mouse andou, e não pula para o meio dele.
        inicio = q.alca(alca)
        (mx, my), (nx, ny) = self.mm(g.de), self.mm(ponto)
        x, y = inicio[0] + nx - mx, inicio[1] + ny - my
        grude = self._grude(mods)
        if grude and not q.giro:
            eixos = ("x" if alca[0] else "") + ("y" if alca[1] else "")
            tamanho = (g.base.largura_mm, g.base.altura_mm)
            vizinhas = self._vizinhas(g.base, g.quadros, set(g.ids))
            g.encaixe = encaixar_ponto((x, y), vizinhas, tamanho, g.base.margens_mm, grude, eixos)
            x, y = x + g.encaixe.dx, y + g.encaixe.dy
        juntos = um is None or (isinstance(um, Objeto) and arrumar.na_proporcao(um, alca))
        proporcao = juntos or (bool(mods & Shift) and 0 not in alca)
        novo = arrumar.redimensionar(q, alca, (x, y), proporcao=proporcao, do_centro=bool(mods & Alt))
        if not g.encaixe.guias and not q.giro and not proporcao and not mods & Alt:
            novo = _redondo(q, novo, alca)
        if um is not None:
            g.agora = arrumar.com_a_caixa(g.base, um.id, q, novo, alca)
        else:
            parado = q.centro if mods & Alt else q.alca((-alca[0], -alca[1]))
            g.agora = arrumar.escalar(g.base, g.ids, novo.largura / max(q.largura, 1e-9), parado, g.quadros)
        depois = self.quadros(g.agora).get(um.id, novo) if um is not None else novo
        g.medida = f"{_mm(depois.largura)} × {_mm(depois.altura)} mm"
        if isinstance(um, Objeto) and um.tipo in arrumar.A_LETRA_CRESCE and 0 not in alca:
            agora = g.agora.item(um.id)
            assert isinstance(agora, Objeto)
            g.medida = f"{_mm(agora.tamanho_pt)} pt"

    def _girar(self, g: Gesto, ponto: QPointF, mods) -> None:
        ids = [i for i in g.ids if i in g.quadros]
        if len(ids) == 1:
            q = g.quadros[ids[0]]
        else:
            x0, y0, x1, y1 = arrumar.uniao(g.quadros[i].limites for i in ids)
            q = Quadro(x0, y0, x1 - x0, y1 - y0)
        centro = self.px(q.centro)
        meio = (centro.x(), centro.y())
        delta = angulo.angulo_de(meio, (ponto.x(), ponto.y())) - angulo.angulo_de(meio, (g.de.x(), g.de.y()))
        giro, _preso = angulo.prender_o_giro(q.giro + delta, 0.0 if mods & Ctrl else self._passo(mods))
        giro = giro if _preso else round(giro)
        g.agora = arrumar.girar(g.base, g.ids, giro - q.giro, q.centro, g.quadros)
        g.medida = f"{decimal(f'{angulo.normalizar(giro):g}')}°"

    def _ponto_preso(self, g: Gesto, ponto: QPointF, mods, de: tuple[float, float] | None) -> tuple[float, float]:
        """Um ponto na página: numa guia, num múltiplo do passo de ângulo a partir de ``de``, ou no mouse."""
        x, y = self.mm(ponto)
        grude = self._grude(mods)
        if grude:
            tamanho = (g.base.largura_mm, g.base.altura_mm)
            g.encaixe = encaixar_ponto(
                (x, y), self._vizinhas(g.base, g.quadros, set(g.ids)), tamanho, g.base.margens_mm, grude
            )
        passo = 0.0 if mods & Ctrl else self._passo(mods)
        if de is not None and passo:
            origem = self.px(de)
            raio = math.inf if mods & Shift else float(ajustes().raio) / 2
            d = angulo.prender((origem.x(), origem.y()), (ponto.x(), ponto.y()), passo, raio)
            if d.presa:
                g.encaixe = Encaixe()
                g.medida = f"{decimal(f'{d.angulo:g}')}°"
                return self.mm(QPointF(d.x, d.y))
        return x + g.encaixe.dx, y + g.encaixe.dy

    def _ponto(self, g: Gesto, ponto: QPointF, mods) -> None:
        o = g.base.item(g.ids[0])
        assert isinstance(o, Objeto) and g.alca is not None and isinstance(g.alca.dado, int)
        k, pontos = g.alca.dado, arrumar.pontos_na_pagina(o)
        vizinho = pontos[k - 1] if k else pontos[1]
        novo = self._ponto_preso(g, ponto, mods, vizinho)
        g.agora = arrumar.com_o_ponto(g.base, o.id, k, novo)
        g.medida = " · ".join(filter(None, (f"{_mm(math.dist(vizinho, novo))} mm", g.medida)))

    def _alvo(self, g: Gesto, ponto: QPointF, mods) -> None:
        o = g.base.item(g.ids[0])
        assert isinstance(o, Objeto)
        alvo = self._ponto_preso(g, ponto, mods, None)
        g.agora = arrumar.com_os_itens(g.base, {o.id: o.com(alvo=alvo)})

    def _laco(self, g: Gesto, _ponto: QPointF, _mods) -> None:
        pass  # só a tela o mostra

    # ------------------------------------------------------------------ criar

    def usar(self, ferramenta: Ferramenta | None) -> None:
        """A ferramenta do próximo gesto (``None``: o ponteiro)."""
        self.ferramenta = ferramenta
        self.gesto = None
        self.folha.ferramentaMudou.emit(ferramenta)
        self.folha.mudar_o_cursor()
        self.folha.atualizar()

    def _com_o_criado(self, g: Gesto, o: Objeto | None) -> Figura:
        return g.base if o is None else g.base.com(objetos=(*g.base.objetos, o))

    def _criar(self, g: Gesto, ponto: QPointF, mods) -> None:
        assert self.ferramenta is not None
        f = self.ferramenta
        a = self._ponto_preso(g, g.de, mods & Ctrl, None)
        linha = f.tipo in ("linha", "seta")
        b = self._ponto_preso(g, ponto, mods, a if linha else None)
        o = no_mouse.do_arrasto(
            f.tipo,
            "novo",
            a,
            b,
            quadrado=bool(mods & Shift),
            do_centro=bool(mods & Alt) and not linha,
            escala=no_mouse.escala_da(g.base),
            **f.campos,
        )
        g.agora = self._com_o_criado(g, o)
        g.medida = (
            f"{_mm(math.dist(a, b))} mm"
            if linha
            else f"{_mm(o.largura or abs(b[0] - a[0]))} × {_mm(o.altura or abs(b[1] - a[1]))} mm"
        )

    def _criou(self, g: Gesto, mods) -> None:
        assert self.ferramenta is not None
        f = self.ferramenta
        if g.andou and g.agora is not g.base:
            o = g.agora.objetos[-1]
        else:
            onde, escala = self._ponto_preso(g, g.de, mods, None), no_mouse.escala_da(g.base)
            o = no_mouse.do_clique(f.tipo, "novo", onde, escala=escala, **f.campos)
        self.por(o)

    def por(self, o: Objeto) -> None:
        """O objeto na página, por cima de tudo e escolhido; um texto abre o editor."""
        figura = self.folha.figura
        if figura is None:
            return
        o = o.com(id=self.novo_id())
        self.usar(None)
        self._gravar(figura.com(objetos=(*figura.objetos, o)), t("Pôr: {}").format(t(objs_nome(o)).lower()))
        self.escolher([o.id])
        if o.tipo in DE_TEXTO and o.tipo != "chamada":
            self.folha.editar_o_texto(o.id, novo=True)

    def _ponto_novo(self, ponto: QPointF, mods) -> tuple[float, float]:
        g = self.gesto
        assert g is not None
        g.encaixe, g.medida = Encaixe(), ""
        return self._ponto_preso(g, ponto, mods, g.pontos[-1] if g.pontos else None)

    def _dos_pontos(self, g: Gesto, mais: tuple[float, float] | None = None) -> Objeto | None:
        assert self.ferramenta is not None
        f = self.ferramenta
        pontos = [*g.pontos, *([mais] if mais is not None else [])]
        escala = no_mouse.escala_da(g.base)
        feito = no_mouse.dos_pontos(f.tipo, "novo", pontos, escala=escala, **f.campos)
        if feito is None and len(pontos) > 1:  # o polígono, ainda com dois pontos: a linha entre eles
            feito = no_mouse.dos_pontos("polilinha", "novo", pontos, escala=escala)
        return feito

    def fechar_os_pontos(self) -> bool:
        """O duplo clique, o Enter ou o botão direito: a linha de vários pontos está pronta."""
        g = self.gesto
        if g is None or g.tipo != "pontos":
            return False
        assert self.ferramenta is not None
        f, escala = self.ferramenta, no_mouse.escala_da(g.base)
        o = no_mouse.dos_pontos(f.tipo, "novo", g.pontos, escala=escala, **f.campos)
        self.gesto = None
        if o is None:
            self.usar(None)
        else:
            self.por(o)
        self.folha.previaPedida.emit(None)
        return True

    # ------------------------------------------------------------------ o teclado

    def setas(self, tecla, mods) -> bool:
        """As setas movem a escolha 1 mm (10 com o Shift, 0,1 com o Ctrl); as seguidas são um passo só de desfazer."""
        figura = self.folha.figura
        if figura is None or not self.selecao or tecla not in SETAS or self.gesto is not None:
            return False
        passo = PASSO_DAS_SETAS_MM["shift" if mods & Shift else "ctrl" if mods & Ctrl else ""]
        dx, dy = SETAS[tecla]
        nova = arrumar.mover(figura, self.selecao, dx * passo, dy * passo)
        if nova != figura:
            self._gravar(nova, t(PASSOS_DO_DESFAZER["mover"]), juntar=True)
        return True


def objs_nome(o: Objeto) -> str:
    from ...dados.objetos_da_pagina import TIPOS

    return TIPOS[o.tipo]


def _distancia(a: QPointF, b: QPointF) -> float:
    return math.hypot(a.x() - b.x(), a.y() - b.y())


def _redondo(antes: Quadro, novo: Quadro, alca: tuple[int, int]) -> Quadro:
    """Os lados que a alça muda, em décimos de milímetro; o lado de lá não anda."""
    x0, y0, x1, y1 = novo.x, novo.y, novo.x + novo.largura, novo.y + novo.altura
    if alca[0] > 0:
        x1 = x0 + max(round(novo.largura, 1), arrumar.LADO_MINIMO_MM)
    elif alca[0] < 0:
        x0 = x1 - max(round(novo.largura, 1), arrumar.LADO_MINIMO_MM)
    if alca[1] > 0:
        y1 = y0 + max(round(novo.altura, 1), arrumar.LADO_MINIMO_MM)
    elif alca[1] < 0:
        y0 = y1 - max(round(novo.altura, 1), arrumar.LADO_MINIMO_MM)
    return Quadro(x0, y0, x1 - x0, y1 - y0, antes.giro)


__all__ = ["Alca", "Ferramenta", "Gesto", "Mao"]
