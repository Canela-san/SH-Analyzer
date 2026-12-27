#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.13"
# dependencies = [
#     "numpy>=1.20", "scipy>=1.15.3", "matplotlib>=3.10.9", "h5py>=3.0", "rich>=13.7",
#     "PySide6>=6.8", "pyqtgraph>=0.14", "platformdirs>=4",
#     "asyncssh>=2.17", "zeroconf>=0.136", "pyserial>=3.5", "keyring>=25", "pyte>=0.8.2",
# ]
# ///
"""As fotos da interface sem tela, e a comparação de duas pastas delas (QLD-06 do docs/master-plan.md).

    scripts/fotografar.py tirar .fotos/hoje
    scripts/fotografar.py tirar .fotos/ontem --codigo /tmp/ontem/src
    scripts/fotografar.py comparar .fotos/ontem .fotos/hoje --diferencas .fotos/diferencas
    scripts/fotografar.py readme

``tirar`` abre o aplicativo com a captura de exemplo e fotografa cada tipo de vista da Análise, as Figuras e cada seção
da Aquisição, em cada tema, largura e idioma (``analise-espectro-1280-claro-pt.png``). A configuração e o cache ficam
numa pasta temporária, a busca de placas só vê o simulador e as animações ficam desligadas: com o mesmo código, duas
rodadas dão as mesmas fotos.

``comparar`` olha blocos de 16 × 16 pixels: a média da diferença de cor de cada um. Um bloco mudou quando ela passa do
que se vê (``LIMITE_DO_BLOCO``); o resto (o serrilhado de uma letra, 1 nível de cor) não conta. As fotos que mudaram
saem na pasta das diferenças, lado a lado com a de antes e com os blocos marcados. O código de saída é 3 quando alguma
mudou (um erro sai com 1): quem olha decide se era para mudar.

``readme`` refaz a foto do aplicativo no README (DOC-05), nos temas claro e escuro: o tempo em cima, com três ciclos da
tensão do exemplo, e o espectro de Welch da captura inteira embaixo. A versão do rodapé vai também no arquivo (a tag
Software do EXIF), e um teste cobra que seja a do ``pyproject.toml``: a foto é refeita a cada versão.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast

import numpy as np

if TYPE_CHECKING:
    from PySide6.QtWidgets import QWidget
    from sh_analyzer_gui.areas.analise.vista_tempo import VistaDeTempo
    from sh_analyzer_gui.modelo.objetos import Vista

FONTES = Path(__file__).resolve().parents[1] / "src"
ALTURAS = {1280: 800, 1920: 1080}
TEMAS = {"claro": ("claro", "normal"), "escuro": ("escuro", "normal"), "contraste": ("escuro", "alto")}
IDIOMAS = {"pt": "pt-BR", "en": "en"}

TAMANHO_DO_README = (1600, 960)
TRECHO_DO_README_S = (1.0, 1.05)  # três ciclos de 60 Hz
PASTA_DO_README = FONTES.parent / "docs" / "images" / "readme"
SOFTWARE = 0x0131  # a tag do EXIF com o programa que fez a imagem: "SH-Analyzer 1.4.5"
TAMANHO_DO_MANUAL = (1440, 900)
FOTOS_DO_MANUAL = {
    "tempo": "analise-tempo",
    "ima": "manual-ima",
    "aparencia": "manual-aparencia",
    "espectro": "analise-espectro",
    "bandas": "analise-bandas",
    "espectrograma": "analise-espectrograma",
    "harmonicos": "analise-harmonicos",
    "xy": "analise-xy",
    "histograma": "analise-histograma",
    "eventos": "analise-eventos",
    "qualidade": "analise-qualidade",
    "transferencia": "analise-transferencia",
    "metricas": "analise-metricas",
    "instrumento": "analise-instrumento",
    "perfis": "analise-sonda",
    "figuras": "manual-estudio",
    "aquisicao": "aquisicao-visao-geral",
}
"""As fotos do manual (``manual/montar.py`` as põe no alto da página): a seção do guia e a cena do fotógrafo."""

PECAS_DO_PASSEIO = ("areas", "busca", "botoes", "projeto", "barra_da_vista", "vista", "inspetor", "inferior", "status")
"""As partes da janela do passeio numerado (``janela.json``, ao lado das fotos ``janela-<tema>.webp``), na ordem dos
números; o texto de cada uma é o ``PASSEIO`` do ``manual/montar.py``."""

BLOCO = 16  # pixels
LIMITE_DO_BLOCO = 4.0  # a média da diferença de cor do bloco, em níveis de 0 a 255, no canal que mais mudou
VERMELHO = (230, 40, 40)
SAIDA_MUDOU = 3


# ------------------------------------------------------------------------------------------------------- a comparação
@dataclass(frozen=True)
class Comparacao:
    """Uma foto contra a de antes. ``blocos``: o mapa dos que mudaram, ou None quando o tamanho é outro."""

    nome: str
    estado: str  # "igual", "mudou", "outro tamanho", "nova" ou "sumiu"
    fracao: float = 0.0  # dos blocos
    blocos: np.ndarray | None = None


def blocos_que_mudaram(antes: np.ndarray, depois: np.ndarray) -> np.ndarray:
    """O mapa (linhas × colunas de blocos) do que mudou entre duas imagens ``uint8`` de altura × largura × 3."""
    diferenca = np.abs(antes.astype(np.int16) - depois.astype(np.int16)).astype(np.float32)
    altura, largura, canais = diferenca.shape
    linhas, colunas = -(-altura // BLOCO), -(-largura // BLOCO)
    cheia = np.zeros((linhas * BLOCO, colunas * BLOCO, canais), np.float32)
    cheia[:altura, :largura] = diferenca
    medias = cheia.reshape(linhas, BLOCO, colunas, BLOCO, canais).mean(axis=(1, 3))
    return medias.max(axis=2) > LIMITE_DO_BLOCO


def comparar_imagens(nome: str, antes: np.ndarray, depois: np.ndarray) -> Comparacao:
    if antes.shape != depois.shape:
        return Comparacao(nome, "outro tamanho", 1.0)
    blocos = blocos_que_mudaram(antes, depois)
    return Comparacao(nome, "mudou" if blocos.any() else "igual", float(blocos.mean()), blocos)


def ler_foto(caminho: Path) -> np.ndarray:
    from PySide6.QtGui import QImage

    imagem = QImage(str(caminho)).convertToFormat(QImage.Format.Format_RGB888)
    if imagem.isNull():
        raise ValueError(f"{caminho} não é uma imagem")
    linhas = np.frombuffer(imagem.constBits(), np.uint8).reshape(imagem.height(), imagem.bytesPerLine())
    return linhas[:, : 3 * imagem.width()].reshape(imagem.height(), imagem.width(), 3).copy()


def gravar_foto(caminho: Path, pixels: np.ndarray) -> None:
    from PySide6.QtGui import QImage

    pixels = np.ascontiguousarray(pixels)
    altura, largura, _ = pixels.shape
    if not QImage(pixels.data, largura, altura, 3 * largura, QImage.Format.Format_RGB888).save(str(caminho)):
        raise OSError(f"não deu para gravar {caminho}")


def versao_da_foto(caminho: Path) -> str | None:
    """A versão gravada na foto do README por :func:`gravar_webp` (None: uma foto sem ela)."""
    from PIL import Image

    with Image.open(caminho) as imagem:
        programa = str(imagem.getexif().get(SOFTWARE, ""))
    return programa.removeprefix("SH-Analyzer ") if programa.startswith("SH-Analyzer ") else None


def gravar_webp(caminho: Path, pixels: np.ndarray, versao: str) -> None:
    """Uma WebP com a versão na tag Software do EXIF (o Qt não grava metadados na WebP; o Pillow vem com o
    matplotlib)."""
    from PIL import Image

    exif = Image.Exif()
    exif[SOFTWARE] = f"SH-Analyzer {versao}"
    Image.fromarray(np.ascontiguousarray(pixels)).save(caminho, "WEBP", quality=90, method=6, exif=exif)


def marcar(foto: np.ndarray, blocos: np.ndarray) -> np.ndarray:
    """A foto esmaecida, com os blocos que mudaram na cor dela e contornados em vermelho."""
    altura, largura, _ = foto.shape
    mudou = np.repeat(np.repeat(blocos, BLOCO, axis=0), BLOCO, axis=1)[:altura, :largura]
    marcada = np.where(mudou[..., None], foto, foto // 3 + 85).astype(np.uint8)
    borda = np.zeros_like(mudou)
    borda[:-1] |= mudou[:-1] != mudou[1:]
    borda[:, :-1] |= mudou[:, :-1] != mudou[:, 1:]
    marcada[borda] = VERMELHO
    return marcada


def comparar_pastas(antes: Path, depois: Path, diferencas: Path | None = None) -> list[Comparacao]:
    """As fotos das duas pastas, pelo nome, as que mais mudaram primeiro."""
    de_antes, de_depois = ({p.stem: p for p in sorted(pasta.glob("*.png"))} for pasta in (antes, depois))
    if not de_depois:
        raise ValueError(f"nenhuma foto em {depois}")
    resultado = []
    for nome in sorted(de_antes.keys() | de_depois.keys()):
        if nome not in de_antes or nome not in de_depois:
            resultado.append(Comparacao(nome, "nova" if nome in de_depois else "sumiu", 1.0))
            continue
        velha, nova = ler_foto(de_antes[nome]), ler_foto(de_depois[nome])
        comparacao = comparar_imagens(nome, velha, nova)
        resultado.append(comparacao)
        if diferencas is not None and comparacao.blocos is not None and comparacao.estado == "mudou":
            diferencas.mkdir(parents=True, exist_ok=True)
            gravar_foto(
                diferencas / f"{nome}.png", np.concatenate([velha, nova, marcar(nova, comparacao.blocos)], axis=1)
            )
    return sorted(resultado, key=lambda c: -c.fracao)


def em_markdown(comparacoes: list[Comparacao]) -> str:
    mudaram = [c for c in comparacoes if c.estado != "igual"]
    if not mudaram:
        return f"As {len(comparacoes)} fotos são iguais às de antes."
    linhas = [
        f"{len(mudaram)} de {len(comparacoes)} fotos mudaram.",
        "",
        "| Foto | O que houve | Blocos |",
        "|---|---|---|",
    ]
    return "\n".join(linhas + [f"| {c.nome} | {c.estado} | {100 * c.fracao:.2f} % |" for c in mudaram])


# ----------------------------------------------------------------------------------------------------------- as fotos
class Fotografo:
    """A janela do aplicativo com o exemplo aberto, uma vista de cada tipo e uma página das Figuras."""

    ESPERA_S = 60.0
    TAMANHO = (1280, ALTURAS[1280])  # o da janela ao abrir: a largura dos painéis sai dele

    def __init__(self) -> None:
        from sh_analyzer_gui.app import criar_aplicacao
        from sh_analyzer_gui.janela import JanelaPrincipal
        from sh_placa.descoberta import Descoberta, FonteSimulador

        self.app = criar_aplicacao([], tema="claro")
        self.janela = JanelaPrincipal()
        self.janela.conexao_da_placa.descoberta = Descoberta([FonteSimulador()])  # nem o USB, nem a rede daqui
        self.janela.resize(*self.TAMANHO)
        self.janela.show()
        self.vistas = self._abrir_o_exemplo()

    def assentar(self, passos: int = 12) -> None:
        """Os eventos da fila e os temporizadores curtos, e as tarefas em segundo plano até a última."""
        prazo = time.monotonic() + self.ESPERA_S
        quietos = 0
        while quietos < passos:
            self.app.processEvents()
            time.sleep(0.005)
            quietos = 0 if self.janela.tarefas.ativas else quietos + 1
            if time.monotonic() > prazo:
                raise TimeoutError(f"as tarefas não terminaram: {[t.nome for t in self.janela.tarefas.ativas]}")

    def _abrir_o_exemplo(self) -> dict[str, Vista]:
        from sh_analyzer_gui.dados.projeto import TIPOS_DE_VISTA  # existe desde antes do registro (EST-03)
        from sh_analyzer_gui.janela import AREA_FIGURAS

        janela = self.janela
        janela.abrir_o_exemplo()
        prazo = time.monotonic() + self.ESPERA_S
        while not janela.projeto.fontes:
            self.assentar()
            if time.monotonic() > prazo:
                raise TimeoutError("a captura de exemplo não abriu")
        fonte = janela.projeto.fontes[0]
        janela.area.plotar_canal(fonte, self._canal_do_exemplo(fonte))
        tempo = janela.vista_ativa()
        if tempo is None:
            raise RuntimeError("a vista de tempo do exemplo não abriu")
        self.assentar()  # a vista de tempo se enquadra antes: o espectro segue a janela dela
        vistas = {"tempo": tempo}
        for tipo in TIPOS_DE_VISTA:
            if tipo != "tempo":
                janela.area.ativar_vista(tempo)
                vista = janela.area.abrir_perfis() if tipo == "sonda" else janela.area.abrir_analise(tipo)
                if vista is None:
                    raise RuntimeError(f"a vista {tipo} do exemplo não abriu")
                vistas[tipo] = vista
                self.assentar()
        janela.area.ativar_vista(vistas["espectro"])
        janela.mostrar_area(AREA_FIGURAS)
        janela.figuras.nova_figura()
        self.assentar()
        return vistas

    def _canal_do_exemplo(self, fonte) -> int:
        """O canal que vai para a vista de tempo: o primeiro (a corrente do exemplo)."""
        return fonte.canais[0].numero

    def _na_figura(self, aba: str, escolher: bool = False) -> None:
        """A área Figuras com a página desenhada (e não a folha em branco) na ``aba`` das propriedades; ``escolher``: com o
        nome do eixo do x escolhido na página, e a barra das edições dele ao lado."""
        from sh_analyzer_gui.janela import AREA_FIGURAS

        self.janela.mostrar_area(AREA_FIGURAS)
        area = self.janela.figuras
        self._pagina_desenhada()
        folha = area.pagina.folha
        folha.escolher_elemento(next((e for e in folha.elementos if e.tipo == "nome_x"), None) if escolher else None)
        area.propriedades.abrir_aba(aba)

    def _pagina_desenhada(self) -> None:
        area, prazo = self.janela.figuras, time.monotonic() + self.ESPERA_S
        while area.pagina.folha.imagem is None or area.espera.isActive() or area._desenhando is not None:
            self.assentar(1)
            if time.monotonic() > prazo:
                raise TimeoutError("a página da figura não foi desenhada")

    def cenas(self) -> Iterator[tuple[str, Callable[[], object]]]:
        from sh_analyzer_gui.areas.aquisicao.lateral import SECOES
        from sh_analyzer_gui.janela import AREA_ANALISE, AREA_AQUISICAO

        def da_analise(vista) -> None:
            self.janela.mostrar_area(AREA_ANALISE)
            self.janela.area.ativar_vista(vista)

        def da_aquisicao(secao: str) -> None:
            self.janela.mostrar_area(AREA_AQUISICAO)
            self.janela.aquisicao.mostrar_secao(secao)

        for tipo, vista in self.vistas.items():
            yield f"analise-{tipo}", lambda v=vista: da_analise(v)
        yield "figuras", lambda: self._na_figura("figura")
        for aba in ("painel", "elemento", "exportar"):
            yield f"figuras-{aba}", lambda a=aba: self._na_figura(a)
        yield "figuras-escolhido", lambda: self._na_figura("painel", escolher=True)
        for secao, _titulo, _icone in SECOES:
            yield f"aquisicao-{secao.replace('_', '-')}", lambda s=secao: da_aquisicao(s)

    def fotografar(self, pasta: Path, larguras: list[int], temas: list[str], idioma: str, so: tuple[str, ...]) -> int:
        from sh_analyzer_gui.tema.aplicar import aparencia

        n = 0
        for largura in larguras:
            self.janela.resize(largura, ALTURAS[largura])
            for tema in temas:
                modo, contraste = TEMAS[tema]
                aparencia(self.app).definir_cores(contraste=contraste)
                aparencia(self.app).aplicar(modo)
                for cena, mostrar in self.cenas():
                    if not f"{cena}-".startswith(so):
                        continue
                    mostrar()
                    self.assentar()
                    caminho = pasta / f"{cena}-{largura}-{tema}-{idioma}.png"
                    if not self.janela.grab().save(str(caminho)):
                        raise OSError(f"não deu para gravar {caminho}")
                    n += 1
        return n

    def fechar(self) -> None:
        """Fecha e apaga a janela: deixada para o fim do Python, às vezes o Qt reclama dos itens já apagados."""
        from PySide6.QtCore import QCoreApplication, QEvent

        self.janela.projeto.pilha.setClean()
        self.janela.close()
        self.janela.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()


class FotografoDoReadme(Fotografo):
    """A cena do README (DOC-05): só a vista de tempo, com a tensão do exemplo, e o espectro de Welch dela, uma em cima
    da outra, sem o painel de baixo (que, vazio, só ocuparia espaço)."""

    TAMANHO = TAMANHO_DO_README

    def _abrir_o_exemplo(self) -> dict[str, Vista]:
        from dataclasses import replace

        from sh_analyzer_gui.modelo.comandos import MudarOpcoesDaVista
        from supraharmonicos.api import GRANDEZA_TENSAO

        janela = self.janela
        janela.abrir_o_exemplo()
        prazo = time.monotonic() + self.ESPERA_S
        while not janela.projeto.fontes:
            self.assentar()
            if time.monotonic() > prazo:
                raise TimeoutError("a captura de exemplo não abriu")
        fonte = janela.projeto.fontes[0]
        tensao = next(c for c in fonte.canais if c.grandeza == GRANDEZA_TENSAO)
        janela.area.plotar_canal(fonte, tensao.numero)
        tempo = janela.vista_ativa()
        self.assentar()
        espectro = janela.area.abrir_analise("espectro")
        if tempo is None or espectro is None:
            raise RuntimeError("as vistas do README não abriram")
        janela.projeto.pilha.push(
            MudarOpcoesDaVista(espectro, replace(espectro.opcoes, metodo="welch", trecho="captura"))
        )
        self.assentar()
        return {"tempo": tempo, "espectro": espectro}

    def _widget(self, nome: str):
        """O widget da vista ``nome`` (tempo ou espectro) na área da Análise."""
        widget = self.janela.area.widget_da_vista(self.vistas[nome])
        if widget is None:
            raise RuntimeError(f"a vista {nome} não está na tela")
        return widget

    def fotografar_o_readme(self, pasta: Path) -> list[Path]:
        from sh_analyzer_gui.app import versao
        from sh_analyzer_gui.areas.analise.vista_tempo import VistaDeTempo
        from sh_analyzer_gui.janela import AREA_ANALISE
        from sh_analyzer_gui.tema.aplicar import aparencia

        area = self.janela.area
        self.janela.mostrar_area(AREA_ANALISE)
        area.abas.definir_disposicao("empilhadas", [self._widget("tempo"), self._widget("espectro")])
        area.ativar_vista(self.vistas["espectro"])  # o inspetor mostra as opções do espectro
        tempo = cast(VistaDeTempo, self._widget("tempo"))
        feitas = []
        for tema in ("claro", "escuro"):
            aparencia(self.app).definir_cores(contraste="normal")
            aparencia(self.app).aplicar(tema)
            self.assentar()
            tempo.mostrar_tempo(*TRECHO_DO_README_S)
            self.janela.dock_inferior.hide()
            self.assentar(20)
            imagem = self.janela.grab().toImage()
            with tempfile.TemporaryDirectory(prefix="readme-") as temporaria:
                png = Path(temporaria) / "foto.png"
                if not imagem.save(str(png)):
                    raise OSError(f"não deu para gravar {png}")
                pixels = ler_foto(png)
            caminho = pasta / f"aplicativo-{tema}.webp"
            gravar_webp(caminho, pixels, versao())
            feitas.append(caminho)
        return feitas


class FotografoDoManual(Fotografo):
    """As fotos do manual: cada vista e área com o exemplo, a tensão na vista de tempo, sem o painel de baixo."""

    TAMANHO = TAMANHO_DO_MANUAL

    def _canal_do_exemplo(self, fonte) -> int:
        from supraharmonicos.api import GRANDEZA_TENSAO

        return next(c.numero for c in fonte.canais if c.grandeza == GRANDEZA_TENSAO)

    def cenas(self) -> Iterator[tuple[str, Callable[[], object]]]:
        yield from super().cenas()
        yield "manual-aparencia", self._a_aparencia
        yield "manual-ima", self._o_ima
        yield "manual-estudio", self._o_estudio

    def _painel_de_baixo(self, aberto: bool) -> None:
        """Abre ou recolhe o painel de baixo na hora (deslizando, a foto sairia no meio do caminho), como quem o escolheu:
        senão ele se abriria sozinho nas primeiras medidas."""
        from sh_analyzer_gui.componentes.painel import PainelQueDesliza

        self.janela._painel_de_baixo_escolhido()
        with PainelQueDesliza.parados():
            self.janela.dock_inferior.setVisible(aberto)
        self.assentar()

    def _no_tempo(self, inicio: float, fim: float) -> tuple[VistaDeTempo, Callable[[], None]]:
        """A vista de tempo à frente, com o trecho pedido, e como voltar ao de antes."""
        from sh_analyzer_gui.areas.analise.vista_tempo import VistaDeTempo

        dict(super().cenas())["analise-tempo"]()
        widget = self.janela.area.widget_da_vista(self.vistas["tempo"])
        antes = widget.janela_de_tempo() if isinstance(widget, VistaDeTempo) else None
        if not isinstance(widget, VistaDeTempo) or antes is None:
            raise RuntimeError("a vista de tempo do exemplo não está na tela")
        widget.mostrar_tempo(inicio, fim)
        self.assentar()
        return widget, lambda: widget.mostrar_tempo(*antes)

    def _a_aparencia(self) -> Callable[[], None]:
        """O traço com a área até o zero e outra cor acima de um limite, a barra na curva e o inspetor aberto nele.
        Devolve como desfazer."""
        from PySide6.QtCore import QPointF, Qt
        from sh_analyzer_gui.areas.analise.aparencia_do_traco import mudar_a_aparencia

        j, selecao = self.janela, self.janela.selecao
        widget, ao_trecho_de_antes = self._no_tempo(*TRECHO_DO_README_S)
        ((traco, item),) = widget.itens.items()
        caixa = item.getViewBox()
        assert selecao is not None and caixa is not None
        passo = j.projeto.pilha.index()
        mudar_a_aparencia(j.projeto, [traco], espessura=2.0, desenho="area", limite=150.0, dos_dois_lados=True)
        selecao.definir([traco])
        barra = widget.barra_do_traco
        barra.inspetorPedido.emit()
        self.assentar()  # a barra some quando o gráfico muda de tamanho: ela vem por último
        no_grafico = caixa.mapViewToScene(QPointF(TRECHO_DO_README_S[0] + 0.0165, 0.0))
        barra.no_clique(j.projeto, traco, widget.grafico, no_grafico, Qt.KeyboardModifier.NoModifier)

        def desfazer() -> None:
            barra.hide()
            selecao.limpar()
            j.projeto.pilha.setIndex(passo)
            ao_trecho_de_antes()

        return desfazer

    def _o_estudio(self) -> Callable[[], None]:
        """Uma folha A4 montada com objetos, e a curva escolhida, com a barra dela ao lado. Devolve como desfazer."""
        from PySide6.QtCore import QEvent, QPointF, Qt
        from PySide6.QtGui import QMouseEvent
        from sh_analyzer_gui.dados.objetos_da_pagina import Objeto, Trecho, novo
        from sh_analyzer_gui.janela import AREA_FIGURAS

        def texto(id_: str, x: float, y: float, escrito: str, tamanho: float, largura: float, **campos) -> Objeto:
            return novo("texto", id_, x, y, trechos=(Trecho(escrito),), tamanho_pt=tamanho, largura=largura, **campos)

        j, area = self.janela, self.janela.figuras
        passo, de_antes = j.projeto.pilha.index(), area.figura_id
        j.area.ativar_vista(self.vistas["tempo"])
        j.mostrar_area(AREA_FIGURAS)
        area.inserir.abrir("formas")
        figura = area.nova_figura("a4")
        a, b = figura.paineis
        balao = {"trechos": (Trecho("Pico da tensão"),), "alvo": (97.8, 54.0), "tamanho_pt": 11.0}
        objetos = (
            novo("retangulo", "faixa", 0.0, 0.0, largura=210.0, altura=38.0, fundo="#12304a", espessura_pt=0.0),
            texto("titulo", 16.0, 8.0, "Supra-harmônicos na rede de 60 Hz", 24.0, 178.0, cor_do_texto="#ffffff", negrito=True),
            texto("sub", 16.0, 23.0, "A tensão da captura de exemplo e o espectro dela", 13.0, 178.0, cor_do_texto="#cfe3f2"),
            novo("balao", "nota", 110.0, 67.0, largura=33.0, altura=9.0, fundo="#fff4d6", **balao),
            novo("retangulo", "caixa", 16.0, 247.0, largura=140.0, altura=24.0, fundo="#eef4f9", espessura_pt=0.0, raio_mm=3.0),
            texto("resumo", 22.0, 252.0, "Três ciclos mostram a forma de onda. O espectro separa a rede da emissão do conversor.", 13.0, 128.0),
            novo("qr", "qr", 164.0, 244.0, largura=30.0, trechos=(Trecho("https://canela-san.github.io/SH-Analyzer/"),)),
        )  # fmt: skip
        caixas = {a.id: (0.13, 0.17, 0.81, 0.24), b.id: (0.13, 0.5, 0.81, 0.25)}
        paineis = tuple(replace(p, caixa=caixas[p.id]) for p in figura.paineis)
        area._mudar(figura.com(paineis=paineis, objetos=objetos), "", False)
        self._pagina_desenhada()
        folha = area.pagina.folha
        pontos = next(e.pontos for e in folha.elementos if e.tipo == "curva" and e.painel == a.id)
        assert pontos is not None
        x, y = pontos[int(len(pontos) * 0.92)]
        onde, botao = QPointF(float(x), float(y)) * folha._fator(), Qt.MouseButton.LeftButton
        for tipo in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
            aperto = QMouseEvent(tipo, onde, folha.mapToGlobal(onde), botao, botao, Qt.KeyboardModifier.NoModifier)
            folha.event(aperto)
        self.assentar()

        def desfazer() -> None:
            folha.mao.escolher([])
            folha.escolher_elemento(None)
            j.projeto.pilha.setIndex(passo)
            if de_antes is not None:
                area.escolher_figura(de_antes)

        return desfazer

    def _o_ima(self) -> Callable[[], None]:
        """C1 e C2 em cinco ciclos, com a marca do ímã no C2. Devolve como desfazer."""
        widget, ao_trecho_de_antes = self._no_tempo(1.0, 1.108)
        widget.medidor_de_ciclos.medir(5)
        self.assentar()
        if widget.cursores is None:
            raise RuntimeError("os cursores não foram para os zeros da fundamental")
        (item,) = widget.itens.values()
        caixa = item.getViewBox()
        assert caixa is not None
        widget.ima.no_x(caixa, max(widget.cursores))

        def desfazer() -> None:
            widget.ima.soltar()
            widget.ligar_cursores(False)
            ao_trecho_de_antes()

        return desfazer

    def fotografar_o_manual(self, pasta: Path) -> list[Path]:
        from sh_analyzer_gui.app import versao
        from sh_analyzer_gui.tema.aplicar import aparencia

        pasta.mkdir(parents=True, exist_ok=True)
        cenas = dict(self.cenas())
        feitas = []
        for tema in ("claro", "escuro"):
            aparencia(self.app).definir_cores(contraste="normal")
            aparencia(self.app).aplicar(tema)
            for secao, cena in FOTOS_DO_MANUAL.items():
                self._painel_de_baixo(False)
                desfazer = cenas[cena]()
                self.assentar(20)
                with tempfile.TemporaryDirectory(prefix="manual-") as temporaria:
                    png = Path(temporaria) / "foto.png"
                    if not self.janela.grab().toImage().save(str(png)):
                        raise OSError(f"não deu para gravar {png}")
                    pixels = ler_foto(png)
                caminho = pasta / f"{secao}-{tema}.webp"
                gravar_webp(caminho, pixels, versao())
                feitas.append(caminho)
                if callable(desfazer):
                    desfazer()
            feitas.append(self._fotografar_o_passeio(pasta, tema))
        (pasta / "janela.json").write_text(json.dumps(self._marcas_do_passeio(), indent=1), encoding="utf-8")
        return feitas

    def _fotografar_o_passeio(self, pasta: Path, tema: str) -> Path:
        """A janela inteira com o painel de baixo, para o passeio numerado da seção da janela."""
        from sh_analyzer_gui.app import versao

        dict(self.cenas())["analise-tempo"]()
        self._painel_de_baixo(True)
        self.assentar(20)
        with tempfile.TemporaryDirectory(prefix="manual-") as temporaria:
            png = Path(temporaria) / "foto.png"
            if not self.janela.grab().toImage().save(str(png)):
                raise OSError(f"não deu para gravar {png}")
            pixels = ler_foto(png)
        caminho = pasta / f"janela-{tema}.webp"
        gravar_webp(caminho, pixels, versao())
        return caminho

    def _pecas_do_passeio(self) -> dict[str, tuple[QWidget, str]]:
        """Cada parte da janela e onde vai a marca: no ``centro`` dela, ou na ``borda`` da esquerda (as barras, para
        não cobrir os botões)."""
        from PySide6.QtCore import QPoint

        j = self.janela
        botoes = (j.barra.botao_caderno, j.barra.botao_desfazer, j.barra.botao_refazer, j.barra.botao_tema)
        vista = j.area.abas.currentWidget()  # o widget da vista à frente (a vista_ativa é o objeto do modelo)
        assert vista is not None
        # a barra da vista: o contrato das vistas (vista_base.py), que o QWidget da aba não declara
        barra_da_vista: QWidget = vista.barra  # pyright: ignore[reportAttributeAccessIssue]
        return {
            "areas": (j.barra.areas, "borda"),
            "busca": (j.barra.campo_paleta, "borda"),
            "botoes": (min(botoes, key=lambda b: b.mapTo(j, QPoint(0, 0)).x()), "borda"),
            "projeto": (j.dock_projeto, "centro"),
            "barra_da_vista": (barra_da_vista, "borda"),
            "vista": (vista, "centro"),
            "inspetor": (j.dock_inspetor, "centro"),
            "inferior": (j.dock_inferior, "centro"),
            "status": (j.statusBar(), "centro"),
        }

    def _marcas_do_passeio(self) -> dict[str, list[float]]:
        """Onde fica a marca de cada parte, em fração da largura e da altura da janela (a foto pode ter outra escala)."""
        from PySide6.QtCore import QPoint

        j = self.janela
        marcas = {}
        for nome, (peca, onde) in self._pecas_do_passeio().items():
            canto = peca.mapTo(j, QPoint(0, 0))
            x = canto.x() + (peca.width() / 2 if onde == "centro" else 0)
            y = canto.y() + peca.height() / 2
            marcas[nome] = [round(x / j.width(), 4), round(y / j.height(), 4)]
        assert tuple(marcas) == PECAS_DO_PASSEIO
        return marcas


def _ambiente(pasta: Path, idioma: str) -> dict[str, str]:
    """Nada do usuário é lido nem escrito: a configuração, o cache, o log e as pastas do XDG ficam em ``pasta``."""
    for nova in ("config", "dados"):
        (pasta / nova).mkdir(parents=True, exist_ok=True)
    (pasta / "config" / "SH-Analyzer.ini").write_text("[ajuda]\nprimeiros_passos=vistos\n", encoding="utf-8")
    env = {
        **os.environ,
        "QT_QPA_PLATFORM": "offscreen",
        "SH_ANALYZER_SEM_MOVIMENTO": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONWARNINGS": "ignore::UserWarning",  # os avisos das bibliotecas (o DSA do asyncssh) não são daqui
        "SH_ANALYZER_CONFIG": str(pasta / "config"),
        "SH_ANALYZER_CACHE": str(pasta / "cache"),
        "SH_ANALYZER_LOG": str(pasta / "log"),
        "SH_ANALYZER_IDIOMA": IDIOMAS[idioma],
        "DADOS": "dados",
    }  # relativo: o caminho do diário aparece na Capturar, e tem de ser sempre o mesmo
    for var in ("XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME"):
        env[var] = str(pasta / var.lower())
    return env


def tirar(args: argparse.Namespace) -> int:
    """Um processo por idioma (o idioma é escolhido antes de qualquer janela), um de cada vez."""
    args.pasta.mkdir(parents=True, exist_ok=True)
    for idioma in args.idiomas.split(","):
        with tempfile.TemporaryDirectory(prefix="fotos-") as temporaria:
            comando = [
                sys.executable,
                __file__,
                "_tirar",
                str(args.pasta.resolve()),
                "--larguras",
                args.larguras,
                "--temas",
                args.temas,
                "--idiomas",
                idioma,
                "--so",
                args.so,
                "--codigo",
                str(args.codigo.resolve()),
            ]
            # O código de saída do filho volta para quem chamou.
            r = subprocess.run(comando, env=_ambiente(Path(temporaria), idioma), cwd=temporaria, check=False)
            if r.returncode != 0:
                return r.returncode
    return 0


def _usar_o_codigo(codigo: Path) -> None:
    """O aplicativo de ``codigo`` à frente de tudo: o Python põe a pasta deste arquivo (o de hoje) no começo do caminho,
    antes do ``PYTHONPATH``."""
    sys.path[:] = [str(codigo), *(p for p in sys.path if Path(p or ".").resolve() not in (FONTES, codigo))]
    import sh_analyzer_gui

    de_onde = Path(sh_analyzer_gui.__file__).resolve().parents[1]
    if de_onde != codigo:
        raise RuntimeError(f"o aplicativo veio de {de_onde}, e não de {codigo}")


def _fixar_o_disco() -> None:
    """O espaço livre, escrito na seção Capturar, sempre o mesmo: o do computador muda de uma rodada para a outra."""
    shutil.disk_usage = lambda _pasta: SimpleNamespace(total=200 << 30, used=100 << 30, free=100 << 30)


def _tirar(args: argparse.Namespace) -> int:
    _usar_o_codigo(args.codigo.resolve())
    _fixar_o_disco()
    inicio = time.monotonic()
    fotografo = Fotografo()
    n = fotografo.fotografar(
        args.pasta,
        [int(x) for x in args.larguras.split(",")],
        args.temas.split(","),
        args.idiomas,
        tuple(args.so.split(",")),
    )
    fotografo.fechar()
    sys.stdout.write(f"{n} fotos em {args.idiomas}, {time.monotonic() - inicio:.0f} s\n")
    return 0


def readme(args: argparse.Namespace) -> int:
    """Num processo à parte, como o ``tirar``: nada do usuário é lido nem escrito."""
    args.pasta.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fotos-") as temporaria:
        comando = [sys.executable, __file__, "_readme", str(args.pasta.resolve())]  # o código de saída volta
        return subprocess.run(comando, env=_ambiente(Path(temporaria), "pt"), cwd=temporaria, check=False).returncode


def _readme(args: argparse.Namespace) -> int:
    _usar_o_codigo(FONTES)
    _fixar_o_disco()
    from sh_analyzer_gui.app import versao

    fotografo = FotografoDoReadme()
    feitas = fotografo.fotografar_o_readme(args.pasta)
    fotografo.fechar()
    sys.stdout.write(f"a foto do README na versão {versao()}: {', '.join(p.name for p in feitas)}\n")
    return 0


def manual(args: argparse.Namespace) -> int:
    """Num processo à parte, como o ``tirar``: nada do usuário é lido nem escrito."""
    args.pasta.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="fotos-") as temporaria:
        comando = [sys.executable, __file__, "_manual", str(args.pasta.resolve())]  # o código de saída volta
        return subprocess.run(comando, env=_ambiente(Path(temporaria), "pt"), cwd=temporaria, check=False).returncode


def _manual(args: argparse.Namespace) -> int:
    _usar_o_codigo(FONTES)
    _fixar_o_disco()
    inicio = time.monotonic()
    fotografo = FotografoDoManual()
    feitas = fotografo.fotografar_o_manual(args.pasta)
    fotografo.fechar()
    sys.stdout.write(f"{len(feitas)} fotos do manual, {time.monotonic() - inicio:.0f} s\n")
    return 0


def comparar(args: argparse.Namespace) -> int:
    comparacoes = comparar_pastas(args.antes, args.depois, args.diferencas)
    sys.stdout.write(em_markdown(comparacoes) + "\n")
    return SAIDA_MUDOU if any(c.estado != "igual" for c in comparacoes) else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    sub = p.add_subparsers(dest="comando", required=True)
    for nome, funcao in (("tirar", tirar), ("_tirar", _tirar)):
        s = sub.add_parser(nome, help="fotografa a interface" if nome == "tirar" else argparse.SUPPRESS)
        s.add_argument("pasta", type=Path)
        s.add_argument(
            "--codigo",
            type=Path,
            default=FONTES,
            help="a pasta src/ (ou a scripts/, até a v1.4.2) de outra versão do aplicativo",
        )
        s.add_argument("--larguras", default=",".join(map(str, ALTURAS)))
        s.add_argument("--temas", default=",".join(TEMAS))
        s.add_argument("--idiomas", default=",".join(IDIOMAS))
        s.add_argument(
            "--so", default="", metavar="COMEÇOS", help="só as cenas que começam assim (figuras,analise-tempo-...)"
        )
        s.set_defaults(funcao=funcao)
    for nome, funcao in (("readme", readme), ("_readme", _readme)):
        s = sub.add_parser(nome, help="refaz a foto do aplicativo no README" if nome == "readme" else argparse.SUPPRESS)
        s.add_argument("pasta", type=Path, nargs="?", default=PASTA_DO_README)
        s.set_defaults(funcao=funcao)
    for nome, funcao in (("manual", manual), ("_manual", _manual)):
        s = sub.add_parser(
            nome, help="as fotos de cada função, para o manual" if nome == "manual" else argparse.SUPPRESS
        )
        s.add_argument("pasta", type=Path)
        s.set_defaults(funcao=funcao)
    s = sub.add_parser("comparar", help="compara as fotos de duas pastas, pelo nome")
    s.add_argument("antes", type=Path)
    s.add_argument("depois", type=Path)
    s.add_argument("--diferencas", type=Path, help="onde pôr as que mudaram: antes, depois e os blocos marcados")
    s.set_defaults(funcao=comparar)
    args = p.parse_args(argv)
    return args.funcao(args)


if __name__ == "__main__":
    sys.exit(main())
