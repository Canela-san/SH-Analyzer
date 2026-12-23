"""Regras de arquitetura do pacote ``supraharmonicos`` -- ver docs/software-architecture.md.

Estes testes existem para que a estrutura continue sendo a que a documentação
descreve, sem depender de revisão manual:

1. dependências entre módulos só descem de camada (sem ciclos);
2. código de biblioteca não imprime nem encerra o processo (``print``,
   ``sys.exit``, ``SystemExit``): usa ``logging`` e ``ErroSHAN``;
3. dependências pesadas ficam confinadas (matplotlib, h5py, rich);
4. as entradas em ``scripts/`` são finas.
"""

import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

FONTES = Path(__file__).resolve().parents[1] / "src"
PACOTE = FONTES / "supraharmonicos"

# Camada de cada módulo: um módulo só pode importar módulos de camada ESTRITAMENTE menor.
CAMADAS = {
    # 0 -- fundações (não dependem de ninguém do pacote)
    "erros": 0,
    "constantes": 0,
    "registro": 0,
    "formato_shan": 0,
    "sinal_em_blocos": 0,
    "decimacao": 0,
    "trechos_ruins": 0,
    "expressao": 0,
    # 1 -- formatos e algoritmos puros
    "cabecalho": 1,
    "amostras": 1,
    "canais": 1,
    "filtros": 1,
    "fundamental": 1,
    "sonda": 1,
    "plotagem": 1,
    "referencia": 1,
    "osciloscopio": 1,
    "harmonicos": 1,
    "tons": 1,
    "bandas_iec": 1,
    "fase_quadrada": 1,
    "perfil_complexo": 1,
    "estatisticas": 1,
    "disparo": 1,
    # 2 -- composições de camada 1
    "qualidade": 2,
    "potencia": 2,
    "transferencia": 2,
    "espectro": 2,
    "conversao": 2,
    "hdf5": 2,
    "contexto": 2,
    "metricas_captura": 2,
    "compactacao": 2,
    "exportacao": 2,
    "razao_quadrada": 2,
    "ancora_perfil": 2,
    "saida_continua": 2,
    "conferencia": 2,
    # 3 -- aplicação
    "eventos": 3,
    "bancada": 3,
    "calibracao_sonda": 3,
    "modos": 3,
    "aliasing": 3,
    "importacao": 3,
    "interoperabilidade": 1,
    "recorte": 3,
    "incerteza": 3,
    # 4 -- o gerador de sinais e a crista, em cima da importação e da incerteza; a campanha, em cima das bandas
    "campanhas": 4,
    "sinteticos": 4,
    "cristas": 4,
    # 5 -- "api": a fachada sem argparse que a interface gráfica usa (acima da aplicação: ela expõe o aliasing)
    "api": 5,
    "escrita_perfil": 4,
    "cli_adc_tool": 4,
    "cli_medir_captura": 4,
    "cli_compactar": 4,
    "cli_info": 4,
    "cli_aliasing": 4,
    # 5
    "cli_gerar_perfil": 5,
    "cli_lote": 6,
    "analise_razao": 5,
    "cli_medir_shunt": 5,
    # 6 -- o medir_fase.py (o modo de dois canais mora no analise_razao)
    "cli_medir_fase": 6,
    "validacao": 6,
    "cli_validar": 7,
    # 8 -- a porta de entrada (adc_tool.py SUBCOMANDO): escolhe a CLI e a importa só quando pedida
    "cli_principal": 8,
}
MODULOS_CLI = {
    "cli_adc_tool",
    "cli_gerar_perfil",
    "cli_medir_captura",
    "cli_compactar",
    "cli_info",
    "cli_principal",
    "cli_medir_fase",
    "cli_aliasing",
    "cli_lote",
    "cli_medir_shunt",
    "cli_validar",
}


def modulos_do_pacote() -> list[str]:
    return sorted([*(p.stem for p in PACOTE.glob("*.py") if p.stem != "__init__"), "api"])  # a api é um pacote


def _arvores(modulo: str) -> list[tuple[ast.Module, int]]:
    """A árvore de um módulo e o nível do import que chega ao pacote (``from .x`` num módulo, ``from ..x`` na api)."""
    arquivos = [PACOTE / f"{modulo}.py"] if modulo != "api" else sorted((PACOTE / "api").glob("*.py"))
    nivel = 1 if modulo != "api" else 2
    return [(ast.parse(a.read_text(encoding="utf-8")), nivel) for a in arquivos]


def importados_internos(modulo: str) -> set[str]:
    achados = set()
    for no, nivel in ((no, nivel) for arvore, nivel in _arvores(modulo) for no in ast.walk(arvore)):
        if isinstance(no, ast.ImportFrom) and no.level == nivel:
            if no.module:
                achados.add(no.module.split(".")[0])
            else:  # 'from . import plotagem'
                achados.update(a.name for a in no.names)
    return achados


def importados_externos(modulo: str) -> set[str]:
    achados = set()
    for no in (no for arvore, _nivel in _arvores(modulo) for no in ast.walk(arvore)):
        if isinstance(no, ast.Import):
            achados.update(a.name.split(".")[0] for a in no.names)
        elif isinstance(no, ast.ImportFrom) and no.level == 0 and no.module:
            achados.add(no.module.split(".")[0])
    return achados


def test_todo_modulo_tem_camada_declarada():
    assert set(modulos_do_pacote()) == set(CAMADAS), (
        "módulo novo/removido: atualize CAMADAS aqui e a tabela de docs/software-architecture.md"
    )


@pytest.mark.parametrize("modulo", sorted(CAMADAS))
def test_dependencias_so_descem_de_camada(modulo):
    for dep in importados_internos(modulo):
        assert dep in CAMADAS, f"{modulo} importa módulo desconhecido {dep}"
        assert CAMADAS[dep] < CAMADAS[modulo], (
            f"{modulo} (camada {CAMADAS[modulo]}) não pode importar {dep} (camada {CAMADAS[dep]})"
        )


def test_so_a_cli_conhece_o_logging_do_console():
    for modulo in modulos_do_pacote():
        if modulo not in MODULOS_CLI:
            assert "registro" not in importados_internos(modulo), f"{modulo}: só cli_* configuram o logging"


def test_nenhuma_cli_e_importada_por_outro_modulo():
    """Só a porta de entrada (cli_principal) escolhe e importa as CLIs, e só dentro das funções (sob demanda)."""
    for modulo in modulos_do_pacote():
        if modulo != "cli_principal":
            assert not (importados_internos(modulo) & MODULOS_CLI), f"{modulo} importa uma CLI"
    topo = ast.parse((PACOTE / "cli_principal.py").read_text(encoding="utf-8")).body
    assert not any(isinstance(n, ast.ImportFrom) and n.level == 1 and n.module in MODULOS_CLI for n in topo)


def test_scipy_so_e_importado_dentro_das_funcoes():
    """Importar o pacote não carrega o SciPy (~2 s): cada função importa a parte que usa, quando é chamada. Assim
    `adc_tool.py --help`, `info`, a conversão e o HDF5 não pagam por uma análise espectral que não pedem."""
    for modulo in modulos_do_pacote():
        for no in (no for arvore, _nivel in _arvores(modulo) for no in arvore.body):
            if isinstance(no, ast.Import):
                assert not any(a.name.split(".")[0] == "scipy" for a in no.names), f"{modulo}: import scipy no topo"
            elif isinstance(no, ast.ImportFrom) and no.level == 0 and no.module:
                assert no.module.split(".")[0] != "scipy", f"{modulo}:{no.lineno}: from {no.module} import no topo"


@pytest.mark.parametrize("modulo", sorted(set(CAMADAS) - {"registro"}))
def test_biblioteca_nao_imprime_nem_encerra_o_processo(modulo):
    for no in (no for arvore, _nivel in _arvores(modulo) for no in ast.walk(arvore)):
        if isinstance(no, ast.Call) and isinstance(no.func, ast.Name) and no.func.id == "print":
            pytest.fail(f"{modulo}:{no.lineno}: print() -- use logging (ver registro.py)")
        if isinstance(no, ast.Raise) and no.exc is not None:
            alvo = no.exc.func if isinstance(no.exc, ast.Call) else no.exc
            if isinstance(alvo, ast.Name) and alvo.id == "SystemExit":
                pytest.fail(f"{modulo}:{no.lineno}: raise SystemExit -- levante ErroSHAN (ver erros.py)")
        if (
            isinstance(no, ast.Attribute)
            and isinstance(no.value, ast.Name)
            and no.value.id == "sys"
            and no.attr == "exit"
        ):
            pytest.fail(f"{modulo}:{no.lineno}: sys.exit -- levante ErroSHAN (ver erros.py)")


def test_dependencias_pesadas_ficam_confinadas():
    com_matplotlib = {m for m in modulos_do_pacote() if "matplotlib" in importados_externos(m)}
    assert com_matplotlib == {"plotagem", "escrita_perfil"}, com_matplotlib
    # escrita_perfil só importa matplotlib DENTRO de gerar_grafico (uso de --plot), nunca no topo
    topo = ast.parse((PACOTE / "escrita_perfil.py").read_text(encoding="utf-8")).body
    assert not any(isinstance(n, (ast.Import, ast.ImportFrom)) and "matplotlib" in ast.dump(n) for n in topo)
    assert {m for m in modulos_do_pacote() if "h5py" in importados_externos(m)} == {"hdf5"}
    assert {m for m in modulos_do_pacote() if "rich" in importados_externos(m)} == {"cli_compactar"}
    topo = ast.parse((PACOTE / "hdf5.py").read_text(encoding="utf-8")).body
    assert not any(isinstance(n, (ast.Import, ast.ImportFrom)) and "h5py" in ast.dump(n) for n in topo)


QT = {"PySide6", "shiboken6", "PyQt6", "PyQt5", "PySide2", "pyqtgraph"}


def test_o_motor_nao_importa_o_qt():
    """A interface gráfica (``src/sh_analyzer_gui``) chama o motor; o motor nunca depende do Qt
    (docs/gui-plan.md, seção 4). Assim a CLI, a CI e a BeagleBone não precisam do Qt instalado."""
    for modulo in modulos_do_pacote():
        assert not (importados_externos(modulo) & QT), f"{modulo} importa o Qt: a interface mora em sh_analyzer_gui"


GUI = FONTES / "sh_analyzer_gui"


def _imports_de(arquivo: Path) -> list[ast.Import | ast.ImportFrom]:
    return [
        n
        for n in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8")))
        if isinstance(n, (ast.Import, ast.ImportFrom))
    ]


def test_a_camada_de_dados_da_interface_nao_importa_o_qt():
    """``sh_analyzer_gui.dados`` (a pirâmide, a consulta, o cache) roda e se testa sem o Qt e sem o resto da
    interface (docs/gui-plan.md, seção 8.1): nem o PySide6 nem um módulo de fora da própria camada."""
    arquivos = sorted((GUI / "dados").glob("*.py"))
    assert arquivos
    for arquivo in arquivos:
        for no in _imports_de(arquivo):
            nomes = [a.name for a in no.names] if isinstance(no, ast.Import) else [no.module or ""]
            for nome in nomes:
                if isinstance(no, ast.ImportFrom) and no.level > 0:
                    assert no.level == 1, f"{arquivo.name}:{no.lineno}: import relativo para fora de dados/"
                    continue
                raiz = nome.split(".")[0]
                assert raiz not in QT, f"{arquivo.name}:{no.lineno}: importa o Qt ({nome})"
                assert raiz != "sh_analyzer_gui" or nome.startswith("sh_analyzer_gui.dados"), (
                    f"{arquivo.name}:{no.lineno}: importa a interface ({nome})"
                )


def test_tokens_e_contas_de_cor_nao_importam_o_qt():
    """``tema/tokens.py`` e ``tema/cores.py`` são dados e contas: o ``tests/dados/test_tema.py`` e o
    ``scripts/benchmarks/paleta_cores.py`` os usam sem o Qt instalado."""
    for arquivo in (GUI / "tema" / "tokens.py", GUI / "tema" / "cores.py", GUI / "tema" / "fontes_embutidas.py"):
        for no in _imports_de(arquivo):
            nomes = [a.name for a in no.names] if isinstance(no, ast.Import) else [no.module or ""]
            for nome in nomes:
                assert nome.split(".")[0] not in QT, f"{arquivo.name}:{no.lineno}: importa o Qt ({nome})"


def test_sh_placa_nao_importa_o_qt_nem_a_interface():
    """``sh_placa`` (a BeagleBone vista do computador) roda sem interface: a GUI o usa, uma CLI também poderia."""
    for arquivo in sorted((FONTES / "sh_placa").glob("*.py")):
        for no in _imports_de(arquivo):
            if isinstance(no, ast.ImportFrom) and no.level > 0:
                continue
            nomes = [a.name for a in no.names] if isinstance(no, ast.Import) else [no.module or ""]
            for nome in nomes:
                raiz = nome.split(".")[0]
                assert raiz not in QT and raiz != "sh_analyzer_gui", f"{arquivo.name}:{no.lineno}: importa {nome}"


REDE_DA_PLACA = {"asyncssh", "zeroconf", "serial", "keyring"}
SO_COM_A_PLACA = REDE_DA_PLACA | {"pyte", "wcwidth"}
"""O que a janela só carrega quando a Aquisição precisa: a rede da placa e o emulador do terminal (a primeira aba)."""


def test_a_rede_da_placa_fica_no_sh_placa():
    """O extra ``placa`` (o SSH, o mDNS, a porta serial e o cofre de senhas) só é importado pelo ``sh_placa``: o motor
    roda sem ele, e a interface fala com a placa pela ponte (``servicos/placa.py``), nunca pelo asyncssh direto."""
    for arquivo in sorted([*PACOTE.rglob("*.py"), *GUI.rglob("*.py")]):
        for no in _imports_de(arquivo):
            if isinstance(no, ast.ImportFrom) and no.level > 0:
                continue
            nomes = [a.name for a in no.names] if isinstance(no, ast.Import) else [no.module or ""]
            for nome in nomes:
                assert nome.split(".")[0] not in REDE_DA_PLACA, (
                    f"{arquivo.relative_to(FONTES)}:{no.lineno}: importa {nome} (a rede da placa mora no sh_placa)"
                )


def test_a_janela_abre_sem_carregar_a_rede_da_placa():
    """Conferido num processo novo: importar a janela não traz o asyncssh, o zeroconf, o pyserial nem o keyring
    (~0,7 s ao todo), nem o pyte do terminal (~0,1 s). A Aquisição os carrega no laço da placa, na primeira busca ou
    conexão (``servicos/conexao_da_placa.py``), e o terminal, na primeira aba; quem só analisa não paga por eles."""
    pytest.importorskip("PySide6")
    codigo = (
        "import sys, sh_analyzer_gui.janela\n"
        f"print(sorted(k for k in sys.modules if k.split('.')[0] in {sorted(SO_COM_A_PLACA)!r}))"
    )
    saida = subprocess.run(
        [sys.executable, "-c", codigo],
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "PYTHONPATH": str(FONTES), "QT_QPA_PLATFORM": "offscreen"},
    )
    assert saida.stdout.strip() == "[]", saida.stdout + saida.stderr


SEM_O_EXTRA_PLACA = (
    "agente",
    "capturas_simuladas",
    "cenarios",
    "destino",
    "diagnostico",
    "estado",
    "simulador",
    "versao",
)
"""Os módulos do ``sh_placa`` que os testes do agente e do diagnóstico usam sem o extra ``placa`` (o job ``testes``
da CI): a placa simulada sem o SSH (o servidor dela, ``servidor_do_simulador``, precisa do asyncssh)."""


def test_o_simulador_e_o_diagnostico_sem_o_extra_placa():
    """Conferido num processo novo, com a rede da placa bloqueada (o ``import`` dela falha, como sem o extra)."""
    codigo = (
        "import sys\n"
        f"for nome in {sorted(REDE_DA_PLACA)!r}: sys.modules[nome] = None\n"
        f"for nome in {SEM_O_EXTRA_PLACA!r}: __import__('sh_placa.' + nome)\n"
    )
    saida = subprocess.run(
        [sys.executable, "-c", codigo],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(FONTES)},
        check=False,
    )
    assert saida.returncode == 0, saida.stderr


def test_a_interface_so_fala_com_o_motor_pela_api():
    """``sh_analyzer_gui`` importa do motor só ``supraharmonicos.api`` (docs/gui-plan.md, 8.1): o resto do motor
    pode mudar sem quebrar a interface, e a paridade com a CLI fica num lugar só (``tests/motor/test_api.py``)."""
    for arquivo in sorted(GUI.rglob("*.py")):
        for no in _imports_de(arquivo):
            nomes = [a.name for a in no.names] if isinstance(no, ast.Import) else [no.module or ""]
            if isinstance(no, ast.ImportFrom) and no.level > 0:
                continue
            for nome in nomes:
                if nome.split(".")[0] == "supraharmonicos":
                    assert nome == "supraharmonicos.api", (
                        f"{arquivo.relative_to(FONTES)}:{no.lineno}: importa {nome}; use supraharmonicos.api"
                    )


def test_importar_a_camada_de_dados_nao_carrega_o_qt():
    """A mesma regra, conferida de verdade: num processo novo, importar a camada não traz o PySide6."""
    codigo = (
        "import sys, importlib, pkgutil, sh_analyzer_gui.dados as d\n"
        "for m in pkgutil.iter_modules(d.__path__): importlib.import_module('sh_analyzer_gui.dados.' + m.name)\n"
        f"print(sorted(k for k in sys.modules if k.split('.')[0] in {sorted(QT)!r}))"
    )
    saida = subprocess.run(
        [sys.executable, "-c", codigo],
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "PYTHONPATH": str(FONTES)},
    )
    assert saida.stdout.strip() == "[]", saida.stdout + saida.stderr


def test_plotagem_so_e_importada_pelo_modo_de_plotagem_de_forma_tardia():
    for modulo in modulos_do_pacote():
        if modulo == "modos":
            topo = ast.parse((PACOTE / "modos.py").read_text(encoding="utf-8")).body
            assert not any(
                isinstance(n, ast.ImportFrom) and any(a.name == "plotagem" for a in n.names) for n in topo
            ), "modos deve importar plotagem dentro de executar_plotagem (quem converte não paga o matplotlib)"
        else:
            assert "plotagem" not in importados_internos(modulo)


@pytest.mark.parametrize(
    "entrada", ["adc_tool.py", "gerar_perfil_sonda.py", "medir_captura.py", "compactar_amostras.py", "medir_fase.py"]
)
def test_entradas_em_scripts_sao_finas(entrada):
    texto = (FONTES.parent / "scripts" / entrada).read_text(encoding="utf-8")
    codigo = [type(no).__name__ for no in ast.parse(texto).body if not isinstance(no, ast.Expr)]  # tira o docstring
    assert len(texto.splitlines()) < 45
    assert codigo == ["Import", "ImportFrom", "ImportFrom", "If"], (
        "a lógica mora em src/supraharmonicos; a entrada só chama main()"
    )
    assert 'parents[1] / "src"' in texto  # roda do repositório, sem instalar nada
    assert "SystemExit(main())" in texto and "from supraharmonicos." in texto


def test_os_pacotes_moram_em_src():
    """EST-08: em ``scripts/`` ficam só as entradas, os benchmarks e os perfis das sondas."""
    scripts = FONTES.parent / "scripts"
    assert {p.parent.name for p in FONTES.glob("*/__init__.py")} == {"supraharmonicos", "sh_placa", "sh_analyzer_gui"}
    assert [p for p in scripts.glob("*/__init__.py") if p.parent.name != "benchmarks"] == []


def test_a_api_em_modulos_e_o_que_e_publico():
    """EST-06: a fachada é um pacote de módulos de até 400 linhas, sem ciclo entre eles, e o ``__all__`` é exatamente o
    que ela oferece: nenhum nome público fica fora dele, e nada do que a interface e a placa usam também."""
    from supraharmonicos import api

    pasta = PACOTE / "api"
    vizinhos: dict[str, set[str]] = {}
    definidos: set[str] = set()
    for arquivo in sorted(pasta.glob("*.py")):
        texto = arquivo.read_text(encoding="utf-8")
        assert len(texto.splitlines()) <= 400, f"{arquivo.name} passou das 400 linhas: divida-o"
        if arquivo.stem == "__init__":
            continue
        arvore = ast.parse(texto)
        assert arquivo.stem.startswith("_"), "os módulos da api são de dentro dela: o nome começa com _"
        vizinhos[arquivo.stem] = {
            no.module for no in ast.walk(arvore) if isinstance(no, ast.ImportFrom) and no.level == 1 and no.module
        }
        for no in arvore.body:
            alvos = no.targets if isinstance(no, ast.Assign) else [no.target] if isinstance(no, ast.AnnAssign) else []
            definidos |= {a.id for a in alvos if isinstance(a, ast.Name)}
            definidos |= {no.name} if isinstance(no, ast.FunctionDef | ast.ClassDef) else set()
    while vizinhos:  # tira os que não dependem de mais ninguém; se sobra algum, há um ciclo
        soltos = {m for m, deps in vizinhos.items() if not deps & vizinhos.keys()}
        assert soltos, f"ciclo entre {sorted(vizinhos)}"
        vizinhos = {m: deps for m, deps in vizinhos.items() if m not in soltos}

    publicos = set(api.__all__)
    assert list(api.__all__) == sorted(publicos), "o __all__ em ordem e sem repetição"
    assert {n for n in definidos if not n.startswith("_")} <= publicos
    assert all(hasattr(api, nome) for nome in publicos)
    usados = {
        no.attr
        for pacote in ("sh_analyzer_gui", "sh_placa")
        for arquivo in (FONTES / pacote).rglob("*.py")
        for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8")))
        if isinstance(no, ast.Attribute) and isinstance(no.value, ast.Name) and no.value.id == "api"
    }
    assert len(usados) > 60 and usados <= publicos, sorted(usados - publicos)


def test_medir_captura_nao_depende_dos_modos_do_adc_tool():
    """P3: a correção de sonda mora em ``contexto``; o ``medir_captura`` não arrasta os modos do ``adc_tool``."""
    assert "modos" not in importados_internos("cli_medir_captura")
    assert "aplicar_correcao_sondas" in (PACOTE / "contexto.py").read_text(encoding="utf-8")


def test_as_partes_da_janela_nao_se_importam():
    """EST-01: a JanelaPrincipal compõe as partes (os mixins de sh_analyzer_gui/partes_da_janela/); uma parte não
    importa outra parte nem a janela, para não voltarem a se emaranhar (o que uma usa da outra chega por ``self``).
    Só as constantes são de todas. O import de dentro do ``if TYPE_CHECKING:`` é só para os tipos: não roda."""
    pasta = Path(__file__).resolve().parent.parent / "src" / "sh_analyzer_gui" / "partes_da_janela"
    partes = {p.stem for p in pasta.glob("*.py")} - {"__init__", "constantes"}
    assert len(partes) >= 6, partes
    for parte in sorted(partes):
        arvore = ast.parse((pasta / f"{parte}.py").read_text(encoding="utf-8"))
        so_tipos = {id(no) for bloco in arvore.body if _so_para_os_tipos(bloco) for no in ast.walk(bloco)}
        for no in ast.walk(arvore):
            if not isinstance(no, ast.ImportFrom) or id(no) in so_tipos:
                continue
            modulo = no.module or ""
            alvo = modulo.split(".")[0] if no.level == 1 else ""
            assert alvo not in partes, f"{parte} importa a parte {alvo}"
            assert not (no.level == 2 and modulo == "janela"), f"{parte} importa a janela"
            assert "sh_analyzer_gui.janela" != modulo, f"{parte} importa a janela"
            if no.level == 1 and not modulo:
                nomes = {a.name for a in no.names}
                assert not nomes & partes, f"{parte} importa {nomes & partes}"


def _so_para_os_tipos(no: ast.stmt) -> bool:
    return isinstance(no, ast.If) and isinstance(no.test, ast.Name) and no.test.id == "TYPE_CHECKING"


@pytest.mark.parametrize(
    ("pasta", "classe"),
    [
        ("partes_da_janela", "JanelaPrincipal"),
        ("areas/analise/partes_do_tempo", "VistaDeTempo"),
        ("areas/analise/partes_do_espectro", "VistaDeEspectro"),
    ],
)
def test_os_metodos_das_partes_dizem_de_que_classe_e_o_self(pasta, classe):
    """Sem o ``self: JanelaPrincipal`` (ou a vista) num método de uma parte, o pyright não sabe o que é cada ``self.x``
    dela: não acusa o nome errado, e o editor não acha os usos de um atributo da janela dentro das partes."""
    metodos = [
        (arquivo.stem, metodo)
        for arquivo in sorted((FONTES / "sh_analyzer_gui" / pasta).glob("*.py"))
        for parte in ast.parse(arquivo.read_text(encoding="utf-8")).body
        if isinstance(parte, ast.ClassDef)
        and parte.name.endswith(classe.replace("Principal", "").removeprefix("Vista"))
        for metodo in parte.body
        if isinstance(metodo, ast.FunctionDef) and metodo.args.args and metodo.args.args[0].arg == "self"
    ]
    assert len(metodos) >= 50
    sem = [f"{a}.{m.name}" for a, m in metodos if getattr(m.args.args[0].annotation, "id", None) != classe]
    assert not sem, f"falta o self: {classe} em {sem}"


def test_a_area_das_figuras_abre_sem_carregar_o_matplotlib():
    """EST-04: conferido num processo novo, importar a área das Figuras (e com ela o desenho das figuras, o pgfplots,
    o pacote reproduzível e o mapa da página) não carrega o Matplotlib (~0,6 s da partida): ele entra no primeiro
    desenho, dentro das funções que o usam."""
    pytest.importorskip("PySide6")
    codigo = (
        "import sys, sh_analyzer_gui.areas.figuras.area\n"
        "print(sorted(k for k in sys.modules if k.split('.')[0] == 'matplotlib'))"
    )
    saida = subprocess.run(
        [sys.executable, "-c", codigo],
        capture_output=True,
        text=True,
        check=True,
        env={**os.environ, "PYTHONPATH": str(FONTES), "QT_QPA_PLATFORM": "offscreen"},
    )
    assert saida.stdout.strip() == "[]", saida.stdout + saida.stderr


def test_nenhum_desenhista_das_figuras_passa_de_400_linhas():
    """EST-04: o desenho das figuras em partes (dados/desenho/) e a página (dados/desenho_da_figura.py)."""
    pasta = FONTES / "sh_analyzer_gui" / "dados"
    for arquivo in [pasta / "desenho_da_figura.py", *sorted((pasta / "desenho").glob("*.py"))]:
        assert len(arquivo.read_text(encoding="utf-8").splitlines()) <= 400, arquivo.name


def test_nenhuma_conta_em_float32():
    """DES-03: float64 em tudo que sai de uma conta (o motor, os caches, as exportações e a tela). O float32 só entra na
    leitura do que é dos outros: o ``.dat`` float32 do COMTRADE, convertido ao ler."""
    de_fora = {"supraharmonicos/importacao.py"}
    nomes = {"float32", "single", "half", "float16", "complex64", "csingle"}
    textos = {"float32", "<f4", "f4", ">f4", "float16", "complex64"}
    achados = []
    for pacote in ("supraharmonicos", "sh_analyzer_gui", "sh_placa"):
        for caminho in sorted((FONTES / pacote).rglob("*.py")):
            onde = caminho.relative_to(FONTES).as_posix()
            if onde in de_fora:
                continue
            for no in ast.walk(ast.parse(caminho.read_text(encoding="utf-8"))):
                if (isinstance(no, ast.Attribute) and no.attr in nomes) or (
                    isinstance(no, ast.Constant) and isinstance(no.value, str) and no.value in textos
                ):
                    achados.append(f"{onde}:{no.lineno}")
    assert not achados, f"contas em float32: {achados}"


def test_nada_usa_o_imagemath_do_pillow():
    """A exceção da auditoria (o ``EXCECOES_DA_AUDITORIA`` do ``scripts/ci.sh``: a CVE-2026-137940 do Pillow) só vale porque
    ninguém aqui o usa. Tirada a exceção, tire este teste."""
    raiz = PACOTE.parents[1]
    assert "GHSA-rr9w-vmjp-9cg9" in (raiz / "scripts" / "ci.sh").read_text(encoding="utf-8")
    usam = [
        str(arquivo.relative_to(raiz))
        for pasta in ("src", "scripts", "empacotamento", "manual", "firmware")
        for arquivo in (raiz / pasta).rglob("*.py")
        if "ImageMath" in arquivo.read_text(encoding="utf-8")
    ]
    assert usam == []
