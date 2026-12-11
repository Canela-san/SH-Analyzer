# %% [markdown]
# # A primeira medição em 10 minutos
#
# Do arquivo ao número: abrir uma captura, medir a tensão da rede, achar os supraharmônicos e desenhar o espectro. A captura
# daqui é gerada na hora, com valores conhecidos, para você conferir o que o motor acha. Com a sua, troque só o caminho.

# %%
import matplotlib.pyplot as plt
import supraharmonicos.api as api

sin = api.sinteticos
tomada = sin.SinalSintetico(
    taxa_hz=400_000,
    duracao_s=1.0,
    rms=127.0,
    harmonicos=(sin.Harmonico(3, 2.0), sin.Harmonico(5, 3.0), sin.Harmonico(7, 1.5)),
    tons=(sin.Tom(16_000, rms=0.80), sin.Tom(40_000, rms=0.25), sin.Tom(72_000, rms=0.10)),
    ruido_rms=0.05,
    semente=1,
)
sin.gravar([sin.CanalSintetico("tomada", tomada, "V")], "tomada.h5")

# %% [markdown]
# ## Abrir
#
# O `abrir_captura` lê o `.bin` da placa, o `.csv` e o `.h5`, sem trazer as amostras todas para a memória. Cada canal sabe a
# taxa, a faixa do ADC e a unidade dele.

# %%
captura = api.abrir_captura("tomada.h5")
for canal in captura.canais:
    print(
        f"canal {canal.numero}: {canal.nome}, {canal.taxa_hz:g} Hz, {len(canal.amostras)} amostras, em {canal.unidade}"
    )

# %% [markdown]
# ## Medir no tempo
#
# A `entrada_do_canal` escolhe o canal e o trecho, e o `analisar` faz a conta pelo nome. É a mesma conta da tela.

# %%
entrada = api.entrada_do_canal(captura, 0)
api.analisar("tempo", entrada)

# %% [markdown]
# Pela conta, o RMS deste sinal é a raiz da soma dos quadrados de cada parte:

# %%
partes = [127.0, *(127.0 * p / 100 for p in (2.0, 3.0, 1.5)), 0.80, 0.25, 0.10, 0.05]
print(f"{sum(p**2 for p in partes) ** 0.5:.4f} V")

# %% [markdown]
# ## Achar os supraharmônicos
#
# No modo `tom`, o nível de cada pico é a amplitude da componente; o RMS dela é a amplitude dividida por √2. Os picos acima de
# 2 kHz são os supraharmônicos. Confira com os três que foram gerados: 0,80 V, 0,25 V e 0,10 V.

# %%
espectro = api.espectro(
    entrada.sinal, entrada.taxa_hz, api.ParametrosEspectro(metodo="welch", modo="tom", resolucao_hz=20)
)
for pico in api.picos_principais(espectro, 3):
    print(f"{pico.frequencia_hz / 1000:7.2f} kHz   {10 ** (pico.db / 20) / 2**0.5:.3f} V RMS")

# %%
figura, eixo = plt.subplots()
eixo.semilogx(espectro.freqs_hz[1:], espectro.db[1:], lw=0.8)
eixo.axvspan(2_000, 150_000, color="tab:orange", alpha=0.12, label="supraharmônicos (2 a 150 kHz)")
eixo.set(xlabel="frequência (Hz)", ylabel="nível (dB re 1 V)", xlim=(30, 200_000))
eixo.legend()

# %% [markdown]
# ## O próximo passo
#
# Na interface, o mesmo são três cliques: abrir a captura, plotar o canal e o botão do espectro. O **Gravar como script
# Python…** faz o caminho de volta: escreve um programa como este com o que está na tela.
