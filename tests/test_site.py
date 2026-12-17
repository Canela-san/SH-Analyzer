"""A página do projeto (``site/montar.py``, publicada pelo ``.github/workflows/apt.yml`` na raiz do Pages): monta só com
a biblioteca padrão, com a versão, os comandos do apt e os números de bancada do README; cada link local leva a um
arquivo dela ou a uma página que o manual monta; nada é carregado de fora; e o espectro do topo é o da captura de
exemplo, calculado pelo motor."""

from __future__ import annotations

import html
import importlib.util
import json
import re
import statistics
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def site():
    spec = importlib.util.spec_from_file_location("montar_do_site", RAIZ / "site" / "montar.py")
    assert spec and spec.loader
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


@pytest.fixture(scope="module")
def pagina(site, tmp_path_factory) -> tuple[Path, str]:
    pasta = tmp_path_factory.mktemp("site")
    indice = site.montar(pasta, "9.8.7")
    return pasta, indice.read_text(encoding="utf-8")


def _enderecos(texto: str) -> list[str]:
    return re.findall(r'(?:href|src|action)="([^"]+)"', texto)


def test_a_pagina_leva_a_versao_e_os_comandos_do_apt(pagina):
    _, texto = pagina
    assert "Versão 9.8.7" in texto
    assert "/releases/download/v9.8.7/sh-analyzer-v9.8.7-windows-x64.exe" in texto
    assert "/releases/download/v9.8.7/sh-analyzer-v9.8.7-macos-arm64.dmg" in texto
    assert "/releases/download/v9.8.7/sh-analyzer-v9.8.7-linux-x86_64.AppImage" in texto
    sys.path.insert(0, str(RAIZ / "empacotamento"))
    try:
        import repositorio_apt

        for comando in repositorio_apt.instrucoes():
            assert html.escape(comando, quote=False) in texto
    finally:
        sys.path.remove(str(RAIZ / "empacotamento"))
    assert not re.search(r"@[A-Z_]+@", texto)


def test_os_numeros_de_bancada_sao_os_do_readme(site, pagina):
    _, texto = pagina
    linhas = site.numeros_de_bancada()
    assert len(linhas) >= 4
    for medida, resultado in linhas:
        assert f"<th scope=row>{site._markdown_curto(medida)}</th><td>{site._markdown_curto(resultado)}</td>" in texto


def _paginas_do_manual() -> set[str]:
    """Os endereços que o manual monta (os capítulos do ``manual/montar.py``), sem precisar do MkDocs."""
    spec = importlib.util.spec_from_file_location("montar_do_manual", RAIZ / "manual" / "montar.py")
    assert spec and spec.loader
    manual = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(manual)
    arquivos = {manual.pagina_da_entrada(e) for _, entradas in manual.CAPITULOS for e in entradas}
    arquivos |= {f"receitas/{p.stem}.md" for p in (RAIZ / "examples" / "recipes").glob("[0-9]*.py")}
    arquivos |= set(manual.PAGINAS.values())
    return {"manual/"} | {"manual/" + a.removesuffix(".md") + "/" for a in arquivos}


def test_cada_link_local_leva_a_um_arquivo_ou_a_uma_pagina_do_manual(pagina):
    pasta, texto = pagina
    manual = _paginas_do_manual()
    locais = [e for e in _enderecos(texto) if not re.match(r"(https?:|mailto:|#)", e)]
    assert any(e.startswith("manual/guia/") for e in locais)
    for endereco in locais:
        if endereco.startswith("manual/"):
            assert endereco in manual, endereco
        elif endereco != "./":
            assert (pasta / endereco).is_file(), endereco
    for ancora in re.findall(r'href="#([^"]+)"', texto):
        assert f'id="{ancora}"' in texto, ancora
    css = (pasta / "estilo.css").read_text(encoding="utf-8")
    for arquivo in re.findall(r'url\("([^"#]+)"\)', css):
        assert (pasta / arquivo).is_file(), arquivo


def test_nada_vem_de_fora(pagina):
    """Os links para o GitHub são links; as fontes, os estilos, os scripts e as imagens são servidos daqui."""
    pasta, texto = pagina
    for atributo in re.findall(r"<(?:img|script|link|source|iframe)\b[^>]*>", texto):
        assert "http" not in atributo, atributo
    assert "http" not in (pasta / "estilo.css").read_text(encoding="utf-8")
    assert "http" not in (pasta / "pagina.js").read_text(encoding="utf-8")


def test_o_espectro_do_topo_e_o_da_captura_de_exemplo(site, tmp_path, monkeypatch):
    pytest.importorskip("PySide6")  # gerar_exemplo mora nos componentes da janela
    guardado = json.loads(site.ESPECTRO.read_text(encoding="utf-8"))
    monkeypatch.setattr(site, "ESPECTRO", tmp_path / "espectro.json")
    site.refazer_o_espectro()
    refeito = json.loads((tmp_path / "espectro.json").read_text(encoding="utf-8"))
    assert refeito["freqs_hz"] == guardado["freqs_hz"]

    def nivel(dados, alvo_hz):  # o maior ponto perto do alvo
        return max(d for f, d in zip(dados["freqs_hz"], dados["db"], strict=True) if abs(f - alvo_hz) <= 1500)

    # A placa simulada põe ruído novo a cada captura: os picos ficam, o piso varia um pouco.
    for alvo in (60.0, *(hz for hz, _, _ in site.PICOS)):
        assert nivel(refeito, alvo) == pytest.approx(nivel(guardado, alvo), abs=3), alvo
        assert nivel(guardado, alvo) > -30, alvo
    assert statistics.median(refeito["db"]) == pytest.approx(statistics.median(guardado["db"]), abs=3)


def test_a_previa_social_e_a_og_image_da_pagina(pagina):
    """A imagem do Social preview do repositório e da og:image (``site/previa_social.py``): no tamanho que o GitHub
    recomenda, abaixo do limite de 1 MB dele, e servida pela página com o endereço inteiro (as redes não seguem um
    caminho relativo)."""
    pasta, texto = pagina
    sys.path.insert(0, str(RAIZ / "empacotamento"))
    try:
        import deb
    finally:
        sys.path.remove(str(RAIZ / "empacotamento"))
    imagem = re.search(r'<meta property="og:image" content="([^"]+)">', texto)
    assert imagem and imagem[1] == f"{deb.URL_DO_REPOSITORIO}/imagens/previa-social.png"
    png = (pasta / "imagens" / "previa-social.png").read_bytes()
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) < 1_000_000
    assert (int.from_bytes(png[16:20]), int.from_bytes(png[20:24])) == (1280, 640)  # o IHDR: a largura e a altura
    assert png == (RAIZ / "docs" / "images" / "social-preview.png").read_bytes()
