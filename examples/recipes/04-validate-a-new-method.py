# %% [markdown]
# # Validar um método novo com o gerador
#
# Um método de medir supraharmônicos só vale depois de acertar um sinal de resposta conhecida. O gerador dá o sinal exato; a
# repetição, com outro ruído de cada vez, separa o **viés** (o erro que não some com a média) da **dispersão**.
#
# O método do exemplo é o mais simples: filtrar de 9 a 150 kHz e tirar o RMS.

# %%
import matplotlib.pyplot as plt
import numpy as np
import supraharmonicos.api as api


@api.analise("RMS de 9 a 150 kHz", id="rms_9_150", parametros={"ordem": 4})
def rms_9_150(entrada, ordem):
    filtrado = api.filtrar(entrada.sinal, entrada.taxa_hz, "passa_faixa", (9_000, 150_000), ordem=ordem)
    borda = int(0.01 * entrada.taxa_hz)  # o transitório do filtro, nas duas pontas
    return {"rms": (float(np.sqrt(np.mean(np.square(filtrado[borda:-borda])))), entrada.unidade)}


# %% [markdown]
# Registrado com o `@api.analise`, o método aparece junto dos outros, no lote e, como [extensão](../guia/extensoes.md), na
# interface.
#
# ## O sinal conhecido
#
# A tomada com três tons na faixa. O valor certo é a raiz da soma dos quadrados dos três.

# %%
sin = api.sinteticos
TONS = (sin.Tom(12_000, rms=0.30), sin.Tom(40_000, rms=0.20), sin.Tom(90_000, rms=0.10))
CERTO = float(np.sqrt(sum(t.rms**2 for t in TONS)))


def medir(semente, ruido_rms):
    sinal = sin.SinalSintetico(
        taxa_hz=400_000, duracao_s=0.2, rms=127.0, tons=TONS, ruido_rms=ruido_rms, semente=semente
    )
    nome = f"s{semente}.h5"
    sin.gravar([sin.CanalSintetico("tomada", sinal, "V")], nome)
    r = api.analisar("ext_rms_9_150", api.entrada_do_canal(api.abrir_captura(nome), 0))
    return r.medidas["rms"][0]


print(f"o valor certo: {CERTO:.5f} V")
print(f"sem ruído:     {medir(0, 0.0):.5f} V")

# %% [markdown]
# ## O viés e a dispersão, com ruído

# %%
niveis = np.array([0.0, 0.02, 0.05, 0.10, 0.20])
medias, desvios = [], []
for nivel in niveis:
    v = np.array([medir(s, float(nivel)) for s in range(12)])
    medias.append(v.mean())
    desvios.append(v.std(ddof=1))
    print(
        f"ruído {nivel:4.2f} V: viés {100 * (v.mean() / CERTO - 1):+6.2f} %, dispersão {100 * v.std(ddof=1) / CERTO:.3f} %"
    )

# %%
figura, eixo = plt.subplots()
eixo.errorbar(niveis, 100 * (np.array(medias) / CERTO - 1), 200 * np.array(desvios) / CERTO, marker="o", capsize=3)
eixo.axhline(0, color="0.5", lw=0.8)
eixo.set(xlabel="ruído da medição, em RMS (V)", ylabel="erro (%), com 2 desvios")

# %% [markdown]
# ## O que se aprende
#
# A dispersão é pequena em todos os casos: repetir a medição dá quase o mesmo número. O erro está no **viés**, e são dois:
#
# - **sem ruído, o método mede a menos**: o filtro já atenua o tom de 12 kHz, perto demais do corte de 9 kHz;
# - **com ruído, mede a mais**: o ruído da faixa inteira soma ao sinal.
#
# Os dois têm sinais contrários. Entre 0,10 e 0,20 V de ruído eles se cancelam, e ali o método **parece** certo: quem o
# conferisse só com uma captura daquela bancada o aprovaria. A média de mais capturas não corrige nenhum dos dois.
#
# O caminho: um filtro de ordem maior (troque `ordem` e rode de novo), o desconto do ruído de uma captura com a entrada em
# curto, ou medir tom a tom, como faz o [Medir os tons](../guia/tons.md).
