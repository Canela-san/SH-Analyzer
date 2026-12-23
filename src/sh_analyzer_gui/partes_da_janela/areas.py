"""As áreas (a Análise, as Figuras e a Aquisição), uma página cada: montar sob demanda, trocar e levar uma vista à Análise.

Um mixin da ``JanelaPrincipal`` (EST-01): os atributos que ele usa e não cria vêm de ``self``."""

# O self de um mixin é a classe que o compõe, e não uma base dele: só esta conferência do pyright não vale aqui.
# pyright: reportGeneralTypeIssues=false

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QWidget,
)
from shiboken6 import isValid

from ..areas.aquisicao.textos import resumo
from ..componentes.acessibilidade import em_pausa, nomear_os_botoes
from ..dados.desenho import aquecimento
from ..modelo.objetos import Vista
from ..servicos.ociosidade import QuandoParado
from ..tema import movimento
from .constantes import (
    AREA_ANALISE,
    AREA_AQUISICAO,
    AREA_FIGURAS,
    ESPERA_PARA_MONTAR_MS,
)

if TYPE_CHECKING:
    from ..areas.aquisicao.area import AreaDeAquisicao
    from ..areas.figuras.area import AreaDeFiguras
    from ..janela import JanelaPrincipal


class AreasDaJanela:
    # ------------------------------------------------------------------ as áreas montadas depois

    @property
    def aquisicao(self: JanelaPrincipal) -> AreaDeAquisicao:
        """A área Aquisição (montada no primeiro uso, ou logo depois da primeira pintura)."""
        if self._aquisicao is None:
            from ..areas.aquisicao.area import AreaDeAquisicao

            area = AreaDeAquisicao(
                self.conexao_da_placa,
                self.saude_da_placa,
                lambda: self.controle.dialogos,
                self.transferencias_da_placa,
                abrir_na_analise=lambda caminhos: self._na_analise(self.controle.abrir_capturas(caminhos)),
                abrir_no_projeto=lambda caminhos: self.controle.abrir_capturas(caminhos),
                mostrar_na_analise=self._mostrar_na_analise,
                parent=self.paginas,  # já no lugar: trocar de pai uma área pronta refaz o estilo dela inteira
            )
            area.caderno.mudou.connect(self.area.cadernos_mudaram)
            area.captura.mudou.connect(self._captura_da_placa_mudou)
            self._aquisicao = area
            self._trocar_a_pagina(AREA_AQUISICAO, area)
            area.acompanhar(self.projeto)
        return self._aquisicao

    @property
    def figuras(self: JanelaPrincipal) -> AreaDeFiguras:
        """A área Figuras (montada no primeiro uso, ou logo depois da primeira pintura)."""
        if self._figuras is None:
            from ..areas.figuras.area import AreaDeFiguras

            area = AreaDeFiguras(
                self.area,
                self.tarefas,
                self.materializacoes,
                vista_ativa=self.vista_ativa,
                dialogos_de=lambda: self.controle.dialogos,
                parent=self.paginas,
            )
            area.resumoMudou.connect(self.status_da_figura.setText)
            area.vistaPedida.connect(self._ir_da_figura)
            area.analisePedida.connect(lambda: self.mostrar_area(AREA_ANALISE))
            self._figuras = area
            self._trocar_a_pagina(AREA_FIGURAS, area)
            area.acompanhar(self.projeto)
        return self._figuras

    def _trocar_a_pagina(self: JanelaPrincipal, indice: int, pagina: QWidget) -> None:
        vazia = self._paginas_das_areas[indice]
        posicao = self.paginas.indexOf(vazia)
        atual = self.paginas.currentWidget() is vazia
        self.paginas.insertWidget(posicao, pagina)
        self.paginas.removeWidget(vazia)
        vazia.deleteLater()
        self._paginas_das_areas[indice] = pagina
        if atual:
            self.paginas.setCurrentWidget(pagina)

    def montar_antes_de_abrir(self: JanelaPrincipal) -> None:
        """As duas áreas montadas já, com a janela ainda escondida (a tela de carregamento à vista: a janela abre
        pronta). Com ``SH_ANALYZER_AREAS_SO_NO_USO``, como nos testes, só no primeiro uso."""
        if os.environ.get("SH_ANALYZER_AREAS_SO_NO_USO"):
            return
        with em_pausa():
            for area in (lambda: self.figuras, lambda: self.aquisicao):  # as propriedades montam na primeira leitura
                nomear_os_botoes(area())

    def montar_as_areas(self: JanelaPrincipal) -> None:
        """As duas áreas que faltam, uma por vez, com a janela já na tela (com ``SH_ANALYZER_AREAS_SO_NO_USO``, como
        nos testes, só no primeiro uso)."""
        if os.environ.get("SH_ANALYZER_AREAS_SO_NO_USO"):
            return
        QTimer.singleShot(ESPERA_PARA_MONTAR_MS, lambda: isValid(self) and self.figuras)
        QTimer.singleShot(2 * ESPERA_PARA_MONTAR_MS, lambda: isValid(self) and self.aquisicao)

    def preparar_as_figuras(self: JanelaPrincipal) -> None:
        """O Matplotlib importado em partes, com o programa parado (FIG-08): a primeira figura sai em ~0,1 s, e não em mais de
        um segundo. Nada disto roda com ``SH_ANALYZER_AREAS_SO_NO_USO`` (os testes)."""
        if os.environ.get("SH_ANALYZER_AREAS_SO_NO_USO") or aquecimento.pronto():
            return

        def parte() -> bool:
            if aquecimento.pronto():
                return False
            self.tarefas.iniciar(
                "Preparar as figuras", lambda _progresso, _cancelado: aquecimento.proxima_parte(), mostrar=False
            )
            return True

        mouse_parado = QuandoParado(parte, parent=self)
        parado = mouse_parado.esta_parado
        mouse_parado.esta_parado = lambda: parado() and not self.tarefas.ativas
        mouse_parado.comecar()

    def vista_ativa(self: JanelaPrincipal) -> Vista | None:
        """A vista da aba aberta: onde um canal novo é plotado."""
        return self.area.vista_ativa()

    # ------------------------------------------------------------------ as áreas

    @property
    def area_atual(self: JanelaPrincipal) -> int:
        pagina = self.paginas.currentWidget()
        return next(i for i, p in self._paginas_das_areas.items() if p is pagina)

    def mostrar_area(self: JanelaPrincipal, indice: int) -> None:
        """Mostra a área ``indice`` (``AREA_ANALISE``, ``AREA_FIGURAS``, ``AREA_AQUISICAO``): a página dela, a parte
        dela na barra de status e o seletor da barra superior."""
        self.conferir_o_programa()  # a área pode precisar de um módulo que o arquivo novo não tem mais no lugar
        if indice == AREA_FIGURAS:
            self.figuras  # noqa: B018 -- monta, se ainda não montou
        elif indice == AREA_AQUISICAO:
            self.aquisicao  # noqa: B018
        pagina = self._paginas_das_areas.get(indice)
        if pagina is None:
            return
        if self.barra.areas.escolhida != indice:
            self.barra.areas.blockSignals(True)
            self.barra.areas.escolher(indice)
            self.barra.areas.blockSignals(False)
        movimento.trocar_pagina(self.paginas, pagina, direcao=indice - self.area_atual)  # MOV-02
        self.status_por_area.setCurrentIndex({AREA_ANALISE: 0, AREA_AQUISICAO: 1, AREA_FIGURAS: 2}[indice])
        if indice == AREA_AQUISICAO:
            self._visitou_a_aquisicao = True

    def _mostrar_na_analise(self: JanelaPrincipal, caminhos) -> None:
        """As capturas na Análise: as que ainda não estão no projeto entram, e a área troca."""
        no_projeto = {f.caminho.resolve() for f in self.projeto.fontes if not f.esta_ausente}
        faltam = [c for c in map(Path, caminhos) if c.resolve() not in no_projeto]
        if faltam:
            self.controle.abrir_capturas(faltam)
        self.mostrar_area(AREA_ANALISE)

    def _na_analise(self: JanelaPrincipal, abriu: object) -> None:
        """Depois de abrir uma captura ou um projeto (de qualquer área), a Análise, onde ele aparece."""
        if abriu:
            self.mostrar_area(AREA_ANALISE)

    def figura_da_vista_ativa(self: JanelaPrincipal) -> bool:
        """FG-01: a vista aberta na Análise vira uma figura, e a janela vai para as Figuras com ela escolhida."""
        from ..areas.figuras.area import TIPOS_COM_FIGURA

        vista = self.vista_ativa()
        if vista is None or vista.tipo not in TIPOS_COM_FIGURA:
            return False
        self.figuras.figura_da_vista(vista)
        self.mostrar_area(AREA_FIGURAS)
        return True

    def _captura_da_placa_mudou(self: JanelaPrincipal) -> None:
        """O chip da placa respira enquanto ela captura (MOV-08)."""
        self.barra.chip_placa.capturando(self._aquisicao is not None and self._aquisicao.captura.rodando)

    def _placa_mudou(self: JanelaPrincipal) -> None:
        """O chip da barra superior: o estado da placa, sempre à vista. Conectada e não pronta para capturar (um erro
        no diagnóstico), ele fica em atenção, com o motivo na dica."""
        r = resumo(self.conexao_da_placa)
        nivel, detalhe = r.nivel, r.detalhe
        if self.conexao_da_placa.estado != "desconectada" and self._aquisicao is None:
            self.aquisicao  # noqa: B018 -- a placa em uso: a área (o caderno, a conferência) já ouve
        saude = self.saude_da_placa.saude
        if nivel == "conectada" and saude is not None and saude.tem_diagnostico:
            erros = [p for p in saude.diagnostico(self.saude_da_placa.firmware_do_aplicativo) if p.nivel == "erro"]
            if erros:
                nivel = "atencao"
                detalhe = self.tr("{} Não está pronta para capturar: {}").format(detalhe, erros[0].texto)
        self.barra.chip_placa.definir(nivel, r.titulo, detalhe)
