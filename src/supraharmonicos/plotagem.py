"""Plotagem de forma de onda e espectro (matplotlib).

Único módulo do pacote que importa ``matplotlib`` -- quem não plota (conversão,
exportação HDF5, testes unitários de DSP) não paga o custo de importá-lo.

Depende de: ``constantes``, ``sinal_em_blocos``."""

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from .constantes import GRANDEZA_TENSAO, NOMES_GRANDEZA, UNIDADE_GRANDEZA
from .sinal_em_blocos import BLOCO, Sinal, SinalEmBlocos

log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 8. Plotagem
# ---------------------------------------------------------------------------

# A forma de onda mostra TODAS as amostras do intervalo, por padrão. Só com --simplificar (ou --max-pontos N) ela
# vira a envoltória mín/máx de MAX_PONTOS_TEMPO pontos, que desenha uma captura de 10 min a 100 kS/s (60 milhões de
# amostras) em segundos, em vez de ~30 s e ~4 GB de RAM. Acima de AVISO_PONTOS amostras por canal, o adc_tool lembra
# dessa opção.
MAX_PONTOS_TEMPO = 20_000
AVISO_PONTOS = 5_000_000

# Com até tantas amostras visíveis, cada uma ganha um marcador: dá para ver onde o sinal foi amostrado (com 10
# amostras por ciclo, um tom de 10 kHz a 100 kS/s, as retas entre elas parecem um polígono, não a senoide).
MAX_PONTOS_COM_MARCADOR = 400

# O Agg desenha um caminho longo em pedaços: sem isso, uma linha de milhões de pontos pode estourar o limite dele
# ("Exceeded cell block limit"). Não muda o traço.
plt.rcParams["agg.path.chunksize"] = 20_000


def pontos_para_plot(
    y: Sinal, fs: float, fator_tempo: float, max_pontos: int | None = None
) -> tuple[np.ndarray, np.ndarray]:
    """(tempo, valores) para desenhar ``y``. Sem ``max_pontos``, ou até ele, o próprio sinal. Acima, a envoltória: o
    sinal é dividido em ``max_pontos // 2`` colunas e cada uma vira dois pontos, o mínimo e o máximo, ligados por uma
    linha (como no modo de pico de um osciloscópio: nenhum pico some). As amostras que sobram no fim (menos que uma
    coluna) entram numa última coluna. Ampliada, a envoltória é um zigue-zague entre os extremos, não as amostras:
    por isso :func:`desenhar_forma_de_onda` refaz o trecho visível a cada zoom. Um ``SinalEmBlocos`` é lido algumas
    colunas por vez."""
    n = len(y)
    if max_pontos is None or n <= max_pontos:
        return np.arange(n) / fs * fator_tempo, np.asarray(y)
    colunas = max(max_pontos // 2, 1)
    por_coluna = n // colunas
    minimos, maximos = np.empty(colunas, dtype=y.dtype), np.empty(colunas, dtype=y.dtype)
    por_vez = max(1, BLOCO // por_coluna)
    for a in range(0, colunas, por_vez):
        b = min(colunas, a + por_vez)
        cheias = y[a * por_coluna : b * por_coluna].reshape(b - a, por_coluna)
        minimos[a:b], maximos[a:b] = cheias.min(axis=1), cheias.max(axis=1)
    inicios = np.arange(colunas) * por_coluna
    if colunas * por_coluna < n:
        resto = y[colunas * por_coluna :]
        minimos, maximos = np.append(minimos, resto.min()), np.append(maximos, resto.max())
        inicios = np.append(inicios, colunas * por_coluna)
    tempo = np.repeat(inicios / fs * fator_tempo, 2)
    valores = np.empty(2 * len(minimos), dtype=y.dtype)
    valores[0::2], valores[1::2] = minimos, maximos
    return tempo, valores


def trecho_visivel(n: int, fs: float, fator_tempo: float, x0: float, x1: float) -> tuple[int, int]:
    """Índices [i0, i1) das amostras entre os instantes ``x0`` e ``x1`` (na unidade do eixo), com uma amostra de
    margem de cada lado, para a linha chegar às bordas."""
    i0 = max(int(np.floor(x0 * fs / fator_tempo)) - 1, 0)
    i1 = min(int(np.ceil(x1 * fs / fator_tempo)) + 2, n)
    return i0, max(i1, i0)


def desenhar_forma_de_onda(ax, y: Sinal, fs: float, fator_tempo: float, max_pontos: int | None = None, **estilo):
    """Desenha ``y`` em ``ax`` (todas as amostras, ou a envoltória com ``max_pontos``) e liga o zoom da janela ao
    trecho visível. A cada mudança dos limites do eixo X (zoom, arrasto, "casa"): com a envoltória, o trecho é
    refeito, com as amostras de verdade quando cabem em ``max_pontos``; e, com até MAX_PONTOS_COM_MARCADOR amostras
    visíveis, cada uma ganha um marcador (numa linha à parte, só com elas: marcar milhões de pontos seria lento)."""
    (linha,) = ax.plot(*pontos_para_plot(y, fs, fator_tempo, max_pontos), **estilo)
    (marcas,) = ax.plot([], [], linestyle="none", marker="o", markersize=3, color=linha.get_color(), label="_nolegend_")
    envoltoria = max_pontos is not None and len(y) > max_pontos

    def redesenhar(eixo):
        i0, i1 = trecho_visivel(len(y), fs, fator_tempo, *eixo.get_xlim())
        if envoltoria:
            visivel = y.trecho(i0, i1) if isinstance(y, SinalEmBlocos) else y[i0:i1]
            tempo, valores = pontos_para_plot(visivel, fs, fator_tempo, max_pontos)
            linha.set_data(tempo + i0 / fs * fator_tempo, valores)
        if 0 < i1 - i0 <= MAX_PONTOS_COM_MARCADOR:
            marcas.set_data(np.arange(i0, i1) / fs * fator_tempo, y[i0:i1])
        else:
            marcas.set_data([], [])

    ax.callbacks.connect("xlim_changed", redesenhar)
    return linha


def escolher_unidade_tempo(duracao_s: float):
    if duracao_s < 2.0:
        return 1000.0, "Tempo (ms)"
    return 1.0, "Tempo (s)"


def rotulo_eixo_grandeza(canais: list[int], grandeza_por_canal: dict[int, int]) -> str:
    """Rótulo do eixo Y da forma de onda no tempo, a partir da grandeza de
    cada canal em 'canais' -- 'Tensão (V)', 'Corrente (A)' ou
    'Temperatura (°C)' quando todos os canais plotados juntos compartilham
    a mesma grandeza; um rótulo genérico com aviso único (ver chamador em
    main()) quando misturados no mesmo eixo (--layout-canais sobrepostos
    com grandezas diferentes -- fisicamente estranho de sobrepor, mas não
    impedido)."""
    grandezas_presentes = {grandeza_por_canal.get(c, GRANDEZA_TENSAO) for c in canais}
    if len(grandezas_presentes) == 1:
        g = next(iter(grandezas_presentes))
        return f"{NOMES_GRANDEZA.get(g, 'Valor').capitalize()} ({UNIDADE_GRANDEZA.get(g, '?')})"
    return "Valor (unidades mistas -- ver rótulo de cada canal)"


def plotar_multicanal(
    tensoes_por_canal: Mapping[int, Sinal],
    fs_efetiva: float,
    idx_inicio_arquivo: int,
    infos_espectro: dict | None,
    titulo_arquivo: str,
    caminho_saida: Path | None,
    layout: str,
    rotulo_espectro_y: str,
    limite_inferior_db: float | None,
    grandeza_por_canal: dict[int, int] | None = None,
    idx_fim_arquivo: int | None = None,
    max_pontos: int | None = None,
) -> None:
    """Plota forma de onda e, se disponível, espectro(s) de 1+ canais. Um
    canal pode ter até 2 espectros simultâneos (--fft e --welch, chaves
    "ciclo"/"welch" em infos_espectro[canal]) -- plotados como curvas
    distintas no mesmo eixo, já que respondem perguntas diferentes
    (fundamental/harmônicos vs. conteúdo de banda larga não estacionário).

    'grandeza_por_canal' (opcional -- None mantém o rótulo histórico
    "Tensão (V)" para compatibilidade) rotula o eixo Y no tempo conforme a
    grandeza real de cada canal (tensão/corrente/temperatura), em vez de
    assumir sempre tensão -- ver rotulo_eixo_grandeza().

    'idx_inicio_arquivo'/'idx_fim_arquivo': o trecho, em amostras BRUTAS do arquivo (com N canais, N
    amostras brutas por instante), só para os títulos. Sem o fim, ele é deduzido com 1 canal.

    'max_pontos': None (padrão) desenha todas as amostras; um número, a envoltória mín/máx com esse tanto de pontos
    por canal (--simplificar, --max-pontos)."""
    canais = list(tensoes_por_canal.keys())
    n = len(tensoes_por_canal[canais[0]])
    fator_tempo, rotulo_tempo = escolher_unidade_tempo(n / fs_efetiva)
    _avisar_dos_pontos(n, max_pontos)
    pagina = _PaginaDoPlot(
        sinais=tensoes_por_canal,
        canais=canais,
        fs=fs_efetiva,
        fator_tempo=fator_tempo,
        rotulo_tempo=rotulo_tempo,
        espectros=infos_espectro,
        trecho=f"{idx_inicio_arquivo}..{idx_inicio_arquivo + n if idx_fim_arquivo is None else idx_fim_arquivo}",
        titulo=titulo_arquivo,
        rotulo_espectro_y=rotulo_espectro_y,
        limite_inferior_db=limite_inferior_db,
        grandezas={c: GRANDEZA_TENSAO for c in canais} if grandeza_por_canal is None else grandeza_por_canal,
        max_pontos=max_pontos,
        cores=plt.rcParams["axes.prop_cycle"].by_key()["color"],
    )
    juntos = len(canais) == 1 or layout == "sobrepostos"
    fig = _plotar_juntos(pagina) if juntos else _plotar_separados(pagina)
    if caminho_saida is not None:
        fig.savefig(caminho_saida, dpi=150)
        log.info(f"Gráfico salvo em '{caminho_saida}'.")
    else:
        plt.show()
    plt.close(
        fig
    )  # o pyplot guarda toda figura aberta: sem isto, quem chama várias vezes (notebook, testes) acumula memória


ESTILO_DO_METODO = {"ciclo": "-", "welch": "--"}


@dataclass(frozen=True)
class _PaginaDoPlot:
    """O que os dois leiautes de :func:`plotar_multicanal` desenham."""

    sinais: Mapping[int, Sinal]
    canais: list[int]
    fs: float
    fator_tempo: float
    rotulo_tempo: str
    espectros: dict | None
    trecho: str
    titulo: str
    rotulo_espectro_y: str
    limite_inferior_db: float | None
    grandezas: dict[int, int]
    max_pontos: int | None
    cores: list[str]

    def cor(self, i: int) -> str:
        return self.cores[i % len(self.cores)]

    def forma_de_onda(self, ax, canal: int, **estilo) -> None:
        desenhar_forma_de_onda(
            ax, self.sinais[canal], self.fs, self.fator_tempo, self.max_pontos, linewidth=1.0, **estilo
        )

    def janela_do_ciclo(self, ax, info: dict, cor: str, rotulo: str) -> None:
        """A sombra, na forma de onda, do trecho que o espectro de ciclo usou."""
        comeco, fim = (info[k] / self.fs * self.fator_tempo for k in ("idx_inicio_local", "idx_fim_local"))
        ax.axvspan(comeco, fim, color=cor, alpha=0.20, label=rotulo)

    def eixo_do_tempo(self, ax, canais: list[int], titulo: str) -> None:
        ax.set_title(titulo)
        ax.set_xlabel(self.rotulo_tempo)
        ax.set_ylabel(rotulo_eixo_grandeza(canais, self.grandezas))
        ax.grid(True, alpha=0.4)

    def eixo_do_espectro(self, ax) -> None:
        ax.set_xlabel("Frequência (Hz)")
        ax.set_ylabel(self.rotulo_espectro_y)
        ax.grid(True, which="both", ls="-", alpha=0.4)
        ax.set_xlim(0, (self.fs / 2.0) * 1.10)
        if self.limite_inferior_db is not None:
            ax.set_ylim(bottom=self.limite_inferior_db)


def _avisar_dos_pontos(n: int, max_pontos: int | None) -> None:
    if max_pontos is not None and n > max_pontos:
        log.info(
            f"Forma de onda: {n} amostras por canal desenhadas como envoltória mín/máx de {max_pontos} pontos "
            f"(nenhum pico some). Na janela, o zoom mostra as amostras de verdade; sem --simplificar/--max-pontos, "
            f"todas são desenhadas."
        )
    elif n > AVISO_PONTOS:
        log.info(
            f"Forma de onda: desenhando todas as {n} amostras por canal, o que pode demorar e usar muita memória; "
            f"--simplificar desenha a envoltória mín/máx (rápida, nenhum pico some)."
        )


def _curvas_do_espectro(ax, metodos: dict, cor: str, rotulos: dict[str, str | None]) -> None:
    for metodo, info in metodos.items():
        ax.plot(
            info["freqs"],
            info["amplitude_db"],
            color=cor,
            linewidth=1.2,
            linestyle=ESTILO_DO_METODO[metodo],
            label=rotulos[metodo],
        )


def _plotar_juntos(p: _PaginaDoPlot):
    """Um canal só, ou todos sobrepostos: a forma de onda em cima e, com os espectros, eles embaixo."""
    um = len(p.canais) == 1
    if p.espectros is None:
        fig, ax_tempo = plt.subplots(figsize=(10, 5))
        ax_espectro = None
    else:
        fig, (ax_tempo, ax_espectro) = plt.subplots(2, 1, figsize=(10, 8))
    for i, canal in enumerate(p.canais):
        p.forma_de_onda(ax_tempo, canal, color="tab:green" if um else p.cor(i), label=None if um else f"Canal {canal}")
    titulo = f"Forma de onda -- amostras {p.trecho} de '{p.titulo}'"
    p.eixo_do_tempo(ax_tempo, p.canais, titulo if um else f"{titulo} (canais {p.canais}, sobrepostos)")
    if p.espectros is not None and ax_espectro is not None:
        _sombras_dos_ciclos(ax_tempo, p, p.espectros)
        _espectros_juntos(ax_espectro, p, p.espectros)
    plt.tight_layout()
    return fig


def _sombras_dos_ciclos(ax, p: _PaginaDoPlot, espectros: dict) -> None:
    um = len(p.canais) == 1
    com_ciclo = [(i, c, espectros[c]["ciclo"]) for i, c in enumerate(p.canais) if espectros[c].get("ciclo") is not None]
    for i, canal, info in com_ciclo:
        rotulo = f"Janela do ciclo ({info['n_ciclos']} ciclo(s))" if um else f"Janela ciclo canal {canal}"
        p.janela_do_ciclo(ax, info, "tab:orange" if um else p.cor(i), rotulo)
    if com_ciclo:
        ax.legend(loc="upper right", fontsize=9 if um else 8)


def _espectros_juntos(ax, p: _PaginaDoPlot, espectros: dict) -> None:
    um, primeiro = len(p.canais) == 1, espectros[p.canais[0]]
    for i, canal in enumerate(p.canais):
        metodos = espectros[canal]
        if um:
            rotulos = {m: m if len(metodos) > 1 else None for m in metodos}
        else:
            rotulos = {m: f"Canal {canal} ({m})" for m in metodos}
        _curvas_do_espectro(ax, metodos, "tab:blue" if um else p.cor(i), rotulos)
    if um and len(primeiro) == 1:
        metodo, info = next(iter(primeiro.items()))
        if metodo == "ciclo":
            detalhe = f"(ciclo) -- f0 = {info['f0']:.3f} Hz | {info['n_ciclos']} ciclo(s)"
        else:
            detalhe = f"(Welch) -- {info['n_segmentos']} segmento(s) médios"
        ax.set_title(f"Espectro {detalhe} | janela: {info['janela']}")
    else:
        ax.set_title(f"Espectro -- canais {p.canais}")
        ax.legend(loc="upper right", fontsize=8)
    p.eixo_do_espectro(ax)


def _plotar_separados(p: _PaginaDoPlot):
    """Uma linha por canal: a forma de onda e, ao lado, os espectros dele."""
    n_colunas = 1 if p.espectros is None else 2
    tamanho = (6.5 * n_colunas, 3.2 * len(p.canais))
    fig, eixos = plt.subplots(len(p.canais), n_colunas, figsize=tamanho, squeeze=False)
    for i, canal in enumerate(p.canais):
        p.forma_de_onda(eixos[i, 0], canal, color=p.cor(i))
        p.eixo_do_tempo(eixos[i, 0], [canal], f"Canal {canal} -- amostras brutas {p.trecho}")
        if p.espectros is not None:
            _espectro_do_canal(eixos[i, 0], eixos[i, 1], p, canal, p.espectros[canal], p.cor(i))
    fig.suptitle(f"'{p.titulo}' -- canais {p.canais} (separados)")
    plt.tight_layout(rect=(0, 0, 1, 0.97))
    return fig


def _espectro_do_canal(ax_tempo, ax_espectro, p: _PaginaDoPlot, canal: int, metodos: dict, cor: str) -> None:
    titulo, ciclo = f"Canal {canal}", metodos.get("ciclo")
    if ciclo is not None:
        p.janela_do_ciclo(ax_tempo, ciclo, cor, f"Janela do ciclo ({ciclo['n_ciclos']} ciclo(s))")
        ax_tempo.legend(loc="upper right", fontsize=8)
        titulo += f" -- f0 = {ciclo['f0']:.3f} Hz | {ciclo['n_ciclos']} ciclo(s)"
    _curvas_do_espectro(ax_espectro, metodos, cor, {m: m if len(metodos) > 1 else None for m in metodos})
    if len(metodos) > 1:
        ax_espectro.legend(loc="upper right", fontsize=8)
    ax_espectro.set_title(titulo)
    p.eixo_do_espectro(ax_espectro)


def _salvar_ou_mostrar(fig, caminho_saida: Path | None) -> None:
    if caminho_saida is not None:
        fig.savefig(caminho_saida, dpi=150)
        log.info(f"Gráfico salvo em '{caminho_saida}'.")
    else:
        plt.show()
    plt.close(fig)


def plotar_espectrogramas(
    dados_por_canal: dict[int, dict],
    titulo_arquivo: str,
    caminho_saida: Path | None,
    rotulo_nivel: str,
    rotulo_janela: str | None,
) -> None:
    """Um espectrograma por canal (tempo × frequência, cor = nível em dB), um abaixo do outro."""
    canais = list(dados_por_canal)
    fig, eixos = plt.subplots(len(canais), 1, figsize=(11, 3.6 * len(canais)), squeeze=False)
    for ax, canal in zip(eixos[:, 0], canais):
        d = dados_por_canal[canal]
        nivel = d["db"]
        piso = np.percentile(nivel, 5)  # o piso de ruído não vira uma cor saturada
        malha = ax.pcolormesh(
            d["t"],
            d["f"] / 1000.0,
            nivel.T,
            shading="nearest",
            cmap="viridis",
            vmin=piso,
            vmax=float(nivel.max()),
            rasterized=True,
        )
        fig.colorbar(malha, ax=ax, label=rotulo_nivel)
        ax.set_ylabel("Frequência (kHz)")
        ax.set_title(f"Canal {canal}" if len(canais) > 1 else f"Espectrograma -- '{titulo_arquivo}'")
    eixos[-1, 0].set_xlabel("Tempo (s)")
    if len(canais) > 1:
        fig.suptitle(f"Espectrograma -- '{titulo_arquivo}'" + (f" | janela {rotulo_janela}" if rotulo_janela else ""))
    plt.tight_layout()
    _salvar_ou_mostrar(fig, caminho_saida)


def plotar_bandas_iec(
    bandas_por_canal: dict, unidade_por_canal: dict[int, str], titulo_arquivo: str, caminho_saida: Path | None
) -> None:
    """Para cada canal: o máximo, o P95 e o RMS de cada banda de 200 Hz (dB re 1 unidade, RMS), e a série no tempo
    das bandas como mapa de cor."""
    canais = list(bandas_por_canal)
    fig, eixos = plt.subplots(len(canais), 2, figsize=(13, 3.8 * len(canais)), squeeze=False)
    for (ax_est, ax_tempo), canal in zip(eixos, canais):
        b = bandas_por_canal[canal]
        u = unidade_por_canal[canal]
        est = b.estatisticas()
        db = {k: 20 * np.log10(np.maximum(v, 1e-12)) for k, v in est.items()}
        ax_est.step(b.centros_hz / 1000.0, db["maximo"], where="mid", label="máximo", color="tab:red")
        ax_est.step(b.centros_hz / 1000.0, db["p95"], where="mid", label="P95", color="tab:orange")
        ax_est.step(b.centros_hz / 1000.0, db["rms"], where="mid", label="RMS das janelas", color="tab:blue")
        for nome, estilo in (("3s", "--"), ("10min", ":")):
            if nome in b.agregados:
                p95 = 20 * np.log10(np.maximum(b.estatisticas(nome)["p95"], 1e-12))
                ax_est.step(
                    b.centros_hz / 1000.0,
                    p95,
                    where="mid",
                    label=f"P95 dos valores de {nome}",
                    color="tab:purple",
                    linestyle=estilo,
                )
        ax_est.set_xlabel("Centro da banda (kHz)")
        ax_est.set_ylabel(f"Nível por banda (dB{u}, RMS)")
        ax_est.grid(True, alpha=0.4)
        ax_est.legend(fontsize=8)
        ax_est.set_title(f"Canal {canal}: bandas de {b.largura_hz:g} Hz, {b.descricao_janelas()}", fontsize=9)
        nivel = 20 * np.log10(np.maximum(b.niveis, 1e-12))
        malha = ax_tempo.pcolormesh(
            b.tempos_s,
            b.centros_hz / 1000.0,
            nivel.T,
            shading="nearest",
            cmap="viridis",
            vmin=np.percentile(nivel, 5),
            vmax=float(nivel.max()),
            rasterized=True,
        )
        fig.colorbar(malha, ax=ax_tempo, label=f"dB{u}")
        ax_tempo.set_xlabel("Tempo (s)")
        ax_tempo.set_ylabel("Centro da banda (kHz)")
        ax_tempo.set_title("Série no tempo")
    fig.suptitle(f"Bandas IEC 61000-4-7 (anexo B) -- '{titulo_arquivo}'")
    plt.tight_layout(rect=(0, 0, 1, 0.96))
    _salvar_ou_mostrar(fig, caminho_saida)
