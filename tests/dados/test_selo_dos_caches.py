"""O selo do programa nos caches (CAC-01 do docs/plan-v1.5.md), sem Qt: o que outra versão calculou não é usado.

Havia um número de formato em cada cache, mudado à mão. Ele foi esquecido na v1.1.2: a correção de sonda mudou, e os traços
guardados com o erro antigo continuaram valendo até a v1.4.0."""

import json
import os
import sys

import numpy as np
import pytest
from capturas_sinteticas import FS_TOTAL_2CH, escrever_bin
from sh_analyzer_gui.dados import demonstracoes, selo
from sh_analyzer_gui.dados.cache import CacheDePiramides, chave_do_arquivo
from sh_analyzer_gui.dados.cadeia import Cadeia, Filtro
from sh_analyzer_gui.dados.materializacao import (
    CacheDeMaterializacoes,
    chave_da_materializacao,
    contexto_do_canal,
    leitor_do_canal,
)
from supraharmonicos import api

CHAVE = "0123456789abcdef" * 2  # a de uma materialização: 32 dígitos


@pytest.fixture
def versao(monkeypatch):
    """Troca a versão do programa: ``versao("b")``."""

    def trocar(nome: str) -> str:
        monkeypatch.setattr(selo, "selo", lambda: (nome * 12)[:12])
        return selo.selo()

    trocar("a")
    return trocar


@pytest.fixture
def captura(tmp_path):
    t = np.arange(40_000) / (FS_TOTAL_2CH / 2)
    x = 5 * np.sin(2 * np.pi * 60 * t) + 0.5 * np.sin(2 * np.pi * 16_000 * t)
    return api.abrir_captura(escrever_bin(tmp_path / "x.bin", [x, x / 2], versao=9))


def _outra_abertura() -> None:
    for guardado in (selo.na_abertura, selo.selo):
        guardado.cache_clear()


def test_o_selo_muda_com_o_executavel_e_com_as_fontes(tmp_path, monkeypatch):
    programa = tmp_path / "sh-analyzer-gui"
    programa.write_bytes(b"versao 1")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(programa))
    _outra_abertura()
    antes = selo.selo()
    programa.write_bytes(b"versao 1.1")
    assert selo.selo() == antes  # o selo é o de quando o programa abriu: ele não muda no meio do uso
    _outra_abertura()
    assert selo.selo() != antes and len(antes) == 12
    monkeypatch.delattr(sys, "frozen")
    _outra_abertura()

    fontes = tmp_path / "src" / "supraharmonicos"
    fontes.mkdir(parents=True)
    (fontes / "conta.py").write_text("x = 1\n")
    antes = selo.das_fontes(tmp_path / "src")
    assert selo.das_fontes(tmp_path / "src") == antes
    (fontes / "conta.py").write_text("x = 1.5\n")
    assert selo.das_fontes(tmp_path / "src") != antes


def test_o_traco_filtrado_por_outra_versao_nao_e_usado(tmp_path, captura, versao):
    canal = captura.canal(0)
    cadeia, contexto = Cadeia((Filtro("passa_altas", (2000.0,), 4),)), contexto_do_canal(canal, captura=captura)
    cache, n = CacheDeMaterializacoes(tmp_path / "materializacoes"), len(canal.amostras)

    def obter():
        chave = chave_da_materializacao("crc", 0, cadeia, contexto)
        return chave, cache.obter(chave, cadeia, leitor_do_canal(captura, 0), n, contexto)

    chave, feita = obter()
    certo = np.array(feita.amostras)
    del feita
    dados, _ = cache.caminhos(chave)
    dados.write_bytes((certo + 1000).tobytes())  # o resultado errado que a versão "a" teria deixado
    assert np.array_equal(obter()[1].amostras, certo + 1000)  # a mesma versão usa o que está lá
    versao("b")
    outra, refeita = obter()
    assert outra != chave and np.array_equal(refeita.amostras, certo)


def test_a_piramide_de_outra_versao_nao_e_usada(tmp_path, captura, versao):
    cache = CacheDePiramides(tmp_path / "piramides")
    chave = chave_do_arquivo(captura.caminho, captura.cabecalho.crc32_amostras)
    cache.obter(chave, captura.amostras, 2)
    assert cache.abrir(chave, 0, 40_000, np.dtype("<u2")) is not None
    versao("b")
    assert cache.abrir(chave, 0, 40_000, np.dtype("<u2")) is None


def test_o_arquivo_gerado_e_refeito_no_mesmo_lugar(tmp_path, versao):
    """O exemplo e as demonstrações: uma vez por versão, sem mudar de nome (um projeto salvo aponta para ele), e trocado de
    uma vez: quem tem o antigo aberto continua com ele inteiro."""
    feitos = []

    def gravar(caminho):
        assert caminho.name == "exemplo.bin"  # o cabeçalho guarda o nome do arquivo
        feitos.append(caminho)
        caminho.write_bytes(f"o {len(feitos)}º".encode())

    alvo = tmp_path / "exemplos" / "exemplo.bin"
    assert selo.gerado(alvo, gravar) == alvo and selo.gerado(alvo, gravar) == alvo
    assert len(feitos) == 1
    aberto = np.memmap(alvo, dtype=np.uint8, mode="r")
    antes = bytes(aberto)
    versao("b")
    if sys.platform == "win32":  # um arquivo mapeado não se troca: fica o antigo, e a próxima vez tenta de novo
        assert selo.gerado(alvo, gravar) == alvo and alvo.read_bytes() == antes
        return
    assert selo.gerado(alvo, gravar) == alvo and alvo.read_bytes() == "o 2º".encode()
    assert bytes(aberto) == antes and sorted(p.name for p in alvo.parent.iterdir()) == [
        "exemplo.bin",
        "exemplo.bin.selo",
    ]


def test_as_demonstracoes_sao_refeitas(tmp_path, versao):
    demo = min(map(demonstracoes.demonstracao, demonstracoes.TITULOS), key=lambda d: len(d.capturas))
    (primeiro, *_) = demonstracoes.gerar(demo, tmp_path, versao="1")
    marca = primeiro.stat().st_mtime_ns
    assert demonstracoes.gerar(demo, tmp_path, versao="1")[0].stat().st_mtime_ns == marca
    versao("b")
    assert demonstracoes.gerar(demo, tmp_path, versao="2")[0].stat().st_mtime_ns != marca


def test_a_faxina_tira_so_o_que_outra_versao_deixou(tmp_path, versao):
    atual = selo.selo()
    fica = [
        f"piramides/{atual}-crc-c0-f1-64x8.shpir",
        f"materializacoes/{atual}-{CHAVE}.f64",
        f"matplotlib/{atual}-00aabbcc/fontlist.json",
        f"materializacoes/bbbbbbbbbbbb-{CHAVE}.f64",  # a outra instalação deste computador
        "pacotes/captura/x.bin",
        "miniaturas/0123.json",
        "exemplos/exemplo-rede-60Hz.bin",
        "demonstracoes/vazamento-0123/x.h5",
        # A pasta do cache pode ser uma que já tinha outras coisas, com os mesmos nomes: o que não é do programa fica.
        "piramides/gize.jpg",
        "piramides/fotos/gize.jpg",
        "materializacoes/dados.f64",
        "materializacoes/notas.txt",
        "matplotlib/setup.py",
        "matplotlib/lib/figure.py",
        "matplotlib/galleries_01/a.py",
    ]
    sai = [
        "piramides/crc-c0-f1-64x8.shpir",  # de antes do selo
        "piramides/cccccccccccc-crc-c0-f1-64x8.shpir",
        "piramides/cccccccccccc-crc-c0-f1-64x8.shpir.x1y2.tmp",  # uma que ficou pela metade
        f"materializacoes/{CHAVE}.f64",
        f"materializacoes/{CHAVE}.f32",
        f"materializacoes/cccccccccccc-{CHAVE}.shpir",
        "matplotlib/0123456789ab/fontlist.json",
        "matplotlib/cccccccccccc-00aabbcc/fontlist.json",
    ]
    for nome in fica + sai:
        (tmp_path / nome).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / nome).write_bytes(b"12345678")
    assert selo.faxina(tmp_path, {atual, "bbbbbbbbbbbb"}) == 8 * len(sai)
    assert sorted(
        str(p.relative_to(tmp_path)).replace(os.sep, "/") for p in tmp_path.rglob("*") if p.is_file()
    ) == sorted(fica)


def _registrar(texto, instalacao):
    novo = selo.registrar(texto, instalacao)
    assert novo is not None  # None: a mesma versão de novo
    return novo


def test_cada_instalacao_guarda_o_seu_selo(tmp_path, versao):
    """A do pacote e a das fontes dividem o cache: abrir uma não apaga o que a outra calculou. A que saiu do disco sai da
    conta."""
    pacote, fontes = tmp_path / "sh-analyzer-gui", tmp_path / "src"
    pacote.write_bytes(b"x")
    fontes.mkdir()
    texto, usados = _registrar("", pacote)
    assert usados == {selo.selo()}
    a = selo.selo()
    b = versao("b")
    texto, usados = _registrar(texto, fontes)
    assert usados == {a, b}
    assert selo.registrar(texto, fontes) is None  # a mesma versão de novo: nada a fazer
    c = versao("c")
    texto, usados = _registrar(texto, pacote)
    assert usados == {b, c}
    fontes.rmdir()
    d = versao("d")
    texto, usados = _registrar(texto, pacote)
    assert usados == {d} and list(json.loads(texto)) == [str(pacote)]
    assert _registrar("não é json", pacote)[1] == {d}
