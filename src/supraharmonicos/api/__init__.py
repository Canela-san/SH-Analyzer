"""A API do motor para quem não é a linha de comando: a interface gráfica, um notebook, um script.

Ela não monta ``argparse.Namespace`` nem imprime nada. Abre uma captura com as mesmas regras do ``adc_tool``
(:func:`contexto.resolver_contexto_explicito`: o cabeçalho e os padrões históricos) e devolve o que cada canal é:

* as amostras como uma visão do memmap (nenhuma cópia: uma captura de horas abre em milissegundos); o ``.csv`` e o
  ``.h5`` do ``adc_tool`` vão para a memória, e o que não tem o cabeçalho pede a taxa e os canais
  (:class:`ParametrosSemCabecalho`, os ``-f`` e ``--canais`` da CLI);
* a conversão código -> unidade física, com a faixa do ADC, o ganho declarado na captura e o offset -- os mesmos
  números de ``amostras.converter_para_tensao`` na CLI;
* a grandeza, a sonda registrada e o perfil que corrige o canal (:func:`contexto.perfil_para_correcao`, a regra da
  CLI), sem aplicá-lo: quem chama decide quando corrigir (:func:`sinal_do_canal`). **Uma diferença deliberada da
  CLI:** se o perfil de um canal não pode ser usado (a sonda registrada sem o arquivo do perfil, um id inseguro), a
  CLI para com um erro; aqui a captura abre mesmo assim, o canal fica sem perfil e o problema vai para
  ``CanalDaCaptura.problema_sonda`` e para os avisos -- quem olha os dados crus não pode ser impedido por um canal;
* os avisos do motor (o que a CLI escreveria no terminal), como dados.

A interface gráfica só fala com o motor por aqui (``tests/test_arquitetura.py`` confere); a CLI continua nas
funções de sempre, e os testes de paridade (``tests/motor/test_api.py``) conferem que as duas dão os mesmos números.

**A frequência** (o espectro, os picos, o espectrograma, as bandas da IEC 61000-4-7 e os harmônicos): cada conta
recebe o sinal já na unidade física (``sinal_do_canal``, ou o de um traço com a sua cadeia de transformações), a
taxa e os parâmetros num dataclass imutável, e devolve o resultado noutro, com os avisos do motor. Os números são os
do ``adc_tool --fft``, ``--welch``, ``--picos``, ``--agrupar-bandas``, ``--espectrograma``, ``--bandas-iec`` e
``--harmonicos`` sobre o mesmo trecho (``tests/motor/test_api.py`` confere). As contas longas (o Welch, o espectrograma e as
bandas de uma captura inteira) aceitam ``progresso(fração)`` e ``cancelado()``; cancelada, a conta levanta
:class:`Cancelado`.

**Os filtros e a sonda** (a cadeia de transformações de um traço): o Butterworth de fase zero da CLI
(``--filtro-passa-alta``, ``--filtro-passa-baixa``) e também a passa-faixa e a rejeita-faixa, validados com o motivo;
a correção de sonda (``aplicar_correcao_sonda``) e a carga de um perfil escolhido.

**Os módulos deste pacote** (EST-06) têm o nome com ``_``: cada um guarda uma parte, e tudo se usa por aqui
(``from supraharmonicos import api``). O ``__all__`` é a lista do que é público: um nome fora dele pode mudar.

Depende de: ``amostras``, ``bancada``, ``bandas_iec``, ``cabecalho``, ``canais``, ``constantes``, ``contexto``, ``erros``,
``disparo``, ``espectro``, ``estatisticas``, ``eventos``, ``filtros``, ``fundamental``, ``harmonicos``, ``hdf5``, ``incerteza``, ``metricas_captura``, ``recorte``,
``campanhas``, ``cristas``, ``sinal_em_blocos``, ``sinteticos``, ``sonda``, ``tons``,
``potencia``, ``qualidade``, ``transferencia``.
"""

from __future__ import annotations

import importlib
import types
from typing import TYPE_CHECKING

# Os módulos que a interface usa inteiros (F7.8 e F7.10): as métricas de bancada do medir_captura, o assistente de
# aliasing e os pacotes do compactar. Pela api, como o resto (a interface só importa esta fachada); a paridade com a
# CLI fica nos testes deles.
from .. import aliasing, campanhas, compactacao, cristas, importacao, metricas_captura, tons, trechos_ruins
from .. import formato_shan as shan
from ..amostras import converter_para_tensao
from ..bandas_iec import BandasIEC
from ..constantes import (
    CORTE_SUPRAHARMONICOS_PADRAO,
    DISTANCIA_MINIMA_PICOS_PADRAO,
    DURACAO_TRANSITORIO_FAIXA_S,
    GRANDEZA_CORRENTE,
    GRANDEZA_TEMPERATURA,
    GRANDEZA_TENSAO,
    NOMES_GRANDEZA,
    ORDEM_FILTRO_PADRAO,
    RESOLUCAO_WELCH_PADRAO,
)
from ..decimacao import faixa_util_hz
from ..erros import Cancelado, ErroSHAN
from ..espectro import NW_PADRAO, graus_de_liberdade_do_welch, obter_janela, quantos_tapers, tamanho_segmento_welch
from ..fundamental import SEM_CICLOS, SEM_FUNDAMENTAL, cruzamentos_da_fundamental
from ..sinal_em_blocos import MARGEM_MAXIMA, Sinal, SinalEmBlocos, margem_do_filtro, na_memoria_ou_em_blocos
from ..sonda import SONDAS_DIR_PADRAO, PerfilSonda, aplicar_correcao_sonda, carregar_perfil_sonda
from ._abertura import PASTA_DAS_SONDAS_PADRAO, abrir_ao_vivo, abrir_captura, conferir_integridade, crc32_das_amostras
from ._avisos import LOGGER_DO_MOTOR, Aviso, capturar_avisos
from ._bandas import (
    ORDEM_MAXIMA_IEC,
    ParametrosBandasIEC,
    ParametrosHarmonicos,
    ResultadoBandasIEC,
    ResultadoHarmonicos,
    bandas_iec,
    harmonicos,
)
from ._captura import (
    TIPOS_DE_ARQUIVO,
    CanalDaCaptura,
    Captura,
    CapturaSemCabecalho,
    OrigemDoHdf5,
    ParametrosSemCabecalho,
    sinal_do_canal,
    sinal_do_canal_em_blocos,
)
from ..constantes import FREQ_MAX_FUNDAMENTAL, FREQ_MIN_FUNDAMENTAL
from ._comum import Cancelar, Progresso
from ._correcoes import CorrecaoDoCanal, Correcoes, corrigir_captura, o_que_muda, o_que_se_corrige
from ._descricao import cabecalho_em_dict, descrever_cabecalho, instante_da_primeira_amostra
from ._espectro import (
    ESCALAS_DO_ESPECTRO,
    KAISER_BETA_PADRAO,
    METODOS_DO_ESPECTRO,
    MODOS_DO_ESPECTRO,
    Espectro,
    ParametrosEspectro,
    Pico,
    espectro,
    picos,
)
from ._espectrograma import Espectrograma, ParametrosEspectrograma, espectrograma, seguir_crista
from ._filtros import (
    ORDEM_MAXIMA_DO_FILTRO,
    TIPOS_DE_FILTRO,
    carregar_perfil,
    filtrar,
    margem_da_correcao_sonda,
    projetar_filtro,
    validar_filtro,
)
from ._medidas import FUNDAMENTAL_NAO_CALCULADA, MedidasDaRegiao, aquecer, medir_regiao, medir_sinal
from ._recorte import PlanoDoRecorte, cabecalho_para_hdf5, exportar_captura_hdf5, planejar_recorte, recortar_captura
from ._tons import METODOS_DOS_TONS, ParametrosDosTons, TonsMedidos, medir_tons

if TYPE_CHECKING:
    from .. import bancada, disparo, estatisticas, eventos, incerteza, potencia, qualidade, sinteticos, transferencia

__all__ = [
    "Aviso",
    "BandasIEC",
    "CORTE_SUPRAHARMONICOS_PADRAO",
    "CanalDaCaptura",
    "Cancelado",
    "Cancelar",
    "Captura",
    "CapturaSemCabecalho",
    "CorrecaoDoCanal",
    "Correcoes",
    "DISTANCIA_MINIMA_PICOS_PADRAO",
    "DURACAO_TRANSITORIO_FAIXA_S",
    "ESCALAS_DO_ESPECTRO",
    "ErroSHAN",
    "Espectro",
    "Espectrograma",
    "FREQ_MAX_FUNDAMENTAL",
    "FREQ_MIN_FUNDAMENTAL",
    "FUNDAMENTAL_NAO_CALCULADA",
    "GRANDEZA_CORRENTE",
    "GRANDEZA_TEMPERATURA",
    "GRANDEZA_TENSAO",
    "KAISER_BETA_PADRAO",
    "LOGGER_DO_MOTOR",
    "MARGEM_MAXIMA",
    "METODOS_DOS_TONS",
    "METODOS_DO_ESPECTRO",
    "MODOS_DO_ESPECTRO",
    "MedidasDaRegiao",
    "NOMES_GRANDEZA",
    "NW_PADRAO",
    "ORDEM_FILTRO_PADRAO",
    "ORDEM_MAXIMA_DO_FILTRO",
    "ORDEM_MAXIMA_IEC",
    "OrigemDoHdf5",
    "PASTA_DAS_SONDAS_PADRAO",
    "ParametrosBandasIEC",
    "ParametrosDosTons",
    "ParametrosEspectro",
    "ParametrosEspectrograma",
    "ParametrosHarmonicos",
    "ParametrosSemCabecalho",
    "PerfilSonda",
    "Pico",
    "PlanoDoRecorte",
    "Progresso",
    "RESOLUCAO_WELCH_PADRAO",
    "ResultadoBandasIEC",
    "ResultadoHarmonicos",
    "SEM_CICLOS",
    "SEM_FUNDAMENTAL",
    "SONDAS_DIR_PADRAO",
    "Sinal",
    "SinalEmBlocos",
    "TIPOS_DE_ARQUIVO",
    "TIPOS_DE_FILTRO",
    "TonsMedidos",
    "abrir_ao_vivo",
    "abrir_captura",
    "aliasing",
    "aplicar_correcao_sonda",
    "aquecer",
    "bancada",
    "bandas_iec",
    "cabecalho_em_dict",
    "cabecalho_para_hdf5",
    "campanhas",
    "capturar_avisos",
    "carregar_perfil",
    "carregar_perfil_sonda",
    "compactacao",
    "conferir_integridade",
    "converter_para_tensao",
    "corrigir_captura",
    "crc32_das_amostras",
    "cristas",
    "cruzamentos_da_fundamental",
    "descrever_cabecalho",
    "disparo",
    "espectro",
    "espectrograma",
    "estatisticas",
    "eventos",
    "exportar_captura_hdf5",
    "faixa_util_hz",
    "filtrar",
    "graus_de_liberdade_do_welch",
    "harmonicos",
    "importacao",
    "incerteza",
    "instante_da_primeira_amostra",
    "margem_da_correcao_sonda",
    "margem_do_filtro",
    "medir_regiao",
    "medir_sinal",
    "medir_tons",
    "metricas_captura",
    "na_memoria_ou_em_blocos",
    "o_que_muda",
    "o_que_se_corrige",
    "obter_janela",
    "picos",
    "planejar_recorte",
    "potencia",
    "projetar_filtro",
    "qualidade",
    "quantos_tapers",
    "recortar_captura",
    "seguir_crista",
    "shan",
    "sinal_do_canal",
    "sinal_do_canal_em_blocos",
    "sinteticos",
    "tamanho_segmento_welch",
    "tons",
    "transferencia",
    "trechos_ruins",
    "validar_filtro",
]

_NO_PRIMEIRO_USO = (
    "bancada",
    "disparo",
    "estatisticas",
    "eventos",
    "incerteza",
    "potencia",
    "qualidade",
    "sinteticos",
    "transferencia",
)


def __getattr__(nome: str) -> types.ModuleType:
    """Os módulos que nem toda conta usa: importar só dois deles com a fachada custava 11 ms a cada ``adc_tool``."""
    if nome in _NO_PRIMEIRO_USO:
        modulo = globals()[nome] = importlib.import_module(f"..{nome}", __package__)
        return modulo
    raise AttributeError(f"module {__name__!r} has no attribute {nome!r}")
