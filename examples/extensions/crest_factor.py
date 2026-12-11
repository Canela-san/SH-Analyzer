"""Uma extensão de exemplo: o fator de crista pelo percentil, que uma amostra perdida não estraga.

Copie este arquivo para a pasta das extensões (Configurações → Extensões), ligue as extensões e ele aparece no menu das
análises. No lote: ``adc_tool.py lote receita.toml --extensoes examples/extensions``."""

import numpy as np
from supraharmonicos.api import analise


@analise(nome="Fator de crista robusto", parametros={"percentil": 99.9, "janela_ms": 200.0})
def fator_de_crista_robusto(entrada, percentil, janela_ms):
    """``entrada.sinal`` está na unidade física; ``entrada.taxa_hz`` é a taxa do canal."""
    n = max(1, round(janela_ms / 1000 * entrada.taxa_hz))
    janelas = len(entrada.sinal) // n
    if janelas == 0:
        raise ValueError(f"o trecho é menor que uma janela de {janela_ms:g} ms")
    fatores = np.empty(janelas)
    for k in range(janelas):  # uma janela por vez: a captura inteira não vai para a memória
        x = np.asarray(entrada.sinal[k * n : (k + 1) * n])
        fatores[k] = np.percentile(np.abs(x), percentil) / np.sqrt(np.mean(x**2))
    return {
        "fator_medio": fatores.mean(),  # um número vira uma medida
        "fator_maximo": fatores.max(),
        "janela": (janela_ms, "ms"),  # com a unidade
        "instante_s": (entrada.inicio + np.arange(janelas) * n) / entrada.taxa_hz,  # os vetores viram a tabela
        "fator_de_crista": fatores,  # a primeira coluna é o x do gráfico, e as outras, as curvas
    }
