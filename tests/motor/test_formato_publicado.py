"""A especificação pública do formato SHAN (DOC-08): os arquivos gerados estão em dia com a tabela do motor, e um leitor
independente (o que o Kaitai Struct gera do ``docs/shan.ksy``) lê os vetores de teste de cada versão e acha os valores."""

import hashlib
import json
import sys
import zlib
from pathlib import Path

import pytest
import vetores_shan as vs
from supraharmonicos import api

RAIZ = Path(__file__).resolve().parents[2]
LEITOR = RAIZ / "tests" / "apoio" / "shan_kaitai.py"
COMO_REGERAR = (
    "o leitor do Kaitai é de outro docs/shan.ksy: gere-o de novo (kaitai-struct-compiler -t python docs/shan.ksy) e ponha na "
    "primeira linha '# sha256 do docs/shan.ksy: …'"
)


def test_a_especificacao_esta_em_dia():
    sys.path.insert(0, str(RAIZ / "empacotamento"))
    try:
        import formato
    finally:
        sys.path.pop(0)
    assert formato.main(["--conferir"]) == 0
    soma = hashlib.sha256((RAIZ / "docs" / "shan.ksy").read_bytes()).hexdigest()
    assert LEITOR.read_text(encoding="utf-8").splitlines()[0].endswith(soma), COMO_REGERAR


def test_os_vetores_estao_em_dia():
    valores = json.loads((vs.PASTA / "valores.json").read_text(encoding="utf-8"))
    assert valores == json.loads(json.dumps({f"v{v}.bin": vs.esperado(v) for v in vs.VERSOES}))
    for v in vs.VERSOES:
        assert (vs.PASTA / f"v{v}.bin").read_bytes() == vs.bytes_da(v)


@pytest.mark.parametrize("versao", vs.VERSOES)
def test_o_kaitai_le_os_vetores(versao):
    pytest.importorskip("kaitaistruct")
    from shan_kaitai import Shan

    caminho = vs.PASTA / f"v{versao}.bin"
    esperado = json.loads((vs.PASTA / "valores.json").read_text(encoding="utf-8"))[caminho.name]
    with Shan.from_file(str(caminho)) as lido:
        c = lido.cabecalho
        assert lido.amostras == esperado["codigos"]
        assert c.pru_clock_hz / c.sample_period_ticks / c.num_canais == esperado["taxa_por_canal_hz"]
        for campo in esperado.keys() - {"codigos", "taxa_por_canal_hz", "tensao_no_pino_v", "extensao"}:
            assert getattr(c, campo) == esperado[campo], campo
        for campo, valor in esperado.get("extensao", {}).items():
            assert getattr(lido.extensao, campo) == valor, campo
        assert (lido.extensao is None) == (versao < 9)
        # O CRC, pela regra escrita na especificação: o cabeçalho inteiro com o campo dele em zero.
        bruto = bytearray(caminho.read_bytes()[: c.tamanho_cabecalho])
        onde = bruto.find(c.header_crc32.to_bytes(4, "little"))
        bruto[onde : onde + 4] = bytes(4)
        assert zlib.crc32(bruto) == c.header_crc32


@pytest.mark.parametrize("versao", vs.VERSOES)
def test_a_api_le_os_mesmos_valores(versao):
    esperado = json.loads((vs.PASTA / "valores.json").read_text(encoding="utf-8"))[f"v{versao}.bin"]
    captura = api.abrir_captura(vs.PASTA / f"v{versao}.bin")
    for k, canal in enumerate(captura.canais):
        assert canal.numero == vs.CANAIS[k] and canal.taxa_hz == esperado["taxa_por_canal_hz"]
        pino = (canal.amostras[:4].astype(float) * canal.faixa_v / 65536) - canal.offset_v
        assert pino.tolist() == pytest.approx(esperado["tensao_no_pino_v"][k], abs=1e-8)
