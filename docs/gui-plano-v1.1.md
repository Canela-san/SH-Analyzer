# O plano da v1.1 (02/12/2026)

O plano do pedido de 02/12: o bug visual dos gráficos, a revisão dos cabeçalhos das vistas (o espectro primeiro, com a
grade), as Figuras mais fluidas, as propostas que faltam e uma lista nova. **Nada daqui foi feito ainda.** Cada fase
diz o que muda, como e quando está pronta.

**As regras de sempre:**

- um commit local a cada passo;
- os testes da parte mexida a cada passo, e a CI inteira (`scripts/ci.sh`) no fim de cada fase;
- o push, a tag e a release só quando pedidos.

---

## 0. A falha da CI de 01/12 (diagnosticada)

**O que houve:** no push `b7a5fb7` ("update"), os testes passaram (3.10, 3.13 e as duas partes da interface). O job
**firmware** foi cancelado: o `apt-get install gcc-arm-linux-gnueabihf` ficou parado 5 min sem responder (o espelho
do Ubuntu no runner) e bateu no `timeout-minutes: 5`. O GitHub mostra o cancelamento como falha. Não é o código: o
commit só traz o `.claude/settings.json`, o `.gitignore` e os dois datasheets do AD7606C. O job foi rodado de novo.

**A correção, se o apt-get parar de novo** (pequena, no `.github/workflows/ci.yml`):

- o `apt-get` com `-o Acquire::Retries=3 -o Acquire::http::Timeout=30 -o DPkg::Lock::Timeout=120`, dentro de um
  `timeout 150` e com uma segunda tentativa;
- o `timeout-minutes` do job de 5 para 10;
- o mesmo nos outros `apt-get` dos workflows (o `instaladores.yml` e o `apt.yml`).

---

## A. O bug visual dos gráficos (primeiro)

Vem primeiro porque um gráfico que mostra o dado errado tira a confiança em todo o resto.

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

1. **Um teste que pega a classe inteira do bug** (`tests/test_gui_pintura_consistente.py`):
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

## B. Os cabeçalhos das vistas e a grade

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

### B.4 A grade de leitura (nova)

Hoje há a `GradeDoTema`: linhas fracas só nas marcas principais, sempre ligadas. Ela fica como está. Entra uma grade de
leitura:

- **o botão Grade (G)**, com três estados num menu do botão: desligada, principal e principal + secundária;
- **a cor mais forte que a do tema** (um token novo, `grade_forte`, nos dois temas e no alto contraste), e a
  secundária tracejada;
- **na frequência log,** as secundárias de 2 a 9 em cada década, a grade clássica de ler espectro;
- **em todas as vistas do PyQtGraph** (tempo, espectro, bandas, espectrograma, harmônicos, XY, histograma,
  transferência, qualidade, instrumento), salva na vista e no projeto;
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

**Pronto quando:** as fotos novas, nos dois temas e nas duas larguras, sem quebra das ferramentas e sem corte; o
espectro abre com os harmônicos desmarcados; a grade liga com G em todas as vistas.

---

## C. As Figuras mais fluidas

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

### D.1 Dá para fazer agora, sem a bancada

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
- **O AppImage**, para as distribuições fora da família Debian (o Flatpak depois, se pedirem).

### D.2 Precisa da placa ou da bancada

Primeiro no simulador, com testes; a conferência na placa fica para uma ida ao laboratório:

- **os assistentes de calibração** (ES-08: a coleta pela rotina `sonda`, o `gerar_perfil_sonda`, o Bode conferido e o
  perfil antigo arquivado). É o que o relatório final pede;
- **as rotinas do `coletar.sh` como formulários** (AQ-13);
- **a cópia no cartão durante a saída contínua;**
- **o overlay próprio, o Samba e o IP fixo.**

### D.3 Precisa de uma decisão sua

- **o inglês** (a decisão 4);
- **a assinatura do instalador do Windows** (a decisão 5: um certificado pago);
- **a regra de sudo sem senha** (a decisão 3);
- **o Parquet:** a proposta é desistir dele (o `pyarrow` soma ~100 MB ao instalador; o HDF5 e o CSV já cobrem);
- **o teste com três pesquisadores.**

**O teste instável do pacote reproduzível** continua em observação; se voltar, o registro da falha diz qual das duas
medidas não bastou.

---

## E. A lista nova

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

## A ordem e a entrega

| Fase | O que | Tamanho |
|------|-------|---------|
| 0 | O endurecimento do `apt-get` na CI, se a falha voltar | pequeno |
| A | O bug visual: o teste de consistência, o diagnóstico e as correções | médio |
| B | A barra das vistas, o espectro, a grade e a revisão geral | grande |
| C | As Figuras: medir, depois as propostas na ordem medida | grande |
| D.1 | As propostas sem a bancada | grande |
| E | A lista nova | médio |
| — | A v1.1: as notas da versão, a tag e a release (quando pedido) | pequeno |

**A** e **B** podem andar juntas (arquivos diferentes, exceto a vista do espectro: o A mexe no desenho dela, e o B,
na barra). O **C** depende do seu relato. O **D.2** espera uma ida ao laboratório.

**As perguntas que mudam o plano:**

1. O "OpenGL nos gráficos" está ligado nas suas Configurações (na página Números)? Se estiver, a H5 vira a primeira
   suspeita.
2. Qual figura você tentou fazer e onde ficou desconfortável? (o C.1)
3. A grade de leitura nasce ligada ou desligada nas vistas novas?
