"""A primeira abertura de outra versão (CAC-01 do docs/plan-v1.5.md): o cache das de antes sai, em segundo plano, uma vez."""

import pytest

pytest.importorskip("PySide6")
pytest.importorskip("pytestqt")

from sh_analyzer_gui import preferencias  # noqa: E402
from sh_analyzer_gui.configuracao import ler_texto  # noqa: E402
from sh_analyzer_gui.dados import selo  # noqa: E402
from sh_analyzer_gui.servicos import faxina, redefinir  # noqa: E402
from sh_analyzer_gui.servicos.tarefas import GerenciadorDeTarefas  # noqa: E402


@pytest.fixture
def cache(qapp, config_limpa, tmp_path, monkeypatch):
    monkeypatch.setattr(redefinir, "bases_do_cache", lambda: {preferencias.pasta("cache")})
    preferencias.mudar_pasta("cache", tmp_path / "cache")
    return tmp_path / "cache"


def test_a_primeira_abertura_apaga_o_cache_das_versoes_de_antes(cache, qtbot):
    antiga, atual = cache / "piramides" / "crc-c0-f1-64x8.shpir", cache / "piramides" / f"{selo.selo()}-crc-c0.shpir"
    antiga.parent.mkdir(parents=True)
    antiga.write_bytes(b"antiga")
    atual.write_bytes(b"atual")
    tarefas = GerenciadorDeTarefas()
    assert faxina.na_partida(tarefas)
    qtbot.waitUntil(lambda: bool(ler_texto(faxina.CHAVE_DOS_SELOS, "")), timeout=10_000)
    assert not antiga.exists() and atual.read_bytes() == b"atual"
    assert not faxina.na_partida(tarefas)  # a segunda abertura não procura nada


def test_apagar_os_dados_leva_cada_pasta_do_cache(cache, monkeypatch, tmp_path):
    """A das demonstrações ficava para trás (v1.4.7): a lista do "Apagar os dados" é a mesma da faxina."""
    from sh_analyzer_gui.componentes.primeiros_passos import gerar_exemplo
    from sh_analyzer_gui.dados import demonstracoes, miniatura

    monkeypatch.setattr(redefinir, "_pasta_temporaria", lambda: tmp_path / "nenhuma")
    gerar_exemplo(preferencias.pasta("cache"))
    demo = min(map(demonstracoes.demonstracao, demonstracoes.TITULOS), key=lambda d: len(d.capturas))
    demonstracoes.gerar(demo, preferencias.pasta("cache"), versao="1")
    miniatura.guardar(preferencias.pasta("cache"), tmp_path / "p.shproj", miniatura.Miniatura(1, []))
    for nome in preferencias.CACHES:
        preferencias.pasta_do_cache(nome).mkdir(parents=True, exist_ok=True)
    criadas = {p for p in cache.iterdir() if p.is_dir()}
    assert len(criadas) >= 6 and criadas <= {alvo.caminho for alvo in redefinir.alvos()}
