"""As fotos da interface sem tela e a comparação delas (QLD-06 do docs/master-plan.md: scripts/fotografar.py)."""

import json
import shutil
import subprocess
import sys

import numpy as np
import pytest

pytest.importorskip("PySide6")

import fotografar as f  # noqa: E402


def foto(altura=160, largura=320) -> np.ndarray:
    return np.random.default_rng(1).integers(0, 256, (altura, largura, 3), dtype=np.uint8)


def test_o_que_nao_se_ve_nao_conta():
    """Um nível de cor em tudo (o arredondamento de outra versão do Qt) e o serrilhado de um ponto."""
    antes = np.clip(foto(), 1, 254)
    depois = antes + 1
    depois[10, 10] = 255 - depois[10, 10]
    assert f.comparar_imagens("x", antes, depois).estado == "igual"


def test_um_texto_que_sumiu_marca_os_blocos_dele():
    antes = np.full((160, 320, 3), 250, np.uint8)
    antes[40:50, 100:150] = 20  # o texto
    c = f.comparar_imagens("x", antes, np.full_like(antes, 250))
    assert c.blocos is not None
    linhas, colunas = np.nonzero(c.blocos)
    assert c.estado == "mudou" and set(linhas) == {2, 3} and set(colunas) == {6, 7, 8, 9}
    assert c.fracao == pytest.approx(8 / 200)


def test_uma_mudanca_so_de_cor_conta():
    antes = np.full((32, 32, 3), 128, np.uint8)
    depois = antes.copy()
    depois[..., 2] = 140  # só o azul
    assert f.comparar_imagens("x", antes, depois).estado == "mudou"


def test_a_borda_que_nao_fecha_um_bloco_tambem_e_comparada():
    antes = np.full((170, 330, 3), 200, np.uint8)
    depois = antes.copy()
    depois[165:, 325:] = 0
    c = f.comparar_imagens("x", antes, depois)
    assert c.blocos.shape == (11, 21) and c.blocos[10, 20] and c.blocos.sum() == 1


def test_as_pastas_pelo_nome_com_as_diferencas_gravadas(tmp_path, qapp, capsys):
    antes, depois = tmp_path / "antes", tmp_path / "depois"
    antes.mkdir()
    depois.mkdir()
    igual, mudada = foto(), foto()
    mudada[:64, :64] = 0
    for pasta, fotos in (
        (antes, {"a": igual, "b": igual, "sumida": igual}),
        (depois, {"a": igual, "b": mudada, "nova": igual}),
    ):
        for nome, pixels in fotos.items():
            f.gravar_foto(pasta / f"{nome}.png", pixels)
    assert (f.ler_foto(antes / "a.png") == igual).all()
    assert f.main(["comparar", str(antes), str(depois), "--diferencas", str(tmp_path / "dif")]) == f.SAIDA_MUDOU
    texto = capsys.readouterr().out
    assert "3 de 4 fotos mudaram" in texto and "| b | mudou | 8.00 % |" in texto
    assert "| sumida | sumiu |" in texto and "| nova | nova |" in texto
    assert [p.name for p in (tmp_path / "dif").iterdir()] == ["b.png"]
    assert f.ler_foto(tmp_path / "dif" / "b.png").shape == (160, 3 * 320, 3)  # antes, depois e os blocos marcados
    assert f.main(["comparar", str(antes), str(antes)]) == 0
    assert "iguais" in capsys.readouterr().out


def test_fotografa_a_interface_sem_tela_e_sem_tocar_no_que_e_do_usuario(tmp_path, monkeypatch, qapp):
    """Um processo de verdade, com uma cena de cada área: o programa inteiro abre, e nada sai da pasta temporária."""
    monkeypatch.setenv("HOME", str(tmp_path / "casa"))
    (tmp_path / "casa").mkdir()
    assert (
        f.main(
            [
                "tirar",
                str(tmp_path / "fotos"),
                "--larguras",
                "1280",
                "--temas",
                "contraste",
                "--idiomas",
                "en",
                "--so",
                "analise-tempo,figuras,aquisicao-capturar",
            ]
        )
        == 0
    )
    fotos = sorted(p.stem for p in (tmp_path / "fotos").iterdir())
    das_figuras = ("figuras", "figuras-elemento", "figuras-escolhido", "figuras-exportar", "figuras-painel")
    cenas = ("analise-tempo", "aquisicao-capturar", *das_figuras)
    assert fotos == sorted(f"{c}-1280-contraste-en" for c in cenas)
    for nome in fotos:
        pixels = f.ler_foto(tmp_path / "fotos" / f"{nome}.png")
        assert pixels.shape == (800, 1280, 3) and len(np.unique(pixels[::7, ::7].reshape(-1, 3), axis=0)) > 20, nome
    assert not list((tmp_path / "casa").rglob("*")), "o fotografar escreveu na pasta do usuário"


def test_o_codigo_pedido_e_o_que_abre(tmp_path):
    """O Python põe a pasta do fotografar.py à frente do caminho: as fotos "de ontem" saíam do código de hoje."""
    (tmp_path / "outra" / "sh_analyzer_gui").mkdir(parents=True)
    (tmp_path / "outra" / "sh_analyzer_gui" / "__init__.py").touch()
    (tmp_path / "vazia").mkdir()
    for pasta, esperados in (
        ("outra", ["No module named 'sh_analyzer_gui.app'"]),
        ("vazia", ["No module named 'sh_analyzer_gui'", "o aplicativo veio de"]),
    ):
        r = subprocess.run(
            [sys.executable, f.__file__, "_tirar", str(tmp_path), "--codigo", str(tmp_path / pasta)],
            capture_output=True,
            text=True,
            check=False,
        )
        assert r.returncode == 1 and any(e in r.stderr for e in esperados), r.stderr


def test_o_espaco_livre_do_computador_nao_muda_a_foto(monkeypatch):
    """Duas rodadas no mesmo dia acusaram 6 fotos: "60 GiB livres" e "59 GiB livres" (10/12/2026)."""
    monkeypatch.setattr(shutil, "disk_usage", lambda _pasta: pytest.fail("leu o disco do computador"))
    f._fixar_o_disco()
    assert shutil.disk_usage("/").free == 100 << 30


def test_a_foto_do_readme_sai_nos_dois_temas_com_a_versao(tmp_path, monkeypatch, qapp):
    """DOC-05: o tempo em cima e o espectro de Welch embaixo, em 1600 × 960, com a versão gravada no arquivo."""
    monkeypatch.setenv("HOME", str(tmp_path / "casa"))
    (tmp_path / "casa").mkdir()
    assert f.main(["readme", str(tmp_path / "readme")]) == 0
    from sh_analyzer_gui.app import versao

    for tema in ("claro", "escuro"):
        caminho = tmp_path / "readme" / f"aplicativo-{tema}.webp"
        pixels = f.ler_foto(caminho)
        assert pixels.shape == (*reversed(f.TAMANHO_DO_README), 3), tema
        assert len(np.unique(pixels[::7, ::7].reshape(-1, 3), axis=0)) > 20, tema
        assert f.versao_da_foto(caminho) == versao()
    claro, escuro = (f.ler_foto(tmp_path / "readme" / f"aplicativo-{t}.webp").mean() for t in ("claro", "escuro"))
    assert claro > escuro + 60
    assert not list((tmp_path / "casa").rglob("*")), "o fotografar escreveu na pasta do usuário"


def test_as_fotos_do_manual_saem_nos_dois_temas_com_a_versao(tmp_path, monkeypatch, qapp):
    """O manual (etapa 2): uma foto de cada função, nos dois temas, com a versão gravada no arquivo."""
    monkeypatch.setenv("HOME", str(tmp_path / "casa"))
    (tmp_path / "casa").mkdir()
    assert f.main(["manual", str(tmp_path / "manual")]) == 0
    from sh_analyzer_gui.app import versao

    feitas = sorted(p.name for p in (tmp_path / "manual").glob("*.webp"))
    secoes = (*f.FOTOS_DO_MANUAL, "janela")  # a janela: a foto do passeio numerado
    assert feitas == sorted(f"{secao}-{tema}.webp" for secao in secoes for tema in ("claro", "escuro"))
    marcas = json.loads((tmp_path / "manual" / "janela.json").read_text(encoding="utf-8"))
    assert tuple(marcas) == f.PECAS_DO_PASSEIO
    assert all(0 < x < 1 and 0 < y < 1 for x, y in marcas.values()), marcas  # cada marca dentro da janela
    assert (
        marcas["projeto"][0] < marcas["vista"][0] < marcas["inspetor"][0]
    )  # o projeto à esquerda, o inspetor à direita
    assert marcas["areas"][1] < marcas["vista"][1] < marcas["inferior"][1] < marcas["status"][1]  # de cima para baixo
    for caminho in (tmp_path / "manual").glob("*.webp"):
        pixels = f.ler_foto(caminho)
        assert pixels.shape == (*reversed(f.TAMANHO_DO_MANUAL), 3), caminho.name
        assert len(np.unique(pixels[::9, ::9].reshape(-1, 3), axis=0)) > 20, caminho.name
        assert f.versao_da_foto(caminho) == versao()
    assert not list((tmp_path / "casa").rglob("*")), "o fotografar escreveu na pasta do usuário"
