# %% [markdown]
# # Comparar antes e depois de um filtro
#
# Um filtro de EMI foi posto na entrada de um inversor. Quanto ele tirou, e em que faixa? São duas capturas da corrente, uma
# antes e uma depois, e a comparação banda a banda da IEC 61000-4-7 (200 Hz de largura, de 2 a 150 kHz).
#
# As duas capturas são sintéticas: o filtro daqui atenua 20 dB em 16 kHz, 30 dB em 48 kHz e nada em 3 kHz.

# %%
import matplotlib.pyplot as plt
import numpy as np
import supraharmonicos.api as api

sin = api.sinteticos


def gravar(nome, rms_3k, rms_16k, rms_48k):
    corrente = sin.SinalSintetico(
        taxa_hz=400_000,
        duracao_s=1.0,
        rms=5.0,
        tons=(sin.Tom(3_000, rms_3k), sin.Tom(16_000, rms_16k), sin.Tom(48_000, rms_48k)),
        ruido_rms=0.0005,
        semente=2,
    )
    sin.gravar([sin.CanalSintetico("corrente", corrente, "A")], nome)


gravar("antes.h5", 0.020, 0.150, 0.060)
gravar("depois.h5", 0.020, 0.015, 0.0019)

# %% [markdown]
# ## A mesma análise nas duas
#
# O resultado traz as `medidas` (um número e a unidade) e a `tabela` (as colunas, prontas para o pandas ou para um CSV).

# %%
resultados = {}
for nome in ("antes", "depois"):
    entrada = api.entrada_do_canal(api.abrir_captura(f"{nome}.h5"), 0)
    resultados[nome] = api.analisar("bandas", entrada, freq_min=2_000, freq_max=150_000)
resultados["antes"]

# %%
colunas = list(resultados["antes"].tabela)
colunas

# %% [markdown]
# ## Quanto o filtro tirou

# %%
centro = resultados["antes"].tabela[colunas[0]]
antes, depois = (resultados[n].tabela[colunas[1]] for n in ("antes", "depois"))
maiores = np.argsort(antes)[-3:]
for k in sorted(maiores):
    print(
        f"{centro[k] / 1000:6.1f} kHz: {1000 * antes[k]:7.2f} mA → {1000 * depois[k]:6.2f} mA, "
        f"{20 * np.log10(depois[k] / antes[k]):+6.1f} dB"
    )

# %%
figura, eixo = plt.subplots()
eixo.semilogy(centro / 1000, 1000 * antes, label="antes")
eixo.semilogy(centro / 1000, 1000 * depois, label="depois")
eixo.set(xlabel="frequência (kHz)", ylabel="corrente por banda de 200 Hz (mA)", xlim=(2, 80))
eixo.legend()

# %% [markdown]
# ## Cuidados com capturas de verdade
#
# - **A mesma carga nas duas**: a emissão de um inversor muda com a potência. Anote a corrente da fundamental de cada captura.
# - **A mesma faixa do ADC e a mesma sonda**: a diferença fica só do filtro.
# - **Abaixo do piso de ruído, a atenuação é um mínimo**: se a banda "depois" já é só ruído, escreva "pelo menos X dB".
#
# Para muitas capturas, a mesma comparação sai de uma [receita do lote](../guia/scripts.md), sem programar.
