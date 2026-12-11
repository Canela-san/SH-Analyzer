# %% [markdown]
# # Do projeto ao artigo
#
# Os números e a figura que vão para o texto, de um jeito que dê para refazer daqui a um ano: a captura, a receita da análise e
# o programa, juntos.

# %%
from pathlib import Path

import matplotlib.pyplot as plt
import supraharmonicos.api as api

sin = api.sinteticos
for carga, rms_16k in (("10W", 0.004), ("50W", 0.011), ("100W", 0.019)):
    corrente = sin.SinalSintetico(
        taxa_hz=200_000, duracao_s=1.0, rms=0.4, tons=(sin.Tom(16_000, rms_16k),), ruido_rms=0.0002, semente=5
    )
    sin.gravar([sin.CanalSintetico("corrente", corrente, "A")], f"led_{carga}.h5")

# %% [markdown]
# ## A receita: o que foi feito, num arquivo
#
# Um TOML com as capturas e as análises. Guarde-o com os dados: é o "Materiais e métodos" que roda.

# %%
RECEITA = """
[entrada]
capturas = ["led_*.h5"]
canais = [0]

[saida]
pasta = "resultados"

[[analise]]
tipo = "tempo"

[[analise]]
tipo = "bandas"
freq_min = 2000.0
freq_max = 95000.0
"""
Path("receita.toml").write_text(RECEITA, encoding="utf-8")
receita = api.ler_receita(Path("receita.toml"))
resumo = api.gravar_lote(receita)
print(*sorted(str(p) for p in Path("resultados").iterdir()), sep="\n")

# %% [markdown]
# O mesmo pela linha de comando: `uv run scripts/adc_tool.py lote receita.toml`. A pasta tem o resumo, a tabela de cada análise
# e uma cópia da receita usada.

# %%
for linha in resumo[:6]:
    print(f"{Path(linha.captura).name:12} {linha.analise:8} {linha.medida:12} {linha.valor:.5g} {linha.unidade}")

# %% [markdown]
# ## A figura, na largura da revista
#
# Uma coluna da IEEE tem 3,5 polegadas (88,9 mm). A figura nasce desse tamanho, para o texto dela sair do tamanho do texto do
# artigo, e em PDF, que não perde qualidade.

# %%
import csv

plt.rcParams.update({"font.size": 8, "axes.linewidth": 0.6, "lines.linewidth": 0.8})
figura, eixo = plt.subplots(figsize=(3.5, 2.2))
for carga in ("100W", "50W", "10W"):
    arquivo = next(Path("resultados").glob(f"led_{carga}*bandas*.csv"))
    with arquivo.open(encoding="utf-8", newline="") as f:
        linhas = list(csv.reader(f))
    centro, rms = zip(*((float(a), float(b)) for a, b, *_ in linhas[1:]), strict=True)
    eixo.semilogy([c / 1000 for c in centro], [1000 * r for r in rms], label=carga.replace("W", " W"))
eixo.set(xlabel="Frequência (kHz)", ylabel="Corrente por banda (mA)", xlim=(12, 20))
eixo.legend(frameon=False)
figura.savefig("led.pdf", bbox_inches="tight")

# %% [markdown]
# ## O que guardar junto do artigo
#
# - as capturas (o `compactar_amostras.py` as guarda sem perda, com o SHA-256 de cada uma);
# - a `receita.toml` e este programa;
# - a versão do SH-Analyzer: ela está no cabeçalho de cada CSV.
#
# Na interface, a figura exportada como **pacote reproduzível** junta tudo num `.zip`, e o **Publicar os dados…** monta o
# depósito para o Zenodo ou o REDU, com a citação e a licença.
