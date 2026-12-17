# O manual definitivo, etapa 1: a cara nova e o começo — plano

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** O manual em português só, com a identidade da página do projeto, um portal, dez capítulos numerados, o
capítulo 1 (Instalar) inteiro, os primeiros passos ampliados e o glossário ao passar o mouse; publicado a cada mudança.

**Architecture:** O `manual/montar.py` continua juntando as páginas e chamando o MkDocs (`--strict`). Ganha a tabela
`CAPITULOS` (de onde sai a navegação numerada) e as páginas próprias do site em `manual/paginas/` (com a sintaxe do
Material: abas, avisos, teclas), preenchidas com as marcas `@NOME@` como a página do projeto.

**Tech Stack:** MkDocs 1.6, Material 9.8 (travado `<10`), pymdown-extensions (já vem com o Material), mkdocstrings.

**Spec:** `docs/superpowers/specs/2026-12-17-manual-definitivo-design.md`

## Global Constraints

- Só em português: sem o plugin `i18n`, `theme.language: pt-BR`.
- Nada carregado de fora: as fontes em `assets/fontes/`, nenhum `http` no CSS.
- Os endereços `manual/guia/<id>/` e os `{#id}` do `docs/gui-guide.md` não mudam; o `docs/gui-guide.md` continua em
  Markdown comum (sem abas, avisos nem `++tecla++`).
- O `mkdocs build --strict` passa (`scripts/ci.sh manual`).
- Nenhum número sem conferir no código, no README ou no próprio aplicativo; o winget não é anunciado (o envio ao
  `winget-pkgs` espera o dono).
- Os commits em português, sem atribuição.

## Review Focus

- O `--strict` derruba a construção por um link de uma página nova para uma página que não existe: o teste de
  montagem roda o MkDocs? Não (precisa do extra `manual`): o `scripts/ci.sh manual` local é o passo de verificação
  de cada tarefa que mexe em links.
- Uma seção nova no `gui-guide.md` sem capítulo some da navegação: `test_cada_secao_do_guia_mora_num_capitulo`.
- A versão dos downloads à frente da release publicada (o `main` com a versão nova antes da tag): o workflow passa
  `SH_ANALYZER_VERSAO_DO_SITE`; `test_os_downloads_usam_a_versao_pedida`.
- O glossário com um termo sem definição curta, ou repetido: `test_o_glossario_vira_as_dicas_do_mouse`.
- As abas do capítulo 1 com os comandos do apt diferentes dos da página do projeto: `test_o_capitulo_instalar_tem_os_comandos_do_apt`.

---

### Task 1: Só português, a identidade e os recursos do Material

**Files:**
- Modify: `manual/montar.py`, `manual/mkdocs.yml`, `manual/estilo.css`
- Test: `tests/test_manual.py`

**Interfaces:**
- Produces: `montar.montar(fonte) -> Path` grava só `fonte/docs/` (sem `pt/` e `en/`); `fonte/docs/assets/fontes/*.ttf`.

- [ ] Teste `test_o_site_e_so_em_portugues_com_a_letra_do_aplicativo`: monta (com as receitas trocadas por nada, como
  os testes atuais); o `mkdocs.yml` não tem `i18n`, tem `language: pt-BR`, `pymdownx.keys`, `pymdownx.tabbed`,
  `abbr`, `content.tabs.link`, `content.tooltips`, `navigation.instant`; `docs/assets/fontes/` tem as três Atkinson;
  o `estilo.css` não tem `http`.
- [ ] Rodar e ver falhar.
- [ ] Implementar: tirar o laço dos idiomas, o `INICIO["en"]`, as `@TRADUCOES@`; copiar as fontes; o CSS com as cores
  da página do projeto (o fundo `#f3f5f9`/`#0f1a2e`, o céu `#0369a1`/`#7dd3fc`, o âmbar), o cabeçalho claro e a
  letra; `extra.homepage` para a página do projeto.
- [ ] Rodar o teste e `scripts/ci.sh manual` (o `--strict`).
- [ ] Commit.

### Task 2: Os capítulos numerados

**Files:**
- Modify: `manual/montar.py`, `manual/mkdocs.yml`
- Test: `tests/test_manual.py`

**Interfaces:**
- Produces: `CAPITULOS: list[tuple[str, list[str]]]` (o título sem número; as entradas: `"guia:<id>"`, um arquivo
  `.md` da pasta do site, ou `"receitas"`); `navegacao() -> str` (o YAML do `nav`).

- [ ] Testes `test_cada_secao_do_guia_mora_num_capitulo` (cada id do guia em exatamente um capítulo, nenhum id que o
  guia não tem) e `test_a_navegacao_e_numerada` (o `nav` tem `1. Instalar`, `2. Primeiros passos`... e `3.1 ` na
  primeira página do capítulo 3).
- [ ] Rodar e ver falhar.
- [ ] Implementar a tabela e o `nav` numerado; o título de cada página do guia ganha o número (`# 4.2 O espectro`).
- [ ] Rodar o teste e o `scripts/ci.sh manual`.
- [ ] Commit.

### Task 3: O capítulo 1, Instalar, e o portal

**Files:**
- Create: `manual/paginas/index.md`, `manual/paginas/instalar.md`
- Modify: `manual/montar.py`, `.github/workflows/apt.yml`
- Test: `tests/test_manual.py`

**Interfaces:**
- Consumes: `repositorio_apt.instrucoes() -> list[str]`; `CAPITULOS` (Task 2).
- Produces: `paginas_do_site(pasta: Path, versao: str) -> None` (preenche `@VERSAO@`, `@COMANDOS_DO_APT@`,
  `@BAIXAR_*@`); `versao_do_site() -> str` (o `SH_ANALYZER_VERSAO_DO_SITE`, senão a do `pyproject.toml`).

- [ ] Testes `test_o_capitulo_instalar_tem_os_comandos_do_apt`, `test_os_downloads_usam_a_versao_pedida` (com a
  variável em `9.8.7`, os links `.../download/v9.8.7/sh-analyzer-v9.8.7-windows-x64.exe` etc.) e
  `test_o_portal_tem_um_cartao_por_capitulo`.
- [ ] Rodar e ver falhar.
- [ ] Escrever as páginas (as abas Ubuntu/Pop!_OS/Debian, Windows, macOS, outras distribuições; atualizar;
  desinstalar; conferir o download; a tabela de problemas: só o que o empacotamento e o README dizem) e o portal.
- [ ] O workflow: o `SH_ANALYZER_VERSAO_DO_SITE` da última release no passo do manual; publicar também quando
  `manual/**`, `docs/gui-guide.md` ou `examples/recipes/**` mudam.
- [ ] Rodar os testes e o `scripts/ci.sh manual`.
- [ ] Commit.

### Task 4: Os primeiros passos ampliados e o glossário ao passar o mouse

**Files:**
- Modify: `docs/gui-guide.md` (a seção `{#primeiros-passos}`)
- Create: `manual/paginas/glossario.md`
- Modify: `manual/montar.py`, `manual/mkdocs.yml`
- Test: `tests/test_manual.py`

**Interfaces:**
- Produces: `abreviacoes(texto_do_glossario: str) -> str` (as linhas `*[TERMO]: a primeira frase`), gravadas em
  `fonte/includes/abreviacoes.md` e anexadas a toda página pelo `pymdownx.snippets`.

- [ ] Teste `test_o_glossario_vira_as_dicas_do_mouse`: cada termo do glossário vira uma linha `*[...]`, só uma vez,
  com a primeira frase da definição, sem markdown.
- [ ] Rodar e ver falhar.
- [ ] Implementar; escrever o glossário (os termos que o guia usa, cada definição conferida no guia ou no código) e
  ampliar os primeiros passos (passos numerados, o que se vê em cada um, o próximo passo).
- [ ] Rodar os testes, o `scripts/ci.sh manual` e olhar no navegador (claro, escuro e celular).
- [ ] Commit; a v1.4.6 (as novidades, as notas, a versão), o envio e a release.
