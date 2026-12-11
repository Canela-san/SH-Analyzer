"""O que é uma captura aberta: os canais, a origem de cada coisa e o sinal de um canal na unidade física."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from ..amostras import converter_para_tensao, tensao_em_blocos
from ..cabecalho import CabecalhoArquivo
from ..canais import analisar_lista_canais
from ..constantes import NOMES_GRANDEZA, UNIDADE_GRANDEZA
from ..contexto import ContextoCaptura
from ..erros import ErroSHAN
from ..sinal_em_blocos import SinalEmBlocos
from ..sonda import PerfilSonda, aplicar_correcao_sonda
from ._avisos import Aviso


@dataclass(frozen=True, eq=False)
class CanalDaCaptura:
    """Um canal de uma captura aberta."""

    numero: int  # o canal do ADC (0 a 7)
    posicao: int  # a posição na intercalação (a ordem crescente dos canais)
    amostras: np.ndarray  # os códigos do ADC: uma visão com passo dentro do memmap, sem cópia
    taxa_hz: float  # a taxa deste canal: a total que a PRU gera (clock ÷ ticks, a do adc_tool), dividida
    # pelo número de canais
    faixa_v: float  # o valor de --faixa (do cabeçalho v3, ou o padrão histórico)
    faixa_confiavel: bool  # a faixa é a REAL do ADC, gravada no cabeçalho (não uma suposição)
    ganho: float  # unidades físicas por volt no pino (o declarado na captura, ou 1)
    offset_v: float  # o nível subtraído antes do ganho (a metade da faixa em uint16)
    grandeza: int  # constantes.GRANDEZA_*
    sonda_id: str  # a sonda registrada no cabeçalho ('' se nenhuma)
    perfil: PerfilSonda | None  # o perfil que corrige este canal (a regra da CLI), ou None
    formato: str
    problema_sonda: str = ""  # por que o perfil registrado não pôde ser usado ('' se não houve problema)
    ganho_declarado: bool = False  # o ganho veio da captura (ler_adc --ganho): o valor está na unidade física
    unidade_propria: str = ""
    """A de um dado de fora que não é de uma grandeza da placa (a frequência de uma crista, em Hz)."""
    nome: str = ""
    """O que o arquivo importado deu ao canal ('' nos da placa, que têm só o número)."""

    @property
    def nome_grandeza(self) -> str:
        if self.unidade_propria:
            return "frequência" if self.unidade_propria == "Hz" else "valor"
        return NOMES_GRANDEZA.get(self.grandeza, "?")

    @property
    def unidade(self) -> str:
        """A unidade dos valores (``escala``): a da grandeza (A, °C...) quando o ganho foi declarado na captura;
        senão, V no pino do ADC (a regra da CLI: sem ``--ganho``, o valor é a tensão no pino)."""
        da_grandeza = UNIDADE_GRANDEZA.get(self.grandeza, "V") if self.ganho_declarado else "V"
        return self.unidade_propria or da_grandeza

    @property
    def escala(self) -> float:
        """Unidade física por código: ``valor = código * escala + deslocamento``."""
        return self.faixa_v / (32768.0 if self.formato == "int16" else 65536.0) * self.ganho

    @property
    def deslocamento(self) -> float:
        return -self.offset_v * self.ganho

    @property
    def duracao_s(self) -> float:
        return len(self.amostras) / self.taxa_hz


TIPOS_DE_ARQUIVO = {".bin": "bin", ".csv": "csv", ".h5": "h5", ".hdf5": "h5"}
"""As extensões que :func:`abrir_captura` abre, e o tipo de cada uma."""


@dataclass(frozen=True)
class ParametrosSemCabecalho:
    """O que uma captura sem o cabeçalho do SH-Analyzer não diz (o ``.bin`` legado, o ``.csv`` do ``adc_tool``, o
    ``.h5`` exportado de um legado): a taxa **total**, a soma dos canais (o ``-f`` do ``adc_tool``), e os canais na
    ordem da intercalação (o ``--canais``), validados com as mensagens da CLI."""

    taxa_total_hz: float
    canais: tuple[int, ...]

    def __post_init__(self) -> None:
        taxa = self.taxa_total_hz
        if isinstance(taxa, bool) or not isinstance(taxa, (int, float)) or not math.isfinite(taxa) or taxa <= 0:
            raise ErroSHAN(f"a taxa total precisa ser um número positivo, em Hz (não {taxa!r}).")
        object.__setattr__(self, "taxa_total_hz", float(taxa))
        object.__setattr__(
            self, "canais", tuple(analisar_lista_canais(",".join(str(c) for c in self.canais), "canais"))
        )

    @classmethod
    def de_texto(cls, taxa_total_hz: float, canais: str) -> ParametrosSemCabecalho:
        """Com os canais como na CLI (``"0,1"``)."""
        return cls(taxa_total_hz, tuple(analisar_lista_canais(canais, "canais")))

    @property
    def texto_dos_canais(self) -> str:
        return ",".join(str(c) for c in self.canais)


class CapturaSemCabecalho(ErroSHAN):
    """:func:`abrir_captura` precisa de ``parametros``: o arquivo não diz a taxa (e talvez os canais). Quem abre
    pergunta e abre de novo. Para perguntar: ``tipo`` (``"bin"``, ``"csv"`` ou ``"h5"``), ``canais`` (os que o
    arquivo diz, e então não se pergunta por eles; ou None) e ``n_amostras`` (as brutas, de todos os canais)."""

    def __init__(
        self, mensagem: str, *, tipo: str, canais: tuple[int, ...] | None = None, n_amostras: int | None = None
    ):
        super().__init__(mensagem)
        self.tipo = tipo
        self.canais = canais
        self.n_amostras = n_amostras


@dataclass(frozen=True)
class OrigemDoHdf5:
    """De onde veio um ``.h5`` do ``--export-hdf5``: o ``.bin``, o trecho em amostras brutas ``[início, fim)`` e a
    versão do código que exportou (None se não gravada)."""

    arquivo: str
    trecho: tuple[int, int]
    versao_codigo: str | None
    importado_de: str | None = None  # os dados de fora (importacao): de onde vieram
    edicoes: tuple[dict[str, Any], ...] = ()
    unidades: tuple[str, ...] = ()
    nomes: tuple[str, ...] = ()


@dataclass(frozen=True, eq=False)
class Captura:
    """Uma captura aberta: o cabeçalho (None sem ele), todas as amostras (intercaladas: em memmap no ``.bin``, em
    memória no ``.csv`` e no ``.h5``), os canais e os avisos. ``parametros``: a taxa e os canais informados a
    :func:`abrir_captura` (None quando o arquivo os diz); ``hdf5``: de onde veio um ``.h5``."""

    caminho: Path
    cabecalho: CabecalhoArquivo | None
    formato: str
    amostras: np.ndarray
    canais: tuple[CanalDaCaptura, ...]
    avisos: tuple[Aviso, ...]
    contexto: ContextoCaptura
    tipo: str = "bin"
    parametros: ParametrosSemCabecalho | None = None
    hdf5: OrigemDoHdf5 | None = None

    @property
    def crc32_amostras(self) -> int | None:
        """O CRC-32 que o ``ler_adc`` gravou das amostras **deste arquivo** (o ``.bin`` com o cabeçalho v9), ou None:
        o ``.h5`` traz o cabeçalho do ``.bin`` de origem, mas as amostras dele podem ser só um trecho."""
        return self.cabecalho.crc32_amostras if self.tipo == "bin" and self.cabecalho is not None else None

    @property
    def edicoes(self) -> tuple[dict[str, Any], ...]:
        """O que foi feito para este arquivo sair de outro (``recorte.Edicao``), da mais antiga à mais nova; vazia numa
        captura original."""
        if self.hdf5 is not None:
            return self.hdf5.edicoes
        return self.cabecalho.edicoes if self.cabecalho is not None else ()

    @property
    def quadros(self) -> int:
        """Quantas amostras cada canal tem."""
        return len(self.amostras) // max(1, len(self.canais))

    def canal(self, numero: int) -> CanalDaCaptura:
        for c in self.canais:
            if c.numero == numero:
                return c
        raise ErroSHAN(
            f"o canal {numero} não está na captura (canais: {', '.join(str(c.numero) for c in self.canais)}).",
            o_que_fazer="Escolha um deles.",
            ajuda="abrir",
        )


def sinal_do_canal(
    captura: Captura, canal: int, inicio: int = 0, fim: int | None = None, *, corrigir_sonda: bool = False
) -> np.ndarray:
    """As amostras ``[inicio, fim)`` de ``canal`` na unidade física (``float64``), como a CLI as calcula.

    Com ``corrigir_sonda``, aplica o perfil do canal (se houver) pela divisão espectral do motor, sobre o trecho
    pedido: num trecho curto, as bordas sentem a correção (é a mesma conta que o ``adc_tool --inicio --fim``
    faz)."""
    c = captura.canal(canal)
    codigos = np.asarray(c.amostras[inicio:fim])
    sinal = converter_para_tensao(codigos, c.faixa_v, c.ganho, c.formato, c.offset_v)
    if corrigir_sonda and c.perfil is not None:
        sinal = aplicar_correcao_sonda(sinal, c.taxa_hz, c.perfil)
    return sinal


def sinal_do_canal_em_blocos(
    captura: Captura, canal: int, inicio: int = 0, fim: int | None = None, *, corrigir_sonda: bool = False
) -> SinalEmBlocos:
    """:func:`sinal_do_canal` de um trecho de qualquer tamanho, lido e convertido a cada pedaço: o que o ``espectro``
    (o Welch), o ``espectrograma`` e as ``bandas_iec`` recebem para uma captura que não cabe na memória. Com
    ``corrigir_sonda``, o miolo sai como na correção do trecho inteiro (~1e-9)."""
    c = captura.canal(canal)
    sinal = tensao_em_blocos(c.amostras[inicio:fim], c.faixa_v, c.ganho, c.formato, c.offset_v)
    if corrigir_sonda and c.perfil is not None:
        sinal = aplicar_correcao_sonda(sinal, c.taxa_hz, c.perfil)
    return sinal
