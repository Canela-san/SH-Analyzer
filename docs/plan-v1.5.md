# SH-Analyzer: o plano da v1.5 (23/12/2026)

**O andamento:** a onda 1, a dos consertos, saiu na v1.4.8 (a seção 2.5 diz o que mudou no caminho), e a onda 2, a dos
gráficos, na v1.4.9 (a seção 4.6), e a onda 3, a do estúdio, na v1.5.0 (a seção 5.1). As outras duas são uma proposta, à
espera do dono do projeto.

A varredura foi feita sobre a v1.4.7 (commit `636886e`), usando o aplicativo sem tela: cada vista e cada área
fotografada, os números conferidos contra um sinal de resposta conhecida, 4 453 cliques, teclas e ações ao acaso, e o
mesmo uso repetido num computador fraco simulado.

O [plano mestre](master-plan.md) continua valendo para o que ficou aberto nele (a seção 13 lista). Os princípios da seção 2
dele valem aqui também: medir antes e depois, testar, um commit por passo, custo zero, e nenhum dado medido é animado.

---

## 0. Em uma página

**O estado.** A base é sólida: nenhuma das 4 453 ações ao acaso derrubou o programa, e a Análise anda a ~7 ms por quadro
até no computador fraco. O que falta está em quatro lugares:

1. **Havia 23 defeitos confirmados** (seção 2), todos consertados na v1.4.8. Os que mais importavam:
   - três vistas mostram **números errados**: a frequência do Instrumento, o salto de fase das Métricas e a potência do XY;
   - abrir a aba Anotações faz o painel de baixo **cobrir o inspetor** em telas de notebook;
   - os **caches não sabem de que versão são**, e atualizar com o programa aberto o quebra.
2. **A tela de carregamento** tinha o contorno porque o COSMIC define uma variável que desligava o conserto anterior
   (consertado na v1.4.8; os desenhos novos saíram na v1.4.9).
3. **Os gráficos** não ajudavam a mão: o cursor não grudava em nada, e a cor era a única aparência de um traço (feito na
   v1.4.9).
4. **As Figuras** eram um formulário em volta de uma imagem (refeitas na v1.5.0). Cada edição redesenha a página inteira (0,36 s aqui, 0,71 s no
   computador fraco), e não há formas, alinhamento, camadas nem página de tamanho livre.

**A ordem proposta:**

| Onda | O que entrega | Versão |
|---|---|---|
| 1. Os consertos | Os 23 defeitos, a tela de carregamento no lugar e os caches com selo de versão | v1.4.8 |
| 2. Os gráficos | O ímã, o ângulo, a aparência dos traços e as telas de carregamento novas | v1.4.9 |
| 3. O estúdio | As Figuras refeitas: página livre, objetos, alinhamento e a barra no que foi clicado | v1.5.0 |
| 4. O acervo | Símbolos elétricos, modelos prontos, tabelas ligadas aos dados e a exportação por destino | v1.5.1 |
| 5. O dia a dia | A partida mais curta, o modo leve, as telas mais claras e as funções novas | v1.5.2 em diante |

---

## 1. O que foi medido

"Aqui" é o i7-7700HQ do projeto. "Fraco" é o mesmo computador limitado a um núcleo a 40 %.

| O quê | Aqui | Fraco |
|---|---|---|
| Da partida à janela na tela (pelo código, sem o SciPy) | 2,95 s | 7,3 s |
| A tela de carregamento aparece depois de | 0,27 s | não medido |
| O pacote instalado, aberto e fechado sem tela | 4,6 s na primeira vez, 2,4 s nas seguintes | não medido |
| Arrastar 3 ciclos com 2 traços, por quadro | 6,5 ms (11 ms numa tela a 200 %) | 6,4 ms, com pausas de 70 ms |
| Abrir o espectro: a janela fica presa por | 203 ms | 506 ms |
| Trocar o tema: presa por | 270 ms | 603 ms |
| Entrar nas Figuras pela primeira vez: presa por | 201 ms | 1 677 ms |
| A primeira figura aparece em | 3,3 s (0,8 s nas partidas seguintes) | 8,5 s |
| Cada mudança numa figura | 0,36 s | 0,71 s |

Os pesos da partida: importar o `scipy.signal` leva 1,1 s; o `asyncssh`, 0,6 s; o PyQtGraph, 0,6 s; o Matplotlib, 0,6 s.

**O que está bem, e não pede nada:** o firmware compila com os avisos estritos e passa no analisador do GCC (os três avisos
que ele dá são falsos positivos do `dup2`); as 65 páginas do site e do manual não têm link quebrado nem imagem sem texto
alternativo; os textos em inglês acompanham os em português; e os registros do aplicativo instalado não têm erros.

**O que esta varredura não alcança:** a tela de verdade (tudo rodou sem janela), o Windows, o macOS, o GNOME e o KDE, e a
placa ligada. A causa do teste instável (DEF-21) também não foi achada ainda.

---

## 2. Os defeitos achados (DEF)

Todos foram reproduzidos, menos onde a tabela diz o contrário. **P**, **M** e **G** são o tamanho do conserto.

**Todos os desta seção saíram na v1.4.8** (a onda 1, 23/12/2026), cada um com um teste que falhava antes. O que mudou em
relação ao planejado, e o que apareceu no caminho, está na seção 2.5.

### 2.1 Números errados

| Item | O que acontece | A causa | O conserto |
|---|---|---|---|
| **DEF-01** · P | O Instrumento mostra 59,945 Hz numa rede de 60,0055 Hz: erra 61 mHz | `Disparo.periodo_s` é a mediana dos períodos, e a ondulação de 16 kHz faz o cruzamento pular | Uma reta pelos instantes dos disparos. Testada: o erro cai para 0,000 mHz no canal 0 |
| **DEF-02** · M | As Métricas acusam um "salto de fase" de 10,6 amostras no exemplo, que é contínuo. Até um seno puro de 60 Hz dá 8 | `verificar_continuidade` corta o sinal em pedaços de 65 536 amostras, que não têm um número inteiro de ciclos | Pedaços de ciclos inteiros e o ajuste do seno e do cosseno juntos; o `medir_captura` ganha o mesmo conserto |
| **DEF-03** · P | O XY com um traço só usa o mesmo nos dois eixos e escreve "V 2,1 A" e "P 4,41 W": potência de corrente com corrente | O `xy()` não conhece as unidades, e o segundo traço cai no primeiro | Escolher sozinho a tensão e a corrente da captura; sem um par V e A, explicar em vez de calcular. A Transferência não compara um traço com ele mesmo |

### 2.2 A janela e o desenho

| Item | O que acontece | A causa | O conserto |
|---|---|---|---|
| **DEF-04** · P | Abrir a aba **Anotações** faz o painel de baixo cobrir o inspetor: 301 px a 1 280, 215 a 1 366 e 45 a 1 536. Sair da aba não desfaz | A lista de anotações pede 995 px de largura mínima | O resumo quebra a linha e a barra dela se dobra; um teste limita a largura mínima de toda aba do painel |
| **DEF-05** · P | A primeira figura abre numa página vazia por 0,8 a 3,4 s, sem dizer que está desenhando | Nada é pintado até o Matplotlib terminar | A folha em branco com o esqueleto na hora; o Matplotlib aquecido antes (FIG-08) |
| **DEF-06** · P | O ícone some nos botões principais desligados ("Capturar", "Rodar no terminal"): fica um buraco | O ícone fica com a cor do botão ligado, que some no fundo do desligado | Uma cor própria para o ícone desligado |
| **DEF-07** · P | Na barra de anotação, os separadores são brancos e desalinhados, e dois pares de botões têm o mesmo desenho (a cor e o fundo; a espessura e o traço) | Falta a regra do `separador_da_barra` no tema | A regra no tema e um desenho próprio para cada botão |
| **DEF-08** · P | "Copiar texto" e "Copiar JSON" saem cortados no inspetor a 1 440 px | Três botões numa linha sem espaço | A linha se dobra |
| **DEF-09** · P | O ícone fica colado no texto em todos os botões | O estilo não tem vão entre os dois | Um vão de 6 px, num lugar só |
| **DEF-10** · P | Na Transferência, os três gráficos não alinham o eixo da frequência, e o ruído de cálculo aparece como "1,5e-08 dB" | Cada eixo vertical tem a sua largura | As três larguras iguais, e uma escala mínima para o eixo |
| **DEF-11** · M | Tabelas cortadas a 1 280 px: 16 de 42 células no XY (até o valor da f₁) e 24 de 88 nas Métricas | Colunas de largura fixa | A coluna do valor nunca corta; a explicação quebra a linha ou vai para a dica |
| **DEF-12** · P | Números mal escritos: "-0 ± 17 mA", o hífen no lugar do sinal de menos, "105.6 mm" em português, casas que somem ("2,1 A" ao lado de "2,1001 A") | Cada tela formata do seu jeito | Tudo por `componentes/numeros.py`, com o sinal certo e as casas iguais em cada coluna |

### 2.3 A partida, os caches e a atualização

| Item | O que acontece | A causa | O conserto |
|---|---|---|---|
| **DEF-13** · P | A tela de carregamento tem o contorno de janela ativa e fica fora do centro | O COSMIC define `QT_QPA_PLATFORM=wayland;xcb` na sessão inteira, e `_pelo_xwayland()` lê isso como uma escolha do usuário e desiste. Sem o desvio, o compositor contorna a janela e a põe a 1/8 da altura da tela, ou 48 px abaixo da última janela pequena aberta. O terminal da atualização é uma delas, o que deve explicar por que acontece mais ao atualizar | TEL-01 |
| **DEF-14** · P | Com a janela fechada maximizada, a tela de carregamento abre no centro da janela pequena de antes | `_onde_a_janela_abre()` usa a geometria normal guardada | Sempre no centro do monitor (TEL-01) |
| **DEF-15** · P | Se a tela de carregamento termina pelo próprio limite de tempo, o processo dela aborta (sinal 6), e o sistema pode avisar de uma falha | Uma thread fica presa na leitura da entrada enquanto o Python encerra | Sair sem esperar por ela |
| **DEF-16** · M | Um resultado calculado por uma versão antiga continua valendo na nova. Já aconteceu: a correção de sonda mudou na v1.1.2, e os traços guardados com o erro só saíram na v1.4.0 | O número do formato é mudado à mão, e foi esquecido | CAC-01 |
| **DEF-17** · P | A captura de exemplo e as demonstrações nunca são refeitas, mesmo que o gerador mude | O nome do arquivo não leva a versão do gerador | CAC-01 |
| **DEF-18** · M | Atualizar pelo apt com o programa aberto quebra o que ainda não foi carregado, como a primeira figura: `Error -3 while decompressing data`. Reproduzido trocando o executável do pacote durante o uso | O pacote relê os módulos do próprio arquivo, que já é o da versão nova | CAC-02 |
| **DEF-19** · P | "Apagar os dados do aplicativo" deixa a pasta das demonstrações (visto no código) | `PASTAS_DO_CACHE` não a lista | A lista sai do registro dos caches (CAC-01) |

### 2.4 O projeto

| Item | O que acontece | O conserto |
|---|---|---|
| **DEF-20** · P | A auditoria da CI falhou em 22/12: o Pillow 13.0.0 tem a CVE-2026-137940, e ainda não há versão corrigida no PyPI | Ver se o aplicativo usa a parte atingida; até sair a correção, uma exceção escrita, com o motivo e a data |
| **DEF-21** · P | `test_manter_exportada_grava_de_novo_a_cada_mudanca` falhou em 1 de 5 rodadas em 21/12 | Achar a corrida; quarentena só com o motivo |
| **DEF-22** · P | As fotos da regressão visual das Figuras saem com a página vazia: elas não protegem essa tela | Esperar o sinal `desenhada`, e fotografar também cada aba e um elemento escolhido |
| **DEF-23** · P | O teste do contorno da tela de carregamento apaga a variável que causa o contorno, e por isso passava | Testar com o ambiente de cada sistema (GAR-03) |

### 2.5 O que a onda 1 achou e mudou

Quatro defeitos a mais, achados pelos próprios testes da onda e já consertados:

| Item | O que acontecia | O conserto |
|---|---|---|
| **DEF-24** | O RMS e a média do Instrumento eram da janela da tela: com um pedaço de ciclo, erravam até 6 % (a 2 ms por divisão) | São de ciclos inteiros; com menos de um ciclo na tela, a célula diz "(janela)" |
| **DEF-25** | O pico do espectro que cai entre duas raias da FFT saía com o nível errado: até 2,7 dB abaixo na janela retangular e 0,3 dB acima na Hann | A forma da janela dá o nível e a frequência exatos (`espectro.refinar_pico_de_um_tom`) |
| **DEF-26** | Com menos de 5 ciclos no trecho, os harmônicos erram a f₁ em até 1,8 %, sem avisar | A conta avisa, e a vista mostra o aviso |
| **DEF-27** | O aviso do XY e da Transferência sumia ao sair da vista e voltar | O aviso fica até a conta mudar |

O que saiu diferente do planejado:

- **DEF-02:** o tamanho dos pedaços não mudou, porque eles seguem as trocas de buffer da placa. O vazamento do ciclo
  partido sai com uma janela de Kaiser em cada pedaço.
- **CAC-01:** em vez de um número por cache, com um teste que o cobra, cada cache leva o **selo do programa**
  (`dados/selo.py`). Qualquer versão nova refaz os seus, inclusive as pirâmides, e não há o que esquecer. As miniaturas
  ficam, porque só se refazem ao salvar o projeto.
- **FIG-08:** o selo faria cada versão varrer de novo as fontes do sistema na primeira figura (4,4 s aqui). O pacote leva
  a lista de fontes do Matplotlib já pronta.
- **DEF-21:** a corrida era do aplicativo, e não do teste: ligar "Manter exportada" gravava o arquivo duas vezes.
- **TEL-01:** sem o XWayland, o lugar do cartão continua sendo escolha do compositor. O cartão dentro da janela principal
  não foi feito: aqui, no COSMIC, o XWayland está ligado, e é por ele que o cartão vai para o centro.

---

## 3. A tela de carregamento e os caches

![As telas de carregamento de hoje e as oito propostas](images/plan-v1.5/splash.webp)

**TEL-01: sem contorno e no centro** · P1 · P · resolve DEF-13, DEF-14, DEF-15 e DEF-23
- **Como.**
  - Um `QT_QPA_PLATFORM` que lista o `xcb` (o do COSMIC) passa a ser reordenado para `xcb;wayland`. Só um valor que não
    deixa escolha (`wayland`, `offscreen`) é respeitado.
  - O código do compositor na versão instalada aqui confirma as duas coisas: uma janela X11 não gerenciada não ganha o
    contorno e fica onde o programa a põe.
  - O cartão vai sempre para o centro do monitor em que a janela vai abrir, maximizada ou não.
  - Sem o XWayland, quem decide o lugar é o compositor. Nesse caso o cartão aparece dentro da janela principal.
- **Pronto quando.** Sem contorno e a até 1 px do centro no COSMIC, no GNOME, no KDE, no Windows e no macOS, inclusive
  depois de atualizar. O COSMIC, o dono confere na tela dele.

**TEL-02: oito desenhos novos** · P2 · M
- Fasores, Cascata, Relevo, PWM, Trifásica, Fósforo, Harmônicos e Trilhas (a imagem acima mostra um instante de cada).
- As Configurações trocam a lista por uma grade de miniaturas que se movem sob o mouse. A "Aleatória" sorteia entre as
  marcadas.
- **Pronto quando.** Cada um abaixo de 8 ms por quadro. Hoje passam disso os rascunhos do Relevo (29), do Fósforo (21) e
  do PWM (12) e, dos que já existem, o Lissajous (18) e, por pouco, o Espectro (8,4).

**TEL-03: a primeira partida depois de atualizar** · P3 · P
- Uma linha discreta, "Preparando a versão 1.5.0", enquanto os caches são refeitos. Explica a espera maior.

**CAC-01: o selo de versão dos caches** · P1 · M · resolve DEF-16, DEF-17 e DEF-19
- **Como.**
  - Um registro único diz, de cada cache, a pasta, o formato e de que código o resultado depende.
  - Um teste guarda a impressão desse código. Quando ele muda, o teste falha até alguém subir o número do cache ou
    confirmar que o resultado é o mesmo. Esquecer deixa de ser possível.
  - Na primeira partida de outra versão, uma tarefa em segundo plano apaga o que tem outro selo: os traços filtrados, as
    miniaturas, o exemplo, as demonstrações e o cache do Matplotlib.
  - As pirâmides só são refeitas se o formato delas mudar, porque dependem só das amostras.
- **Pronto quando.** Um teste abre o programa com caches antigos adulterados, e nenhum é usado.

**CAC-02: atualizado com o programa aberto** · P1 · P · resolve DEF-18
- O programa confere se o executável dele mudou ao voltar para a frente e antes de carregar uma parte nova. Se mudou, uma
  faixa discreta oferece "Reabrir na versão nova", que salva o projeto e volta a ele.

**CAC-03: as configurações entre versões** · P2 · P
- Um número de versão no arquivo de configuração, uma cópia dele antes de cada migração e um teste que abre o arquivo de
  cada versão já publicada.
- Duas partidas seguidas que não terminam: a terceira abre com a disposição padrão e avisa.

---

## 4. Os gráficos

![O ímã, o ângulo e a barra do traço sobre a tela da Análise](images/plan-v1.5/charts.webp)

### 4.1 O ímã (o *Object Snap* do AutoCAD)

Hoje só a seta e o marcador grudam, na amostra ou no pico do espectro mais perto. Os cursores não grudam em nada.

**Por que os zeros da fundamental.** No exemplo, a corrente crua cruza o zero **12 vezes** em 50 ms, e a fundamental, 3. A
olho, 1 pixel de erro em cada cursor dá ±0,34 Hz na frequência de um ciclo. Com o ímã, um ciclo só já dá 60,0054 Hz, contra
60,0055 Hz de verdade. A conta leva 10 ms numa janela de 50 ms, em segundo plano.

**IMA-01: o motor do ímã** · P1 · M
- `graficos/ima.py`, sem Qt: recebe os pontos candidatos de cada fonte e devolve o melhor, com prioridade por tipo e uma
  folga para não ficar pulando entre dois.
- Usam o mesmo motor: os cursores, todas as ferramentas de anotação (a cota e a medida também), as alças, o recorte, as
  regiões e, depois, as Figuras.
- O marcador tem uma forma por tipo, como no AutoCAD, e uma etiqueta: "zero da fundamental ↑", "centro", "quadrante".

**IMA-02: os pontos da onda** · P1 · M

| Vista | Pontos | De fábrica |
|---|---|---|
| Tempo | Os zeros da fundamental, subindo e descendo; os picos dela; os ângulos dela (a cada 30°, configurável) | Zeros e picos ligados |
| Tempo | O pico do sinal, a amostra, o cruzamento com um nível, o cruzamento de dois traços, o começo e o fim de um evento | Desligados |
| Espectro | Os picos, os múltiplos da fundamental, o centro das bandas, o cruzamento com a curva de limite | Picos ligados |

- **De quem são os zeros e os picos** se escolhe: da fundamental (de fábrica), de um harmônico, do sinal filtrado até uma
  frequência ou do sinal como está.
- A curva escolhida aparece como uma linha tracejada enquanto o ímã a usa. Sem uma fundamental no trecho, esses pontos
  somem, e o menu diz por quê.

**IMA-03: os pontos dos desenhos** · P1 · M
- As pontas, o meio, o centro, os quadrantes (0°, 90°, 180° e 270°), os cantos, a interseção, a perpendicular, a tangente e
  o ponto mais próximo de cada desenho.

**IMA-04: ligar, desligar e configurar** · P1 · P
- Uma chave no rodapé, com a tecla **F3**, como no AutoCAD. A seta dela abre a lista dos pontos e o raio (6 a 24 px).
- O **Ctrl** segurado inverte só naquele gesto, como já faz hoje. O **Tab** passa ao próximo candidato sob o mouse.
- Tudo fica guardado por tipo de vista.

### 4.2 O ângulo (o *Polar Tracking*)

**ANG-01: os passos de ângulo** · P1 · M
- Ao desenhar ou puxar uma ponta, a direção prende nos múltiplos do passo, com a guia tracejada e a etiqueta
  "30° · Δt 10,5 ms · Δy 2,0 A".
- Os passos: 5°, 10°, 15°, 22,5°, 30°, 45°, 90° ou um digitado, contados da horizontal ou do segmento anterior.
- A chave fica no rodapé, ao lado da do ímã, e mostra o passo em uso. Um clique ou a **F10** liga e desliga; a seta ou a roda
  do mouse sobre ela troca o passo. O **Shift** continua prendendo na horizontal e na vertical.
- As formas, os textos e os símbolos ganham o giro, com o mesmo passo.
- **Um limite a saber:** no gráfico, o ângulo é o da tela. Como o tempo e a amplitude têm escalas próprias, uma linha a 30°
  muda de inclinação quando o zoom muda. Nas Figuras, o ângulo é o do papel e não muda.

**ANG-02: as guias de alinhamento** · P2 · M
- Ao arrastar, as guias aparecem quando a borda ou o centro se alinha com outro desenho, e quando os espaços ficam iguais.

**ANG-03: digitar a medida enquanto desenha** · P3 · M
- Digitar "5 ms" ou "45°" com o desenho em curso fixa o comprimento ou o ângulo.

### 4.3 Os cursores

**CUR-01: medir ciclos** · P1 · P
- "C1 e C2 em N ciclos" põe os dois nos zeros da fundamental. A tabela mostra a frequência, com a incerteza, e a fase entre
  dois traços.
- **Alt e as setas** levam o cursor ao ponto de ímã seguinte: de zero em zero, de pico em pico.

**CUR-02: os cursores horizontais e o que segue o traço** · P2 · P
- Dois níveis para medir a amplitude, e um cursor que anda preso na curva, com o tempo e o valor.

### 4.4 A aparência dos traços

**TRA-01: um estilo por traço** · P1 · M
- Um modelo só para a Análise e as Figuras, que hoje têm cada uma o seu. A figura herda o da vista e pode mudar.

| O que muda | As opções |
|---|---|
| Cor | As 6 do tema, mais três paletas prontas (uma segura para o daltonismo), as recentes, o código e o conta-gotas |
| Espessura | De 1 a 8 px |
| Traço | Contínuo, tracejado, pontilhado, traço e ponto, traço longo ou um padrão próprio |
| Opacidade | De 10 a 100 % |
| Desenho | Linha, degraus, só pontos, linha com pontos, hastes, área até o zero, envoltória |
| Marcador | A forma, o tamanho e o espaçamento |
| Destaque | A cor acima de um limite; um contorno, para separar traços sobrepostos; na frente ou atrás |
| Nome | Na legenda, ou direto na ponta da curva |

**TRA-02: a barra no próprio traço** · P1 · M
- Clicar na curva abre uma barra pequena ao lado: a cor, a espessura, o traço, o marcador e a opacidade. O inspetor tem tudo.

**TRA-03: sem perder a fluidez** · P1 · M
- Engrossar a linha do jeito simples custa de 69 a 100 ms por quadro. Duas técnicas medidas resolvem:
  - **de perto,** a linha de 1 px desenhada numa imagem, e a imagem carimbada em volta: 2,8 ms para 3 px e 4,1 ms para 5 px;
  - **de longe,** as colunas alargadas antes de pintar: 5 ms. O tracejado, 1,7 ms.
- Numa tela a 200 %, o carimbo custa 18 ms. Quando o quadro passa do orçamento, o traço afina durante o arrasto e volta à
  espessura escolhida ao parar.
- **Pronto quando.** Arrastar dois traços de 3 px fica abaixo de 16 ms por quadro a 100 e a 200 %, e o traço padrão não fica
  mais lento.

**TRA-04: guardar e repetir** · P2 · P
- Copiar e colar o estilo entre traços, salvar com nome, aplicar a todos e definir o padrão de cada grandeza (a tensão
  sempre azul, por exemplo).

### 4.5 O gráfico

**GRA-01: a envoltória sem batimento** · P1 · M
- Com a captura inteira na tela, o exemplo parece modulado: 8 "losangos" a 1 280 px e 2 a 1 920 px. É um efeito do desenho,
  porque cada coluna cobre meio ciclo ou menos.
- Atrás das colunas entra uma faixa clara com o mínimo e o máximo de pelo menos um ciclo: a envoltória de verdade.

**GRA-02: a interpolação sen(x)/x** · P2 · M
- Bem de perto, um tom de 72 kHz a 200 kS/s tem menos de 3 amostras por ciclo, e a reta entre elas engana. A opção
  reconstrói a onda, como nos osciloscópios, e mostra sempre as amostras de verdade.

**GRA-03: o espectro legível de fábrica** · P2 · P
- A FFT da captura inteira vira um bloco cheio. O padrão passa a mostrar a linha de cima, com a faixa opcional.

**GRA-04: a aparência do gráfico** · P2 · M
- O fundo, a grade, a letra e a cor dos cursores, com três conjuntos prontos: o do tema, Osciloscópio e Publicação.

### 4.6 O que a onda 2 achou e mudou

As medidas, com dois traços numa janela de 1460 por 840 pixels (a 200 %, 2920 por 1680 do dispositivo), por quadro do
arrasto:

| O que está na tela | 100 % | 200 % |
|---|---|---|
| Os traços de fábrica, de perto | 4 a 6 ms | 8 a 11 ms |
| Os traços de fábrica, a captura inteira | 9 ms | 15 ms (eram 20) |
| Os traços de 3 px, de perto | 4 a 6 ms | 8 a 11 ms |
| Os traços de 3 px, a captura inteira | 9 a 10 ms | 15 ms |
| Os traços translúcidos (40 %), a captura inteira | 9 a 13 ms | 20 ms: passa do alvo |
| Oito faixas, do zoom inteiro ao ciclo (mediana e p95) | 13 e 15 ms (eram 13 e 14) | |
| A volta do desenho inteiro, ao soltar (3 px, por traço) | 2 a 6 ms | 9 a 27 ms |

Um defeito antigo apareceu no caminho, e foi consertado: **a cor pela metade nas telas com escala**. A 200 %, o traço saía com
a cor misturada ao fundo, e os pontos das amostras, quatro vezes menores. A espessura da caneta já era em pixels da tela, e o
código a dividia de novo.

O que saiu diferente do planejado:

- **IMA-02:** o cruzamento com a curva de limite não foi feito. Ela só existe no perfil das bandas, onde não há cursores.
- **TRA-03:** em vez de um só jeito de pintar, a envoltória escolhe o mais barato a cada quadro (`graficos/colunas.py`): um
  polígono, uma máscara feita com o NumPy ou uma linha por coluna, sempre com os mesmos pixels. A 200 %, se nem assim o quadro
  cabe, as colunas ficam mais largas enquanto a janela anda, e voltam a um pixel quando ela para.
- **GRA-01:** o PNG e o PDF das Figuras não levam a faixa: a resolução deles mostra os ciclos.
- **TEL-02:** as três telas de antes também foram refeitas por dentro. As onze ficam em até 8 ms por quadro (a mediana), também a 200 %.

---

## 5. As Figuras: o estúdio

![A proposta: a página livre, os símbolos, as guias e a barra no que foi clicado](images/plan-v1.5/figures.webp)

### 5.1 O que mudou no caminho (onda 3)

- **FIG-01:** a decisão está no [ADR 0007](adr/0007-layered-figure-page.md). O projeto só passa ao formato 10 quando usa o que o
  estúdio trouxe; os outros continuam no 9, que a v1.4.9 abre.
- **FIG-02:** as folhas grandes (A4 a A0 e o banner) já nascem com os painéis soltos; as páginas de coluna continuam na grade, e
  **Soltar da grade** os solta. O que se põe numa página grande nasce na proporção da letra dela.
- **FIG-05:** a barra vale também para as partes de um painel (a curva, os números do eixo, a legenda), e pode ser desligada.
- **FIG-06:** a aba Símbolos entra com a biblioteca dela (FIG-09, na onda 4).
- **FIG-07:** a figura nova reaproveita o espectro que o projeto já tem; o de Welch só é aberto quando não há nenhum.
- **A régua:** ela se redesenhava a cada quadro de um arrasto. Guardada pronta, mover caiu de 5,1 para 2,7 ms.
- **As ações ao acaso:** mais de 15 mil arrastos, teclas, menus e desfazer sorteados acharam dois defeitos antes de publicar: um
  desenho atrasado trocava a figura da folha, e colar sem nada copiado dava erro. Os dois têm teste.
- **Copiar um banner** parava a tela por 0,5 s no fim; agora, por no máximo 0,15 s. **Fica para a onda 5:** o SVG e o PDF de uma folha
  grande ainda criam uma imagem inteira que não usam (até 600 MB num banner), e copiar várias vezes seguidas empilha as cópias.

### 5.2 A proposta

**Por que a tela de hoje não satisfaz:**

- **A página é uma imagem.** Mover uma etiqueta redesenha tudo, e a página só volta 0,36 s depois.
- **Só há um objeto livre,** o texto com uma seta. Uma imagem só entra como um painel da grade.
- **A largura vem de 8 modelos fixos.** Não há tamanho próprio, fundo nem orientação, e o texto vai até 72 pt: pouco para o
  título de um pôster.
- **Quase tudo se edita longe do que se vê.** Já dá para arrastar e reescrever um texto na própria página, mas a cor, a
  espessura, os limites e os tamanhos ficam em formulários, em quatro abas.
- **O resultado de fábrica é feio:** a receita "tempo e espectro" desenha a captura inteira, e sai um retângulo azul cheio.

**A medida que decide a arquitetura.** Redesenhar a página leva 321 ms, mas **um objeto sozinho, no mesmo Matplotlib, leva
4 ms**. Então cada objeto vira uma camada, desenhada uma vez pelo mesmo Matplotlib que exporta. Mover uma camada não desenha
nada, e o que está na tela é o que sai no PDF.

**FIG-01: o motor por camadas** · P1 · G
- Cada painel, texto, forma ou imagem tem o seu desenho guardado. O arrasto só o desloca, a 60 quadros por segundo; uma
  mudança refaz só aquele objeto.
- A exportação continua inteira no Matplotlib (PDF, SVG, pgfplots, LaTeX). Uma decisão registrada (ADR 0007) diz por quê.
- **Pronto quando.** Mover custa menos de 16 ms; mudar um texto, menos de 30 ms; mudar uma curva, menos de 150 ms. A tela e o
  PNG exportado são iguais, menos o serrilhado das bordas. Os projetos antigos abrem iguais.

**FIG-02: a página livre** · P1 · M
- Qualquer tamanho, em mm, cm, polegadas ou pixels, em pé ou deitada, com cor ou imagem de fundo, margens e sangria para a
  gráfica.
- Os prontos: A4 a A0, banner 90 × 120 cm, slide, as colunas do IEEE e da Elsevier, e o relatório.
- O texto vai até 400 pt. A caixa de texto quebra a linha, alinha e mistura estilos.

**FIG-03: os objetos** · P1 · G
- Texto, linha, seta, polilinha, retângulo, elipse, polígono, chave, balão, número de chamada, imagem (com corte e
  opacidade), equação, legenda solta e código QR.

**FIG-04: selecionar e arrumar** · P1 · M
- Escolher vários (com o Shift ou arrastando em volta), alças, giro, grupos, travar, a ordem na lista de camadas.
- Alinhar, distribuir e igualar tamanhos; as guias inteligentes; o Alt arrasta uma cópia; as setas andam 1 mm.
- O ímã e o ângulo são os da Análise (IMA-01 e ANG-01).

**FIG-05: um clique, as edições certas** · P1 · M
- Clicar em qualquer coisa abre uma barra junto dela, só com o que se usa ali:

| No que se clica | A barra oferece |
|---|---|
| Curva | Cor, espessura, traço, marcador, preenchimento, nome |
| Eixo | Limites, linear ou logarítmico, nome, unidade, formato dos números, grade |
| Legenda | Lugar, colunas, moldura, ordem |
| Texto | Fonte, tamanho, negrito, itálico, cor, alinhamento |
| Forma | Traço, fundo, cantos, sombra |
| Imagem | Cortar, opacidade, moldura, trocar |
| Página | Tamanho, fundo, margens, tema |

- O painel da direita deixa de ter abas e mostra tudo do que está escolhido. A Exportação vira um botão.

**FIG-06: o painel de inserir** · P1 · M
- À esquerda: Vistas (com miniaturas), Formas, Símbolos, Modelos e Imagens, com uma busca. Tudo se arrasta para a página.

**FIG-07: bons padrões** · P1 · P
- Uma figura nova mostra três ciclos no tempo e o espectro de Welch, com os títulos e as unidades. Já nasce publicável.

**FIG-08: a página na hora** · P1 · P · resolve DEF-05
- A folha aparece imediatamente, e o Matplotlib é preparado em segundo plano com o programa parado.

**FIG-09: os símbolos elétricos** · P2 · M
- Uma biblioteca própria, em vetor, com ~40 símbolos: fontes, transformador, conversores, IGBT, diodo, passivos, carga,
  sonda, medidor e terra. O ímã gruda nos terminais. Servem também para anotar na Análise.

**FIG-10: os modelos e os temas** · P2 · M
- Modelos prontos: artigo com um detalhe ampliado, pôster de congresso, banner, slide de resultado, antes e depois, ficha da
  captura. O tema da figura troca as cores e as letras de uma vez.

**FIG-11: os dados vivos** · P2 · M
- Uma tabela ligada às medidas, aos harmônicos ou às emissões, e campos no texto, como `{f1}` e `{thd}`. Mudou a captura, a
  figura acompanha.

**FIG-12: exportar por destino** · P2 · M
- LaTeX, Word, PowerPoint, gráfica (com sangria) e web, cada um com o formato, a resolução e a conferência certos, e a
  prévia no tamanho final.

---

## 6. A fluidez em qualquer computador (FLU)

**FLU-01: a partida mais curta** · P1 · M
- Carregar só ao usar o que não faz falta na abertura (o `asyncssh`, partes do PyQtGraph) e estudar como evitar a importação
  inteira do `scipy.signal`, que hoje acontece antes de a janela aparecer.
- **Alvo.** Menos de 2 s aqui e de 5 s no computador fraco.

**FLU-02: nada prende a janela por mais de 100 ms** · P2 · M
- A lista de hoje: trocar o tema (270 ms), abrir o espectro (203), entrar numa área pela primeira vez (201), pôr um traço
  (156).

**FLU-03: o modo leve** · P2 · M
- Na primeira partida, uma medida rápida reconhece um computador fraco e liga menos animações, a prévia em meia resolução e
  30 quadros por segundo na tela de carregamento. Dá para escolher nas Configurações.

**FLU-04: o computador fraco na CI** · P1 · P
- A medida da seção 1, com um núcleo a 40 %, vira um caso noturno com um limite para cada gesto.

---

## 7. A clareza no resto (CLA)

**CLA-01: o inspetor sempre útil** · P2 · M
- Fora das vistas de tempo e de espectro, ele mostra só uma frase e um botão. Passa a ter as opções da vista, hoje
  escondidas no menu "Mais".

**CLA-02: o painel de baixo só quando tem algo** · P2 · P
- Nas vistas sem medidas, ele ocupa 200 px para dizer "Sem medidas". Recolhe sozinho e volta quando houver o que mostrar.

**CLA-03: a árvore do projeto** · P2 · P
- As vistas derivadas entram debaixo da vista de origem, no lugar do "← Tempo" repetido, que corta os nomes.

**CLA-04: muitas vistas abertas** · P2 · P
- Uma lista de todas as vistas no canto das abas, com busca, e a prévia ao passar o mouse.

**CLA-05: as tabelas** · P2 · M
- As colunas alinhadas pela vírgula, a largura pelo conteúdo, a ordenação pelo cabeçalho e copiar uma célula com o Ctrl+C.

---

## 8. As funções novas (UTI)

**UTI-01: comparar duas capturas** · P1 · M
- Antes e depois de um filtro, com a carga ligada e desligada: os dois espectros sobrepostos, a diferença e uma tabela por
  banda. É a pergunta mais comum da área, e hoje se responde à mão.

**UTI-02: as medidas na tela** · P2 · M
- Como no osciloscópio: escolher medidas que ficam sobre o gráfico, com a média, o mínimo, o máximo e o desvio.

**UTI-03: o eixo em graus** · P2 · P
- O tempo em graus elétricos da fundamental, de 0° a 360°, para ver em que ponto da onda a emissão acontece.

**UTI-04: sem a fundamental** · P2 · P
- Um botão que mostra só o que está acima dos harmônicos, com o filtro certo, sem montar a cadeia à mão.

**UTI-05: a emissão pela fase da rede** · P3 · M
- Um mapa da emissão em função do ângulo da onda: mostra a assinatura de cada equipamento.

---

## 9. As garantias (GAR)

O que teria pego estes defeitos antes de você.

**GAR-01: cada número contra a verdade** · P1 · M
- Um sinal de 60 Hz de resposta conhecida passa por todas as vistas, e um teste confere cada número da tela. Teria pego o
  DEF-01, o DEF-02 e o DEF-03.

**GAR-02: a janela em tela de notebook** · P1 · M
- A 1 280, 1 366 e 1 536 px, nos dois idiomas, com todas as abas abertas uma vez: nenhum painel sobre outro e nenhum texto
  cortado.

**GAR-03: o ambiente de cada sistema** · P1 · P
- Os testes da partida rodam com as variáveis reais do COSMIC, do GNOME e do KDE. A estudar: um compositor sem tela na CI,
  para conferir a posição.

**GAR-04: o uso ao acaso, toda noite** · P2 · P
- O teste das 4 453 ações vira um caso noturno, com sementes novas a cada rodada.

---

## 10. As ondas

| Onda | Itens | Versão | Critério para sair |
|---|---|---|---|
| **1. Os consertos** (feita) | DEF-01 a DEF-04, DEF-06 a DEF-23, TEL-01, CAC-01, CAC-02, FIG-08 (com o DEF-05), GAR-01 a GAR-03, FLU-04 | v1.4.8 | Cada defeito com um teste que falhava antes; o dono confere a tela de carregamento no COSMIC |
| **2. Os gráficos** (feita) | IMA-01 a IMA-04, ANG-01, CUR-01, TRA-01 a TRA-03, GRA-01, TEL-02 | v1.4.9 | Um ciclo medido com o ímã erra menos de 1 mHz no exemplo; nenhum quadro acima de 16 ms |
| **3. O estúdio** (feita) | FIG-01 a FIG-07, ANG-02 | v1.5.0 | O banner da imagem montado do zero só com o mouse; mover a 60 quadros por segundo |
| **4. O acervo** | FIG-09 a FIG-12, TRA-04, GRA-04 | v1.5.1 | Seis modelos prontos; as tabelas acompanham a captura |
| **5. O dia a dia** | FLU-01 a FLU-03, CLA-01 a CLA-05, UTI-01 a UTI-05, GRA-02, GRA-03, CUR-02, ANG-03, CAC-03, TEL-03, GAR-04 | v1.5.2 em diante | As metas da seção 11 |

A onda 3 usa o motor do ímã e o estilo de traço da onda 2: por isso a ordem. Antes de cada onda, um plano detalhado com os
testes de cada passo.

---

## 11. As metas

"Hoje" é a v1.4.7. As quatro da onda 1 foram alcançadas na v1.4.8, as duas da onda 2, na v1.4.9, e as três da
onda 3, na v1.5.0: mover um objeto leva 2,7 ms numa folha A4 com 30 objetos e 4 painéis, mudar um texto, 27 ms, e mudar
uma curva, 75 ms (a mediana, na janela inteira a 1 920 × 1 080).

| Medida | Hoje | Alvo | Onda |
|---|---|---|---|
| Erro da frequência no Instrumento, no exemplo | 61 mHz | < 1 mHz | 1 ✓ |
| Painel sobre painel a 1 280 px | 301 px | 0 | 1 ✓ |
| Resultado antigo usado depois de atualizar | possível | impossível (teste) | 1 ✓ |
| Página vazia ao abrir a primeira figura | 0,8 a 3,4 s | 0 | 1 ✓ |
| Frequência de um ciclo medida com os cursores | ±0,34 Hz, a olho | ±0,001 Hz | 2 ✓ |
| Opções de aparência de um traço | 1 | 8 | 2 ✓ |
| Mover um objeto da figura | 0,36 s | < 16 ms | 3 ✓ |
| Mudar um texto da figura | 0,36 s | < 30 ms | 3 ✓ |
| Objetos livres na página | 1 tipo | 14 tipos | 3 ✓ |
| Da partida à janela: aqui e no fraco | 2,95 s e 7,3 s | < 2 s e < 5 s | 5 |
| Maior travada num gesto comum, aqui | 270 ms | < 100 ms | 5 |

---

## 12. As decisões do dono

| Decisão | A recomendação |
|---|---|
| **D1.** O estúdio das Figuras é a "mudança grande" que justifica a v1.5.0? | Sim. Os consertos e os gráficos saem antes, na v1.4.8 e na v1.4.9 |
| **D2.** Quais telas de carregamento entram? | As oito, com a Espectro continuando a padrão |
| **D3.** O ímã vem ligado? | Sim, só com os zeros, os picos da fundamental e os desenhos. O F3 desliga, e o Ctrl inverte na hora |
| **D4.** O estúdio troca a tela de hoje de uma vez? | Sim, quando fizer tudo o que ela faz. Manter as duas dobraria o trabalho |

---

## 13. O que não fazer, e o que continua aberto

**Não fazer:**

- **Trocar o Matplotlib por um desenho só do Qt.** Perderia o PDF para LaTeX, o pgfplots e a igualdade entre a tela e o
  papel. As camadas dão a fluidez sem isso.
- **Copiar o CorelDRAW inteiro.** Curvas de Bézier, efeitos e separação de cores não servem a quem publica medidas. A figura
  sai em SVG para quem quiser continuar lá.
- **Interpolar por cima de uma medida.** O sen(x)/x é só desenho, com as amostras à vista, e nunca entra numa conta.
- **Inventar valores de norma.** Continua a regra do plano mestre.

**Continua aberto no plano mestre** (15 itens):

| O que espera | Itens |
|---|---|
| A placa nova | AQ-03, AQ-04 e AQ-09 |
| Uma sessão com a placa de hoje | AQ-06, AQ-07, AQ-08, AQ-10, AQ-11 e DES-09 |
| A bancada ou o texto das normas | CIE-01, CIE-03 e CIE-12 |
| O dono | UX-03 (o teste com três pesquisadores) e DOC-09 (a publicação) |
| Ninguém | AQ-05 (os roteiros de coleta em Python): entra em qualquer onda que sobrar tempo |

Todos os outros estão feitos ou têm a conclusão registrada lá.
