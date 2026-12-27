"""As ligações da área de Análise na janela: o painel do projeto, o inspetor, os avisos de cada captura, a barra de
status da captura ativa, as abas das vistas, a seleção e o plotar um canal. A janela monta as regiões (os docks, as
abas); esta classe as faz conversar com o projeto aberto, e troca de projeto junto com a janela.

Cada ligação com o projeto é desfeita ao trocar de projeto (:meth:`AreaDeAnalise.acompanhar`): o projeto antigo não
mexe mais na tela.
"""

from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, cast

import supraharmonicos.api as api
from PySide6.QtCore import QCoreApplication, QObject, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QDialog, QLabel, QMenu, QTabBar, QToolButton, QWidget
from shiboken6 import isValid

from ... import idioma, preferencias
from ...componentes.avisos import ListaDeAvisos
from ...componentes.grade_de_vistas import CELULAS, AbasEmGrade
from ...componentes.numeros import formatar_bytes, formatar_si
from ...componentes.primeiros_passos import e_o_exemplo
from ...componentes.toast import Toast, abrir_a_pasta
from ...dados import alinhamento as al
from ...dados import exportar_dados as ed
from ...dados import tipos_de_vista
from ...dados.analises import e_corrente
from ...dados.avisos import do_exemplo, do_importado
from ...dados.espectros import OPCOES_DO_TIPO
from ...dados.miniatura import Miniatura
from ...dados.notas import nome_de_arquivo
from ...dados.proveniencia import dos_dados
from ...dados.receita import ReceitaDoTraco
from ...modelo.comandos import (
    AdicionarTraco,
    AdicionarVista,
    MoverVista,
    MudarTracos,
    RemoverFonte,
    RemoverTracos,
    RemoverVista,
)
from ...modelo.objetos import FonteDoProjeto, Projeto, Traco, Vista
from ...modelo.persistencia import fontes_da_proveniencia
from ...servicos.medidas import PedidoDeMedida, ServicoDeMedidas, valores_no_trecho
from ...tema.aplicar import aparencia
from ...tema.icones import IconeDoTema, icone
from .alinhar import DialogoDeAlinhar
from .arvore import ICONE_DO_TIPO_DE_VISTA, PainelDoProjeto, quantos_canais
from .exportar_dados import NOMES_DAS_REGIOES, ColetaDaVista, DialogoDeExportarDados, PedidoDeDados
from .inspetor import TEXTOS_DA_INTEGRIDADE, Inspetor
from .janela_da_vista import AvisoDaVistaSolta, JanelaDaVista
from .ligacao_dos_eixos import LigacaoDosEixos
from .medidas import TabelaDeMedidas
from .medir_tons import DialogoDosTons
from .vista_base import VistaBase
from .vista_espectro import VistaDeEspectro

# As classes das vistas vêm do registro (dados/tipos_de_vista.py); estes imports só as carregam na partida, como antes
# do registro (carregar no primeiro uso é do DES-05, na onda do desempenho).
from .vista_instrumento import VistaDeInstrumento  # noqa: F401
from .vista_sonda import VistaDePerfis
from .vista_tempo import VistaDeTempo
from .vistas_de_analise import (  # noqa: F401
    VistaDeEventos,
    VistaDeHistograma,
    VistaDeQualidade,
    VistaDeTransferencia,
    VistaDeXY,
)
from .vistas_de_bancada import DialogoDeAliasing, VistaDeMetricas  # noqa: F401
from .vistas_de_mapa import VistaDeBandas, VistaDeEspectrograma, VistaDeHarmonicos  # noqa: F401

if TYPE_CHECKING:
    from .vista_base import VistaNaTela

NOME_DA_PRIMEIRA_VISTA = "Tempo"
TAMANHO_DO_BOTAO_DE_FECHAR = 20
TAMANHO_DO_X = 14


def nome_do_traco(fonte: FonteDoProjeto, numero: int) -> str:
    """O nome de um traço novo: o canal e a captura ("canal 1 · A1_60Hz_20k"); num arquivo importado, o nome que ele deu ao
    canal."""
    nome = next((c.nome for c in fonte.canais if c.numero == numero), "")
    if nome:
        return f"{nome} · {fonte.caminho.stem}"
    return idioma.t("canal {} · {}").format(numero, fonte.caminho.stem)


class AreaDeAnalise(QObject):
    exibicaoMudou = Signal(object)  # a vista: a janela que ela mostra ou o espectro dela (a figura acompanha)
    dadosExportados = Signal(object)  # o caminho do arquivo (a F5.5)
    relatorioGerado = Signal(object)  # o caminho do relatório da captura

    def __init__(
        self,
        janela,
        painel: PainelDoProjeto,
        inspetor: Inspetor,
        avisos: ListaDeAvisos,
        status_fonte: QLabel,
        status_integridade: QLabel,
        abas: AbasEmGrade,
        medidas: TabelaDeMedidas,
    ):
        super().__init__(janela)
        self.tabela_de_medidas = medidas
        self.servico_de_medidas = ServicoDeMedidas(janela.tarefas, self, materializacoes=janela.materializacoes)
        self.servico_de_medidas.prontas.connect(medidas.mostrar)
        medidas.incertezaMudou.connect(self._incerteza_mudou)
        abas.currentChanged.connect(self._aba_mudou)
        self.ligacao = LigacaoDosEixos(abas, self)
        self.janela, self.painel, self.inspetor, self.avisos = janela, painel, inspetor, avisos
        self.status_fonte, self.status_integridade, self.abas = status_fonte, status_integridade, abas
        # None só até a janela trocar o projeto, ainda na montagem: daí em diante há sempre um.
        self.projeto: Projeto = None  # pyright: ignore[reportAttributeAccessIssue]
        self.dialogo_de_dados: DialogoDeExportarDados | None = None
        self.dialogo_de_recortar = None
        self._pedido_de_dados: PedidoDeDados | None = None  # o último: o diálogo abre com ele
        self._pasta_dos_dados: Path | None = None
        self.fonte_ativa: FonteDoProjeto | None = None
        painel.canalAtivado.connect(self.plotar_canal)
        painel.vistaAtivada.connect(self.ativar_vista)
        painel.selecaoMudou.connect(self._selecao_mudou)
        painel.fecharFontePedido.connect(self.fechar_fonte)
        painel.localizarFontePedido.connect(lambda f: self.janela.controle.localizar_fonte(f))
        painel.corrigirFontePedido.connect(self.corrigir_os_dados)
        inspetor.da_fonte.corrigirPedido.connect(self.corrigir_os_dados)
        painel.notaAtivada.connect(self.abrir_no_editor)
        inspetor.do_caderno.abrirPedido.connect(self.abrir_no_editor)
        inspetor.do_traco.alinharPedido.connect(self.alinhar)
        self.dialogo_de_alinhar: DialogoDeAlinhar | None = None
        self.dialogo_dos_tons: DialogoDosTons | None = None
        self.abrir_url = QDesktopServices.openUrl  # os testes trocam por um que não abre nada
        aparencia().mudou.connect(self._estado_da_ativa)  # a taxa e a duração, com o separador de agora
        abas.abaMovida.connect(self._aba_movida)
        abas.abaParaFora.connect(lambda w: self.abrir_em_janela(getattr(w, "vista", None)))
        self._janelas: dict[QWidget, JanelaDaVista] = {}  # as vistas em janelas próprias
        barra = abas.tabBar()
        barra.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        barra.customContextMenuRequested.connect(self._menu_da_aba)

    # ------------------------------------------------------------------ o projeto

    def acompanhar(self, projeto: Projeto) -> None:
        if self.projeto is not None:
            for sinal, alvo in self._ligacoes(self.projeto):
                sinal.disconnect(alvo)
            for fonte in self.projeto.fontes:
                self.avisos.remover_origem(fonte.id)
        self._ativar(None)
        self.projeto = projeto
        # A árvore primeiro: ligada antes, ela já tem a linha da captura nova quando a área a seleciona.
        self.painel.mostrar(projeto)
        for sinal, alvo in self._ligacoes(projeto):
            sinal.connect(alvo)
        self.janela.selecao.mudou.connect(self._tracos_selecionados)
        self.abas.definir_disposicao("uma")  # um projeto começa com uma vista; o salvo traz a grade dele
        self._refazer_abas()
        self.inspetor.mostrar("", None)
        for fonte in projeto.fontes:
            self._avisos_da_fonte(fonte)
        if projeto.fontes:
            self._ativar(projeto.fontes[-1])

    def _ligacoes(self, projeto: Projeto):
        return (
            (projeto.fonteEntrou, self._fonte_entrou),
            (projeto.fonteSaiu, self._fonte_saiu),
            (projeto.vistaEntrou, self._vista_entrou),
            (projeto.vistaSaiu, self._vista_saiu),
            (projeto.vistaMudou, self._vista_mudou),
            (projeto.vistaMoveu, self._vista_moveu),
        )

    # ------------------------------------------------------------------ as abas das vistas

    def _refazer_abas(self) -> None:
        while self.abas.count():
            widget = cast("VistaNaTela", self.abas.widget(0))
            self._fechar_a_janela_da(widget)
            self.abas.removeTab(0)
            widget.soltar()
            widget.deleteLater()
        for i, vista in enumerate(self.projeto.vistas):
            self._vista_entrou(vista, i)

    # ------------------------------------------------------------------ alinhar (TR-07)

    def alinhar(self, traco: Traco | None = None) -> DialogoDeAlinhar | None:
        """O "Alinhar…": o diálogo que mede o atraso de ``traco`` (sem ele, o selecionado na vista aberta) em relação
        a outro traço da vista de tempo dele, e o "Aplicar" muda o deslocamento (um passo de desfazer)."""
        if traco is None:
            selecionados = self.janela.selecao.tracos if self.janela.selecao is not None else ()
            traco = selecionados[-1] if len(selecionados) == 1 else None
        vista = next((v for v in self.projeto.vistas if traco is not None and traco in v.tracos), None)
        widget = self.widget_da_vista(vista) if vista is not None else None
        if not isinstance(widget, VistaDeTempo) or vista is None or traco is None:
            return None
        presentes = [
            t for t in vista.tracos if t is not traco and t.receita.visivel and self._fonte_presente(t.receita.fonte)
        ]
        if self.dialogo_de_alinhar is not None and isValid(self.dialogo_de_alinhar):
            self.dialogo_de_alinhar.close()
        dialogo = DialogoDeAlinhar(
            traco,
            presentes,
            lambda: widget.regiao() if isValid(widget) else None,
            lambda *a: self._medir_o_atraso(widget, traco, *a),
            self.janela,
        )
        widget.regiaoMudou.connect(dialogo.pedir)
        dialogo.finished.connect(lambda _r: isValid(widget) and widget.regiaoMudou.disconnect(dialogo.pedir))
        dialogo.accepted.connect(lambda: self._aplicar_o_alinhamento(dialogo))
        self.dialogo_de_alinhar = dialogo
        dialogo.open()
        return dialogo

    def medir_tons(self) -> DialogoDosTons | None:
        """O diálogo que mede os tons da faixa à vista no espectro (o aberto, ou o primeiro do projeto); sem um espectro, um
        aviso diz o que fazer. Segue o trecho da vista."""
        widgets = [self.abas.currentWidget()] + [self.abas.widget(i) for i in range(self.abas.count())]
        widget = next((w for w in widgets if isinstance(w, VistaDeEspectro)), None)
        if widget is None:
            Toast.mostrar(self.janela, self.tr("Abra primeiro o espectro do traço: os tons são medidos nele."), "info")
            return None
        if self.dialogo_dos_tons is not None and isValid(self.dialogo_dos_tons):
            self.dialogo_dos_tons.close()
        dialogo = DialogoDosTons(widget._trechos, widget.faixa_a_vista(), widget.tarefas, self.janela)
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        widget.calculado.connect(dialogo.pedir)
        self.dialogo_dos_tons = dialogo
        dialogo.show()
        return dialogo

    def _fonte_presente(self, fonte_id: str) -> bool:
        try:
            return not self.projeto.fonte(fonte_id).esta_ausente
        except KeyError:
            return False

    def _medir_o_atraso(
        self, widget: VistaDeTempo, traco: Traco, metodo: str, referencia: Traco, busca: float, ao_terminar
    ):
        """A tarefa que lê os dois trechos (o da referência; o do traço, com a busca dos dois lados) e mede o atraso.
        O resultado é um ``Alinhamento`` ou o motivo (texto) de não haver um."""
        trecho = widget.regiao()
        a, b, _ = trecho or (0.0, 0.0, None)
        problema = None
        if trecho is None:
            problema = self.tr("a vista ainda não tem um trecho desenhado")
        elif widget.tem_tempo_proprio(traco) or widget.tem_tempo_proprio(referencia):
            problema = self.tr(
                "um dos traços tem o tempo próprio (a escala do tempo destravada): trave a escala do tempo para alinhar"
            )
        planos, encolhida = [], ""
        if problema is None:
            # A referência só onde o traço tem dados dos dois lados da busca (e onde ela mesma tem): com a captura
            # inteira à vista, ela encolhe a busca de cada lado.
            def tempo_de(t):
                canal = self.projeto.fonte(t.receita.fonte).canal(t.receita.canal)
                return t.receita.deslocamento_s, t.receita.deslocamento_s + len(canal.amostras) / canal.taxa_hz

            (r0, r1), (t0, t1) = tempo_de(referencia), tempo_de(traco)
            a2, b2 = max(a, r0, t0 + busca), min(b, r1, t1 - busca)
            if b2 - a2 <= 0:
                problema = self.tr(
                    "o trecho não cabe na busca: os dois traços precisam de dados no trecho, e o traço "
                    "também {} para cada lado (diminua a busca)"
                ).format(formatar_si(busca, "s", 3))
            elif (a2, b2) != (a, b):
                encolhida = self.tr(
                    "a referência foi lida de {} a {}, onde o traço tem dados para a busca dos dois lados"
                ).format(formatar_si(a2, "s", 6), formatar_si(b2, "s", 6))
            a, b = a2, b2
        if problema is None:
            for t, inicio, fim in ((referencia, a, b), (traco, a - busca, b + busca)):
                fonte = self.projeto.fonte(t.receita.fonte)
                taxa = fonte.canal(t.receita.canal).taxa_hz
                if (fim - inicio) * taxa > al.MAXIMO_DE_AMOSTRAS:
                    problema = self.tr(
                        "trecho grande demais ({} amostras): aproxime o zoom, use os cursores ou diminua a busca"
                    ).format(int((fim - inicio) * taxa))
                    break
                planos.append((fonte, t.receita, inicio, fim, self.servico_de_medidas._contexto(fonte, t.receita)))

        def trabalho(progresso, cancelado):
            if problema is not None:
                return problema
            try:
                trechos = [al.Trecho(*valores_no_trecho(*plano)) for plano in planos]
                feito = al.alinhar(metodo, *trechos)
            except (al.AlinhamentoImpossivel, api.ErroSHAN) as e:
                return str(e)
            if encolhida:
                feito = replace(feito, aviso="; ".join(x for x in (feito.aviso, encolhida) if x))
            return feito

        return self.janela.tarefas.iniciar(
            self.tr("Alinhar"), trabalho, "alinhar", mostrar=False, ao_terminar=ao_terminar
        )

    def _aplicar_o_alinhamento(self, dialogo: DialogoDeAlinhar) -> None:
        novo, referencia = dialogo.novo_deslocamento(), dialogo.referencia_escolhida()
        traco = dialogo.traco
        if novo is None or referencia is None or not any(traco in v.tracos for v in self.projeto.vistas):
            return
        comando = MudarTracos(
            [traco], texto=self.tr("Alinhar {} a {}").format(traco.nome, referencia.nome), deslocamento_s=novo
        )
        if comando.muda_algo:
            self.projeto.pilha.push(comando)

    # ------------------------------------------------------------------ a grade (AN-09)

    def definir_disposicao(self, disposicao: str) -> None:
        self.abas.definir_disposicao(disposicao)

    def ligar_os_eixos(self, ligar: bool) -> None:
        self.ligacao.ligar(ligar)
        acao = self.janela.acoes.get("ligar_eixos")
        if acao is not None and acao.isChecked() != ligar:
            acao.setChecked(ligar)

    def estado_da_grade(self) -> dict:
        """A disposição, a vista de cada célula (pelo id; ``None``: vazia) e os eixos ligados, para o projeto."""
        return {
            "disposicao": self.abas.disposicao,
            "ligar": self.ligacao.ligada,
            "celulas": [getattr(getattr(c.widget, "vista", None), "id", None) for c in self.abas.celulas],
        }

    def restaurar_grade(self, estado: dict) -> bool:
        """A grade guardada no projeto (:meth:`estado_da_grade`). A grade é só conforto: um estado estragado, ou de
        vistas que não existem mais, deixa o que estiver (``False``)."""
        if not isinstance(estado, dict) or estado.get("disposicao") not in CELULAS:
            return False
        ids = estado.get("celulas", [])
        if not isinstance(ids, list):
            return False
        por_id = {v.id: self.widget_da_vista(v) for v in self.projeto.vistas}
        widgets: list[QWidget | None] = [por_id.get(i) if isinstance(i, str) else None for i in ids]
        self.abas.definir_disposicao(estado["disposicao"], widgets)
        if isinstance(estado.get("ligar"), bool):
            self.ligar_os_eixos(estado["ligar"])
        return True

    def widget_da_vista(self, vista: Vista) -> VistaNaTela | None:
        for i in range(self.abas.count()):
            widget = cast("VistaNaTela | None", self.abas.widget(i))
            if widget is not None and getattr(widget, "vista", None) is vista:
                return widget
        return None

    def vista_ativa(self) -> Vista | None:
        widget = self.abas.currentWidget()
        return getattr(widget, "vista", None)

    def ativar_vista(self, vista: Vista) -> bool:
        """Abre a aba de ``vista`` (o clique numa vista do painel do projeto)."""
        widget = self.widget_da_vista(vista)
        if widget is None:
            return False
        if widget is self.abas.currentWidget():
            self._inspetor_da_vista(trocou_de_aba=True)  # já aberta: o inspetor mostra a vista, como na troca
        else:
            self.abas.setCurrentWidget(widget)
        return True

    def _vista_de_tempo_por_id(self, vista_id: str | None) -> VistaDeTempo | None:
        """O widget da vista de tempo de ``vista_id`` (sem ela, o da primeira vista de tempo do projeto)."""
        tempos = [v for v in self.projeto.vistas if v.tipo == "tempo"]
        vista = next((v for v in tempos if v.id == vista_id), tempos[0] if tempos else None)
        widget = self.widget_da_vista(vista) if vista is not None else None
        return widget if isinstance(widget, VistaDeTempo) else None

    def abrir_espectro(self) -> Vista | None:
        return self.abrir_analise("espectro")

    def abrir_analise(self, tipo: str, **opcoes) -> Vista | None:
        """Uma vista de ``tipo`` (espectro, bandas, espectrograma) ligada à vista de tempo aberta (ou à que a vista
        de frequência aberta segue). ``opcoes``: as que ela não abre com o valor de fábrica."""
        ativa = self.janela.vista_ativa()
        if ativa is not None and ativa.tipo != "tempo":
            ativa = next(
                (v for v in self.projeto.vistas if v.id == getattr(ativa.opcoes, "vista_de_tempo", None)), None
            )
        if ativa is None:
            ativa = next((v for v in self.projeto.vistas if v.tipo == "tempo"), None)
        if ativa is None:
            return None
        nomes = {v.nome for v in self.projeto.vistas}
        # Nomes curtos, pelo tipo (as abas cabem, e a árvore não corta); a vista de tempo entra no nome só quando há
        # mais de uma, para dizer de qual o espectro é.
        nome = self.tr(tipos_de_vista.tipo(tipo).nome)
        if sum(v.tipo == "tempo" for v in self.projeto.vistas) > 1:
            nome = f"{nome} · {ativa.nome}"
        base, n = nome, 2
        while nome in nomes:
            nome, n = f"{base} {n}", n + 1
        classe_das_opcoes = OPCOES_DO_TIPO.get(tipo)
        iniciais = (self._tensao_e_corrente(ativa) if tipo == "xy" else {}) | opcoes
        vista = Vista(
            nome, tipo, opcoes=classe_das_opcoes(vista_de_tempo=ativa.id, **iniciais) if classe_das_opcoes else None
        )
        self.projeto.pilha.push(AdicionarVista(self.projeto, vista))
        return vista

    def _tensao_e_corrente(self, vista: Vista) -> dict[str, int]:
        """Os traços com que o XY abre: a primeira tensão na horizontal e a primeira corrente na vertical (o laço V × I).
        Sem uma de cada, os dois primeiros."""
        correntes: list[bool | None] = []
        for t in vista.tracos:
            try:
                canal = self.projeto.fonte(t.receita.fonte).canal(t.receita.canal)
            except KeyError:
                correntes.append(None)
            else:
                correntes.append(e_corrente(t.receita.unidade_de(canal.unidade), canal.grandeza))
        if True not in correntes or False not in correntes:
            return {}
        return {"traco": correntes.index(False), "traco_y": correntes.index(True)}

    def _vista_entrou(self, vista: Vista, i: int) -> None:
        if vista.tipo != "tempo":
            self._vista_de_frequencia_entrou(vista, i)
            return
        widget = VistaDeTempo(vista, self.projeto, self.janela.selecao, materializacoes=self.janela.materializacoes)
        widget.pontos_do_ima.eventos = self._eventos_do_traco
        widget.tracoClicado.connect(self._traco_clicado)
        widget.barra_do_traco.inspetorPedido.connect(self._abrir_a_aparencia)
        widget.regiaoMudou.connect(self._regiao_mudou)
        widget.regiaoMudou.connect(lambda *_a, v=vista: self.exibicaoMudou.emit(v))
        widget.semRegiao.connect(self._sem_regiao)
        widget.divisoesMudaram.connect(self._divisoes_mudaram)
        widget.abrirCapturaPedida.connect(lambda: self.janela.acoes["abrir"].trigger())
        widget.edicao.recortePedido.connect(lambda a, b, v=vista: self._recortar_o_trecho(v, a, b))
        widget.edicao.opcoesPedidas.connect(lambda a, b, v=vista: self.recortar(v, (a, b)))
        widget.edicao.retiradaPedida.connect(lambda a, b, w=widget: self._outra_edicao("tirar_o_trecho", w, a, b))
        widget.edicao.divisaoPedida.connect(lambda a, b, w=widget: self._outra_edicao("dividir", w, a, b))
        widget.edicao.marcaPedida.connect(lambda a, b, r, w=widget: self._outra_edicao("marcar_como_ruim", w, a, b, r))
        widget.edicao.regioesPedidas.connect(lambda w=widget: self._outra_edicao("recortar_as_regioes", w))
        widget.nomear(vista.nome)
        self.abas.insertTab(i, widget, icone("onda", aparencia().tema.texto2), vista.nome)
        self._por_botao_de_fechar(i, widget)
        self.abas.setCurrentIndex(i)

    def abrir_aliasing(self) -> DialogoDeAliasing:
        """O assistente de aliasing (ES-06), com as fontes abertas; não bloqueia a janela."""
        dialogo = DialogoDeAliasing(self.projeto.fontes, self.janela.tarefas, self.janela)
        dialogo.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        dialogo.show()
        return dialogo

    def abrir_perfis(self) -> Vista:
        """A vista dos perfis de sonda (ES-07): a que o projeto já tem fica aberta; sem uma, uma nova."""
        existente = next((v for v in self.projeto.vistas if v.tipo == "sonda"), None)
        if existente is not None:
            self.ativar_vista(existente)
            return existente
        vista = Vista(self.tr("Perfis de sonda"), "sonda")
        self.projeto.pilha.push(AdicionarVista(self.projeto, vista))
        return vista

    def _perfis_entrou(self, vista: Vista, i: int) -> None:
        dialogos = self.janela.controle.dialogos

        def escolher():
            return dialogos.abrir_arquivo(
                self.tr("Abrir um perfil de sonda"),
                self.tr("Perfis de sonda (*.json)"),
                str(preferencias.pasta("sondas")),
            )

        widget = VistaDePerfis(
            vista,
            self.projeto,
            self.janela.selecao,
            pasta_das_sondas=lambda: preferencias.pasta("sondas"),
            escolher_arquivo=escolher,
        )
        widget.semRegiao.connect(self._sem_regiao)
        widget.nomear(vista.nome)
        self.abas.insertTab(i, widget, icone("sonda", aparencia().tema.texto2), vista.nome)
        self._por_botao_de_fechar(i, widget)
        self.abas.setCurrentIndex(i)

    def _vista_de_frequencia_entrou(self, vista: Vista, i: int) -> None:
        if vista.tipo == "sonda":
            self._perfis_entrou(vista, i)
            return
        classe = tipos_de_vista.resolver(tipos_de_vista.tipo(vista.tipo).classe)
        nome_do_icone = ICONE_DO_TIPO_DE_VISTA[vista.tipo]
        widget = classe(
            vista,
            self.projeto,
            self.janela.selecao,
            tarefas=self.janela.tarefas,
            materializacoes=self.janela.materializacoes,
            vista_de_tempo=self._vista_de_tempo_por_id,
            memoria=self.janela.memoria,
        )
        widget.tracoClicado.connect(self._traco_clicado)
        widget.semRegiao.connect(self._sem_regiao)
        widget.medidasMudaram.connect(self._medidas_da_vista)
        if vista.tipo == "espectro":
            widget.barra_do_traco.inspetorPedido.connect(self._abrir_a_aparencia)
            widget.calculado.connect(self._espectro_calculado)
            widget.calculado.connect(lambda v=vista: self.exibicaoMudou.emit(v))
            widget.grafico.getViewBox().sigXRangeChanged.connect(lambda *_a, v=vista: self.exibicaoMudou.emit(v))
        if vista.tipo == "espectrograma":
            widget.cristaPedida.connect(self.crista_vira_fonte)
        widget.nomear(vista.nome)
        self.abas.insertTab(i, widget, icone(nome_do_icone, aparencia().tema.texto2), vista.nome)
        self._por_botao_de_fechar(i, widget)
        self.abas.setCurrentIndex(i)

    def _por_botao_de_fechar(self, i: int, widget: QWidget) -> None:
        """O × da aba: um botão de 20 px com o ícone de 14 px, no meio da altura da aba, à direita do nome (o estilo
        põe o botão do lado direito centrado na vertical). Fecha a aba dele, onde ela estiver."""
        fechar = QToolButton()
        fechar.setObjectName("fechar_aba")
        fechar.setAutoRaise(True)
        fechar.setIconSize(QSize(TAMANHO_DO_X, TAMANHO_DO_X))
        fechar.setFixedSize(QSize(TAMANHO_DO_BOTAO_DE_FECHAR, TAMANHO_DO_BOTAO_DE_FECHAR))
        fechar.setCursor(Qt.CursorShape.PointingHandCursor)
        fechar.setToolTip(self.tr("Fechar a vista (Ctrl+W; desfazível)"))
        IconeDoTema(fechar, "x", "texto2", tamanho=TAMANHO_DO_X)
        fechar.clicked.connect(lambda _=False, w=widget: self._fechar_aba(self.abas.indexOf(w)))
        self.abas.tabBar().setTabButton(i, QTabBar.ButtonPosition.RightSide, fechar)

    def _aba_movida(self, widget: QWidget, de: int, para: int) -> None:
        """A aba arrastada pelo usuário: a vista vai para o mesmo lugar no projeto, num passo de desfazer."""
        vista = getattr(widget, "vista", None)
        if self.projeto is None or vista is None or vista not in self.projeto.vistas:
            return
        self.projeto.pilha.push(MoverVista(self.projeto, vista, para, de=de))

    def _vista_moveu(self, vista: Vista, _de: int, para: int) -> None:
        widget = self.widget_da_vista(vista)
        atual = self.abas.indexOf(widget) if widget is not None else -1
        if atual >= 0 and atual != para:
            self.abas.mover_aba(atual, para)

    # ------------------------------------------------------------------ a vista numa janela própria

    def abrir_em_janela(self, vista: Vista | None) -> JanelaDaVista | None:
        """A vista numa janela própria (o segundo monitor); a aba fica, com o aviso no lugar do gráfico."""
        widget = self.widget_da_vista(vista) if vista is not None else None
        if vista is None or widget is None:
            return None
        if widget in self._janelas:
            janela = self._janelas[widget]
            janela.raise_()
            janela.activateWindow()
            return janela
        aviso = AvisoDaVistaSolta(vista.nome)
        aviso.voltarPedido.connect(lambda: self.trazer_de_volta(vista))
        self.abas.soltar(widget, aviso)
        janela = JanelaDaVista(widget, vista.nome, self.janela)
        janela.fechada.connect(self._janela_fechada)
        self._janelas[widget] = janela
        janela.show()
        return janela

    def trazer_de_volta(self, vista: Vista) -> bool:
        widget = self.widget_da_vista(vista)
        janela = self._janelas.get(widget) if widget is not None else None
        if janela is None:
            return False
        janela.close()  # o fechar traz de volta (_janela_fechada)
        return True

    def em_janela(self, vista: Vista) -> bool:
        return self.widget_da_vista(vista) in self._janelas

    def _janela_fechada(self, widget: QWidget) -> None:
        janela = self._janelas.pop(widget, None)
        if janela is None or not isValid(widget):
            return
        janela.tirar_o_widget()
        self.abas.recolher(widget)
        janela.deleteLater()

    def _fechar_a_janela_da(self, widget: QWidget) -> None:
        """A vista sai: a janela própria dela fecha sem a trazer (o widget é apagado logo depois)."""
        janela = self._janelas.pop(widget, None)
        if janela is not None:
            janela.tirar_o_widget()
            janela.fechar_sem_voltar()
            janela.deleteLater()

    def _menu_da_aba(self, pos) -> None:
        barra = self.abas.tabBar()
        i = barra.tabAt(pos)
        vista = getattr(self.abas.widget(i), "vista", None)
        if vista is None:
            return
        menu = QMenu(barra)
        if self.em_janela(vista):
            menu.addAction(self.tr("Trazer de volta para a aba")).triggered.connect(lambda: self.trazer_de_volta(vista))
        else:
            menu.addAction(self.tr("Abrir numa janela própria")).triggered.connect(lambda: self.abrir_em_janela(vista))
        menu.addSeparator()
        menu.addAction(self.tr("Fechar a vista")).triggered.connect(
            lambda: (w := self.widget_da_vista(vista)) is not None and self._fechar_aba(self.abas.indexOf(w))
        )
        menu.popup(barra.mapToGlobal(pos))

    def _vista_saiu(self, vista: Vista, _i: int) -> None:
        widget = self.widget_da_vista(vista)
        if widget is not None:
            self._fechar_a_janela_da(widget)
            self.abas.removeTab(self.abas.indexOf(widget))
            widget.soltar()
            widget.deleteLater()

    def _vista_mudou(self, vista: Vista, campos) -> None:
        widget = self.widget_da_vista(vista)
        if widget is not None and "nome" in campos:
            self.abas.setTabText(self.abas.indexOf(widget), vista.nome)
            widget.nomear(vista.nome)
            if widget in self._janelas:
                self._janelas[widget].definir_titulo(vista.nome)
            if vista is self.vista_ativa():
                self._inspetor_da_vista()

    # ------------------------------------------------------------------ o inspetor da vista ativa

    def _inspetor_da_vista(self, trocou_de_aba: bool = False) -> None:
        """A vista da aba ativa vai para o inspetor: numa de espectro, a análise dela aparece com o traço
        selecionado e, sem seleção, sozinha (as propriedades da vista). A captura mostrada no inspetor fica, a não ser
        que o usuário tenha trocado de aba (ele foi olhar a vista)."""
        if not isValid(self.inspetor):
            return
        widget = self.abas.currentWidget()
        vista = getattr(widget, "vista", None)
        espectro = vista if vista is not None and vista.tipo == "espectro" else None
        self.inspetor.definir_vista_ativa(
            self.projeto, vista, getattr(widget, "fundamental", None) if espectro else None
        )
        atual = self.inspetor.currentWidget()
        selecao = self.janela.selecao  # None enquanto a janela se monta
        if (selecao is not None and selecao.tracos) or (atual is self.inspetor.da_fonte and not trocou_de_aba):
            return
        if self.inspetor.mostra_a_vista(vista):  # as derivadas (as opções e a ajuda), e as citadas no caderno
            self.inspetor.mostrar_vista()
        elif atual is self.inspetor.da_vista:
            self.inspetor.mostrar("", None)

    def citacoes_mudaram(self) -> None:
        """Uma página do caderno foi gravada: as citações da vista à frente, no inspetor."""
        if isValid(self.inspetor) and self.inspetor.currentWidget() in (self.inspetor.da_vista, self.inspetor.vazio):
            self._inspetor_da_vista()

    def _espectro_calculado(self) -> None:
        if self.sender() is self.abas.currentWidget() and isValid(self.inspetor):
            self.inspetor.atualizar_vista()

    # ------------------------------------------------------------------ as medidas

    def _regiao_mudou(self, inicio: float, fim: float, dos_cursores: bool) -> None:
        widget = self.abas.currentWidget()
        if isinstance(widget, VistaDeTempo) and widget is self.sender():  # só a vista aberta é medida
            proprias = widget.regioes_proprias(inicio, fim)  # os traços com o tempo próprio: o trecho deles
            self.servico_de_medidas.medir(
                self.projeto,
                PedidoDeMedida(
                    widget.vista,
                    inicio,
                    fim,
                    dos_cursores,
                    proprias,
                    widget.medidor_de_ciclos.entre(inicio, fim) if dos_cursores else None,
                ),
            )

    def _divisoes_mudaram(self, texto: str) -> None:
        """A escala por divisão da vista de tempo aberta, na linha de cima das Medidas."""
        if self.sender() is self.abas.currentWidget() and isValid(self.tabela_de_medidas):
            self.tabela_de_medidas.definir_divisoes(texto)

    def _medidas_da_vista(self, medidas) -> None:
        """As medidas dos cursores de uma vista de frequência (só a aberta vai para a tabela)."""
        if self.sender() is self.abas.currentWidget() and isValid(self.tabela_de_medidas):
            self.tabela_de_medidas.mostrar_da_vista(medidas)

    def _incerteza_mudou(self, _ligada: bool) -> None:
        """O ± ligado ou desligado: as vistas com tabela própria a reescrevem, e a de frequência aberta manda de novo as
        medidas dos cursores (as de uma vista de tempo, a tabela já reescreveu)."""
        for i in range(self.abas.count()):
            if isinstance(widget := self.abas.widget(i), VistaBase):
                widget.incerteza_mudou()
        if self.tabela_de_medidas.da_vista is not None and isinstance(aberta := self.abas.currentWidget(), VistaBase):
            aberta.emitir_regiao()

    def _sem_regiao(self) -> None:
        if self.sender() is self.abas.currentWidget() and isValid(self.tabela_de_medidas):
            self.tabela_de_medidas.explicar_o_vazio(getattr(getattr(self.sender(), "vista", None), "tipo", None))
            self.tabela_de_medidas.mostrar(None, [])

    def miniatura(self) -> Miniatura | None:
        """A da primeira vista de tempo do projeto que tem um traço desenhado."""
        for vista in self.projeto.vistas if self.projeto is not None else ():
            widget = self.widget_da_vista(vista) if vista.tracos else None
            if isinstance(widget, VistaDeTempo) and (miniatura := widget.miniatura()) is not None:
                return miniatura
        return None

    def _eventos_do_traco(self, traco: Traco) -> list[tuple[float, float]]:
        """O começo e a duração de cada evento que as vistas de eventos abertas acharam no traço (para o ímã)."""
        achados = []
        for i in range(self.abas.count()):
            widget = self.abas.widget(i)
            if isinstance(widget, VistaDeEventos) and widget.traco is traco and widget.resultado is not None:
                achados += [(e.inicio_s, e.duracao_s) for e in widget.resultado.eventos]
        return [(a, d if math.isfinite(d) else 0.0) for a, d in achados if math.isfinite(a)]

    def _aba_mudou(self, _i: int) -> None:
        widget = self.abas.currentWidget()
        self.servico_de_medidas.esquecer()  # as da aba de antes, que chegariam depois das desta
        self._inspetor_da_vista(trocou_de_aba=True)
        if isValid(self.tabela_de_medidas):
            self.tabela_de_medidas.explicar_o_vazio(getattr(getattr(widget, "vista", None), "tipo", None))
            self.tabela_de_medidas.definir_divisoes(getattr(widget, "escala_por_divisao", ""))
            if widget is None:
                self.tabela_de_medidas.mostrar(None, [])
            elif isinstance(widget, VistaBase):
                widget.emitir_regiao()

    def fechar_vista_ativa(self) -> bool:
        """Ctrl+W: fecha a vista da aba ativa, como o × dela (desfazível)."""
        i = self.abas.currentIndex()
        if i < 0 or getattr(self.abas.widget(i), "vista", None) is None:
            return False
        self._fechar_aba(i)
        return True

    def _fechar_aba(self, i: int) -> None:
        vista = getattr(self.abas.widget(i), "vista", None)
        if vista is not None:
            self.projeto.pilha.push(RemoverVista(self.projeto, vista, self.janela_da_vista(vista)))

    def restaurar_janelas(
        self,
        janelas: dict[str, tuple[float, float]],
        cursores: dict[str, tuple[float, float]] | None = None,
        grades: dict[str, int] | None = None,
        ys: dict[str, tuple] | None = None,
    ) -> None:
        """O x que cada vista mostrava quando o projeto foi salvo, os cursores ligados e a grade de leitura (pelo
        id): a de tempo e a de espectro mostram a janela assim que tiverem os dados."""
        cursores, grades, ys = cursores or {}, grades or {}, ys or {}
        for vista in self.projeto.vistas:
            widget, janela = self.widget_da_vista(vista), janelas.get(vista.id)
            if vista.id in ys and isinstance(widget, VistaDeTempo):
                widget.mostrar_ys(ys[vista.id])
            elif vista.id in ys and isinstance(widget, VistaDeEspectro) and ys[vista.id]:
                widget.mostrar_y(*ys[vista.id][0][1:])
            ferramentas = getattr(widget, "ferramentas", None)
            if ferramentas is not None and vista.id in grades:
                ferramentas.definir_grade(grades[vista.id])
            if isinstance(widget, VistaDeTempo) and vista.id in cursores:
                widget.ligar_cursores(True)
                widget.cursores = list(cursores[vista.id])
            if janela is None:
                continue
            if isinstance(widget, VistaDeTempo):
                widget.mostrar_tempo(*janela)
            elif isinstance(widget, VistaDeEspectro):
                widget.mostrar_frequencias(*janela)

    def cursores_da_vista(self, vista: Vista) -> tuple[float, float] | None:
        """Os cursores ligados da vista de tempo (s), ou ``None``."""
        widget = self.widget_da_vista(vista)
        posicoes = widget.cursores if isinstance(widget, VistaDeTempo) else None
        return (posicoes[0], posicoes[1]) if posicoes is not None else None

    def ys_da_vista(self, vista: Vista) -> tuple[tuple[int, float, float], ...]:
        """O Y que a vista mostra: o de cada faixa na de tempo, o do espectro; ``()`` nas outras."""
        widget = self.widget_da_vista(vista)
        if isinstance(widget, VistaDeTempo):
            return widget.ys_das_faixas() if widget.tem_dados else ()
        if isinstance(widget, VistaDeEspectro) and widget.resultados:
            y0, y1 = widget.grafico.getViewBox().viewRange()[1]
            return ((0, float(y0), float(y1)),)
        return ()

    def grade_da_vista(self, vista: Vista) -> int:
        """A grade de leitura da vista (0: desligada; 1: principal; 2: e a secundária)."""
        ferramentas = getattr(self.widget_da_vista(vista), "ferramentas", None)
        return ferramentas.modo_da_grade if ferramentas is not None else 0

    def janela_da_vista(self, vista: Vista) -> tuple[float, float] | None:
        """O que a vista mostra no x: o tempo (s) na de tempo, a frequência (Hz) na de espectro; ``None`` nas outras
        ou sem nada desenhado."""
        widget = self.widget_da_vista(vista)
        if isinstance(widget, VistaDeTempo):
            return widget.janela_de_tempo()
        if isinstance(widget, VistaDeEspectro) and widget.resultados:
            x0, x1 = widget.grafico.getViewBox().viewRange()[0]
            return (10.0**x0, 10.0**x1) if widget.opcoes.frequencia_log else (max(0.0, x0), x1)
        return None

    def nova_vista(self) -> Vista:
        nomes = {v.nome for v in self.projeto.vistas}
        n = 1
        base = idioma.t(NOME_DA_PRIMEIRA_VISTA)
        while (nome := base if n == 1 else f"{base} {n}") in nomes:
            n += 1
        vista = Vista(nome)
        self.projeto.pilha.push(AdicionarVista(self.projeto, vista))
        return vista

    # ------------------------------------------------------------------ a exportação dos dados (F5.5)

    def exportar_dados(
        self, vista: Vista | None = None, pedido: PedidoDeDados | None = None, caminho: Path | None = None
    ):
        """FG-07: os dados da vista de tempo (a ativa, sem ``vista``). Sem ``pedido``, abre o diálogo (sem bloquear),
        e o "Exportar…" dele pergunta onde gravar; com ``pedido``, exporta direto (pergunta onde, sem ``caminho``).
        Devolve o diálogo, a tarefa ou ``None`` (com o aviso do porquê)."""
        vista = vista or self.vista_ativa()
        widget = self.widget_da_vista(vista) if vista is not None else None
        if vista is None or not isinstance(widget, VistaDeTempo):
            Toast.mostrar(self.janela, self.tr("Os dados saem de uma vista de tempo: abra uma"), "aviso")
            return None
        if not any(t.receita.visivel for t in vista.tracos):
            Toast.mostrar(self.janela, self.tr("A vista não tem nenhum traço visível"), "aviso")
            return None
        coleta = ColetaDaVista(vista, widget, self.projeto, self.janela.materializacoes.contexto)
        if pedido is not None:
            return self._exportar_dados(coleta, pedido, caminho)
        dialogo = DialogoDeExportarDados(coleta, self._pedido_de_dados, self.janela)

        def fechou(resultado: int) -> None:
            if self.dialogo_de_dados is dialogo:
                self.dialogo_de_dados = None
            pedido_escolhido = dialogo.pedido() if resultado == QDialog.DialogCode.Accepted else None
            dialogo.deleteLater()
            if pedido_escolhido is not None:
                self._exportar_dados(coleta, pedido_escolhido, None)

        dialogo.finished.connect(fechou)
        self.dialogo_de_dados = dialogo
        dialogo.open()
        return dialogo

    def _exportar_dados(self, coleta: ColetaDaVista, pedido: PedidoDeDados, caminho: Path | None):
        try:
            trecho = coleta.trecho(pedido)
        except ed.DadosInvalidos as erro:
            Toast.mostrar(self.janela, self.tr("Os dados não foram exportados: {}").format(erro), "erro")
            return None
        self._pedido_de_dados = pedido
        formato = ed.FORMATOS[pedido.opcoes.formato]
        regiao = NOMES_DAS_REGIOES[pedido.regiao]
        if caminho is None:
            pasta = self._pasta_dos_dados or (self.projeto.caminho.parent if self.projeto.caminho else Path.home())
            caminho = self.janela.controle.dialogos.salvar_arquivo(
                self.tr("Exportar os dados da vista"),
                f"{formato.nome} (*{formato.extensao})",
                str(pasta / ed.nome_do_arquivo(coleta.vista.nome, regiao, pedido.opcoes, trecho)),
            )
            if caminho is None:
                return None
        caminho = Path(caminho)
        if caminho.suffix.lower() != formato.extensao:
            caminho = caminho.with_name(caminho.name + formato.extensao)
        self._pasta_dos_dados = caminho.parent
        fontes = coleta.fontes_usadas(trecho)
        proveniencia = dos_dados(
            trecho,
            pedido.opcoes,
            fontes_da_proveniencia(self.projeto),
            aplicativo=QCoreApplication.applicationVersion() or "dev",
            regiao=regiao,
        )
        # O cabeçalho da captura vai no HDF5 quando os traços vêm de uma só (o grupo /captura).
        captura = fontes[0].captura if len(fontes) == 1 and formato.id == "hdf5" else None

        def trabalho(progresso, cancelado):
            ed.exportar(
                trecho,
                caminho,
                pedido.opcoes,
                proveniencia=proveniencia,
                captura=api.cabecalho_para_hdf5(captura) if captura is not None else None,
                progresso=progresso,
                cancelado=cancelado,
            )
            return caminho

        return self.janela.tarefas.iniciar(
            self.tr("Exportar os dados de {} ({})").format(coleta.vista.nome, formato.nome),
            trabalho,
            "dados",
            pesada=True,
            ao_terminar=lambda tarefa: self._dados_exportados(tarefa, formato.id),
        )

    def editar_os_dados(self) -> None:
        """Liga (ou fecha) a edição dos dados na vista de tempo ativa (``areas/analise/edicao_dos_dados.py``)."""
        vista = self.vista_ativa()
        widget = self.widget_da_vista(vista) if vista is not None else None
        if isinstance(widget, VistaDeTempo):
            widget.acao_editar.toggle()

    def recortar(self, vista: Vista | None = None, trecho: tuple[float, float] | None = None):
        """O diálogo do recorte (DAD-01), com o ``trecho`` escolhido no gráfico: ``areas/analise/recortar.py``."""
        from .recortar import abrir_o_dialogo

        return abrir_o_dialogo(self, vista, trecho)

    def _recortar_o_trecho(self, vista: Vista, a: float, b: float) -> None:
        from .recortar import recortar_o_trecho

        recortar_o_trecho(self, self.widget_da_vista(vista), a, b)

    def corrigir_os_dados(self, fonte: FonteDoProjeto | None = None):
        """O diálogo que corrige o título, a grandeza, a sonda… da captura (a ativa): ``corrigir_os_dados.py``."""
        from .corrigir_os_dados import abrir_o_dialogo

        if fonte is None and self.projeto is not None:
            fonte = self.fonte_ativa or next(iter(self.projeto.fontes), None)
        return abrir_o_dialogo(self, fonte) if fonte is not None else None

    def _outra_edicao(self, nome: str, widget, *trecho) -> None:
        """As edições de ``areas/analise/outras_edicoes.py`` (DAD-02): tirar, dividir, recortar as regiões e marcar um
        trecho como ruim."""
        from . import outras_edicoes

        getattr(outras_edicoes, nome)(self, widget, *trecho)

    def gerar_relatorio(self, caminho: Path | None = None, *, notas: str = ""):
        """O relatório da captura (HTML ou PDF) dos traços da vista de tempo: ``areas/analise/relatorio.py``."""
        from .relatorio import gerar

        return gerar(self, caminho, notas=notas)

    def _dados_exportados(self, tarefa, formato: str) -> None:
        if not isValid(self):
            return
        if tarefa.estado == "concluida":
            caminho = tarefa.resultado
            if formato == "captura":
                self.janela.controle.abrir_capturas([caminho])  # a fonte derivada entra no projeto
                Toast.mostrar(
                    self.janela, self.tr("A captura derivada {} entrou no projeto").format(caminho.name), "sucesso"
                )
            else:
                Toast.mostrar(
                    self.janela,
                    self.tr("Dados exportados: {} ({}), com a proveniência ao lado").format(
                        caminho.name, formatar_bytes(caminho.stat().st_size)
                    ),
                    "sucesso",
                    acao=abrir_a_pasta(caminho),
                )
            self.dadosExportados.emit(caminho)
        elif tarefa.estado == "falhou":
            Toast.mostrar(
                self.janela,
                self.tr("Os dados não foram exportados: {}").format(tarefa.erro),
                "erro",
                ajuda=tarefa.ajuda,
            )

    # ------------------------------------------------------------------ a seleção

    def _abrir_a_aparencia(self) -> None:
        """O "…" da barra na curva: o inspetor aberto, com todas as opções da aparência à vista."""
        self.janela.dock_inspetor.show()
        self.inspetor.do_traco.mostrar_a_aparencia()

    def _traco_clicado(self, traco: Traco | None, modificadores) -> None:
        selecao = self.janela.selecao
        somar = bool(modificadores & Qt.KeyboardModifier.ControlModifier)
        if traco is None:
            if not somar:
                selecao.limpar()
        elif somar:
            selecao.alternar(traco)
        else:
            selecao.definir([traco])

    def _tracos_selecionados(self, tracos) -> None:
        """A seleção de traços vai para o inspetor; sem traço selecionado, ele volta ao vazio (se mostrava traços)."""
        if tracos:
            self.inspetor.mostrar_tracos(self.projeto, tracos)
        elif self.inspetor.currentWidget() is self.inspetor.do_traco:
            self.inspetor.mostrar("", None)
            self._inspetor_da_vista()

    def remover_selecionados(self) -> bool:
        """``Del``: tira da vista ativa as anotações escolhidas nela ou, sem elas, os traços selecionados (desfazível)."""
        vista = self.vista_ativa()
        if vista is None:
            return False
        anotacoes = getattr(self.widget_da_vista(vista), "anotacoes", None)
        if anotacoes is not None and anotacoes.tirar_escolhidas():
            return True
        tracos = [t for t in self.janela.selecao.tracos if t in vista.tracos]
        if not tracos:
            return False
        self.projeto.pilha.push(RemoverTracos(vista, tracos))
        return True

    def _fonte_entrou(self, fonte: FonteDoProjeto, _i: int) -> None:
        self._avisos_da_fonte(fonte)
        self._ativar(fonte)
        self.painel.selecionar_fonte(fonte)

    def _fonte_saiu(self, fonte: FonteDoProjeto, _i: int) -> None:
        self.avisos.remover_origem(fonte.id)
        if self.fonte_ativa is fonte:
            restantes = self.projeto.fontes
            self._ativar(restantes[-1] if restantes else None)
        if self.inspetor.da_fonte.fonte is fonte:
            self.inspetor.mostrar("", None)

    def _avisos_da_fonte(self, fonte: FonteDoProjeto) -> None:
        if not fonte.esta_ausente:
            avisos = fonte.captura.avisos
            if e_o_exemplo(fonte.caminho):
                avisos = do_exemplo(avisos)
            elif getattr(fonte.captura.hdf5, "importado_de", None):
                avisos = do_importado(avisos)
            self.avisos.adicionar(avisos, fonte.id, fonte.nome)

    # ------------------------------------------------------------------ as notas (os cadernos de bancada)

    def abrir_no_editor(self, arquivo) -> None:
        if arquivo is not None:
            self.abrir_url(QUrl.fromLocalFile(str(arquivo)))

    def cadernos_mudaram(self) -> None:
        """Um caderno mudou (o da sessão, pela Aquisição ou pelo editor): a seção Notas e o inspetor dele."""
        if self.painel.modelo is not None:
            self.painel.modelo.atualizar_as_notas()
        if self.inspetor.currentWidget() is self.inspetor.do_caderno:
            self.inspetor.do_caderno.recarregar()

    # ------------------------------------------------------------------ a captura ativa (a barra de status)

    def _selecao_mudou(self, tipo: str, objeto) -> None:
        if tipo == "vista":
            return  # o clique abre a aba dela (ativar_vista), e o inspetor segue a aba
        self.inspetor.mostrar(tipo, objeto)
        if tipo == "fonte":
            self._ativar(objeto)
        elif tipo == "canal" and objeto is not None:
            fonte, numero = objeto
            self._ativar(fonte)
            # Um canal da árvore seleciona os traços dele na vista aberta.
            vista = self.vista_ativa()
            if vista is not None:
                dele = [t for t in vista.tracos if t.receita.fonte == fonte.id and t.receita.canal == numero]
                if dele:
                    self.janela.selecao.definir(dele)

    def _ativar(self, fonte: FonteDoProjeto | None) -> None:
        if fonte is self.fonte_ativa:
            self._estado_da_ativa()
            return
        if self.fonte_ativa is not None and isValid(self.fonte_ativa):
            self.fonte_ativa.estadoMudou.disconnect(self._estado_da_ativa)
        self.fonte_ativa = fonte
        if fonte is not None:
            fonte.estadoMudou.connect(self._estado_da_ativa)
        self._estado_da_ativa()

    def _estado_da_ativa(self, *_) -> None:
        if not isValid(self.status_fonte):
            return
        fonte = self.fonte_ativa
        if fonte is None:
            self.status_fonte.setText(self.tr("Nenhuma captura aberta"))
            self.status_integridade.setText("")
            return
        if fonte.esta_ausente:
            self.status_fonte.setText(self.tr("{}: ausente").format(fonte.nome))
            self.status_integridade.setText("")
            return
        canais = fonte.canais
        captura = fonte.captura
        partes = [fonte.nome, formatar_si(canais[0].taxa_hz * len(canais), "S/s", 3), quantos_canais(len(canais))]
        if captura.tipo != "bin":
            partes.append({"csv": "CSV", "h5": "HDF5"}[captura.tipo])
        partes.append(
            self.tr("cabeçalho v{}").format(captura.cabecalho.versao_cabecalho)
            if captura.cabecalho is not None
            else self.tr("sem cabeçalho (taxa informada)")
        )
        if fonte.progresso_da_piramide is not None:
            partes.append(self.tr("pirâmide {:.0%}").format(fonte.progresso_da_piramide))
        elif fonte.piramides:
            partes.append(self.tr("pirâmide pronta · {} níveis").format(len(fonte.piramides[0].niveis)))
        self.status_fonte.setText(" · ".join(partes))
        self.status_integridade.setText(
            {
                "confere": self.tr("✓ integridade"),
                "nao_confere": self.tr("✗ CRC não confere"),
                "conferindo": self.tr("conferindo o CRC…"),
            }.get(fonte.integridade, "")
        )
        self.status_integridade.setToolTip(self.tr(TEXTOS_DA_INTEGRIDADE[fonte.integridade][2]))
        self.status_integridade.setProperty(
            "nivel", {"confere": "ok", "nao_confere": "erro"}.get(fonte.integridade, "")
        )
        self.status_integridade.style().unpolish(self.status_integridade)
        self.status_integridade.style().polish(self.status_integridade)

    # ------------------------------------------------------------------ ações

    def plotar_canal(
        self, fonte: FonteDoProjeto, numero: int, vista: Vista | None = None, *, deslocamento_s: float = 0.0
    ) -> Traco:
        """Põe o canal na vista (a ativa; sem nenhuma, cria a primeira), com a próxima cor livre. Um passo só de
        desfazer, mesmo quando cria a vista."""
        projeto = self.projeto
        vista = vista or self.janela.vista_ativa()
        if vista is not None and vista.tipo != "tempo":  # o espectro segue uma vista de tempo: o traço vai nela
            tempos = [v for v in projeto.vistas if v.tipo == "tempo"]
            vista = next(
                (v for v in tempos if v.id == getattr(vista.opcoes, "vista_de_tempo", None)),
                tempos[0] if tempos else None,
            )
        nome = nome_do_traco(fonte, numero)
        projeto.pilha.beginMacro(self.tr("Plotar {}").format(nome))
        try:
            if vista is None:
                vista = Vista(idioma.t(NOME_DA_PRIMEIRA_VISTA))
                projeto.pilha.push(AdicionarVista(projeto, vista))
            traco = Traco(
                ReceitaDoTraco(
                    fonte.id,
                    numero,
                    nome,
                    vista.proxima_cor(),
                    faixa=self._faixa_para(vista, fonte.canal(numero).unidade),
                    deslocamento_s=deslocamento_s,
                )
            )
            projeto.pilha.push(AdicionarTraco(vista, traco))
        finally:
            projeto.pilha.endMacro()
        return traco

    def crista_vira_fonte(self, widget: VistaDeEspectrograma, caminho: Path | None = None) -> Traco | None:
        """A crista do espectrograma gravada como captura (a frequência e o RMS no tempo), aberta no projeto, com a frequência
        plotada na vista de tempo no mesmo instante do sinal. Sem ``caminho``, pergunta onde gravar."""
        crista, traco = widget.crista.crista, widget.traco
        if crista is None or traco is None:
            return None
        if caminho is None:
            sugestao = preferencias.pasta("dados") / f"{self.tr('crista')}-{nome_de_arquivo(traco.nome)}.h5"
            filtro = self.tr("Captura derivada (*.h5)")
            caminho = self.janela.controle.dialogos.salvar_arquivo(self.tr("Gravar a crista"), filtro, str(sugestao))
            if caminho is None:
                return None
        caminho = Path(caminho).with_suffix(".h5")
        try:
            api.cristas.gravar(crista, caminho, de=traco.nome, unidade=widget.traco_unidade())
        except (OSError, api.ErroSHAN) as e:
            Toast.mostrar(self.janela, self.tr("A crista não foi gravada: {}").format(e), "erro")
            return None
        fontes = self.janela.controle.abrir_capturas([caminho])
        if not fontes:
            return None
        tempo = widget.vista_de_tempo()
        novo = self.plotar_canal(
            fontes[0],
            fontes[0].canais[0].numero,
            tempo.vista if tempo is not None else None,
            deslocamento_s=widget._tempo_do_trecho() + float(crista.tempos_s[0]),  # o meio da primeira coluna
        )
        Toast.mostrar(self.janela, self.tr("A crista {} entrou no projeto").format(caminho.name), "sucesso")
        return novo

    def _faixa_para(self, vista: Vista, unidade: str) -> int:
        """A faixa de um traço novo: a dos traços com a mesma unidade na vista (a de cada um: a dele ou a do
        canal); sem nenhum, uma faixa nova."""
        ocupadas = {}
        for t in vista.tracos:
            try:
                f = self.projeto.fonte(t.receita.fonte)
            except KeyError:
                continue
            if not f.esta_ausente:
                ocupadas.setdefault(t.receita.unidade_de(f.canal(t.receita.canal).unidade), t.receita.faixa)
        if unidade in ocupadas:
            return ocupadas[unidade]
        usadas = {t.receita.faixa for t in vista.tracos}
        return max(usadas) + 1 if usadas else 0

    def fechar_fonte(self, fonte: FonteDoProjeto) -> None:
        self.projeto.pilha.push(RemoverFonte(self.projeto, fonte))
