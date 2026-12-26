"""As preferências do usuário (docs/gui-plan.md, GE-05): o tema e as fontes, o movimento, o separador decimal e os
prefixos dos eixos, as unidades próprias, as pastas e os limites do cache.

Cada uma é gravada na configuração (``configuracao.py``) quando muda e aplicada na partida
(:func:`aplicar_na_partida`, chamada pelo ``app.main``); a tela de configurações (``areas/configuracoes.py``) as
troca e as aplica na hora. Um valor gravado inválido (um arquivo editado à mão, de outra versão) vale como o padrão,
sem erro.

* **As pastas:** a dos dados (``$DADOS``: onde o diálogo de abrir começa sem um projeto aberto, e a base da pasta da
  sessão do dia, para onde vêm as capturas da placa: :func:`pasta_da_sessao`), a das sondas (onde
  os perfis das sondas registradas nas capturas são procurados ao abrir uma captura) e a do cache (as pirâmides e as
  materializações). Sem uma escolhida, vale a padrão (:func:`pasta_padrao`).
* **Os limites do cache** são dois, cada um com o seu uso: as pirâmides das capturas (a navegação) e as
  materializações (os traços transformados).
* **As unidades próprias** (``dados/unidades.py``) ficam gravadas como JSON: ``[{"simbolo", "grandeza",
  "prefixos"}]``.
* **Os modelos de estilo das figuras** (FG-02, ``dados/figura.py``): os estilos que o usuário salvou com um nome,
  que valem em qualquer projeto, como JSON: ``[{"nome", "estilo"}]``.
* **O aviso de versão nova** (``servicos/versao_nova.py``): se procura (o padrão: sim), quando procurou pela última
  vez (uma vez por dia) e a versão que o usuário mandou pular.
* **As placas conhecidas** (``sh_placa/conhecidas.py``: as em que o usuário já conectou, pelo nº de série, com o nome,
  a chave de host, os endereços e se o relógio dela é acertado a cada conexão), também como JSON. A chave SSH do
  aplicativo e os hosts conhecidos ficam numa pasta ao lado da configuração (:func:`pasta_da_placa`).
"""

from __future__ import annotations

import datetime
import json
import logging
import os
from collections.abc import Iterable, Sequence
from pathlib import Path

from PySide6.QtWidgets import QApplication
from sh_placa import conhecidas
from supraharmonicos.api import PASTA_DAS_SONDAS_PADRAO

from . import configuracao, escala_da_tela, idioma
from . import tela_de_carregamento as carregamento
from .componentes.numeros import SEPARADORES, definir_separador_decimal
from .configuracao import configuracoes, gravar, ler_texto, remover
from .dados import cache as cache_de_piramides
from .dados import figura as fig
from .dados import materializacao, pacotes, unidades
from .graficos.faixa import definir_prefixos_nos_eixos
from .graficos.opengl import definir_opengl
from .servicos import memoria
from .tema.aplicar import DENSIDADES, MODOS, MOVIMENTOS, aparencia
from .tema.fontes import escolher_fonte, familias_disponiveis
from .tema.tokens import ACENTOS, CONTRASTES, FONTE_INTERFACE, FONTE_MONO

log = logging.getLogger(__name__)

CHAVE_DO_TEMA = "aparencia/tema"
CHAVES_DAS_FONTES = {"interface": "aparencia/fonte_interface", "mono": "aparencia/fonte_mono"}
CHAVE_DO_MOVIMENTO = "aparencia/movimento"
CHAVE_DA_DENSIDADE = "aparencia/densidade"
CHAVE_DA_ESCALA = "aparencia/escala"
CHAVE_DA_ESCALA_DO_SISTEMA = "aparencia/seguir_a_escala_do_sistema"
CHAVE_DO_ACENTO = "aparencia/acento"
CHAVE_DO_CONTRASTE = "aparencia/contraste"
CHAVE_DAS_EXTENSOES = "extensoes/ligadas"
CHAVE_DE_REABRIR = "partida/reabrir_o_ultimo_projeto"
CHAVE_DA_INCERTEZA = "medidas/incerteza"
CHAVE_DA_RETENCAO = "aquisicao/retencao_de_pico"
CHAVE_DA_BARRA_NA_CURVA = "graficos/barra_na_curva"
ESCALAS = (90, 100, 110, 125, 150)
"""A escala da interface, em %: o monitor 4K e o projetor. O Qt só a aceita antes de criar a aplicação (o
``QT_SCALE_FACTOR``): ela vale ao reabrir (:func:`reabrir_o_aplicativo`)."""
CHAVE_DO_SEPARADOR = "numeros/separador_decimal"
CHAVE_DOS_PREFIXOS = "numeros/prefixos_nos_eixos"
CHAVE_DO_OPENGL = "graficos/opengl"
CHAVE_DAS_UNIDADES = "unidades/proprias"
CHAVE_DAS_PLACAS = "placa/conhecidas"
CHAVE_DO_CENARIO = "placa/cenario_do_simulador"
CHAVE_DO_PEDIDO = "aquisicao/ultimo_pedido"
CHAVE_DO_CADERNO = "aquisicao/caderno_visivel"
CHAVE_DAS_VERSOES_NOVAS = "atualizacoes/procurar"
CHAVE_DA_ULTIMA_CONSULTA = "atualizacoes/ultima_consulta"
CHAVE_DA_VERSAO_PULADA = "atualizacoes/versao_pulada"
CHAVE_DA_VERSAO_DISPONIVEL = "atualizacoes/versao_disponivel"
CHAVE_DA_ULTIMA_VERSAO_ABERTA = "atualizacoes/ultima_versao_aberta"
PASTAS = ("dados", "sondas", "cache")
CHAVES_DAS_PASTAS = {nome: f"pastas/{nome}" for nome in PASTAS}
CACHES = ("piramides", "materializacoes", "pacotes")
CHAVES_DOS_LIMITES = {nome: f"cache/limite_{nome}_bytes" for nome in (*CACHES, "resultados")}
"""Os caches, cada um na sua pasta, e os resultados das vistas, na memória (``servicos/memoria.py``)."""
LIMITES_PADRAO = {
    "resultados": memoria.orcamento_padrao(),
    "piramides": cache_de_piramides.LIMITE_PADRAO_BYTES,
    "materializacoes": materializacao.LIMITE_PADRAO_BYTES,
    "pacotes": pacotes.LIMITE_PADRAO_BYTES,
}
LIMITE_MINIMO_BYTES = 256 * 1024**2
"""O menor limite aceito: abaixo dele, o cache quase não guardaria nada entre uma sessão e outra (o que está aberto
fica sempre, mesmo acima do limite)."""
VARIAVEL_DOS_DADOS = "DADOS"


# ------------------------------------------------------------------ o tema e as fontes


def tema_salvo() -> str:
    """O modo de tema gravado (``"sistema"``, ``"escuro"`` ou ``"claro"``); ``"sistema"`` se não houver um válido."""
    modo = ler_texto(CHAVE_DO_TEMA, "sistema")
    return modo if modo in MODOS else "sistema"


def mudar_tema(modo: str) -> None:
    aparencia().aplicar(modo)
    gravar(CHAVE_DO_TEMA, modo)


def tela_de_carregamento_salva() -> str:
    """O estilo da tela de carregamento (``tela_de_carregamento.ESTILOS``; o espectro, o padrão)."""
    return carregamento.estilo_salvo()


def mudar_tela_de_carregamento(estilo: str) -> None:
    """Vale na próxima partida."""
    if estilo not in carregamento.ESTILOS:
        raise ValueError(f"estilo desconhecido: {estilo!r} (use {', '.join(carregamento.ESTILOS)})")
    gravar(carregamento.CHAVE, estilo)


def telas_do_sorteio() -> tuple[str, ...]:
    """Os desenhos que entram no sorteio da tela de carregamento "Aleatória" (todos, sem uma escolha)."""
    return carregamento.do_sorteio()


def mudar_telas_do_sorteio(estilos: Sequence[str]) -> None:
    """Vazia ou completa: todos, também os que vierem numa versão nova."""
    if set(estilos) - set(carregamento.DESENHOS):
        raise ValueError(f"desenho desconhecido em {estilos!r}")
    todos = not estilos or set(estilos) == set(carregamento.DESENHOS)
    gravar(carregamento.CHAVE_DO_SORTEIO, [] if todos else list(estilos))


def alternar_tema() -> None:
    """Troca entre o escuro e o claro, e grava a escolha."""
    mudar_tema("claro" if aparencia().tema.escuro else "escuro")


def aplicar_fontes_salvas(app: QApplication | None = None) -> None:
    """Aplica as fontes gravadas que ainda existem; uma que sumiu fica no padrão, sem erro."""
    for papel, chave in CHAVES_DAS_FONTES.items():
        familia = ler_texto(chave)
        if familia and familia in familias_disponiveis(papel):
            escolher_fonte(papel, familia, app)


def mudar_fonte(papel: str, familia: str) -> None:
    """A fonte da interface vale na hora para a aplicação inteira; a dos números, para o que se redesenha com o
    aviso da aparência (os eixos dos gráficos)."""
    escolher_fonte(papel, familia)
    gravar(CHAVES_DAS_FONTES[papel], familia)
    if papel == "mono":
        aparencia().avisar()


FONTES_PADRAO = {"interface": FONTE_INTERFACE, "mono": FONTE_MONO}


def fonte_salva_e_padrao(papel: str) -> bool:
    """Se a fonte ``papel`` é a de fábrica (nenhuma escolhida, ou a escolhida é ela)."""
    return ler_texto(CHAVES_DAS_FONTES[papel], FONTES_PADRAO[papel]) == FONTES_PADRAO[papel]


def voltar_fonte(papel: str) -> None:
    """A fonte de fábrica de ``papel`` (vale na hora, como a :func:`mudar_fonte`)."""
    remover(CHAVES_DAS_FONTES[papel])
    escolher_fonte(papel, FONTES_PADRAO[papel])
    if papel == "mono":
        aparencia().avisar()


# ------------------------------------------------------------------ o movimento e os números


def movimento_salvo() -> str:
    """``"sistema"`` (o padrão), ``"reduzido"`` ou ``"normal"``."""
    modo = ler_texto(CHAVE_DO_MOVIMENTO, "sistema")
    return modo if modo in MOVIMENTOS else "sistema"


def mudar_movimento(modo: str) -> None:
    aparencia().definir_movimento(modo)
    gravar(CHAVE_DO_MOVIMENTO, modo)


def densidade_salva() -> str:
    """``"confortavel"`` (o padrão) ou ``"compacta"`` (GE-05)."""
    densidade = ler_texto(CHAVE_DA_DENSIDADE, "confortavel")
    return densidade if densidade in DENSIDADES else "confortavel"


def mudar_densidade(densidade: str) -> None:
    aparencia().definir_densidade(densidade)
    gravar(CHAVE_DA_DENSIDADE, densidade)


def acento_salvo() -> str:
    """A cor de acento (``tokens.ACENTOS``; o céu, o padrão)."""
    acento = ler_texto(CHAVE_DO_ACENTO, "ceu")
    return acento if acento in ACENTOS else "ceu"


def contraste_salvo() -> str:
    """``"sistema"`` (o padrão), ``"normal"`` ou ``"alto"``."""
    contraste = ler_texto(CHAVE_DO_CONTRASTE, "sistema")
    return contraste if contraste in CONTRASTES else "sistema"


def mudar_acento(acento: str) -> None:
    aparencia().definir_cores(acento=acento)
    gravar(CHAVE_DO_ACENTO, acento)


def mudar_contraste(contraste: str) -> None:
    aparencia().definir_cores(contraste=contraste)
    gravar(CHAVE_DO_CONTRASTE, contraste)


def reabrir_o_ultimo_projeto() -> bool:
    """Se a partida sem arquivo reabre o último projeto (desligado, o padrão)."""
    return ler_texto(CHAVE_DE_REABRIR, "nao") == "sim"


def mudar_reabrir_o_ultimo_projeto(ligado: bool) -> None:
    gravar(CHAVE_DE_REABRIR, "sim" if ligado else "nao")


def extensoes_ligadas() -> bool:
    """Se as análises de terceiros são carregadas (EST-07; desligado, o padrão: elas rodam com as permissões de quem usa o
    programa)."""
    return ler_texto(CHAVE_DAS_EXTENSOES, "nao") == "sim"


def mudar_extensoes_ligadas(ligadas: bool) -> None:
    gravar(CHAVE_DAS_EXTENSOES, "sim" if ligadas else "nao")


def pasta_das_extensoes() -> Path:
    return configuracao.pasta_padrao_das_extensoes()


def retencao_de_pico() -> bool:
    """Se os medidores do ao vivo descem aos poucos depois de um pico (MOV-08; ligado, o padrão)."""
    return ler_texto(CHAVE_DA_RETENCAO, "sim") == "sim"


def mudar_retencao_de_pico(ligada: bool) -> None:
    gravar(CHAVE_DA_RETENCAO, "sim" if ligada else "nao")


def barra_na_curva() -> bool:
    """Se o clique numa curva abre a barra da aparência ao lado dele (TRA-02; ligado, o padrão)."""
    return ler_texto(CHAVE_DA_BARRA_NA_CURVA, "sim") == "sim"


def mudar_barra_na_curva(ligada: bool) -> None:
    gravar(CHAVE_DA_BARRA_NA_CURVA, "sim" if ligada else "nao")


def incerteza_nas_medidas() -> bool:
    """Se as tabelas mostram o ± de cada número (CIE-02; ligado, o padrão)."""
    return ler_texto(CHAVE_DA_INCERTEZA, "sim") == "sim"


def mudar_incerteza_nas_medidas(ligada: bool) -> None:
    gravar(CHAVE_DA_INCERTEZA, "sim" if ligada else "nao")


def trocar_a_versao_aberta(versao: str) -> str:
    """Guarda ``versao`` como a da última abertura e devolve a de antes ("" na primeira abertura)."""
    anterior = ler_texto(CHAVE_DA_ULTIMA_VERSAO_ABERTA, "")
    if versao != anterior:
        gravar(CHAVE_DA_ULTIMA_VERSAO_ABERTA, versao)
    return anterior


def escala_salva() -> int:
    try:
        escala = int(ler_texto(CHAVE_DA_ESCALA, "100"))
    except ValueError:
        return 100
    return escala if escala in ESCALAS else 100


def segue_a_escala_do_sistema() -> bool:
    """No Windows, se o aplicativo segue a escala do Windows (desligado: o tamanho do Linux na mesma tela,
    ``escala_da_tela``)."""
    return ler_texto(CHAVE_DA_ESCALA_DO_SISTEMA, "nao") == "sim"


def mudar_seguir_a_escala_do_sistema(ligado: bool) -> None:
    gravar(CHAVE_DA_ESCALA_DO_SISTEMA, "sim" if ligado else "nao")


_escala_em_uso = 100
_segue_o_sistema_em_uso = False


def escala_em_uso() -> int:
    """A escala com que esta aplicação abriu (a salva pode ser outra: ela vale ao reabrir)."""
    return _escala_em_uso


def escala_muda_ao_reabrir() -> bool:
    """Se a escala ou o "Seguir a escala do Windows" gravados não são os com que esta aplicação abriu."""
    return escala_salva() != _escala_em_uso or segue_a_escala_do_sistema() != _segue_o_sistema_em_uso


def aplicar_escala_salva() -> None:
    """Antes da ``QApplication``: põe no ``QT_SCALE_FACTOR`` a escala salva e, no Windows, a correção que dá à
    interface o tamanho do Linux na mesma tela (``escala_da_tela``; o de quem abriu o aplicativo com a variável já
    posta ganha)."""
    global _escala_em_uso, _segue_o_sistema_em_uso
    escala, seguir = escala_salva(), segue_a_escala_do_sistema()
    if escala_da_tela.posta_por_fora():
        return
    _escala_em_uso, _segue_o_sistema_em_uso = escala, seguir
    escala_da_tela.por_no_ambiente(escala_da_tela.fator_do_qt(escala, seguir))
    log.info("a escala da interface: %d %% (o QT_SCALE_FACTOR em %s)", escala, os.environ.get("QT_SCALE_FACTOR", "1"))


def mudar_escala(escala: int) -> int:
    """Grava a escala (a mais perto de :data:`ESCALAS`) e a devolve."""
    escala = min(ESCALAS, key=lambda e: abs(e - escala))
    gravar(CHAVE_DA_ESCALA, str(escala))
    return escala


def passo_da_escala(passos: int) -> int:
    """A escala ``passos`` degraus acima (ou abaixo) da salva, gravada."""
    i = ESCALAS.index(escala_salva())
    return mudar_escala(ESCALAS[max(0, min(len(ESCALAS) - 1, i + passos))])


def comando_para_reabrir() -> list[str]:
    """O mesmo comando que abriu este processo (o executável empacotado, o ``python -m`` ou o script). De um
    ``.AppImage``, o arquivo dele (o executável de dentro some com a montagem quando este processo fecha)."""
    import sys

    from .atalho import executavel_do_pacote

    executavel = executavel_do_pacote() if getattr(sys, "frozen", False) else sys.executable
    return [executavel, *getattr(sys, "orig_argv", [sys.executable, *sys.argv])[1:]]


def separador_salvo() -> str:
    """O separador decimal gravado: ``","`` ou ``"."``. Sem um gravado, o do idioma da interface (a vírgula no
    português, o ponto no inglês)."""
    padrao = "." if idioma.idioma_efetivo() == "en" else ","
    separador = ler_texto(CHAVE_DO_SEPARADOR, padrao)
    return separador if separador in SEPARADORES else padrao


def separador_padrao() -> str:
    """O separador sem um escolhido: o do idioma da interface."""
    return "." if idioma.idioma_efetivo() == "en" else ","


def voltar_separador() -> None:
    """Sem separador escolhido: volta a seguir o idioma (vale na hora)."""
    remover(CHAVE_DO_SEPARADOR)
    definir_separador_decimal(separador_padrao())
    aparencia().avisar()


def mudar_separador(separador: str) -> None:
    """Troca o separador decimal da escrita de todos os números (a leitura aceita os dois) e avisa quem os mostra."""
    definir_separador_decimal(separador)
    gravar(CHAVE_DO_SEPARADOR, separador)
    aparencia().avisar()


def prefixos_salvos() -> bool:
    """Se os eixos escolhem o prefixo do SI pela faixa visível (o padrão: sim)."""
    return ler_texto(CHAVE_DOS_PREFIXOS, "sim") != "nao"


def mudar_prefixos_nos_eixos(ligados: bool) -> None:
    definir_prefixos_nos_eixos(ligados)
    gravar(CHAVE_DOS_PREFIXOS, "sim" if ligados else "nao")
    aparencia().avisar()


def opengl_salvo() -> bool:
    """Se os gráficos desenham pelo OpenGL (desligado, o padrão: ``graficos/opengl.py``)."""
    return ler_texto(CHAVE_DO_OPENGL, "nao") == "sim"


def mudar_opengl(ligado: bool) -> int:
    gravar(CHAVE_DO_OPENGL, "sim" if ligado else "nao")
    return definir_opengl(ligado)


# ------------------------------------------------------------------ o aviso de versão nova


def procurar_versoes_novas() -> bool:
    """Se a janela procura uma versão nova ao abrir (uma vez por dia; o padrão: sim)."""
    return ler_texto(CHAVE_DAS_VERSOES_NOVAS, "sim") != "nao"


def mudar_procurar_versoes_novas(ligado: bool) -> None:
    gravar(CHAVE_DAS_VERSOES_NOVAS, "sim" if ligado else "nao")


def ultima_consulta() -> float | None:
    """Quando a última consulta foi feita (segundos da época), ou ``None``."""
    try:
        return float(ler_texto(CHAVE_DA_ULTIMA_CONSULTA, ""))
    except ValueError:
        return None


def marcar_consulta(quando: float) -> None:
    gravar(CHAVE_DA_ULTIMA_CONSULTA, repr(float(quando)))


def versao_pulada() -> str:
    return ler_texto(CHAVE_DA_VERSAO_PULADA, "")


def pular_versao(versao: str) -> None:
    gravar(CHAVE_DA_VERSAO_PULADA, versao)


def versao_disponivel():
    """A última versão nova que a consulta achou (um ``servicos.versao_nova.Lancamento``), guardada para o aviso da
    barra continuar nas aberturas seguintes, sem consultar de novo; ``None`` sem uma."""
    from .servicos import versao_nova

    try:
        dados = json.loads(ler_texto(CHAVE_DA_VERSAO_DISPONIVEL, "") or "null")
    except ValueError:
        return None
    return versao_nova.lancamento_de_dict(dados) if isinstance(dados, dict) else None


def guardar_versao_disponivel(lancamento) -> None:
    """Guarda a versão nova achada (``None``: não há uma)."""
    from .servicos import versao_nova

    gravar(
        CHAVE_DA_VERSAO_DISPONIVEL,
        "" if lancamento is None else json.dumps(versao_nova.lancamento_para_dict(lancamento), ensure_ascii=False),
    )


# ------------------------------------------------------------------ as unidades próprias


def unidades_salvas() -> list[unidades.Unidade]:
    """As unidades próprias gravadas; uma inválida (ou que entrou no catálogo numa versão nova) fica de fora."""
    try:
        dados = json.loads(ler_texto(CHAVE_DAS_UNIDADES, "[]") or "[]")
    except json.JSONDecodeError:
        return []
    lidas = []
    for d in dados if isinstance(dados, list) else ():
        try:
            lidas.append(unidades.propria(d["simbolo"], d.get("grandeza", ""), bool(d.get("prefixos", False))))
        except (KeyError, TypeError, AttributeError, unidades.UnidadeInvalida):
            continue
    return lidas


def mudar_unidades(lista: Iterable[unidades.Unidade]) -> None:
    """Troca as unidades próprias, grava e avisa quem escreve números e rótulos com elas."""
    unidades.definir_proprias(lista)
    gravar(
        CHAVE_DAS_UNIDADES,
        json.dumps(
            [{"simbolo": u.simbolo, "grandeza": u.grandeza, "prefixos": u.prefixos} for u in unidades.proprias()],
            ensure_ascii=False,
        ),
    )
    aparencia().avisar()


# ------------------------------------------------------------------ os modelos de estilo das figuras

CHAVE_DOS_ESTILOS = "figuras/modelos_de_estilo"


def modelos_de_estilo() -> list[fig.ModeloDeEstilo]:
    """Os modelos de estilo salvos, na ordem em que foram salvos (um que não vale fica de fora)."""
    try:
        dados = json.loads(ler_texto(CHAVE_DOS_ESTILOS, "[]"))
    except ValueError:
        return []
    return fig.modelos_de_estilo_de_json(dados)


def mudar_modelos_de_estilo(modelos: Iterable[fig.ModeloDeEstilo]) -> None:
    gravar(CHAVE_DOS_ESTILOS, json.dumps(fig.modelos_de_estilo_para_json(modelos), ensure_ascii=False))


def guardar_modelo_de_estilo(modelo: fig.ModeloDeEstilo) -> None:
    """Guarda ``modelo`` (um de mesmo nome é trocado, no lugar dele)."""
    modelos = modelos_de_estilo()
    nomes = [m.nome for m in modelos]
    if modelo.nome in nomes:
        modelos[nomes.index(modelo.nome)] = modelo
    else:
        modelos.append(modelo)
    mudar_modelos_de_estilo(modelos)


def apagar_modelo_de_estilo(nome: str) -> None:
    mudar_modelos_de_estilo(m for m in modelos_de_estilo() if m.nome != nome)


# ------------------------------------------------------------------ as placas conhecidas


def placas_conhecidas() -> tuple[conhecidas.PlacaConhecida, ...]:
    """As placas gravadas; uma estragada (um arquivo editado à mão, de outra versão) fica de fora, e as outras valem."""
    try:
        dados = json.loads(ler_texto(CHAVE_DAS_PLACAS, "[]") or "[]")
    except json.JSONDecodeError:
        return ()
    return conhecidas.de_lista(dados)


def mudar_placas_conhecidas(placas: Iterable[conhecidas.PlacaConhecida]) -> None:
    gravar(CHAVE_DAS_PLACAS, json.dumps(conhecidas.para_lista(placas), ensure_ascii=False))


def cenario_do_simulador() -> str:
    """O último cenário escolhido para o simulador (``sh_placa.simulador.CENARIOS``; um que não existe mais vira o
    da rede de 60 Hz)."""
    from sh_placa.cenarios import CENARIOS

    nome = ler_texto(CHAVE_DO_CENARIO, "normal") or "normal"
    return nome if nome in CENARIOS else "normal"


def mudar_cenario_do_simulador(nome: str) -> None:
    gravar(CHAVE_DO_CENARIO, nome)


def ultimo_pedido():
    """O pedido de captura da última vez (o formulário da Aquisição volta com ele); ``None`` sem um, ou num que não
    se lê mais (de outra versão)."""
    from sh_placa import pedido

    texto = ler_texto(CHAVE_DO_PEDIDO, "")
    if not texto:
        return None
    try:
        return pedido.de_dict(json.loads(texto))
    except ValueError:
        return None


def mudar_ultimo_pedido(p) -> None:
    from sh_placa import pedido

    gravar(CHAVE_DO_PEDIDO, json.dumps(pedido.para_dict(p), ensure_ascii=False))


def caderno_visivel() -> bool:
    """Se a seção Capturar mostra a coluna do caderno de bancada (o padrão: sim)."""
    return ler_texto(CHAVE_DO_CADERNO, "sim") != "nao"


def mudar_caderno_visivel(visivel: bool) -> None:
    gravar(CHAVE_DO_CADERNO, "sim" if visivel else "nao")


def pasta_da_placa() -> Path:
    """A pasta da chave SSH do aplicativo (``id_ed25519``, só o dono lê) e dos hosts conhecidos (``known_hosts``, no
    formato do OpenSSH): ao lado do arquivo da configuração, em ``placa/`` (docs/gui-plan.md, 11.2)."""
    return Path(configuracoes().fileName()).parent / "placa"


# ------------------------------------------------------------------ as pastas


def pasta_padrao(nome: str) -> Path:
    """A pasta usada sem uma escolhida: a dos dados é a da variável ``$DADOS`` (se existir) ou a pessoal; a das
    sondas, a do SH-Analyzer; a do cache, a do sistema (``platformdirs``)."""
    if nome == "dados":
        variavel = os.environ.get(VARIAVEL_DOS_DADOS)
        return Path(variavel) if variavel and Path(variavel).is_dir() else Path.home()
    if nome == "sondas":
        return Path(PASTA_DAS_SONDAS_PADRAO)
    if nome == "cache":
        return cache_de_piramides.pasta_padrao().parent
    raise ValueError(f"pasta desconhecida: {nome!r} (use {', '.join(PASTAS)})")


def pasta_escolhida(nome: str) -> Path | None:
    """A pasta escolhida nas configurações, ou ``None`` (vale a padrão)."""
    if nome not in CHAVES_DAS_PASTAS:
        raise ValueError(f"pasta desconhecida: {nome!r} (use {', '.join(PASTAS)})")
    texto = ler_texto(CHAVES_DAS_PASTAS[nome]).strip()
    return Path(texto) if texto else None


def pasta(nome: str) -> Path:
    """A pasta em uso: a escolhida ou a padrão."""
    return pasta_escolhida(nome) or pasta_padrao(nome)


DADOS_DO_LABORATORIO = Path.home() / "Documents" / "sh-analyzer-data"
"""A pasta dos dados do laboratório sem uma escolhida nem o ``$DADOS``: a mesma do ``scripts/sessao_lab.sh``."""


def pasta_da_sessao(dia: datetime.date | None = None) -> Path:
    """A pasta da sessão do dia, para onde vêm as capturas da placa: ``<dados>/lab/AAAA-MM-DD``, a mesma do ``lab
    trazer``. ``<dados>`` é a pasta escolhida, senão o ``$DADOS``, senão a do ``sessao_lab.sh``."""
    variavel = os.environ.get(VARIAVEL_DOS_DADOS)
    base = pasta_escolhida("dados") or (Path(variavel) if variavel else DADOS_DO_LABORATORIO)
    return base / "lab" / (dia or datetime.date.today()).isoformat()


def pasta_do_caderno() -> Path:
    """A pasta do caderno de notas (``componentes/caderno_de_notas.py``): ``<dados>/caderno``, com ``<dados>`` como
    na :func:`pasta_da_sessao`. Criada na primeira página."""
    variavel = os.environ.get(VARIAVEL_DOS_DADOS)
    base = pasta_escolhida("dados") or (Path(variavel) if variavel else DADOS_DO_LABORATORIO)
    return base / "caderno"


def mudar_pasta(nome: str, caminho: Path | None) -> None:
    """Escolhe a pasta ``nome``; ``None`` volta à padrão."""
    if nome not in CHAVES_DAS_PASTAS:
        raise ValueError(f"pasta desconhecida: {nome!r} (use {', '.join(PASTAS)})")
    gravar(CHAVES_DAS_PASTAS[nome], str(caminho) if caminho is not None else "")


def pasta_do_cache(nome: str) -> Path:
    """A pasta de um dos caches (``"piramides"``, ``"materializacoes"`` ou ``"pacotes"``) dentro da pasta do cache."""
    if nome not in CACHES:
        raise ValueError(f"cache desconhecido: {nome!r} (use {', '.join(CACHES)})")
    return pasta("cache") / nome


# ------------------------------------------------------------------ os limites do cache


def limite(nome: str) -> int:
    """O limite do cache ``nome`` em bytes (o gravado, ou o padrão se não houver um válido)."""
    if nome not in CHAVES_DOS_LIMITES:
        raise ValueError(f"cache desconhecido: {nome!r} (use {', '.join(CHAVES_DOS_LIMITES)})")
    try:
        valor = int(ler_texto(CHAVES_DOS_LIMITES[nome]))
    except ValueError:
        return LIMITES_PADRAO[nome]
    return valor if valor >= LIMITE_MINIMO_BYTES else LIMITES_PADRAO[nome]


def voltar_limite(nome: str) -> None:
    """O limite de fábrica do cache ``nome`` (:data:`LIMITES_PADRAO`)."""
    remover(CHAVES_DOS_LIMITES[nome])


def mudar_limite(nome: str, limite_bytes: int) -> None:
    if nome not in CHAVES_DOS_LIMITES:
        raise ValueError(f"cache desconhecido: {nome!r} (use {', '.join(CHAVES_DOS_LIMITES)})")
    if limite_bytes < LIMITE_MINIMO_BYTES:
        raise ValueError(f"o limite mínimo é de {LIMITE_MINIMO_BYTES // 1024**2} MiB")
    gravar(CHAVES_DOS_LIMITES[nome], str(int(limite_bytes)))


# ------------------------------------------------------------------ a partida


def aplicar_na_partida(app: QApplication | None = None) -> None:
    """O que vale antes da janela abrir: as fontes, a cor de acento e o contraste, o movimento, o separador decimal, os prefixos dos eixos, o OpenGL
    dos gráficos e as unidades próprias (o tema vai na criação da aplicação; as pastas e os limites, quando a janela cria os
    serviços)."""
    aplicar_fontes_salvas(app)
    aparencia(app).definir_cores(acento_salvo(), contraste_salvo())
    aparencia(app).definir_movimento(movimento_salvo())
    aparencia(app).definir_densidade(densidade_salva())
    definir_separador_decimal(separador_salvo())
    definir_prefixos_nos_eixos(prefixos_salvos())
    definir_opengl(opengl_salvo())
    unidades.definir_proprias(unidades_salvas())
