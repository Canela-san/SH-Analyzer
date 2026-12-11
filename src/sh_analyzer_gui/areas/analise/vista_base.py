"""O contrato comum das vistas da Análise (EST-02 do docs/master-plan.md).

Toda vista de um tipo do registro (``dados/tipos_de_vista.py``) herda da :class:`VistaBase`: a de tempo, a de
espectro, as ligadas (``VistaLigada``: as bandas, o espectrograma, os harmônicos, o XY, o histograma...) e a dos
perfis de sonda. Antes eram duas hierarquias, e o que uma vista sabia chegava às outras copiado. O contrato:

- ``vista``: o modelo da vista, com o tipo e o estado salvo no projeto (o nome, as opções e os traços);
- ``tipo``: o tipo do registro (``vista.tipo``);
- ``barra``: a barra da vista (``BarraDaVista``);
- ``anotacoes_da_vista()``: as anotações (``None`` nas vistas que não as têm);
- ``widget_da_imagem()``: o que exportar a imagem e citar no caderno copiam;
- ``secao_da_ajuda``: a seção do manual do tipo;
- ``incerteza_mudou()``: reescrever a tabela própria, se há uma, com o ± ou sem ele;
- ``soltar()`` e ``emitir_regiao()``: largar o que a vista segura ao fechar e dizer o trecho que ela mede;
- o sinal ``semRegiao``.

``tests/gui/test_gui_contrato_das_vistas.py`` abre uma vista de cada tipo registrado e confere o contrato."""

from __future__ import annotations

from typing import TYPE_CHECKING, cast

from PySide6.QtCore import QCoreApplication

from ... import idioma
from ...dados import tipos_de_vista

if TYPE_CHECKING:
    from PySide6.QtCore import Signal
    from PySide6.QtWidgets import QWidget

    from ...dados.espectros import TrechoDoTraco
    from ...modelo.objetos import Traco, Vista
    from .anotacoes import AnotacoesDaVista

MEMBROS_DO_CONTRATO = (
    "vista",
    "tipo",
    "barra",
    "anotacoes_da_vista",
    "widget_da_imagem",
    "secao_da_ajuda",
    "incerteza_mudou",
    "soltar",
    "emitir_regiao",
    "trechos_da_conta",
    "perfis_da_conta",
    "semRegiao",
)


def nota_dos_ruins(quantos: int) -> str:
    """O que dizer de uma conta que pulou ``quantos`` trechos marcados como ruins ('' sem nenhum)."""
    if not quantos:
        return ""
    if quantos == 1:
        return QCoreApplication.translate("VistaBase", "sem o trecho marcado como ruim")
    return QCoreApplication.translate("VistaBase", "sem os {} trechos marcados como ruins").format(quantos)


class VistaBase:
    """O que toda vista da Análise cumpre (o docstring do módulo). Um mixin antes do ``QWidget``: ela não cria nada,
    só lê o que cada vista já tem."""

    vista: Vista

    if TYPE_CHECKING:  # o que cada vista traz (MEMBROS_DO_CONTRATO)
        semRegiao: Signal

        def soltar(self) -> None: ...
        def emitir_regiao(self) -> None: ...

    @property
    def tipo(self) -> str:
        return self.vista.tipo

    @property
    def secao_da_ajuda(self) -> str:
        return tipos_de_vista.SECOES_DA_AJUDA.get(self.vista.tipo, "")

    def anotacoes_da_vista(self) -> AnotacoesDaVista | None:
        return getattr(self, "anotacoes", None)

    def incerteza_mudou(self) -> None:
        """O ± das tabelas foi ligado ou desligado (CIE-02): a vista com uma tabela própria a reescreve."""

    def nomear(self, nome: str) -> None:
        """O nome da vista para o leitor de tela: nela, no gráfico e na tabela dela (onde o foco para)."""
        for w in (cast("QWidget", self), self.widget_da_imagem()):
            w.setAccessibleName(nome)
        if (tabela := getattr(self, "tabela", None)) is not None:
            tabela.setAccessibleName(idioma.t("Tabela de {}").format(nome))

    def trechos_da_conta(self) -> list[tuple[Traco, TrechoDoTraco]]:
        """Os traços que a vista usa e o trecho de cada um (o console e o "gravar como script", CIE-09). Nas análises de
        dois sinais, o primeiro e o segundo. Vazia sem traço."""
        return []

    def perfis_da_conta(self) -> tuple[str, ...]:
        """Os arquivos dos perfis que a vista mostra (só a de sonda)."""
        return ()

    def widget_da_imagem(self) -> QWidget:
        grafico: QWidget | None = getattr(self, "grafico", None)
        return grafico if grafico is not None else cast("QWidget", self)


if TYPE_CHECKING:

    class VistaNaTela(VistaBase, QWidget):
        """O que uma aba da Análise mostra: um widget que é uma vista."""
