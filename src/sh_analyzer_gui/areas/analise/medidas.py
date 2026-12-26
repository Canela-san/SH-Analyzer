"""A tabela de medidas do painel de baixo (docs/gui-plan.md, 3.4; o mockup A1): uma linha por traço visível, com a
região (os cursores ou a janela visível), a média, o RMS, o pico, o pico a pico, a fundamental e, com os cursores,
o Δy. Acima dela, o Δt e o 1/Δt dos cursores.

**As vistas de frequência** (o espectro, as bandas, o espectrograma, os harmônicos) mandam as medidas dos cursores
delas como uma :class:`MedidasDaVista` (o resumo, as colunas e uma linha por traço), mostrada pela mesma tabela
(:meth:`TabelaDeMedidas.mostrar_da_vista`): os cursores de todas as vistas leem do mesmo jeito, no mesmo lugar.

**Copiar** (o botão ou Ctrl+C na tabela) põe a tabela na área de transferência em texto separado por tabulação,
com os números completos e a vírgula decimal: cola direto numa planilha em português.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

import supraharmonicos.api as api
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QHBoxLayout,
    QLabel,
    QStackedWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)
from supraharmonicos.api import FUNDAMENTAL_NAO_CALCULADA, SEM_CICLOS, SEM_FUNDAMENTAL

from ... import idioma, preferencias
from ...componentes.basicos import Botao
from ...componentes.numeros import decimal, formatar_com_incerteza, formatar_medida, formatar_si
from ...componentes.painel import EstadoVazio
from ...componentes.tabela_que_cabe import TabelaQueCabe
from ...dados.incerteza import DADOS_DE_FORA, NIVEL_DE_DENSIDADE, OUTRA_GRANDEZA, SEM_A_FAIXA
from ...idioma import N_
from ...servicos.medidas import AVISO_DA_F1, CiclosMedidos, MedidaDoTraco, PedidoDeMedida
from ...tema.aplicar import aparencia
from ...tema.icones import icone
from ...tema.tokens import cor_do_traco
from ...utilidades_do_qt import texto_da_celula
from .vista_base import nota_dos_ruins

COLUNAS = ("Traço", "Região", "Média", "RMS", "Pico", "Pico a pico", "f₁", "Δy", "Fase")
GRANDEZAS = ("media", "rms", "pico", "pico_a_pico", "f1", "delta_y")  # as das colunas "Média" em diante, no orçamento


NOMES_DAS_COMPONENTES = {
    "ganho do ADC": N_("ganho do ADC"),
    "referência do ADC": N_("referência do ADC"),
    "temperatura": N_("temperatura"),
    "sonda": N_("sonda"),
    "offset do ADC": N_("offset do ADC"),
    "linearidade do ADC": N_("linearidade do ADC"),
    "ruído e quantização": N_("ruído e quantização"),
    "ruído somado ao nível": N_("ruído somado ao nível"),
    "relógio": N_("relógio"),
    "ruído nos cruzamentos": N_("ruído nos cruzamentos"),
    "escalonamento da janela": N_("escalonamento da janela"),
    "vazamento da rede": N_("vazamento da rede"),
    "distorção do ADC": N_("distorção do ADC"),
    "ruído no bin": N_("ruído no bin"),
    "estatística": N_("estatística"),
}
"""Os nomes das componentes do motor, para a tradução (um teste confere que não falta nenhum)."""

SO_O_CONVERSOR = N_("Falta a incerteza da sonda ou do divisor: o ± é só o do conversor e o da conta.")
MOTIVOS_DE_NAO_HAVER = {
    DADOS_DE_FORA: N_("Sem o ±: os dados são importados, e o conversor deles não é conhecido."),
    SEM_A_FAIXA: N_("Sem o ±: a captura não registra a faixa do conversor."),
    OUTRA_GRANDEZA: N_("Sem o ±: uma etapa da cadeia do traço muda a grandeza medida."),
    NIVEL_DE_DENSIDADE: N_(
        "Sem o ±: no modo ruído, cada nível é uma densidade, com o intervalo de confiança do Welch."
    ),
}


@dataclass(frozen=True)
class LinhaDaTabela:
    """Uma linha das medidas de uma vista: o traço (o nome e a cor) e os textos das colunas."""

    traco: object
    textos: tuple[str, ...]
    dicas: tuple[str, ...] = ()  # a de cada coluna (o orçamento da incerteza), ou nenhuma


@dataclass(frozen=True)
class MedidasDaVista:
    """As medidas que uma vista manda para a tabela (as dos cursores de uma vista de frequência): o resumo de cima,
    as colunas depois de "Traço", uma linha por traço e o texto para a planilha (os números completos)."""

    resumo: str
    colunas: tuple[str, ...] = ()
    linhas: tuple[LinhaDaTabela, ...] = ()
    planilha: str = ""
    nota: str = ""  # o que falta no ± (CIE-02), depois do resumo


_NUMERICO = re.compile(r"^[−+-]?\d")


_SEM_FUNDAMENTAL = re.compile(re.escape(SEM_FUNDAMENTAL) + r" (\S+) e (\S+) Hz")


def explicar_o_motor(texto: str) -> str:
    """O motivo que o motor deu (sem a f₁, ou sem a medida) com as palavras da interface e na língua dela: o motor fala
    do terminal (``--inicio``, ``--welch``). Um texto que não é um dos conhecidos passa pelo catálogo."""
    if texto == SEM_CICLOS:
        return idioma.t(
            "Sem f₁: o trecho não tem dois cruzamentos por zero da fundamental. Aumente a janela (menos "
            "zoom) ou afaste os cursores."
        )
    if texto == FUNDAMENTAL_NAO_CALCULADA:
        return idioma.t("Sem f₁: a fundamental não foi calculada neste trecho.")
    if texto == AVISO_DA_F1:
        return idioma.t(AVISO_DA_F1)
    achado = _SEM_FUNDAMENTAL.match(texto)
    if achado:
        return idioma.t(
            "Sem f₁: o trecho não tem uma fundamental entre {} e {} Hz (um sinal sem a rede, ou filtrado acima dela?)."
        ).format(*achado.groups())
    return idioma.t(texto)


def dica_do_orcamento(o: api.incerteza.Orcamento | None, unidade: str, motivo: str = "") -> str:
    """O orçamento de um número para a dica da célula: a expandida e cada componente, da maior para a menor."""
    if o is None:
        return idioma.t(MOTIVOS_DE_NAO_HAVER[motivo]) if motivo else ""
    linhas = [
        idioma.t("{} (k = 2, ~95 %)").format(formatar_com_incerteza(o.valor, o.expandida, unidade)),
        idioma.t("As incertezas padrão:"),
    ]
    for c in sorted(o.componentes, key=lambda c: -c.u):
        if c.u > 0.01 * o.u:
            linhas.append(f"  {idioma.t(NOMES_DAS_COMPONENTES[c.nome])}: {formatar_si(c.u, unidade, 2)}")
    if o.faltando:
        linhas.append(idioma.t(SO_O_CONVERSOR))
    return "\n".join(linhas)


def nota_da_incerteza(so_o_conversor: bool) -> str:
    """O que o ± da tabela quer dizer, para o resumo dela."""
    return idioma.t("± com k = 2, sem a sonda") if so_o_conversor else idioma.t("± com k = 2")


def celula(texto: str) -> QTableWidgetItem:
    """A célula de uma tabela de resultados: um número à direita (os dígitos alinhados pela coluna), o resto à
    esquerda."""
    item = QTableWidgetItem(texto)
    if _NUMERICO.match(texto):
        item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    return item


def numero_para_planilha(valor: float | None) -> str:
    return _numero_para_planilha(valor)


def _numero_para_planilha(valor: float | None) -> str:
    """O número completo, com o separador decimal das configurações (a vírgula: a planilha em português o lê como
    número; o ponto, a em inglês)."""
    if valor is None or not math.isfinite(valor):
        return ""
    return decimal(repr(float(valor)))


DIVISOES_A_VISTA = 3
COLUNA_DA_REGIAO = 1
COLUNA_DA_FASE = 8


def texto_dos_ciclos(n: int) -> str:
    return idioma.t("1 ciclo") if n == 1 else idioma.t("{} ciclos").format(n)


def _u_da_frequencia(c: CiclosMedidos, da_referencia: MedidaDoTraco | None) -> float | None:
    """A incerteza padrão da frequência de N ciclos: o ruído nos dois zeros e o relógio da placa."""
    relogio = da_referencia.incertezas.relogio if da_referencia is not None else None
    return None if relogio is None or c.u_hz is None else math.hypot(c.u_hz, c.f_hz * relogio / math.sqrt(3))


def _a_frequencia(c: CiclosMedidos, medidas: list[MedidaDoTraco], com_a_incerteza: bool) -> str:
    u = _u_da_frequencia(c, next((m for m in medidas if m.traco is c.traco), None)) if com_a_incerteza else None
    if u is None:
        return formatar_si(c.f_hz, "Hz", 6)
    return formatar_com_incerteza(c.f_hz, api.incerteza.K * u, "Hz")


class TabelaDeMedidas(QStackedWidget):
    medidasMostradas = Signal(int)  # quantas linhas a tabela mostra agora (VIS-05: o painel abre na 1ª)
    incertezaMudou = Signal(bool)  # o ± ligado ou desligado: as vistas de frequência mandam as medidas de novo

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("tabela_de_medidas")
        self.vazio = EstadoVazio(self.tr("Sem medidas"), self._texto_do_vazio(None), icone_nome="regua", compacto=True)
        conteudo = QWidget()
        coluna = QVBoxLayout(conteudo)
        coluna.setContentsMargins(10, 6, 10, 4)
        coluna.setSpacing(4)
        topo = QHBoxLayout()
        self.resumo = QLabel()
        self.resumo.setObjectName("resumo_medidas")
        self.resumo.setWordWrap(True)  # numa linha só, ele daria a largura mínima do painel, e da janela inteira
        topo.addWidget(self.resumo, 1)
        # A escala por divisão da vista de tempo, como a de um osciloscópio ("50 ms/div · 100 V/div").
        self.divisoes = QLabel()
        self.divisoes.setObjectName("divisoes_medidas")
        self._dica_das_divisoes = self.tr(
            "A escala por divisão: quanto vale cada divisão da grade (o espaço entre as "
            "linhas principais), no tempo e no Y de cada faixa"
        )
        self.divisoes.setToolTip(self._dica_das_divisoes)
        topo.addWidget(self.divisoes)
        self.botao_incerteza = Botao("±", "fantasma")
        self.botao_incerteza.setObjectName("incerteza_nas_medidas")
        self.botao_incerteza.setCheckable(True)
        self.botao_incerteza.setChecked(preferencias.incerteza_nas_medidas())
        self.botao_incerteza.setAccessibleName(self.tr("Mostrar a incerteza"))
        self.botao_incerteza.setToolTip(
            self.tr(
                "Mostrar a incerteza expandida (k = 2, ~95 %) de cada número. Pare o mouse num deles para ver de onde ela "
                "vem: o conversor, a sonda, a janela, o ruído"
            )
        )
        self.botao_incerteza.toggled.connect(self._mudar_a_incerteza)
        topo.addWidget(self.botao_incerteza)
        self.botao_copiar = Botao(self.tr("Copiar"), "fantasma", "copiar")
        self.botao_copiar.setToolTip(self.tr("Copiar a tabela para uma planilha (Ctrl+C)"))
        self.botao_copiar.clicked.connect(self.copiar)
        topo.addWidget(self.botao_copiar)
        coluna.addLayout(topo)
        self.tabela = TabelaQueCabe(0, len(COLUNAS), minimo=100)  # o nome do traço cede, os números nunca
        self.tabela.setObjectName("medidas")
        self.tabela.setAccessibleName(self.tr("Medidas"))
        self.tabela.setHorizontalHeaderLabels([self.tr(c) for c in COLUNAS])
        self.tabela.verticalHeader().hide()
        self.tabela.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabela.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabela.setShowGrid(False)
        coluna.addWidget(self.tabela, 1)
        self.addWidget(self.vazio)
        self.addWidget(conteudo)
        self.medidas: list[MedidaDoTraco] = []
        self.pedido: PedidoDeMedida | None = None
        self.da_vista: MedidasDaVista | None = None
        aparencia().mudou.connect(self._reescrever)

    def definir_divisoes(self, texto: str) -> None:
        """A escala por divisão da vista de tempo aberta (vazio: some). Com muitas faixas, as primeiras; todas, na dica."""
        partes = texto.split(" · ")
        curto = texto if len(partes) <= DIVISOES_A_VISTA else " · ".join(partes[:DIVISOES_A_VISTA]) + "…"
        if curto != self.divisoes.text():
            self.divisoes.setText(curto)
            self.divisoes.setToolTip("\n\n".join(filter(None, (self._dica_das_divisoes, texto))))
        self.divisoes.setVisible(bool(texto))

    def _reescrever(self, _tema=None) -> None:
        """As medidas da região escritas de novo (o separador decimal pode ter mudado; as de uma vista de frequência
        vêm dela, que as manda de novo)."""
        if self.da_vista is None and self.pedido is not None:
            self.mostrar(self.pedido, self.medidas)

    def _mudar_a_incerteza(self, ligada: bool) -> None:
        preferencias.mudar_incerteza_nas_medidas(ligada)
        self._reescrever()
        self.incertezaMudou.emit(ligada)

    def keyPressEvent(self, evento) -> None:
        if evento.matches(QKeySequence.StandardKey.Copy):
            self.copiar()
            return
        super().keyPressEvent(evento)

    def _colunas(self, colunas) -> None:
        if self.tabela.columnCount() != len(colunas) or [
            texto_da_celula(self.tabela.horizontalHeaderItem(i)) for i in range(len(colunas))
        ] != list(colunas):
            self.tabela.setColumnCount(len(colunas))
            self.tabela.setHorizontalHeaderLabels(list(colunas))

    def _celula_do_traco(self, traco) -> QTableWidgetItem:
        r = traco.receita
        item = QTableWidgetItem(icone("pulso", cor_do_traco(r.cor, aparencia().tema)[0], 12), r.nome)
        item.setToolTip(r.nome)
        return item

    def mostrar_da_vista(self, medidas: MedidasDaVista | None) -> None:
        """As medidas de uma vista de frequência (os cursores dela); None: nada a medir."""
        self.pedido, self.medidas, self.da_vista = None, [], medidas
        if medidas is None:
            self.setCurrentWidget(self.vazio)
            return
        self.setCurrentIndex(1)
        self.resumo.setText(" · ".join(filter(None, (medidas.resumo, medidas.nota))))
        self._colunas([self.tr("Traço"), *medidas.colunas])
        self.tabela.setColumnHidden(COLUNA_DA_REGIAO, False)
        self.tabela.setUpdatesEnabled(False)
        self.tabela.setRowCount(len(medidas.linhas))
        for linha, m in enumerate(medidas.linhas):
            self.tabela.setItem(linha, 0, self._celula_do_traco(m.traco))
            for coluna, texto in enumerate(m.textos, start=1):
                item = QTableWidgetItem(texto)
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if m.dicas:
                    item.setToolTip(m.dicas[coluna - 1])
                self.tabela.setItem(linha, coluna, item)
        self.tabela.arranjar()
        self.tabela.setUpdatesEnabled(True)

    def _texto_do_vazio(self, tipo: str | None) -> str:
        """O que fazer para ter medidas com a vista ``tipo`` à frente (``None``: nenhuma vista, ou uma de tempo)."""
        if tipo == "espectro":
            return self.tr("Ligue os cursores do espectro (C): os níveis neles e a diferença entre eles aparecem aqui.")
        if tipo not in (None, "tempo"):
            return self.tr(
                "Os números desta vista estão na tabela dela. As medidas do tempo (RMS, pico, f₁) aparecem "
                "aqui com uma vista de tempo à frente."
            )
        return self.tr(
            "Plote um canal: as medidas da janela visível aparecem aqui; ligue os cursores (C) para medir entre eles."
        )

    def explicar_o_vazio(self, tipo: str | None) -> None:
        """O texto do estado vazio para a vista à frente (``tipo``)."""
        self.vazio.texto.setText(self._texto_do_vazio(tipo))

    def mostrar(self, pedido: PedidoDeMedida | None, medidas: list[MedidaDoTraco]) -> None:
        self.pedido, self.medidas, self.da_vista = pedido, list(medidas), None
        self.medidasMostradas.emit(len(medidas) if pedido is not None else 0)
        if not medidas or pedido is None:
            self.setCurrentWidget(self.vazio)
            return
        self.setCurrentIndex(1)
        self._colunas([self.tr(c) for c in COLUNAS])
        # A região de cada traço só diz algo com um de tempo próprio: sem um, é a do resumo, em todas as linhas.
        self.tabela.setColumnHidden(COLUNA_DA_REGIAO, not any(m.traco in pedido.por_traco for m in medidas))
        fases = pedido.ciclos.fases if pedido.ciclos is not None else {}
        self.tabela.setColumnHidden(COLUNA_DA_FASE, not fases)
        dt = pedido.fim_s - pedido.inicio_s
        if pedido.dos_cursores:
            lugares = [formatar_si(t, "s", 7) for t in (pedido.inicio_s, pedido.fim_s)]
            if (c := pedido.ciclos) is not None:
                frequencia = _a_frequencia(c, medidas, preferencias.incerteza_nas_medidas())
                texto = self.tr("Cursores: {} → {} · Δt {} · {} · f = {}").format(
                    *lugares, formatar_si(dt, "s", 7), texto_dos_ciclos(c.n), frequencia
                )
            else:
                inverso = formatar_si(1 / dt, "Hz", 5) if dt else "—"
                texto = self.tr("Cursores: {} → {} · Δt {} · 1/Δt {}").format(
                    *lugares, formatar_si(dt, "s", 5), inverso
                )
            self.resumo.setText(texto)
        else:  # a janela não é uma medida: os algarismos que se leem (os cursores, todos)
            self.resumo.setText(
                self.tr("Janela visível: {} → {} · {}").format(
                    formatar_si(pedido.inicio_s, "s", 5), formatar_si(pedido.fim_s, "s", 5), formatar_si(dt, "s", 4)
                )
            )
        if nota := nota_dos_ruins(max(m.ruins for m in medidas)):
            self.resumo.setText(f"{self.resumo.text()} · {nota}")
        com_o_mais_ou_menos = preferencias.incerteza_nas_medidas()
        if com_o_mais_ou_menos and any(m.incertezas.orcamentos for m in medidas):
            nota = nota_da_incerteza(any(m.incertezas.so_o_conversor for m in medidas))
            self.resumo.setText(f"{self.resumo.text()} · {nota}")
        t = aparencia().tema
        self.tabela.setUpdatesEnabled(False)
        self.tabela.setRowCount(len(medidas))
        for linha, m in enumerate(medidas):
            self.tabela.setItem(linha, 0, self._celula_do_traco(m.traco))
            regiao = self.tr("cursores") if pedido.dos_cursores else self.tr("janela")
            propria = m.traco in pedido.por_traco  # o tempo próprio: o trecho dele, na dica
            if propria:
                regiao = self.tr("{} · tempo próprio").format(regiao)
            valores = [regiao]
            if m.medidas is None:
                valores += ["—"] * 5
            else:
                x = m.medidas
                u = m.unidade
                valores += [
                    formatar_medida(x.media, u, 4),
                    formatar_medida(x.rms, u, 4),
                    formatar_medida(x.pico, u, 4),
                    formatar_medida(x.pico_a_pico, u, 4),
                    formatar_medida(x.f1_hz, "Hz", 6) if x.f1_hz is not None else "—",
                ]
            valores.append(formatar_medida(m.delta_y, m.unidade, 4) if m.delta_y is not None else "—")
            orcamentos = [m.incertezas.orcamentos.get(g) for g in GRANDEZAS]
            unidades = [m.unidade] * 4 + ["Hz", m.unidade]
            if com_o_mais_ou_menos:
                for k, (o, u) in enumerate(zip(orcamentos, unidades, strict=True), start=1):
                    if o is not None:
                        valores[k] = formatar_com_incerteza(o.valor, o.expandida, u)
            for coluna, texto in enumerate(valores, start=1):
                item = QTableWidgetItem(texto)
                item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if coluna == 1 and propria:
                    item.setToolTip(
                        self.tr("O trecho deste traço (o tempo dele é próprio): {} → {} · {}").format(
                            formatar_si(m.inicio_s, "s", 7),
                            formatar_si(m.fim_s, "s", 7),
                            formatar_si(m.fim_s - m.inicio_s, "s", 5),
                        )
                    )
                if m.erro and coluna > 1:
                    item.setToolTip(explicar_o_motor(m.erro))
                    item.setForeground(QColor(t.mudo))
                elif m.medidas is not None and coluna == 6 and m.medidas.problema_f1:
                    item.setToolTip(explicar_o_motor(m.medidas.problema_f1))
                elif coluna > 1 and texto != "—":
                    k = coluna - 2
                    item.setToolTip(dica_do_orcamento(orcamentos[k], unidades[k], m.incertezas.motivo))
                self.tabela.setItem(linha, coluna, item)
            self.tabela.setItem(linha, COLUNA_DA_FASE, self._celula_da_fase(m.traco, pedido.ciclos))
        self.tabela.arranjar()
        self.tabela.setUpdatesEnabled(True)

    def _celula_da_fase(self, traco, ciclos: CiclosMedidos | None) -> QTableWidgetItem:
        """A fase do traço em relação ao da medida dos ciclos."""
        fase = ciclos.fases.get(traco) if ciclos is not None else None
        e_a_referencia = ciclos is not None and traco is ciclos.traco
        texto = self.tr("referência") if e_a_referencia else "—" if fase is None else decimal(f"{fase:+.2f}°")
        item = QTableWidgetItem(texto.replace("-", "−"))
        item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        if fase is not None and ciclos is not None:
            item.setToolTip(
                self.tr("A fase em relação a {}, na média entre os cursores (negativa: atrasado)").format(
                    ciclos.traco.nome
                )
            )
        return item

    def texto_para_planilha(self) -> str:
        """A tabela em texto separado por tabulação, com os números completos (vírgula decimal)."""
        if self.da_vista is not None:
            return self.da_vista.planilha
        cabecalho = [
            "Traço",
            "Unidade",
            "Início (s)",
            "Fim (s)",
            "Média",
            "RMS",
            "RMS sem DC",
            "Pico",
            "Pico a pico",
            "Mínimo",
            "Máximo",
            "f1 (Hz)",
            "Δy",
            "u(Média)",
            "u(RMS)",
            "u(Pico)",
            "u(Pico a pico)",
            "u(f1) (Hz)",
            "u(Δy)",
            "k",
            "Falta no orçamento",
            "Amostras",
        ]
        ciclos = self.pedido.ciclos if self.pedido is not None else None
        if ciclos is not None:
            cabecalho += ["Ciclos", "f dos ciclos (Hz)", "u(f dos ciclos) (Hz)", "Fase (graus)"]
        linhas = ["\t".join(cabecalho)]
        for m in self.medidas:
            x = m.medidas
            campos = [m.traco.nome, m.unidade, _numero_para_planilha(m.inicio_s), _numero_para_planilha(m.fim_s)]
            if x is None:
                campos += [""] * 8
            else:
                campos += [
                    _numero_para_planilha(v)
                    for v in (x.media, x.rms, x.rms_ac, x.pico, x.pico_a_pico, x.minimo, x.maximo, x.f1_hz)
                ]
            # As incertezas padrão e o k da expandida (U = k·u), esteja o ± à vista ou não.
            orcamentos = m.incertezas.orcamentos
            campos += [_numero_para_planilha(m.delta_y)]
            campos += [_numero_para_planilha(o.u if (o := orcamentos.get(g)) is not None else None) for g in GRANDEZAS]
            faltando = next((o.faltando for o in orcamentos.values() if o.faltando), ())
            campos += ["2" if orcamentos else "", "; ".join(faltando) or m.incertezas.motivo]
            campos += [str(x.n_amostras) if x is not None else ""]
            if ciclos is not None:
                e_a_referencia = m.traco is ciclos.traco
                u = _u_da_frequencia(ciclos, m) if e_a_referencia else None
                campos += [str(ciclos.n) if e_a_referencia else ""]
                campos += [_numero_para_planilha(v) for v in (ciclos.f_hz if e_a_referencia else None, u)]
                campos += [_numero_para_planilha(0.0 if e_a_referencia else ciclos.fases.get(m.traco))]
            linhas.append("\t".join(campos))
        return "\n".join(linhas) + "\n"

    def copiar(self) -> None:
        if self.medidas or self.da_vista is not None:
            QApplication.clipboard().setText(self.texto_para_planilha())
