# %% [markdown]
# # O relatório da IEC 61000-4-30
#
# Os índices de qualidade da tensão em janelas de 12 ciclos (10 em 50 Hz), com os intervalos que têm um evento marcados. A
# captura daqui tem um afundamento de 5 ciclos a 60 % da tensão e um transitório, em instantes conhecidos.

# %%
import matplotlib.pyplot as plt
import supraharmonicos.api as api

sin = api.sinteticos
tensao = sin.SinalSintetico(
    taxa_hz=100_000,
    duracao_s=10.0,
    rms=127.0,
    harmonicos=(sin.Harmonico(3, 2.0), sin.Harmonico(5, 4.0)),
    afundamentos=(sin.Afundamento(inicio_s=4.0, duracao_s=5 / 60, nivel_pct=60.0),),
    transitorios=(sin.Transitorio(inicio_s=7.0, duracao_s=0.0005, frequencia_hz=5_000, pico=80.0),),
    ruido_rms=0.02,
    semente=3,
)
sin.gravar([sin.CanalSintetico("tensão", tensao, "V")], "rede.h5")
entrada = api.entrada_do_canal(api.abrir_captura("rede.h5"), 0)

# %% [markdown]
# ## Os índices
#
# A frequência, o RMS, o THD e os supraharmônicos de cada janela, e o resumo. Os números valem para uma janela inteira; um
# afundamento aparece nos eventos.

# %%
indices = api.analisar("qualidade", entrada)
indices

# %%
colunas = list(indices.tabela)
print(*colunas, sep="\n")

# %% [markdown]
# ## Os eventos

# %%
from collections import Counter

eventos = api.analisar("eventos", entrada).completo
print(Counter(e.tipo for e in eventos))
for evento in eventos:
    if evento.tipo != "descontinuidade":
        print(f"{evento.inicio_s:8.4f} s  {evento.tipo}, {1000 * evento.duracao_s:.1f} ms: {evento.detalhe}")

# %%
tempo = indices.tabela[colunas[0]]
rms = next(v for nome, v in indices.tabela.items() if nome.lower().startswith("rms"))
figura, eixo = plt.subplots()
eixo.plot(tempo, rms, marker="o", ms=3)
eixo.set(xlabel="tempo (s)", ylabel="RMS de cada janela (V)")

# %% [markdown]
# O afundamento dura 83 ms, menos que os 200 ms de uma janela: ela mostra uma queda menor que os 40 % de verdade. Por isso os
# eventos usam o RMS de um ciclo, atualizado a cada meio ciclo, e a janela do afundamento vai marcada e fica fora das
# estatísticas. O instante e a duração dele têm a resolução desse RMS, meio ciclo (8,3 ms).
#
# O transitório de 5 kHz aparece duas vezes: como supraharmônicos, na janela em que está, e como saltos fora da forma de onda.
#
# ## O relatório pronto
#
# Na interface, **Relatório…** põe estes números, os eventos e a conferência com os limites num documento HTML. O que a norma
# pede de uma semana de medição sai da **Campanha**, com uma captura por intervalo.
