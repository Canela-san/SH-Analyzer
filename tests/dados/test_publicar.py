"""A pasta para publicar (CIE-11): as capturas em HDF5 iguais às originais, o projeto que reabre nela, os metadados com tudo
ligado, as somas, e nenhum caminho deste computador."""

import hashlib
import json
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pytest
from capturas_sinteticas import escrever_bin
from sh_analyzer_gui.dados import publicar as pub
from sh_analyzer_gui.dados import receita
from sh_analyzer_gui.dados.cadeia import Cadeia, RemoverDC
from sh_analyzer_gui.dados.figura import Figura, Painel
from sh_analyzer_gui.dados.projeto import FonteSalva, ProjetoSalvo, TracoSalvo, VistaSalva, abrir
from supraharmonicos import api, sinteticos

FS = 100_000.0
AGORA = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
METADADOS = pub.MetadadosDaPublicacao(
    'Rede "limpa" & retificador: 2 a 150 kHz',
    "Duas capturas de teste.\nCom duas linhas.",
    (pub.Autor("Ana", "Souza", "0000-0002-1825-0097", "Unicamp"), pub.Autor("João", "Lima")),
    palavras=("supraharmônicos", "qualidade de energia"),
    financiador="FAPESP",
    processo="2025/00000-0",
)


@pytest.fixture
def projeto(tmp_path):
    """Duas capturas (uma da placa, com dois canais, e uma importada), uma vista com uma cadeia e uma figura com uma foto."""
    origem = tmp_path / "pasta-secreta"
    origem.mkdir()
    t = np.arange(50_000) / FS
    v = 2.0 * np.sin(2 * np.pi * 60 * t)
    bin_ = escrever_bin(
        origem / "Medição 1.bin", [v, 0.5 * v], grandezas=(0, 1), versao=9, timestamp_unix=1_700_000_000
    )
    h5 = sinteticos.gravar(
        (sinteticos.CanalSintetico("V_A", sinteticos.SinalSintetico(taxa_hz=FS, duracao_s=0.2)),),
        origem / "medicao-1.h5",
    )
    foto = origem / "Bancada.png"
    foto.write_bytes(b"\x89PNG\r\n\x1a\n")
    capturas = [("f1", api.abrir_captura(bin_)), ("f2", api.abrir_captura(h5))]
    r = receita.ReceitaDoTraco("f1", 1, "Corrente", 2, cadeia=Cadeia((RemoverDC(),)), deslocamento_s=0.25)
    salvo = ProjetoSalvo(
        tuple(
            FonteSalva(i, f"../{c.caminho.name}", str(c.caminho), 1, c.crc32_amostras, c.formato) for i, c in capturas
        ),
        (VistaSalva("v1", "Tempo", "tempo", (TracoSalvo("t1", r),)),),
        {"janela": "AAAA", "grade": "{}"},
        "1.4.2",
        figuras=(Figura("g1", "Bancada", "ieee_1", paineis=(Painel("p1", imagem=str(foto)),)),),
    )
    return capturas, salvo


def _preparar(tmp_path, projeto, metadados=METADADOS, **k):
    capturas, salvo = projeto
    return pub.preparar(
        tmp_path / "publicar", metadados, pub.nomes_dos_arquivos(capturas), salvo, aplicativo="1.4.2", agora=AGORA, **k
    )


def test_as_capturas_vao_inteiras(tmp_path, projeto):
    pronta = _preparar(tmp_path, projeto)
    assert pronta.capturas == 2 and not pronta.nao_conferem
    assert sorted(c.name for c in (pronta.pasta / "dados").iterdir()) == ["medicao-1-2.h5", "medicao-1.h5"]
    nova = api.abrir_captura(pronta.pasta / "dados" / "medicao-1.h5")
    np.testing.assert_array_equal(nova.amostras, projeto[0][0][1].amostras)
    assert api.conferir_integridade(nova) is True


def test_o_projeto_publicado_reabre(tmp_path, projeto):
    pytest.importorskip("PySide6")  # o modelo do projeto usa os sinais do Qt
    from sh_analyzer_gui.modelo.persistencia import montar

    pronta = _preparar(tmp_path, projeto)
    reaberto, avisos = montar(abrir(pronta.pasta / "analise.shproj"), None, pronta.pasta)
    assert avisos == [] and not any(f.esta_ausente for f in reaberto.fontes)
    (traco,) = reaberto.vistas[0].tracos
    assert traco.receita.cadeia.etapas == (RemoverDC(),) and traco.receita.deslocamento_s == 0.25
    imagem = Path(reaberto.figuras[0].paineis[0].imagem)
    assert imagem == pronta.pasta / "imagens" / "01-bancada.png" and imagem.is_file()


def test_nada_diz_onde_os_arquivos_estavam(tmp_path, projeto):
    pronta = _preparar(tmp_path, projeto)
    for arquivo in (f for f in pronta.pasta.rglob("*") if f.is_file()):
        dados = arquivo.read_bytes()
        assert b"pasta-secreta" not in dados and str(tmp_path).encode() not in dados, arquivo.name


def test_o_ro_crate_liga_tudo(tmp_path, projeto):
    pronta = _preparar(tmp_path, projeto)
    crate = json.loads((pronta.pasta / "ro-crate-metadata.json").read_text(encoding="utf-8"))
    por_id = {e["@id"]: e for e in crate["@graph"]}
    assert len(por_id) == len(crate["@graph"])

    def referencias(v):
        if isinstance(v, dict):
            if set(v) == {"@id"}:
                yield v["@id"]
            for x in v.values():
                yield from referencias(x)
        elif isinstance(v, list):
            for x in v:
                yield from referencias(x)

    soltas = {i for e in crate["@graph"] for i in referencias({k: v for k, v in e.items() if k != "@id"})} - set(por_id)
    assert soltas == {"https://w3id.org/ro/crate/1.1"}
    raiz = por_id["./"]
    na_pasta = {f.relative_to(pronta.pasta).as_posix() for f in pronta.pasta.rglob("*") if f.is_file()}
    assert {p["@id"] for p in raiz["hasPart"]} == na_pasta - {"ro-crate-metadata.json"}
    for p in raiz["hasPart"]:
        assert int(por_id[p["@id"]]["contentSize"]) == (pronta.pasta / p["@id"]).stat().st_size
    assert raiz["temporalCoverage"] == "2023-11-14T22:13:20Z/2023-11-14T22:13:20Z"  # meio segundo
    aquisicao = por_id["#aquisicao-medicao-1"]
    assert aquisicao["result"] == {"@id": "dados/medicao-1.h5"} and "#aquisicao-medicao-1-2" not in por_id
    assert por_id["https://orcid.org/0000-0002-1825-0097"]["name"] == "Ana Souza"


def test_o_datacite_a_citacao_as_somas_e_o_readme(tmp_path, projeto):
    pronta = _preparar(tmp_path, projeto, replace(METADADOS, doi="10.5281/zenodo.123", idioma="en"))
    d = json.loads((pronta.pasta / "datacite.json").read_text(encoding="utf-8"))
    assert {"creators", "titles", "publisher", "publicationYear", "types", "schemaVersion"} <= set(d)
    assert (
        d["doi"] == "10.5281/zenodo.123" and d["creators"][0]["nameIdentifiers"][0]["nameIdentifierScheme"] == "ORCID"
    )
    assert "nameIdentifiers" not in d["creators"][1] and d["fundingReferences"][0]["awardNumber"] == "2025/00000-0"
    cff = dict(
        linha.split(": ", 1)
        for linha in (pronta.pasta / "CITATION.cff").read_text(encoding="utf-8").splitlines()
        if ": " in linha and not linha.startswith(" ")
    )
    assert json.loads(cff["title"]) == METADADOS.titulo and json.loads(cff["abstract"]) == METADADOS.descricao
    assert cff["type"] == "dataset" and json.loads(cff["doi"]) == d["doi"]
    somas = [s.split("  ", 1) for s in (pronta.pasta / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines()]
    assert len(somas) == 9 - 1 and all(
        hashlib.sha256((pronta.pasta / nome).read_bytes()).hexdigest() == soma for soma, nome in somas
    )
    readme = (pronta.pasta / "README.md").read_text(encoding="utf-8")
    assert "voltage (V)" in readme and "| yes |" in readme and "| no CRC |" in readme and "2025/00000-0" in readme
    assert "Souza, Ana; Lima, João (2026)." in readme


def test_a_leitura_do_readme_da_os_valores_fisicos(tmp_path, projeto, monkeypatch):
    """O trecho em Python do README, executado como está, contra a api."""
    pronta = _preparar(tmp_path, projeto)
    monkeypatch.chdir(pronta.pasta)
    nomes: dict = {}
    exec(pub.LEITURA.replace("ARQUIVO", "medicao-1"), nomes)
    captura = projeto[0][0][1]
    for k, canal in enumerate(captura.canais):
        np.testing.assert_allclose(nomes["valores"][:, k], api.sinal_do_canal(captura, canal.numero), atol=1e-9)


def test_a_proveniencia_diz_a_cadeia(tmp_path, projeto):
    p = json.loads((_preparar(tmp_path, projeto).pasta / "proveniencia.json").read_text(encoding="utf-8"))
    (traco,) = p["vistas"][0]["tracos"]
    assert traco["arquivo"] == "dados/medicao-1.h5" and traco["cadeia"] and traco["canal"] == 1
    assert [c["origem"] for c in p["capturas"]] == ["Medição 1.bin", "medicao-1.h5"]


def test_o_que_a_publicacao_recusa(tmp_path, projeto):
    assert pub.orcid_valido("0000-0002-1825-0097") and pub.orcid_valido("0000-0002-1694-233X")
    assert not pub.orcid_valido("0000-0002-1825-0098") and not pub.orcid_valido("0000000218250097")
    for mudanca, texto in (
        ({"titulo": " "}, "o título"),
        ({"autores": ()}, "um autor"),
        ({"autores": (pub.Autor("A", "B", "0000-0002-1825-0098"),)}, "ORCID"),
        ({"licenca": "minha"}, "licença"),
        ({"doi": "zenodo.1"}, "DOI"),
    ):
        with pytest.raises(pub.PublicacaoInvalida, match=texto):
            _preparar(tmp_path, projeto, replace(METADADOS, **mudanca))
    cheia = tmp_path / "publicar"
    cheia.mkdir()
    (cheia / "x").write_text("x")
    with pytest.raises(pub.PublicacaoInvalida, match="não está vazia"):
        _preparar(tmp_path, projeto)
    (cheia / "x").unlink()
    with pytest.raises(api.Cancelado):
        _preparar(tmp_path, projeto, cancelado=lambda: True)
    assert [f.name for f in tmp_path.iterdir() if f.name.startswith("publicar")] == ["publicar"]
    assert _preparar(tmp_path, projeto).capturas == 2  # a pasta vazia serve


@pytest.mark.parametrize("formato", ["uint16", "int16"])
def test_uma_captura_em_csv_vira_o_mesmo_hdf5(tmp_path, formato):
    from supraharmonicos.conversao import bin_para_csv

    tipo = np.uint16 if formato == "uint16" else np.int16
    info = np.iinfo(tipo)
    codigos = np.random.default_rng(3).integers(info.min, info.max, size=6_000, endpoint=True, dtype=tipo)
    codigos.tofile(tmp_path / "a.bin")
    meio = 10.24 if formato == "uint16" else 0.0
    bin_para_csv(
        tmp_path / "a.bin", tmp_path / "a.csv", formato, 0, None, True, [0, 1], [20.48] * 2, [1.0] * 2, [meio] * 2
    )
    parametros = api.ParametrosSemCabecalho(200_000.0, (0, 1))
    captura = api.abrir_captura(tmp_path / "a.csv", formato=formato, parametros=parametros)
    assert api.exportar_captura_hdf5(captura, tmp_path / "a.h5") is None  # sem o CRC da placa
    nova = api.abrir_captura(tmp_path / "a.h5")
    np.testing.assert_array_equal(nova.amostras, codigos)
    assert nova.canais[0].taxa_hz == 100_000.0
    with pytest.raises(api.ErroSHAN, match="já existe"):
        api.exportar_captura_hdf5(captura, tmp_path / "a.h5")
