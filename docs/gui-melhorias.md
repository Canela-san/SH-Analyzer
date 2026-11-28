# As melhorias da interface: a avaliação da v0.9.1 (28/11/2026)

**Como foi feita:**

- o código de cada área lido de novo;
- a janela fotografada sem tela (1 440 × 900, nos dois temas), com o exemplo aberto;
- a suíte de testes medida teste a teste (local, 8 núcleos);
- a CI do GitHub medida passo a passo.

Cada item diz o que muda, por que e um caminho para fazer.

**As prioridades:**

- **P1:** a próxima leva, o que mais muda o uso;
- **P2:** depois;
- **P3:** quando houver tempo ou pedido.

Os itens marcados [x] foram feitos junto com esta avaliação. A lista anterior (a da v0.9, com as validações na
bancada e no Windows) continua no `docs/gui-plan.md`, seção 16.

**O resumo, em ordem:**

1. **Os painéis lado a lado ou por cima**, com o alfinete em cada um; o caderno nasce por cima (seção 1).
2. **A página da figura editável com o mouse:** escolher qualquer elemento, arrastar, esticar e escrever no lugar
   (seção 5.2).
3. **Todos os tipos de vista nas figuras.** Hoje só o tempo e o espectro viram painel; os outros 11 tipos aparecem
   como "entra nas figuras depois" (seção 5.5).
4. **O vetorial num gesto:** Ctrl+E sem diálogo, arrastar a página para fora do aplicativo, copiar como PDF, "manter
   exportada" (seção 5.3).
5. **O modo foco e as disposições salvas** (seção 2).
6. **A prévia da figura sem redesenhar tudo** a cada mudança (seção 5.8).
7. **A troca de tema em menos de 0,3 s.** Hoje leva de 2,8 a 4,5 s com uma captura aberta (seção 7).
8. **A lista das anotações** e o alvo que gruda no dado (seção 3).
9. **A CI mais curta** (seção 8, feita).

---

## 1. Os painéis: lado a lado ou por cima (o pedido)

**Hoje:**

- os painéis (o Projeto, o Inspetor, o de baixo e o Caderno) são docks fixos: dividem o espaço com as vistas, e
  aumentar um diminui o gráfico;
- cada um recolhe para um trilho na borda;
- isso fica como o padrão, menos para o Caderno;
- **o efeito, medido nas capturas:** com o Caderno aberto ao lado do Inspetor, a 1 440 px de largura, a vista de tempo
  fica com ~480 px:
  - a janela visível some da barra da vista;
  - as colunas das Medidas são cortadas ("c...").

- [ ] **P1. O alfinete ("Fixar") no título de cada painel.**
  - **Fixado** (o padrão de todos, menos o Caderno): como hoje, lado a lado.
  - **Solto:** o painel sai do layout e fica **por cima** do que estiver atrás, ancorado no mesmo lado, com a sombra
    e a borda que o separam do gráfico. O gráfico ocupa o espaço inteiro por baixo.
  - **O tamanho:** muda pela borda de dentro e fica lembrado, painel a painel.
  - **Dois jeitos de ficar por cima** (no menu do alfinete):
    - aberto até fechar (o caderno ao lado da medição);
    - recolher ao clicar fora (o Inspetor que aparece só quando precisa, como o "auto-hide" das IDEs).
  - **O lugar:** arrastar o título leva o painel solto para outro lado da janela; o duplo clique no título o fixa de
    novo.
  - **Os atalhos:** o de cada painel (Ctrl+B, Ctrl+I, Ctrl+J, Ctrl+Shift+N) mostra e esconde igual nos dois modos.
    Esc fecha o painel solto que tem o foco.
  - **O Caderno nasce solto,** por cima, à direita: a nota rápida não empurra o gráfico. Quem quiser, fixa.
  - **A memória:** o estado (fixo ou solto, o tamanho e o lugar) fica nas preferências, e o "Layout padrão" o volta.
  - **Como fazer:**
    - **onde fica:** uma camada própria por cima da área central, um `QWidget` filho da janela e não uma janela do
      sistema. O `QDockWidget` flutuante do Qt vira uma janela à parte: o Wayland não deixa posicioná-la, e ela some
      atrás da principal;
    - **o corpo do painel** muda de pai entre o dock e a camada, e os sinais e o estado ficam;
    - **a sombra** é pintada na moldura. O `QGraphicsDropShadowEffect` repintaria o painel inteiro a cada quadro, por
      cima do gráfico.
- [ ] **P2. O painel solto translúcido** (85 a 100 %), que fica mais transparente enquanto o mouse está no gráfico.
- [ ] **P2. Uma vista numa janela própria,** para o segundo monitor: a aba arrastada para fora vira uma janela com o
  gráfico e volta ao fechar. Serve a quem mede com o gráfico num monitor e as tabelas no outro.

## 2. A janela e o uso geral

- [x] **O "Sobre"** (nas Configurações, na paleta e no clique na versão da barra de status). Mostra:
  - a versão;
  - os créditos (Gabriel Canela, @Canela-san) e o repositório;
  - a licença e as notas da versão;
  - copiar a citação;
  - copiar as informações do sistema, para relatar um problema.

  O `CITATION.cff` estava na 0.9.0 na release da 0.9.1; agora um teste o prende à versão do `pyproject.toml`.
- [ ] **P1. Os acertos pequenos** achados nas capturas:
  - **a "Taxa medida" no Inspetor** sai sem o separador de milhar ("399998,72 Hz"), ao lado da "Taxa total" com ele
    ("400 000 Hz"): o `numero` da interface agrupa o `"d"` e não o `".2f"`;
  - **o "Início"** sai no ISO cru ("2026-11-28T20:20:57+00:00"): a data e a hora locais, com o fuso, e o UTC na dica;
  - **o sinal de menos** dos números dos eixos da Análise é o hífen ("-50"); nas figuras é o "−" de verdade.
- [ ] **P1. O modo foco** (F11): esconde a barra de cima, os painéis e a barra de status, e o gráfico ocupa a tela;
  Esc volta. Serve à apresentação e à análise fina.
- [ ] **P1. As disposições salvas** ("Medição", "Análise", "Apresentação"), com nome, num menu e na paleta. Cada uma
  guarda os painéis abertos, os tamanhos, os soltos e a grade das vistas. Hoje há só o "Layout padrão".
- [ ] **P2. O histórico do desfazer:** os passos num menu do botão de desfazer (ou num painel, o `QUndoView`), para
  voltar vários de uma vez.
- [ ] **P2. A ordem das abas** arrastando, como um passo de desfazer. Hoje é fixa: a ordem das vistas no projeto.
- [ ] **P2. Os atalhos editáveis** nas Configurações, com o aviso de conflito. O diálogo dos atalhos já lista todos;
  falta mudar e guardar.
- [ ] **P2. "O que há de novo"** na primeira abertura depois de uma atualização: as notas da versão (as do
  `empacotamento/notas-da-versao.md`, que já vão com a release) num cartão que fecha.
- [ ] **P2. A escala da interface** (90 a 150 %, Ctrl+= e Ctrl+−), para o monitor 4K e para o projetor. Hoje há só a
  densidade.
- [ ] **P2. A busca na paleta além dos comandos:** as vistas, os traços, as anotações e as páginas do caderno; o
  Enter leva até eles.
- [ ] **P3. A cor de acento** nas Configurações e um tema de alto contraste.
- [ ] **P3. Reabrir o último projeto** na partida, como opção.

## 3. A Análise

- [ ] **P1. A lista das anotações,** numa aba do painel de baixo: as da vista, com o tipo, o texto e onde estão. O
  clique leva até a anotação. Os grupos (as camadas) se mostram e se escondem juntos, e há o "travar todas".
- [ ] **P1. O alvo que gruda no dado:** com Shift (ou sempre, nas preferências), a ponta da seta e o marcador grudam
  na amostra mais próxima do traço, ou no pico do espectro.
- [ ] **P2. A anotação de medida:** a amplitude, o RMS ou a THD do trecho, que se recalcula quando a cadeia do traço
  muda.
- [ ] **P2. Os modelos de anotação** (carimbos): um estilo salvo com nome, como os modelos de estilo das figuras, e o
  "Aplicar às escolhidas".
- [ ] **P2. Copiar e colar anotações** entre vistas e projetos (a área de transferência com o JSON delas).
- [ ] **P3. O gráfico por OpenGL**, como opção, para muitos traços ao vivo (o PyQtGraph 0.14 já traz).

## 4. O caderno de notas

- [ ] **P1. Por cima por padrão** (a seção 1).
- [ ] **P1. Um "caderno" só.**
  - **O problema:** o projeto tem a seção "Notas" (o caderno de bancada da sessão, no `anotacoes.md`), e agora há o
    Caderno de notas. São nomes parecidos para coisas em lugares diferentes, e o pedido do caderno já notou a coincidência.
  - **A proposta:** o caderno de bancada vira uma página do Caderno ("Bancada · 28/11", só acrescentada, como hoje), e
    a seção "Notas" da árvore leva a ela. Se as duas coisas precisarem ficar separadas, a de bancada passa a se chamar
    "Diário de bancada".
- [ ] **P1. A matemática na página formatada:** `$...$` e `$$...$$` desenhados pelo mathtext do Matplotlib, que o
  aplicativo já tem.
- [ ] **P2. As notas do projeto:** uma página que vai com o projeto (ao lado do `.shproj`), além das páginas soltas
  da pasta de dados.
- [ ] **P2. Exportar a página** em PDF ou HTML, com as imagens, e com as referências como texto legível (o relatório da
  captura já faz o PDF).
- [ ] **P2. As referências de volta:** no Inspetor da vista, "citada em 2 páginas do caderno", com o link.
- [ ] **P3. Um editor de tabelas:** Tab para a próxima célula, e as colunas alinhadas sozinhas.

## 5. As Figuras: a avaliação completa

### 5.1 Como está

**A tela:**

- à esquerda, as figuras e os modelos de página;
- no centro, a página desenhada pelo próprio Matplotlib no tamanho real (o que se vê é o que sai);
- à direita, uma coluna fixa de 340 px com nove seções empilhadas: Página, Estilo, Grade, Painel, Eixos, Traços, Inset,
  Anotações e Exportar.

**O mouse na página só escolhe o painel.** Todo o resto é por campos:

- a legenda vai para um canto escolhido numa lista;
- a anotação se move digitando as pontas;
- o inset se move digitando o trecho;
- a altura da página é um número.

**Cada mudança redesenha a página inteira** numa thread: os dados colhidos de novo, os eixos, os traços e o leiaute.
É bom para conferir e lento para ajustar no olho: a página do exemplo (um painel, dois traços) leva 0,36 s na
primeira vez e ~0,45 s a cada mudança, até numa só mudança de altura.

**O resto:**

- **os tipos de vista:** só o tempo e o espectro viram painel. Os outros 11 mostram "Este tipo de vista entra nas
  figuras depois": o espectrograma, as bandas, os harmônicos, a qualidade, os eventos, o XY, o histograma, a sonda, a
  transferência, as métricas e o instrumento;
- **a grade** é uniforme, até 6 × 6 com as células iguais: não há uma coluna mais larga, nem o espaço entre os painéis;
- **a exportação é boa** (o PDF com as fontes embutidas, o SVG com o texto editável, o EPS, o PGF, a PNG e a TIFF, o
  pacote reproduzível e a proveniência), mas fica no fim da coluna, e cada exportação passa pelo diálogo do arquivo.

### 5.2 A página como tela de edição (clicar e arrastar)

- [ ] **P1. O mapa dos elementos.**
  - **O que o desenho devolve,** com a imagem:
    - a caixa, em pixels, de cada elemento: o nome e os números de cada eixo, a legenda e cada entrada dela, o rótulo
      (a), cada anotação, o inset e o retângulo que ele amplia;
    - a transformação de cada eixo (do dado ao pixel).
  - **De onde vem:** o Matplotlib sabe tudo isso depois do `draw` (`get_window_extent`, `transData`). Hoje o desenho já
    devolve as caixas dos painéis (`paineis`); é estender.
- [ ] **P1. Escolher qualquer elemento pelo clique.**
  - **Ao passar o mouse:** o contorno do elemento.
  - **Ao escolher:** a moldura com as alças, e a coluna da direita na seção dele. Clicar no nome do eixo abre os Eixos
    com o campo do nome em foco.
  - **Pelo teclado:** Tab e Shift+Tab passam de um elemento ao outro; Esc volta à figura.
- [ ] **P1. Arrastar para mudar.**
  - **A legenda,** para qualquer lugar: a posição exata (`bbox_to_anchor`), além dos cantos de hoje.
  - **O rótulo (a) e o nome dos eixos:** o deslocamento, em pt.
  - **As anotações:** o texto, as pontas e o alvo da seta, as bordas da região. São as mesmas alças da Análise
    (`graficos/camada_de_anotacoes.py`), com o eixo do painel.
  - **O inset:** o quadro (mover e esticar) e o trecho que ele amplia (o retângulo no gráfico de fora).
  - **Os limites dos eixos:** arrastar no eixo desloca, e a roda dá zoom. No painel ligado à vista, pergunta antes se
    congela.
  - **As divisões da grade:** arrastar o vão entre dois painéis muda a largura e a altura relativas (`width_ratios`,
    `height_ratios`).
  - **A borda de baixo da página:** muda a altura da figura.
  - **Durante o arrasto,** o Qt desenha o elemento por cima da imagem, a 60 quadros por segundo; ao soltar, o
    Matplotlib redesenha uma vez.
  - **Cada arrasto** é um passo de desfazer.
- [ ] **P1. As guias e o grudar.**
  - **Onde gruda:** nas bordas e nos centros dos eixos e dos outros elementos, e na margem da página. Alt solta.
  - **Pelo teclado:** as setas movem 0,5 pt (com Shift, 5 pt).
- [ ] **P1. Escrever no lugar.**
  - **O duplo clique** num título, num nome de eixo, numa entrada da legenda ou numa anotação abre o campo ali mesmo.
  - **A matemática** (`$\Delta f$`) aparece na prévia enquanto se escreve.
- [ ] **P2. O menu do clique direito** de cada elemento:
  - o estilo dele;
  - esconder;
  - "Como na vista" (volta ao automático);
  - "Ir para a vista" (a Análise, no trecho do painel).
- [ ] **P2. Arrastar uma vista para a página.**
  - **De onde:** da árvore do projeto, ou de uma lista de vistas ao lado das figuras.
  - **Numa célula vazia,** a vista vira um painel ligado; **num painel,** troca a vista dele.
  - **Os painéis:** arrastar um painel sobre outro troca os dois de lugar; esticá-lo pela alça o faz ocupar mais
    células.
- [ ] **P2. A régua e o zoom da página.**
  - **A régua** em mm, em cima e à esquerda, com a margem da coluna da revista desenhada.
  - **O zoom** pela roda com Ctrl. Hoje há só o "tamanho real" e o "caber".

### 5.3 O vetorial fácil

- [ ] **P1. Exportar num gesto.**
  - **Ctrl+E** exporta no último formato e na última pasta da figura, sem o diálogo; o nome sai do nome da figura.
  - **Ctrl+Shift+E** abre as opções.
  - **O botão "Exportar"** vai para a barra da página, não só para o fim da coluna.
- [ ] **P1. Arrastar a página para fora.**
  - **Para onde:** o gerenciador de arquivos, o Inkscape, o LibreOffice, ou o Overleaf no navegador.
  - **O que leva:** o arquivo no formato escolhido, PDF ou SVG.
  - **Como:** um `QDrag` com o arquivo gravado na hora numa pasta temporária.
- [ ] **P1. Copiar como vetorial.**
  - **Hoje** o copiar põe a PNG e o SVG.
  - **Acrescentar o PDF** (`application/pdf`), que o LibreOffice e o Inkscape colam como vetor.
  - **No Windows, o EMF:** o Word cola o EMF como vetor, e o SVG como imagem.
- [ ] **P1. Manter exportada.**
  - **A ideia:** a figura ligada a um arquivo (o PDF que o LaTeX do artigo inclui) é exportada de novo a cada mudança,
    sozinha, com um aviso no canto.
  - **Para quê:** o artigo sempre com a figura de agora.
- [ ] **P2. Exportar todas** as figuras do projeto de uma vez, numa pasta (cada uma no formato dela, ou em PDF e PNG),
  para a entrega do artigo e do relatório.
- [ ] **P2. Os perfis de exportação** por revista, ligados aos modelos de página:
  - o IEEE (PDF com as fontes embutidas, 600 dpi nas partes raster);
  - o Elsevier;
  - o relatório FAPESP;
  - o slide (PNG no dobro do tamanho).
- [ ] **P2. Vários formatos de uma vez** (o PDF e a PNG juntos), e o modelo do nome do arquivo (`{figura}_{data}`).
- [ ] **P3. O pgfplots:** os dados em tabela e o código, editáveis no LaTeX, além do PGF de hoje.

### 5.4 O estilo e a personalização

- [ ] **P1. As paletas dos traços,** aplicadas à figura inteira com um clique (hoje a cor é traço a traço):
  - Okabe–Ito, segura para o daltonismo;
  - a do tema;
  - tons de cinza com tracejados diferentes, para a impressão em preto e branco;
  - viridis amostrada.
- [ ] **P1. Os eixos:**
  - a escala logarítmica em x e em y (hoje só o x do espectro, vindo da vista);
  - esconder a moldura de cima e a da direita;
  - as marcas menores e a direção das marcas em cada eixo;
  - o formato dos números (científico, de engenharia, casas fixas);
  - o segundo eixo com outra unidade (a frequência e a ordem harmônica).
- [ ] **P2. O título do painel e o texto livre.**
  - **O título do painel,** além do rótulo (a).
  - **O texto livre** na figura, fora dos eixos: a seta entre dois painéis, a nota de rodapé.
- [ ] **P2. A legenda:**
  - as colunas, a moldura e o fundo;
  - a ordem das entradas, arrastando na lista;
  - esconder uma entrada;
  - a legenda única para a figura inteira, embaixo e fora dos painéis.
- [ ] **P2. O estilo de um texto** por cima do da figura: o tamanho e o negrito de um título só.
- [ ] **P2. Reaproveitar o estilo.**
  - **"Aplicar o estilo a todas as figuras".**
  - **O modelo de figura:** a grade, o estilo e a página com um nome, para começar a próxima igual.
- [ ] **P3. O LaTeX de verdade no texto** (o `usetex`), com aviso quando ele não está instalado (o PGF já depende
  dele).

### 5.5 Os painéis

- [ ] **P1. Todos os tipos de vista nas figuras,** começando pelos que um artigo pede:
  - **primeiro:**
    - o espectrograma, com a barra de cores;
    - as bandas e os harmônicos, em barras;
    - a qualidade e os eventos, no tempo;
    - o XY e o histograma;
  - **depois:** a sonda (o Bode), a transferência e as métricas.
- [ ] **P2. A grade com tamanhos diferentes:** o peso da linha e da coluna, o vão entre os painéis, e a célula vazia
  de propósito.
- [ ] **P2. O painel de imagem:** a foto da bancada ou o esquema do circuito como o painel (a), ao lado dos gráficos (b)
  e (c), como é comum nos artigos.
- [ ] **P3. A composição livre** (a prancheta): os painéis em qualquer posição, com as guias, para as figuras que a
  grade não faz.

### 5.6 A conferência antes de exportar

- [ ] **P2. O verificador.**
  - **Onde:** avisos ao lado da página, cada um com o "Corrigir".
  - **O que acusa:**
    - uma letra menor que o mínimo da revista (no IEEE, 8 pt);
    - uma linha mais fina que 0,5 pt;
    - uma parte raster abaixo de 300 dpi;
    - duas cores que se confundem em cinza ou no daltonismo (a visão das cores já existe; falta o aviso);
    - um texto por cima de outro;
    - um eixo sem a unidade.

### 5.7 Tirar ou mudar

- [ ] **P1. Abrir a página no "caber".**
  - **O problema:** no "tamanho real", a página de uma coluna (88 mm) ocupa ~330 px no meio de uma área de ~840 px, e
    o resto fica vazio.
  - **A proposta:** abrir no "caber", com um teto de zoom, e o "100 %" (o tamanho real) a um clique, para conferir as
    letras.
- [ ] **P1. Tirar a lista "Modelos" da lateral.**
  - **O problema:** um clique troca a página da figura escolhida, ou cria uma figura. É fácil de clicar sem querer, e a
    lista ocupa metade da lateral.
  - **O lugar dela:**
    - o campo "Modelo" da seção Página, que já existe;
    - o menu do "+" (nova figura), com os modelos e uma miniatura de cada.
- [ ] **P1. As propriedades em abas,** no lugar das nove seções empilhadas numa coluna que rola:
  - **as abas:** Figura, Painel, Elemento e Exportar;
  - **qual abre:** a do que foi escolhido na página;
  - **as seções** lembram se estão abertas.
- [ ] **P2. As miniaturas** das figuras na lista (da última página desenhada), e a ordem arrastando.

### 5.8 A prévia mais rápida

- [ ] **P1. Não redesenhar o que não mudou.**
  - **Guardar a figura do Matplotlib** entre as edições.
  - **Mudar só o artista:** uma cor, um texto ou a legenda muda o artista e desenha de novo.
  - **Hoje** cada mudança monta a página do zero.
- [ ] **P2. Guardar os dados de cada painel** (o que o `colher` junta, pela vista e pela janela): mudar o estilo não
  lê as pirâmides de novo.
- [ ] **P2. Desenhar em duas passadas** durante um ajuste contínuo (girar um número, arrastar): primeiro na metade do
  dpi, logo; depois no dpi da tela.

## 6. A Aquisição

Avaliada só por cima nesta rodada: o que falta conferir na bancada está no P1 do `docs/gui-plan.md`, seção 16.

- [ ] **P2. O resumo da captura no próprio `ler_adc`.**
  - **Hoje:** a conferência rápida do `coletar.sh` (o `od` e o `awk` em cada captura) leva ~0,6 s por captura neste
    computador, e bem mais no Cortex-A8 da BeagleBone.
  - **A proposta:** um modo `--resumo` no `ler_adc.c`, com o RMS, o pico, a saturação e a frequência de cada canal,
    em C.
  - **O ganho:** encurta a espera do operador a cada ponto da calibração e da campanha.
  - **De onde veio o número:** foi o que sobrou de tempo nos testes da coleta de sonda (seção 8).

## 7. O desempenho

Medido nesta avaliação, sem tela (1 440 × 900):

- **a janela:** 0,34 s para criar;
- **a troca de tema,** com o exemplo aberto e dois traços plotados: **2,8 s** para o claro e **4,5 s** de volta ao
  escuro. É o número mais alto da avaliação;
- **a página do exemplo nas Figuras:** 0,36 s na primeira vez e ~0,45 s a cada mudança.

- [ ] **P1. A prévia das figuras** (a seção 5.8): é o que mais se espera hoje.
- [ ] **P1. A depreciação do NumPy 2.5 no PyQtGraph.**
  - **O aviso:** `functions.py`, `d1.shape = ...`, nas vistas de bandas, 9 vezes na suíte.
  - **O risco:** hoje é aviso; numa versão futura do NumPy vira erro, e as bandas param de desenhar.
  - **O que fazer:** acompanhar o PyQtGraph, de onde vem a correção, e, até ela, travar o NumPy abaixo da versão que
    tirar o recurso.
- [ ] **P1. A troca de tema em menos de 0,3 s** (hoje 2,8 a 4,5 s, medida acima).
  - **Primeiro, medir onde vai o tempo** (o `cProfile` na troca): o QSS reaplicado a todos os widgets, os ícones
    redesenhados, os gráficos do PyQtGraph restilizados.
  - **Os caminhos prováveis:**
    - as cores comuns pela `QPalette`, e um QSS só com o que ela não faz;
    - os ícones da cor certa já no cache dos dois temas;
    - a restilização dos gráficos só nas vistas visíveis, e nas outras ao aparecer.
- [ ] **P2. O OpenGL opcional no gráfico** (a seção 3).
- [ ] **P3. O instalador menor** (já na lista da v0.9): ele tem 420 MB.

## 8. Os testes e a CI (feito nesta revisão)

**A medida antes** (a primeira rodada desta revisão):

- 2 893 testes;
- **local** (8 núcleos): 5 min 4 s, com 2 130 s somando todos os testes; a interface é 65 % disso;
- **no GitHub:** ~3 min 50 s. O job da interface (180 s de pytest e 35 s de `apt`) ditava o tempo; os outros esperavam
  por ele;
- **o paralelismo** (`-n auto --dist worksteal`) já aproveita bem os núcleos: a soma dividida por 8 dá 266 s, contra
  os 304 s de relógio.

**Depois das mudanças abaixo** (a mesma máquina, a mesma suíte, menos a duplicata):

- **a soma dos testes:** de 2 130 s para 1 873 s (−12 %), e a da interface de 1 386 s para 1 193 s (−14 %);
- **local:** de 5 min 4 s para 4 min 44 s;
- **as partes da interface, local:** 618 e 620 testes, ~1 min 40 s cada;
- **o 3.10 sem os e2e, local:** 2 134 testes em 1 min 34 s;
- **no GitHub:** a conta é a do job mais longo. A interface em duas partes deve ficar em ~1,5 min de pytest cada, e os
  jobs de testes sem os ~35 s do `apt`. Isso só se confirma no próximo envio ao GitHub.

- [x] **A interface em duas partes paralelas na CI.**
  - **A opção:** `--parte K/N` no `tests/conftest.py`, que dá um teste a cada parte, em rodízio pelo nome. A divisão é
    a mesma em todo processo e espalha os testes lentos de um mesmo arquivo.
  - **No workflow:** dois jobs, `scripts/ci.sh interface 1/2` e `2/2`.
- [x] **O `apt` só quando falta.**
  - **As bibliotecas do Qt:** só as que a imagem do runner não tem.
  - **O `zpaq` e o compilador do ARM:** instalados primeiro sem o `apt-get update` (~25 s), que só roda se a lista da
    imagem não os acha.
- [x] **O Python 3.10 sem os e2e e sem o `apt`.**
  - **Por quê:** os e2e rodam os scripts de shell e os programas de fora, que não mudam com o Python. O 3.13 os roda, e
    os testes no mesmo processo cobrem o 3.10.
  - **Onde:** no GitHub e no `scripts/ci.sh` local.
- [x] **O `gc.collect()` só quando sobra uma janela.**
  - **Antes:** a limpeza depois de cada teste da interface o chamava sempre, e com o heap cheio no meio da suíte ele
    custava ~0,2 s por teste.
  - **Agora:** só quando um ciclo segura uma janela; os outros ciclos o gc automático junta sozinho.
- [x] **As capturas falsas da coleta de sonda 3 vezes menores:** o arquivo foi de 38 s para 28 s, com os 114 testes
  iguais.
- [x] **Uma duplicata tirada:** a queda e a retomada da transferência pela tela estavam em dois arquivos
  (`test_gui_arquivos` e `test_gui_simulador`); ficou uma, com as conferências das duas.
- [x] **O teste "a interface não trava" com um limite que faz sentido.**
  - **A falha:** acusava um tique de 266 ms contra 250 ms sob a carga da suíte.
  - **Agora:** travar é passar de 1 s parado, e só um tique pode passar de 250 ms.
- [ ] **P1. O `test_o_pacote_reproduzivel_pela_janela` ainda é instável.**
  - **O que acontece:** numa das três rodadas completas desta revisão, a figura refeita pelo script do pacote saiu com
    1,7 % dos pixels diferentes (em 20/11 foram 1,8 %). Sozinho e nas outras rodadas, passa.
  - **A trava de 26/11** (um desenho com o Matplotlib por vez) não resolveu tudo.
  - **Descartado:** o `agg.path.chunksize` que o `supraharmonicos/plotagem.py` muda no processo inteiro ao ser
    importado. As figuras do teste têm menos pontos que um pedaço.
  - **Os próximos passos:**
    - guardar as duas imagens quando o teste falha, numa pasta que a rodada seguinte não apaga;
    - desenhar a figura do pacote sobre o `rcParams` padrão, e não sobre o do processo (o script do pacote roda num
      processo limpo).
- [ ] **P2. O tempo do boot no simulador por teste.**
  - **Hoje:** os testes de reinício levam ~15 s cada, por causa dos 6 s do boot e dos 4 s da PRU do simulador.
  - **O que fazer:** deixar esses tempos configuráveis por teste e encurtá-los onde a ordem dos eventos não muda.
- [ ] **P2. A cobertura também do `sh_analyzer_gui` e do `sh_placa`** (já na lista da v0.9).

## 9. Remover ou simplificar (o resumo)

- **A lista "Modelos" na lateral das Figuras** (seção 5.7).
- **As nove seções empilhadas das propriedades da figura**, que viram abas (seção 5.7).
- **A duplicata da retomada da transferência** nos testes (feito, seção 8).
- **O `apt-get update` e as ferramentas do `apt`** onde nada as usa na CI (feito, seção 8).
- **O nome "Notas" para o caderno de bancada**, ao lado do Caderno de notas (seção 4).
