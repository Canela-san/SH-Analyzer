"""As mensagens de erro em três partes (UX-06): o que houve, por quê e o que fazer. Cada erro levantado pela ``api`` e pelo
``sh_placa`` diz o que fazer, na própria mensagem (um verbo: "use", "escolha", "diga", "confira"…) ou no ``o_que_fazer``."""

import ast
import re
from pathlib import Path

import pytest
from sh_placa.agente import ErroDaPlaca
from sh_placa.captura import ErroDaCaptura
from sh_placa.correcoes import ErroDoSudo
from sh_placa.erros import ErroDeAutenticacao, ErroDeConexao
from supraharmonicos.erros import ErroSHAN

RAIZ = Path(__file__).resolve().parents[1]
O_QUE_FAZER = re.compile(
    r"\b(use|usa[rm]?|escolha|diga|confira|rode|ponha|baixe|leia|conecte|veja|abra|ligue|digite|tente|feche|libere|marque|"
    r"exporte|mande|atualize|apague|reduza|aumente|corrija|grave|dê|precisa[m]?|precisava|tem de|têm de|vai de|aceita|"
    r"as que existem|o limite é|no máximo|pelo menos|até \{\}|não podem ser usados juntos)\b",
    re.IGNORECASE,
)

COM_PASSO_PADRAO = {
    c.__name__ for c in (ErroDeConexao, ErroDeAutenticacao, ErroDoSudo, ErroDaCaptura) if c.passo_padrao
}


def _texto(no: ast.AST | None) -> str:
    if isinstance(no, ast.Constant):
        return str(no.value)
    if isinstance(no, ast.JoinedStr):
        return "".join(str(v.value) if isinstance(v, ast.Constant) else "{}" for v in no.values)
    if isinstance(no, ast.BinOp):
        return _texto(no.left) + _texto(no.right)
    if isinstance(no, ast.IfExp):
        return _texto(no.body) + " " + _texto(no.orelse)
    return ""


def _levantados():
    """(onde, a mensagem, se tem o ``o_que_fazer``) de cada ``raise Erro…("…")``. Uma mensagem feita noutro lugar fica
    vazia, e não entra."""
    for pasta in ("src/supraharmonicos/api", "src/sh_placa"):
        for arquivo in sorted((RAIZ / pasta).rglob("*.py")):
            for no in ast.walk(ast.parse(arquivo.read_text(encoding="utf-8"))):
                if not (isinstance(no, ast.Raise) and isinstance(no.exc, ast.Call)):
                    continue
                funcao = no.exc.func
                nome = funcao.id if isinstance(funcao, ast.Name) else getattr(funcao, "attr", "")
                if not nome.startswith("Erro") or nome == "ErroDeUso":  # este repete as mensagens do ler_adc, em C
                    continue
                texto = _texto(no.exc.args[0] if no.exc.args else None)
                if texto:
                    explica = nome in COM_PASSO_PADRAO or any(k.arg == "o_que_fazer" for k in no.exc.keywords)
                    yield f"{arquivo.relative_to(RAIZ)}:{no.lineno}", texto, explica


def test_cada_erro_diz_o_que_fazer():
    achados = list(_levantados())
    assert len(achados) > 150
    mudos = [f"{onde}: {texto}" for onde, texto, explica in achados if not explica and not O_QUE_FAZER.search(texto)]
    assert not mudos, "erros sem o que fazer:\n" + "\n".join(mudos)


def test_a_secao_da_ajuda_existe_no_guia():
    secoes = set(re.findall(r"\{#([\w-]+)\}", (RAIZ / "docs" / "gui-guide.md").read_text(encoding="utf-8")))
    citadas = set()
    for pasta in ("src/supraharmonicos", "src/sh_placa"):
        for arquivo in (RAIZ / pasta).rglob("*.py"):
            citadas |= set(re.findall(r'ajuda(?:: str)?\s*=\s*"([\w-]+)"', arquivo.read_text(encoding="utf-8")))
    assert len(citadas) > 8 and citadas <= secoes, sorted(citadas - secoes)


@pytest.mark.parametrize("classe", [ErroSHAN, ErroDaPlaca])
def test_as_tres_partes(classe):
    e = classe("'a.bin' está vazio (0 amostras)", o_que_fazer="Confira se a cópia terminou.", ajuda="abrir")
    assert (e.mensagem, e.o_que_fazer, e.ajuda) == (
        "'a.bin' está vazio (0 amostras)",
        "Confira se a cópia terminou.",
        "abrir",
    )
    assert str(e) == "'a.bin' está vazio (0 amostras). Confira se a cópia terminou."
    assert str(classe("só isto.")) == "só isto."
