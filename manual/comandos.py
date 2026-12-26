"""Os comandos e os atalhos do manual (``manual/paginas/comandos.md``), gerados das ações da janela do aplicativo: toda
ação, com o atalho e a seção do guia que a explica, e os gestos do mouse da paleta.

    uv run --extra gui python manual/comandos.py            # refaz a página
    uv run --extra gui python manual/comandos.py --conferir  # falha se ela não é a do aplicativo de hoje

``tests/gui/test_manual_comandos.py`` cobra as duas coisas que fazem do manual o de todas as funções: cada ação da janela
tem uma seção aqui, e o texto dessa seção cita a ação pelo nome ou pelo atalho; e a página commitada é a gerada.
"""

from __future__ import annotations

import os
import re
import sys
import tempfile
from pathlib import Path

PASTA = Path(__file__).resolve().parent
PAGINA = PASTA / "paginas" / "comandos.md"

SECAO_DE_CADA_ACAO = {
    "ima": "ima",
    "angulo": "ima",
    "desfazer": "janela",
    "refazer": "janela",
    "historico": "janela",
    "paleta": "janela",
    "novidades": "configuracoes",
    "atalhos": "janela",
    "ajuda": "janela",
    "redesenhar_graficos": "configuracoes",
    "estado_dos_graficos": "configuracoes",
    "tempo_dos_quadros": "configuracoes",
    "relatar_problema": "configuracoes",
    "primeiros_passos": "primeiros-passos",
    "tour": "primeiros-passos",
    "alternar_tema": "configuracoes",
    "configuracoes": "configuracoes",
    "sobre": "configuracoes",
    "layout_padrao": "janela",
    "salvar_disposicao": "janela",
    "aumentar_escala": "configuracoes",
    "diminuir_escala": "configuracoes",
    "vista_em_janela": "janela",
    "restaurar_de_fabrica": "configuracoes",
    "apagar_os_dados": "configuracoes",
    "reabrir": "configuracoes",
    "modo_foco": "janela",
    "abrir": "abrir",
    "importar": "abrir",
    "gerar_sinal": "gerar-sinal",
    "demonstracao_vazamento": "didatico",
    "demonstracao_aliasing": "didatico",
    "demonstracao_resolucao": "didatico",
    "novo_projeto": "projeto",
    "abrir_projeto": "projeto",
    "salvar": "projeto",
    "salvar_como": "projeto",
    "nova_vista": "projeto",
    "figura_da_vista": "figuras",
    "exportar_dados": "barra-da-vista",
    "recortar": "recortar",
    "corrigir_dados": "corrigir",
    "publicar": "publicar",
    "relatorio": "relatorio",
    "lote": "lote",
    "gravar_script": "scripts",
    "console": "console",
    "fechar_vista": "projeto",
    "espectro": "espectro",
    "bandas": "bandas",
    "espectrograma": "espectrograma",
    "harmonicos": "harmonicos",
    "xy": "xy",
    "histograma": "histograma",
    "eventos": "eventos",
    "qualidade": "qualidade",
    "transferencia": "transferencia",
    "metricas": "metricas",
    "instrumento": "instrumento",
    "aliasing": "aliasing",
    "perfis_de_sonda": "perfis",
    "alinhar": "alinhar",
    "medir_tons": "tons",
    "disposicao_uma": "janela",
    "disposicao_lado_a_lado": "janela",
    "disposicao_empilhadas": "janela",
    "disposicao_uma_e_duas": "janela",
    "disposicao_dois_por_dois": "janela",
    "ligar_eixos": "janela",
    "remover_selecionados": "tempo",
    "caderno": "caderno",
    "painel_projeto": "janela",
    "painel_inspetor": "janela",
    "painel_inferior": "janela",
    "fixar_projeto": "janela",
    "fixar_inspetor": "janela",
    "fixar_inferior": "janela",
    "fixar_caderno": "janela",
}
"""A seção do guia (``docs/gui-guide.md``) que explica cada ação da janela, pelo nome do objeto dela."""

TECLAS = {"=": "equal", "-": "minus", "/": "slash", ",": "comma", "+": "plus"}


def teclas(atalho: str) -> str:
    """O atalho do Qt (``Ctrl+Shift+E``) como as teclas do manual (``++ctrl+shift+e++``)."""
    if not atalho:
        return ""
    partes = atalho.split("+") if not atalho.endswith("++") else [*atalho[:-2].split("+"), "+"]
    return "++" + "+".join(TECLAS.get(p, p.lower()) for p in partes if p) + "++"


def nome_da_acao(texto: str) -> str:
    """O texto da ação como aparece na tela: sem o ``&`` do atalho."""
    return texto.replace("&", "")


def citada(texto_da_acao: str, atalho: str, texto_da_secao: str) -> bool:
    """Se a seção cita a ação: pelo nome (sem as reticências, sem diferenciar maiúsculas, com as quebras de linha do
    texto como espaços) ou pelo atalho. Um nome de família ("Soltar o painel por cima: Projeto") vale citado pelas
    duas partes."""
    secao = re.sub(r"\s+", " ", texto_da_secao).casefold()
    nome = nome_da_acao(texto_da_acao).replace("…", "").strip().casefold()
    if bool(atalho and atalho in texto_da_secao) or nome in secao:
        return True
    familia, _, item = nome.partition(": ")
    return bool(item) and familia in secao and item in secao


def pagina(acoes: list[tuple[str, str, str]], gestos: tuple[tuple[str, str], ...]) -> str:
    """A página: as ações (o nome do objeto, o texto, o atalho) por capítulo, na ordem dos capítulos e das seções, e os
    gestos."""
    sys.path.insert(0, str(PASTA))
    import montar

    secoes = montar.secoes_do_guia("pt")
    numero = {}
    for n, (_capitulo, entradas) in enumerate(montar.CAPITULOS, 1):
        for m, entrada in enumerate(entradas, 1):
            if entrada.startswith("guia:"):
                numero[entrada.removeprefix("guia:")] = (n, m)
    linhas = [
        "---",
        "description: Todos os comandos do SH-Analyzer, com o atalho e onde cada um é explicado, e os gestos do mouse.",
        "---",
        "",
        "# Os comandos e os atalhos",
        "",
        "Toda ação do SH-Analyzer está na **paleta de comandos** (++ctrl+k++), com o atalho dela, e ++ctrl+slash++ mostra",
        "estes atalhos dentro do aplicativo. No macOS, a tecla ++cmd++ faz o papel do ++ctrl++.",
        "",
        '!!! info "Gerada do aplicativo"',
        "    Esta página sai das ações da própria janela (`manual/comandos.py`), e um teste confere que ela é a da versão",
        "    de hoje: um comando novo sem explicação no manual não passa.",
        "",
    ]
    por_capitulo: dict[int, list[tuple[tuple[int, int], str, str, str]]] = {}
    for objeto, texto, atalho in acoes:
        secao = SECAO_DE_CADA_ACAO[objeto]
        n, m = numero[secao]
        titulo = secoes[secao][0]
        onde = f"[{n}.{m} {titulo}](guia/{secao}.md)"
        por_capitulo.setdefault(n, []).append(((n, m), nome_da_acao(texto), teclas(atalho), onde))
    for n in sorted(por_capitulo):
        linhas += [f"## {n}. {montar.CAPITULOS[n - 1][0]}", "", "| Comando | Atalho | Explicado em |", "|---|---|---|"]
        for _ordem, texto, atalho, onde in sorted(por_capitulo[n], key=lambda x: (x[0], x[1])):
            linhas.append(f"| {texto} | {atalho} | {onde} |")
        linhas.append("")
    linhas += [
        "## No mouse e nos gráficos",
        "",
        "Os gestos e os atalhos que valem dentro de um gráfico, nas Figuras, no caderno e no terminal da placa.",
        "",
        "| O que faz | Como |",
        "|---|---|",
    ]
    linhas += [f"| {o_que} | {como.replace('|', '/')} |" for o_que, como in gestos]
    return "\n".join(linhas) + "\n"


def da_janela() -> str:
    """A página das ações de uma janela nova do aplicativo, sem ler nem gravar a configuração do usuário."""
    with tempfile.TemporaryDirectory(prefix="comandos-") as pasta:
        os.environ.update(
            QT_QPA_PLATFORM="offscreen",
            SH_ANALYZER_IDIOMA="pt-BR",
            SH_ANALYZER_SEM_MOVIMENTO="1",
            SH_ANALYZER_CONFIG=str(Path(pasta) / "config"),
            SH_ANALYZER_CACHE=str(Path(pasta) / "cache"),
            SH_ANALYZER_LOG=str(Path(pasta) / "log"),
        )
        (Path(pasta) / "config").mkdir()
        (Path(pasta) / "config" / "SH-Analyzer.ini").write_text("[ajuda]\nprimeiros_passos=vistos\n", encoding="utf-8")
        from sh_analyzer_gui.app import criar_aplicacao
        from sh_analyzer_gui.componentes.paleta import GESTOS
        from sh_analyzer_gui.janela import JanelaPrincipal

        criar_aplicacao([], tema="claro")
        janela = JanelaPrincipal()
        try:
            acoes = [(n, a.text(), a.shortcut().toString()) for n, a in janela.acoes.items()]
            return pagina(acoes, GESTOS)
        finally:
            janela.projeto.pilha.setClean()
            janela.close()
            janela.deleteLater()


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    texto = da_janela()
    if "--conferir" in argv:
        if PAGINA.read_text(encoding="utf-8") != texto:
            sys.stderr.write(f"{PAGINA} não é a do aplicativo de hoje: rode manual/comandos.py\n")
            return 1
        return 0
    PAGINA.write_text(texto, encoding="utf-8")
    sys.stdout.write(f"{PAGINA}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
