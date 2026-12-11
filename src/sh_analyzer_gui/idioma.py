"""O idioma da interface (docs/gui-plano-v1.1.md, F.1): o português do Brasil (o da escrita do código) ou o inglês,
escolhido nas Configurações ("o do sistema" é o padrão) e aplicado ao abrir.

* **Os textos** passam pelo ``tr`` do Qt (``self.tr``, ``QCoreApplication.translate`` e o ``traduzir`` da Aquisição).
  O :class:`TradutorDoDicionario` responde por eles a partir de um dicionário ``português → inglês``
  (``recursos/traducoes/en.json``), sem o contexto: o mesmo texto tem a mesma tradução em toda a janela, e o
  ``lupdate`` (que não vê o ``traduzir``) fica dispensado. :func:`t` é a mesma tradução fora do Qt.
* **O pseudo-idioma** (``"pseudo"``, só para os testes e para quem revisa): cada texto traduzido vira
  ``[texto ~~~]``, 30 % mais longo. O texto que aparece na janela sem os colchetes não passa pela tradução; o que
  corta, não cabe.
* **Os números** seguem o separador decimal das Configurações, e as figuras têm o idioma delas.
"""

from __future__ import annotations

import ast
import json
import os
import sys
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QLocale, QTranslator

from .configuracao import gravar, ler_texto

CHAVE_DO_IDIOMA = "interface/idioma"
IDIOMAS = {"sistema": "O do sistema", "pt-BR": "Português (Brasil)", "en": "English"}
"""As escolhas das Configurações (o nome de cada idioma no próprio idioma)."""
PSEUDO = "pseudo"
_tradutor: TradutorDoDicionario | None = None
_dicionario: dict[str, str] = {}


def pasta_das_traducoes() -> Path:
    base = getattr(sys, "_MEIPASS", None)
    if base is not None:
        return Path(base) / "sh_analyzer_gui" / "recursos" / "traducoes"
    return Path(__file__).resolve().parent / "recursos" / "traducoes"


@lru_cache(maxsize=4)
def dicionario(idioma: str) -> dict[str, str]:
    """O dicionário ``português → idioma`` (vazio para o português e para um idioma sem arquivo)."""
    caminho = pasta_das_traducoes() / f"{idioma}.json"
    if idioma == "pt-BR" or not caminho.is_file():
        return {}
    with caminho.open(encoding="utf-8") as f:
        return {k: v for k, v in json.load(f).items() if isinstance(v, str) and v}


VARIAVEL_DO_IDIOMA = "SH_ANALYZER_IDIOMA"
"""Passa por cima da escolha salva (os testes fixam o português; quem revisa usa o ``pseudo``)."""


def idioma_salvo() -> str:
    escolha = os.environ.get(VARIAVEL_DO_IDIOMA) or ler_texto(CHAVE_DO_IDIOMA, "sistema")
    return escolha if escolha in IDIOMAS or escolha == PSEUDO else "sistema"


def escolha_gravada() -> str:
    """A escolha das Configurações, sem a variável de ambiente."""
    escolha = ler_texto(CHAVE_DO_IDIOMA, "sistema")
    return escolha if escolha in IDIOMAS else "sistema"


def muda_ao_reabrir() -> bool:
    """O idioma que a interface teria ao reabrir não é o de agora (o "Reabrir agora" das Configurações)."""
    return idioma_efetivo() != idioma_atual()


def mudar_idioma(escolha: str) -> None:
    """Grava a escolha (vale ao reabrir o aplicativo: os textos já montados não mudam sozinhos)."""
    if escolha not in IDIOMAS and escolha != PSEUDO:
        raise ValueError(f"idioma desconhecido: {escolha!r}")
    gravar(CHAVE_DO_IDIOMA, escolha)


def idioma_efetivo(escolha: str | None = None) -> str:
    """O idioma que a interface usa: o escolhido ou, com "o do sistema", o português num sistema em português e o
    inglês nos outros."""
    escolha = escolha or idioma_salvo()
    if escolha != "sistema":
        return escolha
    return "pt-BR" if QLocale.system().name().lower().startswith("pt") else "en"


VARIAVEL_DA_COLETA = "SH_ANALYZER_TEXTOS_FALTANDO"
"""Uma pasta: o aplicativo (e os testes) seguem em português, e cada processo grava nela, ao sair, os textos pedidos
à tradução que o dicionário do inglês não tem (os que o código passa ao ``tr`` numa variável, que a varredura de
:func:`textos_do_codigo` não vê). É assim que o dicionário se completa: a suíte da interface inteira com ela."""


class TradutorDoDicionario(QTranslator):
    """O tradutor do Qt que responde pelo dicionário (ver o começo do arquivo). Sem a tradução, devolve ``None`` (o
    ``QString`` nulo) e o Qt usa o texto original: um ``""`` seria uma tradução vazia, e o texto sumiria da janela. Na
    coleta (:data:`VARIAVEL_DA_COLETA`), não traduz nada e anota o que falta."""

    def __init__(self, idioma: str, parent=None, faltando: set[str] | None = None):
        super().__init__(parent)
        self.idioma = idioma
        self._dicionario = {} if idioma == PSEUDO else dicionario(idioma)
        self.faltando = faltando

    def isEmpty(self) -> bool:
        return False

    def translate(self, contexto, texto, desambiguacao=None, n=-1) -> str | None:
        if not texto:
            return None
        if self.faltando is not None:
            if texto not in self._dicionario:
                self.faltando.add(texto)
            return None
        if self.idioma == PSEUDO:
            return f"[{texto}{'~' * max(1, len(texto) * 3 // 10)}]"
        return self._dicionario.get(texto)


def _ligar_a_coleta(app: QCoreApplication, pasta: str) -> None:
    import atexit

    faltando: set[str] = set()

    def gravar_ao_sair():
        if faltando:
            destino = Path(pasta) / f"faltando-{os.getpid()}.jsonl"
            with destino.open("a", encoding="utf-8") as f:
                for texto in sorted(faltando):
                    f.write(json.dumps(texto, ensure_ascii=False) + "\n")

    global _tradutor
    _tradutor = TradutorDoDicionario("en", app, faltando=faltando)
    app.installTranslator(_tradutor)
    atexit.register(gravar_ao_sair)


def instalar(app: QCoreApplication | None = None, escolha: str | None = None) -> str:
    """Põe o tradutor do idioma na aplicação (troca o de antes) e devolve o idioma efetivo."""
    global _tradutor, _dicionario
    app = app or QCoreApplication.instance()
    if os.environ.get(VARIAVEL_DA_COLETA) and app is not None:
        if _tradutor is None or _tradutor.faltando is None:
            _ligar_a_coleta(app, os.environ[VARIAVEL_DA_COLETA])
        return "pt-BR"
    idioma = idioma_efetivo(escolha)
    if _tradutor is not None and app is not None:
        app.removeTranslator(_tradutor)
        _tradutor = None
    _dicionario = {} if idioma in ("pt-BR", PSEUDO) else dicionario(idioma)
    if app is not None and idioma != "pt-BR":
        _tradutor = TradutorDoDicionario(idioma, app)
        app.installTranslator(_tradutor)
    return idioma


def idioma_atual() -> str:
    return _tradutor.idioma if _tradutor is not None and _tradutor.faltando is None else "pt-BR"


def t(texto: str) -> str:
    """A tradução de um texto fora do Qt (as mensagens do ``sh_placa`` e dos dados), no idioma instalado."""
    if _tradutor is not None and (_tradutor.idioma == PSEUDO or _tradutor.faltando is not None):
        return _tradutor.translate("", texto) or texto
    return _dicionario.get(texto, texto)


def N_(texto: str) -> str:
    """Marca um texto constante (um nome numa tupla, um rótulo num dicionário) para a varredura de
    :func:`textos_do_codigo`, sem traduzi-lo: quem o mostra passa ele por :func:`t` (ou pelo ``tr``) na hora."""
    return texto


FUNCOES_DE_TRADUCAO = ("tr", "_tr", "traduzir", "translate", "t", "_t", "N_")

FRASES_DO_MOTOR = ("supraharmonicos/api/_descricao.py", "supraharmonicos/cabecalho.py")
"""Os arquivos do motor com frases que a interface mostra e traduz (o ``traduzir`` do ``api.descrever_cabecalho`` e
das descrições do cabeçalho): a varredura de :func:`textos_do_codigo` os lê também."""


def _literais(argumento) -> list[str]:
    """O texto de um argumento: a constante, ou as duas de um ``"a" if x else "b"``."""
    if isinstance(argumento, ast.IfExp):
        return _literais(argumento.body) + _literais(argumento.orelse)
    if isinstance(argumento, ast.Constant) and isinstance(argumento.value, str) and argumento.value:
        return [argumento.value]
    return []


def textos_do_codigo(raiz: Path | None = None) -> dict[str, list[str]]:
    """Os textos literais que o código passa pela tradução (o ``tr``, o ``translate`` com o contexto, o ``traduzir``,
    o ``_tr`` e o :func:`t`) ou marca com :func:`N_`, cada um com os arquivos em que aparece: o que o dicionário de
    cada idioma tem de cobrir."""
    raiz = raiz or Path(__file__).resolve().parent
    saida: dict[str, list[str]] = {}
    do_motor = [raiz.parent / nome for nome in FRASES_DO_MOTOR if (raiz.parent / nome).is_file()]
    for caminho in [*sorted(raiz.rglob("*.py")), *do_motor]:
        arvore = ast.parse(caminho.read_text(encoding="utf-8"))
        for no in ast.walk(arvore):
            if not isinstance(no, ast.Call):
                continue
            f = no.func
            nome = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else None
            if nome not in FUNCOES_DE_TRADUCAO:
                continue
            argumento = no.args[1] if nome == "translate" and len(no.args) >= 2 else (no.args[0] if no.args else None)
            for texto in _literais(argumento):
                saida.setdefault(texto, []).append(caminho.relative_to(raiz.parent).as_posix())
    return saida


__all__ = [
    "CHAVE_DO_IDIOMA",
    "IDIOMAS",
    "N_",
    "PSEUDO",
    "TradutorDoDicionario",
    "dicionario",
    "escolha_gravada",
    "idioma_atual",
    "idioma_efetivo",
    "idioma_salvo",
    "instalar",
    "muda_ao_reabrir",
    "mudar_idioma",
    "t",
    "textos_do_codigo",
]
