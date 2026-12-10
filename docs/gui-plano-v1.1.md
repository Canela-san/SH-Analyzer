# O plano da v1.1 (02/12/2026)

> **Histórico (05/12/2026).** Este documento não é mais atualizado: o roteiro é o [`docs/master-plan.md`](master-plan.md), e o que ficou aberto aqui está na seção 9 dele.

O plano do pedido de 02/12: o bug visual dos gráficos, a revisão dos cabeçalhos das vistas (o espectro primeiro, com a
grade), as Figuras mais fluidas, as propostas que faltam e uma lista nova. Cada fase diz o que muda, como e quando está
pronta.

**O estado (03/12):** as fases A, B, C, D.1, E, F (menos a sessão numa máquina Windows) e H estão feitas, e da G, a
P1; a v1.1.0 saiu em 03/12. Ficam o D.2 (a bancada), o resto da G e a sessão no Windows. As respostas do usuário de
02/12 estão na seção seguinte e já mudaram as fases B, D, F, G e H.

**As regras de sempre:**

- um commit local a cada passo;
- os testes da parte mexida a cada passo, e a CI inteira (`scripts/ci.sh`) no fim de cada fase;
- o push, a tag e a release só quando pedidos.

---

## As respostas de 02/12

- **A grade de leitura (G) nasce desligada** e vale em **todos** os gráficos.
- **O inglês entra**, com a troca de idioma no aplicativo: amplia quem pode usar o programa (seção F).
- **Sem a assinatura paga do Windows,** mas o Windows tem de funcionar por inteiro. O usuário vai instalar o programa
  em computadores Windows para os pesquisadores testarem, e vai dar acesso a uma máquina Windows para testar tudo lá
  (seção F).
- **O Parquet saiu da lista de vez.** Somaria ~100 MB ao instalador, e o HDF5 e o CSV já cobrem.
- **Instalável no Windows, em alguns Linux e, se for fácil e gratuito, no macOS.** O aviso de "app desconhecido" não
  importa, desde que instalar seja fácil (seção F).
- **O "Valores" em todos os gráficos,** e as funções de uma vista que fazem sentido nas outras, nos dois sentidos
  (seção B.6).
- **As setas do teclado andam em qualquer gráfico,** como o arrasto com o botão do meio: os notebooks não têm esse
  botão (seção B.7).
- **Uma lista geral de melhorias** (o desempenho, o design, as ferramentas, as correções; seção G) e, **no fim, a
  revisão completa da CI** (seção H).
- **Uma pista do bug:** o projeto `/home/canela/Documents/projeto.shproj`, reaberto, mexendo no Y e no X (a fase A).

---

## 0. A falha da CI de 01/12 (diagnosticada)

**O que houve:** no push `b7a5fb7` ("update"), os testes passaram (3.10, 3.13 e as duas partes da interface). O job
**firmware** foi cancelado: o `apt-get install gcc-arm-linux-gnueabihf` ficou parado 5 min sem responder (o espelho
do Ubuntu no runner) e bateu no `timeout-minutes: 5`. O GitHub mostra o cancelamento como falha. Não é o código: o
commit só traz o `.claude/settings.json`, o `.gitignore` e os dois datasheets do AD7606C. **Rodado de novo em 02/12,
passou:** a CI do `main` está verde.

**A correção, se o apt-get parar de novo** (pequena, no `.github/workflows/ci.yml`):

- o `apt-get` com `-o Acquire::Retries=3 -o Acquire::http::Timeout=30 -o DPkg::Lock::Timeout=120`, dentro de um
  `timeout 150` e com uma segunda tentativa;
- o `timeout-minutes` do job de 5 para 10;
- o mesmo nos outros `apt-get` dos workflows (o `instaladores.yml` e o `apt.yml`).

---

## A. O bug visual dos gráficos (primeiro) — feita em 02/12

Vem primeiro porque um gráfico que mostra o dado errado tira a confiança em todo o resto.

### A.0 O que foi achado e corrigido

**Reproduzido com o projeto do usuário** (uma cópia, sem tela): reaberto, ajustar, pôr um período no X e mexer no Y.
Daí em diante o traço não era mais pintado (o `TracoLOD` contava zero pinturas).

**A causa: o retângulo do traço preso na primeira vista.** O `TracoLOD` sobrescrevia o `viewTransformChanged` do
PyQtGraph sem chamar a classe base. É a base que apaga a faixa visível guardada (o `viewRect()`); sem ela, o item
ficava para sempre com a faixa da primeira vez que se desenhou. O retângulo do item é o dos dados cortado nessa faixa,
e a cena do Qt só pinta um item onde o retângulo dele aparece. Com o projeto reaberto, a primeira faixa era a janela
salva (28,35 a 28,40 s) com o Y de 0 a 1 V da caixa nova. Bastava a tela sair desse pedaço (o Y no pico de 180 V, o
começo da captura) para o traço sumir inteiro, em qualquer zoom.

**O espectro tinha a mesma causa.** Lá, o retângulo ficava em 0 a 2 Hz e −1 a 2 dB. Um espectro novo (outra janela
de tempo, outra Nyquist) só repintava esse retângulo: o resto da tela guardava a curva velha, e o "Valores", que
repinta em volta do mouse, mostrava a curva nova por onde passava. Era o sintoma 2.

**Achado junto: o projeto reaberto não ajustava o Y.** Só o tempo salvo era aplicado, e a rede de ±180 V aparecia num
Y de 0 a 1 V. Era por isso que o primeiro passo do usuário era "diminuir o zoom no Y para o gráfico caber".

**O que mudou:**

- o corte do traço vem direto da faixa da caixa, na hora de cada mudança (`retangulo_da_vista`, em
  `graficos/traco_lod.py`), e não da faixa guardada; as linhas dos harmônicos do espectro também;
- o projeto reaberto ajusta o Y aos traços (`vista_tempo.py`);
- as cenas dos gráficos sem o índice BSP, e a repintura inteira com o OpenGL (`graficos/remendos.py`; a H3 e a H5,
  como prevenção);
- **o diagnóstico na máquina do usuário:** "Redesenhar os gráficos" (Ctrl+Shift+F5) e "Registrar o estado dos
  gráficos" (Ctrl+Alt+Shift+G, um arquivo na pasta do log; `graficos/diagnostico.py`).

**Os testes:**

- a sequência relatada e a escala própria, no `TracoLOD` (`tests/gui/test_gui_traco_lod.py`; falham no código antigo);
- `tests/gui/test_gui_pintura_consistente.py`: os gestos sorteados no tempo e no espectro, conferindo depois de cada um
  que a tela é o desenho de agora, que todo traço com dados à vista é pintado (falha no código antigo) e que o
  espectro não deixa curva órfã (a H1, descartada);
- o projeto reaberto ajusta o Y (falha no código antigo);
- o diagnóstico e as cenas sem índice.

`SH_PINTURA_SEQUENCIAS=200` roda 200 sementes de cada vista (a CI roda 3).

**Fica:** usar o aplicativo por alguns dias. Se algo estranho aparecer num gráfico, o Ctrl+Alt+Shift+G **antes** de
fechar a vista, e o arquivo que ele grava.

O texto abaixo (A.1 a A.3) é o plano como foi escrito, mantido como registro.

### A.1 O que foi visto (o relato de 02/12)

1. **Na Análise, depois de um tempo na mesma aba:** um zoom, uma mudança ou um clique faz o gráfico inteiro sumir, e
   outro gesto o traz de volta.
2. **No espectro, com o "Valores" ligado:** por onde o mouse passava, o desenho virava outro gráfico, só naquela
   faixa. Antes, tinha sido aberta outra vista de espectro de dados com outra Nyquist.
3. **Fechar a vista e abri-la de novo resolve sempre.** Ainda não se sabe reproduzir.

### A.2 O que o código já diz

O sintoma 2 é a pista mais forte. O "Valores" move um texto e um ponto, e a cena repinta só um retângulo pequeno em
volta deles. **Se ali aparece outro desenho, a tela inteira estava velha**: o item do traço mudou o que pinta sem
invalidar a área toda, ou invalidou uma área menor do que a que pinta. Fechar e abrir a vista cria a cena de novo e
apaga o estado acumulado, o que bate com o sintoma 3.

**As hipóteses, da mais provável para a menos:**

| # | Hipótese | Onde | Como confirmar |
|---|----------|------|----------------|
| H1 | **Itens órfãos.** Um traço sai de `self.curvas` (troca linear↔log, traço removido com um cálculo pendente, resultado que chega depois de a vista mudar) e fica na cena com os dados antigos. Ele aparece e some conforme o retângulo dele, e acumula com o uso ("depois de um tempo"). | `vista_espectro._curva`, a vista de tempo, as marcas | Contar os itens de cada cena contra os esperados depois de cada gesto. |
| H2 | **O retângulo do `TracoLOD` velho.** O `boundingRect` é o dos dados cortado na vista (`_na_vista`), refeito só no `recalcular`, que vem num `QTimer(0)`. Até ele rodar, vale o retângulo antigo. Um zoom grande de uma vez (zoom em caixa, "Voltar o zoom", eixos ligados de outra vista) pode levar o retângulo antigo além de 2³¹ px (o estouro que o comentário do `boundingRect` já descreve) ou deixá-lo menor do que o desenho. Com o traço escondido (`_sujo`), o corte fica para quando ele aparecer. | `graficos/traco_lod.py` | Conferir, a cada pintura, se o desenho cabe no `boundingRect`, e repetir o zoom grande. |
| H3 | **O índice da cena velho.** O PyQtGraph usa `MinimalViewportUpdate` e o índice BSP do Qt. A `GradeDoTema` devolve o `viewRect()` como retângulo e chama o `prepareGeometryChange` *depois* de a vista mudar, quando o Qt já não sabe o retângulo antigo. Item mal indexado não é pintado em parte da tela até uma repintura inteira. | `graficos/faixa.py`, as cenas | `setItemIndexMethod(NoIndex)` numa rodada e ver se o sintoma some. |
| H4 | **Os dados mudados no lugar.** Um vetor que o item desenha (`niveis`, a pirâmide, um `memmap` do cache da materialização) reescrito por outro cálculo: o desenho muda sem `update()`. Combina com "outra Nyquist". | `dados/cache.py`, `dados/piramide.py`, `dados/materializacao.py`, `dados/espectros.py` | Congelar os vetores (`flags.writeable = False`) num modo de diagnóstico: quem escrever levanta o erro. |
| H5 | **O OpenGL.** Se ele foi ligado nas Configurações, o viewport `QOpenGLWidget` com repinturas parciais é uma causa conhecida de pisca e de área velha. | `graficos/opengl.py` | Perguntar ao usuário; com o OpenGL ligado, usar o `FullViewportUpdate`. |

### A.3 O plano de ataque

1. **Um teste que pega a classe inteira do bug** (`tests/gui/test_gui_pintura_consistente.py`):
   - uma sequência sorteada de gestos (roda, zoom em caixa, arrasto, "Voltar o zoom", F, linear↔log, FFT↔Welch, trocar
     o trecho, "Valores" com o mouse passando, a segunda vista de espectro de uma captura de outra taxa, esconder e
     mostrar a aba, trocar o tema);
   - depois de cada gesto, o `viewport().grab()` (a tela como ela está, com as repinturas parciais) comparado com um
     `scene().render()` numa imagem nova (o desenho inteiro de agora);
   - a diferença acima de um limite falha o teste e imprime a semente e a menor sequência que ainda falha;
   - em paralelo, a contagem dos itens de cada cena (H1) e a conferência de que todo desenho cabe no `boundingRect`
     (H2).

   O teste roda sem tela (o `offscreen` pinta por raster), na CI.
2. **Um modo de diagnóstico para quando o bug aparecer na sua máquina:**
   - **"Redesenhar o gráfico"** (um atalho, por exemplo Ctrl+Shift+F5): refaz o corte dos traços e repinta a vista
     inteira. Se ele conserta, o bug é de pintura velha (H2 e H3); se não, é de estado ou de dados (H1 e H4).
   - **"Registrar o estado do gráfico"** (Ctrl+Alt+Shift+G): grava no registro do aplicativo os itens de cada cena
     (a classe, visível, z, os retângulos, os limites, a identidade dos dados, o `df` e a taxa), a faixa da vista, o
     OpenGL, as versões do Qt e do PyQtGraph e os últimos 200 gestos (um anel de eventos, sempre ligado e barato).
   - O guia diz o que fazer: quando o gráfico sumir, apertar o atalho **antes** de fechar a vista e mandar o arquivo.
3. **As correções**, cada uma com o teste do passo 1 que a pegou:
   - H1: um dono só para os itens de cada vista (criar, trocar e remover por um lugar), com a conferência ao fim de
     cada desenho;
   - H2: o corte refeito na hora, dentro do `viewRangeChanged` (com o `prepareGeometryChange` antes), e não num
     temporizador;
   - H3: o `NoIndex` nas cenas dos gráficos (são poucos itens; o Qt recomenda para cenas que mudam sempre);
   - H4: os vetores entregues aos itens só para leitura, e as contas que mudam vetor fazendo cópia;
   - H5: o `FullViewportUpdate` com o OpenGL.
4. **Se não reproduzir:** o catálogo em `docs/gui-bugs-conhecidos.md`, com os sintomas, as hipóteses, o que foi
   descartado e como colher o estado. Os atalhos do passo 2 ficam no aplicativo de qualquer jeito.

**Pronto quando:** o teste do passo 1 roda 500 sequências sem diferença, nas vistas de tempo, de espectro e nas
derivadas; e o seu uso normal por alguns dias não mostra o sumiço (ou o registro dele chega).

---

## B. Os cabeçalhos das vistas e a grade — feita em 02/12

**O que foi feito:**

- **A barra única** (`componentes/barra_da_vista.py`) em todas as vistas: as escolhas enchem a primeira linha até as
  ferramentas e descem para as de baixo, com a largura inteira; as ferramentas ficam fixas à direita da primeira
  linha, na mesma ordem, e perdem o texto (ficam só com o ícone) quando falta espaço; o "Exibir ▾" com o número de
  opções ligadas ("Exibir · 2 ▾") num menu que não fecha a cada clique. A informação da janela de tempo sai antes de
  as ferramentas apertarem.
- **O espectro:** os harmônicos desmarcados ao abrir (o projeto salvo guarda o que tinha: o campo sempre vai para o
  arquivo); a frequência log, os harmônicos, a Diferença e as faixas CENELEC no "Exibir"; a resolução do Welch só
  aparece com o Welch; o Valores ganhou o V.
- **A grade de leitura** (`graficos/grade_de_leitura.py`): G passa por desligada, principal e principal +
  secundária (tracejada; na frequência log, de 2 a 9 em cada década); a setinha do botão escolhe; o token
  `grade_forte`; por cima da imagem no espectrograma e nas bandas. Em todos os gráficos, salva no projeto (o campo
  `grade` da vista, só quando ligada), e a figura feita da vista a herda (o `Estilo.grade_secundaria`, também no
  pgfplots).
- **As ferramentas comuns** (`graficos/ferramentas.py`): o Valores (V), o Ajustar (F), o Voltar (Backspace) e o Zoom
  em caixa (Z) em todas as vistas (as de tempo e de espectro usam os seus onde já tinham; o zoom em caixa passou para
  a `CaixaComEscalas`, e o espectro o ganhou). O Valores da vista de tempo mostra o mínimo e o máximo da coluna (de
  perto, a amostra), com o nome e a unidade de cada traço.
- **As setas** (B.7) em todos os gráficos: 10 % (Shift: 50 %); + e − aproximam o x no centro, **Alt + e Alt −** o Y
  (o Shift não serve: ele já é preciso para digitar o + na maioria dos teclados). O cursor escolhido (ao ligar, ao
  arrastar) e a anotação escolhida andam primeiro; o Esc solta. Com a barra de anotação aberta, o V e o G são das
  ferramentas dela.
- **A revisão por fotos** (B.5): cada vista a 1 280 e a 1 920 px, nos dois temas: nenhuma ferramenta quebra de linha;
  a maioria das barras fica em duas linhas a 1 280 px (o Instrumento, em três). O teste
  `test_gui_ferramentas_dos_graficos.py` confere a primeira linha, os botões sem corte, a grade, os valores, as
  setas, o zoom em caixa e a grade no projeto e na figura.

**O que passou para a lista nova (E):** da B.6, o segundo e o terceiro grupos: os Picos na vista de tempo, no
espectrograma e na transferência; a Anotação nas vistas de análise; os cursores de frequência no espectrograma; o
minimapa do espectro e o da qualidade; a escala própria no XY; selecionar o traço pelo clique onde há vários.


### B.1 O problema

A barra de cada vista é um `LayoutDeFluxo` com tudo misturado: as opções (FFT/Welch, dB/RMS/dBc, o trecho, quatro
caixas) e as ferramentas (Ajustar, Picos, Valores, Cursores, a ajuda, as escalas, Anotar). Quando falta largura, quebra
pela ordem de inclusão, e as ferramentas, que vêm depois, caem na segunda linha. No espectro, a 1 440 px, o
"Cursores" já cai. Cada vista monta a barra à mão, com ordens e estilos diferentes.

### B.2 A barra nova, uma para todas as vistas

Um componente só, `componentes/barra_da_vista.py`:

- **à direita, fixas, as ferramentas de leitura:** botões de ícone com dica e atalho, sempre na mesma ordem em
  todas as vistas: Ajustar (F), Grade (G), Picos, Valores (V), Cursores (C), Anotar (A), o menu da escala e a ajuda.
  Nunca quebram de linha. Sem espaço, perdem o texto antes do ícone;
- **à esquerda, as escolhas da vista** (os segmentados: o método, a escala, o trecho). São elas que vão para a
  segunda linha quando não cabem, como foi pedido;
- **um botão "Exibir ▾"** com as opções menos usadas, em caixas de seleção num menu que não fecha a cada clique.
  Quando há opção ligada ali dentro, o botão mostra quantas ("Exibir · 2"), para o estado escondido não enganar;
- as mesmas opções continuam no inspetor da vista, como hoje.

### B.3 O espectro

- **Harmônicos desmarcado ao abrir.** Hoje o `OpcoesDoEspectro.harmonicos` nasce `True`. O padrão novo vale para as
  vistas novas. Os projetos salvos guardam o que tinham: conferir se o campo é omitido quando igual ao padrão; se for,
  ler a ausência dele nos projetos antigos como `True`, com o teste do projeto antigo.
- **Para o "Exibir ▾":** Frequência log, Harmônicos, Diferença e Faixas CENELEC. Saem da barra, continuam no
  aplicativo e no inspetor.
- **Na barra:** FFT/Welch (com a resolução do Welch ao lado só quando ele está escolhido), dB/RMS/dBc,
  Janela/Cursores/Captura e, à direita, as ferramentas.

### B.4 A grade de leitura (nova; desligada ao abrir, em todos os gráficos)

Hoje há a `GradeDoTema`: linhas fracas só nas marcas principais, sempre ligadas. Ela fica como está. Entra uma grade de
leitura:

- **o botão Grade (G)**, com três estados num menu do botão: desligada (o padrão), principal e principal +
  secundária;
- **a cor mais forte que a do tema** (um token novo, `grade_forte`, nos dois temas e no alto contraste), e a
  secundária tracejada;
- **na frequência log,** as secundárias de 2 a 9 em cada década, a grade clássica de ler espectro;
- **em todos os gráficos** (tempo, espectro, bandas, espectrograma, harmônicos, XY, histograma, transferência,
  qualidade, eventos, instrumento, sonda, métricas), salva na vista e no projeto;
- **a figura ligada à vista herda a grade** (o `Estilo.grade` já existe; ganha a secundária).

Serve para ler os valores sem posicionar o mouse; o "Valores" continua para o número exato.

### B.5 A revisão geral, janela por janela

**O método:**

1. fotografar sem tela cada vista e cada área (a barra superior, a Análise, a Aquisição, as Figuras, as
   Configurações) a 1 280 × 800 e a 1 920 × 1 080, nos dois temas, numa folha de contatos;
2. listar o que quebra de linha, o que corta texto, o que está fora de ordem e o que é raro demais para a barra;
3. corrigir, fotografar de novo e mostrar o antes e o depois.

**O inventário de hoje** (o que vai para a barra nova e o que vai para o "Exibir ▾", a decidir na folha de contatos):

| Vista | Na barra hoje |
|-------|---------------|
| Tempo | Ajustar, Voltar o zoom, Sobrepor, Zoom em caixa, Cursores, Anotar |
| Espectro | FFT/Welch, resolução, dB/RMS/dBc, trecho, 4 caixas, Ajustar, Picos, Valores, Cursores, ajuda, escalas, Anotar |
| Bandas | P95/…, Sincronizar, Cursores |
| Espectrograma | a faixa (Hz) e o piso (dB) |
| Harmônicos | % h1/… |
| XY | Potência |
| Histograma | Acumulada |
| Eventos | Tensão, Supraharmônicos |
| Qualidade | Agregados de 150/180 ciclos, Marcar os eventos |
| Transferência | a resolução (Hz) |
| Instrumento | s/div, Rejeitar AF, Persistência, /div |
| Métricas (bancada) | 5 campos e Analisar |

**Um teste** percorre todas as vistas a 1 280 px e confere que as ferramentas ficam na primeira linha e que nenhum
texto é cortado.

### B.6 As funções de uma vista nas outras

**O pedido:** o "Valores" em todos os gráficos, e o que uma vista tem que faria sentido nas outras. A barra única
(B.2) é o lugar: cada ferramenta é um componente que a vista liga ou não, com a mesma tecla em todas.

| Função | Tempo | Espectro | Bandas, espectrograma | Harmônicos, XY, histograma, transferência | Qualidade, eventos | Instrumento |
|--------|-------|----------|-----------------------|--------------------------------------------|--------------------|-------------|
| **Valores** (V): o número sob o mouse | **entra** (o mín/máx da coluna; de perto, a amostra) | tem | **entra** (o valor da célula) | **entra** | **entra** (o índice e o instante) | **entra** |
| **Grade** (G) | entra | entra | entra | entra | entra | entra (a grade da tela do osciloscópio) |
| **Ajustar** (F) | tem | tem | **entra** | **entra** onde falta | **entra** | tem a sua (o auto) |
| **Voltar o zoom** (Backspace) | tem | **entra** | **entra** | **entra** | **entra** | — |
| **Zoom em caixa** (Z) | tem | **entra** | **entra** | **entra** | **entra** | — |
| **Cursores** (C) com a diferença entre eles | tem (Δt e as medidas) | tem (Δf) | as de bandas têm; **o espectrograma ganha** (o tempo e a frequência) | **entram** no XY e na transferência | **entram** (o trecho entre dois instantes) | **entram** (os cursores de osciloscópio) |
| **Picos** | **entra** (o máximo e o mínimo de cada ciclo, sob pedido) | tem | **entra** no espectrograma | **entra** na transferência | — | — |
| **Anotar** (A) | tem | tem | **entra** | **entra** | **entra** | — |
| **O minimapa** | tem | **entra** (a faixa de 0 à Nyquist) | — | — | **entra** na qualidade (a captura inteira) | — |
| **A escala própria** (o cadeado) | tem | tem | — | **entra** no XY | — | tem a sua (o V/div) |
| **Selecionar o traço pelo clique** | tem | tem | — | **entra** onde há vários | — | — |

**Na ordem:** primeiro o Valores, a Grade, o Ajustar, o Voltar e o Zoom em caixa em todas (as que só mexem na
caixa), depois os cursores e os picos onde faltam, depois o minimapa do espectro.

### B.7 As setas do teclado em qualquer gráfico

**O pedido:** andar no gráfico pelas setas, como o arrasto com o botão do meio, para os notebooks sem esse botão.

- **← e →** andam 10 % da largura visível; **↑ e ↓**, 10 % da altura. Com **Shift**, 50 %.
- **+ e −** aproximam e afastam no centro (Shift: só o Y). O Ctrl+= e o Ctrl+− continuam sendo o tamanho da
  interface.
- **Quando há o que andar,** as setas andam isso, como hoje: um cursor ou uma anotação escolhida (o espectro já anda o
  cursor pelas setas; a vista de tempo anda a anotação). Esc solta, e as setas voltam a andar o gráfico.
- Vale para o gráfico em foco (o clique nele dá o foco) e entra nos atalhos (Ctrl+/) e no guia.
- **Um teste** percorre cada tipo de vista: as setas mudam a faixa na direção certa, e o Backspace volta.

**Pronto quando:** as fotos novas, nos dois temas e nas duas larguras, sem quebra das ferramentas e sem corte; o
espectro abre com os harmônicos desmarcados; a grade liga com G em todos os gráficos; o Valores, o Ajustar, o Voltar e
o Zoom em caixa estão em todos; as setas andam em todos.

---

## C. As Figuras mais fluidas — feita em 02/12

**O que foi feito** (sem o relato da figura que travou; a ordem foi a do plano, pelo que mais encurta o caminho):

- **a lupa** pelo gesto: Ctrl e arrastar nos dados põe o inset com aquele trecho e as linhas de ligação
  (`edicao_na_pagina.lupa`);
- **o duplo clique nos dados** volta os limites aos da vista (o Ctrl e a roda já ampliavam; o arrasto já andava);
- **as receitas** na seta do +: o tempo e o espectro um embaixo do outro (o espectro aberto se faltar) e as vistas
  abertas numa grade (até seis; uma coluna com o x compartilhado quando são do mesmo tipo);
- **o menu rápido da curva:** o clique direito no nome dela na legenda muda a cor (Okabe–Ito), a espessura, o
  tracejado e o marcador;
- **o teclado da página:** Ctrl+D duplica o painel, Delete o tira (ou esconde o elemento escolhido), Ctrl+Shift+C e
  Ctrl+Shift+V copiam e colam o estilo do painel.

**A medida (C.1), pelos gestos:** o tempo + o espectro: de 4 (abrir o espectro, a figura da vista, pôr um painel,
arrastar a vista até ele) para **1** (a receita); o antes/depois em 2 × 2, com as quatro vistas abertas: de ~8 para
**1**; o espectro com a lupa: de 6 (a figura, ligar o inset, digitar os quatro limites) para **2** (a figura e o
Ctrl + arrasto), sem digitar limite nenhum. Os testes: `test_gui_figuras_v11.py`.

**O que passou para a lista nova (E):** as anotações próprias da figura (a chave do Δf, o texto com fundo; a seta,
a região e a cota já vêm das da vista) e a prévia como imagem no arrasto (o C.1 não mostrou espera que a pedisse).


A edição com o mouse, os estilos, a prancheta e a exportação num gesto já existem (o `docs/gui-melhorias.md`, seção
5). O que falta é o caminho do "quero esta figura" até ela pronta, com menos passos.

### C.1 Medir antes de mudar

- **Três figuras típicas feitas por um roteiro de teste,** contando os gestos e o tempo de cada prévia:
  1. a tensão no tempo + o espectro;
  2. antes/depois em 2 × 2;
  3. o espectro com uma lupa num trecho.
- **O seu relato:** qual figura você tentou fazer, e onde travou. Ele decide a ordem do C.2.

### C.2 As propostas (a ordem sai do C.1)

1. **A lupa (o inset com zoom):** arrastar uma região num painel cria um painel menor com aquele trecho e as linhas
   de ligação (o `mark_inset`), na prancheta. É a figura mais comum de espectro em artigo e hoje pede vários passos.
2. **O zoom e o pan dentro do painel, na página:** a roda muda os limites do eixo, o arrasto com o botão do meio
   anda, e o duplo clique volta ao automático. Hoje os limites são digitados.
3. **Várias vistas de uma vez:** selecionar várias na árvore e arrastar para a página monta a grade sozinha.
   **As receitas de figura**, com um clique: "Tempo + espectro", "Antes/depois", "N canais empilhados com o x
   comum".
4. **Os eixos compartilhados** entre painéis (o x de uma coluna, o y de uma linha), com os rótulos alinhados e sem
   repetir os números do meio.
5. **A curva pelo clique na página:** a cor, a espessura, o tracejado e o marcador, num menu pequeno junto à curva; e
   o nome na legenda editado no lugar.
6. **O teclado da página:**
   - as setas andam 0,5 mm (com Shift, 5 mm);
   - Ctrl+D duplica o painel e Delete o tira;
   - Tab percorre os elementos;
   - Ctrl+Shift+C e Ctrl+Shift+V copiam e colam o estilo de um painel para outro.
7. **As anotações próprias da figura:** a seta, o texto com fundo, a chave do Δf e a faixa sombreada, desenhadas
   na página (as da Análise já entram; estas são as que só a figura quer).
8. **A prévia no arrasto:** se o C.1 mostrar espera, o painel arrastado anda como imagem e só redesenha ao soltar.

**Pronto quando:** as três figuras do C.1 saem com pelo menos a metade dos gestos de hoje, e a que você descrever
sai sem digitar limite nenhum.

---

## D. As propostas que faltam

O que sobrou das listas (`docs/gui-plan.md`, seção 16, e `docs/gui-melhorias.md`), em três grupos.

### D.1 Dá para fazer agora, sem a bancada — feita em 02/12

**O que foi feito:**

- **o Bode como figura** com as barras de erro: o `ErrorBarItem` entra no gráfico genérico (`BarrasDeErro`) e é
  desenhado como uma linha com NaN entre as barras, que o pacote reproduzível já descreve; o que só existe na tela
  (os valores sob o mouse, a grade de leitura) não vai para a figura;
- **os índices de qualidade 2,2× mais rápidos** (9 → 19,5 M amostras/s por pedaço a 400 kS/s): o corte do filtro dos
  cruzamentos sai da fundamental medida no pedaço anterior (`cruzamentos_da_fundamental(..., freq_estimada=)`), sem
  a FFT de cada pedaço; o teste confere que os instantes e os índices não mudam;
- **o perfil do ADC** (`sh_placa/perfil_do_adc.py`): o ADS8688 (as faixas tiradas das constantes do motor, que o
  contrato confere com o `ler_adc.c`), o AD7606C-16 e o AD7606C-18 (8 canais simultâneos, 1 MS/s em cada, as faixas
  de ±2,5 a ±12,5 V e o filtro de 25 ou 220 kHz, pelos datasheets), fora do firmware até a placa nova; o pedido e a
  Captura leem as faixas, os canais, a taxa e o LSB dele.

**O que ficou:** os módulos grandes seguem a regra de antes (divididos quando cada um for mexido: a barra nova já
tirou a montagem da barra das vistas); a qualidade do código na CI (a cobertura da interface e do `sh_placa`, o
pyright) foi para a revisão da CI (H).


- **O Bode como painel de figura** (ES-07): o desenho da figura e o pacote reproduzível passam a conhecer a vista da
  sonda e as barras de erro.
- **Os índices de qualidade mais rápidos:** 6,9 M amostras/s hoje. A estimativa grosseira da fundamental sai uma vez
  por trecho (ou sobre o sinal decimado), com o teste de que os instantes não mudam.
- **Os módulos grandes:** `vista_tempo.py` (1 264 linhas), `vista_espectro.py` (1 201) e `janela.py`. A barra nova
  (B.2) já tira a montagem da barra de cada vista; o resto, quando cada uma for mexida.
- **A qualidade do código na CI:** a cobertura também do `sh_analyzer_gui` e do `sh_placa`; o pyright, começando
  pelo `sh_placa` e pelos `dados/` sem Qt.
- **O perfil do ADC:** as regras do ADS8688 (as faixas, o ganho, a taxa) num perfil da placa, com o AD7606C-16 e o
  AD7606C-18 (os datasheets já estão em `docs/datasheets/`) como os próximos. A Capturar e o contrato com o
  `ler_adc.c` passam a ler o perfil. Toca o firmware só quando a placa nova existir.
- **O AppImage**: foi para a seção F.

### D.2 Precisa da placa ou da bancada

Primeiro no simulador, com testes; a conferência na placa fica para uma ida ao laboratório:

- **os assistentes de calibração** (ES-08: a coleta pela rotina `sonda`, o `gerar_perfil_sonda`, o Bode conferido e o
  perfil antigo arquivado). É o que o relatório final pede;
- **as rotinas do `coletar.sh` como formulários** (AQ-13);
- **a cópia no cartão durante a saída contínua;**
- **o overlay próprio, o Samba e o IP fixo.**

### D.3 As decisões

- **o inglês:** entra (seção F);
- **a assinatura do Windows:** não será paga; o instalador continua sem ela (seção F);
- **o Parquet:** fora da lista, de vez;
- **a regra de sudo sem senha** (a decisão 3): ainda em aberto;
- **o teste com os pesquisadores:** nos computadores Windows que o usuário vai preparar (seção F).

**O teste instável do pacote reproduzível** continua em observação; se voltar, o registro da falha diz qual das duas
medidas não bastou.

---

## E. A lista nova (vai para o `docs/gui-melhorias.md`)

Uma avaliação nova, do mesmo jeito que a da v0.9.1 (o código relido, a janela fotografada nos dois temas, as medidas),
gravada em `docs/gui-melhorias.md` como uma seção nova ("A avaliação da v1.0"), com P1, P2 e P3. Já entram:

- os itens deste plano que não couberem na v1.1;
- o que as fotos do B.5 mostrarem;
- o que o C.1 medir;
- **ideias para avaliar:**
  - o zoom e a posição de cada vista lembrados ao reabrir o projeto;
  - o relatório de erro com o registro do aplicativo num clique (junto com o modo de diagnóstico do A.3);
  - o mapa dos atalhos (Ctrl+/), que fica mais útil com as teclas novas (G, V, C, F, A);
  - o "comparar capturas" como um fluxo guiado (hoje é a "Diferença" escondida no espectro).

---

## F. O inglês e os três sistemas

### F.1 O inglês, com a troca de idioma — feita em 02/12

**Como ficou** (`sh_analyzer_gui/idioma.py`): em vez do `.ts` e do `.qm` (o `lupdate` não vê o `traduzir` da
Aquisição nem os textos que passam ao `tr` numa variável), um dicionário `português → inglês`
(`recursos/traducoes/en.json`, ~2 800 textos) que um `QTranslator` próprio consulta sem o contexto: o mesmo texto tem a
mesma tradução na janela inteira. Sem a tradução, ele devolve o nulo, e o Qt mostra o original (um `""` apagaria o
texto: o bug que a coleta achou). O `idioma.t` é a mesma tradução fora do `tr`, e o `N_` marca as constantes.

- **De onde vieram os textos:** a varredura do código (o `tr`, o `translate`, o `traduzir`, o `t` e o `N_` com um
  literal: 2 308) e a **coleta** (`SH_ANALYZER_TEXTOS_FALTANDO=pasta`: a suíte da interface inteira roda em português e
  anota o que foi pedido à tradução e não está no dicionário: mais ~420, das constantes dos `dados/` e do `sh_placa`).
- **O pseudo-idioma** (`SH_ANALYZER_IDIOMA=pseudo`) andou pela janela com o exemplo aberto, todas as vistas e as
  Configurações: o que sobrou sem colchetes são nomes próprios, unidades, comandos e caminhos.
- **O seletor** está em Configurações → Aparência ("O do sistema", "Português (Brasil)", "English"), com o "Reabrir
  agora". O separador decimal sem escolha gravada segue o idioma (o ponto no inglês).
- **O guia** em inglês (`docs/gui-guide.en.md`, as mesmas seções e identificadores) e as novidades
  (`recursos/novidades.en.md`): a ajuda e o aviso de versão nova abrem os do idioma. Os dois guias vão no pacote.
- **Os testes** (`tests/gui/test_gui_idioma.py`): todo texto do código tem a tradução, as marcas `{}` chegam iguais, o que
  falta fica em português, a janela em inglês, o seletor, o separador e os dois guias com as mesmas seções. Os testes
  fixam o português (`SH_ANALYZER_IDIOMA=pt-BR` no `conftest`).
- **Fica em português no inglês:** as mensagens montadas pelo motor (`supraharmonicos`) e pelo `sh_placa` (os motivos
  de uma falha da placa, os avisos do cabeçalho), os valores do cabeçalho (os nomes dos campos já traduzem) e os
  textos das figuras (que têm o idioma delas). As novidades de cada versão daqui em diante: as duas, no fim.


- **Os textos da interface** (~960, já passando pelo `self.tr`): o `pyside6-lupdate` gera o `.ts`, a tradução vai
  nele, e o `.qm` compilado entra no pacote. O seletor de idioma fica nas Configurações, com "o do sistema" como
  padrão, e a troca vale ao reabrir.
- **Os textos fora do Qt** (o motor, o `sh_placa`, os `dados/` sem Qt, os avisos e os erros): uma camada pequena de
  tradução no estilo do `gettext`, com o mesmo arquivo de traduções.
- **Os números e as datas** já seguem a preferência (o separador decimal). O desenho das figuras já fala pt-BR e en.
- **O guia** (`docs/gui-guide.md`) e as novidades em inglês; a ajuda de cada vista abre o guia do idioma.
- **Os testes:** um pseudo-idioma (cada texto 30 % mais longo e entre colchetes) roda a janela inteira, para achar o
  texto que não passa pela tradução e o que não cabe. Um teste confere que todo texto do `.ts` tem tradução.
- **Ordem:** a infraestrutura e o pseudo-idioma primeiro (acham os textos soltos), depois a tradução, depois o guia.

### F.2 O Windows por inteiro, sem a assinatura — o que dá sem a máquina feito em 03/12

**Como ficou:** a CI compila o carregador do PyInstaller do código-fonte (`SH_PYINSTALLER_DO_CODIGO=1` no
`empacotamento/construir.sh`, ~30 s a mais) e o `empacotamento/LANCAR.md` lista, a cada versão, o envio do `.exe` à
Microsoft como falso positivo. **Falta** a sessão na máquina Windows de verdade (o roteiro abaixo), que depende do
acesso.


- **O instalador sem assinatura** continua (o Inno Setup que a CI já gera): o SmartScreen avisa na primeira vez
  ("Mais informações → Executar assim mesmo"). O guia mostra esse passo com uma imagem.
- **Os falsos positivos de antivírus,** comuns com o PyInstaller: o relatório gratuito de falso positivo à Microsoft
  (o Defender) a cada versão, e o carregador do PyInstaller compilado na CI (não o pronto do pacote), que é o que menos
  dispara aviso.
- **A sessão de testes numa máquina Windows de verdade** (com o acesso que o usuário vai dar), com um roteiro:
  - instalar, atualizar por cima e desinstalar, com e sem administrador;
  - os caminhos com espaço, com acento e longos (mais de 260 caracteres), o OneDrive na pasta Documentos;
  - a escala de 125 % e 150 % e dois monitores com escalas diferentes;
  - o tema escuro do Windows;
  - os `.shproj` abrindo pelo duplo clique;
  - a placa pelo USB (o RNDIS), o SSH e o aviso do firewall;
  - os portões de desempenho (F0.11 e o "pronto quando" da Fase 7) e o OpenGL;
  - as figuras com o LaTeX (o MiKTeX) e sem ele.
- **O que der errado vira teste** onde der (a CI do Windows já instala e abre o aplicativo calado).

### F.3 Os Linux — feita em 03/12

**Como ficou:** o `empacotamento/appimage.py` monta a AppDir com a mesma pasta do PyInstaller (o `AppRun`, o atalho
e o ícone) e chama o `appimagetool`; dentro do AppImage, o atalho e o "reabrir" apontam para o `$APPIMAGE`, e não
para o executável de dentro, que muda a cada abertura. A CI abre o AppImage calado em contêineres Fedora, Arch e
openSUSE (`empacotamento/testar_appimage.sh`, as bibliotecas pedidas pelo nome do arquivo `.so`, que vale nos três).


- **O `.deb` e o repositório apt** (Debian, Ubuntu, Pop!_OS, Mint) continuam.
- **O AppImage** para os outros (Fedora, Arch, openSUSE): um arquivo que roda com dois cliques, montado na CI a partir
  da mesma pasta do PyInstaller, com o teste de abrir num contêiner Fedora.
- **O Flatpak** só se pedirem (pede o Flathub e uma revisão deles).

### F.4 O macOS, gratuito — feita em 03/12 (falta um Mac de verdade)

**Como ficou:** o `.app` sai do `BUNDLE` do PyInstaller, com o ícone `.icns`, o `Info.plist` que declara o `.shproj`
(`empacotamento/receita.py`, `info_do_mac`) e o `QFileOpenEvent` (o duplo clique num projeto com o aplicativo
aberto, `app.AbrirPeloSistema`); a assinatura é a ad hoc. A CI monta um `.dmg` para o Apple Silicon (`macos-15`) e
um para o Intel (`macos-15-intel`), instala, confere o `Info.plist` e abre calado. O `cryptography` é compilado com o
OpenSSL estático: a `libssl` dele, dinâmica, era trocada pela do Python dentro do `.app`.


- **Possível sem pagar:** a CI do GitHub tem máquinas macOS de graça para repositório público. O PyInstaller gera o
  `.app` (um para o Apple Silicon e um para o Intel, ou um universal), num `.dmg` de arrastar para Aplicativos.
- **Sem a conta paga da Apple** (US$ 99 por ano), o app não é notarizado: na primeira vez, o macOS recusa o duplo
  clique. Do macOS 15 em diante, libera-se em Ajustes do Sistema → Privacidade e Segurança → "Abrir Mesmo Assim"; nos
  anteriores, pelo clique direito → Abrir. O guia mostra esse passo, uma vez só; depois, abre normalmente.
- **O que muda no código:** os caminhos das pastas (o `platformdirs` já cuida), o menu do aplicativo do macOS, os
  atalhos com Cmd (o Qt traduz o Ctrl), a associação dos `.shproj` no `Info.plist`, e a placa pelo USB (o macOS fala
  o CDC-ECM da BeagleBone sem driver).
- **Como saber que deu certo:** a CI do macOS monta, instala e abre o aplicativo calado (como a do Windows); o
  usuário ou um colega com um Mac confere uma vez.

---

## G. As melhorias gerais (a lista ampla) — a P1 feita em 02/12

**O que foi feito** (a P1 da lista nova, `docs/gui-melhorias.md`, 10.1): o Y de cada faixa e o do espectro no
projeto; "Relatar um problema…" (`servicos/relato.py`: o registro, o estado dos gráficos e as versões num `.zip`,
sem as capturas nem o projeto); o estado vazio da vista de tempo com o botão "Abrir uma captura…"; a mira ligada
(`graficos/mira.py`); os testes de desempenho sem a janela viva no fim; o espectro longo numa tarefa já era assim.
A P2 e a P3 de lá seguem como a próxima lista.


O que mais vale para o projeto, além do pedido. Cada item entra na lista nova (E) com a prioridade.

**O desempenho:**

- o espectro de uma janela longa (o Welch de 60 s a 400 kS/s) numa tarefa com o andamento e o cancelar, como as
  materializações;
- os índices de qualidade mais rápidos (D.1);
- o teto de memória dos caches (as pirâmides, as materializações, os espectros), com o que está ocupado à vista no
  painel de tarefas;
- a abertura de uma captura de 1 h medida de novo, depois das mudanças da v1.0.

**O design:**

- a barra única das vistas (B.2) e os ícones revistos juntos, no mesmo traço;
- a linha de informação embaixo de cada vista (o "info") com o mesmo formato em todas;
- o contraste das curvas e da grade conferido nos dois temas e no alto contraste;
- os estados vazios de cada vista com a ação que resolve ("Plote um canal", "Ligue os cursores").

**As ferramentas novas:**

- **a mira ligada:** o instante sob o mouse numa faixa aparece nas outras faixas e no espectrograma;
- **a régua:** arrastar com uma tecla mede Δt e ΔV (ou Δf e ΔdB) sem ligar os cursores;
- **o espectro do trecho num gesto:** escolher um trecho no tempo e ver o espectro dele;
- **o espectrograma ligado ao espectro:** o clique num instante do espectrograma mostra o espectro daquele pedaço;
- **o "comparar capturas" guiado:** escolher duas capturas, o mesmo canal e o mesmo método, e ver a diferença (hoje
  é a "Diferença" escondida no espectro).

**As correções e o que falta acabar:**

- **o zoom de cada vista lembrado no projeto** (o Y das faixas, a frequência do espectro): hoje só o tempo volta;
- os testes de desempenho (`--desempenho`) deixam a janela aberta no fim (o erro no `teardown`; já era assim antes
  da v1.1);
- o teste instável do pacote reproduzível (em observação).

---

## H. A revisão completa da CI (por último) — feita em 03/12

**Como ficou** (medido nas rodadas de 03/12): um push leva **127 s** (eram 154 a 187 s), não a metade pedida. O tempo
de cada job é quase todo o pytest (o `uv` monta o ambiente em ~3 s, então o cache dele não paga), e nenhum teste
sozinho domina. Feito: os testes sem o Qt em duas partes em cada Python e a interface em quatro (`--parte K/N`,
rodízio pelo nome); o `scripts/apt_instalar.sh` (só o que falta na imagem, sem o `apt-get update` quando dá, com
prazo e três tentativas); o compilador do ARM só no job do firmware; a cobertura e as 200 sementes da pintura de
madrugada; e o pyright no `sh_placa` e nos `dados/` a cada push, que falha se os erros passam dos 269 de hoje.
**Fica para depois:** a fixture compartilhada do `test_gui_ferramentas_dos_graficos` (8 a 10 s de montagem por
teste), que é o que mais encurtaria a parte mais longa.


**O objetivo:** mais simples, mais rápida e mais paralela, sem perder o que ela pega.

1. **Medir:** o tempo de cada job e de cada passo nas últimas 20 rodadas (o `gh run view`), e os 50 testes mais
   lentos (`pytest --durations=50`) em cada parte.
2. **Os testes lentos:** as capturas sintéticas e as pirâmides feitas uma vez por sessão (`scope="session"`) onde o
   teste só lê; as janelas reaproveitadas entre os testes que não mudam o estado; os `qtbot.wait` fixos trocados por
   `waitUntil`.
3. **O paralelismo:** a interface em mais partes (3 ou 4, pelo tempo medido de cada teste, não pelo nome); o motor
   só no 3.13 com a interface, e o 3.10 só com o motor (o que muda entre as versões).
4. **Os jobs frágeis:** o `apt-get` com tempo-limite e nova tentativa (a seção 0), ou o compilador do ARM numa imagem
   de contêiner com ele pronto; o cache do `uv` em todos os jobs.
5. **O que roda quando:** a cobertura e as 200 sementes da pintura consistente numa rodada noturna (agendada), não a
   cada push; os testes de desempenho numa máquina fixa, sob pedido.
6. **O `scripts/ci.sh`** acompanha (a mesma divisão roda na máquina).

**Pronto quando:** a CI de um push cai para menos da metade do tempo de hoje, com o mesmo número de testes e a mesma
cobertura.

---

## A ordem e a entrega

| Fase | O que | Tamanho |
|------|-------|---------|
| A | O bug visual: as correções, o teste de consistência e o diagnóstico | **feita** |
| B | A barra das vistas, o espectro, a grade, as funções entre as vistas e as setas | **feita** |
| C | As Figuras: medir, depois as propostas na ordem medida | **feita** |
| D.1 | As propostas sem a bancada | **feita** |
| E | A lista nova | **feita** |
| F | O inglês, o Windows por inteiro, o AppImage e o macOS | **feita** (falta a sessão no Windows) |
| G | As melhorias gerais, pela prioridade da lista nova | **a P1 feita** |
| H | A revisão da CI (com o `apt-get` da seção 0) | **feita** |
| — | A v1.1: as notas da versão, a tag e a release (quando pedido) | **feita** (a v1.1.0, em 03/12) |

O **C** depende do seu relato. O **D.2** espera uma ida ao laboratório. A sessão no Windows (F.2) depende do acesso à
máquina. O **H** fica por último, como pedido.

**A pergunta que ainda muda o plano:** qual figura você tentou fazer e onde ficou desconfortável? (o C.1)
