"""As anotações da P2 (docs/gui-melhorias.md, seção 4): a anotação de medida (o RMS, o pico a pico, a f₁ ou a THD
do trecho, que se refaz quando o traço muda, na Análise e na figura), os carimbos (o estilo salvo com nome) e copiar
e colar as anotações pela área de transferência. Sem tela."""

from dataclasses import replace

import numpy as np
import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from matplotlib.text import Annotation  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from sh_analyzer_gui.areas.analise import carimbos  # noqa: E402
from sh_analyzer_gui.areas.analise.anotacoes import FORMATO_DA_COPIA  # noqa: E402
from sh_analyzer_gui.dados import anotacoes as anot  # noqa: E402
from sh_analyzer_gui.dados import desenho_da_figura as dd  # noqa: E402
from sh_analyzer_gui.dados import medida_da_anotacao as med  # noqa: E402
from sh_analyzer_gui.dados.anotacoes import Anotacao, AnotacaoInvalida  # noqa: E402
from sh_analyzer_gui.dados.figura import Figura, Painel  # noqa: E402
from sh_analyzer_gui.janela import AREA_ANALISE  # noqa: E402
from sh_analyzer_gui.modelo.comandos import MudarTracos  # noqa: E402
from test_gui_anotacoes_na_tela import vista_aberta  # noqa: E402,F401
from test_gui_desenho_da_figura import CORRENTE, TENSAO, Dados, _vista  # noqa: E402
from test_gui_jornada_estilo import janela  # noqa: E402,F401

# ------------------------------------------------------------------ a medida: o modelo e a conta


def test_a_anotacao_de_medida_no_modelo_e_o_texto():
    a = Anotacao("m", "medida", 0.2, 1.0, 0.1, do_traco="t0")
    assert (a.x0, a.x1, a.medida) == (0.1, 0.2, "rms")  # da esquerda para a direita; o RMS
    assert anot.de_dict(anot.para_dict(a), "a medida") == a
    assert anot.rotulo(a) == "Medida: RMS"
    with pytest.raises(AnotacaoInvalida, match="medida desconhecido"):
        Anotacao("m", "medida", 0.1, 1.0, 0.2, medida="mediana")
    with pytest.raises(AnotacaoInvalida, match="só a anotação de medida"):
        Anotacao("c", "cota", 0.1, 1.0, 0.2, medida="rms")
    with pytest.raises(AnotacaoInvalida, match="dois x diferentes"):
        Anotacao("m", "medida", 0.1, 1.0, 0.1)

    taxa = 10_000.0
    t = np.arange(int(taxa * 0.1)) / taxa  # 6 ciclos de 60 Hz
    v = 2.0 * np.sin(2 * np.pi * 60 * t) + 0.1 * np.sin(2 * np.pi * 180 * t)
    rms = med.medir(v, taxa, "rms", "V")
    assert rms.valor == pytest.approx(np.sqrt(2.0**2 / 2 + 0.1**2 / 2), rel=1e-3) and rms.unidade == "V"
    assert med.medir(v, taxa, "f1", "V").valor == pytest.approx(60.0, rel=1e-3)
    thd = med.medir(v, taxa, "thd", "V")
    assert thd.unidade == "%" and thd.valor == pytest.approx(5.0, rel=1e-2)
    assert med.medir(v[:1], taxa, "rms").erro
    assert med.texto_da_medida(a, rms) == "RMS = 1,416 V"
    assert med.texto_da_medida(a.com(medida="thd"), thd).endswith(" %")
    assert med.texto_da_medida(a.com(texto="V ef."), rms, separador=".") == "V ef. = 1.416 V"
    assert med.texto_da_medida(a, None) == "RMS = —"
    assert med.texto_da_medida(a.com(medida="f1"), med.ValorDaMedida(60.0, "Hz"), matematica=True) == "$f_1$ = 60 Hz"


def test_a_medida_na_figura_e_a_da_serie_que_o_painel_desenha():
    medida = Anotacao("m", "medida", 0.0, -0.015, 0.1, faixa=1, medida="rms", do_traco="t1")
    vistas = {"v": replace(_vista("v", TENSAO, CORRENTE), anotacoes=(medida,))}
    figura = Figura("f", "Medida", "ieee_1", paineis=(Painel("p", vista="v"),))
    dados = Dados(200_000)
    pagina = dd.desenhar(figura, vistas, dados, dpi=100)
    pagina.pixels()
    _tensao, corrente = pagina.mpl.axes
    textos = [t.get_text() for t in corrente.texts]
    esperado = float(np.sqrt(np.mean((dados.canais[1][:40_001] * 1e-5) ** 2)))
    assert f"RMS = {anot.formatar(esperado, 'A')}" in textos
    linha = next(t for t in corrente.texts if t.get_text() == "")
    assert isinstance(linha, Annotation)
    assert linha.arrowprops["arrowstyle"] == "<|-|>"  # desenhada como a cota


# ------------------------------------------------------------------ a medida na Análise


def _acao(acoes, texto):
    for a in acoes:
        if a.menu() is not None:
            achada = _acao(a.menu().actions(), texto)
            if achada is not None:
                return achada
        elif a.text() == texto:
            return a
    return None


def test_a_medida_pelo_menu_e_refeita_quando_o_traco_muda(vista_aberta, qtbot):  # noqa: F811
    jan, vista, w, caixa, faixa = vista_aberta
    w.cursores = [0.0, 0.05]  # 3 ciclos de 60 Hz
    regiao = w._cursores.regiao()
    acoes = w.anotacoes.acoes(caixa, faixa, 0.02, 1.0, regiao)
    assert _acao(acoes, "Medir o trecho entre os cursores") is None  # o submenu tem o nome, e as medidas dentro
    rms = _acao(acoes, "RMS")
    assert rms is not None
    rms.trigger()
    (a,) = [b for b in vista.anotacoes if b.tipo == "medida"]
    assert (a.x0, a.x1) == pytest.approx((0.0, 0.05)) and a.do_traco == vista.tracos[0].id
    valor = w.anotacoes.medir(a)
    assert valor.valor == pytest.approx(np.sqrt(3.0**2 / 2 + 0.3**2 / 2), rel=2e-3)
    assert w.anotacoes.texto_de(a).startswith("RMS = 2,13")
    # O ganho do traço muda: a medida se refaz (o mesmo trecho, a receita nova).
    jan.projeto.pilha.push(MudarTracos([vista.tracos[0]], ganho=2.0))
    assert w.anotacoes.medir(a).valor == pytest.approx(2 * valor.valor, rel=1e-6)
    # O menu da própria medida troca o que se mede (um passo de desfazer).
    acoes = w.anotacoes._acoes_da_anotacao(a, w.anotacoes)
    _acao(acoes, "Pico a pico").trigger()
    (b,) = [c for c in vista.anotacoes if c.tipo == "medida"]
    assert b.medida == "pico_a_pico" and w.anotacoes.medir(b).valor == pytest.approx(2 * 2 * 3.3, rel=0.02)
    jan.projeto.pilha.undo()
    assert next(c for c in vista.anotacoes if c.tipo == "medida").medida == "rms"


# ------------------------------------------------------------------ os carimbos


def test_os_carimbos_salvam_o_estilo_e_o_aplicam(vista_aberta, qtbot):  # noqa: F811
    jan, vista, w, caixa, faixa = vista_aberta
    controle = w.anotacoes
    controle.aplicar_estilo(cor="#ef4444", espessura=3.0, negrito=True)
    controle.pedir_texto = lambda *_: "Destaque"
    assert w.barra_de_anotacao.salvar_carimbo() == "Destaque"
    valido = carimbos._valido(controle.estilo_mostrado())
    assert valido is not None and carimbos.carimbos() == [("Destaque", {**valido})]
    carimbos.salvar("Destaque", {**controle.estilo_mostrado(), "cor": "#22c55e"})  # o mesmo nome: troca
    assert [n for n, _e in carimbos.carimbos()] == ["Destaque"]
    with pytest.raises(ValueError):
        carimbos.salvar("Ruim", {"cor": "vermelho"})
    # Aplicar às escolhidas, pelo menu da barra.
    controle.aplicar_estilo(cor="", espessura=0.0, negrito=False)
    controle.por(Anotacao("t1", "texto", 0.02, 1.0, texto="nota", faixa=faixa))
    controle.escolher(("t1",))
    w.barra_de_anotacao.mostrar = True
    menu = w.barra_de_anotacao.carimbos.menu()
    menu.aboutToShow.emit()
    (aplicar,) = [a for a in menu.actions() if a.text() == "Destaque"]
    aplicar.trigger()
    nota = next(a for a in vista.anotacoes if a.id == "t1")
    assert (nota.cor, nota.espessura, nota.negrito) == ("#22c55e", 3.0, True)
    assert _acao(controle._acoes_da_anotacao(nota, controle), "Destaque") is not None  # e no menu da anotação
    carimbos.apagar("Destaque")
    assert carimbos.carimbos() == []


# ------------------------------------------------------------------ copiar e colar


def test_copiar_e_colar_as_anotacoes_entre_vistas(vista_aberta, qtbot):  # noqa: F811
    jan, vista, w, caixa, faixa = vista_aberta
    controle = w.anotacoes
    controle.por(Anotacao("s1", "seta", 0.02, 1.0, 0.03, 2.0, texto="pico", faixa=faixa))
    controle.por(Anotacao("m1", "medida", 0.0, 1.0, 0.05, faixa=faixa, do_traco=vista.tracos[0].id))
    controle.escolher(("s1", "m1"))
    assert controle.copiar() == 2
    assert f'"formato": "{FORMATO_DA_COPIA}"' in QGuiApplication.clipboard().text()  # o JSON delas, em texto
    antes = len(vista.anotacoes)
    assert controle.colar() == 2
    coladas = vista.anotacoes[antes:]
    assert {a.id for a in coladas}.isdisjoint({"s1", "m1"}) and controle.selecionadas == {a.id for a in coladas}
    assert [a.tipo for a in coladas] == ["seta", "medida"]
    jan.projeto.pilha.undo()
    assert len(vista.anotacoes) == antes
    # Colar pelo menu, no clique: o começo do grupo vai ao x do clique.
    _acao(controle.acoes(caixa, faixa, 0.06, 1.0, None), "Colar as anotações aqui").trigger()
    coladas = vista.anotacoes[antes:]
    assert min(a.x0 for a in coladas) == pytest.approx(0.06)
    # Fora da jan visível, o grupo anda até o meio dela.
    caixa.setXRange(0.07, 0.09, padding=0)
    jan.projeto.pilha.undo()
    controle.colar()
    (v0, v1), _y = caixa.viewRange()
    coladas = vista.anotacoes[antes:]
    comeco, fim = min(a.limites()[0] for a in coladas), max(a.limites()[1] for a in coladas)
    assert (comeco + fim) / 2 == pytest.approx((v0 + v1) / 2)
    # Vindas de outro projeto: a medida de um traço que a vista não tem passa ao primeiro da faixa, e a faixa que
    # ela não tem vai à primeira.
    jan.projeto.pilha.undo()
    texto = QGuiApplication.clipboard().text().replace(vista.tracos[0].id, "de_outro_projeto")
    QGuiApplication.clipboard().setText(texto.replace(f'"faixa": {faixa}', '"faixa": 7') if faixa else texto)
    assert controle.colar() == 2
    coladas = vista.anotacoes[antes:]
    assert coladas[1].do_traco == vista.tracos[0].id and {a.faixa for a in coladas} == {faixa}
    QGuiApplication.clipboard().setText("um texto qualquer")
    assert not controle.pode_colar() and controle.colar() == 0


def test_colar_no_espectro_o_que_veio_do_tempo_e_recusado(vista_aberta, qtbot):  # noqa: F811
    jan, vista, w, caixa, faixa = vista_aberta
    w.anotacoes.por(Anotacao("s1", "texto", 0.02, 1.0, texto="pico", faixa=faixa))
    w.anotacoes.escolher(("s1",))
    w.anotacoes.copiar()
    jan.acoes["espectro"].trigger()
    espectro = next(v for v in jan.projeto.vistas if v.tipo == "espectro")
    jan.mostrar_area(AREA_ANALISE)
    we = jan.area.widget_da_vista(espectro)
    assert we.anotacoes.colar() == 0
    assert "tempo" in we.anotacoes.ultimo_aviso
