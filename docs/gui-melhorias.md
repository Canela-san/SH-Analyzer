# As melhorias da interface: a avaliação da v0.9.1 (28/11/2026)

> **Histórico (05/12/2026).** Este documento não é mais atualizado: o roteiro é o [`docs/master-plan.md`](master-plan.md), e o que ficou aberto aqui está na seção 9 dele.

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

**A lista inteira está feita** (a P1 em 28/11, a P2 e a P3 em 29/11, na v1.0; cada item diz como, e o que ficou de
fora). A troca de tema caiu de 2,8–4,5 s para ~0,5 s na P1 e para ~0,27 s na P2 (a seção 7). Fica uma coisa: **o
teste instável do pacote reproduzível** ganhou as duas medidas, mas ainda é preciso ver se a falha volta (seção 8).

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

- [x] **P1. O alfinete ("Fixar") no título de cada painel.**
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
  - **Feito (28/11):** `componentes/painel_solto.py`. O alfinete fica no título de cada painel (o Projeto, o Inspetor,
    o de baixo e o Caderno), com o menu dos modos (fixo, por cima, recolher ao clicar fora) e dos lados. O painel
    solto é uma moldura filha da janela, por cima do centro, com a sombra pintada, o tamanho pela borda de dentro e o
    lado pelo arrasto do título; o duplo clique fixa. O estado fica nas preferências (`paineis/<nome>`), e o "Voltar
    ao layout padrão" o volta.
  - **Ficou de fora:** o trilho do painel solto fica no lado de casa dele; o painel de baixo só fica solto embaixo.
- [x] **P2. O painel solto translúcido** (85 a 100 %), que fica mais transparente enquanto o mouse está no gráfico.
  - **Feito (28/11):** a opacidade no menu do painel solto (85 a 100 %); com o mouse no gráfico, ele fica mais
    transparente, e volta ao sair.
- [x] **P2. Uma vista numa janela própria,** para o segundo monitor: a aba arrastada para fora vira uma janela com o
  gráfico e volta ao fechar. Serve a quem mede com o gráfico num monitor e as tabelas no outro.
  - **Feito (28/11):** a aba arrastada para fora da barra, o menu da aba ou "Abrir a vista numa janela própria".
    A aba fica, e a célula mostra o aviso com o "Trazer de volta"; fechar a janela traz a vista de volta, e a vista
    que sai do projeto fecha a janela dela.

## 2. A janela e o uso geral

- [x] **O "Sobre"** (nas Configurações, na paleta e no clique na versão da barra de status). Mostra:
  - a versão;
  - os créditos (Gabriel Canela, @Canela-san) e o repositório;
  - a licença e as notas da versão;
  - copiar a citação;
  - copiar as informações do sistema, para relatar um problema.

  O `CITATION.cff` estava na 0.9.0 na release da 0.9.1; agora um teste o prende à versão do `pyproject.toml`.
- [x] **P1. Os acertos pequenos** achados nas capturas:
  - **a "Taxa medida" no Inspetor** sai sem o separador de milhar ("399998,72 Hz"), ao lado da "Taxa total" com ele
    ("400 000 Hz"): o `numero` da interface agrupa o `"d"` e não o `".2f"`;
  - **o "Início"** sai no ISO cru ("2026-11-28T20:20:57+00:00"): a data e a hora locais, com o fuso, e o UTC na dica;
  - **o sinal de menos** dos números dos eixos da Análise é o hífen ("-50"); nas figuras é o "−" de verdade.
  - **Feito (28/11):** a "Taxa medida" com o separador de milhar (o `formatar_campo` agrupa os `.Nf` a partir de
    10 000); o "Início" na data e na hora locais com o fuso (`formatar_data_hora`), e o UTC na dica.
  - **O sinal de menos era um falso achado:** os eixos da Análise já usam o "−" (U+2212); a fonte mono o desenha
    curto, e na captura ele parecia o hífen.
- [x] **P1. O modo foco** (F11): esconde a barra de cima, os painéis e a barra de status, e o gráfico ocupa a tela;
  Esc volta. Serve à apresentação e à análise fina.
  - **Feito (28/11):** no menu Exibir e na paleta; esconde a barra, a barra de status, os painéis e os trilhos e põe a
    janela em tela cheia; F11 ou Esc voltam ao que era.
- [x] **P1. As disposições salvas** ("Medição", "Análise", "Apresentação"), com nome, num menu e na paleta. Cada uma
  guarda os painéis abertos, os tamanhos, os soltos e a grade das vistas. Hoje há só o "Layout padrão".
  - **Feito (28/11):** `componentes/disposicoes.py`. "Salvar a disposição…" pede o nome e guarda o estado dos docks,
    os modos dos painéis soltos e a grade das vistas; o submenu "Disposições da janela" e a paleta as aplicam, e cada
    uma se apaga pelo submenu.
- [x] **P2. O histórico do desfazer:** os passos num menu do botão de desfazer (ou num painel, o `QUndoView`), para
  voltar vários de uma vez.
  - **Feito (28/11):** no botão de desfazer (segurar ou clique direito) e no Ctrl+Alt+Z: os passos numa lista, e
    o clique volta ou refaz vários de uma vez.
- [x] **P2. A ordem das abas** arrastando, como um passo de desfazer. Hoje é fixa: a ordem das vistas no projeto.
  - **Feito (28/11):** o arrasto da aba é um `MoverVista` (um passo de desfazer), e a árvore do projeto acompanha.
- [x] **P2. Os atalhos editáveis** nas Configurações, com o aviso de conflito. O diálogo dos atalhos já lista todos;
  falta mudar e guardar.
  - **Feito (28/11):** nas Configurações, com o aviso de conflito e o "Trocar"; guardados e aplicados na partida,
    e o "Mudar os atalhos…" no Ctrl+/.
- [x] **P2. "O que há de novo"** na primeira abertura depois de uma atualização: as notas da versão (as do
  `empacotamento/notas-da-versao.md`, que já vão com a release) num cartão que fecha.
  - **Feito (28/11):** o cartão depois de uma atualização, com o `recursos/novidades.md` (um teste o confere
    contra as notas da release).
- [x] **P2. A escala da interface** (90 a 150 %, Ctrl+= e Ctrl+−), para o monitor 4K e para o projetor. Hoje há só a
  densidade.
  - **Feito (28/11):** 90 a 150 %, pelo Ctrl+= e Ctrl+− e nas Configurações.
  - **Ficou de fora:** a escala vale ao reabrir (o "Reabrir agora" das Configurações), e não na hora: o Qt só a
    lê na partida.
- [x] **P2. A busca na paleta além dos comandos:** as vistas, os traços, as anotações e as páginas do caderno; o
  Enter leva até eles.
  - **Feito (28/11):** a paleta busca as vistas, os traços, as anotações e as páginas do caderno, e o Enter leva
    até eles.
- [x] **P3. A cor de acento** nas Configurações e um tema de alto contraste.
  - **Feito (29/11):** Configurações → Aparência: seis cores de acento (o céu, o da marca, e o índigo, o violeta, o
    rosa, o esmeralda e o grafite; sem o âmbar, que é o do destaque) e o contraste do sistema, normal ou alto (o
    fundo preto ou branco, o texto puro, as bordas e a grade marcadas). Valem nos dois temas e na hora; cada
    combinação passa pelas contas do tema (`tests/gui/test_gui_aparencia_p3.py`). O "do sistema" segue a opção de
    acessibilidade do sistema operacional (o Qt 6.10 em diante a lê).
- [x] **P3. Reabrir o último projeto** na partida, como opção.
  - **Feito (29/11):** Configurações → Pastas → "Reabrir o último projeto ao abrir o SH-Analyzer" (desligado por
    padrão). O arquivo pedido (o duplo clique num `.shproj`) e a recuperação de uma queda vêm antes; o recente que
    sumiu deixa a partida vazia, sem erro.

## 3. A Análise

- [x] **P1. A lista das anotações,** numa aba do painel de baixo: as da vista, com o tipo, o texto e onde estão. O
  clique leva até a anotação. Os grupos (as camadas) se mostram e se escondem juntos, e há o "travar todas".
  - **Feito (28/11):** a aba "Anotações" do painel de baixo (`areas/analise/lista_de_anotacoes.py`): a árvore por
    grupo, a caixa que mostra e esconde (a escondida não vai para a figura), o clique que leva até ela, o "Travar
    todas", o "Mostrar todas" e o "Pôr no grupo…". Os campos `oculta` e `grupo` vão com o projeto.
- [x] **P1. O alvo que gruda no dado:** com Shift (ou sempre, nas preferências), a ponta da seta e o marcador grudam
  na amostra mais próxima do traço, ou no pico do espectro.
  - **Feito (28/11):** a seta e o marcador grudam na amostra mais perto (no espectro, no máximo local) a menos de 24
    px; o botão de mira da barra das anotações o deixa sempre ligado, e o Ctrl inverte na hora.
- [x] **P2. A anotação de medida:** a amplitude, o RMS ou a THD do trecho, que se recalcula quando a cadeia do traço
  muda.
  - **Feito (28/11):** o tipo "medida" (`dados/medida_da_anotacao.py`): o RMS, o RMS sem o DC, o pico a pico, o
    pico, a média, a f₁ ou a THD do trecho, das amostras com a cadeia do traço e refeita quando ela muda; na Análise
    e na figura.
- [x] **P2. Os modelos de anotação** (carimbos): um estilo salvo com nome, como os modelos de estilo das figuras, e o
  "Aplicar às escolhidas".
  - **Feito (28/11):** os carimbos (`areas/analise/carimbos.py`): o estilo salvo com nome, no botão da barra das
    anotações e no menu da anotação, aplicado às escolhidas.
- [x] **P2. Copiar e colar anotações** entre vistas e projetos (a área de transferência com o JSON delas).
  - **Feito (28/11):** Ctrl+C e Ctrl+V no gráfico, ou o menu: o JSON delas como texto na área de transferência
    (entre vistas, projetos e instâncias do aplicativo).
- [x] **P3. O gráfico por OpenGL**, como opção, para muitos traços ao vivo (o PyQtGraph 0.14 já traz).
  - **Feito (29/11), na P2 da seção 7:** Configurações → Números → "OpenGL nos gráficos".

## 4. O caderno de notas

- [x] **P1. Por cima por padrão** (a seção 1).
  - **Feito (28/11):** o Caderno nasce solto, por cima, à direita, com 420 px e o "x" de fechar.
- [x] **P1. Um "caderno" só.**
  - **O problema:** o projeto tem a seção "Notas" (o caderno de bancada da sessão, no `anotacoes.md`), e agora há o
    Caderno de notas. São nomes parecidos para coisas em lugares diferentes, e o pedido do caderno já notou a coincidência.
  - **A proposta:** o caderno de bancada vira uma página do Caderno ("Bancada · 28/11", só acrescentada, como hoje), e
    a seção "Notas" da árvore leva a ela. Se as duas coisas precisarem ficar separadas, a de bancada passa a se chamar
    "Diário de bancada".
  - **Feito (28/11), pelo segundo caminho:** o caderno de bancada da sessão virou "Diário de bancada" na interface (a
    árvore, a Captura, o diagnóstico, os logs e o inspetor). O `anotacoes.md` e o título dele no arquivo ficam os
    mesmos, os do `sessao_lab.sh`.
- [x] **P1. A matemática na página formatada:** `$...$` e `$$...$$` desenhados pelo mathtext do Matplotlib, que o
  aplicativo já tem.
  - **Feito (28/11):** `componentes/matematica.py`. Fora do código, com a regra do `$` do Pandoc; a fórmula que o
    mathtext não entende fica escrita.
- [x] **P2. As notas do projeto:** uma página que vai com o projeto (ao lado do `.shproj`), além das páginas soltas
  da pasta de dados.
  - **Feito (28/11):** a página ao lado do `.shproj` (com as imagens numa pasta ao lado dela), fixa no alto da
    lista do caderno e na paleta. Só aparece com o projeto salvo num arquivo.
- [x] **P2. Exportar a página** em PDF ou HTML, com as imagens, e com as referências como texto legível (o relatório da
  captura já faz o PDF).
  - **Feito (28/11):** em PDF e em HTML (as imagens dentro, como `data:`), com as fórmulas desenhadas e as
    referências como texto. A fórmula da página formatada sumia (o Markdown do Qt descarta a imagem sem o texto
    alternativo): ela tem um agora.
- [x] **P2. As referências de volta:** no Inspetor da vista, "citada em 2 páginas do caderno", com o link.
  - **Feito (28/11):** "citada em N páginas do caderno" no Inspetor da vista, com o link para cada página.
- [x] **P3. Um editor de tabelas:** Tab para a próxima célula, e as colunas alinhadas sozinhas.
  - **Feito (29/11):** `dados/tabela_markdown.py`. Numa tabela do caderno, o Tab alinha as colunas (cada uma da
    largura da maior célula, com o alinhamento da linha de separação: `:---`, `---:`, `:---:`) e vai à próxima
    célula, com o texto dela selecionado; da última, abre uma linha nova. O Shift+Tab volta; o Enter põe uma linha
    embaixo, e na última linha vazia acaba a tabela. Cada alinhamento é um passo do desfazer.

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

- [x] **P1. O mapa dos elementos.**
  - **O que o desenho devolve,** com a imagem:
    - a caixa, em pixels, de cada elemento: o nome e os números de cada eixo, a legenda e cada entrada dela, o rótulo
      (a), cada anotação, o inset e o retângulo que ele amplia;
    - a transformação de cada eixo (do dado ao pixel).
  - **De onde vem:** o Matplotlib sabe tudo isso depois do `draw` (`get_window_extent`, `transData`). Hoje o desenho já
    devolve as caixas dos painéis (`paineis`); é estender.
  - **Feito (28/11):** `dados/mapa_da_pagina.py`. O desenho devolve os eixos (com a conversão entre o pixel e o dado),
    o rótulo, os nomes dos eixos, a legenda e cada entrada, cada anotação, o inset, as divisões da grade e a borda de
    baixo.
- [x] **P1. Escolher qualquer elemento pelo clique.**
  - **Ao passar o mouse:** o contorno do elemento.
  - **Ao escolher:** a moldura com as alças, e a coluna da direita na seção dele. Clicar no nome do eixo abre os Eixos
    com o campo do nome em foco.
  - **Pelo teclado:** Tab e Shift+Tab passam de um elemento ao outro; Esc volta à figura.
  - **Feito (28/11):** o contorno ao passar, as alças ao escolher, a aba e o campo do elemento. O campo aparece sem
    tirar o foco da página, para as setas continuarem movendo o escolhido.
- [x] **P1. Arrastar para mudar.**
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
  - **Feito (28/11):** a legenda (vira "livre"), o rótulo e os nomes dos eixos (em pt; o pacote reproduzível os
    refaz), a anotação inteira, o inset (mover e esticar pelo canto), os limites (arrastar os dados; Ctrl e a roda
    ampliam), as divisões da grade e a borda de baixo. A tela mostra o arrasto, e o soltar é um passo de desfazer
    (`areas/figuras/edicao_na_pagina.py`).
  - **Ficou de fora:** as alças de cada ponta da anotação e o trecho que o inset amplia (os dois ficam nos campos). Os
    limites do painel não mudam a vista; por isso o arrasto não pergunta se congela.
- [x] **P1. As guias e o grudar.**
  - **Onde gruda:** nas bordas e nos centros dos eixos e dos outros elementos, e na margem da página. Alt solta.
  - **Pelo teclado:** as setas movem 0,5 pt (com Shift, 5 pt).
  - **Feito (28/11):** as guias nas bordas e no meio dos eixos e do inset e no meio da página, a menos de 5 px; Alt
    solta; as setas movem 0,5 pt (Shift, 5 pt).
- [x] **P1. Escrever no lugar.**
  - **O duplo clique** num título, num nome de eixo, numa entrada da legenda ou numa anotação abre o campo ali mesmo.
  - **A matemática** (`$\Delta f$`) aparece na prévia enquanto se escreve.
  - **Feito (28/11):** o duplo clique (ou Enter, ou F2) abre o campo ali mesmo, com a prévia da matemática embaixo;
    Enter grava, Esc desiste. Na entrada da legenda, muda o nome do traço no painel.
- [x] **P2. O menu do clique direito** de cada elemento:
  - o estilo dele;
  - esconder;
  - "Como na vista" (volta ao automático);
  - "Ir para a vista" (a Análise, no trecho do painel).
  - **Feito (28/11):** o estilo, esconder, "Como na vista" e "Ir para a vista" (a Análise, no trecho do painel),
    em cada elemento da página.
- [x] **P2. Arrastar uma vista para a página.**
  - **De onde:** da árvore do projeto, ou de uma lista de vistas ao lado das figuras.
  - **Numa célula vazia,** a vista vira um painel ligado; **num painel,** troca a vista dele.
  - **Os painéis:** arrastar um painel sobre outro troca os dois de lugar; esticá-lo pela alça o faz ocupar mais
    células.
  - **Feito (28/11):** da árvore do projeto ou da lista "Vistas" ao lado das figuras; a célula vazia vira um
    painel, e o painel troca de vista. O Shift+arrasto troca dois painéis de lugar e, pelo canto, os estica.
- [x] **P2. A régua e o zoom da página.**
  - **A régua** em mm, em cima e à esquerda, com a margem da coluna da revista desenhada.
  - **O zoom** pela roda com Ctrl. Hoje há só o "tamanho real" e o "caber".
  - **Feito (28/11):** a régua em mm em cima e à esquerda, com a coluna da revista marcada, e o zoom livre pelo
    Ctrl e a roda (25 a 300 %).

### 5.3 O vetorial fácil

- [x] **P1. Exportar num gesto.**
  - **Ctrl+E** exporta no último formato e na última pasta da figura, sem o diálogo; o nome sai do nome da figura.
  - **Ctrl+Shift+E** abre as opções.
  - **O botão "Exportar"** vai para a barra da página, não só para o fim da coluna.
  - **Feito (28/11):** o Ctrl+E e o "Exportar" da barra da página gravam no último arquivo da figura (a primeira vez
    pergunta); o Ctrl+Shift+E abre a aba Exportar.
- [x] **P1. Arrastar a página para fora.**
  - **Para onde:** o gerenciador de arquivos, o Inkscape, o LibreOffice, ou o Overleaf no navegador.
  - **O que leva:** o arquivo no formato escolhido, PDF ou SVG.
  - **Como:** um `QDrag` com o arquivo gravado na hora numa pasta temporária.
  - **Feito (28/11):** a alça "Arrastar" da barra da página leva o arquivo (o PDF, ou o vetorial escolhido) gravado
    numa pasta temporária.
- [x] **P1. Copiar como vetorial.**
  - **Hoje** o copiar põe a PNG e o SVG.
  - **Acrescentar o PDF** (`application/pdf`), que o LibreOffice e o Inkscape colam como vetor.
  - **No Windows, o EMF:** o Word cola o EMF como vetor, e o SVG como imagem.
  - **Feito (28/11):** o copiar põe também o PDF.
  - **Ficou de fora:** o EMF no Windows (pede o formato nativo da área de transferência, o `CF_ENHMETAFILE`).
- [x] **P1. Manter exportada.**
  - **A ideia:** a figura ligada a um arquivo (o PDF que o LaTeX do artigo inclui) é exportada de novo a cada mudança,
    sozinha, com um aviso no canto.
  - **Para quê:** o artigo sempre com a figura de agora.
  - **Feito (28/11):** a caixa "Manter exportada" da aba Exportar liga a figura a um arquivo, gravado de novo 1,5 s
    depois de cada mudança da figura ou da vista ligada. A ligação vai com o projeto, e ligar e desligar são passos de
    desfazer.
- [x] **P2. Exportar todas** as figuras do projeto de uma vez, numa pasta (cada uma no formato dela, ou em PDF e PNG),
  para a entrega do artigo e do relatório.
  - **Feito (28/11):** "Exportar todas" numa pasta, cada figura pelo perfil escolhido (ou pelo do modelo da
    página dela), com um aviso só no fim e os nomes sem repetir.
- [x] **P2. Os perfis de exportação** por revista, ligados aos modelos de página:
  - o IEEE (PDF com as fontes embutidas, 600 dpi nas partes raster);
  - o Elsevier;
  - o relatório FAPESP;
  - o slide (PNG no dobro do tamanho).
  - **Feito (28/11):** `dados/perfis_de_exportacao.py`: o IEEE (PDF, 600 dpi), a Elsevier (PDF e TIFF de
    600 dpi), o relatório FAPESP (PDF e PNG de 300 dpi) e o slide (PNG de 192 dpi), cada um ligado aos modelos de
    página.
- [x] **P2. Vários formatos de uma vez** (o PDF e a PNG juntos), e o modelo do nome do arquivo (`{figura}_{data}`).
  - **Feito (28/11):** os formatos que saem junto com o escolhido, e o modelo do nome (`{figura}`, `{data}`,
    `{hora}`, `{formato}`, `{dpi}`, `{projeto}`, `{n}`), com o aviso do campo que não existe.
- [x] **P3. O pgfplots:** os dados em tabela e o código, editáveis no LaTeX, além do PGF de hoje.
  - **Feito (29/11):** o formato "pgfplots" da exportação (`dados/pgfplots.py`): um `axis` por eixo, no mesmo lugar e
    tamanho da página (em mm), com os limites, a escala, as marcas, os nomes, o rótulo e o título; cada curva
    reduzida numa tabela CSV na pasta `<nome>-dados` ao lado (copiada, a figura leva os dados dentro do `.tex`); as
    regiões, as barras, as áreas, os textos com as setas e a legenda. Os números o pgfplots escreve, com a letra do
    documento e a vírgula do idioma. Os testes compilam o `.tex` com o pdflatex.
  - **Ficou de fora:** o painel de imagem (um comentário no arquivo diz para pôr a imagem com `\includegraphics`) e as
    linhas de ligação do inset.

### 5.4 O estilo e a personalização

- [x] **P1. As paletas dos traços,** aplicadas à figura inteira com um clique (hoje a cor é traço a traço):
  - Okabe–Ito, segura para o daltonismo;
  - a do tema;
  - tons de cinza com tracejados diferentes, para a impressão em preto e branco;
  - viridis amostrada.
  - **Feito (28/11):** as quatro, no campo "Paleta" do estilo; o estilo de um traço no painel ainda ganha da paleta.
- [x] **P1. Os eixos:**
  - a escala logarítmica em x e em y (hoje só o x do espectro, vindo da vista);
  - esconder a moldura de cima e a da direita;
  - as marcas menores e a direção das marcas em cada eixo;
  - o formato dos números (científico, de engenharia, casas fixas);
  - o segundo eixo com outra unidade (a frequência e a ordem harmônica).
  - **Feito (28/11):** a escala do x e do y (o espectro em log nos dois), o formato dos números do y, as marcas
    menores e a ordem harmônica num segundo x em cima do espectro (50 ou 60 Hz). A moldura de quatro lados já existia.
  - **Ficou de fora:** a direção das marcas eixo a eixo (ela vale para a figura inteira).
- [x] **P2. O título do painel e o texto livre.**
  - **O título do painel,** além do rótulo (a).
  - **O texto livre** na figura, fora dos eixos: a seta entre dois painéis, a nota de rodapé.
  - **Feito (29/11):** o título do painel (no meio, ao lado do rótulo) e os textos livres da figura, com a seta
    opcional; na página, eles se arrastam e se editam no lugar. O pacote reproduzível os refaz.
- [x] **P2. A legenda:**
  - as colunas, a moldura e o fundo;
  - a ordem das entradas, arrastando na lista;
  - esconder uma entrada;
  - a legenda única para a figura inteira, embaixo e fora dos painéis.
  - **Feito (29/11):** as colunas, a moldura, o fundo, a ordem arrastando na lista e as entradas escondidas (a
    caixa de cada uma); a legenda única da figura, embaixo e fora dos painéis.
- [x] **P2. O estilo de um texto** por cima do da figura: o tamanho e o negrito de um título só.
  - **Feito (29/11):** o tamanho e o peso do rótulo, do título e dos nomes dos eixos de um painel, por cima do
    estilo da figura.
- [x] **P2. Reaproveitar o estilo.**
  - **"Aplicar o estilo a todas as figuras".**
  - **O modelo de figura:** a grade, o estilo e a página com um nome, para começar a próxima igual.
  - **Feito (29/11):** "Aplicar o estilo a todas as figuras" num passo do desfazer, e os modelos de figura (a
    grade, o estilo, a página e os textos, sem os dados) na seta do "+".
- [x] **P3. O LaTeX de verdade no texto** (o `usetex`), com aviso quando ele não está instalado (o PGF já depende
  dele).
  - **Feito (29/11):** "LaTeX de verdade no texto", no Estilo: o texto inteiro composto pelo LaTeX instalado (o
    `latex`, o `dvipng` e o cm-super), em Times ou Helvetica, com os especiais fora da matemática escapados e os
    símbolos dos nomes automáticos (o µ, o Ω, o espaço fino) no preâmbulo. Sem o LaTeX, ou com um texto que ele
    recusa, a figura sai pelo mathtext, e a conferência avisa (o "Corrigir" volta ao mathtext).
  - **Ficou de fora:** o pacote reproduzível recusa a figura com o LaTeX de verdade, com a razão.

### 5.5 Os painéis

- [x] **P1. Todos os tipos de vista nas figuras,** começando pelos que um artigo pede:
  - **primeiro:**
    - o espectrograma, com a barra de cores;
    - as bandas e os harmônicos, em barras;
    - a qualidade e os eventos, no tempo;
    - o XY e o histograma;
  - **depois:** a sonda (o Bode), a transferência e as métricas.
  - **Feito (28/11):** os 11 tipos entram pelo gráfico que a vista mostra, lido do PyQtGraph
    (`areas/figuras/extrair.py` → `dados/grafico_generico.py`) e refeito no estilo da figura, com as cores do tema
    claro.
  - **Ficou de fora:** o painel congelado desses tipos não desenha (avisa); o pacote reproduzível recusa a imagem (o
    espectrograma) e o preenchimento entre curvas, com a razão.
- [x] **P2. A grade com tamanhos diferentes:** o peso da linha e da coluna, o vão entre os painéis, e a célula vazia
  de propósito.
  - **Feito (29/11):** os pesos das linhas e das colunas, o vão entre os painéis (em mm, na aba Figura) e a
    célula vazia de propósito, tracejada na página (só na tela) à espera de uma vista.
- [x] **P2. O painel de imagem:** a foto da bancada ou o esquema do circuito como o painel (a), ao lado dos gráficos (b)
  e (c), como é comum nos artigos.
  - **Feito (29/11):** "Imagem…" na aba do painel (PNG, JPEG ou TIFF): a imagem na proporção dela, sem eixos; o
    arquivo que sumiu vira um aviso no painel.
  - **Ficou de fora:** o pacote reproduzível recusa a figura com uma imagem, com a razão.
- [x] **P3. A composição livre** (a prancheta): os painéis em qualquer posição, com as guias, para as figuras que a
  grade não faz.
  - **Feito (29/11):** "Composição livre", na aba Figura. Ligada, cada painel fica onde estava (a área dos dados vira
    a caixa dele, `Painel.caixa`); o Shift+arrasto o move para qualquer lugar e, pelo canto de baixo à direita, muda o
    tamanho, com as guias nas bordas e no meio dos outros painéis e no meio da página (o Alt solta delas). A vista
    solta fora dos painéis vira um painel ali. Desligada, a grade volta, e as caixas ficam guardadas.
  - **Ficou de fora:** na prancheta não há o vão nem os eixos compartilhados (cada painel tem os números dele).

### 5.6 A conferência antes de exportar

- [x] **P2. O verificador.**
  - **Onde:** avisos ao lado da página, cada um com o "Corrigir".
  - **O que acusa:**
    - uma letra menor que o mínimo da revista (no IEEE, 8 pt);
    - uma linha mais fina que 0,5 pt;
    - uma parte raster abaixo de 300 dpi;
    - duas cores que se confundem em cinza ou no daltonismo (a visão das cores já existe; falta o aviso);
    - um texto por cima de outro;
    - um eixo sem a unidade.
  - **Feito (29/11):** `dados/verificador.py` e a conferência embaixo da página, refeita a cada desenho inteiro
    (o raster, também quando a exportação muda). O "Corrigir" sobe a letra e a linha ao mínimo, troca a paleta
    (os tons e os tracejados nos perfis que se imprimem; a de Okabe e Ito no daltonismo) e o dpi da exportação; os
    outros avisos têm o "Mostrar", que escolhe o painel.
  - **Os limites:** a letra mínima de cada perfil (IEEE e FAPESP 8 pt, Elsevier 7 pt, slide 14 pt); o cinza só nos
    perfis que vão ao papel; o slide sem o mínimo de dpi. O texto sobreposto e o eixo sem a unidade não têm
    conserto automático. Os números das marcas do estilo padrão (7 pt) ficam abaixo dos 8 pt do IEEE: o aviso
    aparece na figura nova, e o "Corrigir" resolve.

### 5.7 Tirar ou mudar

- [x] **P1. Abrir a página no "caber".**
  - **O problema:** no "tamanho real", a página de uma coluna (88 mm) ocupa ~330 px no meio de uma área de ~840 px, e
    o resto fica vazio.
  - **A proposta:** abrir no "caber", com um teto de zoom, e o "100 %" (o tamanho real) a um clique, para conferir as
    letras.
  - **Feito (28/11):** com o teto de 2×; o "100 %" a um clique, e a escolha fica lembrada.
- [x] **P1. Tirar a lista "Modelos" da lateral.**
  - **O problema:** um clique troca a página da figura escolhida, ou cria uma figura. É fácil de clicar sem querer, e a
    lista ocupa metade da lateral.
  - **O lugar dela:**
    - o campo "Modelo" da seção Página, que já existe;
    - o menu do "+" (nova figura), com os modelos e uma miniatura de cada.
  - **Feito (28/11):** os modelos foram para a seta do "+", com a miniatura de cada.
- [x] **P1. As propriedades em abas,** no lugar das nove seções empilhadas numa coluna que rola:
  - **as abas:** Figura, Painel, Elemento e Exportar;
  - **qual abre:** a do que foi escolhido na página;
  - **as seções** lembram se estão abertas.
  - **Feito (28/11):** as quatro abas; o clique num painel abre a dele, e o num elemento, a do elemento. As seções
    fecham pela seta e ficam lembradas.
- [x] **P2. As miniaturas** das figuras na lista (da última página desenhada), e a ordem arrastando.
  - **Feito (29/11):** a miniatura da última página desenhada (antes do primeiro desenho, a da folha do modelo) e
    o arrasto na lista, um `MoverFigura` (um passo do desfazer; a ordem é a do "Exportar todas").

### 5.8 A prévia mais rápida

- [x] **P1. Não redesenhar o que não mudou.**
  - **Guardar a figura do Matplotlib** entre as edições.
  - **Mudar só o artista:** uma cor, um texto ou a legenda muda o artista e desenha de novo.
  - **Hoje** cada mudança monta a página do zero.
  - **Feito (28/11):** `dados/retoque.py`. Com os mesmos dados colhidos (a assinatura deles) e o mesmo dpi, uma
    mudança só do estilo dos traços, da legenda dentro do eixo ou dos deslocamentos troca os artistas da página
    guardada e só rasteriza: de 0,19 s para 0,10 s na página do exemplo. A retocada sai igual à desenhada do zero,
    pixel a pixel (`tests/dados/test_gui_retoque.py`). O resto (um texto, os limites, o estilo da figura) monta a página do
    zero.
  - **O que sobra é a rasterização das curvas** (~0,1 s a 200 dpi): o P2 das duas passadas é o próximo passo.
- [x] **P2. Guardar os dados de cada painel** (o que o `colher` junta, pela vista e pela janela): mudar o estilo não
  lê as pirâmides de novo.
  - **Feito (29/11):** a redução M4 de cada curva fica guardada entre os desenhos (as últimas 48, pelas mesmas
    amostras e as mesmas colunas): mudar o estilo não lê as pirâmides de novo. O `colher` em si só junta
    referências.
- [x] **P2. Desenhar em duas passadas** durante um ajuste contínuo (girar um número, arrastar): primeiro na metade do
  dpi, logo; depois no dpi da tela.
  - **Feito (29/11):** num ajuste contínuo que não se retoca, a primeira passada sai na metade do dpi (a página a
    mostra esticada, sem pular de tamanho), e a segunda, no dpi da tela.

## 6. A Aquisição

Avaliada só por cima nesta rodada: o que falta conferir na bancada está no P1 do `docs/gui-plan.md`, seção 16.

- [x] **P2. O resumo da captura no próprio `ler_adc`.**
  - **Hoje:** a conferência rápida do `coletar.sh` (o `od` e o `awk` em cada captura) leva ~0,6 s por captura neste
    computador, e bem mais no Cortex-A8 da BeagleBone.
  - **A proposta:** um modo `--resumo` no `ler_adc.c`, com o RMS, o pico, a saturação e a frequência de cada canal,
    em C.
  - **O ganho:** encurta a espera do operador a cada ponto da calibração e da campanha.
  - **De onde veio o número:** foi o que sobrou de tempo nos testes da coleta de sonda (seção 8).
  - **Feito (29/11):** `ler_adc resumo ARQUIVO.bin` (sem a placa e sem root): uma linha por canal com o mínimo, o
    máximo, a média, o RMS sem o DC, o pico a pico, as saturadas, o ADC mudo e a frequência. O `medir_sinal` e o
    `estatisticas_do_canal` do `coleta/comum.sh` o usam quando o têm (0,21 s → 0,012 s por canal neste
    computador), com o `od` e o `awk` de reserva; `tests/firmware/test_ler_adc_resumo.py` confere os dois iguais.
  - **Falta medir na placa** o ganho no Cortex-A8.

## 7. O desempenho

Medido nesta avaliação, sem tela (1 440 × 900):

- **a janela:** 0,34 s para criar;
- **a troca de tema,** com o exemplo aberto e dois traços plotados: **2,8 s** para o claro e **4,5 s** de volta ao
  escuro. É o número mais alto da avaliação;
- **a página do exemplo nas Figuras:** 0,36 s na primeira vez e ~0,45 s a cada mudança.

**Depois da P1 (28/11):** a troca de tema leva ~0,5 s; nas Figuras, o desenho no dpi da tela leva 0,19 s do zero e
0,10 s no retoque (a seção 5.8). **Depois da P2 (29/11):** a troca de tema leva ~0,27 s.

- [x] **P1. A prévia das figuras** (a seção 5.8): é o que mais se espera hoje.
  - **Feito (28/11):** a seção 5.8.
- [x] **P1. A depreciação do NumPy 2.5 no PyQtGraph.**
  - **O aviso:** `functions.py`, `d1.shape = ...`, nas vistas de bandas, 9 vezes na suíte.
  - **O risco:** hoje é aviso; numa versão futura do NumPy vira erro, e as bandas param de desenhar.
  - **O que fazer:** acompanhar o PyQtGraph, de onde vem a correção, e, até ela, travar o NumPy abaixo da versão que
    tirar o recurso.
  - **Feito (28/11), sem travar o NumPy:** `graficos/remendos.py` troca o `downsample` do PyQtGraph pela mesma conta
    com o `reshape`. O mapa de bandas liga a redução automática (o `setAutoDownsample`, para 18 000 janelas). O
    remendo só entra enquanto o código do PyQtGraph ainda tem a linha depreciada.
- [x] **P1. A troca de tema em menos de 0,3 s** (era 2,8 a 4,5 s, medida acima).
  - **Primeiro, medir onde vai o tempo** (o `cProfile` na troca): o QSS reaplicado a todos os widgets, os ícones
    redesenhados, os gráficos do PyQtGraph restilizados.
  - **Os caminhos prováveis:**
    - as cores comuns pela `QPalette`, e um QSS só com o que ela não faz;
    - os ícones da cor certa já no cache dos dois temas;
    - a restilização dos gráficos só nas vistas visíveis, e nas outras ao aparecer.
  - **Feito em parte (28/11): de 2,8–4,5 s para ~0,5 s** (`tema/aplicar.py`, `_trocar_o_qss`).
  - **O que o `cProfile` mostrou:** o tempo era quase todo o `setStyleSheet` da aplicação (2,6 s) e o `setStyle` do
    Fusion (0,4 s), repetido a cada troca.
  - **A causa:** trocar um QSS da aplicação por outro vai pelo `repolish` da folha de estilo, que percorre os filhos
    de cada widget. Tirar o QSS e pôr o novo cria uma folha nova, num passo por widget (0,2 + 0,3 s). O Fusion agora
    entra uma vez só, e o filtro dos nomes acessíveis sai durante a troca.
  - **A `QPalette` não resolve:** o `palette(...)` dentro do QSS não muda quando a paleta muda (conferido).
  - **O que falta para os 0,3 s:** repolir os 2 344 widgets custa 0,33 s até com um QSS de uma regra só. 1 700 deles
    são das áreas montadas depois da primeira pintura (a Aquisição e as Figuras), escondidas. Sem elas, a troca leva
    0,23 s.
  - **O próximo passo:** montar essas áreas fora da pilha de páginas (sem polir) até a primeira visita, ou dividir as
    seções grandes da Aquisição (Capturar, 540 widgets; Manutenção, 305).
  - **Feito (29/11): de ~0,51 s para ~0,27 s** (a mediana de 7 trocas, sem tela, com o exemplo, um traço e as três
    áreas montadas; sem as Figuras e a Aquisição, 0,25 s). `tema/adormecidas.py`: as páginas escondidas da pilha das
    áreas e da das seções da Aquisição ficam de fora da troca, e são repolidas ao aparecer (o custo sai uma vez, na
    primeira visita depois da troca). O Inspetor da fonte, escondido, se refaz ao aparecer.
  - **O que a medida mostrou:** montar fora da pilha não basta, porque todo widget novo pede para ser polido assim que
    nasce, escondido ou não. E deixar de repolir as escondidas só tirava 0,06 s: o Qt manda o `StyleChange` a todos
    os widgets em cada troca. As duas marcas juntas (não polido e com estilo próprio, só durante a troca) levam aos
    0,27 s. `tests/gui/test_gui_tema_adormecidas.py` confere que a página acordada fica igual à que trocou pelo caminho de
    sempre (as cores, a fonte, o tamanho e o que está escondido de cada widget), também na troca da densidade.
  - **Ficou de fora:** com a Aquisição à frente, as seções escondidas dela também ficam de fora; as abas e as vistas
    da Análise, não (são poucas).
- [x] **P2. O OpenGL opcional no gráfico** (a seção 3).
  - **Feito (29/11):** Configurações → Números → "OpenGL nos gráficos" (desligado por padrão): os gráficos abertos
    trocam de viewport na hora, e os novos nascem com ele; sem um contexto OpenGL, a linha explica e fica
    desligada.
  - **Falta medir** com muitos traços ao vivo, numa placa de vídeo de verdade (os testes rodam sem tela).
- [x] **P3. O instalador menor** (já na lista da v0.9): ele tem 420 MB.
  - **Feito (29/11): de 418 para 384 MB** no Linux (o `.tar.gz`, de 168 para 154 MB), medido com o
    `empacotamento/construir.sh` e as conferências dele. O plugin do teclado virtual do Qt puxava o Qt Quick e o Qml
    inteiros (~20 MB); ele, o plugin de imagem do PDF (com o Qt Pdf), as plataformas sem janelas (eglfs, linuxfb,
    vnc), as traduções do Qt (o aplicativo não as carrega) e o AVIF do Pillow ficam de fora
    (`empacotamento/receita.py`, `fica_de_fora`, com o teste).
  - **Ficou de fora:** tirar a tabela de símbolos das bibliotecas (o `strip` do PyInstaller, mais ~40 MB): no Ubuntu
    22.04 da CI, ele estragou a OpenBLAS do SciPy ("ELF load command address/offset not page-aligned"), que aqui, num
    binutils mais novo, saía inteira. As duas cópias do OpenBLAS (47 MB) também ficam: a do NumPy é a de inteiros de
    64 bits e a do SciPy, a de 32; não são a mesma biblioteca. O Windows não foi medido aqui (a CI o constrói).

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
  - **Os dois passos foram feitos (28/11):**
    - todo desenho de figura parte do `rcParams` com que o Matplotlib abriu, e não do que o processo mudou
      (`estilo_de_partida`);
    - quando o script acusa pixels diferentes, a figura, a refeita e as diferenças em vermelho ficam em
      `.pytest_cache/d/pacote_que_mudou`.
  - **Falta ver** se a falha volta em rodadas completas da CI; se voltar, as imagens dizem onde.
- [x] **P2. O tempo do boot no simulador por teste.**
  - **Hoje:** os testes de reinício levam ~15 s cada, por causa dos 6 s do boot e dos 4 s da PRU do simulador.
  - **O que fazer:** deixar esses tempos configuráveis por teste e encurtá-los onde a ordem dos eventos não muda.
  - **Feito (29/11):** o `TEMPO_DO_BOOT_S` e o `ATRASO_DA_PRU_S` são lidos a cada placa simulada criada; os testes
    de reinício da interface os encurtam para 1 s e 0,5 s (87 s → 63 s nos dois arquivos). O teste da captura que
    espera a PRU fica com os 6 s dela: é a janela que ele confere.
- [x] **P2. A cobertura também do `sh_analyzer_gui` e do `sh_placa`** (já na lista da v0.9).
  - **Feito (29/11):** o `[tool.coverage]` do `pyproject.toml` mede os três pacotes, o `scripts/ci.sh cobertura`
    dá o total de cada um, e o job "cobertura" do GitHub roda pelo botão Run workflow (fora da CI de cada push:
    ele leva mais).

## 9. Remover ou simplificar (o resumo)

- **A lista "Modelos" na lateral das Figuras** (seção 5.7).
- **As nove seções empilhadas das propriedades da figura**, que viram abas (seção 5.7).
- **A duplicata da retomada da transferência** nos testes (feito, seção 8).
- **O `apt-get update` e as ferramentas do `apt`** onde nada as usa na CI (feito, seção 8).
- **O nome "Notas" para o caderno de bancada**, ao lado do Caderno de notas (seção 4).

---

## 10. A avaliação da v1.0 (02/12/2026): a lista nova

**Como foi feita** (o plano da v1.1, `docs/gui-plano-v1.1.md`, seção E): o código relido; cada vista fotografada sem
tela a 1 280 e a 1 920 px nos dois temas (B.5); os gestos das três figuras típicas contados (C.1); o que o plano não
coube na v1.1; e a lista ampla de melhorias da seção G do plano. As prioridades são as de antes (P1: a próxima leva;
P2: depois; P3: com tempo ou pedido). Os itens marcados [x] foram feitos na v1.1.

### 10.1 P1: a próxima leva (a fase G da v1.1)

1. [x] **O zoom de cada vista lembrado no projeto:** o Y das faixas da vista de tempo e o Y do espectro voltam como
   estavam (hoje só o x volta; um projeto reaberto se ajusta ao Y dos dados).
2. [x] **O relatório de um problema num clique:** "Relatar um problema" (a paleta e o menu de Ajuda) junta, num
   `.zip` na pasta escolhida, o registro do aplicativo, o estado dos gráficos (o diagnóstico da A.3), as versões e as
   configurações, sem as capturas nem os textos do projeto.
3. [x] **Os estados vazios com a ação que resolve:** a vista de tempo sem traço tem o botão "Abrir uma captura"; as
   vistas de análise sem a vista de tempo dizem o que fazer.
4. [x] **A mira ligada:** o instante sob o mouse numa faixa aparece como uma linha fina nas outras faixas da vista de
   tempo e nas vistas ligadas a ela no tempo (as bandas, o espectrograma).
5. [x] **Os testes de desempenho deixavam a janela aberta no fim** (o erro no `teardown`).
6. [x] **O espectro de uma janela longa numa tarefa com o andamento e o cancelar:** já era assim (acima de 20 M
   amostras, a conta vai para o painel de tarefas, e cada pedido novo cancela o anterior). Fica conferido.

### 10.2 P2: depois

**As ferramentas novas:**

- **a régua:** arrastar com uma tecla mede Δt e ΔV (ou Δf e ΔdB) sem ligar os cursores;
- **o espectro do trecho num gesto:** escolher um trecho no tempo e ver o espectro dele;
- **o espectrograma ligado ao espectro:** o clique num instante do espectrograma mostra o espectro daquele pedaço;
- **o "comparar capturas" guiado:** duas capturas, o mesmo canal e o mesmo método, e a diferença (hoje é a
  "Diferença" do Exibir do espectro).

**O que a B.6 não cobriu** (as funções de uma vista nas outras):

- os **Picos** na vista de tempo (o máximo e o mínimo de cada ciclo), no espectrograma e na transferência;
- a **Anotação** (A) nas vistas de análise;
- os **cursores de frequência** no espectrograma; os cursores no XY e na transferência;
- o **minimapa** do espectro (de 0 à Nyquist) e o da qualidade (a captura inteira);
- a **escala própria** no XY e **selecionar o traço pelo clique** onde há vários.

**O desempenho e o design:**

- o **teto de memória dos caches** (as pirâmides, as materializações, os espectros), com o ocupado no painel de
  tarefas;
- a **abertura de uma captura de 1 h** medida de novo depois da v1.0;
- a **barra do Instrumento** ainda ocupa três linhas a 1 280 px (as fotos da B.5): o "Escala de", o offset e o V/div
  podem ir para o Exibir;
- a **linha de informação embaixo de cada vista** com o mesmo formato em todas.

### 10.3 P3: com tempo ou pedido

- as **anotações próprias da figura** (a chave do Δf, o texto com fundo); a seta, a região e a cota já vêm das da
  vista;
- a **prévia como imagem** no arrasto de um painel (o C.1 não mostrou espera);
- os **módulos grandes** divididos quando cada um for mexido (`vista_tempo.py`, `vista_espectro.py`, `janela.py`);
- o **contraste das curvas e da grade** conferido no alto contraste (as fotos da B.5 foram nos dois temas comuns);
- os **ícones revistos juntos**, no mesmo traço.

### 10.4 O que as medidas mostraram

- **As fotos (B.5):** nenhuma ferramenta quebra de linha em nenhuma vista, nas duas larguras e nos dois temas; a
  1 280 px, as ferramentas ficam só com o ícone, e a informação da janela da vista de tempo sai para dar espaço.
- **Os gestos (C.1):** o tempo + o espectro, de 4 para 1; o antes/depois em 2 × 2, de ~8 para 1; o espectro com a
  lupa, de 6 para 2, sem digitar limite.
- **Os índices de qualidade (D.1):** de 9 para 19,5 M amostras/s por pedaço, a 400 kS/s.
