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
from typing import TYPE_CHECKING, Any

# Os módulos que a interface usa inteiros (F7.8 e F7.10): as métricas de bancada do medir_captura, o assistente de
# aliasing e os pacotes do compactar. Pela api, como o resto (a interface só importa esta fachada); a paridade com a
# CLI fica nos testes deles.
from .. import (
    aliasing,
    campanhas,
    compactacao,
    cristas,
    importacao,
    interoperabilidade,
    metricas_captura,
    tons,
    trechos_ruins,
)
from .. import formato_shan as shan
from ..amostras import converter_para_tensao
from ..bandas_iec import BandasIEC
from ..constantes import (
    CORTE_SUPRAHARMONICOS_PADRAO,
    DISTANCIA_MINIMA_PICOS_PADRAO,
    DURACAO_TRANSITORIO_FAIXA_S,
    FREQ_MAX_FUNDAMENTAL,
    FREQ_MIN_FUNDAMENTAL,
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
    CICLOS_CONFIAVEIS,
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
from ._comum import Cancelar, Progresso
from ._correcoes import CorrecaoDoCanal, Correcoes, corrigir_captura, o_que_muda, o_que_se_corrige
from ._descricao import cabecalho_em_dict, descrever_cabecalho, instante_da_primeira_amostra
from ._espectro import (
    ACIMA_DO_PISO_DB,
    ESCALAS_DO_ESPECTRO,
    KAISER_BETA_PADRAO,
    METODOS_DO_ESPECTRO,
    MODOS_DO_ESPECTRO,
    PROEMINENCIA_DOS_PICOS_DB,
    Espectro,
    ParametrosEspectro,
    Pico,
    espectro,
    picos,
    picos_principais,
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
    from .. import (
        bancada,
        disparo,
        estatisticas,
        eventos,
        expressao,
        incerteza,
        potencia,
        qualidade,
        sinteticos,
        transferencia,
    )
    from ._analisar import ANALISES, AnaliseRegistrada, Calcular, analisar, registrar_analise
    from ._cadeia import BLOCO_PADRAO, TIPOS_DE_ETAPA, Cadeia, SinalTransformado, etapa_de_dict
    from ._entrada import EntradaDaAnalise, Medida, ResultadoDaAnalise, entrada_do_canal, media_do_canal
    from ._etapa import ContextoDaCadeia, Etapa, EtapaInvalida
    from ._etapas import CorrecaoSonda, Derivar, Filtro, Integrar, RemoverDC
    from ._etapas_nao_lineares import Envoltoria, Expressao, FrequenciaInstantanea, RMSMovel
    from ._extensoes import (
        GRUPO_DOS_PACOTES,
        PREFIXO_DAS_EXTENSOES,
        ExtensaoCarregada,
        analise,
        carregar_extensoes,
        esquecer_extensoes,
    )
    from ._receita import LinhaDoResumo, PedidoDeAnalise, Receita, gravar_lote, ler_receita, rodar_receita

__all__ = [
    "ACIMA_DO_PISO_DB",
    "ANALISES",
    "AnaliseRegistrada",
    "Aviso",
    "BLOCO_PADRAO",
    "BandasIEC",
    "CICLOS_CONFIAVEIS",
    "CORTE_SUPRAHARMONICOS_PADRAO",
    "Cadeia",
    "Calcular",
    "CanalDaCaptura",
    "Cancelado",
    "Cancelar",
    "Captura",
    "CapturaSemCabecalho",
    "ContextoDaCadeia",
    "CorrecaoDoCanal",
    "CorrecaoSonda",
    "Correcoes",
    "DISTANCIA_MINIMA_PICOS_PADRAO",
    "DURACAO_TRANSITORIO_FAIXA_S",
    "Derivar",
    "ESCALAS_DO_ESPECTRO",
    "EntradaDaAnalise",
    "Envoltoria",
    "ErroSHAN",
    "Espectro",
    "Espectrograma",
    "Etapa",
    "EtapaInvalida",
    "Expressao",
    "ExtensaoCarregada",
    "FREQ_MAX_FUNDAMENTAL",
    "FREQ_MIN_FUNDAMENTAL",
    "FUNDAMENTAL_NAO_CALCULADA",
    "Filtro",
    "FrequenciaInstantanea",
    "GRANDEZA_CORRENTE",
    "GRANDEZA_TEMPERATURA",
    "GRANDEZA_TENSAO",
    "GRUPO_DOS_PACOTES",
    "Integrar",
    "KAISER_BETA_PADRAO",
    "LOGGER_DO_MOTOR",
    "LinhaDoResumo",
    "MARGEM_MAXIMA",
    "METODOS_DOS_TONS",
    "METODOS_DO_ESPECTRO",
    "MODOS_DO_ESPECTRO",
    "Medida",
    "MedidasDaRegiao",
    "NOMES_GRANDEZA",
    "NW_PADRAO",
    "ORDEM_FILTRO_PADRAO",
    "ORDEM_MAXIMA_DO_FILTRO",
    "ORDEM_MAXIMA_IEC",
    "OrigemDoHdf5",
    "PASTA_DAS_SONDAS_PADRAO",
    "PREFIXO_DAS_EXTENSOES",
    "PROEMINENCIA_DOS_PICOS_DB",
    "ParametrosBandasIEC",
    "ParametrosDosTons",
    "ParametrosEspectro",
    "ParametrosEspectrograma",
    "ParametrosHarmonicos",
    "ParametrosSemCabecalho",
    "PedidoDeAnalise",
    "PerfilSonda",
    "Pico",
    "PlanoDoRecorte",
    "Progresso",
    "RESOLUCAO_WELCH_PADRAO",
    "RMSMovel",
    "Receita",
    "RemoverDC",
    "ResultadoBandasIEC",
    "ResultadoDaAnalise",
    "ResultadoHarmonicos",
    "SEM_CICLOS",
    "SEM_FUNDAMENTAL",
    "SONDAS_DIR_PADRAO",
    "Sinal",
    "SinalEmBlocos",
    "SinalTransformado",
    "TIPOS_DE_ARQUIVO",
    "TIPOS_DE_ETAPA",
    "TIPOS_DE_FILTRO",
    "TonsMedidos",
    "abrir_ao_vivo",
    "abrir_captura",
    "aliasing",
    "analisar",
    "analise",
    "aplicar_correcao_sonda",
    "aquecer",
    "bancada",
    "bandas_iec",
    "cabecalho_em_dict",
    "cabecalho_para_hdf5",
    "campanhas",
    "capturar_avisos",
    "carregar_extensoes",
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
    "entrada_do_canal",
    "espectro",
    "espectrograma",
    "esquecer_extensoes",
    "estatisticas",
    "etapa_de_dict",
    "eventos",
    "exportar_captura_hdf5",
    "expressao",
    "faixa_util_hz",
    "filtrar",
    "graus_de_liberdade_do_welch",
    "gravar_lote",
    "harmonicos",
    "importacao",
    "incerteza",
    "instante_da_primeira_amostra",
    "interoperabilidade",
    "ler_receita",
    "margem_da_correcao_sonda",
    "margem_do_filtro",
    "media_do_canal",
    "medir_regiao",
    "medir_sinal",
    "medir_tons",
    "metricas_captura",
    "na_memoria_ou_em_blocos",
    "o_que_muda",
    "o_que_se_corrige",
    "obter_janela",
    "picos",
    "picos_principais",
    "planejar_recorte",
    "potencia",
    "projetar_filtro",
    "qualidade",
    "quantos_tapers",
    "recortar_captura",
    "registrar_analise",
    "rodar_receita",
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

_NO_PRIMEIRO_USO = {
    **dict.fromkeys(
        (
            "bancada",
            "disparo",
            "estatisticas",
            "eventos",
            "expressao",
            "incerteza",
            "potencia",
            "qualidade",
            "sinteticos",
            "transferencia",
        ),
        "..",
    ),
    "BLOCO_PADRAO": "._cadeia",
    "Cadeia": "._cadeia",
    "ContextoDaCadeia": "._etapa",
    "CorrecaoSonda": "._etapas",
    "Derivar": "._etapas",
    "Envoltoria": "._etapas_nao_lineares",
    "Etapa": "._etapa",
    "EtapaInvalida": "._etapa",
    "Expressao": "._etapas_nao_lineares",
    "Filtro": "._etapas",
    "FrequenciaInstantanea": "._etapas_nao_lineares",
    "Integrar": "._etapas",
    "RMSMovel": "._etapas_nao_lineares",
    "RemoverDC": "._etapas",
    "SinalTransformado": "._cadeia",
    "TIPOS_DE_ETAPA": "._cadeia",
    "etapa_de_dict": "._cadeia",
    "EntradaDaAnalise": "._entrada",
    "Medida": "._entrada",
    "ResultadoDaAnalise": "._entrada",
    "entrada_do_canal": "._entrada",
    "media_do_canal": "._entrada",
    "ANALISES": "._analisar",
    "AnaliseRegistrada": "._analisar",
    "Calcular": "._analisar",
    "analisar": "._analisar",
    "registrar_analise": "._analisar",
    "LinhaDoResumo": "._receita",
    "PedidoDeAnalise": "._receita",
    "Receita": "._receita",
    "gravar_lote": "._receita",
    "ler_receita": "._receita",
    "rodar_receita": "._receita",
    "ExtensaoCarregada": "._extensoes",
    "GRUPO_DOS_PACOTES": "._extensoes",
    "PREFIXO_DAS_EXTENSOES": "._extensoes",
    "analise": "._extensoes",
    "carregar_extensoes": "._extensoes",
    "esquecer_extensoes": "._extensoes",
}
"""O que nem toda conta usa, importado quando alguém pede: um módulo inteiro do motor (``..``) ou um nome de um módulo daqui.
Importar só dois dos módulos com a fachada custava 11 ms a cada ``adc_tool``, e a cadeia de transformações, outros 10."""


def __getattr__(nome: str) -> Any:
    onde = _NO_PRIMEIRO_USO.get(nome)
    if onde is None:
        raise AttributeError(f"module {__name__!r} has no attribute {nome!r}")
    if onde == "..":
        valor = importlib.import_module(f"..{nome}", __package__)
    else:
        valor = getattr(importlib.import_module(onde, __package__), nome)
    globals()[nome] = valor
    return valor
