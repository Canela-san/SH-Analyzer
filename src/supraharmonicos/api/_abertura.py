"""Abrir uma captura (``.bin``, ``.csv`` ou ``.h5``), acompanhar uma que ainda grava e conferir a integridade."""

from __future__ import annotations

import zlib
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import numpy as np

from ..amostras import carregar_amostras_bin, carregar_colunas_csv
from ..cabecalho import (
    CabecalhoArquivo,
    conferir_consistencia_cabecalho,
    conferir_crc_das_amostras,
    contar_amostras_arquivo_bin,
    interpretar_cabecalho,
    ler_cabecalho,
)
from ..canais import faixa_cli_do_total_v
from ..constantes import FORMATOS_NUMPY, TOLERANCIA_FAIXA_V
from ..contexto import ContextoCaptura, perfil_para_correcao, resolver_contexto_explicito
from ..erros import ErroSHAN
from ..hdf5 import ler_hdf5
from ..sonda import SONDAS_DIR_PADRAO
from ._avisos import Aviso, capturar_avisos
from ._captura import (
    TIPOS_DE_ARQUIVO,
    CanalDaCaptura,
    Captura,
    CapturaSemCabecalho,
    OrigemDoHdf5,
    ParametrosSemCabecalho,
)

PASTA_DAS_SONDAS_PADRAO: Path = SONDAS_DIR_PADRAO
"""Onde :func:`abrir_captura` procura os perfis de sonda sem ``sondas_dir`` (a interface a mostra nas
configurações, e o usuário pode trocar)."""


def abrir_captura(
    caminho: Path,
    *,
    formato: str | None = None,
    sondas_dir: Path | None = None,
    parametros: ParametrosSemCabecalho | None = None,
) -> Captura:
    """Abre uma captura com as regras do ``adc_tool``:

    * o ``.bin`` com o cabeçalho (v1 a v9), sem ler as amostras (memmap): os canais, as faixas, os ganhos, as
      grandezas e as sondas vêm do cabeçalho, com os padrões históricos onde ele não diz (o ``adc_tool`` sem flags);
    * o ``.bin`` legado (sem o cabeçalho) e o ``.csv`` do ``adc_tool -c`` pedem ``parametros``, a taxa e os canais
      (os ``-f`` e ``--canais`` da CLI); o resto, os padrões da CLI. A coluna 'canal' do ``.csv``, quando há, diz os
      canais e a ordem deles, e um ``.csv`` que começa no meio de um ciclo é alinhado pelo índice das amostras;
    * o ``.h5`` do ``adc_tool --export-hdf5``: as amostras brutas, a calibração com que foram exportadas e o
      cabeçalho do ``.bin`` de origem (a taxa); um exportado de um legado pede só a taxa.

    Sem ``parametros`` onde eles faltam, levanta :class:`CapturaSemCabecalho`, com o que o arquivo diz para
    perguntar; com eles onde o arquivo já diz, :class:`ErroSHAN` (nunca dois valores para a mesma coisa).
    ``formato``: o das amostras, ``"uint16"`` (o padrão) ou ``"int16"``; o ``.h5`` diz o dele. ``sondas_dir`` é onde
    procurar os perfis (:data:`PASTA_DAS_SONDAS_PADRAO`, por padrão). Levanta :class:`ErroSHAN` para um arquivo
    vazio, incoerente ou de outro tipo."""
    caminho = Path(caminho)
    if formato is not None and formato not in FORMATOS_NUMPY:
        raise ErroSHAN(f"formato desconhecido: {formato!r} (use 'uint16' ou 'int16').")
    tipo = TIPOS_DE_ARQUIVO.get(caminho.suffix.lower())
    if tipo is None:
        raise ErroSHAN(
            f"{caminho.name}: '{caminho.suffix or '(sem extensão)'}' não é uma captura que o SH-Analyzer "
            f"abre (.bin, .csv ou .h5).",
            o_que_fazer="Para dados de outro programa, use o Importar.",
            ajuda="abrir",
        )
    if not caminho.is_file():
        raise ErroSHAN(
            f"arquivo '{caminho}' não encontrado.",
            o_que_fazer="Confira o caminho: o arquivo pode ter mudado de pasta ou de nome.",
            ajuda="abrir",
        )
    abrir = {"bin": _abrir_bin, "csv": _abrir_csv, "h5": _abrir_hdf5}[tipo]
    with capturar_avisos() as avisos:
        ctx, amostras, formato, taxa_total, declarados, hdf5 = abrir(caminho, formato, sondas_dir, parametros)
        if parametros is None and ctx.cabecalho is None and hdf5 is not None and hdf5.importado_de:
            parametros = ParametrosSemCabecalho(taxa_total, tuple(ctx.canais))  # a taxa gravada na importação
        canais = _canais_da_captura(caminho, ctx, amostras, formato, taxa_total, declarados, avisos)
        if hdf5 is not None and len(hdf5.unidades) == len(canais):
            canais = tuple(replace(c, unidade_propria=u) for c, u in zip(canais, hdf5.unidades, strict=True))
        if hdf5 is not None and len(hdf5.nomes) == len(canais):
            canais = tuple(replace(c, nome=n) for c, n in zip(canais, hdf5.nomes, strict=True))
    return Captura(caminho, ctx.cabecalho, formato, amostras, canais, tuple(avisos), ctx, tipo, parametros, hdf5)


def abrir_ao_vivo(caminho: Path, blocos: int, *, sondas_dir: Path | None = None) -> Captura:
    """O que já chegou de uma captura em curso: o ``.parcial`` da saída contínua (``sh_placa.captura``), com o
    cabeçalho provisório e os ``blocos`` primeiros blocos inteiros (os que as linhas de progresso já contaram; o que
    vem depois pode estar pela metade). Os canais são os do :func:`abrir_captura`, com as unidades, as faixas, os
    ganhos e as sondas do cabeçalho; os campos de fim dele ainda não valem (a captura não acabou). Levanta
    :class:`ErroSHAN` sem o cabeçalho, com ``blocos`` < 1 ou com menos amostras no arquivo que esses blocos."""
    caminho = Path(caminho)
    if blocos < 1:
        raise ErroSHAN(f"{caminho.name}: o ao vivo precisa de pelo menos um bloco inteiro (pedidos {blocos}).")
    if not caminho.is_file() or ler_cabecalho(caminho) is None:
        raise ErroSHAN(
            f"{caminho.name}: não é uma captura do ler_adc em curso (sem o cabeçalho do SH-Analyzer).",
            o_que_fazer="Confira se o arquivo é o .bin que a placa está gravando.",
        )
    with capturar_avisos() as avisos:
        ctx = resolver_contexto_explicito(caminho, formato="uint16", sondas_dir=sondas_dir)
        cab = ctx.cabecalho
        assert cab is not None  # conferido acima (ler_cabecalho)
        n = blocos * cab.samples_per_buffer
        todas = carregar_amostras_bin(caminho, "uint16", ctx.offset_amostras)
        if len(todas) < n:
            raise ErroSHAN(
                f"{caminho.name}: {len(todas)} amostras no arquivo, menos que os {blocos} bloco(s) de "
                f"{cab.samples_per_buffer}.",
                o_que_fazer="Espere a placa gravar mais um bloco e tente de novo.",
            )
        amostras = todas[:n]
        canais = _canais_da_captura(
            caminho, ctx, amostras, "uint16", _taxa_do_cabecalho(cab), _declarados(cab, ctx.num_canais), avisos
        )
    return Captura(caminho, cab, "uint16", amostras, canais, tuple(avisos), ctx, "bin", None, None)


def _canais_da_captura(
    caminho: Path,
    ctx: ContextoCaptura,
    amostras,
    formato: str,
    taxa_total: float,
    declarados: list[bool],
    avisos: list[Aviso],
) -> tuple[CanalDaCaptura, ...]:
    """Os canais das amostras intercaladas (as visões de cada um, sem cópia). Um quadro final incompleto (um arquivo
    cortado) fica de fora; um perfil de sonda que não serve vira um aviso, e o canal abre sem ele."""
    n_canais = ctx.num_canais
    n_por_canal = len(amostras) // n_canais
    if n_por_canal == 0:
        raise ErroSHAN(
            f"{caminho.name}: {len(amostras)} amostra(s), menos que um ciclo dos {n_canais} canais.",
            o_que_fazer="Confira os canais pedidos, e se a cópia do arquivo terminou.",
            ajuda="abrir",
        )
    canais = []
    for posicao, numero in enumerate(ctx.canais):
        try:
            perfil, problema = perfil_para_correcao(ctx, numero, formato), ""
        except ErroSHAN as e:  # a CLI pararia aqui; a interface abre a captura e mostra o problema
            perfil, problema = None, str(e)
            avisos.append(Aviso("erro", problema))
        canais.append(
            CanalDaCaptura(
                numero=numero,
                posicao=posicao,
                amostras=amostras[posicao : n_por_canal * n_canais : n_canais],
                taxa_hz=taxa_total / n_canais,
                faixa_v=ctx.faixas[posicao],
                faixa_confiavel=ctx.faixas_confiaveis[posicao],
                ganho=ctx.ganhos[posicao],
                offset_v=ctx.offsets[posicao],
                grandeza=ctx.grandeza_do_canal(numero),
                sonda_id=ctx.sonda_id_do_canal(numero),
                perfil=perfil,
                formato=formato,
                problema_sonda=problema,
                ganho_declarado=declarados[posicao],
            )
        )
    return tuple(canais)


def crc32_das_amostras(caminho: Path) -> int | None:
    """O CRC-32 que o ``ler_adc`` gravou das amostras de um ``.bin`` (cabeçalho v9), lendo só o cabeçalho (sem abrir a
    captura); None num ``.bin`` sem ele ou de uma versão anterior, e em outro tipo de arquivo. Serve para reencontrar
    uma captura que mudou de lugar."""
    caminho = Path(caminho)
    if TIPOS_DE_ARQUIVO.get(caminho.suffix.lower()) != "bin":
        return None
    cabecalho = ler_cabecalho(caminho)
    return None if cabecalho is None else cabecalho.crc32_amostras


def _sem_parametros_se_tem_cabecalho(caminho: Path, parametros: ParametrosSemCabecalho | None) -> None:
    if parametros is not None:
        raise ErroSHAN(
            f"{caminho.name} tem o cabeçalho do SH-Analyzer: a taxa e os canais vêm dele.",
            o_que_fazer="Abra sem dizer a taxa nem os canais.",
            ajuda="abrir",
        )


def _taxa_do_cabecalho(cab: CabecalhoArquivo) -> float:
    """A taxa total que a PRU de fato gera (clock ÷ ticks), como no adc_tool: a pedida difere dela quando 200 MHz ÷
    taxa não é inteiro (102,4 kHz pedidos são 102.406,55 Hz, +64 ppm)."""
    return cab.frequencia_pru_hz or float(cab.frequencia_hz)


def _declarados(cab: CabecalhoArquivo | None, n_canais: int) -> list[bool]:
    """Se o ganho de cada canal foi declarado na captura (ler_adc --ganho, cabeçalho v9)."""
    ganhos = cab.ganho_por_canal if cab is not None and len(cab.lista_canais) == n_canais else ()
    return [i < len(ganhos) and bool(ganhos[i]) for i in range(n_canais)]


def _abrir_bin(caminho: Path, formato: str | None, sondas_dir: Path | None, parametros: ParametrosSemCabecalho | None):
    formato = formato or "uint16"
    if ler_cabecalho(caminho) is None:
        n_amostras = contar_amostras_arquivo_bin(caminho, formato, 0)
        if n_amostras == 0:
            raise ErroSHAN(
                f"'{caminho}' está vazio (0 amostras).",
                o_que_fazer="Confira se a captura ou a cópia terminou.",
                ajuda="abrir",
            )  # nada a perguntar
        if parametros is None:
            raise CapturaSemCabecalho(
                f"{caminho.name}: sem o cabeçalho do SH-Analyzer (o formato legado). Diga a taxa total e os canais.",
                tipo="bin",
                n_amostras=n_amostras,
            )
        ctx = resolver_contexto_explicito(
            caminho, formato=formato, canais_texto=parametros.texto_dos_canais, sondas_dir=sondas_dir
        )
        amostras = carregar_amostras_bin(caminho, formato, 0)
        return ctx, amostras, formato, parametros.taxa_total_hz, [False] * ctx.num_canais, None
    _sem_parametros_se_tem_cabecalho(caminho, parametros)
    ctx = resolver_contexto_explicito(caminho, formato=formato, sondas_dir=sondas_dir)
    cab = ctx.cabecalho
    assert cab is not None  # conferido acima (ler_cabecalho)
    n_amostras_arquivo = contar_amostras_arquivo_bin(caminho, formato, ctx.offset_amostras)
    conferir_consistencia_cabecalho(cab, ctx.canais, ctx.canais_veio_do_cabecalho, n_amostras_arquivo, formato)
    amostras = carregar_amostras_bin(caminho, formato, ctx.offset_amostras)
    return ctx, amostras, formato, _taxa_do_cabecalho(cab), _declarados(cab, ctx.num_canais), None


def _intercalacao_do_csv(caminho: Path, canal: np.ndarray, amostra: np.ndarray | None) -> tuple[tuple[int, ...], int]:
    """(os canais na ordem da intercalação, quantas linhas do começo pular para o primeiro ciclo começar no primeiro
    canal), pela coluna 'canal' de um '.csv' do ``adc_tool -c`` e pela 'amostra' (o índice da amostra bruta no
    '.bin' de origem: um '.csv' convertido com ``--inicio`` pode começar no meio de um ciclo)."""
    n_canais = len(np.unique(canal))
    if amostra is not None and len(amostra) > 1 and not np.all(np.diff(amostra) == 1):
        amostra = None  # mexido à mão: as linhas valem pela ordem, como na CLI
    posicao = (amostra if amostra is not None else np.arange(len(canal))) % n_canais
    ordem = np.empty(n_canais, dtype=np.int64)
    for p in range(n_canais):
        linhas = np.flatnonzero(posicao == p)
        if not len(linhas):
            raise ErroSHAN(
                f"{caminho.name}: a coluna 'canal' tem {n_canais} canais e menos linhas que um ciclo.",
                o_que_fazer="Exporte o CSV de novo com mais amostras.",
                ajuda="abrir",
            )
        ordem[p] = canal[linhas[0]]
    if not np.array_equal(canal, ordem[posicao]):
        raise ErroSHAN(
            f"{caminho.name}: a coluna 'canal' não segue um ciclo dos canais "
            f"{', '.join(map(str, ordem))} (o arquivo foi mexido?).",
            o_que_fazer="Exporte o CSV de novo a partir da captura.",
            ajuda="abrir",
        )
    return tuple(int(c) for c in ordem), int(-posicao[0] % n_canais)


def _abrir_csv(caminho: Path, formato: str | None, sondas_dir: Path | None, parametros: ParametrosSemCabecalho | None):
    formato = formato or "uint16"
    colunas = carregar_colunas_csv(caminho, formato)
    do_arquivo, pular = (
        (None, 0) if colunas.canal is None else _intercalacao_do_csv(caminho, colunas.canal, colunas.amostra)
    )
    if parametros is None:
        raise CapturaSemCabecalho(
            f"{caminho.name}: um .csv não tem o cabeçalho do SH-Analyzer. Diga a taxa total"
            + (" e os canais." if do_arquivo is None else "."),
            tipo="csv",
            canais=do_arquivo,
            n_amostras=len(colunas.valores),
        )
    if do_arquivo is not None and parametros.canais != do_arquivo:
        raise ErroSHAN(
            f"{caminho.name}: a coluna 'canal' diz os canais {', '.join(map(str, do_arquivo))}, não "
            f"{', '.join(map(str, parametros.canais))}.",
            o_que_fazer="Use os canais que o arquivo diz, ou não diga nenhum.",
            ajuda="abrir",
        )
    ctx = resolver_contexto_explicito(
        caminho, formato=formato, canais_texto=parametros.texto_dos_canais, sondas_dir=sondas_dir
    )
    return ctx, colunas.valores[pular:], formato, parametros.taxa_total_hz, [False] * ctx.num_canais, None


def _abrir_hdf5(caminho: Path, formato: str | None, sondas_dir: Path | None, parametros: ParametrosSemCabecalho | None):
    conteudo = ler_hdf5(caminho)
    if formato is not None and formato != conteudo.formato:
        raise ErroSHAN(
            f"{caminho.name}: as amostras do .h5 são {conteudo.formato}, não {formato}.",
            o_que_fazer="Use o formato que o arquivo diz, ou não diga nenhum.",
            ajuda="abrir",
        )
    formato, canais = conteudo.formato, tuple(conteudo.canais)
    cab = None if conteudo.cabecalho_bruto is None else interpretar_cabecalho(conteudo.cabecalho_bruto, caminho)
    if cab is None:
        if parametros is None and conteudo.taxa_total_hz:  # os dados importados gravam a taxa
            parametros = ParametrosSemCabecalho(conteudo.taxa_total_hz, canais)
        if parametros is None:
            raise CapturaSemCabecalho(
                f"{caminho.name}: exportado de um .bin sem o cabeçalho do SH-Analyzer. Diga a taxa total.",
                tipo="h5",
                canais=canais,
                n_amostras=len(conteudo.amostras),
            )
        if parametros.canais != canais:
            raise ErroSHAN(
                f"{caminho.name}: o .h5 diz os canais {', '.join(map(str, canais))}, não "
                f"{', '.join(map(str, parametros.canais))}.",
                o_que_fazer="Use os canais que o arquivo diz, ou não diga nenhum.",
                ajuda="abrir",
            )
        taxa_total = parametros.taxa_total_hz
    else:
        _sem_parametros_se_tem_cabecalho(caminho, parametros)
        taxa_total = _taxa_do_cabecalho(cab)
    # A calibração é a da exportação (o --faixa, o --ganho e o --offset dela, ou os do cabeçalho); a faixa é a real
    # do ADC onde coincide com a que o cabeçalho registra (a regra de resolver_faixas).
    reais = cab.faixa_adc_total_v_por_canal if cab is not None and len(cab.lista_canais) == len(canais) else ()
    confiaveis = [
        conteudo.importado_de is not None
        or (
            (real := reais[i] if i < len(reais) else None) is not None
            and abs(faixa_cli_do_total_v(real, formato) - faixa) <= TOLERANCIA_FAIXA_V
        )
        for i, faixa in enumerate(conteudo.faixas)
    ]  # a calibração de um importado é a exata
    ctx = ContextoCaptura(
        caminho_entrada=caminho,
        cabecalho=cab,
        offset_amostras=0,
        canais=list(canais),
        canais_veio_do_cabecalho=False,
        canais_exibir=list(canais),
        faixas=conteudo.faixas,
        ganhos=conteudo.ganhos,
        offsets=conteudo.offsets,
        faixas_confiaveis=confiaveis,
        overrides_grandeza={} if conteudo.grandezas is None else dict(zip(canais, conteudo.grandezas)),
        overrides_perfil={},
        sondas_dir=sondas_dir if sondas_dir is not None else SONDAS_DIR_PADRAO,
    )
    # O ganho está na unidade física se a captura o declarou ou se a exportação usou um --ganho.
    declarados = [
        d or g != 1.0 or conteudo.importado_de is not None
        for d, g in zip(_declarados(cab, len(canais)), conteudo.ganhos)
    ]
    origem = OrigemDoHdf5(
        conteudo.arquivo_origem,
        conteudo.trecho,
        conteudo.versao_codigo,
        conteudo.importado_de,
        conteudo.edicoes,
        conteudo.unidades,
        conteudo.nomes,
    )
    return ctx, conteudo.amostras, formato, taxa_total, declarados, origem


def conferir_integridade(
    captura: Captura, *, progresso: Callable[[float], None] | None = None, cancelado: Callable[[], bool] | None = None
) -> bool | None:
    """As amostras conferidas contra o CRC-32 que o ``ler_adc`` gravou no cabeçalho v9 (o ``info`` da CLI): True se
    o arquivo é o que a captura gravou, False se foi corrompido, truncado ou alterado, None se não há o CRC para
    conferir (sem o cabeçalho, até a v8, um ``.h5`` de só um trecho da captura) ou se ``cancelado()`` interrompeu. Lê
    as amostras inteiras (~1 s por GiB): rode fora da thread da interface, com ``progresso(fração)``.

    Num ``.h5`` com a captura inteira, confere as amostras dele (as do ``.bin``, byte a byte, se nada mudou)."""
    cab = captura.cabecalho
    if cab is None or cab.crc32_amostras is None:
        return None
    if captura.tipo == "bin":
        return conferir_crc_das_amostras(captura.caminho, cab, progresso=progresso, cancelado=cancelado)
    if captura.hdf5 is None or captura.hdf5.trecho != (0, cab.total_amostras_gravadas):
        return None
    dados = memoryview(np.ascontiguousarray(captura.amostras, dtype=FORMATOS_NUMPY[captura.formato])).cast("B")
    crc, bloco = 0, 1 << 24
    for inicio in range(0, len(dados), bloco):
        if cancelado is not None and cancelado():
            return None
        crc = zlib.crc32(dados[inicio : inicio + bloco], crc)
        if progresso is not None:
            progresso(min(1.0, (inicio + bloco) / len(dados)))
    return crc == cab.crc32_amostras
