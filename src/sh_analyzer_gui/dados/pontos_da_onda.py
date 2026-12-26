"""Os pontos da onda para o ímã e para medir ciclos (docs/plan-v1.5.md, IMA-02 e CUR-01): onde a fundamental cruza o
zero, onde ela tem o pico e em que instante ela está em cada ângulo. Sem Qt.

**Por que os da fundamental:** a corrente de uma carga eletrônica cruza o zero várias vezes por ciclo (a emissão, o
ruído), e o maior valor dela muda de lugar a cada ciclo. A fundamental tem um zero subindo e um pico por ciclo, sempre
no mesmo ponto da onda.

**A conta:** o fasor da fundamental numa janela de Hann de :data:`CICLOS_DA_JANELA` ciclos, que anda pelo trecho. Os
zeros da resposta dessa janela caem no DC e em todos os harmônicos, que por isso não entram na fase (um passa-baixa
deixa passar parte do 3º, e ele desloca o zero). A fase do fasor dá os instantes; duas somas acumuladas fazem a janela
andar em tempo linear.

Nas bordas da captura, onde a janela não cabe, a fase segue com a frequência do ciclo vizinho.

**De quem são os pontos** se escolhe (:class:`Referencia`): da fundamental, de um harmônico, do sinal filtrado até uma
frequência ou do sinal como está.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np
from supraharmonicos.api import ErroSHAN, cruzamentos_da_fundamental

from .tipos_de_vista import N_

FREQ_MIN, FREQ_MAX = 45.0, 65.0
CICLOS_DA_JANELA = 2.0
MARGEM_CICLOS = 5.0
"""Quantos ciclos além do trecho pedido a conta lê de cada lado."""
MINIMO_DE_CICLOS = 3.0
FRACAO_MINIMA = 1e-3
"""Uma fundamental menor que isto do sinal inteiro não é uma (é o ruído dentro da busca)."""
POR_CICLO = 32  # em quantos instantes por ciclo a fase é calculada
MAXIMO_DE_AMOSTRAS = 1 << 21
"""O trecho mais longo de uma conta (10 s a 200 kS/s)."""
NO_PONTO_S = 1e-8
"""A até isto de um zero, o instante é o dele (o cursor que o ímã pôs ali, com o arredondamento das contas)."""
SEM_A_REDE = N_("o trecho não tem uma fundamental entre 45 e 65 Hz")

TIPOS_DE_REFERENCIA = {
    "fundamental": N_("Fundamental"),
    "harmonico": N_("Um harmônico"),
    "filtrado": N_("O sinal filtrado"),
    "sinal": N_("O sinal como está"),
}


class SemPontos(ValueError):
    """O trecho não tem a onda pedida; a mensagem diz por quê."""


@dataclass(frozen=True)
class Referencia:
    """De quem são os zeros e os picos."""

    tipo: str = "fundamental"
    ordem: int = 3  # a do harmônico
    corte_hz: float = 2000.0  # o do filtro

    def __post_init__(self) -> None:
        if self.tipo not in TIPOS_DE_REFERENCIA:
            raise ValueError(f"referência desconhecida: {self.tipo!r} (use {', '.join(TIPOS_DE_REFERENCIA)})")
        if isinstance(self.ordem, bool) or not isinstance(self.ordem, int) or not 2 <= self.ordem <= 50:
            raise ValueError(f"a ordem do harmônico vai de 2 a 50: {self.ordem!r}")
        if not (isinstance(self.corte_hz, (int, float)) and math.isfinite(self.corte_hz) and self.corte_hz > 0):
            raise ValueError(f"a frequência do filtro tem de ser positiva: {self.corte_hz!r}")


_VAZIO = np.empty(0)


@dataclass(frozen=True)
class PontosDaOnda:
    """Os pontos, em segundos no tempo do traço, e a curva deles para o desenho (``t``, ``y``)."""

    referencia: Referencia
    t: np.ndarray
    y: np.ndarray
    subindo: np.ndarray
    descendo: np.ndarray
    picos: np.ndarray
    vales: np.ndarray
    f1_hz: float | None = None  # a frequência média da onda no trecho (só da fundamental e dos harmônicos)
    u_do_zero_s: float | None = None  # a incerteza padrão do instante de um zero (o ruído)
    # Da fundamental e dos harmônicos, em cada ``t``: a fase, em ciclos contados de um zero subindo, a amplitude e o nível.
    fase: np.ndarray = field(default_factory=lambda: _VAZIO)
    amplitude: np.ndarray = field(default_factory=lambda: _VAZIO)
    nivel: np.ndarray = field(default_factory=lambda: _VAZIO)

    def y_em(self, t) -> np.ndarray:
        """O valor da curva nos instantes ``t``."""
        t = np.asarray(t, dtype=float)
        if not len(self.fase):
            return np.interp(t, self.t, self.y)
        nivel, amplitude, fase = (np.interp(t, self.t, v) for v in (self.nivel, self.amplitude, self.fase))
        return nivel + amplitude * np.sin(2 * np.pi * fase)

    def angulos(self, passo_graus: float) -> tuple[np.ndarray, np.ndarray]:
        """Os instantes em que a onda passa por cada múltiplo de ``passo_graus`` (0° é o zero subindo, 90° o pico) e o
        ângulo de cada um, de 0 a 360."""
        if len(self.fase) < 2 or passo_graus <= 0:
            return _VAZIO, _VAZIO
        passo = passo_graus / 360.0
        k = np.arange(math.ceil(self.fase[0] / passo - 1e-9), math.floor(self.fase[-1] / passo + 1e-9) + 1)
        return np.interp(k * passo, self.fase, self.t), np.round((k * passo_graus) % 360.0, 6)

    def ciclos_entre(self, a: float, b: float) -> int:
        """Quantos ciclos há entre ``a`` e ``b``, se os dois são o mesmo ponto da onda (dois zeros subindo, dois
        picos...); 0 se não são."""
        for pontos in (self.subindo, self.descendo, self.picos, self.vales):
            if len(pontos) < 2:
                continue
            i, j = (int(np.argmin(np.abs(pontos - t))) for t in (a, b))
            if i != j and abs(pontos[i] - a) < NO_PONTO_S and abs(pontos[j] - b) < NO_PONTO_S:
                return abs(j - i)
        return 0

    def fase_em(self, t: float) -> float | None:
        """A fase da onda no instante ``t``, em graus (0 a 360; 0 é o zero subindo). ``None`` fora do trecho."""
        if len(self.fase) < 2 or not self.t[0] <= t <= self.t[-1]:
            return None
        return float(np.interp(t, self.t, self.fase) * 360.0 % 360.0)


# ---------------------------------------------------------------------- a fundamental e os harmônicos


class _JanelaQueAnda:
    """As somas de um trecho vezes uma janela de Hann de ``largura`` amostras, centrada em cada um dos ``centros`` (com
    fração), por somas acumuladas: cada amostra ocupa o intervalo de meia para cada lado dela."""

    def __init__(self, x: np.ndarray, largura: float, centros: np.ndarray):
        self.x, self.largura, self.centros = x, largura, centros
        self.n = np.arange(len(x), dtype=float)
        self.giro = np.exp((2j * np.pi / largura) * self.n)
        self.fase = np.exp((-2j * np.pi / largura) * centros)
        posicao = np.clip(np.stack([centros - largura / 2, centros + largura / 2]) + 0.5, 0.0, len(x))
        self.inteiro = np.minimum(posicao.astype(np.int64), len(x) - 1)
        self.resto = posicao - self.inteiro

    def _soma(self, v: np.ndarray) -> np.ndarray:
        acumulada = np.concatenate([np.zeros(1, v.dtype), np.cumsum(v)])
        a, b = acumulada[self.inteiro] + self.resto * v[self.inteiro]
        return b - a

    def fasor(self, w: float) -> np.ndarray:
        """A amplitude de pico e a fase da componente de ``w`` radianos por amostra."""
        z = self.x * np.exp(-1j * w * self.n)
        soma = 0.5 * self._soma(z)
        soma += 0.25 * (self.fase * self._soma(z * self.giro) + np.conj(self.fase) * self._soma(z * np.conj(self.giro)))
        return 4.0 * soma / self.largura

    def media(self) -> np.ndarray:
        soma = 0.5 * self._soma(self.x) + 0.5 * np.real(self.fase * self._soma(self.x * self.giro))
        return 2.0 * soma / self.largura


def _centros(n: int, taxa: float, f1: float, por_ciclo: int) -> np.ndarray:
    largura = CICLOS_DA_JANELA * taxa / f1
    a, b = largura / 2, n - 1 - largura / 2
    if b <= a:
        raise SemPontos(N_("o trecho tem menos de 3 ciclos da rede"))
    return np.linspace(a, b, max(2, math.ceil((b - a) * f1 / taxa * por_ciclo) + 1))


def _mais_leve(x: np.ndarray, taxa: float) -> tuple[np.ndarray, float]:
    """O trecho em médias de blocos, a ~6 kHz: basta para achar a frequência, e custa dezenas de vezes menos."""
    bloco = max(1, int(taxa // 6000))
    n = len(x) // bloco
    return (x[: n * bloco].reshape(n, bloco).mean(axis=1), taxa / bloco) if bloco > 1 else (x, taxa)


def _frequencia(x: np.ndarray, taxa: float) -> float:
    """A frequência da fundamental do trecho: a dos cruzamentos por zero, refinada pela inclinação da fase."""
    x, taxa = _mais_leve(x, taxa)
    try:
        _, f = cruzamentos_da_fundamental(x, taxa, FREQ_MIN, FREQ_MAX)
    except ErroSHAN:
        raise SemPontos(SEM_A_REDE) from None
    for _ in range(2):
        centros = _centros(len(x), taxa, f, 8)
        fase = np.unwrap(np.angle(_JanelaQueAnda(x, CICLOS_DA_JANELA * taxa / f, centros).fasor(2 * np.pi * f / taxa)))
        f += _inclinacao(centros / taxa, fase) / (2 * np.pi)
        if not 0.9 * FREQ_MIN <= f <= 1.1 * FREQ_MAX:
            raise SemPontos(SEM_A_REDE)
    return f


def _inclinacao(x: np.ndarray, y: np.ndarray) -> float:
    dx = x - x.mean()
    return float(np.dot(dx, y - y.mean()) / np.dot(dx, dx))


def _da_rede(x: np.ndarray, taxa: float, referencia: Referencia) -> PontosDaOnda:
    if len(x) < MINIMO_DE_CICLOS * taxa / FREQ_MAX:
        raise SemPontos(N_("o trecho tem menos de 3 ciclos da rede"))
    x = np.asarray(x, dtype=float)
    media = float(np.mean(x))
    x = x - media  # as somas acumuladas de um DC grande perderiam os algarismos do que interessa
    f1 = _frequencia(x, taxa)
    ordem = referencia.ordem if referencia.tipo == "harmonico" else 1
    if ordem * f1 >= 0.45 * taxa:
        raise SemPontos(N_("o harmônico pedido passa da metade da taxa de amostragem"))
    centros = _centros(len(x), taxa, f1, POR_CICLO * ordem)
    janela = _JanelaQueAnda(x, CICLOS_DA_JANELA * taxa / f1, centros)
    inclinacao = ordem * f1 / taxa  # ciclos por amostra
    fasor = janela.fasor(2 * np.pi * inclinacao)
    amplitude, nivel = np.abs(fasor), janela.media()
    if not float(np.median(amplitude)) > FRACAO_MINIMA * math.sqrt(2) * float(np.std(x)):
        raise SemPontos(SEM_A_REDE if ordem == 1 else N_("o trecho não tem o harmônico pedido"))
    # Em ciclos, contados do zero subindo: o cosseno está um quarto de volta à frente dele.
    fase = inclinacao * centros + np.unwrap(np.angle(fasor)) / (2 * np.pi) + 0.25
    # Até as bordas do trecho, com a frequência, a amplitude e o nível do ciclo vizinho.
    grade = np.linspace(0, len(x) - 1, max(2, math.ceil((len(x) - 1) * inclinacao * POR_CICLO) + 1))
    dentro = np.interp(grade, centros, fase)
    dentro = np.where(grade < centros[0], fase[0] + (grade - centros[0]) * inclinacao, dentro)
    dentro = np.where(grade > centros[-1], fase[-1] + (grade - centros[-1]) * inclinacao, dentro)
    nivel, amplitude = media + np.interp(grade, centros, nivel), np.interp(grade, centros, amplitude)

    def em(fracao: float) -> np.ndarray:
        k = np.arange(math.ceil(dentro[0] - fracao - 1e-12), math.floor(dentro[-1] - fracao + 1e-12) + 1)
        return np.interp(k + fracao, dentro, grade) / taxa

    subindo = em(0.0)
    da_conta = subindo[(subindo >= centros[0] / taxa) & (subindo <= centros[-1] / taxa)]  # sem os das bordas
    return PontosDaOnda(
        referencia,
        grade / taxa,
        nivel + amplitude * np.sin(2 * np.pi * dentro),
        subindo,
        em(0.5),
        em(0.25),
        em(0.75),
        _inclinacao(centros / taxa, fase),
        _incerteza_do_zero(da_conta),
        dentro,
        amplitude,
        nivel,
    )


def _incerteza_do_zero(zeros: np.ndarray) -> float | None:
    """O desvio dos zeros em volta de uma frequência que anda devagar (uma parábola nos instantes): o ruído de cada um.
    ``None`` com poucos para dizer."""
    n = len(zeros)
    if n < 6:
        return None
    k = np.arange(n) - (n - 1) / 2
    resto = zeros - zeros.mean() - np.polyval(np.polyfit(k, zeros - zeros.mean(), 2), k)
    return float(math.sqrt(np.sum(resto**2) / (n - 3)))


# ---------------------------------------------------------------------- o sinal, filtrado ou como está


def _do_sinal(x: np.ndarray, taxa: float, referencia: Referencia) -> PontosDaOnda:
    x = np.asarray(x, dtype=float)
    if len(x) < 16:
        raise SemPontos(N_("o trecho tem poucas amostras"))
    if referencia.tipo == "filtrado":
        if referencia.corte_hz >= 0.45 * taxa:
            raise SemPontos(N_("a frequência do filtro passa da metade da taxa de amostragem"))
        from scipy.signal import butter, sosfiltfilt

        x = sosfiltfilt(butter(4, referencia.corte_hz / (taxa / 2), output="sos"), x)
    nivel = float(np.mean(x))
    acima = x >= nivel
    trocas = np.flatnonzero(acima[1:] != acima[:-1])
    zeros = trocas + (nivel - x[trocas]) / (x[trocas + 1] - x[trocas])
    sobe = acima[trocas + 1]
    picos, vales = [], []
    for a, b in zip(trocas[:-1], trocas[1:]):  # entre dois zeros, o extremo da meia onda
        meia = x[a + 1 : b + 1]
        if acima[a + 1]:
            picos.append(a + 1 + int(np.argmax(meia)))
        else:
            vales.append(a + 1 + int(np.argmin(meia)))
    n = np.arange(len(x)) / taxa
    return PontosDaOnda(
        referencia,
        n,
        x,
        zeros[sobe] / taxa,
        zeros[~sobe] / taxa,
        np.asarray(picos, dtype=float) / taxa,
        np.asarray(vales, dtype=float) / taxa,
    )


def fase_entre(p: PontosDaOnda, q: PontosDaOnda, instantes: list[tuple[float, float]]) -> float | None:
    """A fase de ``q`` em relação a ``p``, em graus (de −180 a 180; negativa: ``q`` atrasada), na média dos ``instantes``
    (cada um, no tempo de ``p`` e no de ``q``). ``None`` se um deles está fora de uma das ondas."""
    a, b = np.asarray(instantes, dtype=float).T
    for onda, t in ((p, a), (q, b)):
        if len(onda.fase) < 2 or t.min() < onda.t[0] or t.max() > onda.t[-1]:
            return None
    ciclos = np.interp(b, q.t, q.fase) - np.interp(a, p.t, p.fase)
    volta = float(np.mean(ciclos))
    return (volta - round(volta)) * 360.0


def achar(valores: np.ndarray, taxa_hz: float, referencia: Referencia = Referencia(), t0: float = 0.0) -> PontosDaOnda:
    """Os pontos da onda de ``valores`` (a primeira amostra em ``t0`` s). Levanta :class:`SemPontos` com o motivo."""
    valores = np.asarray(valores)
    if len(valores) > MAXIMO_DE_AMOSTRAS:
        raise SemPontos(N_("o trecho é longo demais: aproxime o zoom"))
    if not np.isfinite(valores).all():
        raise SemPontos(N_("o trecho tem amostras sem valor"))
    p = (_da_rede if referencia.tipo in ("fundamental", "harmonico") else _do_sinal)(valores, taxa_hz, referencia)
    if not t0:
        return p
    andados = {campo: getattr(p, campo) + t0 for campo in ("t", "subindo", "descendo", "picos", "vales")}
    return replace(p, **andados)


__all__ = ["MARGEM_CICLOS", "PontosDaOnda", "Referencia", "SemPontos", "TIPOS_DE_REFERENCIA", "achar", "fase_entre"]
