"""O código QR de um texto (o "modelo 2" da norma ISO/IEC 18004), sem Qt e sem outra biblioteca: o endereço do artigo ou dos
dados num pôster (docs/plan-v1.5.md, FIG-03).

O texto vai em bytes (UTF-8), que todo leitor entende, na menor das 40 versões em que cabe, com a correção de erros
escolhida (:data:`CORRECOES`), e com a máscara de menor penalidade. O resultado é a matriz dos quadrados escuros, sem a
margem clara em volta, que quem desenha põe (:data:`MARGEM`, quatro quadrados).
"""

from __future__ import annotations

from functools import lru_cache

import numpy as np

MARGEM = 4
"""A margem clara que a norma pede em volta, em quadrados."""
CORRECOES = {"L": "7 %", "M": "15 %", "Q": "25 %", "H": "30 %"}
"""Quanto do código pode estar sujo ou tapado e ele ainda se lê."""
_NIVEL = {"L": 1, "M": 0, "Q": 3, "H": 2}
_CORRETORES_POR_BLOCO = {
    "L": (
        7,
        10,
        15,
        20,
        26,
        18,
        20,
        24,
        30,
        18,
        20,
        24,
        26,
        30,
        22,
        24,
        28,
        30,
        28,
        28,
        28,
        28,
        30,
        30,
        26,
        28,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
    ),  # fmt: skip
    "M": (
        10,
        16,
        26,
        18,
        24,
        16,
        18,
        22,
        22,
        26,
        30,
        22,
        22,
        24,
        24,
        28,
        28,
        26,
        26,
        26,
        26,
        28,
        28,
        28,
        28,
        28,
        28,
        28,
        28,
        28,
        28,
        28,
        28,
        28,
        28,
        28,
        28,
        28,
        28,
        28,
    ),  # fmt: skip
    "Q": (
        13,
        22,
        18,
        26,
        18,
        24,
        18,
        22,
        20,
        24,
        28,
        26,
        24,
        20,
        30,
        24,
        28,
        28,
        26,
        30,
        28,
        30,
        30,
        30,
        30,
        28,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
    ),  # fmt: skip
    "H": (
        17,
        28,
        22,
        16,
        22,
        28,
        26,
        26,
        24,
        28,
        24,
        28,
        22,
        24,
        24,
        30,
        28,
        28,
        26,
        28,
        30,
        24,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
        30,
    ),  # fmt: skip
}
_BLOCOS = {
    "L": (
        1,
        1,
        1,
        1,
        1,
        2,
        2,
        2,
        2,
        4,
        4,
        4,
        4,
        4,
        6,
        6,
        6,
        6,
        7,
        8,
        8,
        9,
        9,
        10,
        12,
        12,
        12,
        13,
        14,
        15,
        16,
        17,
        18,
        19,
        19,
        20,
        21,
        22,
        24,
        25,
    ),  # fmt: skip
    "M": (
        1,
        1,
        1,
        2,
        2,
        4,
        4,
        4,
        5,
        5,
        5,
        8,
        9,
        9,
        10,
        10,
        11,
        13,
        14,
        16,
        17,
        17,
        18,
        20,
        21,
        23,
        25,
        26,
        28,
        29,
        31,
        33,
        35,
        37,
        38,
        40,
        43,
        45,
        47,
        49,
    ),  # fmt: skip
    "Q": (
        1,
        1,
        2,
        2,
        4,
        4,
        6,
        6,
        8,
        8,
        8,
        10,
        12,
        16,
        12,
        17,
        16,
        18,
        21,
        20,
        23,
        23,
        25,
        27,
        29,
        34,
        34,
        35,
        38,
        40,
        43,
        45,
        48,
        51,
        53,
        56,
        59,
        62,
        65,
        68,
    ),  # fmt: skip
    "H": (
        1,
        1,
        2,
        4,
        4,
        4,
        5,
        6,
        8,
        8,
        11,
        11,
        16,
        16,
        18,
        16,
        19,
        21,
        25,
        25,
        25,
        34,
        30,
        32,
        35,
        37,
        40,
        42,
        45,
        48,
        51,
        54,
        57,
        60,
        63,
        66,
        70,
        74,
        77,
        81,
    ),  # fmt: skip
}


class NaoCabeNoCodigo(ValueError):
    """O texto passa do que o maior código leva."""


def _quadrados_de_dados(versao: int) -> int:
    """Quantos quadrados sobram para os dados e a correção (sem os desenhos fixos e os avisos do formato)."""
    n = (16 * versao + 128) * versao + 64
    if versao >= 2:
        alinhamentos = versao // 7 + 2
        n -= (25 * alinhamentos - 10) * alinhamentos - 55
        if versao >= 7:
            n -= 36
    return n


def capacidade(versao: int, correcao: str) -> int:
    """Os bytes de dados (com o cabeçalho) da versão."""
    v = versao - 1
    return _quadrados_de_dados(versao) // 8 - _CORRETORES_POR_BLOCO[correcao][v] * _BLOCOS[correcao][v]


def _produto(a: int, b: int) -> int:
    """O produto no corpo de Galois de 256 elementos (o polinômio 0x11d da norma)."""
    z = 0
    for i in reversed(range(8)):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((b >> i) & 1) * a
    return z


@lru_cache(maxsize=40)
def _gerador(grau: int) -> tuple[int, ...]:
    saida = [0] * (grau - 1) + [1]
    raiz = 1
    for _ in range(grau):
        for j in range(grau):
            saida[j] = _produto(saida[j], raiz)
            if j + 1 < grau:
                saida[j] ^= saida[j + 1]
        raiz = _produto(raiz, 2)
    return tuple(saida)


def corretores(dados: bytes, grau: int) -> bytes:
    """Os ``grau`` bytes de Reed-Solomon de um bloco."""
    gerador, resto = _gerador(grau), [0] * grau
    for b in dados:
        fator = b ^ resto.pop(0)
        resto.append(0)
        for i, coeficiente in enumerate(gerador):
            resto[i] ^= _produto(coeficiente, fator)
    return bytes(resto)


def _os_bytes(texto: str, correcao: str) -> tuple[int, bytes]:
    """A versão em que o texto cabe, e os bytes de dados dela, com o cabeçalho e o enchimento."""
    conteudo = texto.encode("utf-8")
    for versao in range(1, 41):
        bits_do_tamanho = 8 if versao < 10 else 16
        cabe = capacidade(versao, correcao)
        if 4 + bits_do_tamanho + 8 * len(conteudo) <= 8 * cabe:
            break
    else:
        raise NaoCabeNoCodigo(
            f"o texto tem {len(conteudo)} bytes, e o maior código leva {capacidade(40, correcao) - 3}"
        )
    bits = f"0100{len(conteudo):0{bits_do_tamanho}b}" + "".join(f"{b:08b}" for b in conteudo)
    bits += "0" * min(4, 8 * cabe - len(bits))
    bits += "0" * (-len(bits) % 8)
    saida = bytearray(int(bits[i : i + 8], 2) for i in range(0, len(bits), 8))
    for k in range(cabe - len(saida)):
        saida.append(0xEC if k % 2 == 0 else 0x11)
    return versao, bytes(saida)


def _com_a_correcao(versao: int, correcao: str, dados: bytes) -> bytes:
    """Os dados e os corretores, com os blocos intercalados."""
    n_blocos, grau = _BLOCOS[correcao][versao - 1], _CORRETORES_POR_BLOCO[correcao][versao - 1]
    total = _quadrados_de_dados(versao) // 8
    curtos = n_blocos - total % n_blocos
    tamanho = total // n_blocos - grau
    blocos, k = [], 0
    for i in range(n_blocos):
        n = tamanho + (0 if i < curtos else 1)
        blocos.append(dados[k : k + n])
        k += n
    saida = bytearray()
    for i in range(tamanho + 1):
        saida += bytes(b[i] for b in blocos if i < len(b))
    for coluna in zip(*(corretores(b, grau) for b in blocos), strict=True):
        saida += bytes(coluna)
    return bytes(saida)


def _alinhamentos(versao: int) -> list[int]:
    """As linhas (e as colunas) do meio dos quadradinhos de alinhamento."""
    if versao == 1:
        return []
    n = versao // 7 + 2
    passo = 26 if versao == 32 else (versao * 4 + n * 2 + 1) // (n * 2 - 2) * 2
    return [6] + [versao * 4 + 10 - i * passo for i in reversed(range(n - 1))]


def _os_fixos(versao: int) -> tuple[np.ndarray, np.ndarray]:
    """Os desenhos que não mudam com o texto, e onde eles estão (o que os dados não ocupam)."""
    lado = 17 + 4 * versao
    m, fixo = np.zeros((lado, lado), dtype=bool), np.zeros((lado, lado), dtype=bool)
    m[6, ::2] = m[::2, 6] = True  # as linhas de tempo
    fixo[6, :] = fixo[:, 6] = True
    distancia = np.maximum(*np.abs(np.mgrid[-4:5, -4:5]))
    olho = (distancia != 2) & (distancia != 4)
    for cy, cx in ((3, 3), (3, lado - 4), (lado - 4, 3)):
        y0, x0 = max(cy - 4, 0), max(cx - 4, 0)
        y1, x1 = min(cy + 5, lado), min(cx + 5, lado)
        m[y0:y1, x0:x1] = olho[y0 - cy + 4 : y1 - cy + 4, x0 - cx + 4 : x1 - cx + 4]
        fixo[y0:y1, x0:x1] = True
    meios = _alinhamentos(versao)
    for i, cy in enumerate(meios):
        for j, cx in enumerate(meios):
            if (i, j) in ((0, 0), (0, len(meios) - 1), (len(meios) - 1, 0)):
                continue  # em cima de um olho
            m[cy - 2 : cy + 3, cx - 2 : cx + 3] = np.maximum(*np.abs(np.mgrid[-2:3, -2:3])) != 1
            fixo[cy - 2 : cy + 3, cx - 2 : cx + 3] = True
    fixo[:9, :9] = fixo[:9, lado - 8 :] = fixo[lado - 8 :, :9] = True  # os avisos do formato
    if versao >= 7:
        resto = versao
        for _ in range(12):
            resto = (resto << 1) ^ ((resto >> 11) * 0x1F25)
        bits = versao << 12 | resto
        for i in range(18):
            a, b = lado - 11 + i % 3, i // 3
            m[a, b] = m[b, a] = bool((bits >> i) & 1)
            fixo[a, b] = fixo[b, a] = True
    return m, fixo


def _por_o_formato(m: np.ndarray, correcao: str, mascara: int) -> None:
    dados = _NIVEL[correcao] << 3 | mascara
    resto = dados
    for _ in range(10):
        resto = (resto << 1) ^ ((resto >> 9) * 0x537)
    bits = (dados << 10 | resto) ^ 0x5412
    lado = len(m)
    b = [bool((bits >> i) & 1) for i in range(15)]
    for i in range(6):
        m[i, 8] = b[i]
    m[7, 8], m[8, 8], m[8, 7] = b[6], b[7], b[8]
    for i in range(9, 15):
        m[8, 14 - i] = b[i]
    for i in range(8):
        m[8, lado - 1 - i] = b[i]
    for i in range(8, 15):
        m[lado - 15 + i, 8] = b[i]
    m[lado - 8, 8] = True


def _por_os_dados(m: np.ndarray, fixo: np.ndarray, conteudo: bytes) -> None:
    """Os bits em ziguezague, de dois em dois, da direita para a esquerda."""
    lado, i, n = len(m), 0, 8 * len(conteudo)
    for direita in range(lado - 1, 0, -2):
        coluna = direita if direita > 6 else direita - 1  # a linha de tempo da vertical fica de fora
        subindo = ((direita + 1) & 2) == 0
        for v in range(lado):
            y = lado - 1 - v if subindo else v
            for x in (coluna, coluna - 1):
                if not fixo[y, x] and i < n:
                    m[y, x] = bool((conteudo[i >> 3] >> (7 - (i & 7))) & 1)
                    i += 1


def _mascaras(lado: int) -> list[np.ndarray]:
    y, x = np.mgrid[0:lado, 0:lado]
    return [
        (x + y) % 2 == 0,
        y % 2 == 0,
        x % 3 == 0,
        (x + y) % 3 == 0,
        (x // 3 + y // 2) % 2 == 0,
        x * y % 2 + x * y % 3 == 0,
        (x * y % 2 + x * y % 3) % 2 == 0,
        ((x + y) % 2 + x * y % 3) % 2 == 0,
    ]


def _penalidade(m: np.ndarray) -> int:
    """O quanto a matriz atrapalha o leitor: as faixas longas de uma cor, os blocos, os falsos olhos e o desequilíbrio."""
    total, lado = 0, len(m)
    procurados = (
        np.array([1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0], dtype=bool),
        np.array([0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1], dtype=bool),
    )
    for a in (m, m.T):
        for linha in a:
            mudancas = np.flatnonzero(np.concatenate([[True], linha[1:] != linha[:-1], [True]]))
            faixas = np.diff(mudancas)
            total += int((faixas[faixas >= 5] - 2).sum())
        janelas = np.lib.stride_tricks.sliding_window_view(a, 11, axis=1)
        for p in procurados:
            total += 40 * int((janelas == p).all(axis=2).sum())
    blocos = (m[1:, 1:] == m[:-1, 1:]) & (m[1:, 1:] == m[1:, :-1]) & (m[1:, 1:] == m[:-1, :-1])
    total += 3 * int(blocos.sum())
    escuros = int(m.sum())
    total += 10 * (
        int(np.ceil(abs(escuros * 20 - lado * lado * 10) / (lado * lado))) - 1 if escuros * 2 != lado**2 else 0
    )
    return total


@lru_cache(maxsize=32)
def matriz(texto: str, correcao: str = "M", mascara: int | None = None) -> np.ndarray:
    """Os quadrados do código (``True``: escuro), sem a margem. ``mascara``: uma das 8, ou a de menor penalidade."""
    if correcao not in CORRECOES:
        raise ValueError(f"correção desconhecida: {correcao!r} (use {', '.join(CORRECOES)})")
    versao, dados = _os_bytes(texto, correcao)
    base, fixo = _os_fixos(versao)
    _por_os_dados(base, fixo, _com_a_correcao(versao, correcao, dados))
    candidatas = []
    for k, tampa in enumerate(_mascaras(len(base))):
        if mascara is not None and k != mascara:
            continue
        m = base ^ (tampa & ~fixo)
        _por_o_formato(m, correcao, k)
        candidatas.append((_penalidade(m), k, m))
    saida = min(candidatas, key=lambda c: c[:2])[2]
    saida.setflags(write=False)
    return saida


def contornos(m: np.ndarray) -> list[list[tuple[int, int]]]:
    """As bordas das manchas escuras, cada uma um polígono fechado em ``(x, y)`` de quadrados, com os buracos ao contrário:
    um desenho só, sem as riscas claras que apareceriam entre um quadrado e outro."""
    cheia = np.pad(m.astype(np.int8), 1)
    segue: dict[tuple[int, int], list[tuple[int, int]]] = {}

    def por(ys, xs, de, para) -> None:
        for y, x in zip(ys.tolist(), xs.tolist(), strict=True):
            segue.setdefault((x + de[0], y + de[1]), []).append((x + para[0], y + para[1]))

    dentro = cheia[1:-1, 1:-1] == 1
    por(*np.nonzero(dentro & (cheia[:-2, 1:-1] == 0)), (0, 0), (1, 0))  # em cima, para a direita
    por(*np.nonzero(dentro & (cheia[1:-1, 2:] == 0)), (1, 0), (1, 1))  # à direita, para baixo
    por(*np.nonzero(dentro & (cheia[2:, 1:-1] == 0)), (1, 1), (0, 1))  # embaixo, para a esquerda
    por(*np.nonzero(dentro & (cheia[1:-1, :-2] == 0)), (0, 1), (0, 0))  # à esquerda, para cima
    saida = []
    while segue:
        inicio = next(iter(segue))
        volta, atual, direcao = [], inicio, None
        while True:
            opcoes = segue[atual]
            escolha = opcoes[0]
            if len(opcoes) > 1 and direcao is not None:  # num canto que dois quadrados dividem, o que vira à direita
                escolha = next(
                    (p for p in opcoes if (p[0] - atual[0], p[1] - atual[1]) == (-direcao[1], direcao[0])), escolha
                )
            opcoes.remove(escolha)
            if not opcoes:
                del segue[atual]
            nova = (escolha[0] - atual[0], escolha[1] - atual[1])
            if nova != direcao:
                volta.append(atual)
            atual, direcao = escolha, nova
            if atual == inicio:
                break
        saida.append(volta)
    return saida


__all__ = ["CORRECOES", "MARGEM", "NaoCabeNoCodigo", "capacidade", "contornos", "corretores", "matriz"]
