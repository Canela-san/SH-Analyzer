"""O Parquet e o TDMS (CIE-10): ler e gravar colunas de um sinal. As bibliotecas são opcionais, e cada função diz como
instalar a que falta: o ``pyarrow`` (``uv sync --extra parquet``, uns 100 MB) e o ``npTDMS`` (``uv sync --extra tdms``). O
aplicativo dos instaladores não as leva.

**O Parquet** (para o pandas, o polars, o DuckDB e o Spark): uma coluna por canal, comprimida, e os metadados do arquivo no
``schema`` (``sh_analyzer``, em JSON: a taxa, o instante da primeira linha, as unidades). Não há coluna de tempo: ela dobraria
o arquivo, e a taxa a refaz.

**O TDMS** (do LabVIEW): um canal por coluna no grupo ``SH-Analyzer``, com o ``wf_increment`` (o passo no tempo), o
``wf_start_offset`` e a ``unit_string`` que o LabVIEW e o DIAdem usam.

Os dois gravam por blocos: a memória não depende do tamanho do sinal.

Depende de: ``erros``."""

from __future__ import annotations

import importlib
import importlib.util
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from .erros import ErroSHAN

EXTRAS = {"parquet": ("pyarrow", "pyarrow"), "tdms": ("nptdms", "npTDMS")}
"""O extra do ``pyproject.toml`` de cada formato: o módulo e o nome do pacote."""
CHAVE_DOS_METADADOS = b"sh_analyzer"
GRUPO_DO_TDMS = "SH-Analyzer"
NOMES_DE_TEMPO = {"t", "time", "tempo", "timestamp", "time_s", "tempo_s", "t_s", "t (s)", "time (s)", "tempo (s)"}


@dataclass(frozen=True)
class ColunasLidas:
    """O que um arquivo tem: o nome, os valores e a unidade de cada coluna, a taxa (None: o arquivo não a diz) e a coluna de
    tempo, se há uma."""

    colunas: tuple[tuple[str, np.ndarray, str], ...]
    taxa_hz: float | None
    tempo_s: np.ndarray | None = None
    avisos: tuple[str, ...] = ()
    metadados: Mapping[str, Any] = field(default_factory=dict)


def disponivel(formato: str) -> bool:
    """Se a biblioteca do ``formato`` ("parquet" ou "tdms") está instalada (sem importá-la)."""
    return importlib.util.find_spec(EXTRAS[formato][0]) is not None


def _biblioteca(formato: str, modulo: str = "") -> Any:
    raiz, pacote = EXTRAS[formato]
    try:
        return importlib.import_module(modulo or raiz)
    except ImportError:
        raise ErroSHAN(
            f"o formato {formato.upper() if formato == 'tdms' else 'Parquet'} precisa do pacote {pacote}, que não está "
            f"instalado: rode 'uv sync --extra {formato}' no repositório, ou 'pip install {pacote}' (os instaladores não o "
            "trazem)"
        ) from None


# ------------------------------------------------------------------ o Parquet


def gravar_parquet(
    caminho: Path, nomes: Sequence[str], blocos: Iterable[np.ndarray], tipo: np.dtype, metadados: Mapping[str, Any]
) -> None:
    """As colunas ``nomes`` a partir de ``blocos`` (matrizes linhas × colunas do ``tipo``); ``metadados`` vão em JSON no
    ``schema``."""
    pa, pq = _biblioteca("parquet"), _biblioteca("parquet", "pyarrow.parquet")
    unicos = _sem_repetir(nomes)
    esquema = pa.schema(
        [pa.field(n, pa.from_numpy_dtype(np.dtype(tipo)), nullable=False) for n in unicos],
        metadata={CHAVE_DOS_METADADOS: json.dumps(metadados, ensure_ascii=False).encode()},
    )
    with pq.ParquetWriter(str(caminho), esquema, compression="zstd") as escritor:
        for bloco in blocos:
            colunas = [pa.array(np.ascontiguousarray(bloco[:, k], dtype=tipo)) for k in range(len(unicos))]
            escritor.write_table(pa.Table.from_arrays(colunas, schema=esquema))


def ler_parquet(caminho: Path) -> ColunasLidas:
    """As colunas numéricas de um Parquet. A taxa vem dos metadados (o do SH-Analyzer) ou de uma coluna de tempo."""
    pa, pq = _biblioteca("parquet"), _biblioteca("parquet", "pyarrow.parquet")
    try:
        tabela = pq.read_table(str(caminho))
    except (pa.ArrowInvalid, OSError) as e:
        raise ErroSHAN(f"{Path(caminho).name}: não é um Parquet legível ({e})") from None
    texto = (tabela.schema.metadata or {}).get(CHAVE_DOS_METADADOS, b"{}")
    try:
        meta = json.loads(texto)
    except ValueError:
        meta = {}
    meta = meta if isinstance(meta, dict) else {}
    unidades, tempo, colunas = meta.get("unidades") or [], None, []
    for k, nome in enumerate(tabela.column_names):
        coluna = tabela.column(nome)
        if pa.types.is_temporal(coluna.type) and tempo is None:
            instantes = coluna.cast(pa.timestamp("ns")).to_numpy()
            tempo = (instantes - instantes[0]) / np.timedelta64(1, "s") if len(instantes) else None
            continue
        if not (pa.types.is_integer(coluna.type) or pa.types.is_floating(coluna.type)):
            continue
        valores = coluna.to_numpy().astype(np.float64)
        if nome.strip().lower() in NOMES_DE_TEMPO and tempo is None:
            tempo = valores
            continue
        colunas.append((nome, _na_unidade(valores, meta, k), str(unidades[k]) if k < len(unidades) else ""))
    return ColunasLidas(tuple(colunas), _positiva(meta.get("taxa_hz")), tempo, (), meta)


# ------------------------------------------------------------------ o TDMS


def gravar_tdms(
    caminho: Path,
    nomes: Sequence[str],
    blocos: Iterable[np.ndarray],
    *,
    taxa_hz: float,
    inicio_s: float = 0.0,
    unidades: Sequence[str] = (),
    metadados: Mapping[str, Any] | None = None,
) -> None:
    """As colunas ``nomes`` como canais do grupo ``SH-Analyzer``, a partir de ``blocos`` (linhas × colunas)."""
    tdms = _biblioteca("tdms")
    raiz = tdms.RootObject(properties={k: _propriedade(v) for k, v in (metadados or {}).items()})
    grupo = tdms.GroupObject(GRUPO_DO_TDMS)
    unicos = _sem_repetir(nomes)
    primeiro = True
    with tdms.TdmsWriter(str(caminho)) as escritor:
        for bloco in blocos:
            canais = []
            for k, nome in enumerate(unicos):
                propriedades = {}
                if primeiro:
                    propriedades = {
                        "wf_increment": 1.0 / taxa_hz,
                        "wf_start_offset": float(inicio_s),
                        "wf_samples": 1,
                        "wf_xname": "Time",
                        "wf_xunit_string": "s",
                        "unit_string": unidades[k] if k < len(unidades) else "",
                    }
                canais.append(
                    tdms.ChannelObject(GRUPO_DO_TDMS, nome, np.ascontiguousarray(bloco[:, k]), properties=propriedades)
                )
            escritor.write_segment([raiz, grupo, *canais] if primeiro else canais)
            primeiro = False


def ler_tdms(caminho: Path) -> ColunasLidas:
    """Os canais numéricos de um TDMS que têm o mesmo tamanho e a mesma taxa do maior deles; os outros viram um aviso."""
    tdms = _biblioteca("tdms")
    try:
        arquivo = tdms.TdmsFile.read(str(caminho))
    except Exception as e:  # o npTDMS levanta vários tipos num arquivo estragado
        raise ErroSHAN(f"{Path(caminho).name}: não é um TDMS legível ({type(e).__name__}: {e})") from None
    canais = []
    for grupo in arquivo.groups():
        for canal in grupo.channels():
            valores = np.asarray(canal[:])
            if len(valores) < 2 or valores.dtype.kind not in "iuf":
                continue
            passo = _positiva(canal.properties.get("wf_increment"))
            unidade = str(canal.properties.get("unit_string", "") or "")
            canais.append((grupo.name, canal.name, valores.astype(np.float64), unidade, 1.0 / passo if passo else None))
    if not canais:
        raise ErroSHAN(f"{Path(caminho).name}: nenhum canal numérico com amostras")
    meta = {k: _do_json(v) for k, v in arquivo.properties.items()}
    if meta.get("formato") == "sh-analyzer-dados":  # uma exportação daqui: os crus voltam à unidade
        unidades = meta.get("unidades") or []
        canais = [
            (g, nome, _na_unidade(v, meta, k), u or (unidades[k] if k < len(unidades) else ""), taxa)
            for k, (g, nome, v, u, taxa) in enumerate(canais)
        ]
    maior = max(canais, key=lambda c: len(c[2]))
    n, taxa = len(maior[2]), maior[4]
    juntos = [c for c in canais if len(c[2]) == n and (c[4] is None or taxa is None or math.isclose(c[4], taxa))]
    grupos = {c[0] for c in juntos}
    colunas = tuple((c[1] if len(grupos) == 1 else f"{c[0]}: {c[1]}", c[2], c[3]) for c in juntos)
    fora = len(canais) - len(juntos)
    avisos = (f"{fora} canal(is) com outro tamanho ou outra taxa ficaram de fora",) if fora else ()
    return ColunasLidas(colunas, taxa, None, avisos, meta)


# ------------------------------------------------------------------ as miudezas


def _sem_repetir(nomes: Sequence[str]) -> list[str]:
    """Os nomes com um número nos repetidos: os dois formatos acham a coluna pelo nome."""
    vistos: list[str] = []
    for nome in nomes:
        unico, k = nome or "canal", 2
        while unico in vistos:
            unico, k = f"{nome or 'canal'} ({k})", k + 1
        vistos.append(unico)
    return vistos


def _na_unidade(valores: np.ndarray, metadados: Mapping[str, Any], k: int) -> np.ndarray:
    """A coluna ``k`` de uma exportação do SH-Analyzer na unidade: os códigos crus vêm com a escala e o deslocamento."""
    escalas, zeros = (metadados.get(f"{n}_por_coluna") or [] for n in ("escala", "deslocamento"))
    if k >= len(escalas) or k >= len(zeros):
        return valores
    return valores * float(escalas[k]) + float(zeros[k])


def _do_json(valor: Any) -> Any:
    """Uma lista ou um objeto gravado como texto numa propriedade do TDMS."""
    if isinstance(valor, str) and valor[:1] in ("[", "{"):
        try:
            return json.loads(valor)
        except ValueError:
            pass
    return valor


def _positiva(valor: Any) -> float | None:
    try:
        numero = float(valor)
    except (TypeError, ValueError):
        return None
    return numero if math.isfinite(numero) and numero > 0 else None


def _propriedade(valor: Any) -> Any:
    return valor if isinstance(valor, str | int | float) else json.dumps(valor, ensure_ascii=False)
