"""O console Python e o "gravar como script" (CIE-09): o comando roda fora da thread da interface, a saída chega, o Ctrl+C
para um laço, e o script gravado, rodado fora do aplicativo, dá os números da tela."""

import subprocess
import sys
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from capturas_sinteticas import captura_producao, escrever_perfil_sonda
from PySide6.QtCore import Qt
from sh_analyzer_gui.dados import script as s
from sh_analyzer_gui.servicos.console import Interpretador, esta_completo
from supraharmonicos import api
from test_gui_jornada_estilo import _plotar, janela  # noqa: F401

RAIZ = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    ("texto", "completo"),
    [
        ("1 + 1", True),
        ("for i in range(3):", False),
        ("for i in range(3):\n    print(i)", False),
        ("for i in range(3):\n    print(i)\n", True),
        ("f(1,", False),
        ("f(1,\n2)", True),
        ("x = = 1", True),  # o erro aparece ao rodar
        ("", True),
    ],
)
def test_quando_o_enter_roda(texto, completo):
    assert esta_completo(texto) is completo


class Rodado:
    def __init__(self, qtbot):
        self.qtbot, self.i = qtbot, Interpretador()

    def __call__(self, texto, **ambiente) -> str:
        with self.qtbot.waitSignal(self.i.terminou, timeout=5000):
            assert self.i.rodar(texto, ambiente)
        return "".join(t for t, _ in self.i.tirar_a_saida())


@pytest.fixture
def rodar(qtbot):
    r = Rodado(qtbot)
    yield r
    r.i.encerrar()


def test_o_interpretador(rodar):
    assert rodar("x = 2\nx + 3") == "5\n"
    assert rodar("_ * 10") == "50\n"
    assert rodar("y * 2", y=21) == "42\n"
    assert rodar("for k in range(2):\n    print(k)\n") == "0\n1\n"
    assert rodar("None") == "" and rodar("# só um comentário") == ""
    assert rodar("1 / 0").endswith("ZeroDivisionError: division by zero\n")
    assert "SyntaxError" in rodar("x = = 1")
    assert "não fecha" in rodar("exit()")
    assert "mais" in rodar("'a' * 100_000")
    assert rodar.i.completar("rang") == ["range("]


def test_o_ctrl_c_para_um_laco(rodar, qtbot):
    i = rodar.i
    with qtbot.waitSignal(i.terminou, timeout=5000):
        i.rodar("while True:\n    print('x' * 1000)\n")
        qtbot.waitUntil(lambda: i._no_buffer > 0, timeout=2000)
        assert not i.rodar("1")  # um de cada vez
        assert i.interromper()
    assert "KeyboardInterrupt" in i.tirar_a_saida()[-1][0]
    assert rodar("1") == "1\n"


@pytest.fixture
def com_captura(janela, tmp_path, qtbot):  # noqa: F811
    captura_producao(tmp_path / "c.bin", dur_s=1.0)
    assert janela.controle.abrir_capturas([tmp_path / "c.bin"])
    (fonte,) = janela.projeto.fontes
    _plotar(janela, fonte, 0)
    qtbot.waitUntil(lambda: bool(janela.vistas.currentWidget().itens), timeout=10_000)
    return janela


def test_o_console_ve_a_vista_ativa(com_captura, qtbot):
    janela = com_captura  # noqa: F811
    assert janela._console is None  # nasce no primeiro uso
    janela.acoes["console"].trigger()
    console = janela.console
    assert janela.painel_inferior.currentWidget() is janela._pagina_do_console and console.isVisible()
    for texto, esperado in (
        ("projeto.vistas[0].tipo", "'tempo'"),
        ("len(projeto.capturas)", "1"),
        ("round(list(vista_ativa.analisar().values())[0].medidas['rms'][0], 3) > 0", "True"),
    ):
        with qtbot.waitSignal(console.interpretador.terminou, timeout=10_000):
            console.linha.por(texto)
            qtbot.keyClick(console.linha, Qt.Key.Key_Return)
        assert console.saida.toPlainText().rstrip().endswith(esperado), console.saida.toPlainText()[-500:]
    qtbot.keyClick(console.linha, Qt.Key.Key_Up)
    assert console.linha.toPlainText() == texto
    console.linha.por("projeto.vis")
    console.completar()
    assert console.linha.toPlainText() == "projeto.vista"


def rodar_fora(caminho: Path, pasta: Path) -> str:
    """O script noutro Python, sem o aplicativo: o texto que ele imprime."""
    ambiente = {"PYTHONPATH": str(RAIZ / "src"), "PATH": "", "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run(
        [sys.executable, str(caminho)], cwd=pasta, env=ambiente, capture_output=True, encoding="utf-8", check=False
    )
    assert r.returncode == 0, r.stderr
    return r.stdout


def test_o_script_gravado_da_os_numeros_da_tela(com_captura, tmp_path, qtbot):
    janela = com_captura  # noqa: F811
    janela.area.abrir_analise("espectro")
    janela.area.abrir_analise("qualidade")
    qtbot.waitUntil(lambda: janela.vistas.currentWidget().resultado is not None, timeout=20_000)
    caminho = janela.gravar_script(tmp_path / "refaz.py")
    texto = caminho.read_text(encoding="utf-8")
    assert "Os passos do projeto" in texto and "sh_analyzer_gui" not in texto
    saida = rodar_fora(caminho, tmp_path)
    r = janela.vistas.currentWidget().resultado
    media = r.estatisticas_de(~r.marcadas())["frequencia"].media
    assert f"frequencia_media: {media:.6g} Hz" in saida
    assert "maior:" in saida


def test_o_script_escreve_so_o_que_nao_e_o_padrao(tmp_path):
    escrever_perfil_sonda(tmp_path / "sondas")
    captura = api.abrir_captura(captura_producao(tmp_path / "c.bin", dur_s=1.0), sondas_dir=tmp_path / "sondas")
    filtro = {"tipo": "filtro", "filtro": "passa_altas", "cortes": [2000.0], "ordem": 4}
    v = s.TracoDescrito("V", captura, 0, 0.1, 0.6, ganho=2.0)
    sem_a_rede = s.TracoDescrito("V", captura, 0, etapas=(filtro,))
    i = s.TracoDescrito("I", captura, 1, 0.1, 0.6)
    vistas = [
        s.VistaDescrita("Espectro", "espectro", (v, i), {"metodo": "fft"}),
        s.VistaDescrita("Potência", "xy", (s.TracoDescrito("V", captura, 0), s.TracoDescrito("I", captura, 1))),
        s.VistaDescrita("Sonda", "sonda", perfis=(str(tmp_path / "sondas" / "sonda_teste.json"),)),
    ]
    texto = s.script(vistas, passos=['Abrir "c.bin"'], sondas=tmp_path / "sondas")
    assert "offset" not in texto and "ganho=2.0" in texto and "com_o_segundo" in texto
    texto += s.script([s.VistaDescrita("Sem a rede", "espectro", (sem_a_rede,), {"metodo": "fft"})]).split(
        "resultados = {}"
    )[1]
    (tmp_path / "s.py").write_text(texto, encoding="utf-8")
    saida = rodar_fora(tmp_path / "s.py", tmp_path)
    assert "sem resultado: " in saida  # um erro não para o script
    for vista in vistas:
        for nome, resultado in vista.analisar().items():
            assert f"{vista.nome}: {nome}" in saida
            for medida, (valor, _u) in resultado.medidas.items():
                assert f"{medida}: {valor:.6g}" in saida
    with pytest.raises(api.ErroSHAN, match="nenhuma vista"):
        s.script([])
