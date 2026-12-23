# SH-Analyzer — o plano mestre (05/12/2026)

A varredura completa da v1.1.4 (commit `efe702d`): o código dos três pacotes, o firmware, os testes, a CI, o
empacotamento, a documentação e a interface aberta sem tela. O objetivo é levar o SH-Analyzer a um software de
referência para doutores e pesquisadores de engenharia elétrica, alunos e engenheiros de bancada: correto, rápido,
bonito, moderno e minimalista, com animações discretas, sem gambiarra e **sem gastar dinheiro**.

**A continuação (23/12/2026):** o [plano da v1.5](plan-v1.5.md), com a varredura da v1.4.7, os defeitos achados e as ondas
seguintes. Aqui fica o que ainda espera a placa, a bancada, as normas ou o dono.

Este documento é o **roteiro único** daqui em diante. Os planos antigos (`gui-plan.md`, `gui-melhorias.md`,
`gui-plano-v1.1.md`, `improvement-proposals.md`) viram histórico: o que eles deixaram aberto foi conferido no código e
está no inventário da seção 9, apontando para o item novo.

**Como ler.** A seção 0 resume. A 1 traz os números medidos. A 2 fixa os princípios. A 3 lista os itens por trilha:
cada um tem o porquê, o como, o critério de pronto, o esforço (P, M ou G) e a prioridade (P1 a P3). A 4 põe tudo em
ondas de versões, a 5 fixa as metas, e a 6 lista o que só o dono do projeto decide. A 7 diz o que não fazer, a 8
traz os prompts para implementar cada onda, a 9 é o inventário dos itens herdados e a 10 lista as fontes.

---

## 0. Resumo executivo

**Onde o projeto está.** São ~96 mil linhas de Python (o motor tem 17 mil, o `sh_placa` 9,4 mil e a interface
69,6 mil), 43,7 mil de testes e 10,6 mil de firmware. A suíte tem 3 143 testes, que passam, com 91,4 % de
cobertura. A base é saudável:

- as camadas são cobradas por teste e quase não há código morto nem duplicado;
- o firmware compila sem avisos mesmo com o `-Wconversion`;
- a CI roda igual na máquina e no GitHub;
- já existem o simulador da placa, a tradução e os tokens de tema conferidos por teste.

**Os problemas que mais pesam:**

- a complexidade está concentrada: há 133 funções acima de 10 de complexidade e a `JanelaPrincipal` tem 110
  métodos;
- os tipos só são conferidos em parte (1 675 erros do pyright fora do escopo conferido);
- o **sistema de movimento** foi especificado e nunca implementado: só o toast anima;
- há **textos em português no modo inglês**;
- o cartão de primeiros passos fica **por cima dos dados**;
- a trava de "uma captura por vez" no `ler_adc` (F16) **não existe**;
- o planejamento está espalhado por cinco documentos.

**Os 10 ganhos mais importantes:**

1. **A trava do `ler_adc` (AQ-01):** fecha o único caminho conhecido para dados misturados saírem com "✓".
2. **O sistema de movimento (MOV-01 a MOV-11):** animações discretas que respeitam o "reduzir movimento" e nunca
   tocam nos dados. É o pedido do dono.
3. **A limpeza visual (VIS-01 a VIS-12):**
   - o cartão de primeiros passos fora dos dados;
   - o espectro sem o "tapete";
   - as barras com o que importa à vista;
   - a tela inicial.
4. **A tradução completa (UX-01):** um teste que acusa qualquer texto sem tradução.
5. **A partida mais curta (DES-05):** a janela espera ~2,3 s montando as Figuras e a Aquisição inteiras. Montar
   cada seção só quando for aberta e importar o Matplotlib só na primeira figura.
6. **As catracas de qualidade (QLD-01, QLD-02):** a complexidade e os tipos só podem melhorar, como já acontece com
   o pyright.
7. **A estrutura (EST-01 a EST-04):** dividir a janela, as vistas e o desenho das figuras, e criar um registro único
   dos tipos de vista.
8. **Os benchmarks contínuos (DES-01):** cada número de desempenho deste plano vira um teste com histórico.
9. **A ciência (CIE-01, CIE-02, CIE-12):**
   - os métodos de 9 a 150 kHz das normas;
   - a incerteza (GUM) em cada número;
   - um relatório de validação contra o osciloscópio de referência.
10. **A distribuição sem pagar (DIS-01, QLD-13):** a Microsoft Store ficou gratuita para pessoa física e assina o
    pacote. Os atestados de procedência do GitHub compensam em parte a falta da assinatura paga.

**A ordem proposta (seção 4):**

| Onda | Conteúdo | Versão |
|---|---|---|
| 0 | A fundação: correções, catracas e medidas | v1.1.5 |
| 1 | O movimento e o visual | v1.2.5 |
| 2 | A estrutura | v1.3.5 |
| 3 | O desempenho e a edição dos dados (recortar, exportar filtrado) | v1.4.0 e v1.4.1 |
| 4 | A ciência | v1.4.2 |
| 5 | A plataforma: extensões, console, site e lojas | v1.4.3 em diante |
| 6 | O ADC novo, quando a placa existir | a seguinte |

---

## 1. O diagnóstico em números

Medido em 05/12/2026 num Intel i7-7700HQ (4 núcleos, 8 threads, 15 GB), sem tela (`QT_QPA_PLATFORM=offscreen`). A
configuração e os caches ficaram numa pasta temporária. As ferramentas foram as da CI (`.venv-ci/3.13-qt`) ou o
`uvx`.

### 1.1 Tamanho, testes e cobertura

| Medida | Valor | Como |
|---|---|---|
| Python do motor (`supraharmonicos`) | 17 026 linhas, 44 arquivos | `wc -l` |
| Python do `sh_placa` | 9 429 linhas, 33 arquivos | `wc -l` |
| Python da interface (`sh_analyzer_gui`) | 69 583 linhas, 217 arquivos | `wc -l` |
| Testes | 43 684 linhas; 3 143 passaram, 12 pulados | `scripts/ci.sh cobertura` |
| Tempo da suíte com a cobertura | 6 min 40 s (9 min 29 s com a criação do ambiente) | idem |
| Cobertura | motor 93,7 %, interface 91,0 %, `sh_placa` 90,7 %, os três 91,4 % | idem |
| Menos cobertos | `ler_adc_simulado.py` 27,5 % e `como_python.py` 29,7 % (rodam em subprocesso: a medida não os vê), `escala_da_tela.py` 58,3 %, `dados/relatorio.py` 60,7 %, `app.py` 67,6 % | `coverage report --sort=cover` |
| Firmware | `ler_adc.c` 3 361 linhas e 109 funções num arquivo; `spi_core.asm` 986; `coleta/sonda.sh` 2 495; `coleta/campanha.sh` 1 093; o agente 1 632 | `wc -l` |
| Documentação | 16 221 linhas em 20 `.md`; cinco documentos de planejamento; `gui-progress.md` com 3 987 linhas | `wc -l` |

### 1.2 Qualidade do código

| Medida | Valor | Como |
|---|---|---|
| Funções com complexidade > 10 | **133** | `uvx ruff check scripts --select C901 --statistics` |
| As piores | `_classe_da_tela` 46 (`componentes/terminal.py:77`), `Figura.__post_init__` 35 (`dados/figura.py:356`), `ler_argumentos` 30 (`sh_placa/pedido.py:345`), `compilar` 29 (`dados/expressao.py:65`), `__post_init__` 29 (`dados/anotacoes.py:131`), `reconstruir` 27 (`vista_tempo.py:426`), `plotar_multicanal` 26 (`plotagem.py:118`) | idem |
| Mais de 50 comandos / 12 ramos / 5 argumentos | 103 / 61 / 171 funções | `--select PLR0915,PLR0912,PLR0913` |
| Erros do pyright (modo basic) | motor 162, interface 1 448, `sh_placa` 65 (+3 avisos); a CI só confere o `sh_placa` e os `dados/` (teto 269) | `pyright --pythonpath <venv> scripts/<pacote>` |
| Código morto | 4 achados com ≥ 80 % de confiança, todos assinaturas de sobrescrita do Qt (falsos) | `uvx vulture scripts --min-confidence 80` |
| Duplicação | 3 blocos de ≥ 12 linhas (`vista_espectro`/`vistas_de_mapa`; dois na Manutenção) | `pylint --enable=duplicate-code` |
| Formatação | 468 de 503 arquivos diferem do `ruff format` | `uvx ruff format --check` |
| Erros largos | 27 `except Exception` (2 calam com `pass`/`continue`); 14 `except BaseException`, 13 deles limpam e relançam (o padrão certo); 5 `subprocess.run` sem `check` | `grep`, `ruff --select PLW1510` |
| Firmware com avisos extras | 2 (`-Wcast-qual`) com `-Wall -Wextra -Wpedantic -Wconversion -Wshadow`; 0 com `-fanalyzer` | `gcc -fsyntax-only` |
| Os módulos maiores | `desenho_da_figura.py` 1 913 linhas; `janela.py` 1 814 (110 métodos; eram 1 087 na v0.9); `figuras/area.py` 1 568 (109 métodos); `vista_tempo.py` 1 372 (95); `vista_espectro.py` 1 265 (79); `cabecalho.py` 1 245; `api.py` 1 232 | `wc -l`, `grep -c "def "` |

### 1.3 Desempenho

| Medida | Valor | Como |
|---|---|---|
| Importar o motor (`supraharmonicos.api`) | 0,38 s (o NumPy, 0,22 s) | `python -X importtime` |
| Importar a interface (PySide6, PyQtGraph, módulos) | 1,4 a 1,5 s | script de fotos (seção 1.4) |
| Criar a `JanelaPrincipal` | 0,40 a 0,45 s | idem |
| **Montar as Figuras e a Aquisição** (antes de a janela aparecer, desde 03/12) | **2,26 s** com o cache quente; 4,2 a 6,4 s com o cache frio | idem |
| Onde vão os 2,3 s (cProfile) | Aquisição 1,53 s (a área 1,19 s; Capturar 0,42 s; Manutenção 0,30 s; o formulário 0,25 s); Figuras 1,19 s (o import do `desenho_da_figura`, que puxa o Matplotlib, 0,71 s; a área 0,27 s) | `cProfile` no `montar_antes_de_abrir` |
| Widgets com tudo montado | 4 288 | `findChildren(object)` |
| Abrir o exemplo (a chamada) | 0,09 a 0,11 s | script de fotos |
| Trocar o tema | 0,23 a 0,26 s | idem |
| Índices de qualidade | 19,5 M amostras/s por pedaço a 400 kS/s | `gui-melhorias.md`, 10.4 |
| Instalador do Linux | 384 MB (o `.tar.gz` 154 MB) | `gui-melhorias.md`, seção 7 |

### 1.4 A interface vista (as fotos de 05/12)

Fotografei a janela sem tela, com o exemplo, um traço e o espectro, a 1 280, 1 440 e 1 920 px, nos temas claro e
escuro. O script lança o aplicativo com o tema escuro e em inglês (o idioma do sistema sem tela) e encadeia os passos
com `QTimer.singleShot`. Ele está descrito em QLD-06 e vira a base da regressão visual. O que as fotos mostram:

- **O cartão "Primeiros passos" fica por cima dos dados**, em todas as áreas:
  - a 1 440 px, cobre o espectro acima de 90 kHz, a linha de informação e o painel de medidas;
  - a 1 280 px, cobre também o botão de ajuda do inspetor.
- **Há textos em português no modo inglês:**
  - na árvore do projeto: "Fontes", "Vistas", "Diário de bancada", "1 traço", "corrente", "tensão";
  - no espectro: "Retangular (sem janela)";
  - na barra de status: "2 canais".
- **O espectro FFT do trecho inteiro vira um "tapete":** a envoltória mín/máx de ~1 M bins preenche um bloco
  sólido sob o piso, que domina o gráfico. O rótulo "floor" fica por cima do eixo.
- **A árvore do projeto é estreita demais:**
  - a 1 280 px corta os nomes: "exemp…z.bin", "corre…", "← Ti…";
  - depois da troca de tema, o painel do projeto passou de ~265 para ~195 px a 1 440 px (a conferir: a troca de
    tema não deveria mexer no leiaute).
- **A lista "Vistas (arraste para a página)" das Figuras** é um `QListWidget` sem o estilo da árvore: sem ícone, sem
  espaçamento e sem hover. A metade de cima do painel fica vazia.
- **O painel de baixo vazio** ("Nenhuma medida") ocupa ~190 px da altura.
- **A linha de informação do espectro** quebra em duas e é cortada.
- **O que está bom:**
  - a barra superior: o seletor das áreas, a busca, o chip da placa e os ícones;
  - a Aquisição sem placa, com a navegação lateral limpa e um estado vazio com a ação;
  - o estado vazio das Figuras;
  - a paleta de cores dos dois temas.

### 1.5 Pontos fortes a preservar

- **Camadas sem ciclos**, cobradas por `tests/test_arquitetura.py`; a interface só fala com o motor pela
  `supraharmonicos.api`.
- **Erros e saída disciplinados:** o `ErroSHAN`, o `logging` e nenhum `print` em biblioteca (o ruff T20).
- **Dados grandes nunca materializados à toa:** o `memmap`, as pirâmides e a redução M4 com conferência de pico.
- **O simulador da placa e a CI com paridade local** (`scripts/ci.sh`); a cobertura acima de 90 % nos três pacotes.
- **Os tokens de tema com contraste e daltonismo conferidos** (`tema/tokens.py` e `tests/dados/test_tema.py`); a preferência
  "reduzir movimento" já existe (`tema/aplicar.py:136`).
- **A disciplina de remendos:** `graficos/remendos.py` sai sozinho quando o PyQtGraph corrigir (é o modelo para
  qualquer remendo futuro).
- **O firmware limpo:** só 2 avisos com `-Wconversion`, nenhum com o `-fanalyzer`.
- **A reprodutibilidade:** a proveniência, o pacote reproduzível, o notebook e o `CITATION.cff`.

---

## 2. Os princípios

### 2.1 A definição de pronto (vale para todo item)

1. **Medida antes e depois** quando o item toca o desempenho (o número entra no benchmark, DES-01).
2. **Teste** que falharia sem a mudança; nenhum teste existente afrouxado para passar.
3. **Documentação** atualizada (o guia, a arquitetura, este plano: o item marcado com a data e o commit).
4. **Um commit por passo**, em português, sem rodapé de atribuição; a versão com três números quando houver release.
5. **Nenhuma catraca piora:** complexidade, pyright, cobertura e tempo da suíte.
6. **Sem gambiarra:** a causa resolvida, não o sintoma. Um remendo só entra com a condição de saída escrita (como o
   `remendos.py`).

### 2.2 As regras de design (o minimalismo)

- **Uma ação principal por tela;** o resto aparece quando é pedido (divulgação progressiva).
- **Os dados em primeiro lugar:** nada cobre o gráfico sem o usuário pedir; o "data-ink" alto (grade discreta, sem
  moldura dupla, sem título repetido).
- **A grade de 4/8 px**, uma família sans e uma mono (com o Atkinson como opção de acessibilidade), os números com
  algarismos tabulares.
- **A cor só com significado:** o acento para o foco e a ação, o destaque para os cursores, as cores dos traços na
  ordem fixa.
- **Os estados vazios sempre com a ação que resolve.**

### 2.3 As regras do movimento

- **Nunca animar dados medidos** (curvas, números, leituras) nem o que está sob a mão do usuário (zoom pela roda, pan,
  arrasto de cursor): o cientista precisa de resposta imediata e de valores estáveis.
- **Só o "cromo" anima:** as trocas de página, os painéis, os menus, as seleções, os saltos programados do gráfico e o
  progresso.
- **Durações de 100 a 250 ms,** com OutCubic na entrada e InCubic na saída. A ênfase (um leve OutBack) só em elementos
  pequenos.
- **O "reduzir movimento"** (o do sistema ou o das configurações) troca tudo por mudanças instantâneas. Os testes
  rodam sem animação.
- **Nada que custe quadros:** nenhum `QGraphicsOpacityEffect` nem `QGraphicsDropShadowEffect` sobre widgets com
  filhos que se redesenham. A v1.1.4 trocou o efeito pelo "véu" por esse motivo. O caminho é o instantâneo do widget
  (`grab()`) pintado por cima, a pintura própria ou a opacidade da janela nos popups.
- **O conteúdo novo nunca espera a animação:** a página nova já está viva e clicável; quem some é a imagem da antiga.

### 2.4 As restrições

- **Custo zero:** só ferramentas, bibliotecas, serviços e fontes gratuitos. Quando o gratuito tem condição (a licença
  aprovada pela OSI, a verificação de identidade), o item diz qual.
- **Ciência:** nunca inventar valores de norma (limites, constantes de tempo, faixas). Sem fonte pública conferida, o
  texto diz "conferir na norma". Toda conta nova é validada contra uma referência com a resposta conhecida.
- **Os identificadores continuam em português** (`docs/software-architecture.md`, seção 2).

---

## 3. As trilhas

O formato de cada item: **código — título** · prioridade · esforço · se precisa da placa ou da bancada.

### 3.1 EST — Estrutura e arquitetura

**A estrutura não custa desempenho.** Medido em 09/12/2026 (Python 3.13, i7-7700HQ): uma chamada de função a mais
custa ~31 ns, e um módulo a mais, ~0,12 ms na importação (uma vez, na partida). Os caminhos quentes não têm laço
em Python por amostra nem por coluna de pixel: cada chamada leva um bloco inteiro ao NumPy ou ao Qt. Dividir um
arquivo ou uma função fora desses laços fica abaixo do ruído da medida. As regras:

- Nenhuma divisão entra num laço que roda por amostra, por coluna ou por quadro sem medir antes e depois.
- As importações novas da partida contam no benchmark `importar_interface` (DES-01); um módulo que só uma área usa
  é importado quando ela abre.
- A onda da estrutura só sai com nenhum benchmark pior (o alarme de 15 % da CI).
- Dividir a janela e as áreas é o que permite montar sob demanda (DES-05): a estrutura é um meio de ganhar
  desempenho, não de perder.

**EST-01 — Dividir a `JanelaPrincipal`** · P1 · G
- **Por quê.** `janela.py` tem 1 814 linhas e 110 métodos e cresceu 66 % desde a v0.9. Mistura a paleta, o
  histórico, as disposições, os painéis, o caderno, a ajuda, as novidades, a importação, o lote e o diálogo de erro.
  Cada mudança arrisca o resto.
- **Como.** Um pacote `janela/` com controladores de responsabilidade única:
  - `paleta.py`: `acoes_da_paleta`, `itens_da_paleta` e os `ir_para_*`;
  - `disposicoes.py`: o estado, salvar e restaurar o leiaute, as disposições e o modo foco;
  - `paineis.py`: os docks, os alfinetes, recolher e os trilhos, o inspetor e o painel inferior;
  - `caderno.py`;
  - `ajuda.py`: as novidades, os atalhos, a ajuda e o relatar um problema;
  - `barra_de_status.py`.

  A `JanelaPrincipal` passa a só compor. Os testes não mudam (é refatoração), e o `test_arquitetura.py` ganha a regra
  de que os controladores não se importam em ciclo.
- **Pronto quando.** `janela.py` < 500 linhas; nenhum módulo do pacote > 400; a suíte inteira verde sem tocar nos
  testes.
- **Feito em 09/12/2026** (`df2e741`): `janela.py` de 1 937 para 310 linhas; 109 métodos em 12 mixins de
  `sh_analyzer_gui/partes_da_janela/` (as ações, a paleta, as áreas, o centro, os painéis, as disposições, o caderno, a
  ajuda, os primeiros passos, a barra de status, a versão nova e o projeto; o maior com 249 linhas) e as constantes,
  reexportadas pela janela. Mixins, e não controladores à parte: os testes chamam os métodos na janela (`janela.
  iniciar_tour()`, `janela.restaurar_layout()`...), e não são editados nesta onda. O `test_arquitetura.py` confere que
  uma parte não importa outra nem a janela. Movidos pelo `ast`, sem reescrever nenhum método; a suíte da interface
  inteira verde.

**EST-02 — Dividir as vistas de tempo e de espectro e unificar a hierarquia** · P2 · G
- **Por quê.** `VistaDeTempo` (95 métodos) e `VistaDeEspectro` (79) herdam direto de `QWidget`. As outras dez vistas
  herdam de `VistaLigada` (`vistas_de_mapa.py:72`): são duas hierarquias, e as funções de uma vista chegam às outras
  copiadas (a seção B.6 do plano da v1.1).
- **Como.** Separar em cada uma:
  - a barra;
  - a interação: os cursores, a régua e o teclado;
  - os pedidos à cadeia;
  - o desenho.

  Criar uma `VistaBase` (ou um `Protocol`) com o contrato comum: o tipo, a barra, o estado salvo, as anotações, a
  exportação e a ajuda. As duas grandes e a `VistaLigada` passam a cumpri-lo.
- **Pronto quando.** Nenhum dos dois arquivos > 600 linhas; um teste percorre todos os tipos de vista e confere o
  contrato.
- **Feito em 09/12/2026** (`ccad99c`): `vista_tempo.py` de 1 379 para 210 linhas e `vista_espectro.py` de 1 288
  para 140, os métodos movidos sem reescrever para quatro mixins cada (a barra, a interação, os pedidos à cadeia e
  o desenho, em `partes_do_tempo/` e `partes_do_espectro/`; a maior parte com 507 linhas). A `VistaBase`
  (`areas/analise/vista_base.py`) é o contrato comum, e as duas grandes, a `VistaLigada` e a dos perfis de sonda
  herdam dela; `tests/gui/test_gui_contrato_das_vistas.py` abre uma vista de cada tipo do registro e o confere. As
  anotações nas vistas ligadas ficam para depois: o contrato diz que elas podem não ter.

**EST-03 — O registro único dos tipos de vista** · P2 · M
- **Por quê.** Acrescentar uma vista mexe em vários lugares:
  - `TIPOS_DE_VISTA` em `dados/projeto.py:62`;
  - o dicionário em `areas/analise/area.py:391`;
  - os `if vista.tipo == …` da área;
  - o desenho das figuras;
  - o inspetor;
  - a ajuda.
- **Como.** Um `registro.py` com `TipoDeVista(id, nome, classe, icone, estado_padrao, desenhista_da_figura,
  secao_da_ajuda)`. O projeto, a área, as Figuras e a paleta leem dele. É a base das extensões (EST-07).
- **Pronto quando.** Acrescentar uma vista de teste num arquivo só a faz aparecer no menu, salvar no projeto e
  desenhar na figura (um teste faz isso).
- **Feito em 09/12/2026** (`e6d3fb0`): `sh_analyzer_gui/dados/tipos_de_vista.py` (sem o Qt), um `TipoDeVista` por
  tipo: o nome, o ícone, a seção da ajuda, a classe do widget e a das opções (caminhos importados no uso), a
  descrição do inspetor, a ação do menu (o texto, a dica e o atalho), o grupo do menu e o desenhista da figura. As
  tabelas de antes (`TIPOS_DE_VISTA`, `OPCOES_DO_TIPO`, `SECAO_DO_TIPO`, `ICONE_DO_TIPO_DE_VISTA`,
  `DESCRICOES_DAS_VISTAS`, `TIPOS_GENERICOS`, `TIPOS_COM_FIGURA`, `ANALISES_DO_MENU`) são visões vivas dele, e as
  ações das análises e os nomes das vistas novas saem dele. `tests/gui/test_gui_tipos_de_vista.py` registra um tipo e o
  leva do menu à figura e ao projeto. O nome `registro.py` do plano já era o do log: ficou `tipos_de_vista.py`.

**EST-04 — O desenho das figuras por tipo de painel** · P2 · M
- **Por quê.** `dados/desenho_da_figura.py` tem 1 913 linhas e 77 funções. O `_desenhar_o_generico` tem
  complexidade 25. Ele também importa o Matplotlib no carregamento e custa 0,71 s da partida (seção 1.3).
- **Como.** Um módulo de desenhista por tipo (tempo, espectro, bandas, espectrograma, sonda, etc.), registrado no
  EST-03, e o Matplotlib importado dentro das funções.
- **Pronto quando.** Nenhum desenhista > 400 linhas; a importação de `areas/figuras/area.py` não carrega o
  Matplotlib (um teste com `sys.modules`).
- **Feito em 09/12/2026** (`6a0a827`): `dados/desenho_da_figura.py` de 1 913 para 374 linhas (a página e a redução
  exata: o `m4`, a memória das reduções e o `desenhar`); o resto em `dados/desenho/`, um módulo por parte (os
  desenhistas do tempo, do espectro e o genérico; os planos, os eixos, as legendas, as anotações, o estilo, o que se
  colhe das vistas e a página desenhada), o maior com 260 linhas, movidos sem reescrever. O Matplotlib entra dentro
  das funções que o usam (também no `pgfplots`, no pacote reproduzível e no mapa da página): importar a área das
  Figuras não o carrega (`test_arquitetura.py`, num processo novo). O `m4`, o lote e o LaTeX ficaram na página porque
  os testes os trocam lá.
  **O custo, medido em 10/12/2026:** a partida fica ~0,5 s mais curta, e a primeira figura de cada sessão espera a
  importação, fora da thread da interface (+0,35 s; ~3 s só na primeira vez no computador, quando o Matplotlib lista as
  fontes). Da segunda em diante, o tempo é o de antes (0,49 s). É o que o caso `figura` dos benchmarks acusa.

**EST-05 — O cabeçalho SHAN guiado por tabela** · P2 · M
- **Por quê.** `cabecalho.py` (1 245 linhas) monta à mão os formatos `struct` das versões 2 a 9 (linhas 189 a 200),
  presos a `ADS8688_MAX_CANAIS`. O `imprimir_resumo_cabecalho` tem complexidade 25.
- **Como.** Uma tabela declarativa por versão: o campo, o tipo, a contagem, a versão de entrada e o rótulo. Dela saem
  o formato, a leitura, o resumo e a especificação (DOC-08). Prepara a versão 10 (AQ-03).
- **Pronto quando.** Ler e escrever cada versão dá a mesma coisa que hoje (teste de ida e volta com Hypothesis,
  QLD-04); o resumo sai da tabela.
- **Feito em 09/12/2026** (`1dd3ead`): a tabela em `supraharmonicos/formato_shan.py` (os campos das versões 1 a 8,
  a extensão e a reserva da v9, com o rótulo de cada um); a leitura, a reescrita e o resumo (`RESUMO`, uma função
  por parte) saem dela, e os formatos antigos (`_FORMATO_CABECALHO_Vn`) são derivados. Conferido contra o módulo de
  antes em 20 000 cabeçalhos (válidos, corrompidos e aleatórios) e o resumo em 4 000; três propriedades novas de ida
  e volta. `cabecalho.py` de 1 269 para ~900 linhas; as três funções complexas do arquivo viraram uma.

**EST-06 — A `api` do motor em módulos** · P3 · M
- **Por quê.** `api.py` tem 1 232 linhas: a captura, o espectro, o espectrograma, as bandas, os harmônicos, os
  filtros e os perfis.
- **Como.** Um pacote `supraharmonicos/api/` cujo `__init__` reexporta tudo. A interface continua importando só
  `supraharmonicos.api` (a regra do `test_arquitetura.py`).
- **Pronto quando.** Nenhum módulo da api > 400 linhas; o `__all__` explícito e conferido por teste.
- **Feito em 11/12/2026.** A `api.py` tinha chegado a 2 269 linhas: virou o pacote `supraharmonicos/api/`, com 13 módulos de
  até 368 linhas e sem ciclo entre eles, e a fachada reexporta os 111 nomes públicos. Um teste cobra as 400 linhas, o
  `__all__` completo e que a interface só use o que está nele. Importar o motor leva o mesmo tempo (158 contra 159 ms).

**EST-07 — As extensões de terceiros** · P3 · G · decisão do dono (seção 6)
- **Por quê.** Um pesquisador quer acrescentar a análise dele sem abrir o código do aplicativo.
- **Como.** Sobre o EST-03, duas entradas para registrar análises, importadores, exportadores e tipos de vista:
  - os *entry points* `sh_analyzer.extensoes`, para pacotes instalados;
  - uma pasta de scripts do usuário.

  Uma API mínima: `@analise(nome=…, entradas=…)` devolve vetores ou uma tabela. Fica desligada por padrão, com o
  aviso de que o código roda com as permissões do usuário.
- **Pronto quando.** Uma extensão de exemplo no repositório aparece na interface e no lote; o guia tem a receita.
- **Feito em 11/12/2026** (`27285b7`), desligadas por padrão (D7). `supraharmonicos.api` traz o `@analise` e o
  `carregar_extensoes` (os *entry points* `sh_analyzer.extensoes` e a pasta do usuário); a interface liga as extensões
  nas Preferências, com o aviso, e cada análise vira uma vista; o lote as aceita com `--extensoes`. A extensão de
  exemplo é `examples/extensions/crest_factor.py`, e a receita está no guia do aplicativo.

**EST-08 — O leiaute `src/`** · P3 · M · decisão do dono
- **Por quê.** Os pacotes ficam em `scripts/`, ao lado de scripts soltos. O leiaute `src/` é o padrão e evita
  importar sem querer da pasta de trabalho.
- **Como.**
  - Mover `scripts/{supraharmonicos,sh_placa,sh_analyzer_gui}` para `src/`.
  - Manter os nomes dos pacotes: os notebooks, o pacote reproduzível e os comandos do roteiro continuam iguais.
  - Atualizar o `pyproject.toml` (o `where` e o `pythonpath`), a receita do PyInstaller, o `ci.sh` e a documentação.
  - As entradas finas (`scripts/adc_tool.py` etc.) continuam, com o bloco PEP 723.
- **Pronto quando.** A suíte, os instaladores e o `uv run scripts/adc_tool.py` rodam iguais; um commit só, com
  `git mv` (o histórico segue).
- **Feito em 11/12/2026.** Os três pacotes em `src/`, num commit só; em `scripts/` ficam as entradas (com a `src/` no caminho), os
  benchmarks e os perfis das sondas. Nenhum comando mudou. Um teste confere que nenhum pacote volta para `scripts/`.
  No firmware, três comentários ainda dizem `scripts/`: mudar o texto pediria uma atualização da placa à toa, e fica para a próxima
  mudança dele.

**EST-09 — Os testes por pacote** · P2 · M
- **Por quê.** São ~200 arquivos numa pasta só, com os falsos misturados aos testes: `pru_falsa.py`,
  `ler_adc_falso.py`, `servidor_ssh.py`, `placas_de_teste.py`, `dialogos_falsos.py`, `capturas_sinteticas.py` e
  `mouse_de_verdade.py`.
- **Como.** As pastas `tests/motor/`, `tests/placa/`, `tests/gui/` (com o `conftest.py` do Qt), `tests/e2e/`,
  `tests/firmware/` e `tests/apoio/` (os falsos). A CI parte a suíte por pasta.
- **Pronto quando.** O mesmo número de testes coletados; o job sem o Qt não coleta nada de `tests/gui/`.
- **Feito em 09/12/2026** (`61f8d27`): 201 arquivos com `git mv`, e os mesmos 3 888 testes coletados, conferidos pelo
  nome. Uma pasta a mais que o previsto, `tests/dados/`: 32 arquivos da interface rodam sem o Qt, e em `tests/gui/` o
  job sem ele perderia ~600 testes. Os do repositório inteiro (a arquitetura, as dependências, o empacotamento...)
  ficam na raiz de `tests/`. O que é do Qt saiu do `conftest.py` para `tests/apoio/qt_dos_testes.py`. O job sem o Qt
  não coleta nada de `tests/gui/` (só os 8 de desempenho saíram dele, que ali eram sempre pulados).

### 3.2 QLD — Qualidade, testes, CI e cadeia de suprimentos

**QLD-01 — A catraca de complexidade** · P1 · P
- **Por quê.** Há 133 funções com complexidade > 10 e nenhuma regra impede a 134ª.
- **Como.** `scripts/ci.sh complexidade` conta o C901 (> 10) e falha se o número passar de
  `MAXIMO_DE_COMPLEXAS=133`, que só desce, como o `MAXIMO_DO_PYRIGHT`. Na mesma conta, o máximo absoluto de 30: as
  quatro acima disso (`_classe_da_tela` 46, `Figura.__post_init__` 35, `ler_argumentos` 30 e `compilar` 29 está
  perto) são simplificadas primeiro. Os `__post_init__` de validação viram validadores por campo (uma tabela de
  regras).
- **Pronto quando.** A catraca roda na CI; as quatro piores abaixo de 20; a meta da onda 5 é < 40 funções acima de
  10.
- **Feito em 05/12/2026** (`c2cc571`, `9a680b0`, `9fda84a`): a catraca em 126 (de 133) e o máximo de 30, no `rapido`, no
  `tudo` e no job do pyright; as cinco piores (46, 37, 35, 31, 29) abaixo de 10. Falta a meta da onda 5.
- **A meta da onda 5 feita em 11/12/2026:** 39 funções acima de 10 (eram 88), a pior em 19, e o máximo da catraca caiu
  de 30 para 20. As que saíram da conta foram divididas em passos com nome, sem mudar o que faz: os gráficos do `adc_tool` (11
  casos) e as anotações das figuras (33 casos) saem com os mesmos bytes de antes, e a suíte inteira passa.

**QLD-02 — O pyright em tudo** · P1 (o motor) / P2 (a interface) · M a G
- **Por quê.** A CI confere só o `sh_placa` e os `dados/` (teto de 269). O motor tem 162 erros e a interface 1 448.
- **Como.** Na ordem:
  1. Incluir o motor e zerá-lo: a maioria é o tipo dos vetores do NumPy, resolvido com `npt.NDArray[np.float64]` e
     `np.asarray` nas bordas.
  2. Zerar o `sh_placa` (65).
  3. Entrar com a interface por área, com um teto por pacote.

  O modo "standard" no motor quando ele zerar.
- **Pronto quando.** Motor 0, `sh_placa` 0, interface < 300 na onda 5; um teto por pacote no `ci.sh`.
- **O passo 1 feito em 05/12/2026** (v1.1.5): o motor entrou no `[tool.pyright]` e zerou (de 162). Os
  `Optional` conferidos onde o fluxo já garantia o valor (um `assert` com o motivo), o `cast` nos retornos do
  SciPy, o `Protocol` das curvas do `combinar_em_grade`, a `faixa_total_v(posicao)` do cabeçalho no lugar de
  quatro cópias da mesma conta e a `converter_para_tensao` com os vetores por amostra que ela já recebia. A
  saída e o tempo das contas não mudam (a suíte sem o Qt e os benchmarks). O `ci.sh pyright` falha com
  qualquer erro no motor, fora do teto dos outros (269 → 267). Faltam o modo "standard" no motor e os
  passos 2 e 3.
- **A configuração revista em 10/12/2026** (a pedido do dono): a CI confere o projeto inteiro, com os testes e o
  `report/`, num teto só (2 092 erros; eram 4 362 pelo mesmo metro), e o motor continua em zero. O que mudou:
  - cada método das partes da janela e das duas vistas (EST-01, EST-02) diz de que classe é o `self`
    (`self: JanelaPrincipal`). Sem isso, tudo o que uma parte usava da janela era desconhecido: o pyright não acusava um
    nome errado ali, e o editor achava 6 dos 46 usos do `itens` da vista de tempo. Um teste da arquitetura cobra;
  - os testes com o caminho do `pythonpath` do pytest (os usos do `escrever_bin` passaram de 5 para 252) e sem as
    regras do `None`;
  - o `scipy-stubs` no `dev`: os tipos do SciPy declarados, e não deduzidos;
  - doze regras acima do "basic", as que acham defeito sem alarme falso. Nas primeiras rodadas elas acharam um protótipo
    que importava de uma pasta que o EST-09 mudou e o `loadmat`, que vai mudar de padrão no SciPy 2.1.

  O passo 3 (a interface abaixo de 300) continua na Onda 5.
- **Os passos 2 e 3 feitos em 11/12/2026:** a interface (1 117) e o `sh_placa` (59) em zero, como o motor: o
  `ci.sh pyright` recusa qualquer erro no `src/`, e o teto (1 813 → 652) ficou só para os testes, o relatório e os
  scripts. O que se ganhou:
  - dois defeitos de verdade, que nenhum teste via: o texto livre da figura que não mudava pelo campo da lateral (o
    parâmetro `texto` repetido; saiu na v1.4.3) e o grudar da anotação nos picos do espectro, que falhava na frequência
    linear (a curva é um `TracoLOD`, sem `getData`);
  - os gráficos da interface são um `Grafico` (`graficos/grafico.py`), que declara os métodos que o PyQtGraph empresta da
    caixa ao carregar, e o `utilidades_do_qt.py` junta o que o Qt diz que pode ser `None` e aqui nunca é.

**QLD-03 — A formatação automática** · P3 · M · decisão do dono
- **Por quê.** 468 dos 503 arquivos diferem do `ruff format`. A revisão gasta tempo com estilo.
- **Como.** Aplicar o `ruff format` (linha de 120) num commit só e pôr o hash em `.git-blame-ignore-revs`, que o
  GitHub respeita: o `git blame` não se perde. Depois, conferir na CI.
- **Pronto quando.** `ruff format --check` passa na CI.
- **Feito em 10/12/2026** (`2595623`), com o sim do dono ("apenas se não interferir na performance e melhorar o
  projeto"): 540 arquivos num commit só de formatação, que está em `.git-blame-ignore-revs`. A árvore sintática de cada
  arquivo é a mesma (o programa compilado também, fora os números das linhas), e o código ficou com 13 % mais linhas. O
  `scripts/ci.sh testes` confere, e o `scripts/ci.sh formatar` aplica.

**QLD-04 — Testes baseados em propriedades** · P2 · M
- **Por quê.** Os testes de hoje usam exemplos escolhidos. As contas espectrais e o cabeçalho têm invariantes que
  valem para qualquer entrada.
- **Como.** Hypothesis (MPL-2.0, gratuito, só no `dev`), cobrindo:
  - a ida e volta do cabeçalho em todas as versões;
  - a conversão contagens ↔ volts;
  - o Parseval no FFT e no Welch;
  - a linearidade do espectro;
  - a estabilidade dos filtros projetados;
  - a ida e volta da compactação;
  - o `pedido.ler_argumentos`.
- **Pronto quando.** Pelo menos 10 propriedades na suíte, com `derandomize` na CI (reprodutível) e a busca longa no
  job noturno.
- **Feito em 09/12/2026** (`76561b8`): 13 propriedades em `tests/motor/test_propriedades.py` (o cabeçalho de todas as
  versões e o CRC, as duas conversões, o Parseval na FFT e no Welch, a linearidade e o nível constante, os filtros, a
  compactação e o pedido); os perfis no `conftest.py` e o job noturno `propriedades` (5 000 exemplos). A busca longa
  não achou defeito no código: as três falhas dela eram do próprio teste (um arquivo vazio que a compactação nunca
  desentrelaça, o bloco arredondado aos canais, uma faixa de corte vazia).

**QLD-05 — Testes de mutação no motor** · P3 · M
- **Por quê.** A cobertura de 93,7 % diz que o código roda, não que os testes pegam um erro.
- **Como.** O `mutmut` (gratuito) no job noturno, sobre `espectro.py`, `harmonicos.py`, `bandas_iec.py`,
  `conversao.py`, `cabecalho.py` e `fundamental.py`, com o relatório dos mutantes sobreviventes como artefato.
- **Pronto quando.** A taxa de mutantes mortos medida e registrada; os sobreviventes das contas principais
  investigados.
- **Feito em 16/12/2026.** O `mutmut` 3.10.0 no job noturno `mutacao` (`scripts/ci.sh mutacao`; o `[tool.mutmut]` do
  `pyproject.toml`), com a tabela no resumo do job, os sobreviventes no artefato e a catraca `MINIMO_DE_MORTOS` (85 %)
  no `ci.sh`. São 4 098 mutantes, sem as trocas de texto (as palavras das mensagens), e a rodada leva cerca de 30 min
  em 8 núcleos (o job tem 2 h em 4). A taxa dos mortos, antes e depois dos testes que os sobreviventes pediram:

  | Módulo | Antes | Depois |
  |---|---:|---:|
  | `espectro.py` | 84,6 % | 93,1 % |
  | `harmonicos.py` | 73,7 % | 92,3 % |
  | `bandas_iec.py` | 77,7 % | 88,8 % |
  | `conversao.py` | 73,1 % | 91,1 % |
  | `cabecalho.py` | 77,4 % | 83,6 % |
  | `fundamental.py` | 77,1 % | 93,1 % |
  | **o conjunto** | 78,9 % | 89,5 % |

  O que os sobreviventes mostraram:
  - um defeito: na conversão do `.csv` para o `.bin`, uma linha em branco no meio do trecho entrava na conta do
    `--inicio` e do `--fim`, tirava uma amostra do trecho e fazia o aviso dizer que o arquivo acabava antes (sai na
    v1.4.4);
  - contas sem nenhum teste que as conferisse: o THDG (o THD dos grupos), as bordas dos grupos da IEC 61000-4-7 com os
    bins pela metade, a fase de um harmônico par, o bin de Nyquist nos harmônicos e nas bandas, os graus de liberdade
    do Welch (o teste deles estava só em `tests/dados/`), o número de janelas do multitaper, o tempo das colunas do
    espectrograma e das janelas sincronizadas, o vértice do pico refinado, os -1 dos atributos da v9 no HDF5;
  - os testes novos ficam nos arquivos das contas: `test_fundamental.py`, `test_espectro.py`, `test_harmonicos.py`,
    `test_bandas_iec.py`, e o fim do `test_conversao.py` e do `test_cabecalho.py`.

  Os que sobram são, quase todos, os textos do resumo do cabeçalho (`descrever_*`, `_resumo_*`) e trocas sem efeito
  (o `dtype` de um vetor que já é `float64`, os núcleos do FFT, o tamanho do bloco de leitura, o peso adaptativo do
  multitaper que converge para o mesmo valor). Na primeira rodada, a seleção dos testes deixava de fora o
  `test_analise_pesquisa.py`, onde estão os testes dos harmônicos e das bandas, e a taxa saiu 76,3 %; a coluna "antes"
  já é a da seleção certa.

**QLD-06 — A regressão visual e as fotos automáticas** · P2 · M
- **Por quê.** As fotos da seção 1.4 acharam seis problemas que nenhum teste viu. O README ainda mostra a v1.0.0.
- **Como.** Um `scripts/fotografar.py`, que nasce do script desta varredura:
  - lança o aplicativo sem tela, com a configuração temporária e o exemplo;
  - fotografa cada área e cada tipo de vista, nos temas claro, escuro e alto contraste, a 1 280 e a 1 920 px, em
    português e em inglês;
  - compara com as referências, com tolerância perceptiva (diferença por bloco em NumPy, sem dependência nova);
  - guarda as diferenças como artefato da CI.

  A cada release, ele gera as fotos do README (DOC-05).
- **Pronto quando.** O job "fotos" na CI noturna; o README com as fotos da versão atual.
- **Feito em 10/12/2026** (`f8b0792`); as fotos do README, em 17/12/2026 (DOC-05). O
  `scripts/fotografar.py tirar` faz 252 fotos em 1min40 (13 tipos de vista, as Figuras e as 7 seções da Aquisição, nos 3
  temas, 2 larguras e 2 idiomas), e duas rodadas do mesmo código dão as mesmas fotos, byte a byte. Não há referência
  guardada no repositório: as letras mudam de um sistema para outro, e 252 imagens pesam 39 MB. O job noturno `fotos`
  fotografa o commit de hoje e o de 24 h atrás na mesma máquina, põe a tabela no resumo e as diferenças, lado a lado, no
  artefato. Uma diferença não derruba o job: mudar a tela costuma ser de propósito. **A primeira conferência foi desta
  onda:** as 252 fotos da v1.2.0 e as da v1.3.5 são iguais, fora o espaço livre do
  disco em 6 delas (as fotos agora usam um valor fixo).

**QLD-07 — A interface nos três sistemas** · P2 · M
- **Por quê.** Os testes da interface rodam só no Ubuntu. O Windows e o macOS só constroem o instalador.
- **Como.** Uma matriz `windows-latest` e `macos-latest` (gratuita em repositório público) com a jornada curta:
  abrir o exemplo, o espectro, exportar a figura, salvar e reabrir o projeto.
- **Pronto quando.** A jornada verde nos três sistemas a cada push na `main`.
- **Feito em 10/12/2026** (`f8b0792`): `tests/gui/test_gui_jornada_curta.py`, numa pasta com espaço e acento no nome, e o
  job `jornada` da CI no `windows-2022` e no `macos-15` (versões fixas, as dos instaladores) com o `scripts/ci.sh
  jornada`. No Linux, ela roda com o resto da interface. Verde nos três sistemas no primeiro envio (`82bac74`: 12 s no
  Windows, 22 s no macOS).

**QLD-08 — Os testes instáveis** · P1 · P
- **Por quê.** O `test_o_pacote_reproduzivel_pela_janela` (`gui-melhorias.md`, seção 8) e os dois corrigidos em
  `efe702d` mostram que a instabilidade volta.
- **Como.**
  - Um marcador `instavel(motivo, desde)` que só roda no job noturno.
  - O job noturno roda a interface 5 vezes e registra a taxa de falha por teste.
  - Todo teste instável tem a causa achada ou fica marcado com prazo.
- **Pronto quando.** Zero testes instáveis conhecidos fora da quarentena; a taxa publicada no resumo do job.
- **Feito em 05/12/2026**: o `@pytest.mark.instavel(motivo=..., desde=...)` com 30 dias de prazo (`tests/conftest.py`),
  o `scripts/ci.sh instaveis [N]` e o job noturno `instaveis` com a tabela do `scripts/taxa_de_falhas.py` no resumo.
  Os instáveis conhecidos (os de 03 e 04/12) tiveram a causa achada em `34f978d`, `efe702d` e `22e1ff0`: a quarentena
  começa vazia.

**QLD-09 — Os erros largos e os processos** · P3 · P
- **Como.**
  - Os 2 `except Exception` que calam (`pass`/`continue`) passam a registrar no log.
  - Os 21 da interface são revistos: cada um diz por que é largo.
  - Os 5 `subprocess.run` sem `check` ficam explícitos (`check=False` com o comentário do porquê, ou
    `check=True`).
  - Os 13 `except BaseException` que limpam e relançam ficam como estão.
- **Pronto quando.** `ruff --select PLW1510` limpo; nenhum `except` que cala sem log.
- **Feito em 17/12/2026.** O ruff cobra o PLW1510, o S110 e o S112 em todo o repositório. Os 94 `subprocess.run`
  sem `check` ficaram com `check=False`; os 10 fora dos testes dizem por quê (todos olham a saída ou o código de
  saída de propósito). Os 3 `except` que calavam registram no log, e os largos da interface que não diziam por que
  são largos ganharam o comentário. Os `except BaseException` que limpam e relançam ficaram como estão.

**QLD-10 — A segurança gratuita** · P1 · P
- **Como.**
  - O **CodeQL** (Python e C; gratuito em repositório público).
  - O **pip-audit** sobre o `uv export` a cada push.
  - O **Dependabot só para as GitHub Actions e os alertas de segurança.** As atualizações de versão do Dependabot
    no ecossistema do uv reescrevem o limite inferior no `pyproject.toml` e quebrariam a igualdade com os blocos
    PEP 723 que o `test_dependencias.py` cobra.
  - Para as versões, um workflow mensal roda `uv lock --upgrade`, a CI inteira, e abre um PR.
  - As **actions fixadas por SHA.**
- **Pronto quando.** Os três workflows ativos e o primeiro PR mensal aberto.
- **Feito em 05/12/2026** (falta o dono ligar duas opções): o `codeql.yml` (Python e o C do `ler_adc.c`), o job
  `auditoria` da CI (`scripts/ci.sh auditoria`: o `pip-audit 2.10.1` sobre o `uv export` com os hashes), o
  `dependabot.yml` só para as actions e o `dependencias.yml` mensal. Todas as actions fixadas por SHA (32 usos).
  Faltam, em Settings: os alertas do Dependabot e "Allow GitHub Actions to create and approve pull requests"
  (sem ela, o workflow mensal sobe o branch e a CI e deixa o link do PR no resumo). O `uv.lock`, ignorado desde
  outubro, passou a ser versionado: sem ele, a auditoria, o SBOM e o PR mensal não tinham as versões travadas.

**QLD-11 — A procedência dos instaladores** · P1 · P
- **Por quê.** Sem a assinatura paga, o usuário não tem como conferir que o instalador veio do repositório.
- **Como.** Em cada release, o workflow dos instaladores gera:
  - o `SHA256SUMS`;
  - o **SBOM** (CycloneDX, com o `cyclonedx-py`, gratuito);
  - o **atestado de procedência** (`actions/attest-build-provenance`, gratuito, conferível com
    `gh attestation verify`).

  O guia ensina a conferir.
- **Pronto quando.** A release seguinte sai com os três; o `empacotamento/LANCAR.md` atualizado.
- **Feito em 05/12/2026** (a conferir na release v1.1.5): o job da release gera o SBOM
  (`empacotamento/sbom.sh`: CycloneDX 1.6 das versões do `uv.lock` com os extras do pacote e o PyInstaller), o
  `SHA256SUMS` com ele, e o atestado de cada arquivo (`actions/attest-build-provenance`). O `LANCAR.md` confere
  os dois antes de publicar, e o guia ("Conferir um instalador baixado") ensina o `sha256sum -c`, o
  `Get-FileHash` e o `gh attestation verify`.

### 3.3 DES — Desempenho

**DES-01 — Os benchmarks contínuos** · P1 · M
- **Por quê.** Os números de desempenho vivem em documentos e são medidos à mão. Uma regressão só aparece quando
  alguém repara.
- **Como.**
  - Um `scripts/benchmarks/` com casos pequenos e determinísticos:
    - a partida até a janela pronta e a importação do motor;
    - abrir uma captura sintética de 1 h a 400 kS/s;
    - o Welch e o espectrograma de 60 M amostras e as bandas IEC de 1 h;
    - os índices de qualidade e a pirâmide;
    - a troca de tema, o desenho e a exportação de uma figura;
    - a exportação em HDF5;
    - a memória de pico de cada um.
  - O `ci.sh benchmarks` grava um JSON.
  - O job noturno compara **o commit de hoje com o de ontem na mesma máquina** (os runners do GitHub variam de 10 a
    20 %; só a comparação no mesmo job é justa), guarda o histórico num branch `benchmarks` e alerta acima de 15 %.
- **Pronto quando.** O histórico com pelo menos os números da seção 1.3; o alerta testado com uma lentidão
  proposital.
- **Feito em 05/12/2026**: os 15 casos de `scripts/benchmarks/casos.py` (os da seção 1.3 e os da lista acima,
  com 1 min de captura no lugar de 1 h: a vazão leva à escala de verdade), cada um num processo novo, com a
  memória de pico pelo `os.wait4`; o `ci.sh benchmarks`; o job noturno `benchmarks` (hoje contra 24 h atrás,
  alternados na mesma máquina, o histórico no branch `benchmarks`); o `tests/test_benchmarks.py` com a lentidão
  proposital (`SH_BENCHMARK_LENTIDAO`). O histórico começa na primeira noite depois do push.

**DES-02 — O motor por blocos** · P1 · G
- **Por quê.** A `api` converte o trecho inteiro para float64 (`api._sinal_float`, `api.py:782`). Uma hora a
  400 kS/s são 1,44 G amostras, ~11,5 GB por cópia. A proposta P1 de `improvement-proposals.md` continua aberta.
- **Como.**
  - Levar a conversão para volts, o filtro (`sosfilt` com o estado `zi` entre blocos) e a correção de sonda para
    dentro dos laços do Welch, do espectrograma e das bandas, lendo do `memmap`.
  - A FFT única de um trecho longo pede um limite (N ciclos) e avisa.
- **Pronto quando.** Um teste de memória: as bandas e o Welch de 1 h sintética com menos de 1 GB de pico (o
  `tracemalloc` e o RSS), e o resultado igual ao de antes nos trechos que cabiam.
- **Feito em 10/12/2026** (`8782a4a`): o `sinal_em_blocos.py` faz as vezes da matriz e lê cada pedaço do arquivo já em
  volts, com a sonda e os filtros aplicados com a margem de cada um. O Welch, o espectrograma, as bandas (as de 200 ms e
  as de 10/12 ciclos), os cruzamentos da fundamental e o gráfico da linha de comando o percorrem. Até 16 M amostras, o
  trecho continua na memória.
  - **Medido** (a mediana de 3 rodadas, antes e depois na mesma máquina): o Welch de 60 M amostras, 3,52 s e 2,77 s; o
    espectrograma, 6,20 s e 4,49 s; as bandas de 1 min, 0,70 s e 0,69 s. A memória anônima de pico de 1 h a 400 kS/s
    (1,44 G amostras): 163 MB no Welch (32 s), 444 MB nas bandas (21 s) e 293 MB nas sincronizadas (68 s). Antes, 11,5 GB
    só para a conversão.
  - **A diferença** para a conta sobre o sinal inteiro: até 1e-8 da amplitude no filtro e 1e-6 na correção de sonda. A
    borda de uma janela sincronizada pode cair na amostra vizinha.
  - No filtro, o plano dizia o `sosfilt` com o estado entre os blocos. Ficou a margem, porque o filtro do programa é o de
    fase zero (`sosfiltfilt`), que anda para os dois lados e não tem um estado que passe de um bloco ao outro.
  - A FFT única tem o limite de 32 M amostras: a sincronizada usa os primeiros ciclos que cabem, com um aviso, e a sem
    sincronismo é recusada com o que fazer (o Welch, ou um trecho menor).

**DES-03 — A precisão primeiro: float64 em tudo** · P1 · M
- **Feito em 10/12/2026** (`bcd43df`). As materializações (`.f64`), o `/tensao_v` e o WAV saem como a conta os deixa; os
  `.f32` das versões antigas são apagados na primeira materialização nova; `test_arquitetura.py` recusa contas em float32.
  Medido (`materializacao`, um canal de 30 M amostras com um passa-altas, e `exportar_hdf5`): 2 184 → 2 206 ms (+1 %) e
  364 → 415 MB de pico; a exportação, igual. O cache de um traço transformado passa de 4 para 8 bytes por amostra.
- **Por quê.** O software é científico: nenhuma economia de memória ou de disco vale um número menos preciso.
  Medido em 09/12/2026 (FFT de 65 536 pontos de um sinal de 16 bits com a rede forte e um tom fraco):
  - **calcular em float32:** o pior bin chega a −148 dB do pico, só 4 dB abaixo do piso de quantização do próprio
    ADC por bin (−144 dB). Perto do piso, onde mora um supraharmônico fraco, o float32 contamina a medida;
  - **acumular em float32:** o RMS de 20 M amostras somado em float32 erra 2 %;
  - **guardar em float32 e calcular em float64:** −202 dB, 58 dB abaixo do piso do ADC. Pequeno, mas é perda sem
    necessidade, e uma matriz em float32 pode um dia alimentar uma conta sem que ninguém perceba.
- **A regra.** float64 em tudo que sai de uma conta: as contas, os resultados, os caches, as exportações e a tela
  (o espectrograma também, que os pesquisadores leem para identificar fenômenos). As amostras do ADC ficam em
  `int16`, exatas. A memória das contas longas se resolve com blocos (DES-02), e o disco dos caches com o teto
  (DES-04), nunca com menos precisão.
- **O que muda** (o float32 de hoje):
  - as materializações dos traços transformados (`dados/materializacao.py`, os `.f32`), de onde os espectros de
    trechos longos são calculados (`dados/espectros.py`): passam a float64 (o cache em disco dobra);
  - o `/tensao_v` da exportação HDF5 (`supraharmonicos/hdf5.py`): passa a float64, igual ao que o aplicativo
    calcula (o `/amostras` em `int16` continua);
  - as pirâmides dos traços transformados (`vista_tempo.py`): float64;
  - os caches antigos em `.f32` são descartados e refeitos sozinhos (a chave do cache muda).
- **Pronto quando.** Um teste confere que nenhum módulo do motor e da interface cria arrays em float32 (fora da
  leitura de arquivos alheios, como o `.dat` float32 da importação, convertido na entrada); o HDF5 novo lido de
  volta bate bit a bit com a conta do aplicativo; o espaço dos caches medido antes e depois (DES-01).

**DES-04 — O teto de memória dos caches** · P2 · M
- **Feito em 10/12/2026.** Com quatro capturas de 10 min abertas (1,8 GB), 8 traços e o espectro, o aplicativo caiu de
  **2 212 para 395 MB** de memória residente.
  - **Quem pesava não era o que o item dizia.** As pirâmides e as materializações ficam em arquivos mapeados: 1,9 GB dos
    2,2 eram páginas das capturas, lidas uma vez e deixadas na conta do processo. `dados/mapeados.py` as devolve ao sistema
    depois do CRC, de uma materialização e de uma análise da captura inteira.
  - **Os resultados das vistas** (os espectros, os mapas, as bandas, os índices) foram para um LRU por bytes só
    (`servicos/memoria.py`), com o orçamento `min(25 % da RAM, 4 GB)`, em GiB inteiros e no mínimo 1. Antes cada vista
    guardava só o último. O que está à vista nunca sai.
  - **O ganho que se sente:** as chaves são do conteúdo, e voltar a um trecho, a um método ou a uma aba já calculada é
    imediato, até depois de fechar e reabrir a captura.
  - O uso aparece embaixo da lista de tarefas, e o teto, em Configurações > Cache.
- **Por quê.** As pirâmides, as materializações e os espectros não têm teto (`gui-melhorias.md`, 10.2).
- **Como.** Um LRU por bytes compartilhado, com o orçamento padrão `min(25 % da RAM, 4 GB)` e ajustável nas
  configurações. O ocupado aparece no painel de tarefas.
- **Pronto quando.** Abrir quatro capturas longas não passa do orçamento (teste); o painel mostra o uso.

**DES-05 — A janela pronta mais cedo** · P1 · M
- **Feito em 10/12/2026.** Medido com `montar_areas` (5 rodadas, máquina livre): **1 560 → 214 ms**, 4 297 → 2 384
  widgets, pico de 210 → 185 MB.
  - **A Aquisição** abre com a visão geral; as outras seis seções são montadas ao serem abertas, com o esqueleto
    (`SecaoPorMontar`) no lugar. A mais pesada, a Capturar, leva ~0,5 s na primeira visita. Uma captura do cartão que
    volta a ser acompanhada monta a Capturar sozinha.
  - **As Configurações** montam cada página ao mostrar: abrir a tela caiu de 518 para 78 ms.
  - **Cada área nasce com o pai dela.** O Qt refaz o estilo de tudo o que está dentro quando um painel pronto muda de pai;
    criar no lugar tirou ~0,3 s das Figuras. Enquanto as áreas se montam, o filtro dos nomes acessíveis fica em pausa, e o
    que abre arquivos pelo sistema só existe no macOS.
  - **A importação** já estava na meta: 0,62 s. O benchmark media 1,3 s porque jogava fora o bytecode; agora ele o guarda,
    como no aplicativo instalado.
  - **O que não foi feito:** montar a janela sem o QSS e aplicá-lo no fim tirava mais 0,4 s, mas os botões saíam com outra
    altura. O resto no tempo ocioso ficou de fora: não sobrou nada pesado para adiar.
- **Por quê.** Desde 03/12 a janela só aparece com as Figuras e a Aquisição montadas: são 2,26 s quentes e até
  6,4 s com o cache frio, somados aos 1,4 s de importação e aos 0,4 s de criar a janela. O cProfile mostra dois
  culpados:
  - a Aquisição monta as sete seções na hora (1,53 s);
  - as Figuras importam o Matplotlib no carregamento (0,71 s).
- **Como.**
  - Manter a decisão de 03/12 (a janela só aparece pronta), mas tornar o "pronto" barato.
  - Cada seção da Aquisição e das Configurações é montada na primeira vez que é aberta, com o esqueleto do MOV-07
    enquanto monta.
  - O Matplotlib é importado na primeira figura (EST-04).
  - O resto vai para o tempo ocioso depois do primeiro quadro (`QTimer` em pedaços de < 16 ms).
- **Pronto quando.** Medido pelo DES-01: montar antes de abrir < 0,5 s quente; widgets na partida < 2 500 (hoje
  4 288); nenhuma área perde função (a suíte).

**DES-06 — Os quadros na interação** · P2 · M
- **Feito em 10/12/2026**, menos a medida do OpenGL numa tela de verdade, que é do dono (Ctrl+Alt+Shift+Q mostra os
  números). O p95 de um passo, com o exemplo, a 1 920 px e sem tela: **de 2,7 ms (métricas) a 12,7 ms (transferência)**
  nas 11 vistas; antes, a transferência dava 33,5 ms no arrasto e 23,8 ms no zoom.
  - **A descoberta:** cada passo pintava cada gráfico **duas vezes**. O PyQtGraph só aplica a escala nova dentro da
    pintura, o que muda a cena e pede outra, e a primeira saía com a consulta da janela de antes.
    `graficos/antes_da_pintura.py` aplica a escala e refaz as consultas num evento que chega antes da pintura: uma só,
    já certa. Ganho de 30 a 45 % em todas as vistas, e o teste das 8 faixas durante as transformações, que falhava nesta
    máquina, passou.
  - **Uma tira estreita** (a mira, um cursor, a borda da seleção do "Editar os dados") redesenha só as colunas dela:
    arrastar uma borda sobre 8 traços sobrepostos caiu de 9,0/11,8 para 4,8/6,4 ms.
  - Fica acima da meta, fora do exemplo: arrastar 8 traços **sobrepostos** na mesma faixa a 1 900 px (~26 ms). Cada traço
    pinta ~1 700 colunas da altura da faixa. O caminho é o OpenGL, ou o contorno como um polígono só (medido: 3,2
    contra 5,4 ms por traço, com os mesmos pixels).
- **Por quê.** O espectro já tem o teste "arrasta a 60 quadros"; as outras vistas, não. O OpenGL nunca foi medido
  numa placa de vídeo de verdade.
- **Como.**
  - Uma sobreposição de depuração com o tempo de cada quadro (por um atalho só no modo de diagnóstico).
  - Um teste que repete o arrasto e o zoom em cada tipo de vista e mede o percentil 95 do quadro.
  - A medida do OpenGL numa máquina com placa de vídeo fica para o dono (a tela de verdade).
- **Pronto quando.** O p95 < 16 ms em todas as vistas, sem tela, com o exemplo; a medida com OpenGL registrada.

**DES-07 — O instalador menor** · P3 · M
- **Feito em 10/12/2026.** Instalado no Linux: **396 → 276 MB**; o `.deb`, de 114 para **86 MB**. O `conferir_pacote.py`
  passa inteiro, também com as bibliotecas enxugadas pelo `strip` do Ubuntu 22.04 (o da CI), e o `.deb` instala, abre e
  sai sem sobras no Ubuntu 24.04. A construção falha se o pacote passar de 290 MB.
  - **O que saiu** (`empacotamento/enxugar.py`, `receita.py` e `scipy_menor.py`): os símbolos de depuração e as
    relocações do `libpython`; as línguas do ICU que não são o português e o inglês (32 → 3 MB); a rede do Qt, com o
    OpenSSL e o Kerberos que vinham junto; o HiGHS e o `scipy.stats`; o WebP e as cores ICC do Pillow; as cópias
    repetidas da `libgfortran`, da `libzstd` e de outras três; os dados de exemplo do Matplotlib; o pygments e o
    setuptools.
  - **As guardas:** cada biblioteca enxugada é conferida e, se não passar, fica como veio (a OpenBLAS nem entra); a
    construção para se algo que ficou precisar de algo que saiu.
  - **O que ficou de propósito:** o GTK e o que ele puxa (~22 MB), dos diálogos de arquivo do sistema: usar o de cada
    máquina misturaria versões da GLib. As duas OpenBLAS (49 MB) são a do NumPy e a do SciPy, de interfaces diferentes.
  - **De quebra:** sem o `scipy.stats`, o aquecimento da primeira conta caiu de **2,1 para 1,3 s** (o χ² e o F dos
    intervalos de confiança vêm do `scipy.special`, com os mesmos números).
- **Por quê.** São 384 MB no Linux.
- **Como.** Listar o maior conteúdo da pasta do PyInstaller (`du`). Candidatos:
  - as pastas `tests/` do NumPy e do SciPy;
  - os backends do Matplotlib que não são usados (fica o Agg, o PDF, o SVG, o PGF e o QtAgg);
  - os módulos do Qt sem uso;
  - as cinco famílias de fonte (VIS-08).

  Sem UPX: ele dispara antivírus.
- **Pronto quando.** < 300 MB, com o `conferir_pacote.py` verde e a jornada do instalador rodando.

**DES-08 — Os índices de qualidade em paralelo** · P3 · M
- **Feito em 10/12/2026.** Em regime (96 M amostras, um canal de tensão): **16,4 → 40 M amostras/s** (2,4×); 1 h a
  400 kS/s com 2 canais cai de ~44 para ~18 s. No benchmark `qualidade` (60 s de captura, com o SciPy sendo carregado),
  1 516 → 844 ms.
  - Os pedaços ficam numa grade fixa, com uma sobreposição, e os cruzamentos da fundamental (70 % do tempo) saem em até
    4 threads; as janelas, que seguem umas às outras, continuam na ordem. A FFT vai em lotes de 16 janelas. Os pedaços
    caíram de 2 M para 1 M amostras. O pico vai de 244 para 362 MB, e não cresce com a captura.
  - **A armadilha:** um `np.dot` de 40 mil amostras acorda as 8 threads da OpenBLAS, que giram à espera e tomam os
    núcleos das outras: com ele, o ganho era de 1,1×.
  - As janelas e os índices são os mesmos; o começo de uma janela na emenda de dois pedaços muda até ~3 µs.
- **Por quê.** 19,5 M amostras/s por pedaço; a captura de 1 h leva minutos.
- **Como.** Os pedaços em várias threads: o NumPy solta o GIL. Antes, medir o ganho (DES-01). Se for < 2×, não
  vale a complexidade.
- **Pronto quando.** O ganho medido e decidido.

**DES-10 — A pirâmide em várias threads** · P2 · P
- **Feito em 10/12/2026.** O caso `piramide` (7 rodadas): **79 → 34 ms** (2,3×), pico de 135 → 90 MB. Em 400 M amostras
  na memória: 1 280 → 504 ms com 2 canais e 1 370 → 441 ms com 1.
  - As threads sozinhas davam 2,0×: cada uma lia o sinal da memória duas vezes (o mínimo e o máximo). Reduzir de
    128 K em 128 K amostras, que cabem no cache do processador, deu o resto, e baixou o pico.
  - Com uma conta pesada rodando ou uma captura chegando da placa, uma thread só, conferido a cada leitura.
  - A saída contínua a 400 kS/s com uma pirâmide sendo construída usa uma thread, como antes; não foi medida de novo
    na placa.
- **Por quê.** A pirâmide é construída na primeira vez que uma captura abre, a ~280 M amostras/s: ~5 s para 1 h
  a 400 kS/s com 2 canais. O gargalo é a redução do NumPy em blocos curtos, não a memória (que copia a 3,6 G/s).
  Medido em 09/12/2026: a mesma redução em 4 threads faz 1,3 G amostras/s (3×), com o resultado idêntico (o NumPy
  solta o GIL e cada thread escreve na sua fatia).
- **Como.**
  - A leitura em pedaços continua; cada pedaço é dividido entre as threads de um pool próprio da construção.
  - Threads: `max(1, min(4, núcleos − 2))`, deixando um núcleo para a interface e um para a outra tarefa do pool
    comum. Com uma tarefa pesada rodando (as FFTs usam todos os núcleos) ou com a saída contínua ligada, uma thread
    só.
  - O cancelamento e o progresso continuam por pedaço.
- **Pronto quando.** O caso `piramide` do DES-01 ≥ 2× mais rápido; o p95 do quadro durante a construção igual ao de
  antes (DES-06); a saída contínua a 400 kS/s sem perder amostra com uma pirâmide sendo construída; a pirâmide
  idêntica à de uma thread (teste).
- **Depois.** Um núcleo compilado (Rust com PyO3, opcional, com o NumPy de reserva) mediu 3,4 G amostras/s numa
  thread. Só entra se, com as threads, a primeira abertura ainda passar da meta: com o disco frio, quem limita é o
  disco.

**DES-09 — O lado da placa** · P2 · P · placa
- **Por quê.** O custo do `ler_adc resumo` e do agente no Cortex-A8 nunca foi medido (`gui-progress.md`).
- **Como.** Medir a CPU e a memória do agente e do `ler_adc` durante a saída contínua, com o `pidstat` da placa, e
  registrar em `docs/bench-results.md`.
- **Pronto quando.** Os números na tabela e a folga da PRU para a DDR registrada.

### 3.4 MOV — O movimento

**MOV-01 — O módulo de movimento** · P1 · M
- **Por quê.** A seção 12.7 do `gui-plan.md` especificou as durações, as curvas e o "reduzir movimento", mas só o
  `componentes/toast.py` anima. Sem um módulo, cada animação nova reinventaria as regras.
- **Como.** Um `tema/movimento.py` com:
  - os tokens `DURACOES = {"micro": 100, "curto": 150, "medio": 200, "longo": 250}` (ms) e as curvas de entrada,
    saída e ênfase;
  - `animar(obj, propriedade, de, para, duracao, curva, ao_terminar)`, que aplica na hora quando
    `aparencia().movimento_reduzido()` é verdadeiro;
  - uma animação por (objeto, propriedade): a nova cancela a anterior, sem acumular;
  - `Instantaneo`: o `grab()` de um widget pintado por cima e esmaecido com `QVariantAnimation` e `QPainter`, sem
    `QGraphicsEffect`;
  - a chave global dos testes (sem animação).

  O toast passa a usar o módulo.
- **Pronto quando.** O toast migrado; o MOV-11 verde.
- **Feito em 09/12/2026**: o `tema/movimento.py` tem os tokens, as curvas (a ênfase é um OutBack de 0,8), o
  `animar` (uma propriedade Qt) e o `variar` (o que não é propriedade, a cada quadro), e o `SH_ANALYZER_SEM_MOVIMENTO`
  que o `tests/conftest.py` liga. O `Instantaneo` mudou do plano numa coisa, pelas medidas: a imagem translúcida por
  cima obrigava a página de baixo a se repintar a cada quadro (27 ms a 1 920 px com o exemplo plotado). Agora ele é
  opaco: pinta a imagem da página nova (um `grab()`) e, por cima, a da antiga esmaecendo; a página de baixo não se
  repinta, e o quadro cai para ~2 ms. A imagem da antiga vem do backing store da janela (1,1 ms, contra 31 ms do
  `grab()`; o `grab()` fica para o macOS e para o OpenGL nos gráficos). O primeiro clique, tecla ou giro da roda
  apaga a imagem na hora.

**MOV-02 — A troca de área e de aba** · P1 · P
- **Como.** Esmaecer e deslocar 8 px em 180 ms. A pilha troca na hora (a página nova está viva) e o instantâneo da
  antiga some por cima. Vale para as áreas, as abas das vistas e as seções da Aquisição e das Configurações.
- **Pronto quando.** Com o "reduzir movimento", troca instantânea; a página nova recebe clique no primeiro quadro
  (teste).
- **Feito em 09/12/2026**: as áreas (`janela.mostrar_area`), as seções da Aquisição e das Configurações
  (`movimento.trocar_pagina`) e as abas das vistas (a célula da grade troca a vista, e a imagem da que saiu some por
  cima). O benchmark `trocar_area` mede a 1 920 px com o exemplo plotado: 68 ms até o primeiro quadro (78 ms sem
  animação: o `grab()` da página nova é a pintura que ela faria de qualquer jeito), quadro p95 de 2,2 ms durante a
  animação; o único quadro longo (~33 ms) é a página de verdade se pintando quando a imagem sai, com a tela parada.
  Depois, a pedido do dono (a troca parecia lenta): 130 ms, e a imagem da antiga some com a curva de entrada
  (`CURVA_DA_TROCA`, OutCubic). Com a de saída, ela ficava quase opaca até ~140 ms; agora a página nova fica legível
  em ~30 ms.

**MOV-03 — A seleção que desliza** · P1 · P
- **Como.** No `Segmentado` (as áreas na barra superior, FFT/Welch, dB/RMS/dBc, Janela/Cursores/Captura), a "pílula"
  selecionada desliza até a opção nova em 160 ms. É pintura própria do indicador, com um `QRectF` animado.
- **Pronto quando.** A geometria final igual à do botão escolhido (teste); nenhum quadro com a pílula fora do
  controle.
- **Feito em 09/12/2026**: o `Segmentado` pinta a pílula (o QSS do botão marcado só dá a cor e o peso do texto) e a
  anima pela propriedade `pilula`; o raio vem do QSS (`qproperty-raio_da_pilula`, 5 px na barra da vista). Uma
  escolha no meio de um deslize parte de onde a pílula está. Vale para todo segmentado, as áreas da barra superior
  incluídas.

**MOV-04 — Os painéis que abrem e fecham** · P2 · M
- **Feito em 10/12/2026.** Os docks da Análise são `PainelQueDesliza`: por qualquer caminho (o atalho, a seta, o
  trilho, o painel de baixo que abre sozinho), a geometria final é aplicada uma vez só e a imagem do painel desliza por
  cima, da borda dele ou até ela, em 200 ms. No modo foco os três deslizam juntos e a tela cheia vem no fim. Restaurar um
  leiaute não anima. Medido a 1 920 px com o exemplo plotado (`deslizar_os_paineis`): 28 ms até a geometria final, e cada
  quadro do deslize em 0,6 ms no p95 e 9,3 ms no pior (a meta: 16 ms).
- **Por quê.** Animar a largura de um dock refaz o leiaute dos gráficos a cada quadro, o que é caro.
- **Como.** O instantâneo do painel desliza em 200 ms e a geometria final é aplicada uma vez só. Vale para recolher
  e expandir as laterais e o painel de baixo, e para o modo foco.
- **Pronto quando.** O tempo de quadro durante a animação medido (DES-06) e abaixo de 16 ms.

**MOV-05 — Os popovers, a paleta e os diálogos** · P2 · P
- **Como.** Esmaecer com escala de 98 para 100 % em 120 ms, pela opacidade da janela (são janelas de topo: sem
  efeito gráfico). Vale para o "Exibir ▾", a paleta (Ctrl+K), as dicas ricas e os diálogos próprios.
- **Pronto quando.** Nenhum popup aparece com atraso na entrada do teclado (teste: digitar logo depois de abrir a
  paleta).
- **Feito em 09/12/2026**: a mistura `movimento.AparecerEsmaecendo` (o `showEvent` chega antes de a janela ser
  mapeada) nos 16 diálogos próprios, na paleta e no "Exibir ▾": a opacidade da janela vai de 0 a 1 em 120 ms. Sem a
  escala de 98 %: escalar uma janela de topo é redimensioná-la a cada quadro (o leiaute refeito e uma ida ao
  gerenciador de janelas). Só no X11, no Windows e no macOS: no Wayland a opacidade da janela não existe, e a janela
  aparece na hora. As "dicas ricas" ainda não existem; os menus de contexto continuam os do Qt.

**MOV-06 — Os saltos programados do gráfico** · P1 · P
- **Como.** "Ajustar", "ir para o evento", "ir para a anotação" e os botões de zoom da barra interpolam o intervalo
  da `ViewBox` em 200 ms com OutCubic. A roda, o pan e o arrasto continuam imediatos.
- **Pronto quando.** Teste: a roda muda o intervalo no mesmo quadro; o "ajustar" chega ao intervalo final exato.
- **Feito em 09/12/2026**: o `graficos/saltos.py` faz o salto de sempre, lê o destino, volta as caixas ao começo no
  mesmo passo e interpola (assim o destino é o exato, com ou sem animação). Passam por ele o "ajustar tudo" (o F e
  o botão, no tempo, no espectro e nas vistas das ferramentas), o "voltar o zoom", o + e o −, o "ir para o evento",
  o "ir para a anotação" e o "ir para a referência". As setas, a roda, o arrasto, o zoom em caixa e os eixos ligados
  continuam imediatos. Medido a 1 920 px com o exemplo plotado: quadro p95 de 6,5 ms (máximo 7,2 ms).

**MOV-07 — O esqueleto e o progresso** · P2 · M
- **Como.** Uma conta que passa de 300 ms (o espectro de uma janela longa, a qualidade, a montagem de uma seção)
  mostra um esqueleto com um brilho que varre em 1,2 s onde o resultado vai aparecer, e o anel de progresso no chip de
  tarefas. Abaixo de 300 ms, nada aparece: sem piscar.
- **Pronto quando.** Teste com uma tarefa lenta falsa; o resultado substitui o esqueleto sem salto de leiaute.
- **Feito em 09/12/2026**: o `componentes/esqueleto.py` (o `EsqueletoAdiado` só mostra depois de 300 ms; o
  `Esqueleto` é opaco, fora do leiaute, e acompanha o tamanho do gráfico) no espectro e nas vistas de análise (a
  qualidade, o espectrograma, as bandas, os harmônicos, os eventos, o histograma, o XY e a transferência). Só na
  primeira conta da vista: o recálculo de um zoom mantém o resultado de antes à vista. O anel de progresso fica na
  barra de status, ao lado do nome da tarefa (gira enquanto ela não dá a fração). A montagem das seções da
  Aquisição ficou de fora: ela já monta antes de a janela abrir.

**MOV-08 — O estado vivo** · P3 · P
- **Como.**
  - O chip da placa "respira" (opacidade de 60 a 100 % em 2,4 s) só durante uma captura.
  - Os medidores do modo Instrumento com retenção de pico (subida imediata, descida em 300 ms). É a convenção dos
    instrumentos, documentada na ajuda e com opção de desligar.
- **Pronto quando.** Desligado no "reduzir movimento"; a retenção de pico explicada no guia.
- **Feito em 11/12/2026.** O chip da placa respira com um véu da cor da barra (12 quadros por segundo, só ele repinta). O modo
  Instrumento não tem medidores que se atualizem: a retenção de pico foi para onde há um sinal ao vivo, na captura, numa barra
  por canal com quanto da faixa do ADC o bloco usou, que também mostra o corte. A opção está em Configurações → Aparência.

**MOV-09 — O hover e o foco** · P3 · M
- **Como.** Transições de cor de 100 ms só nos componentes de pintura própria (os botões da barra superior, os
  chips, os itens da paleta). O QSS não tem transição, e não se força isso por fora. O anel de foco aparece com um
  esmaecer de 100 ms.
- **Pronto quando.** Nenhum widget padrão do Qt alterado para isso.
- **Feito em 11/12/2026.** `movimento.Realce` (o ponteiro e o foco, de 0 a 1 em 100 ms) nos chips de traço, no interruptor e nos botões
  segmentados, que são de pintura própria. A seleção da paleta segue o teclado e continua imediata, de propósito.

**MOV-10 — Os toasts empilhados com ação** · P3 · P
- **Como.** Vários toasts sobem e se empilham. Cada um pode ter uma ação ("Desfazer", "Abrir a pasta") e pausar no
  hover.
- **Pronto quando.** Três toasts seguidos não se sobrepõem (teste).
- **Feito em 11/12/2026.** A pilha (4 no máximo; o novo entra embaixo), a ação num botão (`desfazer`, `abrir_a_pasta`, o guia) e a pausa no
  ponteiro. O "Desfazer" só desfaz o passo dele: com outro por cima, não faz nada.

**MOV-11 — Os testes do movimento** · P1 · P
- **Como.** Testes que conferem:
  - com o "reduzir movimento", cada animação termina no mesmo passo;
  - com o normal, o estado final é o pedido;
  - os gestos do usuário (a roda, o pan) não passam pelo módulo;
  - nenhum `QGraphicsOpacityEffect` ou `QGraphicsDropShadowEffect` fora do toast antigo (um teste varre a árvore de
    widgets).
- **Pronto quando.** Na suíte da interface.
- **Feito em 09/12/2026**: o `tests/gui/test_gui_movimento.py`. A varredura dos efeitos roda na janela com o exemplo
  plotado e as três áreas visitadas. O efeito de opacidade do painel solto (a transparência que o usuário escolhe)
  não é movimento e fica: o padrão é opaco, sem efeito.

### 3.5 VIS — O visual

**VIS-01 — O cartão "Primeiros passos" fora dos dados** · P1 · P
- **Por quê.** A seção 1.4 mostra o cartão cobrindo o espectro, a linha de informação, o painel de medidas e o
  inspetor, em todas as áreas.
- **Como.** O cartão vira uma pílula no canto ("3 de 5") que se expande no clique (com o MOV-05). Ele recolhe sozinho
  quando o usuário interage com um gráfico e nunca cobre a área de dados: ele reserva o espaço ou fica no painel
  lateral.
- **Pronto quando.** Uma foto a 1 280 px sem nada por cima do gráfico (QLD-06).
- **Feito em 05/12/2026**: aberto, o cartão mora no pé do painel do projeto (uma lista de verificação: o passo
  feito com ✓, o próximo com o texto e o botão, os outros numa linha); recolhido, sobra a pílula "Primeiros
  passos · 2 de 4" na barra de status, que o abre de novo. O primeiro clique ou giro da roda num gráfico o recolhe,
  sem mudar o tamanho das vistas; o filtro de eventos só existe com o cartão aberto. O
  `test_os_primeiros_passos_nunca_cobrem_o_grafico` confere a 1 280 px que nada dele cruza as vistas. Com a
  tensão plotada, o teste do UX-01 achou mais três textos: a grandeza no eixo e no seletor de unidade (as 20 do
  catálogo de unidades no `en.json`) e o motivo da falta da f₁, que o motor escrevia para o terminal
  (`--inicio/--fim`) e agora a interface reescreve.

**VIS-02 — O espectro sem o "tapete"** · P1 · M
- **Por quê.** A envoltória mín/máx de ~1 M bins preenche um bloco sólido sob o piso, que domina o gráfico e esconde
  a leitura.
- **Como.** A faixa mín/máx com 25 a 35 % de opacidade e a linha do máximo com 1 px por cima. Os tons continuam
  inteiros (a regra M4: nenhum pico escondido). O rótulo do piso sai do eixo.
- **Pronto quando.** A foto do exemplo mostra os tons de 16, 40 e 72 kHz destacados; o teste de picos da redução M4
  continua verde.
- **Feito em 09/12/2026**: o `TracoLOD` ganhou a `faixa_translucida` (só o espectro a usa, com 30 %): as colunas
  mín/máx nessa opacidade e, por cima, a linha dos máximos de cada coluna em cor cheia, que leva cada tom de um bin
  até o topo (o `test_a_faixa_translucida_do_espectro_mantem_o_tom_inteiro`). O rótulo do piso foi para a ponta
  direita da linha. A foto do exemplo a 1 280 px mostra os tons de 16 e 40 kHz destacados nos dois temas (o de
  72 kHz não aparece nesse trecho do exemplo).

**VIS-03 — A árvore do projeto legível** · P2 · P
- **Por quê.** A 1 280 px os nomes são cortados ("exemp…z.bin", "corre…"). O painel encolheu de ~265 para ~195 px
  depois da troca de tema.
- **Como.**
  - Uma largura mínima de 220 px, lembrada por disposição.
  - O papel do canal (tensão, corrente) vira um chip curto ("V", "I") com a dica.
  - Investigar e corrigir a troca de tema que mexe na largura (ela não deve tocar no leiaute).
- **Pronto quando.** As fotos a 1 280 e a 1 440 px nos dois temas sem nome cortado; a largura igual antes e depois de
  trocar o tema (teste).
- **Feito em 09/12/2026**: o papel do canal é o chip "V", "I" ou "T" à direita da linha (o nome inteiro fica na
  dica, e a sonda, se houver, no texto discreto); o painel do projeto não encolhe abaixo de 220 px, e a largura
  escolhida vai no estado salvo de cada disposição. A troca de tema não mexe mais na largura quando os painéis têm
  folga (o `test_o_painel_do_projeto_nao_encolhe_nem_muda_com_o_tema`). Numa janela em que os dois já estão no
  mínimo, o inspetor ainda ganha 2 px no tema claro e os tira do projeto. As fotos a 1 280 px nos dois temas não
  cortam nenhum nome.

**VIS-04 — A lista das vistas nas Figuras** · P2 · P
- **Como.** O mesmo delegado da árvore do projeto (o ícone do tipo, o espaçamento, o hover, a alça de arrastar). O
  painel "Figuras do projeto" com o estado vazio próprio, sem a metade vazia.
- **Pronto quando.** A foto das Figuras sem `QListWidget` cru.
- **Feito em 09/12/2026**: a lista das vistas usa o `DelegadoDaArvore` (o ícone do tipo, o hover e a alça de
  arrastar, que é nova e fica no delegado); sem figura, o estado vazio compacto no lugar da lista (o + e a seta dele
  na frase), e sem vista, o dele. A lista das figuras continua com as miniaturas (ela já não era crua).

**VIS-05 — O painel de baixo que se recolhe** · P2 · P
- **Como.** Sem medidas nem tarefas, o painel fica só com as abas. Ele abre animado (MOV-04) na primeira medida e
  lembra a escolha do usuário.
- **Pronto quando.** A área do gráfico ganha ~190 px no estado inicial (foto).
- **Feito em 09/12/2026**: sem medida nem tarefa, o painel de baixo começa recolhido (sobra o trilho com as abas e
  os contadores) e abre sozinho na primeira medida ou tarefa à vista. Depois que o usuário o abre ou recolhe (o
  Ctrl+J, a seta, uma aba do trilho), a escolha é dele: fica gravada (`interface/painel_de_baixo`) e o painel não se
  mexe mais sozinho. Abre sem animação (o deslize é o MOV-04, da Onda 3). O teste confere que o gráfico ganha mais
  de 150 px no estado inicial (a 800 px de altura, ~190).

**VIS-06 — A linha de informação de cada vista** · P2 · P
- **Como.** Uma linha só, cortada com reticências e o texto inteiro na dica, no mesmo formato em todas as vistas
  (`gui-melhorias.md`, 10.2).
- **Pronto quando.** Nenhuma vista com a linha em duas linhas nas fotos a 1 280 px.
- **Feito em 09/12/2026**: o `componentes/linha_de_informacao.py` (o `text()` devolve o texto inteiro, e a dica o
  mostra quando ele não cabe) no espectro, nas vistas de análise e na das sondas; ela não pede largura. A foto do
  espectro a 1 280 px tem a linha numa linha só.

**VIS-07 — Os ícones num só traço** · P3 · M
- **Feito em 10/12/2026.** Os 75 ícones são do Lucide 1.89.0 (ISC): `empacotamento/icones_lucide.py` gera o
  `tema/lucide.py` do pacote publicado, e um ícone novo é uma linha na lista dele. A licença está em
  `empacotamento/licencas/Lucide.txt` e no `AVISOS.txt`, e a página Sobre a cita. Um teste confere que não há ícone de
  outra família. A marca do aplicativo continua própria.
- **Como.** Adotar um conjunto gratuito e completo (Lucide, ISC, ou Tabler, MIT) para todos os ícones. O
  `tema/icones.py` já colore SVG. A licença entra em `empacotamento/licencas/`.
- **Pronto quando.** Nenhum ícone de outra família; a página Sobre cita a licença.

**VIS-08 — A tipografia enxuta** · P2 · P
- **Por quê.** São cinco famílias embutidas: Atkinson Hyperlegible Next, IBM Plex Sans, IBM Plex Mono, Inter e
  JetBrains Mono. O minimalismo pede uma sans e uma mono.
- **Como.** Escolher a sans (Inter ou IBM Plex Sans) e a mono (IBM Plex Mono ou JetBrains Mono) pelas fotos. O
  Atkinson fica como opção de acessibilidade. As outras saem, e o instalador encolhe (DES-07).
- **Pronto quando.** Três famílias embutidas, no máximo; a escala tipográfica documentada (`gui-plan.md`, 12.4).
- **Feito em 09/12/2026**: ficaram a Inter e a JetBrains Mono (as padrão, que as fotos já mostravam) e a Atkinson
  Hyperlegible Next como opção de acessibilidade; a IBM Plex Sans e a IBM Plex Mono saíram (1,28 MB de fontes a
  menos). Um projeto com a Plex Sans numa figura abre com a Inter (`FAMILIAS_QUE_SAIRAM`), e a fonte escolhida
  nas configurações que não existe mais cai na padrão. A escala está no `gui-plan.md`, 12.4. A troca da sans ou da
  mono continua do dono, pelas fotos.

**VIS-09 — A elevação sem efeito gráfico** · P3 · P
- **Feito em 10/12/2026.** `tema/elevacao.py`: a `Sombra` é um widget irmão, por baixo do elevado, que pinta uma imagem
  pequena esticada em nove partes (oito `drawPixmap`, em qualquer tamanho). Têm sombra o toast, os cartões das novidades,
  da versão nova e do tour, a paleta e a lista da Conferência. A de um popup é pintada na janela que ele cobre, para não
  depender do compositor do Linux; no Windows e no macOS o sistema já põe a dele.
- **Como.** Os elementos flutuantes (a paleta, os cartões, os popovers) com uma sombra suave pintada de um pixmap em
  nove partes, nunca com o `QGraphicsDropShadowEffect`.
- **Pronto quando.** O MOV-11 confere a ausência do efeito.

**VIS-10 — A tela inicial** · P2 · M
- **Feito em 10/12/2026.** `componentes/tela_inicial.py`. A miniatura não é uma imagem: são as envoltórias da primeira
  vista de tempo em 120 colunas (um JSON de alguns KB no cache), pintadas com as cores do tema de agora. Os recentes são
  lidos numa tarefa, quando a tela aparece, e quem abre direto num projeto não paga nada. O "Novo projeto…" pede o arquivo
  primeiro. Com um projeto começado e nenhuma vista, o centro diz como plotar.
- **Como.** Sem projeto aberto, a janela mostra:
  - "Novo projeto" e "Abrir uma captura";
  - os projetos recentes como cartões com uma miniatura (a primeira vista desenhada pequena e guardada no cache);
  - o exemplo;
  - "O que há de novo".

  Tudo enxuto, na grade do tema.
- **Pronto quando.** A foto da tela inicial nos dois temas; um projeto recente abre com um clique.

**VIS-11 — O alto contraste e o modo papel** · P3 · P
- **Como.** Conferir as curvas e a grade no alto contraste (`gui-melhorias.md`, 10.3). Um tema "papel" (fundo
  branco, eixos pretos) para capturas de tela que vão para artigos, se as Figuras não bastarem.
- **Pronto quando.** As fotos do alto contraste passam no cálculo de contraste do `tests/dados/test_tema.py`.
- **Feito em 11/12/2026.** O teste mede o alto contraste com cada cor de acento: os textos com 7:1, as curvas com 3:1 ou mais e nunca abaixo
  do tema normal, e a grade com 3:1. Passou sem mudar nenhuma cor. O tema papel fica de fora: as Figuras já exportam em fundo
  branco.

**VIS-12 — As barras com o que importa à vista** · P2 · M
- **Por quê.** A barra do espectro tem duas linhas: três controles segmentados e doze ícones a 1 440 px. A do
  Instrumento tem três linhas a 1 280 px (`gui-melhorias.md`, 10.2).
- **Como.** Os 5 controles mais usados ficam à vista. O resto vai para um "Mais ▾" ou para o inspetor. Os mais
  usados se medem pelas tarefas do teste com pesquisadores (UX-05), não por telemetria.
- **Pronto quando.** Cada barra numa linha a 1 280 px; nenhuma função perdida (cada ação continua na paleta).
- **Feito em 09/12/2026**: a `BarraDaVista` ganhou o "Mais ⌄", que aparece só quando falta espaço. Saem primeiro as
  ferramentas, da direita para a esquerda, até sobrarem Voltar, Ajustar e Zoom; depois as escolhas do fim (num painel
  dentro do menu, na ordem da barra, e a primeira fica); por último, as três de navegação. O Exibir e a ajuda ficam
  sempre. Com espaço, tudo volta ao lugar. As ferramentas de fora continuam na paleta. A 1 280 px, as nove vistas
  ficam numa linha (o teste e as fotos nos dois temas). Os "5 mais usados" ficam pela ordem da barra até o UX-05
  medir com os pesquisadores.

### 3.6 UX — A experiência de uso

**UX-01 — A tradução completa** · P1 · P
- **Por quê.** No modo inglês aparecem "Fontes", "Vistas", "Diário de bancada", "1 traço", "corrente", "tensão",
  "Retangular (sem janela)" e "2 canais" (seção 1.4).
- **Como.**
  - Pôr os textos que faltam no `tr()` e nos catálogos (`recursos/traducoes/`).
  - Um teste percorre a janela em inglês (as áreas, as vistas, o inspetor e a barra de status) e acusa qualquer texto
    visível que está no catálogo português e não no inglês, ou que tem acento.
- **Pronto quando.** O teste verde; uma release de correção (v1.1.5).
- **Feito em 05/12/2026**: o `test_a_janela_em_ingles_sem_portugues` (`tests/gui/test_gui_idioma.py`) abre o exemplo,
  plota o sinal e o espectro e percorre as três áreas, as vistas, o inspetor de cada item da árvore e o de um traço;
  acusa o texto do catálogo português, o acento e a palavra que só o português usa. Os dados da captura ficam como
  foram gravados. Os textos do motor (`descrever_cabecalho` e os descritores do cabeçalho) recebem um `traduzir`
  opcional: o terminal continua em português e a interface passa o `idioma.t`. 67 frases novas no `en.json`.

**UX-02 — O tour do primeiro uso** · P2 · M
- **Como.** Cinco marcas guiadas sobre a interface de verdade: abrir, plotar, o espectro, os cursores e exportar. Um
  véu translúcido destaca o alvo. O tour pode ser pulado e reaberto pela Ajuda. Ele reaproveita os passos do
  VIS-01.
- **Pronto quando.** Uma jornada de teste percorre o tour.
- **Feito em 09/12/2026**: o `componentes/tour.py`. As cinco etapas são os passos do VIS-01 (abrir, plotar, espectro,
  cursores) e uma nova (exportar). O véu escurece a janela e deixa o alvo num buraco: o buraco é a máscara do véu, e
  o clique passa para o widget de verdade. O véu é estático: só muda de máscara quando o alvo se mexe, sem animação.
  O cartão fica ao lado do alvo, com "n de 5", o botão que faz a etapa, o Próximo e o Pular (ou Esc). A etapa anda
  sozinha quando o usuário faz o que ela pede. O tour abre pelo guia (F1, "Fazer o tour guiado"), pela paleta e
  pelo cartão dos primeiros passos. Ele não abre sozinho: na primeira vez, quem aparece é o cartão (VIS-01), que o
  oferece. O `tests/gui/test_gui_tour.py` percorre a jornada inteira, o Esc e o véu parado. As fotos a 1 280 e a 1 920
  px, nos dois temas, mostram as etapas 1 e 4.

**UX-03 — O teste com três pesquisadores** · P1 · P · com o dono
- **Por quê.** O roteiro existe (`docs/gui-teste-com-pesquisadores.md`, com o SUS) e nunca rodou. É a fonte das
  prioridades do VIS-12 e do UX-02.
- **Como.** Rodar antes da Onda 1 terminar, cronometrar as tarefas e passar os achados para este plano.
- **Pronto quando.** As três folhas e a nota SUS registradas; os achados viram itens.

**UX-04 — O desfazer em tudo** · P2 · M
- **Como.** Um teste enumera as ações dos menus e da paleta que mudam o projeto e confere que cada uma passa pela
  pilha de comandos (`modelo/comandos.py`).
- **Pronto quando.** Nenhuma ação que muda o projeto fora da pilha.
- **Feito em 11/12/2026.** `tests/gui/test_gui_desfazer_em_tudo.py` dispara cada ação da janela, dos menus e da paleta em cinco
  contextos (a vista de tempo, um traço escolhido, o espectro, o espectrograma e uma figura), com os diálogos cancelados, e
  confere que a que muda o projeto passou pela pilha e que o desfazer volta ao projeto de antes. Nenhuma falhou. Outro teste lê
  o código: só `comandos.py` e a abertura do projeto chamam os métodos que mudam o modelo.

**UX-05 — A acessibilidade conferida** · P2 · M
- **Por quê.** São 10 `setAccessibleName` e 2 testes de acessibilidade para mais de 4 mil widgets.
- **Como.**
  - Um teste confere que cada widget que recebe foco tem nome acessível ou um rótulo ligado (`setBuddy`).
  - A ordem do Tab por área.
  - Uma conferência com o Orca (Linux) e o NVDA (Windows), gratuitos.
- **Pronto quando.** O teste verde; a conferência registrada no guia.
- **Feito em 11/12/2026, menos a escuta.** O teste pergunta ao Qt (o `QAccessible`, o que o Orca e o NVDA leem) o nome de cada
  controle em que o Tab para: em cada tipo de vista, nas quatro abas das figuras, nas seções e páginas da placa e nos 22 diálogos.
  Ele achou mais de 100 sem nome, e todos ganharam um; as barras e as seções agora dão o nome do rótulo ao campo, e um diálogo novo que
  não passe pelo teste o faz falhar. Os botões montados com o filtro em pausa (as seções da placa) ficavam mudos: corrigido.
  - **A ordem do Tab.** Na Análise o foco ia da árvore ao inspetor, voltava ao projeto e só chegava ao gráfico no fim. Agora a
    janela diz as regiões na ordem da leitura (`componentes/ordem_do_tab.py`): 3 ms por Tab, e nada fora dele.
  - **Falta o dono** ouvir o aplicativo com o Orca e com o NVDA. O guia diz que isso ainda não foi feito.

**UX-06 — As mensagens de erro em três partes** · P3 · P
- **Como.** Cada `ErroSHAN` mostrado ao usuário diz o que houve, por quê e o que fazer, com o link para a seção da
  ajuda.
- **Pronto quando.** Um teste confere o formato nos erros da `api` e do `sh_placa`.
- **Feito em 11/12/2026.** `ErroSHAN` e `ErroDaPlaca` ganharam o `o_que_fazer` e a `ajuda` (a seção do guia, que o toast abre). Dos 228 erros
  da `api` e do `sh_placa`, 117 não diziam o que fazer, e agora dizem; um teste cobra os novos e confere que a seção existe.

**UX-07 — A folha de atalhos completa** · P3 · P
- **Como.** A janela já tem o `mostrar_atalhos`. Um teste confere que todo atalho registrado aparece nela e que não
  há dois atalhos iguais na mesma área: o conflito do Y que a v1.1.4 corrigiu não volta.
- **Pronto quando.** O teste verde.
- **Feito em 11/12/2026.** A folha ganhou os atalhos das tabelas, das Figuras, do caderno e do terminal, e o teste achou dois defeitos: o console
  disputava o Ctrl+Shift+P, agora Ctrl+Shift+K, e faltavam nela nove atalhos que já existiam. O teste confere os repetidos em
  cada área, só com o que vale nela.

### 3.7 CIE — A ciência

**CIE-01 — Os métodos de 9 a 150 kHz das normas** · P1 · G
- **Por quê.** A pesquisa em supraharmônicos compara os métodos candidatos. Eles estão no anexo informativo da
  IEC 61000-4-30 Ed. 3 e nos detectores da CISPR 16-1-1 (pico, quase-pico, média), e a literatura os compara:
  Khokhlov et al., IEEE Access 2020; Ritzmann et al., IEEE TIM 2021. O projeto já tem a 61000-4-7 e o Anexo B de
  2 a 9 kHz (`bandas_iec.py`).
- **Como.**
  - Cada método como opção do motor e da vista de bandas, com a referência da cláusula.
  - Os parâmetros (as janelas, as larguras de banda, as constantes de tempo do quase-pico) **conferidos na norma**:
    nenhum número sai deste plano nem da memória.
  - A validação com os sinais sintéticos descritos nos artigos.
  - Uma vista que compara os métodos na mesma captura.
- **Pronto quando.** Cada método com um teste contra um resultado conhecido e a referência no guia; o "conferir na
  norma" resolvido para cada parâmetro.
- **Em 11/12/2026: a lista pronta, à espera das normas.** [`norm-parameters.md`](norm-parameters.md) tem os 49 parâmetros: 13 do
  anexo de 9 a 150 kHz, 13 da CISPR 16-1-1 e 23 que o programa já usa e ninguém conferiu no texto. Nenhum método novo entrou no
  código antes deles.

**CIE-02 — A incerteza (GUM) em cada número** · P1 · G
- **Por quê.** O doutor pergunta "± quanto?". Hoje só o Welch traz o IC de 95 % por bin.
- **Como.**
  - O orçamento de incerteza por grandeza:
    - a quantização (LSB/√12);
    - o ganho e o offset do ADC (do datasheet);
    - a incerteza do perfil da sonda (o perfil já a guarda: `escrita_perfil.py`);
    - o erro de escalonamento da janela e a ENBW;
    - o vazamento;
    - a parte estatística.
  - A propagação linear do GUM e, para o que não é linear (os dB), o Monte Carlo do Suplemento 1.
  - O "±" nas Medidas e as colunas `u` e `k = 2` na exportação.
  - O documento `docs/uncertainty.md`.
- **Pronto quando.** A incerteza combinada do RMS, do nível de um tom e de uma banda bate com um Monte Carlo
  independente (teste); o guia explica o orçamento.
- **Feito em 10/12/2026.** `supraharmonicos/incerteza.py` (o orçamento da média, do RMS, do pico, da f₁, de um tom e de uma
  banda, com os máximos do datasheet) e `docs/uncertainty.md`. Os testes simulam o conversor e medem pela `api`: o desvio dos
  erros bate em 3 % a 10 % com a combinada (a f₁, 15 %), e ±U cobre 95 % com a linearidade no limite. Na interface, o botão
  **±** das Medidas, com o orçamento na dica; as colunas `u` e `k` na planilha. 2 V RMS na faixa de ±5,12 V: ±1,4 mV (0,07 %),
  sem a sonda. Falta o dono gravar a `incerteza_estimada_pct` nos perfis (sem ela, o aplicativo avisa "sem a sonda").
  **O achado do caminho:** as bordas do filtro deslocavam o primeiro e o último cruzamento da fundamental; a f₁ de 1 s errava
  7 mHz (agora 0,004), e a FFT sincronizada de 0,25 s mostrava harmônicos falsos de 0,16 %.

**CIE-03 — A potência e a direção da emissão por frequência** · P2 · G · bancada
- **Por quê.** É a proposta P8. A potência pela IEEE 1459 já existe na vista XY (`vistas_de_analise.py:195`), mas não
  por harmônico nem por banda. Com o ADS8688 multiplexado, há o atraso entre os canais.
- **Como.**
  - Compensar o atraso de multiplexação (Δt do cabeçalho) e a fase de cada sonda (a calibração S3).
  - P e Q por harmônico e por banda, e o sinal de P como a direção da emissão.
  - A impedância V/I com a máscara de coerência (`scipy.signal.coherence`).
  - Com o AD7606C, simultâneo (AQ-04), o atraso some.
- **Pronto quando.** Validado com uma carga conhecida na bancada; a coerência baixa esconde o número em vez de
  mostrá-lo.

**CIE-04 — Os métodos espectrais avançados** · P2 · M cada
- **Como.** Cada um como opção do método do espectro, na API e na interface, com um teste de resposta conhecida:
  - o **multitaper** (`scipy.signal.windows.dpss`);
  - o **zoom-FFT e a chirp-z** (`scipy.signal.ZoomFFT`, `czt`);
  - a **DFT interpolada** (a frequência e a amplitude exatas de um tom);
  - o **Goertzel** para frequências escolhidas;
  - o **ESPRIT e o MUSIC** para tons próximos;
  - a **coerência e a função de transferência H1** entre canais.
- **Pronto quando.** Cada método com o teste e a seção no guia (quando usar e o que custa).
- **Feito em 10/12/2026.** Na `api`, o `"multitaper"` e o `"zoom"` como métodos do `espectro`, e `medir_tons` com a DFT
  interpolada, o Goertzel, o ESPRIT e o MUSIC (`supraharmonicos/tons.py`); na interface, os dois métodos na barra do espectro
  e o diálogo "Medir os tons…", com a incerteza de cada número. Os testes, contra sinais sintéticos (`test_tons.py`):
  - a DFT interpolada acerta a frequência em 0,1 mHz a 0,4 mHz num trecho de 1 s, com a rede de 127 V junto;
  - o ESPRIT e o MUSIC separam dois tons a 3 Hz num trecho de 0,2 s (a Hann só separa a partir de ~15 Hz), com erro de
    0,05 Hz, e não acham nenhum tom em 10 trechos só de ruído;
  - em 20 ms de ruído, o desvio do multitaper é menos de 0,6 vez o do Welch.
  **O achado do caminho:** com pesos iguais, as janelas de ordem alta do multitaper deixavam 0,24 V da rede em 20 kHz. Os
  pesos adaptativos de Thomson (1982) tiram isso. A H₁ e a coerência já existiam na vista de transferência.

**CIE-05 — Seguir a frequência de chaveamento** · P2 · M
- **Como.** Extrair a crista do espectrograma (o caminho de máximo com restrição de continuidade) para seguir a
  emissão de um inversor ou carregador no tempo. A saída é uma fonte derivada (frequência × tempo) plotável e
  exportável.
- **Pronto quando.** Validado num chirp sintético e numa captura real.
- **Feito em 11/12/2026.** `supraharmonicos/cristas.py`: o caminho sai por programação dinâmica (custo linear no número de
  bins: 600 colunas × 5000 frequências em 0,16 s), e a frequência e o RMS saem do que está na largura da emissão, com o
  piso descontado. Na vista do espectrograma, **Exibir ▾ → Seguir a crista** desenha o caminho, e **Virar uma fonte…** o
  grava como captura (Hz e RMS) e o plota no mesmo instante do sinal.
  - Sintético: uma varredura de 30 a 60 kHz em 2 s, com menos de 60 Hz de erro em bins de 200 Hz; um ruído de 2 kHz de
    largura que muda de lugar, com menos de 250 Hz e o RMS a 5 %; só ruído, menos de 1 % de falsos alarmes.
  - Captura real (a tomada, 60 s): as emissões de 54 e de 68 kHz, que são grupos de linhas a 120 Hz uma da outra, a menos
    de 8 Hz do centro de gravidade da FFT de 1 s, e o RMS a 1 %. Um tom de 2 LSB somado à captura, com 0,8 Hz de erro
    mediano.
  - **Limite conhecido:** numa emissão que é uma nuvem (a de 66 a 78 kHz da tomada), sem uma linha clara, o caminho muda
    com a resolução; o guia diz como conferir. Falta uma captura de um inversor ou carregador com a carga variando (é da
    bancada).
  - De passagem: as cores do espectrograma vão do nível mais alto **à vista** (a rede escondia tudo com zoom em dezenas
    de kHz), e os canais importados aparecem com o nome que o arquivo lhes deu, e com a unidade dele.

**CIE-06 — A estatística de campanhas** · P2 · M
- **Como.** No lote (que já existe):
  - as agregações da IEC 61000-4-30 por banda (os intervalos conferidos na norma);
  - os percentis (o CP95);
  - a curva de duração;
  - o mapa hora × banda.
- **Pronto quando.** Uma campanha sintética de vários dias dá os percentis esperados (teste).
- **Feito em 11/12/2026.** `supraharmonicos/campanhas.py`: o lote soma as bandas de cada captura em intervalos do relógio (3 s,
  1 min, 10 min ou 1 h) e larga as janelas; uma semana de 10 min são 1008 linhas. O diálogo do lote ganhou as abas
  **Percentis por banda** (máximo, CP99, CP95, CP50), **Curva de duração** e **Hora × banda**, com a cobertura mínima e o CSV
  de cada uma, sem refazer as contas do lote.
  - Testes: uma semana sintética (1008 intervalos) com os percentis, o RMS, a curva de duração e o mapa por hora exatos; e
    48 capturas de verdade (dois dias, uma por hora), com uma emissão de 0,5 V das 18 h às 22 h: o CP95 e o CP80 a 1 %.
  - Os 150/180 ciclos e os 10 min já estavam no motor (`--bandas-iec-agregar`). **Falta o texto da norma** para conferir o
    alinhamento, o intervalo de 2 h e as regras de marcação na agregação (a lista do CIE-01).

**CIE-07 — O gerador de sinais sintéticos** · P2 · M
- **Por quê.** Para validar métodos e para ensinar. Os testes já têm o `capturas_sinteticas.py`.
- **Como.** Promovê-lo ao motor, com uma tela na interface. O sinal combina:
  - a fundamental, os harmônicos e os tons e bandas supraharmônicos (com modulação e chirp);
  - o ruído;
  - os eventos (afundamentos, transitórios);
  - a quantização no perfil do ADC.
- **Feito em 10/12/2026.** `supraharmonicos/sinteticos.py`: o sinal é uma receita (a rede, os tons com AM e varredura, as
  bandas de ruído, o ruído branco, os afundamentos e os transitórios), e cada trecho dá as mesmas amostras do sinal inteiro;
  60 s a 400 kS/s saem em 7 s com a memória de um bloco. O conversor opcional soma o ruído do datasheet, satura e arredonda.
  Na interface, "Gerar um sinal…", com 6 modelos prontos e a prévia da onda e do espectro (a tela abre em 0,1 s). Os testes
  medem cada componente pela `api`. O `capturas_sinteticas.py` fica nos testes: ele monta os cabeçalhos da placa, versão a
  versão, e não o sinal.

  Ele grava um `.bin` com a marca "sintético" no cabeçalho, para nunca ser confundido com uma medida.
- **Pronto quando.** Um sinal gerado e medido devolve os parâmetros pedidos dentro da incerteza (CIE-02).

**CIE-08 — O modo didático** · P3 · M
- **Como.** Demonstrações interativas para alunos (a janela e o vazamento, o aliasing, a resolução × o tempo) em
  páginas do guia com o botão "abrir no SH-Analyzer", sobre o gerador (CIE-07).
- **Pronto quando.** Três demonstrações no guia.
- **Feito em 17/12/2026.** A seção "O modo didático" do guia (nas duas línguas) explica três lições, cada uma com o
  botão "Abrir no SH-Analyzer" (o link `sh-analyzer:demonstracao/<id>`, que o leitor do guia abre): a janela e o
  vazamento (um tom no meio de dois bins, na janela retangular), o aliasing (13 kHz a 400 e a 20 kS/s, sobrepostos)
  e a resolução e o tempo (dois tons a 30 Hz, no Welch de 200 Hz). `dados/demonstracoes.py` gera os sinais uma
  vez, numa tarefa, e a janela abre a vista de tempo com o espectro embaixo e as opções da lição; elas estão também
  na paleta e no menu do projeto. No site, o botão vira a dica de onde elas estão no aplicativo.

**CIE-09 — O console Python e a gravação das ações** · P2 · M · decisão do dono
- **Como.**
  - Um console leve no terminal que o aplicativo já tem (`componentes/terminal.py`), com o
    `code.InteractiveConsole`, sem o qtconsole (que puxa o Jupyter e o ZeroMQ para o instalador).
  - O console expõe o `projeto`, a `vista_ativa` e a `api`.
  - "Gravar as ações": a pilha de comandos vira um script Python sobre a `supraharmonicos.api`.
- **Pronto quando.** Um script gravado, rodado fora do aplicativo, refaz o mesmo número (teste).
- **Feito em 11/12/2026** (`27285b7`, v1.4.3), com o EST-07: desligado por padrão (D7).

**CIE-10 — A interoperabilidade** · P2/P3 · M
- **Como.**
  - O **Parquet** como extra opcional (`[parquet]`, o pyarrow tem ~100 MB e fica fora do instalador).
  - O **TDMS** (npTDMS, para quem vem do LabVIEW) também opcional.
  - O **PQDIF** (IEEE 1159.3): não achei leitor gratuito mantido em Python; um leitor mínimo dos registros de
    observação, se um usuário pedir.

  O COMTRADE, o WAV, o MAT e o HDF5 já existem.
- **Feito em 11/12/2026.** `supraharmonicos/interoperabilidade.py`: o Parquet (pyarrow) e o TDMS (npTDMS) na exportação e na importação, em
  blocos. São opcionais e ficam fora dos instaladores, que cresceriam uns 100 MB: sem a biblioteca, os dois não aparecem na
  lista. O PQDIF fica de fora: não achei
  uma biblioteca gratuita mantida, em Python, que o leia ou escreva.
- **Pronto quando.** Cada formato com a ida e volta testada.

**CIE-11 — Os dados FAIR e o DOI** · P2 · P
- **Como.**
  - "Preparar para publicar" gera uma pasta com os dados (HDF5), os metadados (DataCite JSON ou RO-Crate), a
    citação e a cadeia de processamento (a proveniência já existe). O usuário envia ao Zenodo, gratuito.
  - Ligar as releases do GitHub ao Zenodo dá um DOI para o software (gratuito, qualquer licença).
- **Pronto quando.** Uma pasta gerada passa no validador do RO-Crate; o DOI do software no README e no
  `CITATION.cff`.
- **Feito em 11/12/2026, menos o DOI do software.** "Preparar para publicar…" (`dados/publicar.py`): as capturas em HDF5,
  relidas e conferidas contra o CRC da placa; o projeto, que reabre com as capturas da pasta; a proveniência por extenso;
  `ro-crate-metadata.json`, `datacite.json`, `CITATION.cff`, `README.md` e as somas. Nenhum caminho do computador vai junto
  (há um teste), e o trecho em Python do README é executado num teste.
  - **O validador oficial** (`roc-validator`, perfil `ro-crate-1.1`) aceita a pasta no nível obrigatório. No recomendado
    sobram só a afiliação de um autor que não a deu e o endereço das organizações. O `datacite.json` passa no esquema
    DataCite 4.5 (o pacote `datacite`).
  - **Espera o dono: o DOI do software.** Entrar no Zenodo com a conta do GitHub, ligar o repositório em "GitHub" nas
    configurações e publicar uma release depois disso: o Zenodo a arquiva e dá o DOI, que vai para o README e para o
    `CITATION.cff`.

**CIE-12 — O relatório de validação metrológica** · P1 · M · bancada
- **Por quê.** É a base da credibilidade para doutores e alimenta o relatório final da FAPESP.
- **Como.** Medir contra o osciloscópio de referência do laboratório (e um analisador de qualidade de energia, se
  houver) a amplitude por frequência de 2 a 150 kHz, a frequência, o THD e as bandas, com as incertezas (CIE-02). O
  resultado vai para `docs/validation-report.md`, com os dados no Zenodo (CIE-11).
- **Pronto quando.** O documento com as tabelas, as figuras e as incertezas.
- **Parcial em 10/12/2026: o código e o relatório, com o que a bancada já tinha.** O `adc_tool.py validar` mede os casos do
  `docs/validation-cases.json` pelas contas do aplicativo e escreve as tabelas do `docs/validation-report.md`, com o erro
  normalizado En. De 60 Hz a 130 kHz, o desvio é de até 0,05 dB (|En| ≤ 0,11, em ±2,56 V); a f₁ dá −43,3 ppm (o T4, por
  outra conta, −43,2). **Esperando a bancada:** a faixa de ±10,24 V, o THD e as bandas contra um instrumento, e os limites
  do Fluke 289 e do relógio do gerador, dos manuais deles.

**CIE-13 — A paridade entre a interface, a API e a linha de comando** · P2 · M
- **Como.**
  - Cada análise registrada (EST-03) tem a função na `api`.
  - O lote aceita uma receita TOML (`sh-analyzer lote receita.toml`).
  - Um teste enumera as análises e confere as três portas.
- **Pronto quando.** O teste verde; a receita documentada.
- **Feito em 11/12/2026** (`6500260`). As análises têm nome na `api` (`analisar`), o lote roda uma receita TOML
  (`examples/batch-recipe.toml`; o guia de uso, em "O lote por uma receita"), e
  `tests/dados/test_tres_portas.py` confere que a interface, a `api` e a linha de comando dão o mesmo número.

### 3.8 AQ — Aquisição, firmware e hardware

**AQ-01 — A trava e a fila no `ler_adc` (F16)** · P1 · M · placa para a validação final
- **Por quê.** Em 12/11/2026, dois `ler_adc` na mesma PRU gravaram dados misturados com "✓ Captura concluída"
  (`improvement-proposals.md`, F16). O tempo-limite sem bloco existe (`ler_adc.c:2484`). A **trava e a fila não
  existem**: não há `flock` no `ler_adc.c`.
- **Como.** A proposta F16 como está escrita:
  - o `flock` em `/run/lock/ler_adc.lock`, com o pid, o arquivo e a hora;
  - a fila por padrão, o `--sem-fila` (com um código de saída próprio) e o `--esperar-no-maximo T`;
  - o `ler_adc` falso do simulador com o mesmo comportamento;
  - a interface mostra quem está capturando.
- **Pronto quando.** Um teste de host com dois processos (AQ-02); validado na placa com dois terminais.
- **Feito em 05/12/2026 no host e no simulador, e validado na placa em 06/12/2026** (`docs/lab-procedure.md`: a fila,
  o `--sem-fila`, o `--esperar-no-maximo`, o Ctrl+C e o Parar do aplicativo na fila, o `verificar`): o `pegar_a_trava` do
  `ler_adc.c` (o `flock` antes da PRU, o dono com o pid, o arquivo e a hora, a fila em passos de 100 ms, o
  `--sem-fila` e o `--esperar-no-maximo` com o código 7, o Ctrl+C na fila dá o 5; o `verificar` também espera); o
  `tests/firmware/test_ler_adc_trava.py` com dois `ler_adc` de verdade lançados juntos contra a placa falsa; o `ler_adc` da
  placa simulada e o `sh_placa/pedido.py` com o mesmo comportamento (o contrato com o C cobre as duas opções); a
  interface diz "Na fila" e mostra o aviso com o dono, e o Parar tira a captura da fila.

**AQ-02 — O `ler_adc.c` em módulos, com testes de host** · P2 · M
- **Por quê.** São 3 361 linhas e 109 funções num arquivo. As funções de parsing são puras, mas `static` (T2).
- **Como.**
  - Dividir em `parsing.c/.h`, `cabecalho.c`, `pru.c` (o remoteproc e o mmap), `saida.c` (o arquivo, a saída
    padrão e o progresso em JSON) e o `main`.
  - Testes de host com asserts simples (ou o Unity, MIT).
  - Na CI: o build x86 com `-fsanitize=address,undefined`, o `cppcheck` e o `clang-tidy` (gratuitos), e o
    `libFuzzer` sobre o parser no job noturno.
- **Pronto quando.** Os testes de host na CI; o fuzzer rodando sem achado em 10 min.
- **Feito em 10/12/2026** (`14aad01`): 15 módulos em `firmware/modulos/`, um assunto em cada, e o `ler_adc.c` só com o
  `main` (o mapa está na seção 4.6 da `docs/software-architecture.md`). Cada um compila sozinho e o `-flto` junta tudo:
  o `resumo` de 400 MB leva os mesmos 3,5 s do arquivo único, e o programa ficou com 86 kB (eram 88). Os testes em C
  são programas com asserts simples, e a CI ganhou o `cppcheck`, o `clang-tidy`, a captura simulada com os sanitizers e
  o job noturno `fuzz`. O clangd não acusa nada nos módulos nem nos testes em C. **Um defeito achado no caminho:** o
  `--duracao` aceitava `nan`, `inf` e `1e300`, e a conta dos blocos passava do que cabe no inteiro; o máximo agora é
  8 760 h, no C e no `sh_placa`. **Na placa** (10/12/2026, canal 1
  na tomada): o gcc 8.3 aceita o `-flto`; o `make arm` leva 34 s (eram 25 s); as capturas de 5 s a 400 kS/s saem com a
  integridade perfeita, o `resumo` no mesmo tempo (1,31 s) e com o mesmo texto, e o `verificar` e o SIGINT como antes.

**AQ-03 — O cabeçalho versão 10, independente do ADC** · P2 · M
- **Por quê.** Os formatos de hoje são presos a 8 canais do ADS8688 (`cabecalho.py:189` a `200`).
- **Como.**
  - Um prefixo fixo e um bloco autodescritivo (TLV ou JSON) com:
    - o ADC, os canais e as faixas por canal;
    - se a amostragem é simultânea ou multiplexada, e o atraso entre canais;
    - a resolução;
    - a origem e a incerteza do relógio;
    - a marca "sintético".
  - A especificação em `docs/shan-format.md`, uma descrição Kaitai Struct (`.ksy`, gratuita) e vetores de teste.
  - A leitura das versões 2 a 9 continua.
- **Pronto quando.** O C e o Python leem e escrevem a v10 com os mesmos vetores de teste.

**AQ-04 — O ADC novo (AD7606C)** · P3 · G · placa nova
- **Por quê.** O ADS8688 não atende: o passa-baixa interno é de 2ª ordem. O `sh_placa/perfil_do_adc.py` já descreve
  o AD7606C-16 e o AD7606C-18 como `no_firmware`.
- **Como.**
  - O driver da PRU para a interface do AD7606C.
  - A Capturar lê o perfil.
  - O simulador ganha o perfil.
  - A amostragem simultânea simplifica o CIE-03.
- **Pronto quando.** Uma captura de 1 h na placa nova sem perder amostra (como a F4.7).

**AQ-05 — Os roteiros de coleta em Python** · P2 · G
- **Por quê.** `coleta/sonda.sh` (2 495 linhas) e `campanha.sh` (1 093) guardam lógica complexa em bash: estado,
  repetições e contas. É difícil de testar, e o shellcheck só pega a forma.
- **Como.**
  - A lógica vai para o agente (Python só com a biblioteca padrão, já na placa) como rotinas com testes de host.
  - O bash fica como entrada fina: os comandos do roteiro (`coletar.sh sonda …`) não mudam.
  - Isso abre o caminho para as rotinas como formulários nativos, com as pausas da bancada em diálogos (AQ-13 do
    `gui-plan.md`).
- **Pronto quando.** Cada modo do `coletar.sh` com a mesma saída de antes, conferida em captura simulada.

**AQ-06 — Os itens abertos do firmware** · P2/P3 · P cada · placa
- **Como.** As propostas como estão em `improvement-proposals.md`:
  - **F4:** o `SAMPLES_PER_BUFFER` vindo do ARM;
  - **F6:** o bloco parcial no fim;
  - **F8:** o canal no SDO;
  - **F9:** o transitório descartado na PRU;
  - **F17:** a pasta da placa só com o que roda;
  - **F13:** a estabilidade em 1 h no padrão.
- **Pronto quando.** Cada uma marcada lá com a data e o commit.

**AQ-07 — O relógio da placa** · P2 · P
- **Por quê.** A placa não tem bateria no relógio e volta atrasada depois de desligada.
- **Como.** O aplicativo acerta a hora a cada conexão (o "Acertar…" já existe, mas é manual) e grava no cabeçalho a
  origem da hora e o desvio medido na conexão (AQ-03).
- **Pronto quando.** Uma captura feita depois de um boot sem rede tem a hora certa e o desvio no cabeçalho.

**AQ-08 — A placa reproduzível** · P3 · M
- **Como.** O diagnóstico ganha a conferência do provisionamento: os pacotes, os overlays, os pinos e as versões
  esperados contra os encontrados, com o "consertar" de cada um. É opcional ter um script documentado que gera a
  imagem do cartão.
- **Pronto quando.** Uma placa recém-gravada fica pronta só pelo aplicativo.

**AQ-09 — A PCB nova no KiCad** · P2 · M · decisão do dono
- **Por quê.** O projeto da placa está no Altium (`hardware/DAQ_Module`). O KiCad é gratuito e aberto, com arquivos
  de texto que dão diff no Git.
- **Como.** A revisão nova no KiCad, com o AD7606C (AQ-04), o filtro anti-aliasing externo (H3), os pontos de teste
  (H2), a alimentação pelo USB (H4) e o isolador conferido contra o BOM (H1). O custo de fabricação fica fora deste
  plano.
- **Pronto quando.** O projeto no repositório com o ERC e o DRC limpos.

**AQ-10 — Os assistentes de calibração** · P2 · M · bancada
- **Por quê.** O relatório final quer um perfil de tensão e um de corrente até 200 kHz, os melhores possíveis
  (ES-08).
- **Como.** Um assistente que guia a coleta (os passos e as pausas), gera o perfil, mostra o erro com a separação de
  dados (hold-out) e compara com o perfil anterior.
- **Pronto quando.** Os dois perfis finais gerados pelo assistente.

**AQ-11 — O teste com a placa de verdade, noturno** · P3 · M · decisão do dono
- **Como.** Um runner próprio, gratuito, no computador do laboratório, com a BeagleBone e um gerador de sinais: uma
  captura curta toda noite e a conferência do resultado. Por segurança, só em `schedule` e em push na `main`,
  **nunca em PR de fork**.
- **Pronto quando.** Um mês de rodadas registradas.

### 3.9 DOC — Documentação e comunidade

**DOC-01 — O planejamento num lugar só** · P1 · P
- **Como.**
  - Este arquivo é o roteiro.
  - Os planos antigos ganham no topo o aviso "histórico: o que ficou aberto está em `docs/master-plan.md`, seção 9".
  - O `gui-progress.md` (3 987 linhas) vai para `docs/history/` com o mesmo aviso.
  - As decisões passam a ser ADRs curtos em `docs/adr/`: o PySide6 e não o PyQt6, o PyQtGraph, a licença, o formato
    SHAN, os identificadores em português, a janela pronta antes de aparecer.
- **Pronto quando.** Nenhum documento de planejamento ativo além deste; os ADRs das decisões já tomadas escritos.
- **Feito em 05/12/2026** (`73db1da`).

**DOC-02 — O site da documentação** · P2 · M
- **Como.**
  - O MkDocs Material (gratuito), com o `mkdocstrings` para a referência da `api` e o `mkdocs-static-i18n` para o
    português e o inglês.
  - O site vai para o GitHub Pages sob `/manual/`, no mesmo workflow que publica o repositório apt: a árvore do apt
    precisa ser preservada.
  - O guia (`gui-guide.md`) vira a seção principal.
- **Pronto quando.** O site no ar, construído pela CI a cada release.
- **Feito em 11/12/2026.** `manual/montar.py`: o guia numa página por seção nas duas línguas, a referência da `api`, as receitas e os
  documentos de `docs/`, com a busca. O MkDocs roda com `--strict`, e um job da CI o constrói a cada push. O `apt.yml` publica o
  site ao lado do repositório apt na release. O Material deixa de ter suporte em 05/2027; o sucessor, o Zensical, lê o mesmo
  `mkdocs.yml`.

**DOC-03 — Os tutoriais e o livro de receitas** · P2 · M
- **Como.** Notebooks executados na CI (gratuito), por exemplo:
  - "a primeira medição em 10 minutos";
  - "comparar antes e depois de um filtro";
  - "o relatório da 61000-4-30";
  - "validar um método novo com o gerador";
  - "do projeto ao artigo".

  GIFs curtos gravados pelo script de fotos (QLD-06) com o `ffmpeg`.
- **Pronto quando.** Cinco receitas no site, todas executadas pela CI.
- **Feito em 11/12/2026.** As cinco receitas em `examples/recipes/`, como programas com células (rodam sozinhas, no VS Code e no Jupyter).
  O `manual/executar.py` as roda na CI e grava a página e o notebook com as saídas. A da validação mostra dois erros que se
  cancelam num nível de ruído, o que uma medição só não revelaria. Os GIFs ficam para depois das fotos do DOC-05.

**DOC-04 — A arquitetura em diagramas** · P3 · P
- **Como.** Os diagramas C4 em Mermaid (o GitHub os desenha) em `software-architecture.md`: o contexto, os
  contêineres (a placa, o agente, o motor, a interface) e os componentes da interface. O diagrama ARM ↔ PRU ↔ ADC
  (R5).
- **Pronto quando.** Os três níveis no documento.
- **Feito em 11/12/2026.** Os três níveis do C4 e a sequência ARM ↔ PRU ↔ ADC, em Mermaid, na seção 1.1 do `software-architecture.md`.

**DOC-05 — As fotos do README a cada versão** · P2 · P
- **Como.** O QLD-06 gera `docs/images/readme/aplicativo-{claro,escuro}.webp` na release, com a versão no rodapé
  conferida por teste.
- **Pronto quando.** A foto do README mostra a versão atual.
- **Feito em 17/12/2026.** O dono escolheu a cena: o tempo em cima, com três ciclos da tensão do exemplo, e o espectro
  de Welch da captura inteira embaixo, sem o painel de baixo, em 1600 × 960, nos temas claro e escuro.
  `scripts/ci.sh readme` (o `scripts/fotografar.py readme`) a refaz e grava a versão do rodapé na tag Software do EXIF;
  `tests/test_comunidade.py` cobra que seja a do `pyproject.toml`, e o passo entrou no `empacotamento/LANCAR.md`.

**DOC-06 — Os arquivos de comunidade** · P2 · P
- **Como.**
  - O `CONTRIBUTING.md`: como rodar o `ci.sh`, as regras de arquitetura, o estilo dos commits e a definição de
    pronto.
  - O `SECURITY.md`: como relatar.
  - Os modelos de issue: o defeito, com o `.zip` do "Relatar um problema", e o pedido de função.
  - O modelo de PR, com a definição de pronto.
  - O `CODE_OF_CONDUCT.md` (Contributor Covenant).
- **Pronto quando.** Os arquivos no repositório; o GitHub mostra o "community profile" completo.
- **Feito em 11/12/2026.** O `CONTRIBUTING.md` (com a autorização para as licenças comerciais, que a D1 pede), o `SECURITY.md`,
  o `CODE_OF_CONDUCT.md` (o Contributor Covenant 2.1, por referência), os modelos de issue (defeito, função nova e licença
  comercial) e o do pull request.

**DOC-07 — O CHANGELOG gerado** · P2 · P
- **Como.** Um `CHANGELOG.md` (formato Keep a Changelog) gerado de `recursos/novidades.md`, que continua a fonte
  única, por script e conferido por teste. A release segue com só a versão nova.
- **Pronto quando.** O teste confere que o CHANGELOG está em dia.
- **Feito em 11/12/2026.** `empacotamento/changelog.py` gera o `CHANGELOG.md` de 11 versões (da v1.1.0 em diante) e, com
  `--conferir`, só confere; `tests/test_comunidade.py` cobra.

**DOC-08 — A especificação do formato** · P2 · P
- **Como.** O `docs/shan-format.md` sai da tabela do EST-05 e do AQ-03, com o `.ksy` e os vetores de teste.
- **Pronto quando.** Um leitor independente (o Kaitai) lê os vetores.
- **Feito em 11/12/2026.** `empacotamento/formato.py` gera o `docs/shan-format.md` e o `docs/shan.ksy` da tabela do motor, e um teste cobra que
  estejam em dia. O leitor que o Kaitai gera lê os nove vetores (`docs/shan-vectors/`, um por versão) e acha os valores.

**DOC-09 — A publicação científica** · P2 · P · decisão do dono
- **Como.**
  - O DOI do software pelo Zenodo (CIE-11), gratuito, com qualquer licença.
  - A **JOSS é gratuita, mas exige licença aprovada pela OSI**: com a PolyForm Noncommercial, a submissão é recusada
    de saída (seção 6, D1).
  - O SoftwareX e o HardwareX cobram a publicação (APC).
  - O caminho gratuito é o artigo do trabalho num congresso ou periódico da área (a inscrição é custo do projeto de
    pesquisa, não deste plano).
- **Pronto quando.** O DOI no `CITATION.cff`.

### 3.10 DIS — Distribuição

**DIS-01 — A Microsoft Store** · P2 · M · decisão do dono
- **Por quê.** Desde 09/2025, o cadastro de desenvolvedor pessoa física é gratuito. O MSIX distribuído pela loja é
  assinado pela Microsoft e não mostra o aviso do SmartScreen. É o único caminho gratuito para a assinatura no
  Windows.
- **Como.**
  - O MSIX a partir da pasta do PyInstaller (o `makeappx` ou o MSIX Packaging Tool, gratuitos).
  - A página na loja.
  - O instalador direto continua na release.
  - A verificação de identidade (documento e selfie) é do dono.
- **Pronto quando.** O aplicativo na loja; o guia com o link.
- **Feito em 11/12/2026.** O pacote, e não a página: o `empacotamento/msix.py` monta o MSIX da pasta do PyInstaller, e a CI dos instaladores o
  assina com um certificado dela, instala, abre, confere por dentro e remove. Instalado pela loja, o aplicativo deixa a
  atualização com ela. O cadastro, a identidade e o envio são do dono: `empacotamento/LOJA.md` (e o `docs/privacy.md`, que a loja
  pede).

**DIS-02 — O winget** · P2 · P
- **Como.** O manifesto no `microsoft/winget-pkgs` (gratuito), apontando para a release do GitHub, atualizado por um
  workflow a cada versão.
- **Pronto quando.** `winget install SH-Analyzer` funciona.
- **Feito em 11/12/2026.** O `empacotamento/winget.py` (conferido pelo esquema oficial 1.10.0) e o `winget.yml`: a cada release publicada, o
  manifesto é validado e o aplicativo é instalado e removido pelo winget. O envio ao `winget-pkgs` pede o aceite do contrato da
  Microsoft pelo dono.

**DIS-03 — O Linux** · P3 · P
- **Como.**
  - O apt e o AppImage já existem.
  - O AppImage ganha a informação de atualização (zsync, gratuita).
  - O **Flathub** aceita licença não livre que permita redistribuir; as regras de origem do conteúdo mudaram em 05/2026 e em
    10/2026 (ver o "Feito").
- **Pronto quando.** O AppImage se atualiza sozinho.
- **Feito em 11/12/2026.** O AppImage se atualiza sozinho: o **Atualizar agora** baixa o novo ao lado, confere a soma, troca um pelo outro de
  uma vez quando o aplicativo fecha e o abre. Ele também leva a informação do zsync, para o AppImageUpdate e o Gear Lever. O
  Flathub fica para o dono decidir: a regra de 10/2026 troca a recusa por uma declaração, e pede que o manifesto e o envio sejam
  escritos por uma pessoa.

**DIS-04 — O macOS** · P3 · P
- **Como.**
  - A notarização exige o programa pago da Apple: fica fora.
  - O Homebrew desativou os casks que falham no Gatekeeper (o plano era 09/2026): também fora.
  - O `.dmg` continua, com o guia explicando o "Abrir mesmo assim" (Ajustes → Privacidade e Segurança).
- **Pronto quando.** O guia com as fotos do passo a passo.
- **Feito em 11/12/2026.** O guia e o README já explicam o **Abrir Mesmo Assim** em cada macOS. As fotos do passo a passo pedem um Mac.

**DIS-05 — A assinatura gratuita no Windows, fora da loja** · registro da conclusão
- A **SignPath Foundation** é gratuita, mas exige licença aprovada pela OSI e sem licenciamento comercial duplo. A
  PolyForm Noncommercial não entra.
- O Azure Artifact Signing é pago e, para pessoa física, só nos EUA e no Canadá.
- O certificado OV custa caro.

Fora da loja, o que resta é a procedência (QLD-11) e a reputação do SmartScreen com o tempo.

**DIS-06 — O relato de falha sem servidor** · P3 · P
- **Como.** O "Relatar um problema" (que gera o `.zip`) ganha o "Abrir uma issue": o GitHub já preenchido com o
  título, a versão e o sistema, sem dado pessoal. O usuário anexa o `.zip` à mão. Sem telemetria.
- **Pronto quando.** A issue abre com o modelo do DOC-06.
- **Feito em 11/12/2026.** A mensagem do relato gravado e a página Sobre abrem a issue pelo modelo `defeito.yml`, com a versão e o sistema
  (`servicos/relato.py`). Mais nada vai no endereço, e um teste confere.

### 3.11 DAD — Editar e exportar os dados

Pedido do dono em 10/12/2026: de uma captura de 1 h, ficar só com os 10 s que interessam, e poder exportar já filtrado.
**A regra que vale para os três itens:** nenhuma edição muda o arquivo original. Cada uma grava uma captura nova, com o
que foi feito escrito nela (a origem, o CRC dela, o intervalo e a operação), e o projeto passa a apontar para a nova.

**DAD-01 — Recortar e ficar só com o trecho** · P1 · M
- **Feito em 10/12/2026** (`a1d6420`). `supraharmonicos/recorte.py` copia os códigos em blocos de ciclos inteiros
  de canais, refaz o cabeçalho (a contagem, a hora do fim, o CRC e o sinal de cada canal no trecho), relê e confere antes
  de dar o nome final. A origem e o trecho vão na reserva da v9 (do byte 2048 ao 4095, em JSON); até a v8, na descrição.
  Uma captura com cabeçalho sai em `.bin`; a legada, a em `.csv` e a em `.h5`, em `.h5`. O instante do início gravado pela
  placa fica (o inspetor soma o começo do trecho), e os contadores da PRU são os da captura inteira, o que o inspetor diz.
  Medido: 10 s de 1 h sintética a 400 kS/s em menos de 1 s e com menos de 200 MB (`test_recorte.py --desempenho`).
  **A decisão das vistas com duas capturas:** o tempo da vista fica, e quem anda é o traço (o deslocamento dele), porque
  mover a vista tiraria a outra captura do lugar.
- **O recorte no gráfico (10/12/2026, pedido de uso).** O botão **Editar os dados** (E) da vista de tempo
  (`areas/analise/edicao_dos_dados.py`) liga a seleção sobre os traços (`graficos/selecao_de_trecho.py`): arrastar desenha
  o trecho, as bordas se puxam, e o tempo de cada lado se digita em segundos ou na hora do relógio da placa
  (`componentes/relogio.py`). O Recortar não pergunta nada: o gráfico desliza até o trecho, e a captura nova entra com as
  pirâmides e os traços transformados já prontos, num quadro só (`servicos/materializar.py`: `preparar` e `adotar`). O
  Desfazer volta à janela de antes. O diálogo ficou como as opções (o arquivo e a lixeira). Medido: 8 traços sobrepostos a
  1 900 px, a seleção arrastada a 15,6 ms por quadro (p95 21 ms; antes de pintar só por onde a borda passou, 24 e 32).
- **Por quê.** Uma hora a 400 kS/s são 1,44 G amostras (2,9 GB); 10 s são 8 MB. O `.shproj` guarda só o caminho da
  captura, então o peso está no arquivo apontado: a pirâmide, as materializações e a cópia para outro computador são
  sempre do arquivo inteiro. Hoje o trecho sai pelo Exportar dados, mas o projeto continua na captura grande.
- **Como.**
  - **O gesto:** na vista de tempo, com a região escolhida (os cursores C1 e C2, a janela visível ou dois tempos
    digitados), **Recortar neste trecho…** no menu de contexto, na barra (no Mais) e na paleta. O diálogo mostra o antes
    e o depois (a duração, as amostras, os MB) e o nome do arquivo novo.
  - **Sem perda:** os códigos do ADC copiados bit a bit, em blocos (a memória não depende do tamanho), com todos os
    canais e o corte no começo de um ciclo de canais. O `--export-hdf5` do motor já grava os códigos de um intervalo com
    o cabeçalho; a conferir antes: o que o leitor faz com o instante do início e com o número de amostras do cabeçalho
    bruto. A hora do trecho é a da captura mais o começo dele.
  - **No projeto:** a captura nova toma o lugar da antiga, com as vistas, as receitas, os cursores e as anotações
    andados para o tempo novo (o que cai fora do trecho é listado antes). Um comando da pilha: o Desfazer volta à
    captura inteira.
  - **O original:** fica onde está. **Mandar o original para a lixeira** é uma ação à parte, desmarcada, só depois de
    a captura nova ser relida e conferida, e recusada se outra fonte do projeto o usa.
- **Pronto quando.** Os códigos do recorte iguais aos do intervalo no original, em todas as versões do cabeçalho e com
  1 a 8 canais; a FFT do recorte igual à da mesma região no original; 10 s de 1 h sintética em menos de 1 s e com menos
  de 200 MB de pico; salvar, fechar e reabrir o projeto sem o original na máquina; o SHA-256 do original não muda.

**DAD-02 — As outras edições** · P2 · G · depois do DAD-01
- **Feito em 10/12/2026.** As seis edições, cada uma num passo de desfazer, com o original intacto (o SHA-256 dele é
  conferido nos testes) e contra a conta direta no NumPy:
  - **Os canais e a taxa** entram no diálogo do recorte, que também vale para a captura inteira. A decimação
    (`supraharmonicos/decimacao.py`) é um FIR de Kaiser: plano (±0,001 dB) até 80 % da nova metade da taxa e 100 dB abaixo
    dela em diante, a 46 a 88 M códigos por segundo (fator 2 a 10). A faixa útil vai escrita no diálogo e no arquivo, e o
    atraso entre os canais que ficam é guardado, para a fase não mudar.
  - **Tirar** e **dividir** (nas bordas do trecho, ou no ponto do clique direito) põem as partes no lugar da captura, cada
    uma na hora dela: o tempo da vista não anda, e as pontas nunca são coladas. **Um arquivo por região** das anotações.
  - **Corrigir os dados** (o título, a descrição e, por canal, a grandeza, a sonda e o ganho) grava uma cópia com as mesmas
    amostras e os valores de antes na edição. O **nome do canal** ficou de fora: o arquivo do `ler_adc` não tem onde
    guardá-lo, e o do traço já se muda no projeto.
  - **Os trechos ruins** (`supraharmonicos/trechos_ruins.py`) são marcas no projeto. O Welch, o espectrograma, as bandas,
    a qualidade, os eventos e as estatísticas os pulam; as contas de um segmento só usam a maior parte boa e avisam.
  - Não serve para todas as capturas: um `.bin` até a v8 com mais de um canal, reduzido, sai em `.h5`, porque o cabeçalho
    dele não tem onde guardar a edição.
- **Como.** Na ordem do uso provável, cada uma com a mesma regra (a captura nova, o original intacto, o Desfazer):
  - **Vários recortes de uma vez:** um arquivo por região marcada nas anotações (os eventos de uma campanha).
  - **Dividir no cursor** e **tirar um trecho do meio:** saem duas capturas, cada uma com a hora dela. As pontas nunca
    são coladas: a emenda quebra a fase e inventa supraharmônicos.
  - **Só alguns canais:** tirar os que não interessam.
  - **Reduzir a taxa:** a decimação com o filtro antialias, com a faixa útil que sobra escrita no diálogo e no arquivo.
  - **Marcar um trecho como ruim** (um conector solto, uma saturação): as contas e as estatísticas pulam o trecho, e o
    gráfico o mostra sombreado.
  - **Corrigir os dados sobre a captura:** o título, a descrição, o nome, a grandeza, a sonda e o ganho de cada canal,
    com o valor de antes guardado. As amostras não mudam.
- **O que não entra:** mudar o valor de uma amostra à mão ou interpolar por cima de um defeito. O arquivo deixaria de
  ser uma medida.
- **Pronto quando.** Cada edição com o teste contra uma conta direta no NumPy e com o Desfazer; a decimação com a
  rejeição medida acima da nova metade da taxa.

**DAD-03 — Exportar com o filtro aplicado** · P1 · P
- **Feito em 10/12/2026** (`0de205c`). Sai o original; "Aplicar as transformações dos traços" e "Filtrar só nesta
  exportação" começam desmarcadas sempre, e o diálogo diz, por extenso, o que cada traço leva. A conta é feita ao gravar,
  em blocos e com a margem da cadeia (`dados/sinal_da_cadeia.py`), e não espera mais a materialização da tela: os números
  são os da tela em `float64`, e o arquivo sai igual com o cache cheio ou vazio. **A Captura sem limite:** o motor grava
  o `.h5` e o COMTRADE em duas passadas (a faixa de cada canal, depois a quantização), e o `/amostras` dos `.h5` passou a
  ser contíguo, aberto por um mapa do arquivo como o `.bin` (o limite de 2 GB na memória fica só para os antigos). Medido:
  1 h a 400 kS/s com um passa-altas, na saída Captura, em 97 s e com 135 MB de pico; reabrir os 2,9 GB leva 2 ms.
- **Por quê.** O Exportar dados já aplica as transformações do traço (o filtro, a integral…), mas como padrão e sem
  dizer quais; e a saída Captura, a que volta ao projeto, para em 40 milhões de valores (100 s de um canal a 400 kS/s).
- **Como.**
  - O padrão passa a ser **os dados originais**. **Aplicar as transformações** é uma opção desmarcada, que lista o que
    cada traço vai levar ("Passa-baixas de 2 kHz, ordem 4"). O diálogo lembra o formato e a região da última vez, e
    nunca esta opção.
  - Sem transformação no traço, um filtro pode ser escolhido só para aquela exportação, sem mudar a vista.
  - O nome do arquivo ganha "filtrado", e os metadados dizem que **os dados originais não estão nele** e como foram
    filtrados (a proveniência já leva a receita).
  - A saída Captura em blocos, sem o limite dos 40 milhões.
  - O filtro começa antes do trecho (a margem da cadeia): as bordas do arquivo não têm o transitório.
- **Pronto quando.** Sem mexer em nada, sai o original; com a opção, cada formato traz os mesmos números da tela; as
  bordas iguais às da captura inteira filtrada; 1 h filtrada com a memória constante.

---

## 4. O roteiro em ondas

As ondas vão do que não muda o comportamento para o que muda. Cada uma termina numa versão (sempre com três números)
e só sai com a CI inteira verde e o critério dela cumprido. A numeração (decidida pelo dono em 10/12/2026): depois da
v1.4.0, cada lançamento sobe só o último número (v1.4.1, v1.4.2, v1.4.3...), e as ondas deste plano ficam todas na
v1.4.x. A v1.5.0 só sai com uma mudança grande no aplicativo, e quem decide é o dono. O 1 da frente só muda com uma
quebra de compatibilidade de verdade (o formato da captura ou a `api`), e nenhuma onda planeja uma. As ondas 1 e 2
saíram pela regra anterior (a onda fechava numa `1.N.5`).

| Onda | Itens | Versão | Critério para sair |
|---|---|---|---|
| **0. A fundação** | DOC-01, QLD-01, QLD-02 (o motor), QLD-08, QLD-10, QLD-11, UX-01, VIS-01, DES-01 (a linha de base), AQ-01 (no host; a placa valida depois), UX-03 (marcar com o dono) | v1.1.5 | As catracas na CI; o inglês sem texto em português; o cartão fora dos dados; os benchmarks com histórico |
| **1. O movimento e o visual** | MOV-01 a MOV-07, MOV-11, VIS-02 a VIS-06, VIS-08, VIS-12, UX-02 | v1.2.5 | As fotos da regressão visual aprovadas pelo dono; o MOV-11 verde; nenhum benchmark pior |
| **2. A estrutura** | EST-01 a EST-05, EST-09, QLD-03 (se decidido), QLD-04, QLD-06, QLD-07, AQ-02 | v1.3.5 | Nenhuma mudança visível; nenhum benchmark pior; a catraca de complexidade abaixo de 90; a interface nos três sistemas |
| **3. O desempenho e a edição dos dados** | DES-02, DAD-01, DAD-03 (estes três saem na v1.4.0), DES-03 a DES-08, DES-10, DAD-02, MOV-04, VIS-07, VIS-09, VIS-10 | v1.4.1 | As metas da seção 5 para a partida, a memória e o instalador; um recorte de 10 s de 1 h em menos de 1 s, sem perda |
| **4. A ciência** | CIE-12, CIE-02, CIE-01, CIE-07, CIE-04, CIE-05, CIE-06, CIE-11, UX-04, UX-05 | v1.4.2 | Cada método validado contra a referência; o relatório de validação publicado |
| **5. A plataforma** | EST-03 (se não saiu antes), EST-06, EST-07, EST-08, CIE-09, CIE-10, CIE-13, DOC-02 a DOC-09, DIS-01 a DIS-04, DIS-06, MOV-08 a MOV-10, VIS-11, UX-06, UX-07, QLD-05 | v1.4.3 em diante | O site, a loja, as extensões; o pyright da interface < 300 |
| **6. O ADC novo** | AQ-03, AQ-04, AQ-09, CIE-03, AQ-05, AQ-06, AQ-07, AQ-08, AQ-10, AQ-11 | a seguinte | Quando a placa nova existir; 1 h sem perder amostra |

Os itens que precisam da placa ou da bancada (AQ-01 na validação, AQ-06, DES-09, CIE-03, CIE-12, AQ-10) entram
quando o dono for ao laboratório, sem travar a onda: o código pronto espera a validação marcada no item.

---

## 5. As metas mensuráveis

| Medida | Hoje (05/12/2026) | Alvo | Onda |
|---|---|---|---|
| Montar as áreas antes de a janela aparecer (quente, sem tela) | 2,26 s | < 0,5 s | 3 |
| Importar a interface | 1,4 a 1,5 s | < 1,0 s | 3 |
| Widgets na partida | 4 288 | < 2 500 | 3 |
| Trocar o tema | 0,23 a 0,26 s | ≤ 0,25 s (mantida) | — |
| Memória de pico das bandas de 1 h a 400 kS/s | não cabe (float64 inteiro) | < 1 GB | 3 |
| Quadro na interação (p95, todas as vistas) | medido só no espectro | < 16 ms | 3 |
| Instalador do Linux | 384 MB (hoje, 276) | < 300 MB | 3 |
| Funções com complexidade > 10 | 133 | < 90 (onda 2), < 40 (onda 5) | 2, 5 |
| Pior complexidade | 46 | ≤ 20 | 0, 2 |
| `janela.py` | 1 814 linhas, 110 métodos | < 500 linhas | 2 |
| Erros do pyright | motor 162, `sh_placa` 65, interface 1 448 | 0, 0, < 300 | 0, 2, 5 |
| Cobertura | 93,7 / 91,0 / 90,7 % | nenhuma cai; o motor ≥ 95 % | contínuo |
| Testes instáveis conhecidos | ≥ 1 | 0 fora da quarentena | 0 |
| Textos sem tradução no inglês | 8 achados | 0 (teste) | 0 |
| Lugares com animação | 1 (o toast) | 10, todos desligados no "reduzir movimento" | 1 |
| Nota SUS do teste com pesquisadores | não medida | ≥ 80 | 1 |
| Tempo da suíte com a cobertura (8 threads) | 6 min 40 s | < 7 min mesmo com os testes novos | contínuo |

**O que a Onda 3 alcançou (v1.4.1, 10/12/2026), contra a v1.4.0 nos benchmarks (DES-01):**

- **A partida:** montar as áreas leva 0,20 s (eram 1,55 s), com 2 384 widgets, e importar a interface, 0,63 s. O que foi
  para o primeiro uso custa pouco lá: a primeira figura leva 0,1 s a mais.
- **A memória:** as bandas de 1 h cabem em 0,5 GB, e quatro capturas de 10 min abertas, em 0,4 GB.
- **Os quadros:** todas as vistas abaixo de 16 ms no p95, e os painéis deslizam a 0,6 ms por quadro.
- **As contas:** a pirâmide, 2,4 vezes mais rápida; a qualidade, 1,8 vez; o Welch, o espectrograma e as bandas, iguais.
- **O instalador:** 276 MB. Trocar o tema: 0,09 s; trocar de área: 0,02 s.

**O que a Onda 4 alcançou (v1.4.2, 11/12/2026):**

- **A incerteza** em cada número (CIE-02), conferida por um Monte Carlo independente, e o **relatório de validação** publicado
  (CIE-12), com o comando que o refaz.
- **Os métodos:** os tons por quatro caminhos, o multitaper e o zoom (CIE-04); a crista da frequência de chaveamento (CIE-05); a
  estatística de campanhas (CIE-06); o gerador de sinais (CIE-07); e a pasta para publicar os dados (CIE-11).
- **Um erro achado por medir:** a fundamental de uma captura de 1 s errava até 7 mHz, pelas bordas do filtro; agora, 0,004 mHz.
- **A interface:** o desfazer conferido em todas as ações (UX-04), e cada controle com nome para o leitor de tela (UX-05).
- **A velocidade:** nenhuma conta mais lenta que na v1.4.1; importar o motor custa 6 ms a mais (156 ms), e a interface, 24 ms a
  mais (0,85 s).
- **À espera do dono:**
  - o texto das normas (CIE-01: [`norm-parameters.md`](norm-parameters.md));
  - a comparação com o osciloscópio (CIE-12) e a incerteza das sondas (CIE-02);
  - uma captura de um inversor com a carga variando (CIE-05);
  - o DOI do programa pelo Zenodo (CIE-11);
  - a escuta com o Orca e o NVDA (UX-05).

---

## 6. As decisões do dono do projeto

**D1 — A licença.** A PolyForm Noncommercial 1.0.0 protege o uso comercial, mas fecha três portas gratuitas:

- a JOSS;
- a SignPath (a assinatura gratuita no Windows);
- possivelmente o Flathub.

As opções:

- **(a) Manter.** É a recomendação, se o controle do uso comercial importa mais. As portas fechadas têm saídas: a
  Microsoft Store, o Zenodo e o AppImage.
- **(b) Voltar a uma licença aberta** (MIT, como até a v0.9.1, ou GPL-3.0, compatível com a LGPL do PySide6). Isso
  abre a JOSS e a SignPath e permite o uso comercial por terceiros.
- **(c) Licença dupla.** A SignPath a recusa.

**D2 — O leiaute `src/` (EST-08).** Decidido em 11/12/2026: sim, e feito na onda 5.

**D3 — A formatação automática (QLD-03).** A recomendação é sim, num commit só com o `.git-blame-ignore-revs`.

**D4 — A Microsoft Store (DIS-01).** Pede a verificação de identidade pessoal na Microsoft.

**D5 — O ADC novo e a PCB no KiCad (AQ-04, AQ-09).** As duas recomendações de ADC continuam abertas (o relatório
final). A recomendação é o KiCad para a revisão nova.

**D6 — As dependências novas.**

- A recomendação é sim para as de desenvolvimento: o Hypothesis e o mutmut.
- Sim como extras opcionais: o pyarrow e o npTDMS, fora do instalador.
- Não para o Numba e o Cython, por enquanto: pesam no instalador, e o NumPy vetorizado basta. Reavaliar com o
  DES-01.

**D7 — O console Python (CIE-09) e as extensões (EST-07).** Os dois rodam código com as permissões do usuário. A
recomendação: o console ligado, porque o usuário digita o que roda; as extensões desligadas por padrão, com o aviso.

**D8 — O teste com a placa noturno (AQ-11).** Um computador do laboratório ligado à noite, com um runner próprio.

**D9 — A telemetria.** A recomendação é nenhuma (a privacidade dos dados de pesquisa); as prioridades saem do teste
com pesquisadores.

**D10 — O sudo sem senha na placa** (a decisão em aberto 3 do `gui-plan.md`), o Samba, o IP fixo e o overlay
próprio. A recomendação:

- o overlay próprio, sim;
- o Samba, não (o SFTP do aplicativo já cobre, e o Samba abre mais uma porta);
- o IP fixo, só se o laboratório pedir;
- o sudo sem senha, só para os comandos do firmware, numa regra estreita.

---

## 7. O que não fazer

| Ideia | Por que não |
|---|---|
| Reescrever a interface em tecnologia web (Electron, Tauri) ou trocar o Qt | O desempenho dos gráficos foi decidido por benchmarks (`gui-plan.md`, seção 6); seria recomeçar do zero |
| Trocar o PyQtGraph pelo VisPy ou por outro motor | Mesma razão; o remendo do downsample sai sozinho |
| Traduzir os identificadores para o inglês | Quebraria os comandos do roteiro, os scripts da placa e os perfis gravados |
| Juntar os três pacotes num namespace só (`sh_analyzer.motor`, …) | Quebra os notebooks e os pacotes reproduzíveis por pouco ganho; o EST-08 basta |
| A janela sem moldura com a barra de título própria | O encaixe nas bordas do Windows e o Wayland quebram; o minimalismo vem do conteúdo |
| Animar curvas, números, o zoom pela roda, o pan ou o arrasto | Esconde a resposta e muda o valor lido; contra a ciência |
| `QGraphicsOpacityEffect` ou `QGraphicsDropShadowEffect` sobre widgets complexos | Quebra o redesenho (a lição da v1.1.4) e custa quadros |
| UPX no instalador | Dispara antivírus e o SmartScreen |
| Telemetria ou servidor próprio | A privacidade dos dados de pesquisa e o custo |
| Numba ou Cython agora | O peso no instalador; o NumPy vetorizado basta até o DES-01 provar o contrário |
| Certificado de assinatura pago, notarização da Apple | O custo (a restrição do projeto) |
| O Dependabot de versões no ecossistema do uv | Reescreve os limites inferiores e quebra a igualdade com os blocos PEP 723 |
| O cask do Homebrew | Desativado para os aplicativos que falham no Gatekeeper |
| Inventar os valores das normas | O limite, a constante de tempo e a faixa vêm da norma conferida, ou ficam "conferir na norma" |
| O qtconsole e o Jupyter dentro do instalador | Puxam o ZeroMQ e o Jupyter; o console leve basta (CIE-09) |

---

## 8. Os prompts de implementação

Cada prompt abaixo é para colar numa sessão nova, na raiz do repositório. Todos assumem as mesmas regras:

> Siga `docs/master-plan.md` (os princípios da seção 2) e `docs/software-architecture.md`.
> - Um commit local por passo, em português, sem rodapé de atribuição nem coautoria.
> - Ao terminar cada item, marque-o no plano com a data e o commit.
> - Rode a interface sempre com `QT_QPA_PLATFORM=offscreen` e o `SH_ANALYZER_CONFIG` numa pasta temporária.
> - Não toque no `.venv` de quem desenvolve.
> - Durante o trabalho, rode só os testes afetados. O `scripts/ci.sh` completo roda uma vez no fim, em segundo plano.
> - Saídas de comando curtas.
> - Nunca invente valores de norma.
> - A release, quando houver, com três números e a lista de `empacotamento/LANCAR.md`.

**Onda 0:**
> Implemente a Onda 0 do `docs/master-plan.md` (seção 4), nesta ordem: DOC-01, QLD-01, QLD-08, UX-01, VIS-01, QLD-10,
> QLD-11, DES-01, QLD-02 (só o motor), AQ-01 (no host e no simulador; deixe a validação na placa marcada para o dono).
> Antes de cada item, releia o item inteiro no plano e confira no código se algo mudou desde 05/12/2026. No fim,
> lance a v1.1.5 se houver correção que o usuário sente.

**Onda 1:**
> Implemente a Onda 1 do `docs/master-plan.md`: o módulo de movimento (MOV-01) primeiro, com os testes do MOV-11, e
> depois MOV-02, MOV-03, MOV-06, MOV-05, MOV-07, VIS-02 a VIS-06, VIS-08, VIS-12 e UX-02. Siga as regras do movimento
> (seção 2.3) à risca: nada de efeito gráfico sobre widgets complexos e nada de animar os dados. A cada item visual,
> fotografe sem tela (a técnica do QLD-06) a 1 280 e a 1 920 px nos dois temas, olhe as fotos e corrija antes de
> seguir. Meça o tempo de quadro das animações. Prepare a v1.2.5.

**Onda 2:**
> Implemente a Onda 2 do `docs/master-plan.md` (a estrutura): EST-01 a EST-05, EST-09, QLD-04, QLD-06, QLD-07 e
> AQ-02. É refatoração: o comportamento não muda, os testes existentes não são editados para passar (só movidos no
> EST-09), e a catraca de complexidade desce a cada passo. Pergunte ao dono sobre o QLD-03 antes de começar.

**Onda 3:**
> Implemente a Onda 3 do `docs/master-plan.md` (o desempenho e a edição dos dados): primeiro o DES-02, o DAD-01 e o
> DAD-03, e lance a v1.4.0 com eles; depois o resto, com o DAD-02. Para cada item de desempenho, registre a medida antes
> no benchmark (DES-01), implemente e registre a medida depois. Cumpra as metas da seção 5 ou explique no plano por que
> não. Nenhuma edição toca no arquivo original.

**Onda 4:**
> Implemente a Onda 4 do `docs/master-plan.md` (a ciência), começando pelo CIE-12 e pelo CIE-02. Para o CIE-01,
> liste primeiro cada parâmetro de norma necessário e peça ao dono o texto da norma: nada de valor tirado da memória.
> Cada método novo precisa de um teste contra uma resposta conhecida e de uma seção no guia.

**Onda 5:**
> Implemente a Onda 5 do `docs/master-plan.md` (a plataforma). Confirme com o dono as decisões D1, D2, D4 e D7 da
> seção 6 antes dos itens que dependem delas. O site, a loja e as extensões saem em versões
> v1.4.x, cada parte quando ficar pronta.

**Onda 6:**
> Com a placa nova disponível, implemente a Onda 6 do `docs/master-plan.md`, começando pelo AQ-03 (o formato) e pelo
> AQ-04 (o driver). Valide cada passo na placa com captura curta antes da longa, sem apagar capturas que você não
> gravou.

---

## 9. O inventário dos itens herdados

O estado foi conferido no código em 05/12/2026. "Feito" quer dizer achado no código ou nas novidades. "Em parte"
quer dizer que há código, mas falta o que o item pedia.

### 9.1 De `docs/improvement-proposals.md`

| Item | Estado | Vai para |
|---|---|---|
| F16 — uma captura por vez | **em parte:** o tempo-limite sem bloco existe (`ler_adc.c:2484`); a trava e a fila, não | AQ-01 |
| S1–S7 — a sonda de corrente, a fase, o perfil absoluto | abertos (bancada) | AQ-10, CIE-03 |
| P1 — a análise por blocos | aberto (`api._sinal_float`) | DES-02 |
| P8 — a potência e a impedância por frequência | **em parte:** a potência IEEE 1459 na vista XY | CIE-03 |
| F4 — o bloco vindo do ARM | **feito** em 05/12/2026 (v1.1.5: o `--amostras-por-bloco`, a fila de gravação) | — |
| F6, F7, F8, F9, F13, F17 | abertos (nenhum commit os cita) | AQ-06 |
| T2 — os testes de host do C | feito | AQ-02 |
| T3 — a cobertura onde está baixa | superado (os três pacotes > 90 %) | QLD-05 |
| R5 — o diagrama ARM ↔ PRU ↔ ADC | aberto | DOC-04 |
| H1–H4 — o hardware | abertos | AQ-09 |

### 9.2 De `docs/gui-plan.md`, seção 16

| Item | Estado | Vai para |
|---|---|---|
| Importar dados de fora (PD-03), o MAT e o COMTRADE | feito (26/11) | — |
| A fonte derivada (TR-08) | feito (a árvore e a janela a tratam) | CIE-05 a usa |
| A figura do Bode como painel | aberto (o Bode só na linha de comando) | EST-04 (um desenhista novo) |
| Exportar o WAV e o COMTRADE | feito (`dados/exportar_dados.py`) | — |
| Os assistentes de calibração (ES-08) | aberto | AQ-10 |
| As rotinas como formulários nativos (AQ-13) | aberto | AQ-05 |
| A cópia no cartão durante a saída contínua | a conferir (não achei o fluxo) | AQ-06 |
| O overlay próprio `SH-ANALYZER-PRU` | **em parte** (o `uenv.py` e a inicialização o citam) | D10 |
| O Samba, o IP fixo, o sudo sem senha | abertos | D10 |
| A assinatura do Windows | aberto | DIS-01, DIS-05 |
| O AppImage | feito (`empacotamento/appimage.py`) | DIS-03 |
| O Flatpak | aberto | DIS-03 |
| Os índices de qualidade mais rápidos | **feito** (de 9 para 40 M/s) | DES-08 |
| A partida mais curta | feito em 26/11 (~1,0 s); **voltou a subir** com a janela pronta de 03/12 | DES-05 |
| A figura do pacote reproduzível que difere sob carga | a conferir | QLD-08 |
| O inglês | feito (v1.1.0), completo na v1.1.5 | UX-01 |
| O teste com três pesquisadores | aberto | UX-03 |
| Os módulos grandes | aberto, **cresceram** (a janela de 1 087 para 1 814 linhas) | EST-01, EST-02 |
| A qualidade do código na CI | **em parte** (o pyright com teto) | QLD-01, QLD-02 |
| As validações na tela, o Windows de verdade, a placa com bancada | abertos (com o dono) | contínuo |
| O ADC novo | aberto | AQ-04 |
| O Parquet | aberto | CIE-10 |

### 9.3 De `docs/gui-melhorias.md`, seção 10

| Item | Estado | Vai para |
|---|---|---|
| A régua (Δt e ΔV sem os cursores) | aberto | VIS-12 (na barra enxuta) e EST-02 (a interação) |
| O espectro do trecho num gesto | aberto | EST-02 |
| O espectrograma ligado ao espectro | aberto | EST-02 |
| O "comparar capturas" guiado | aberto | CIE-13 |
| Os Picos, a Anotação e os cursores nas outras vistas (o resto da B.6) | aberto | EST-02 (o contrato comum) |
| Os minimapas do espectro e da qualidade | aberto | EST-02 |
| A escala própria no XY; selecionar o traço pelo clique | aberto | EST-02 |
| O teto de memória dos caches | aberto | DES-04 |
| A abertura de 1 h medida de novo | aberto | DES-01 |
| A barra do Instrumento em três linhas | aberto | VIS-12 |
| A linha de informação de cada vista | aberto | VIS-06 |
| As anotações próprias da figura | aberto | EST-04 |
| A prévia como imagem no arrasto | aberto (o C.1 não mostrou espera) | DES-06 decide |
| O contraste no alto contraste | aberto | VIS-11 |
| Os ícones revistos juntos | feito | VIS-07 |
| O `test_o_pacote_reproduzivel_pela_janela` instável | aberto | QLD-08 |

### 9.4 De `docs/gui-plano-v1.1.md`

O D.2 (os assistentes de calibração, as rotinas como formulários, a cópia no cartão, o overlay, o Samba e o IP fixo)
está na 9.2; a P2 e a P3 da G, na 9.3; a sessão num Windows de verdade (o F.2), em "as validações na tela".

---

## 10. As fontes

- Khokhlov et al., "Comparison of measurement methods for the frequency range 2–150 kHz (supraharmonics) based on the
  present standards framework", *IEEE Access*, 2020 — https://doaj.org/article/7c98dc10b3cc4e8581781641207544fa
- Ritzmann et al., "Comparison of Measurement Methods for 2–150-kHz Conducted Emissions in Power Networks",
  *IEEE Transactions on Instrumentation and Measurement*, vol. 70, 2021 —
  https://fis.tu-dresden.de/portal/en/publications/comparison-of-measurement-methods-for-2150khz-conducted-emissions-in-power-networks(7d568aa5-36cf-4477-abce-a3bcefeab32f).html
- IEEE Denmark EMC, "Measurement methods for 2–150 kHz" (palestra) —
  https://r8.ieee.org/denmark-emcs/wp-content/uploads/sites/107/Measurement-methods-for-2-150-kHz.pdf
- Microsoft, cadastro gratuito para pessoa física na Microsoft Store (09/2025) —
  https://blogs.windows.com/windowsdeveloper/2025/09/10/free-developer-registration-for-individual-developers-on-microsoft-store/
- Microsoft, as opções de assinatura de código —
  https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options
- Homebrew 5.0.0 (os casks que falham no Gatekeeper) — https://brew.sh/2025/11/12/homebrew-5.0.0 e
  https://brew.sh/2026/06/11/homebrew-6.0.0/
- JOSS, os requisitos de submissão (licença OSI) — https://joss.readthedocs.io/en/latest/submitting.html
- SignPath Foundation, os termos (licença OSI, sem licença comercial dupla) — https://signpath.org/terms
- Flathub, os requisitos — https://docs.flathub.org/docs/for-app-authors/requirements ; a política de IA generativa
  (05/2026), noticiada em https://www.gamingonlinux.com/2026/05/flathub-moves-to-ban-nearly-all-apps-and-submissions-made-with-generative-ai/
- uv e Dependabot — https://docs.astral.sh/uv/guides/integration/dependabot/ ; o limite inferior reescrito:
  https://dev.classmethod.jp/en/articles/dependabot-uv-versioning-pitfall/
- pqopen-lib (biblioteca Python de qualidade de energia, MIT; IEC 61000-4-7 e 4-30, sem supraharmônicos nem PQDIF
  achados) — https://pypi.org/project/pqopen-lib/
