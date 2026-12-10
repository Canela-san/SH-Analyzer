"""O pacote do Linux menor (DES-07): o que as bibliotecas prontas trazem e não serve para rodar sai na construção.

Nenhuma função do aplicativo depende do que sai daqui:

- **os dados do ICU** (``libicudata``, 32 MB): o Qt liga com ele para ordenar textos, e ele vem com as tabelas de todas as
  línguas, calendários, moedas e codificações. Fica o que o Qt usa, com o português e o inglês (:data:`DO_ICU`); outra
  língua cai na ordenação geral do Unicode, que está na raiz. É o mesmo formato, com menos itens: o ``icupkg`` do ICU
  faz igual;
- **as relocações do** ``libpython`` (~12 MB): sobras da otimização dele na fábrica (``--emit-relocs``, para o BOLT);
- **os símbolos de depuração** das outras bibliotecas;
- **as cópias repetidas:** o NumPy, o SciPy e o Pillow trazem cada um a sua ``libgfortran``, a sua ``libXau``, a sua
  ``libzstd``. Fica uma, e as outras viram um atalho para ela (:func:`sem_repetidas`), quando ela tem tudo o que os
  donos das outras pedem.

O ``strip`` de um binutils antigo estraga bibliotecas que o ``patchelf`` já mexeu (no Ubuntu 22.04 da CI, estragou a
OpenBLAS do SciPy: "ELF load command address/offset not page-aligned"). Por isso cada cópia é conferida
(:func:`elf_inteiro`), a que não passar fica como veio, e a OpenBLAS nem entra. :func:`conferir_dependencias` garante que
nada do que saiu fazia falta a quem ficou.
"""

from __future__ import annotations

import re
import shutil
import struct
import subprocess
from collections.abc import Iterable
from pathlib import Path

MENOR_QUE_VALE = 20_000
"""Uma biblioteca menor que isso fica como veio."""
NAO_MEXER = re.compile(r"openblas", re.I)

DO_ICU = re.compile(
    r"""
    (?!unames|ulayout)[^/]+\.(icu|nrm|spp|cfu)                      # as propriedades e a normalização do Unicode
    | coll/(root|en[^/]*|pt[^/]*|res_index|ucadata)\.(res|icu)      # a ordenação (o QCollator)
    | zone/(root|en|pt|res_index|pool)\.res
    | (root|en|en_001|en_US|pt|pt_PT|res_index|pool|icuver|supplementalData|likelySubtags|zoneinfo64|timezoneTypes
       |windowsZones|metaZones|keyTypeData|numberingSystems|metadata)\.res
    """,
    re.X,
)


# ------------------------------------------------------------------ o ICU


def dados_do_icu(bruto: bytes) -> bytes:
    """O pacote de dados (``CmnD``) dentro de ``libicudata.so``: do cabeçalho até o fim do arquivo."""
    i = bruto.find(b"CmnD") - 12
    if i < 0 or bruto[i + 2 : i + 4] != b"\xda\x27":
        raise ValueError("sem o pacote de dados do ICU (o cabeçalho CmnD)")
    return bruto[i:]


def _itens(pacote: bytes) -> tuple[bytes, list[tuple[bytes, bytes]]]:
    """O cabeçalho e os itens ``(nome, conteúdo)`` de um pacote, na ordem (a dos nomes)."""
    (tamanho,) = struct.unpack_from("<H", pacote)
    cabecalho, corpo = pacote[:tamanho], pacote[tamanho:]
    (n,) = struct.unpack_from("<I", corpo)
    tabela = [struct.unpack_from("<II", corpo, 4 + 8 * k) for k in range(n)]
    fins = [inicio for _, inicio in tabela[1:]] + [len(corpo)]
    return cabecalho, [
        (corpo[nome : corpo.index(b"\0", nome)], corpo[inicio:fim])
        for (nome, inicio), fim in zip(tabela, fins, strict=True)
    ]


def icu_menor(pacote: bytes, fica: re.Pattern[str] = DO_ICU) -> bytes:
    """O pacote de dados do ICU só com os itens cujo nome (sem o prefixo ``icudt73l/``) casa com ``fica``."""
    cabecalho, itens = _itens(pacote)
    itens = [(nome, valor) for nome, valor in itens if fica.fullmatch(nome.decode("ascii").split("/", 1)[-1])]
    nomes = bytearray()
    onde = []
    inicio_dos_nomes = 4 + 8 * len(itens)
    for nome, _ in itens:
        onde.append(inicio_dos_nomes + len(nomes))
        nomes += nome + b"\0"
    corpo = bytearray(b"\0" * inicio_dos_nomes) + nomes
    struct.pack_into("<I", corpo, 0, len(itens))
    for k, (_, valor) in enumerate(itens):
        corpo += b"\0" * (-(len(cabecalho) + len(corpo)) % 16)
        struct.pack_into("<II", corpo, 4 + 8 * k, onde[k], len(corpo))
        corpo += valor
    return cabecalho + bytes(corpo)


def _icu(origem: Path, destino: Path) -> None:
    """A ``libicudata`` com o pacote menor: o mesmo símbolo e o mesmo nome, montada pelo ``cc``."""
    dinamicos = subprocess.run(["nm", "-D", str(origem)], capture_output=True, text=True, check=True).stdout
    achado = re.search(r"\b(icudt\d+_dat)\b", dinamicos)
    if achado is None:
        raise ValueError(f"{origem.name}: sem o símbolo dos dados do ICU")
    simbolo = achado[1]
    dados = destino.with_suffix(".dat")
    dados.write_bytes(icu_menor(dados_do_icu(origem.read_bytes())))
    fonte = destino.with_suffix(".s")
    fonte.write_text(
        f""".section .rodata
.balign 16
.globl {simbolo}
.type {simbolo}, @object
{simbolo}: .incbin "{dados}"
.size {simbolo}, .-{simbolo}
.section .note.GNU-stack,"",@progbits
""",
        encoding="ascii",
    )
    subprocess.run(
        ["cc", "-shared", "-nostdlib", f"-Wl,-soname,{origem.name}", "-o", str(destino), str(fonte)], check=True
    )


# ------------------------------------------------------------------ o strip


def elf_inteiro(caminho: Path) -> bool:
    """Se cada segmento carregável do ELF de 64 bits ainda está alinhado (o que o carregador do Linux exige)."""
    bruto = caminho.read_bytes()
    if bruto[:5] != b"\x7fELF\x02":
        return False
    (onde,) = struct.unpack_from("<Q", bruto, 32)
    tamanho, quantos = struct.unpack_from("<HH", bruto, 54)
    for k in range(quantos):
        tipo, _, no_arquivo, na_memoria, _, _, _, alinhamento = struct.unpack_from(
            "<IIQQQQQQ", bruto, onde + k * tamanho
        )
        if tipo == 1 and alinhamento > 1 and no_arquivo % alinhamento != na_memoria % alinhamento:
            return False
    return True


def _strip(origem: Path, destino: Path) -> None:
    opcoes = ["--strip-unneeded"]
    if origem.name.startswith("libpython"):
        secoes = subprocess.run(["readelf", "-SW", str(origem)], capture_output=True, text=True, check=True).stdout
        sobras = set(re.findall(r"\s(\.rela?\.(?!dyn\b|plt\b)\S+)\s", secoes))
        opcoes = ["--strip-all", *(f"--remove-section={s}" for s in sorted(sobras))]
    subprocess.run(["strip", *opcoes, "-o", str(destino), str(origem)], check=True, capture_output=True)


def enxugar(binarios: Iterable[tuple[str, str, str]], obra: Path) -> list[tuple[str, str, str]]:
    """Os ``binaries`` do PyInstaller com as cópias menores no lugar das que encolhem (os originais, que são do ambiente,
    não mudam)."""
    shutil.rmtree(obra, ignore_errors=True)
    obra.mkdir(parents=True)
    prontos, antes, depois = [], 0, 0
    for k, (no_pacote, origem, tipo) in enumerate(binarios):
        if tipo == "SYMLINK":
            prontos.append((no_pacote, origem, tipo))
            continue
        caminho = Path(origem)
        tamanho = caminho.stat().st_size
        if tipo in ("BINARY", "EXTENSION") and tamanho >= MENOR_QUE_VALE and not NAO_MEXER.search(caminho.name):
            menor = obra / f"{k}-{caminho.name}"
            try:
                (_icu if caminho.name.startswith("libicudata") else _strip)(caminho, menor)
            except (subprocess.CalledProcessError, FileNotFoundError, ValueError) as e:
                print(f"enxugar: {caminho.name} fica como veio ({e})")
            else:
                if elf_inteiro(menor) and menor.stat().st_size < tamanho:
                    shutil.copymode(caminho, menor)
                    origem = str(menor)
        antes, depois = antes + tamanho, depois + Path(origem).stat().st_size
        prontos.append((no_pacote, origem, tipo))
    print(f"enxugar: as bibliotecas foram de {antes / 1e6:.0f} para {depois / 1e6:.0f} MB")
    return prontos


# ------------------------------------------------------------------ as cópias repetidas

REPETIDAS = re.compile(r"^(?P<nome>lib(Xau|xcb|gfortran|quadmath|lzma|zstd))(-[0-9a-f]{8})*\.so\.(?P<versao>\d+)")
"""As bibliotecas de interface estável que valem por uma só. As das imagens e das fontes ficam de fora: cada dono conta
com a versão e com as opções da sua."""


def _simbolos(caminho: Path, quais: str) -> set[str]:
    """Os símbolos dinâmicos, com a versão (``_gfortran_abort@GFORTRAN_8``): os que ele define ou os que ele pede."""
    saida = subprocess.run(["nm", "-D", quais, str(caminho)], capture_output=True, text=True, check=False).stdout
    return {linha.split()[-1].replace("@@", "@") for linha in saida.splitlines() if linha.strip()}


def sem_repetidas(binarios: Iterable[tuple[str, str, str]]) -> list[tuple[str, str, str]]:
    """Os ``binaries`` com cada cópia repetida trocada por um atalho (``SYMLINK``) para a que fica."""
    binarios = list(binarios)
    grupos: dict[tuple[str, str], list[tuple[str, str, str]]] = {}
    for entrada in binarios:
        no_pacote, _, tipo = entrada
        if tipo == "BINARY" and "/" not in no_pacote and (m := REPETIDAS.match(no_pacote)):
            grupos.setdefault((m["nome"], m["versao"]), []).append(entrada)
    grupos = {chave: copias for chave, copias in grupos.items() if len(copias) > 1}
    if not grupos:
        return binarios
    pedidos = {
        origem: (precisa_de(Path(origem)), _simbolos(Path(origem), "--undefined-only"))
        for _, origem, tipo in binarios
        if tipo in ("BINARY", "EXTENSION")
    }
    atalhos: dict[str, str] = {}
    for copias in grupos.values():
        define = {no_pacote: _simbolos(Path(origem), "--defined-only") for no_pacote, origem, _ in copias}
        pede = {
            no_pacote: {s for donos, todos in pedidos.values() if no_pacote in donos for s in todos} & define[no_pacote]
            for no_pacote in define
        }
        tamanhos = {no_pacote: Path(origem).stat().st_size for no_pacote, origem, _ in copias}
        for fica in sorted(define, key=tamanhos.__getitem__):  # a menor que serve a todos
            if all(pede[outra] <= define[fica] for outra in define):
                atalhos |= {outra: fica for outra in define if outra != fica}
                break
    print("enxugar: repetidas", ", ".join(f"{a} → {b}" for a, b in sorted(atalhos.items())) or "nenhuma")
    return [(n, atalhos[n], "SYMLINK") if n in atalhos else (n, origem, tipo) for n, origem, tipo in binarios]


# ------------------------------------------------------------------ as dependências


def precisa_de(caminho: Path) -> set[str]:
    """As bibliotecas que um ELF pede ao carregador (os ``NEEDED``)."""
    saida = subprocess.run(["readelf", "-d", str(caminho)], capture_output=True, text=True, check=False).stdout
    return set(re.findall(r"\(NEEDED\).*\[(.+?)\]", saida))


def conferir_dependencias(ficam: Iterable[tuple[str, str, str]], saem: Iterable[tuple[str, str, str]]) -> None:
    """Levanta se uma biblioteca que ficou precisa de uma que saiu (um plugin do Qt deixaria de abrir em silêncio)."""
    fora = {Path(no_pacote).name for no_pacote, *_ in saem}
    faltas = [
        f"{no_pacote} precisa de {', '.join(sorted(pedidas))}"
        for no_pacote, origem, tipo in ficam
        if tipo in ("BINARY", "EXTENSION") and (pedidas := precisa_de(Path(origem)) & fora)
    ]
    if faltas:
        raise SystemExit("a receita tirou bibliotecas que fazem falta:\n  " + "\n  ".join(faltas))
