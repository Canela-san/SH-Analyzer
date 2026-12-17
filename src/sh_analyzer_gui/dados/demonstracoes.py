"""As demonstrações do modo didático (CIE-08): três sinais do gerador (CIE-07), cada um com as vistas já arrumadas para
uma lição. O guia explica e tem o botão "Abrir no SH-Analyzer" de cada uma (o link ``sh-analyzer:demonstracao/<id>``,
que o leitor do guia abre); a paleta de comandos também as tem.

- **A janela e o vazamento:** um tom no meio de dois bins da FFT, com a janela retangular. A energia escorre pelo
  espectro inteiro; trocada a janela no inspetor, o pé do pico desce.
- **O aliasing:** um tom de 13 kHz, amostrado a 400 kS/s e a 20 kS/s, nas mesmas vistas. As amostras lentas caem sobre a
  onda rápida, mas desenham uma de 7 kHz, e o espectro dela mostra o pico ali.
- **A resolução e o tempo:** dois tons a 30 Hz um do outro, no Welch de 200 Hz: um pico só. Com a resolução abaixo de
  30 Hz eles se separam, e cada segmento fica mais longo (menos médias, um espectro mais ruidoso).

Os arquivos são gerados uma vez, na pasta do cache, com as receitas no nome da pasta: uma receita que muda gera outra.
"""

from __future__ import annotations

import functools
import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from .espectros import N_

if TYPE_CHECKING:
    from supraharmonicos.api import sinteticos as sin

ESQUEMA = "sh-analyzer"
CAMINHO_DO_LINK = "demonstracao/"

TITULOS: dict[str, str] = {
    "vazamento": N_("A janela e o vazamento"),
    "aliasing": N_("O aliasing"),
    "resolucao": N_("A resolução e o tempo"),
}
"""As demonstrações, pelo id (o do link e o da ação ``demonstracao_<id>``). Só os títulos: as receitas carregam o
gerador (e o h5py), que a partida do aplicativo não precisa."""


@dataclass(frozen=True)
class Demonstracao:
    """Uma lição: as capturas (o nome e a receita de cada uma), as opções do espectro que mudam e o trecho da vista de
    tempo (``None``: o da captura inteira)."""

    id: str
    titulo: str
    capturas: tuple[tuple[str, sin.SinalSintetico], ...]
    espectro: dict[str, object]
    trecho_s: tuple[float, float] | None = None


@functools.cache
def demonstracao(demo_id: str) -> Demonstracao:
    """A demonstração ``demo_id`` (de :data:`TITULOS`), com as receitas."""
    from supraharmonicos.api import sinteticos as sin

    titulo = TITULOS[demo_id]
    # O arquivo guarda códigos de 16 bits, como a placa: sem ruído, um tom puro quantiza em harmônicos espúrios. 0,1 mV
    # (uns 2 LSB) os espalha num piso, como o ruído de um conversor de verdade.
    ruido = 1e-4
    if demo_id == "vazamento":
        # 20 037,5 Hz em 0,2 s: 4 007,5 ciclos, no meio de dois bins de 5 Hz (o pior caso).
        tom = sin.SinalSintetico(rms=0.0, duracao_s=0.2, tons=(sin.Tom(20_037.5, 1.0),), ruido_rms=ruido)
        return Demonstracao(
            demo_id,
            titulo,
            (("Um tom entre dois bins", tom),),
            {"metodo": "fft", "janela": "retangular", "trecho": "captura"},
            (0.0, 0.001),
        )
    if demo_id == "aliasing":
        rapida = sin.SinalSintetico(rms=0.0, duracao_s=0.1, tons=(sin.Tom(13_000, 1.0),), ruido_rms=ruido)
        # O que a placa lenta guarda: sin(2π·13k·n/20k) = sin(2π·7k·n/20k + 180°), as mesmas amostras.
        lenta = sin.SinalSintetico(
            taxa_hz=20_000.0, rms=0.0, duracao_s=0.1, tons=(sin.Tom(7_000, 1.0, fase_graus=180.0),), ruido_rms=ruido
        )
        return Demonstracao(
            demo_id,
            titulo,
            (("13 kHz a 400 kSps", rapida), ("13 kHz a 20 kSps", lenta)),
            {"metodo": "fft", "trecho": "captura", "frequencia_log": True},
            (0.0, 0.001),
        )
    return Demonstracao(
        demo_id,
        titulo,
        (("Dois tons próximos", sin.MODELOS["Dois tons próximos"]),),
        {"metodo": "welch", "resolucao_hz": 200.0, "trecho": "captura"},
    )


def link(demo_id: str) -> str:
    """O link do guia que abre a demonstração."""
    return f"{ESQUEMA}:{CAMINHO_DO_LINK}{demo_id}"


def id_do_link(url: str) -> str | None:
    """A demonstração de um link do guia (None: um link de outro tipo, ou de uma que não existe)."""
    prefixo = f"{ESQUEMA}:{CAMINHO_DO_LINK}"
    if not url.startswith(prefixo):
        return None
    demo_id = url[len(prefixo) :].strip("/")
    return demo_id if demo_id in TITULOS else None


def caminhos(demo: Demonstracao, pasta: Path) -> list[Path]:
    """Onde ficam os arquivos de ``demo`` em ``pasta`` (a do cache): um por captura, numa pasta com as receitas no nome
    (o arquivo leva o nome da captura, que é o que a interface mostra)."""
    receitas = json.dumps([[nome, sinal.para_dict()] for nome, sinal in demo.capturas], sort_keys=True)
    destino = pasta / "demonstracoes" / f"{demo.id}-{hashlib.sha256(receitas.encode()).hexdigest()[:10]}"
    return [destino / f"{nome}.h5" for nome, _sinal in demo.capturas]


def gerar(demo: Demonstracao, pasta: Path, *, versao: str, progresso=None, cancelado=None) -> list[Path]:
    """Os arquivos de ``demo``, gerados só os que faltam (o mesmo sinal dá as mesmas amostras: a semente é fixa)."""
    from supraharmonicos.api import sinteticos as sin

    feitos = caminhos(demo, pasta)
    faltam = [(c, nome, sinal) for c, (nome, sinal) in zip(feitos, demo.capturas, strict=True) if not c.exists()]
    for i, (caminho, nome, sinal) in enumerate(faltam):
        caminho.parent.mkdir(parents=True, exist_ok=True)
        temporario = caminho.with_suffix(".parcial.h5")
        parte = None if progresso is None else (lambda f, i=i: progresso((i + f) / len(faltam)))
        sin.gravar(
            [sin.CanalSintetico(nome, sinal)],
            temporario,
            versao_codigo=f"SH-Analyzer {versao}",
            progresso=parte,
            cancelado=cancelado,
        )
        temporario.replace(caminho)  # um arquivo pela metade (o programa fechado no meio) nunca tem o nome final
    return feitos
