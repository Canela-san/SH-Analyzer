"""A especificação do formato SHAN (DOC-08), gerada da tabela do motor (``supraharmonicos/formato_shan.py``):

* ``docs/shan-format.md``: as tabelas dos campos de cada versão, para quem lê o arquivo sem o SH-Analyzer;
* ``docs/shan.ksy``: o mesmo no Kaitai Struct, que gera um leitor em 12 linguagens (Python, C++, Java, MATLAB pelo Java…).

    python3 empacotamento/formato.py             # grava os dois
    python3 empacotamento/formato.py --conferir  # só confere (a CI)

Os vetores de teste (``docs/shan-vectors/``) são arquivos pequenos, um por versão, com os valores esperados num JSON; o
``tests/motor/test_formato_publicado.py`` os lê com o leitor gerado pelo Kaitai, que não sabe nada deste repositório.
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from supraharmonicos import formato_shan as shan  # noqa: E402

ESPECIFICACAO = RAIZ / "docs" / "shan-format.md"
KAITAI = RAIZ / "docs" / "shan.ksy"
TIPOS = {"I": "u4", "Q": "u8", "d": "f8", "B": "u1", "H": "u2"}
NOMES = {"I": "uint32", "Q": "uint64", "d": "float64", "B": "uint8", "H": "uint16"}


def _tamanho(campo: shan.Campo) -> int:
    return struct.calcsize("<" + campo.formato)


def _tipo(campo: shan.Campo) -> str:
    if campo.texto:
        unidade = f"char[{campo.tipo[:-1]}]"
        return f"{unidade} × {campo.contagem}" if campo.contagem > 1 else unidade
    return f"{NOMES[campo.tipo]} × {campo.contagem}" if campo.contagem > 1 else NOMES[campo.tipo]


def _tabela(campos, inicio: int = 0) -> list[str]:
    linhas = ["| Byte | Campo | Tipo | O que é |", "|---:|---|---|---|"]
    for c in campos:
        linhas.append(f"| {inicio} | `{c.nome}` | {_tipo(c)} | {c.rotulo.replace('|', chr(92) + '|')} |")
        inicio += _tamanho(c)
    return linhas


def especificacao() -> str:
    """O texto de ``docs/shan-format.md``."""
    v9 = shan.LEIAUTES[8]
    extensao = shan.TAMANHO_DA_PARTE_FIXA
    reserva = extensao + shan.tamanho(shan.EXTENSAO_V9)
    partes = [
        "# O formato SHAN\n",
        "<!-- Gerado por empacotamento/formato.py, da tabela do motor: não edite à mão. -->\n",
        "O `.bin` que a placa grava: um cabeçalho fixo e, logo depois dele, as amostras. Esta página basta para ler um arquivo\n"
        "sem o SH-Analyzer. O mesmo está em [shan.ksy](shan.ksy), para o [Kaitai Struct](https://kaitai.io) gerar o leitor na sua\n"
        "linguagem, e em [shan-vectors/](shan-vectors/) há um arquivo pequeno de cada versão, com os valores esperados.\n",
        "## As regras\n",
        "- Tudo é **little-endian**, sem alinhamento (a struct do C é `packed`).\n"
        "- Os quatro primeiros bytes são `SHAN`. Sem eles, o arquivo é de antes do cabeçalho: só amostras.\n"
        "- Os textos são UTF-8 (a sonda, ASCII) e terminam em nulo; o que vem depois não vale.\n"
        "- Os campos por canal têm 8 posições e seguem a ordem de `lista_canais`, a crescente. As posições além de `num_canais`\n"
        "  não valem.\n"
        "- `header_crc32` é o CRC-32 do zlib (o do `.zip`) sobre o cabeçalho inteiro (`tamanho_cabecalho` bytes), com os 4 bytes\n"
        "  dele em zero.\n"
        "- Os campos marcados `[final]` só valem com `blocos_gravados` maior que 0: a placa os escreve no fim. Uma captura\n"
        "  interrompida tem 0 blocos no cabeçalho e as amostras que deu tempo de gravar.\n"
        "- Uma versão mais nova que a conhecida mantém os campos de antes no mesmo byte: leia os que conhece, e comece as\n"
        "  amostras em `tamanho_cabecalho`.\n",
        "## As amostras\n",
        "Começam no byte `tamanho_cabecalho` e vão até o fim do arquivo: inteiros de 16 bits sem sinal, um canal depois do outro,\n"
        "na ordem de `lista_canais` (a amostra `i` é do canal da posição `i % num_canais`).\n",
        "- A taxa de cada canal: `pru_clock_hz / sample_period_ticks / num_canais`. A `frequencia_hz` é a pedida, e difere dela\n"
        "  quando o período não é um número inteiro de ciclos.\n"
        "- A tensão no pino do ADC: `(código − 32768) × F / 65536`, com F = 20,48 V, 10,24 V ou 5,12 V para\n"
        "  `faixa_adc_por_canal` 0, 1 ou 2. Antes da v3, a faixa não era gravada: F = 20,48 V.\n"
        "- Na unidade medida (V, A, °C), multiplique pelo `ganho_por_canal` (v9), se ele não for 0.\n",
        f"## A versão 9 (a atual): {shan.TAMANHO_DA_V9} bytes\n",
        "### A parte fixa, do byte 0 ao 1023 (a mesma da versão 8)\n",
        "\n".join(_tabela(v9)) + "\n",
        f"### A extensão, do byte {extensao}\n",
        "\n".join(_tabela(shan.EXTENSAO_V9, extensao)) + "\n",
        f"### A reserva, do byte {reserva}\n",
        "Zerada pela placa. Um campo novo entra aqui sem mudar a versão, e o zero quer dizer que ele não existe.\n",
        "\n".join(_tabela(shan.RESERVA_V9, reserva) + _tabela(shan.EDICAO_V9, shan.POSICAO_DA_EDICAO)[2:]) + "\n",
        "## As versões anteriores: 1024 bytes\n",
        "Nelas, o byte 1024 já é a primeira amostra. Cada versão só acrescentou campos antes do CRC, menos a 8, que aumentou o\n"
        "título e a descrição e os mudou de lugar.\n",
    ]
    for versao in range(8, 0, -1):
        if versao == 8:
            partes.append("### A versão 8\n\nA parte fixa da versão 9, acima.\n")
            continue
        partes.append(f"### A versão {versao}\n")
        partes.append("\n".join(_tabela(shan.LEIAUTES[versao])) + "\n")
    return "\n".join(partes)


def _campos_do_kaitai(campos, recuo: str) -> list[str]:
    linhas = []
    for c in campos:
        linhas.append(f"{recuo}- id: {c.nome}")
        if c.nome == "magic":
            linhas.append(f"{recuo}  contents: SHAN")
        elif c.texto and c.nome in ("id_captura",):
            linhas.append(f"{recuo}  size: {c.tipo[:-1]}")
        elif c.texto:
            linhas.append(f"{recuo}  type: strz")
            linhas.append(f"{recuo}  size: {c.tipo[:-1]}")
        else:
            linhas.append(f"{recuo}  type: {TIPOS[c.tipo]}")
        if c.contagem > 1:
            linhas += [f"{recuo}  repeat: expr", f"{recuo}  repeat-expr: {c.contagem}"]
        linhas.append(f"{recuo}  doc: {_aspas(c.rotulo)}")
    return linhas


def _aspas(texto: str) -> str:
    return '"' + texto.replace("\\", "\\\\").replace('"', '\\"') + '"'


def kaitai() -> str:
    """O texto de ``docs/shan.ksy``."""
    versoes = [*range(1, 8), 8]
    linhas = [
        "# Gerado por empacotamento/formato.py, da tabela do motor: não edite à mão.",
        "meta:",
        "  id: shan",
        "  title: SH-Analyzer capture (SHAN)",
        "  file-extension: bin",
        "  endian: le",
        "  encoding: UTF-8",
        "doc: |",
        "  A captura da placa do SH-Analyzer: o cabeçalho e as amostras de 16 bits, com os canais intercalados. As regras que o",
        "  Kaitai não diz (o CRC, a taxa e a conversão para volts) estão em docs/shan-format.md.",
        "doc-ref: https://github.com/Canela-san/SH-Analyzer/blob/main/docs/shan-format.md",
        "seq:",
        "  - id: cabecalho",
        "    size: tamanho_cabecalho",
        "    type:",
        "      switch-on: versao_do_leiaute",
        "      cases:",
        *(f"        {v}: cabecalho_v{v}" for v in versoes),
        "  - id: amostras",
        "    type: u2",
        "    repeat: eos",
        "instances:",
        "  versao:",
        "    pos: 4",
        "    type: u4",
        "  tamanho_cabecalho:",
        "    pos: 8",
        "    type: u4",
        "  versao_do_leiaute:",
        "    value: 'versao > 8 ? 8 : versao'",
        '    doc: "A versão 9 mantém os campos da 8 e acrescenta a extensão."',
        "  extensao:",
        f"    pos: {shan.TAMANHO_DA_PARTE_FIXA}",
        "    type: extensao_v9",
        "    if: versao >= 9",
        "types:",
    ]
    for v in versoes:
        linhas += [f"  cabecalho_v{v}:", "    seq:", *_campos_do_kaitai(shan.LEIAUTES[v], "      ")]
    linhas += ["  extensao_v9:", "    seq:", *_campos_do_kaitai((*shan.EXTENSAO_V9, *shan.RESERVA_V9), "      ")]
    return "\n".join(linhas) + "\n"


def main(argv: list[str] | None = None) -> int:
    conferir = "--conferir" in (sys.argv[1:] if argv is None else argv)
    atrasados = []
    for caminho, texto in ((ESPECIFICACAO, especificacao()), (KAITAI, kaitai())):
        if conferir:
            if not caminho.is_file() or caminho.read_text(encoding="utf-8") != texto:
                atrasados.append(caminho.relative_to(RAIZ))
        else:
            caminho.write_text(texto, encoding="utf-8")
    if atrasados:
        print(f"fora de dia: {', '.join(map(str, atrasados))}; rode python3 empacotamento/formato.py", file=sys.stderr)
    return 1 if atrasados else 0


if __name__ == "__main__":
    raise SystemExit(main())
