# Guia do SH-Analyzer (a interface gráfica)

Este é o guia da interface: o que cada painel e cada vista faz, e como ler os números. O "?" de cada painel e de cada
vista abre a seção dela aqui, dentro do aplicativo, e o F1 abre a da vista à frente. As ferramentas de linha de
comando (o `ler_adc`, o `adc_tool`, o `medir_captura`, o `compactar_amostras`) estão no `docs/user-guide.md`: a
interface usa as mesmas contas, e os números saem iguais.

Cada seção começa com `## Título {#identificador}`; o identificador é o que os botões "?" pedem.

## Primeiros passos {#primeiros-passos}

Na primeira vez que o SH-Analyzer abre, o cartão **Primeiros passos** aparece no pé do painel do projeto, com cinco
passos (o último, opcional). Cada passo tem um botão que o faz por você e se marca sozinho quando é feito, também com
uma captura sua no lugar do exemplo. O roteiro abaixo é o mesmo, com o que aparece na tela em cada passo; leva uns dez
minutos.

**A captura de exemplo** é gerada na hora pela placa simulada, na pasta do cache (`exemplos/`): 5,2 s da bancada do
projeto, a 400 kS/s no total (200 kS/s em cada canal), com a corrente de uma carga não linear no canal 0 e a tensão da
tomada no canal 1. A tensão traz os supraharmônicos de um inversor fotovoltaico (16 kHz), de drivers de LED (~40 kHz) e
de uma comunicação pela rede (72 kHz).

1. **Abrir a captura de exemplo.** Clique em **Abrir o exemplo**, no cartão ou na tela inicial. A captura aparece no
   painel do **Projeto**, à esquerda, com os dois canais.
2. **Plotar a tensão.** Dê um duplo clique no canal 1, a tensão (ou clique em **Plotar a tensão**). Uma vista de tempo
   se abre no centro, com a forma de onda da rede. A roda do mouse aproxima (em cima de um eixo, só nele; com Shift, anda
   no tempo), arrastar desloca, F ajusta tudo à vista e Backspace volta ao zoom anterior. Aproxime até ver poucos ciclos
   de 60 Hz: a ondulação fina por cima da senoide são os supraharmônicos.
3. **Medir com os cursores.** Aperte C: os cursores C1 e C2 aparecem no gráfico, e cada um se arrasta com o mouse. A aba
   **Medidas**, no painel de baixo (Ctrl+J), mostra os instantes, o Δt e o 1/Δt e, de cada traço, os valores entre os
   cursores: o RMS, a média e os extremos. Ponha os cursores um ciclo da rede um do outro: o 1/Δt dá perto de 60 Hz.
4. **Ver o espectro.** Aperte Ctrl+E: o espectro da vista abre numa aba nova. Os picos dos supraharmônicos estão em
   16, ~40 e 72 kHz, bem abaixo do pico de 60 Hz, que fica à esquerda. O botão das disposições põe as duas vistas lado
   a lado ou uma embaixo da outra. O **Inspetor**, à direita (Ctrl+I), mostra as
   opções do espectro: o método (FFT ou Welch), a janela e a resolução. [O espectro](#espectro) explica cada uma.
5. **Experimentar a aquisição** (opcional). Clique em **Aquisição**, na barra de cima, conecte a placa simulada e faça
   uma captura, do mesmo jeito que com a placa de verdade. [A aquisição](#aquisicao) mostra o resto.

**Depois do roteiro:** abra as suas capturas ([Abrir capturas e pacotes](#abrir)), gere um sinal sob medida para
testar uma análise ([Gerar um sinal](#gerar-sinal)), use as demonstrações numa aula ([O modo didático](#didatico)) ou
monte a figura de um artigo ([As figuras](#figuras)).

**O cartão.** Ele fica no pé do painel do projeto, ao lado do gráfico e nunca por cima dele, e recolhe sozinho no
primeiro clique num gráfico: sobra a pílula **Primeiros passos · 2 de 4** na barra de status, que o abre de novo.
Fechado, ele volta pela paleta (Ctrl+K, "Primeiros passos") ou pelo botão daqui.

**O tour guiado** (**Tour guiado**, na paleta) põe cinco marcas sobre a interface, uma de cada vez: abrir, plotar, o espectro, os cursores e exportar.

## A janela {#janela}

Sem um projeto aberto, o centro da janela é a **tela inicial**: abrir uma captura, começar um projeto (o arquivo dele
primeiro), o exemplo e os **projetos recentes**, cada um num cartão com o desenho da primeira vista de tempo, que um
clique abre. O desenho é guardado na pasta do cache quando o projeto é salvo.

A barra de cima tem as três áreas (**Análise**, **Figuras** e **Aquisição**), a busca (a paleta de comandos, Ctrl+K:
toda ação do aplicativo está lá, com o atalho), o chip da placa, desfazer e refazer, o tema e as configurações. Na
Análise, o painel do **Projeto** fica à esquerda (Ctrl+B), o **Inspetor** à direita (Ctrl+I) e o painel de baixo
(Ctrl+J) tem as **Medidas**, as **Tarefas**, os **Avisos**, as **Anotações** e o **Console**. As vistas ficam no centro, em abas ou numa grade (o
botão das disposições); o menu **Análises** do canto das abas abre as análises da vista à frente.

As contas longas rodam em segundo plano: a aba **Tarefas** mostra o progresso e cancela; a janela nunca trava.
Ctrl+/ lista todos os atalhos do teclado e do mouse.

**As mensagens** aparecem embaixo, no meio, e somem sozinhas; com o ponteiro em cima, elas esperam. Várias se empilham, a
mais nova embaixo. Algumas trazem um botão: **Desfazer**, **Abrir a pasta** do arquivo gravado ou, num erro, **Ver no guia**,
que abre a seção que o explica. Um erro diz o que houve e o que fazer.

**Os painéis fixos ou por cima.** O alfinete no título de cada painel (o Projeto, o Inspetor, o de baixo e o
Caderno) o solta: ele sai do lado do gráfico e fica **por cima**, com a sombra, e o gráfico ocupa o espaço inteiro.
O menu do alfinete escolhe entre ficar aberto até fechar e **recolher ao clicar fora** (o painel que aparece só
quando precisa), e o lado da janela. A borda de dentro muda o tamanho, arrastar o título leva o painel a outro lado,
o duplo clique no título o fixa de novo e Esc fecha o solto. Cada painel lembra como ficou; "Voltar ao layout
padrão" (no botão das disposições e na paleta) desfaz tudo.

**O modo foco** (F11, no menu Exibir) esconde a barra, a barra de status e os painéis, e o gráfico ocupa a tela
inteira; F11 ou Esc voltam. **As disposições da janela** guardam com um nome os painéis, os soltos e a grade das
vistas ("Salvar a disposição…", no botão das disposições): o submenu "Disposições da janela" e a paleta as trazem
de volta.

**As abas e o segundo monitor.** As abas das vistas mudam de ordem pelo arrasto (um passo de desfazer). Arrastada
para fora da barra (ou pelo "Abrir a vista numa janela própria", no menu da aba), a vista vai para uma janela à
parte, para o outro monitor; a aba fica com o "Trazer de volta", e fechar a janela traz a vista. O painel solto tem a
opacidade no menu do alfinete (85 a 100 %) e fica mais transparente enquanto o mouse está no gráfico.

**O histórico do desfazer:** segurar o botão de desfazer (ou o clique direito nele, ou Ctrl+Alt+Z) mostra os passos;
o clique num deles volta ou refaz vários de uma vez. A paleta (Ctrl+K) acha também as vistas, os traços, as
anotações e as páginas do caderno, e o Enter leva até eles.

**As disposições das vistas**, no botão das disposições e na paleta: **Vistas: uma vista**, **Vistas: duas, lado a lado**, **Vistas: duas, empilhadas**, **Vistas: uma e duas** e **Vistas: quatro (2 × 2)**. Com a grade, **Ligar os eixos das vistas da grade** faz as vistas de tempo andarem juntas no tempo, e as de espectro na frequência. **Salvar a disposição da janela…** guarda com um nome os painéis abertos, os tamanhos, os soltos e a grade.

**Os painéis pela paleta:** **Soltar o painel por cima** e **Fixar o painel ao lado** fazem o mesmo que o alfinete, no Projeto, no Inspetor, no Painel de baixo e no Caderno.

## Abrir capturas e pacotes {#abrir}

Ctrl+O abre capturas (`.bin` do `ler_adc`, e o `.csv` e o `.h5` do `adc_tool`), projetos (`.shproj`) e pacotes do
`compactar` (`.zpaq.tar`); também dá para arrastar os arquivos para a janela, e o menu do projeto tem as capturas
recentes. Ao abrir, a interface confere o CRC das amostras (o cabeçalho v9 guarda o de todas): o resultado aparece no
Inspetor e na barra de baixo. Uma captura sem cabeçalho pede a taxa e os canais.

**Os pacotes** são extraídos para o cache dos pacotes numa tarefa (cada peça e cada arquivo conferidos pelo SHA-256 do
manifesto) e as capturas deles entram no projeto; abrir de novo o mesmo pacote usa o que já foi extraído. O limite e
o "Limpar" desse cache estão em Configurações → Cache. O projeto salvo lembra de qual pacote veio cada captura: se o
cache for limpo, ao abrir o projeto elas são extraídas de novo, sozinhas.

**Os dados de fora** (Ctrl+Shift+I, "Importar dados de fora…" no menu do projeto, ou arrastando o arquivo): um
registro de osciloscópio (`.csv`, `.txt`, `.m`, `.mat`), um CSV qualquer, um WAV ou um COMTRADE (o `.cfg` com o
`.dat`). Pelo código-fonte, também um Parquet e um TDMS do LabVIEW, com a biblioteca de cada um
(`uv sync --extra parquet --extra tdms`); os instaladores não as trazem. No CSV, o assistente mostra as primeiras linhas com o separador e o decimal achados; "Escolher as colunas"
deixa marcar as colunas de valores (clique no título) e a de tempo, ou dizer a taxa. Cada canal ganha a grandeza
(tensão ou corrente) e a escala (a razão de uma ponta de prova, o fundo de escala de um WAV). A captura importada
fica ao lado do arquivo (`nome.importado.h5`) e funciona como qualquer outra: espectro, bandas, qualidade, figuras.
Os valores são guardados em 16 bits, com o pico a 80 % do fundo de escala (o erro fica ~96 dB abaixo do pico).

## Gerar um sinal {#gerar-sinal}

"Gerar um sinal…" (no menu do projeto e na paleta) cria uma rede com **valores conhecidos**, para conferir um método de
análise ou para ensinar. Comece por um modelo pronto e mude o que quiser; a onda e o espectro ao lado se refazem:

- **Harmônicos**: a ordem, a porcentagem da fundamental e a fase.
- **Tons**: a frequência e o valor RMS. "Varre até" faz a frequência andar em linha reta até outra no fim do sinal; as
  colunas AM modulam a amplitude.
- **Ruído**: o ruído branco e as bandas de ruído, cada um com o seu valor RMS. A mesma semente dá sempre o mesmo ruído.
- **Eventos**: os afundamentos, as elevações (acima de 100 %), as interrupções (0 %) e os transitórios oscilatórios.
- **Conversor**: passa o sinal pelo ADS8688 da placa, com o ruído do datasheet, a saturação no fim da faixa e os 16 bits.

O sinal é gravado em `sinteticos/`, na pasta dos dados, e abre como qualquer captura. A receita inteira fica no arquivo. Em
Python, o mesmo gerador está em `supraharmonicos.sinteticos`.

## O modo didático {#didatico}

Três demonstrações para uma aula sobre o espectro, cada uma com um sinal do gerador e as vistas já arrumadas: a vista de
tempo em cima, o espectro embaixo e o inspetor com as opções que a lição muda. Os sinais são gerados uma vez (na pasta do
cache) e abrem no projeto como qualquer captura, com a marca "sintético". Elas também estão na paleta (Ctrl+K,
"Demonstração").

**A janela e o vazamento.** Um tom de 20 037,5 Hz em 0,2 s: os bins da FFT têm 5 Hz, e o tom cai no meio de dois. Com a
janela retangular, a energia escorre pelo espectro inteiro: o pé do pico fica só 52 dB abaixo dele a 1 kHz de distância, e
74 dB a 10 kHz. Troque a **Janela** no inspetor por Hann: o pé desce até o piso do ruído, uns 120 dB abaixo do pico, e o
pico fica mais largo. O valor do pico também muda: no meio de dois bins, a retangular mostra o tom 3,9 dB abaixo do que ele é, a
Hann 1,4 dB, e a flat-top acerta. Nenhuma janela é melhor em tudo: cada uma troca a largura do pico, a altura do pé e o
erro na amplitude. [Abrir no SH-Analyzer](sh-analyzer:demonstracao/vazamento)

**O aliasing.** O mesmo tom de 13 kHz, amostrado a 400 kS/s e a 20 kS/s, na mesma vista. As amostras lentas caem em cima
da onda rápida, e mesmo assim desenham uma onda de 7 kHz: a 20 kS/s, a Nyquist é 10 kHz, e um tom acima dela volta
espelhado, em 20 − 13 = 7 kHz. No espectro (com a frequência em log), o pico da captura lenta está em 7 kHz. Nada nas
amostras diz que a onda era de 13 kHz: só um filtro antes do conversor evita o engano. Na placa, a 400 kS/s, o mesmo
acontece acima de 200 kHz (veja [o assistente de aliasing](#aliasing)). [Abrir no SH-Analyzer](sh-analyzer:demonstracao/aliasing)

**A resolução e o tempo.** Dois tons de 20 000 e 20 030 Hz, num Welch de 200 Hz: um pico só. Baixe a resolução no
espectro: com 10 Hz os dois aparecem, separados por um vale de 6 dB, e com 5 Hz o vale passa de 70 dB. O preço é o
tempo: cada segmento dura 1/resolução (0,1 s com 10 Hz), e os 2 s do sinal dão 39 segmentos para a média, contra 799 com
200 Hz. Com menos médias, o espectro fica mais ruidoso, e o intervalo de confiança no rodapé alarga. Separar dois tons a
30 Hz pede segmentos bem mais longos que 1/30 s. [Abrir no SH-Analyzer](sh-analyzer:demonstracao/resolucao)

## O projeto {#projeto}

O painel do **Projeto** lista as fontes (as capturas abertas, com os canais) e as vistas. Arraste um canal para uma
vista, ou dê um duplo clique nele, para plotá-lo. O projeto (`.shproj`) guarda as fontes, as vistas, os traços com as
transformações, as anotações, as figuras e a disposição; Ctrl+S salva, e um salvamento automático recupera o
trabalho depois de uma queda. Uma captura que mudou de lugar é procurada pelo tamanho e pelo CRC. Uma que não foi
achada fica **ausente** (em vermelho), com os traços guardados: o clique direito nela, "Localizar a captura…", aponta
o arquivo (o CRC das amostras confere que é a mesma), e os traços voltam.

**Os comandos do projeto**, também na paleta (Ctrl+K): **Novo projeto** (Ctrl+N), **Abrir projeto…** (Ctrl+Shift+O), **Salvar o projeto** (Ctrl+S) e **Salvar o projeto como…** (Ctrl+Shift+S). **Nova vista** abre uma vista de tempo vazia, para plotar canais nela, e **Fechar a vista** (Ctrl+W) fecha a vista à frente; as duas se desfazem com o Ctrl+Z.

## O inspetor {#inspetor}

O **Inspetor** mostra o que está selecionado: de uma captura, o cabeçalho inteiro (a placa, o comando, as faixas, os
ganhos, a integridade); de um traço, o nome, a cor, a [aparência](#aparencia), a unidade, o ganho, o offset, o deslocamento no tempo e a
**cadeia de processamento** (as transformações, ver adiante). Os campos aceitam prefixos ("2,5k", "1,2 mV").

## A barra de cada vista {#barra-da-vista}

Toda vista tem a mesma barra em cima: **à esquerda, as escolhas dela** (o método, a escala, o trecho, o traço), que
descem para uma segunda linha quando a janela é estreita; **à direita, as ferramentas**, sempre na mesma ordem e na
mesma linha, só com o ícone (o nome aparece na dica). Quem prefere o nome ao lado do ícone liga **Nomes ao lado dos
ícones** no clique direito na barra, no menu da disposição (ao lado das abas) ou em Configurações → Aparência; sem
espaço, os nomes saem e fica o ícone. A setinha de um botão com menu (a grade) fica ao lado do ícone:

| Ferramenta | Tecla | O que faz |
|------------|-------|-----------|
| Exibir (o olho ▾) | — | As opções menos usadas (no espectro: a frequência log, os harmônicos, a diferença, as faixas CENELEC e a faixa da sonda). O botão diz quantas estão fora do padrão (o número ao lado do olho). |
| Voltar o zoom | Backspace | O zoom anterior. |
| Ajustar | F | Os dados inteiros na tela. |
| Zoom em caixa | Z | O próximo arrasto desenha a caixa; Esc desarma. |
| Grade | G | A grade de leitura: desligada (ao abrir); o primeiro G liga as linhas horizontais (as principais e as secundárias, tracejadas); o segundo, as verticais também (na frequência log, as secundárias são as de 2 a 9 de cada década); o terceiro desliga. A setinha ao lado escolhe o estado. Vai para o projeto, e a figura feita da vista a herda. |
| Valores | V | O número sob o mouse em cada curva (na vista de tempo, o mínimo e o máximo da coluna; de perto, a amostra), na imagem e nas barras. |
| Cursores | C | Os cursores C1 e C2. Na vista de tempo, a setinha ao lado os põe em 1, 2, 5, 10 ou 12 ciclos da rede, ou em quantos você quiser ([Medir ciclos](#tempo)). |
| Anotar | A | A barra de anotação. |
| Editar os dados | E | Na vista de tempo: seleciona um trecho e fica só com ele ([Recortar](#recortar)). |

**Os limites digitados:** o duplo clique nos números de um eixo, em qualquer gráfico, abre dois campos nas pontas
dele (no x, o começo à esquerda e o fim à direita; no y, o fim em cima e o começo embaixo), com os limites de agora
na unidade que o eixo mostra. Digite e tecle Enter (o Tab passa de um ao outro; o Esc desiste). Um número sozinho
está na unidade do eixo (num eixo em kHz, "0,1" é 100 Hz); com a unidade, vale o que foi escrito ("100 Hz", "2k").
O Voltar (Backspace) desfaz.

**As setas andam o gráfico** em qualquer vista, nos dois eixos (← e → o x, ↑ e ↓ o Y), como o arrasto com o botão do
meio (para os notebooks): 5 % da faixa (Ctrl: 10 %; Shift: 50 %). **+ e −** aproximam e afastam o x no centro (Alt + e Alt −: só o Y). Andam a caixa em que o
mouse passou por último. Com um cursor ou uma anotação escolhida, as setas andam ela; o Esc solta, e elas voltam a
andar o gráfico.

**A mira ligada:** com o mouse numa faixa da vista de tempo, uma linha fina marca o mesmo instante nas outras
faixas e nas vistas que seguem o tempo dela (as bandas, o espectrograma, a qualidade, os eventos).

**O projeto guarda o que cada vista mostra:** o x, o Y de cada faixa da vista de tempo, o Y do espectro, os cursores
e a grade de leitura voltam como estavam.

**Um problema?** "Relatar um problema…" (na paleta de comandos, Ctrl+K) grava num `.zip` o registro do aplicativo, o
estado dos gráficos abertos e as versões; as capturas, os projetos e o caderno ficam de fora. A mensagem que aparece
traz o **Abrir uma issue**: a página do GitHub com a versão e o sistema já preenchidos, onde você conta o que fazia e
arrasta o `.zip`. Nada é enviado sozinho. Se um gráfico desenhar errado, Ctrl+Shift+F5 o refaz.

**Exportar os dados da vista…** (na paleta, Ctrl+K) grava os dados da vista à frente em CSV, HDF5, MAT, NPZ, WAV, COMTRADE ou numa captura derivada.

## A vista de tempo {#tempo}

A forma de onda de cada traço, desenhada da pirâmide da captura (a navegação é imediata, mesmo em capturas de horas:
o desenho mostra o mínimo e o máximo de cada pixel, sem perder um pico). De longe, quando cada pixel cobre só um pedaço do
ciclo da rede, uma faixa clara atrás do traço mostra o mínimo e o máximo do ciclo inteiro: sem ela, uma senoide de amplitude
constante pareceria subir e descer. A roda do mouse aproxima (em cima de um
eixo, só nele; com Shift, anda no tempo), arrastar desloca, Z faz o zoom em caixa, F ajusta tudo e Backspace volta
ao zoom anterior; Alt e arrastar um traço o desloca no tempo. Os traços podem ter escalas próprias, faixas
separadas ou sobrepostas e eixos ligados entre vistas.

**Os cursores** (C) marcam C1 e C2: as Medidas trazem os instantes, o Δt, o 1/Δt e, de cada traço, os valores entre
eles. As setas andam com os cursores (Shift: dez passos); o Esc solta o cursor, e as setas voltam a andar o gráfico. As análises ligadas a esta vista usam a captura inteira,
a janela visível ou o trecho dos cursores (o seletor "Captura / Janela / Cursores" de cada uma).

**Medir ciclos:** a setinha ao lado do botão dos cursores tem "C1 e C2 em 1 ciclo", "em 2", "5", "10" e "12 ciclos" (10
ciclos em 50 Hz e 12 em 60 Hz são a janela de 200 ms das normas), e **Outro número de ciclos…**. O C1 vai para um zero
subindo da fundamental, e o C2, para o mesmo zero tantos ciclos depois. As Medidas mostram a frequência que eles dão, com a
incerteza, e a **fase** de cada outro traço em relação ao primeiro (negativa: atrasado). Quanto mais ciclos, menor a
incerteza da frequência.

**Tirar traços da vista:** selecione o traço (um clique perto dele, ou no chip; Ctrl + clique soma outro à seleção) e use **Remover os traços selecionados** (Del).

## A aparência dos traços {#aparencia}

Cada traço tem a sua cor, a sua espessura e o seu desenho. Eles ficam no projeto, e as figuras, os pacotes de publicação e o
PGFPlots saem iguais à tela.

**Um clique na curva** abre, ao lado dela, uma barra pequena: a cor, a espessura, o traço, o desenho e a opacidade. O último
botão dela leva ao inspetor, onde está tudo. O zoom, o Esc e o clique em outro lugar a fecham. Quem não a quer desliga
**Barra ao lado do que foi clicado** em Configurações → Aparência.

**No inspetor**, com o traço selecionado:

- **Cor:** as do tema (que mudam com o claro e o escuro) e, em **Outras cores**, três paletas (uma delas segura para o
  daltonismo), as recentes, o código (`#1e88e5`) e o **conta-gotas**, que pega a cor de um ponto da janela;
- **Espessura** (1 a 8 px), **traço** (contínuo, tracejado, pontilhado, traço e ponto, traço longo ou um padrão próprio) e
  **opacidade**. O tracejado anda com o sinal quando o gráfico anda;
- **Desenho:** a linha, os degraus (o valor de cada amostra mantido até a seguinte), só pontos, a linha com pontos, as
  hastes, a área até o zero e a envoltória;
- **Marcador** das amostras: a forma, o tamanho e o espaço entre eles;
- **Outra cor acima de um limite:** o que passa do valor muda de cor (e, se quiser, também abaixo do mesmo valor negativo);
- **Contorno**, que separa os traços sobrepostos; **o nome na ponta da curva**; e a **ordem** (atrás ou na frente dos outros);
- **Voltar ao traço simples** desfaz tudo isso, menos a cor.

Com vários traços selecionados, a mudança vale para todos. Cada mudança é um passo de desfazer. Enquanto o gráfico anda, um
traço pesado de pintar aparece fino, e o desenho inteiro volta quando ele para.

## O ímã e os ângulos {#ima}

O **ímã** prende os cursores e os desenhos nos pontos que importam da onda: os zeros e os picos. O comando **Ímã** (F3) o liga e
desliga, e a chave dele fica no rodapé da janela, ao lado da dos **Passos de ângulo** (F10). Ligado, perto de um ponto aparecem
a marca e o nome dele ("zero da fundamental ↑"), e o cursor vai para lá.

- **O zero e o pico são da fundamental**, e não do sinal cru: a ondulação do chaveamento cruza o zero muitas vezes por ciclo,
  e a fundamental, duas. Um ciclo medido assim no exemplo erra menos de 1 mHz. O clique direito na chave (ou a setinha dela)
  escolhe outra referência: um harmônico, o sinal filtrado até uma frequência ou o sinal como está;
- **os outros pontos** da vista de tempo: os ângulos da onda (de 30 em 30 graus, ou outro passo), os picos do sinal, as
  amostras, o cruzamento de dois traços ou com um nível, e o começo e o fim dos eventos. No espectro: os picos, os múltiplos
  da fundamental e o centro das bandas de 200 Hz;
- **os pontos dos desenhos:** as pontas, os cantos e os meios, os centros e os quadrantes, as interseções, a perpendicular e a
  tangente, e o ponto mais perto;
- **o raio** diz de quantos pixels ele puxa.

**Durante um gesto,** o Ctrl inverte o ímã (o solta, se está ligado; o liga, se não), e o Tab passa ao próximo ponto por
perto. Alt e as setas levam o cursor ativo ao ponto ao lado. Quando a vista não tem os zeros (menos de 3 ciclos, um trecho
longo demais, um sinal sem a rede), a chave mostra um aviso, e a folha dela diz por quê.

**Os passos de ângulo:** as linhas e as setas param nos múltiplos de 15 graus, e o ângulo aparece ao lado do mouse. O passo se
escolhe na chave (a roda do mouse em cima dela também o muda), e o ângulo pode contar da linha anterior. O Shift prende na
horizontal e na vertical. O ângulo é o da tela: uma linha a 30° muda de inclinação quando o zoom muda. Os retângulos, as
elipses, os textos e os marcadores **giram** pela alça de cima, nos mesmos passos, ou por **Giro**, no clique direito.

## As anotações: o gráfico como caderno {#anotacoes}

O gráfico aceita anotações como uma folha de caderno: textos, setas, linhas, retângulos, elipses, regiões, cotas de
Δt (ou Δf), níveis (uma linha horizontal: um limiar), marcadores e desenhos à mão livre. Elas são da vista: ficam no
projeto, acompanham o zoom e o pan e vão para a figura.

**A barra de anotação** abre pelo botão da caneta da vista (ou a tecla **A**), e fecha do mesmo jeito. Fechada, o
gráfico se comporta como sempre: ninguém rabisca sem querer. Aberta, cada ferramenta tem a sua tecla:

| Ferramenta | Tecla | Como se usa |
| --- | --- | --- |
| Escolher | V | o clique escolhe (Shift: soma à escolha), o arrasto move |
| Texto | T | o clique abre o campo ali mesmo; Enter grava, Shift+Enter quebra a linha, Esc desiste |
| Seta | S | arraste do alvo até onde fica o texto |
| Linha, retângulo, elipse | L, R, O | arraste de um canto ao outro (Shift: na horizontal, o quadrado, o círculo) |
| Região, cota | G, D | arraste de um x ao outro |
| Nível, marcador | H, M | um clique |
| Caneta, marca-texto | P, K | desenhe à mão livre; da mesa digitalizadora, a pressão afina e engrossa a linha |
| Borracha | E | apaga os desenhos que toca (a ponta de borracha da caneta também apaga) |

Uma anotação escolhida mostra as **alças**: as pontas da seta (o alvo também), da linha e da cota, as bordas da
região, os cantos e os lados do retângulo, da elipse e do desenho (que se esticam; Shift mantém a proporção) e o
canto do texto, que muda o tamanho da fonte. O duplo clique muda o texto. **O estilo** está na barra e no clique
direito: a cor (a do tema ou qualquer outra), o preenchimento e a transparência dele, a espessura, o traço
(tracejado, pontilhado...), a opacidade, a fonte (o tamanho, o negrito, o itálico e o texto num quadro), a ponta
da seta e a forma do marcador. Com anotações escolhidas, ele muda as escolhidas; sempre, fica para as próximas.
Ctrl+D duplica, Ctrl+] e Ctrl+[ mudam a ordem, Del tira, as setas do teclado andam um pixel (Shift: dez) e o
cadeado trava a anotação (ela não se move nem muda pelo mouse). Cada mudança é um passo de desfazer.

O clique direito no gráfico também põe cada tipo ali e, perto de uma anotação, muda o estilo dela; e leva ao
caderno de notas uma referência ao ponto, ao trecho entre os cursores, à janela visível ou à anotação.

**Nos pontos da onda:** o botão do ímã, na barra de anotação, é o mesmo do rodapé (F3). Com ele, a ponta da seta, o marcador e
os cantos se prendem nos zeros, nos picos e nos outros desenhos ([O ímã e os ângulos](#ima)).
Ao arrastar um desenho, as **guias** aparecem quando a borda ou o meio dele se alinha com outro, e quando os vãos entre
três ficam iguais; o Ctrl o solta delas.

**A lista das anotações** (a aba **Anotações** do painel de baixo) mostra as da vista à frente, por grupo, com o
tipo, o texto e onde estão. O clique leva o gráfico até a anotação; a caixa a mostra ou esconde (a escondida não vai
para a figura); "Pôr no grupo…" junta as escolhidas numa camada, que se mostra e se esconde junta; "Travar todas"
e "Mostrar todas" valem para a vista inteira.

**A anotação de medida:** o clique direito no gráfico, "Medir o trecho" (entre os cursores, se ligados), escolhe o
traço e a medida: o RMS, o RMS sem o DC, o pico a pico, o pico, a média, a f₁ ou a THD. O número sai das amostras do
trecho, com a cadeia do traço, e se refaz quando ela muda (o filtro, a sonda). **Os carimbos** guardam um estilo com
nome (o botão dos carimbos, na barra de anotação, e o menu da anotação) e o aplicam às escolhidas num clique.
**Copiar e colar:** Ctrl+C e Ctrl+V no gráfico (ou o menu) levam as anotações escolhidas para outra vista ou outro
projeto, como texto (o JSON delas).

## O caderno de notas {#caderno}

Um bloco de notas sempre à mão: **Ctrl+Shift+N** (ou o botão do caderno, no alto da janela) o abre no lado
direito, em qualquer área, e o recolhe. Ele abre **por cima** do gráfico, sem o empurrar; o alfinete o fixa ao lado,
como os outros painéis. As páginas são arquivos Markdown na pasta `caderno` da pasta de dados (as
mesmas que qualquer editor abre); a gravação é sozinha.

O editor entende o Markdown enquanto se escreve: `#` faz um título (`##` um subtítulo), `**negrito**`, `*itálico*`,
`~~tachado~~`, `` `código` ``, as listas (`-` e `1.`), as tarefas (`- [ ]`, e a feita, `- [x]`), as citações (`>`),
os blocos de código (```` ``` ````), as tabelas e os links. As listas continuam no Enter (um item vazio as acaba) e Tab
muda o nível. Numa **tabela**, o Tab alinha as colunas e vai à próxima célula (da última, abre uma linha nova), o
Shift+Tab volta e o Enter põe uma linha embaixo; numa última linha vazia, ele acaba a tabela. A barra e os atalhos põem cada marcação: Ctrl+B, Ctrl+I, Ctrl+K (o link), Ctrl+Shift+X (o tachado),
Ctrl+1, 2 e 3 (os títulos) e Ctrl+Shift+L (a tarefa). "Ver" mostra a página formatada, com a matemática
desenhada: `$\Delta f$` no meio do texto e `$$P = V I \cos\varphi$$` sozinha, como nas figuras (fora do código;
`\$` é o cifrão). Uma imagem colada (Ctrl+V)
fica guardada no caderno, e "Imagem da vista" põe a do gráfico à frente.

**As referências aos gráficos** são links para um ponto ou um trecho de uma vista: o clique direito no gráfico
("Referenciar este ponto no caderno", "...o trecho entre os cursores", "...a janela visível"), o botão da barra de
anotação ou o "Referência à vista" do caderno. O clique na referência (no editor, Ctrl+clique) leva a vista até
ali, com o mesmo zoom, e destaca o ponto ou o trecho por um instante; uma referência de outro projeto pergunta se
ele deve ser aberto. O Inspetor da vista diz em quantas páginas ela é citada, com o link para cada uma.

**As notas do projeto:** com o projeto salvo num arquivo, a página dele fica ao lado do `.shproj` (e vai com ele),
fixa no alto da lista do caderno e na paleta. **Exportar a página** (o botão de exportar do caderno) grava o PDF ou
o HTML, com as imagens dentro, as fórmulas desenhadas e as referências como texto.

## As medidas {#medidas}

A aba **Medidas** mostra os números da vista à frente: na vista de tempo, os dos cursores; nas de frequência, os dos
cursores delas. Com a vista de tempo à frente, a linha de cima tem a janela visível (ou os cursores) e, à direita, a
**escala por divisão**, como a de um osciloscópio: quanto vale uma divisão da grade (o espaço entre as linhas
principais) no tempo e no Y de cada faixa ("1 s/div · 100 V/div · 2 A/div"). Ctrl+C copia a tabela para a planilha com o separador decimal das configurações (a vírgula, em
português).

## A incerteza dos números {#incerteza}

Com o botão **±** das Medidas ligado (o padrão), cada número vem com a sua **incerteza expandida**: "2,0010 ± 0,0014 V" quer
dizer que o valor certo está nesse intervalo em cerca de 95 % dos casos (k = 2). O ± aparece nas medidas de tempo, nos
níveis dos cursores do espectro e no RMS das bandas IEC. **Pare o mouse num número** para ver de onde ele vem: o ganho e o
offset do conversor, a sonda, a janela, o ruído, da maior parcela para a menor.

- **"sem a sonda"**, na linha de cima: o perfil da sonda não diz o quanto ela erra, e o ± é só o do conversor e o da conta.
  Quase sempre a sonda é a maior parcela: grave a dela no perfil (`--incerteza-estimada-pct`, no gerador de perfis).
- **Um número sem ±**: os dados são importados, a captura não registra a faixa, ou uma etapa da cadeia muda a grandeza (a
  derivada, uma expressão). A dica diz qual.
- **Em dB**, o ± é o maior dos dois lados do intervalo, que não é simétrico. Um tom entre dois bins erra mais: o nível do
  bin vizinho diz quanto a janela perdeu. No modo ruído vale o intervalo de confiança do Welch.
- **Na planilha** (Ctrl+C) vão as incertezas padrão, nas colunas `u(...)`, com o `k` e o que falta no orçamento.

As contas, os limites do conversor e a conferência estão no [documento da incerteza](https://github.com/Canela-san/SH-Analyzer/blob/main/docs/uncertainty.md).

## As transformações e a expressão {#transformacoes}

A **cadeia** de um traço (no Inspetor) aplica, em ordem, as etapas: o ganho e o offset, os filtros (passa-baixas,
passa-altas, passa-faixa e rejeita-faixa, Butterworth de fase zero), remover o DC, a correção pela sonda (o perfil),
a derivada, a integral (com o corte que impede a deriva), o RMS móvel, a envoltória (Hilbert), a frequência
instantânea e a **expressão**. A prévia é calculada no trecho visível; a captura inteira é transformada em segundo
plano e guardada no cache.

**A expressão** faz uma conta amostra a amostra com o traço (`a`) e os canais da captura (`c0` a `c15`): `a - c1`,
`a * c1` (a potência instantânea), `sqrt(c0^2 + c1^2)`. Valem as quatro operações, a potência (`^`), `pi`, `e` e as
funções `abs`, `sqrt`, `exp`, `log`, `log10`, `sin`, `cos`, `tan`, `atan`, `sign`, `min`, `max`, `atan2` e `hypot`. A
conta é lida por um analisador próprio (nunca `eval`), e um erro diz o que e onde.

## O espectro {#espectro}

**Para abrir:** com uma vista de tempo à frente, **Abrir o espectro da vista** (Ctrl+E), no menu **Análises** do canto das abas ou na paleta (Ctrl+K).

O espectro de cada traço da vista ligada. **A FFT** usa o trecho inteiro (com a janela escolhida, ou sincronizada
com a fundamental pela IEC 61000-4-7: 10/12 ciclos, retangular); **o Welch** faz a média de segmentos (a resolução e
a sobreposição escolhidas) e diz o **intervalo de confiança de 95 %** de cada bin (pelos graus de liberdade da janela
e da sobreposição: com mais segmentos, o intervalo estreita). O modo **tom** dá a amplitude de pico de um tom; o modo
**ruído**, a densidade espectral (unidade²/Hz).

Os picos (acima do piso) podem ser marcados. **O aviso de imagem**: o único anti-aliasing da cadeia é o passa-baixa
de 2ª ordem do ADS8688 (~15 kHz); acima de ~0,24 da taxa (96 kHz a 400 kS/s), uma entrada em fs − f chega ao espectro
menos de 20 dB abaixo de uma real em f, e um pico dali pode ser uma imagem. O **assistente de aliasing** separa.

Os **harmônicos** de f₁ vêm desligados ao abrir: ligue-os no **Exibir** (o olho), junto com a frequência log, a
Diferença e as faixas CENELEC (as mesmas opções estão no Inspetor). Ligados ali, a vista vai até o 50º harmônico (o
Voltar desfaz): as linhas tracejadas na cor de acento, com a ordem de cada uma no alto, e um ponto no nível de cada
harmônico. Eles pedem a FFT sincronizada (o f₁); sem a fundamental no trecho (no Welch, por exemplo), um aviso diz
por que nada aparece.

**Comparar capturas:** ponha na vista de tempo o mesmo canal de duas capturas (antes e depois de ligar uma carga,
dois dias) e ligue a **Diferença** (no Exibir): os outros traços viram o nível deles menos o do primeiro, em dB, bin a bin (na
grade de cada um); o primeiro é o zero, e o rótulo do eixo diz para quem. **CENELEC** marca as faixas A (3 a
95 kHz), B (95 a 125 kHz), C (125 a 140 kHz) e D (140 a 148,5 kHz) da comunicação pela rede (EN 50065-1).

**A faixa da sonda:** com a correção de sonda, a faixa válida do perfil fica sombreada, na cor do traço; a **Faixa da
sonda** (no Exibir) a esconde, para ver as bordas sem o sombreado. O espectro começa no primeiro bin acima de 0 Hz:
a conta tira a média antes da FFT, e o 0 Hz não mede o DC.

### Qual método usar

| Método | Quando usar | O que custa |
| --- | --- | --- |
| **FFT** | os harmônicos e os tons estáveis; é o padrão | o trecho inteiro na memória (até 16 M amostras) |
| **Welch** | o ruído e os supraharmônicos largos, com um trecho longo para a média | o mais barato: lê aos pedaços |
| **Multitaper** | o ruído num trecho **curto**, em que o Welch teria poucos segmentos | 7 FFTs por segmento, e cada tom vira um patamar de ±4 bins |
| **Zoom** | a frequência e o nível de um tom, ou a forma de uma emissão estreita | ~4 s para 16 M amostras |

**O multitaper** vê o mesmo segmento por várias janelas ortogonais (as de Slepian) e faz a média delas, com pesos que tiram
da conta as janelas em que a rede vaza. A linha embaixo do gráfico diz a largura do patamar e o intervalo de confiança; o
**NW**, no Inspetor, troca variância por largura. **O zoom** calcula só a faixa que estava à vista quando você o escolheu,
numa grade bem mais fina que a da FFT; o botão com a faixa, ao lado, a refaz com a que está à vista agora. Ele não separa
mais que a FFT do mesmo trecho: só deixa de perder nível quando o tom cai entre dois bins. Os **picos marcados** não perdem
nível em nenhum método: a forma da janela diz onde o tom caiu, e a marca mostra o nível e a frequência dele.

A **coerência e a função de transferência H₁** entre dois canais ficam na vista de [transferência](#transferencia).

## Medir os tons {#tons}

"Medir os tons…" (no menu das análises e na paleta) dá a frequência, o RMS e a fase de cada tom da faixa à vista no
espectro, no mesmo trecho dele, com a incerteza. Mude a faixa, o traço ou os cursores, e a tabela se refaz.

| Método | Quando usar | O que custa |
| --- | --- | --- |
| **DFT interpolada** | o padrão: tons separados por mais de ~4/T (T é a duração do trecho) | uma FFT |
| **Goertzel** | você já sabe as frequências e quer só o nível e a fase nelas | uma passada por frequência |
| **ESPRIT** | dois tons **mais próximos** do que a FFT separa, com pouco ruído | menos de 1 s numa faixa estreita |
| **MUSIC** | o mesmo, para conferir o ESPRIT por outro caminho | menos de 1 s numa faixa estreita |

Nos tons próximos, use uma faixa estreita (algumas centenas de Hz) e, se souber, diga **Quantos** são. "Automático" conta os
que passam do ruído. A fase é a do começo do trecho, no referencial seno. O ± da frequência inclui o relógio da placa
(±50 ppm, 1 Hz em 20 kHz), que costuma ser muito maior que o do ruído.

## As bandas IEC {#bandas}

**Para abrir:** com uma vista de tempo à frente, **Abrir as bandas IEC da vista** (Ctrl+Shift+B), no menu **Análises** do canto das abas ou na paleta (Ctrl+K).

As bandas de 200 Hz de 2 a 150 kHz (IEC 61000-4-7, anexo B) ao longo do tempo, num mapa ligado ao tempo, e a tabela
com o P95, o RMS, o máximo e o mínimo de cada banda. "Sincronizar" usa as janelas de 10/12 ciclos da fundamental
(IEC 61000-4-30) no lugar dos 200 ms fixos.

**O limite:** escolha uma curva no seletor ao lado de "Sincronizar" e a tabela ganha o limite e a **margem** de cada
banda (o limite menos a estatística escolhida, em dB; negativa, a banda passou, e a linha fica vermelha), o perfil
mostra a estatística por banda com o limite tracejado e um x nas que passam, e a informação diz quantas passaram e a
pior margem. **O programa não traz os valores das normas** (IEC 61000-2-2, IEC 61000-2-12, CISPR, EN 50065-1 são
publicações pagas): em "Editar as curvas…", digite os pontos da sua cópia, ou cole de uma planilha (a frequência e o
nível por linha; "9k" vale 9000), escolha a grandeza (tensão em dBµV, corrente em dBµA) e diga na **fonte** a
norma, a edição e a tabela. Entre os pontos, a reta em log f; dois pontos na mesma frequência fazem um degrau (vale
o menor); fora da curva, sem margem. As curvas ficam na pasta de dados do usuário (`limites/`), e o projeto guarda
uma cópia da escolhida, para abrir igual em outra máquina.

## O espectrograma {#espectrograma}

**Para abrir:** com uma vista de tempo à frente, **Abrir o espectrograma da vista** (Ctrl+Shift+E), no menu **Análises** do canto das abas ou na paleta (Ctrl+K).

O espectro ao longo do tempo (o Welch de cada coluna), ligado à vista de tempo: os supraharmônicos que aparecem e
somem, as frequências que andam com a carga. As cores vão do nível mais alto **à vista** para baixo, na faixa
dinâmica escolhida: um zoom na emissão tira a rede da conta, e o que estava da cor do fundo aparece.

### Seguir a crista

A frequência de chaveamento de um inversor ou de um carregador anda com a carga. Dê zoom na faixa da emissão e ligue
**Exibir ▾ → Seguir a crista**: o caminho dela aparece por cima do mapa, e a linha de informação diz por onde ela andou,
o RMS e em quanto do trecho ela está acima do ruído.

- **A faixa** é onde a emissão é procurada. As bordas tracejadas se arrastam no mapa, ou digite os valores.
- **A largura** é a da emissão: uns 4 bins para um tom, 1 a 3 kHz para um chaveamento modulado pela rede. A frequência
  é o centro de gravidade do que está nela, e o RMS é a soma, com o piso descontado.
- **Só o que se move** desconta o nível que cada frequência tem quase sempre. Use quando uma linha fixa mais forte
  prende o caminho; uma emissão parada some junto.
- **Virar uma fonte…** grava a frequência e o RMS no tempo como uma captura. A frequência entra na vista de tempo, no
  mesmo instante do sinal, e vale tudo o que vale para um traço: os cursores, as medidas, a figura, a exportação.
- Os **cursores** (C) leem a frequência e o RMS da crista em cada um.

O caminho é o mais forte que não dá saltos impossíveis (a programação dinâmica de Viterbi): numa falha da emissão ele
segue reto entre os dois lados, e o trecho fica sem o traço. Onde a faixa só tem ruído, a linha de informação diz isso.
Numa emissão que é uma nuvem larga, sem uma linha clara no mapa, o caminho é só o centro da parte mais forte: confira
trocando a resolução, e use o que não muda com ela.
Um tom que varre 30 kHz em 2 s é seguido com menos de 60 Hz de erro em bins de 200 Hz; uma emissão larga, com menos de
250 Hz.

## Os harmônicos {#harmonicos}

**Para abrir:** com uma vista de tempo à frente, **Abrir os harmônicos da vista** (Ctrl+Shift+H), no menu **Análises** do canto das abas ou na paleta (Ctrl+K).

Os harmônicos da fundamental (a FFT sincronizada da IEC 61000-4-7): de cada ordem, a amplitude, a porcentagem da
fundamental e a fase, e o THD; os cursores leem a ordem. A norma usa 200 ms (12 ciclos em 60 Hz). Com menos de 5 ciclos no
trecho, a frequência da fundamental pode errar perto de 2 %, e os harmônicos vão junto: a vista avisa, e basta mostrar mais
tempo no gráfico.

## O XY e a potência {#xy}

**Para abrir:** com uma vista de tempo à frente, **Abrir o XY e a potência da vista**, no menu **Análises** do canto das abas ou na paleta (Ctrl+K).

Um traço contra outro (o laço V × I, a histerese de um núcleo): a curva, ou a densidade quando o trecho tem muitas
amostras. O XY abre com a tensão na horizontal e a corrente na vertical; escolher num seletor o traço que está no outro
troca os dois de lugar. Com uma tensão e uma corrente, em qualquer eixo, a tabela traz **a potência pela IEEE 1459**: P,
S, o FP, a ativa, a reativa e a aparente da fundamental (P₁, Q₁, S₁), o cos φ₁, φ₁, a aparente não fundamental Sₙ e os
THD da tensão e da corrente, em ciclos inteiros da fundamental. De duas correntes ou de duas tensões não há potência, e a
tabela diz isso. Sem o ganho da sonda, a corrente está em volts no pino e a potência sai em V²: diga o ganho em
[Corrigir os dados da captura](#corrigir). Os dois traços ficam no mesmo instante (o deslocamento de cada um vale) e
precisam da mesma taxa.

## O histograma e as estatísticas {#histograma}

**Para abrir:** com uma vista de tempo à frente, **Abrir o histograma e as estatísticas da vista**, no menu **Análises** do canto das abas ou na paleta (Ctrl+K).

A distribuição dos valores do traço (as colunas em contagem linear ou logarítmica, e a curva acumulada) e a tabela:
a média, o RMS, o desvio-padrão, a assimetria, a curtose, os percentis 1, 5, 50, 95 e 99, o mínimo, o máximo e o fator
de crista. Sem cadeia, a contagem é a dos códigos do ADC (exata), com as amostras saturadas e a ocupação da faixa.

## Os eventos {#eventos}

**Para abrir:** com uma vista de tempo à frente, **Abrir os eventos da vista**, no menu **Análises** do canto das abas ou na paleta (Ctrl+K).

A lista dos eventos do traço, num gráfico com uma linha por tipo (ligado ao tempo) e numa tabela; **um clique numa
linha mostra o evento na vista de tempo**. Os tipos:

* **afundamentos, elevações e interrupções** (o traço é uma tensão): o RMS de um ciclo, atualizado a cada meio ciclo,
  contra a referência (a dada, ou a mediana do trecho): abaixo de 90 %, de 5 % e acima de 110 %, com a histerese de
  2 % no fim (IEC 61000-4-30);
* **os picos de supraharmônicos**: as janelas de 200 ms em que o RMS de 2 a 9 kHz ou o de 9 a 150 kHz passa de 10
  vezes a mediana (as janelas com um degrau de tensão ficam de fora: o degrau espalha a fundamental pelo espectro);
* **a saturação** (as amostras no fundo de escala do ADC), **as descontinuidades** (um salto que não segue a forma
  de onda) e **o registro do `ler_adc`** (os buffers sobrescritos e as amostras atrasadas).

## A qualidade de energia {#qualidade}

**Para abrir:** com uma vista de tempo à frente, **Abrir a qualidade de energia da vista**, no menu **Análises** do canto das abas ou na paleta (Ctrl+K).

Os índices em janelas de 10 ciclos (50 Hz) ou 12 (60 Hz), sincronizadas com a fundamental (IEC 61000-4-30): a
frequência, o RMS, o THD (até a 40ª), o fator K (até a 50ª), os fatores de crista e de forma, e o RMS de 2 a 9 kHz e
de 9 a 150 kHz. O gráfico mostra um índice ao longo do tempo e os agregados de 150/180 ciclos (~3 s); a tabela traz o
mínimo, a média, o P95, o P99 e o máximo de todos. **Marcar os eventos** faz a marcação da norma: as janelas com um
afundamento, uma elevação ou uma interrupção (o RMS de meio ciclo fora de 90 a 110 % da mediana) saem das
estatísticas e dos agregados (os círculos vazios no gráfico). Num traço de corrente, desligue a marcação. "Copiar
as janelas" leva todos os índices de cada janela para a planilha.

## A transferência {#transferencia}

**Para abrir:** com dois traços numa vista de tempo, **Abrir a transferência entre dois traços**, no menu **Análises** do canto das abas ou na paleta (Ctrl+K).

A função de transferência H₁ = Pxy/Pxx do traço da vista (a entrada) para outro (a saída), pelo Welch: o ganho (dB)
e a fase com **o intervalo de confiança de 95 %** (a faixa: o círculo de confiança de Bendat e Piersol, com o ruído
na saída), e a **coerência** γ² (perto de 1: a saída vem da entrada; perto de 0: ruído ou não linearidade). A
resolução fina dá menos médias e um intervalo mais largo. Os cursores leem |H|, a fase e γ² em duas frequências.

## As métricas de bancada {#metricas}

**Para abrir:** com uma vista de tempo à frente, **Abrir as métricas de bancada da vista**, no menu **Análises** do canto das abas ou na paleta (Ctrl+K).

As contas do `medir_captura` num traço, para caracterizar a cadeia com um sinal conhecido: o tom (a frequência e a
amplitude), o THD, o SINAD, o SNR, o ENOB (corrigido pelo fundo de escala), o SFDR, o ruído (em LSB), a densidade do
ruído, o jitter da amostragem, o salto de fase entre segmentos (uma amostra perdida aparece como ~1) e a saturação; e
os harmônicos em dBc (os dobrados pela Nyquist, vazados). Meça o canal sem cadeia: com uma, os números descrevem o
traço, não o ADC. Na tomada, a frequência da rede passeia, e a fase varia mais que a de uma amostra perdida: o cartão do
salto fica em "—", e a tabela diz de que tamanho um salto teria de ser para aparecer.

## O assistente de aliasing {#aliasing}

**Para abrir:** **Assistente de aliasing…**, na paleta (Ctrl+K): ele separa os picos reais das imagens com duas a quatro capturas em taxas diferentes.

Separa os picos reais das imagens com **duas a quatro capturas do mesmo sinal em taxas diferentes** (ex.: 400, 390,625
e 320 kS/s): um componente real fica no mesmo lugar em todas; uma imagem muda de lugar, e as posições dizem de onde
ela veio. Escolha as fontes abertas e o canal; a tabela diz, de cada componente, a entrada, onde ele aparece em cada
captura e o diagnóstico (real, imagem, ambíguo: uma taxa a mais decide). As amostras são as do pino do ADC.

## O Instrumento {#instrumento}

**Para abrir:** com uma vista de tempo à frente, **Abrir o Instrumento da vista**, no menu **Análises** do canto das abas ou na paleta (Ctrl+K).

Os traços da vista sobrepostos no disparo de um deles, como num osciloscópio: 10 divisões de tempo e 8 de valor, o
tempo por divisão (automático: dois ciclos) e a escala por divisão e o offset de cada traço (automática: a série
1-2-5). O disparo tem a borda, o nível e a histerese (o ruído em cima do nível não dispara de novo). **Rejeitar AF**
procura o disparo no traço passado por um passa-baixa de 1 kHz, de ida e volta (sem atraso): a rede dispara uma vez
por ciclo mesmo com um surto de supraharmônicos por cima, que cruzaria o nível muitas vezes; os traços na tela não
mudam (para disparar num sinal acima de ~1 kHz, deixe-o desligado). **A persistência**
pinta cada traço mais forte onde mais amostras passaram; o **ciclo médio** vem por cima, e a tabela traz o RMS, o pico
a pico e a média dele, e a frequência e o desvio do período do disparo. O RMS e a média são de **ciclos inteiros**, mesmo
quando a tela corta um pelo meio; com menos de um ciclo na tela, são os da janela, e a célula diz "(janela)". A
frequência sai da reta por todos os disparos: uma ondulação em cima do cruzamento não a muda.

## Os perfis de sonda {#perfis}

**Para abrir:** **Abrir os perfis de sonda**, na paleta (Ctrl+K): o Bode de cada perfil e qual perfil cada canal usa.

Os perfis de sonda (o ganho e a fase da sonda, do frontend e do ADC, de ponta a ponta) com o Bode de cada um, e qual
perfil cada canal usa. A correção pela sonda entra na cadeia de um traço.

## Alinhar dois traços {#alinhar}

**Para abrir:** com um traço selecionado, **Alinhar o traço selecionado a outro…**, na paleta (Ctrl+K): o deslocamento no tempo que alinha o traço a outro da vista.

"Alinhar…" (no Inspetor ou no menu Análises) mede o atraso de um traço em relação a outro da mesma vista, pela
correlação cruzada ou pelos cruzamentos por zero, no trecho dos cursores ou na janela visível, e aplica o
deslocamento no tempo que os alinha (num passo de desfazer).

## Recortar a captura {#recortar}

**Para abrir:** **Editar os dados (recortar um trecho)**, na paleta (Ctrl+K), ou a tecla E num gráfico: arrastar sobre o trecho e Enter (Esc fecha).

Uma hora a 400 kS/s ocupa 2,9 GB; dez segundos dela, 8 MB. **Editar os dados** (o botão da barra da vista de tempo, a
tecla **E**, o clique direito no gráfico ou a paleta) deixa na tela só o trecho que interessa:

1. **Selecione no gráfico:** arraste de um lado ao outro, ou puxe as duas bordas. O que vai sair aparece apagado, em todas
   as faixas. Com os cursores ligados, a seleção começa entre eles. A roda do mouse continua ampliando, e o botão do meio,
   andando.
2. **Acerte os dois lados**, se quiser: os campos aceitam segundos (`1 800,3`), `300 ms`, `30 min`, o tempo passado
   (`00:30:00`) e a hora do relógio da placa (`14:32:05,5`). Ao lado, a duração, as horas e o tamanho do que fica.
3. **Recortar** (ou Enter): o gráfico desliza até o trecho, e o resto some. O **Ctrl+Z** o traz de volta, na janela de
   antes. O Esc fecha a edição sem recortar.

O arquivo original não é tocado: o trecho vai para uma captura nova, ao lado dele (`rede 1800-1810 s.bin`), que entra no
projeto já desenhada, com as transformações dos traços prontas.

- **Numa vista com várias capturas,** todas são recortadas no mesmo trecho, num passo só de desfazer.
- **Escolher os canais, a taxa e o arquivo…** (no menu ao lado dos botões) abre o diálogo: a captura, o trecho pelos
  cursores, pela janela ou ela inteira, os canais que ficam, a taxa, o antes e o depois, o nome do arquivo e a lixeira.
- **Sem perda:** os códigos do ADC são copiados como estão, e o arquivo novo é relido e conferido antes de entrar no
  projeto. O inspetor diz de que captura ele veio, o trecho, os canais e a taxa.
- **Reduzir a taxa** guarda uma amostra a cada tantas, depois de um filtro antialias: o que passava da nova metade da taxa
  sai (100 dB abaixo), em vez de aparecer dobrado numa frequência onde não existe. O espectro vale até 80 % dessa metade, e
  o diálogo diz até quantos Hz antes de gravar. De 200 kS/s para 20 kS/s, por exemplo, ele vai até 8 kHz.
- **O projeto acompanha:** os traços, as vistas, os cursores, as anotações e os painéis das figuras passam para o tempo
  novo, que começa em 0 s. O resumo fica na cor de aviso quando alguma anotação está fora do trecho, e a dica dele as
  lista; o Desfazer as devolve. Numa vista com traços de outras capturas, o tempo dela fica, e o traço recortado anda para
  o lugar em que estava.
- **Tirar** faz o contrário do Recortar: o trecho sai, e o que vem antes e o que vem depois viram duas capturas, cada uma
  na hora dela. Na vista, o que saiu aparece como um vazio. As duas pontas nunca são coladas: a emenda quebraria a fase e
  inventaria supraharmônicos.
- **Dividir a captura** nas duas bordas do trecho está no menu ao lado; num ponto só, no clique direito do gráfico
  (**Dividir a captura aqui**).
- **Recortar as regiões marcadas** (no mesmo menu) grava um arquivo para cada região das anotações da vista, e as
  capturas novas entram no projeto ao lado da atual, que não muda.
- **O original** fica onde está. "Mandar o original para a lixeira" é uma opção à parte, desmarcada, e não vale para uma
  captura que outra fonte do projeto usa, para a de um pacote nem para o exemplo.

## Os trechos ruins {#trechos-ruins}

Um conector que soltou ou uma saturação no meio de uma captura longa estraga a média, o espectro e as estatísticas do
resto. Em vez de jogar a captura fora, selecione o trecho com o **Editar os dados** e escolha **Marcar o trecho como
ruim** no menu ao lado dos botões. O gráfico o mostra hachurado, as amostras não mudam, e as contas passam a pulá-lo:

- **O RMS, a média, os picos, o histograma e as estatísticas** usam só as outras amostras. A f₁, que precisa de um sinal
  contínuo, sai da maior parte boa.
- **O Welch** tira da média os segmentos que tocam no trecho; **o espectrograma** e **as bandas IEC** deixam um vazio, e as
  estatísticas das bandas não contam essas janelas.
- **A qualidade de energia** deixa sem valor as janelas de 10/12 ciclos que tocam no trecho, e **os eventos** não listam o
  que está nele.
- **A FFT sincronizada, os harmônicos, a potência, a transferência e as métricas** são de um segmento só: usam a maior
  parte sem o trecho, e a vista avisa.

A barra de baixo de cada vista e a tabela de medidas dizem "sem o trecho marcado como ruim" quando ele está na região. A
marca é da captura: vale para todos os canais e vistas, fica no projeto, acompanha o recorte e se desfaz com o Ctrl+Z.
Para tirá-la, clique com o botão direito em cima dela. Num traço com um filtro, marque com folga: o filtro espalha o
defeito para os lados.

## Corrigir os dados da captura {#corrigir}

**Para abrir:** **Corrigir os dados da captura…**, na paleta (Ctrl+K): o título, a descrição, a grandeza, a sonda e o ganho, numa cópia. O original não muda.

Uma captura feita com o título em branco, a sonda errada ou sem o ganho se conserta pelo **Corrigir…** do inspetor, pelo
clique direito na árvore ou pela paleta. O diálogo mostra o título, a descrição e, de cada canal, a grandeza, a sonda e o
ganho (as unidades por volt; vazio, os valores ficam em volts). A correção vai para uma cópia, ao lado da captura
(`rede corrigida.bin`), que toma o lugar dela no projeto com os mesmos traços. As amostras são as mesmas, o original não
muda, e o inspetor da cópia diz os valores de antes.

## As figuras {#figuras}

Sem figura, a página diz o passo seguinte e as propriedades ficam apagadas até ela existir: sem gráfico nenhum no
projeto, o **Ir para a Análise** (plotar um canal) ou a **Página em branco** (para uma imagem); com eles, a **Nova
figura**, com o gráfico aberto na Análise.

A área **Figuras** monta figuras para publicação: "Fazer uma figura com a vista" leva a vista à frente para uma
figura (os painéis podem ser congelados ou religados à vista); as páginas dão a largura de uma coluna da IEEE ou da
Elsevier, e os modelos de estilo guardam o seu; a figura é exportada em PDF, SVG, EPS, PGF (o LaTeX com as fontes do
documento), **pgfplots** (o código e os dados em tabela, editáveis no LaTeX), PNG ou TIFF, ou copiada. O **pacote reproduzível** (`.zip`) guarda a figura, os dados e o programa que a
redesenha, e um notebook (`analise.ipynb`) para continuar no Jupyter: a figura, os pontos dela e, com a
`supraharmonicos.api` e as capturas, os sinais de cada traço com a mesma receita (o filtro, a sonda e o DC; as outras
etapas são só da interface, e a célula avisa). "Exportar os dados da vista…" grava os números em CSV, HDF5, WAV (ponto flutuante de 64 bits, nas
unidades; crus, os códigos em PCM de 16 bits) ou COMTRADE 1999 binário (o `.cfg` com o `.dat`), para abrir em outro
programa de qualidade de energia ou de áudio. Com as bibliotecas opcionais (no código-fonte), também em **Parquet** (o pandas, o
polars e o DuckDB) e em **TDMS** (o LabVIEW e o DIAdem); sem elas, os dois não aparecem na lista. **Captura** grava os traços numa captura nova, que entra no projeto como
fonte: a **fonte derivada**, para medir, comparar ou exportar o sinal já filtrado ou corrigido como se fosse uma captura
(de qualquer tamanho; ela começa em 0 s, e o instante do trecho fica na proveniência ao lado).

**Saem os dados originais**, como a captura os gravou, a não ser que você peça outra coisa no diálogo:

- **Aplicar as transformações dos traços** grava cada traço depois da cadeia dele (o filtro, a sonda, a integral…).
- **Filtrar só nesta exportação** aplica um filtro aos traços que saem sem transformação, sem mudar a vista.

As duas começam desmarcadas a cada exportação, e o diálogo lista o que cada traço leva. O nome do arquivo ganha
"filtrado", e os metadados dizem que os dados originais não estão nele. O filtro começa antes do trecho, então as pontas do
arquivo são as da captura inteira filtrada, sem transitório.

**Uma figura nova já nasce publicável.** O **+** faz a figura da vista de tempo aberta na Análise com três ciclos da rede,
o espectro dela, os títulos e as unidades. Se o projeto ainda não tem o espectro, ele é aberto na Análise, pelo método de
Welch. Sem a rede no sinal (um tom de teste, um trecho curto), o painel do tempo mostra o que a vista mostra. O botão
**Fazer uma figura com a vista**, na Análise, leva só aquela vista, com o zoom dela.

**A tela.** À esquerda ficam o que se põe na página e a lista de camadas; no centro, a página, com a barra de ferramentas
em cima; à direita, as propriedades do que está escolhido: a página, um painel ou um objeto. A página abre no tamanho que
cabe na tela; o botão da lupa a mostra no tamanho real (os milímetros de verdade, para conferir as letras), e a escolha
fica lembrada. O **Exportar** fica em cima, à direita, e a setinha dele tem as opções da exportação, o copiar, o exportar
todas e o pacote.

**O painel de inserir** tem cinco abas, cada uma com a busca: **Figuras** (as do projeto), **Vistas** (as da Análise),
**Formas** (textos, linhas, setas, formas, balões, número de chamada, legenda, código QR e imagem), **Modelos** (as páginas
prontas, os seus modelos e as receitas) e **Imagens** (as usadas há pouco). Arraste até a página, ou clique e desenhe nela;
o duplo clique põe no meio. Um arquivo de imagem pode ser solto direto na página, e o **Ctrl+V** cola a imagem copiada.

**A barra de ferramentas** cria com o mouse, e cada ferramenta tem uma letra: **V** escolher, **T** texto, **S** seta,
**L** linha, **B** linha quebrada (um clique em cada ponto, e o duplo clique acaba), **R** retângulo, **O** elipse, **C**
balão e **N** número de chamada (arraste do que ele aponta até o lugar dele).

**Um clique, as edições certas.** Clique numa curva, num eixo, nos números dele, na legenda, num texto, numa forma, numa
imagem ou no fundo da página: as edições dele aparecem numa barra ao lado, e as propriedades à direita mostram o resto.
Numa curva, por exemplo, a barra tem a cor, a espessura, o traço, o preenchimento embaixo dela e o nome na legenda. O
**Esc** fecha a barra, e **Barra ao lado do que foi clicado**, em Configurações → Aparência, a desliga.

**Mover e arrumar os objetos:**

- **arraste** para mover; as **alças** mudam o tamanho, e a de cima, solta da caixa, gira. **Shift** anda em linha reta ou
  mantém a proporção; **Alt** leva uma cópia ou, numa alça, estica a partir do centro;
- **as guias** aparecem quando uma borda ou o meio se alinha com outro objeto, com as margens ou com o meio da página, e
  quando os vãos ficam iguais. O ímã e o ângulo do rodapé valem aqui também, e o **Ctrl** durante o gesto inverte o ímã;
- **Shift e o clique** somam à escolha, e um retângulo arrastado no fundo escolhe o que ele cobre. Com vários escolhidos, a
  barra os alinha, distribui e iguala;
- **as setas** movem 1 mm (10 mm com Shift, 0,1 mm com Ctrl);
- **Ctrl+C**, **Ctrl+X**, **Ctrl+V** e **Ctrl+D** copiam, cortam, colam e duplicam, também de uma figura para outra;
  **Ctrl+G** agrupa (**Ctrl+Shift+G** desagrupa), **Ctrl+L** trava, e **Ctrl+]** e **Ctrl+[** mudam a ordem (com Shift,
  até a frente ou até o fundo);
- **o duplo clique** num texto o edita ali mesmo: **Ctrl+Enter** ou um clique fora grava, e o Esc desiste.

**As camadas**, embaixo à esquerda, listam os painéis e os objetos, o da frente primeiro. Arraste para mudar a ordem, use o
olho para esconder e o cadeado para travar; o duplo clique muda o nome.

**Todos os tipos de vista** viram painel: além do tempo e do espectro, o espectrograma (com a barra de cores), as
bandas, os harmônicos e o histograma (em barras), a qualidade, os eventos, o XY, a transferência, as métricas, o
Instrumento e os perfis de sonda. A figura mostra o que a vista mostra, no estilo da figura e com as cores do tema
claro. Congelado, um painel desses tipos avisa em vez de desenhar.

**O estilo da figura inteira:** a **paleta** dos traços (Okabe–Ito, segura para o daltonismo; a do aplicativo; tons
de cinza com tracejados, para o preto e branco; viridis), as marcas menores e, painel a painel, a escala do x e do y
(o espectro em log nos dois), o formato dos números do y (científico, de engenharia, casas fixas) e a ordem harmônica
num segundo x em cima do espectro (50 ou 60 Hz). O estilo de um traço no painel ainda ganha da paleta.

**Editar os gráficos com o mouse, na própria página:**

- **passar** por um elemento o contorna; **clicar** o escolhe e abre o campo dele. Os elementos são as curvas, os
  eixos, o rótulo (a), os nomes dos eixos, a legenda e cada entrada dela, as anotações, o inset, as divisões da grade
  e a borda de baixo da página;
- **arrastar** a legenda a solta em qualquer lugar; o rótulo e os nomes dos eixos andam (em pt); a anotação anda
  inteira (a travada não); o inset anda, e muda de tamanho pelo canto de baixo à direita; arrastar os dados muda os
  limites do painel, e **Ctrl e a roda** os ampliam; **o duplo clique nos dados** os volta aos da vista; as divisões
  entre os painéis mudam as alturas e as larguras; a borda de baixo muda a altura da figura. Cada arrasto é um passo
  de desfazer;
- **a lupa:** **Ctrl e arrastar** um retângulo nos dados põe o inset do painel com aquele trecho e as linhas de
  ligação (um inset que já havia dá lugar a ele, no mesmo canto);
- **as guias** aparecem quando o elemento encosta na borda ou no meio de um eixo, do inset ou da página, e ele gruda;
  **Alt** solta;
- **o teclado:** as setas movem o escolhido 0,5 pt (com Shift, 5 pt); Tab e Shift+Tab passam de um elemento a outro;
  Esc o solta; **Ctrl+D** duplica o painel escolhido e **Delete** o tira (com um elemento escolhido, o esconde);
  **Ctrl+Shift+C** copia o estilo do painel (a legenda, as escalas, os números, os textos, o estilo dos traços) e
  **Ctrl+Shift+V** o cola em outro;
- **o duplo clique** (ou Enter, ou F2) num texto o edita ali mesmo: o rótulo, o nome de um eixo, o texto de uma
  anotação ou o nome de um traço na legenda. Com `$`, a prévia da matemática aparece embaixo; Enter grava, Esc
  desiste.

**As receitas**, na aba **Modelos**: **Tempo e espectro** (a mesma figura do **+**) e **Todas as vistas** (as abertas na
Análise, até seis, em uma ou duas colunas).

**O clique direito** no nome de uma curva na legenda muda ali mesmo a cor, a espessura, o tracejado e o marcador.
**O clique direito** num elemento da página tem o estilo dele, esconder, "Como na vista" (volta ao automático) e
"Ir para a vista" (a Análise, no trecho do painel). **Arrastar uma vista** da árvore do projeto ou da aba **Vistas** até uma célula vazia faz um painel; sobre um painel, troca a vista dele. **Shift e o arrasto**
de um painel o troca de lugar com outro, e pelo canto o estica sobre as células vizinhas. A **régua** em mm (com a
coluna da revista marcada) fica em cima e à esquerda, e **Ctrl e a roda** fora dos dados dão o zoom da página (25 a
300 %).

**A grade e os painéis:** os pesos das linhas e das colunas, o vão entre os painéis (nas propriedades da página) e a célula vazia
de propósito, tracejada na página (só na tela). **O painel de imagem** ("Imagem…", nas propriedades do painel) põe uma foto da
bancada ou o esquema do circuito ao lado dos gráficos, na proporção dela (o pacote reproduzível ainda não a leva).
A lista das figuras mostra a miniatura de cada uma e muda de ordem pelo arrasto.

**Os textos e a legenda:** o título do painel (no meio, ao lado do rótulo), o tamanho e o negrito de um texto só (o
título, o rótulo, os nomes dos eixos), as colunas, a moldura e o fundo da legenda, a ordem das entradas (arrastando
na lista) e as escondidas, e a **legenda única** da figura, embaixo e fora dos painéis. **"Aplicar o estilo a todas
as figuras"** leva o estilo num passo, e os **modelos de figura** (a grade, o estilo, a página e os textos, com um
nome) ficam na aba **Modelos**. **"LaTeX de verdade no texto"**, no Estilo, compõe o texto inteiro pelo LaTeX instalado
(com os comandos dele, em Times ou Helvetica); sem o LaTeX, a figura sai como antes, e a conferência avisa.

**A página livre.** Nas folhas de A4 a A0 e no banner, os painéis já nascem soltos: cada um vai a qualquer lugar, muda de
tamanho pelas alças e se alinha com os objetos. Nas páginas de coluna, os painéis seguem a grade, e **Soltar da grade**, nas
propriedades do painel, os solta (**Composição livre**, nas propriedades da página, faz o mesmo e volta). Num painel solto,
arrastar o move; o **duplo clique entra nos dados** dele, para andar e ampliar, e o Esc sai.

**A página de qualquer tamanho.** Nas propriedades da página, a largura e a altura em mm, cm, polegadas ou pixels, o botão
que vira a folha, a cor ou a imagem do fundo, as **margens** (linhas de guia, que não se imprimem) e a **sangria**: quanto o
fundo passa da borda, para a gráfica cortar. Ela só vai para o arquivo com **Com a sangria** marcado na exportação.

**A conferência** embaixo da página aponta o que a revista recusa ou o leitor não enxerga: a letra menor que o mínimo
do perfil (no IEEE, 8 pt), a linha mais fina que 0,5 pt, a parte raster abaixo de 300 dpi, duas cores que se
confundem em tons de cinza (nos perfis que vão ao papel) ou num daltonismo, um texto por cima de outro e o eixo sem a
unidade. O **Corrigir** resolve o que tem conserto (um passo de desfazer); o **Mostrar** escolhe o painel do aviso.

A prévia só monta a página de novo quando precisa: mudar a cor de um traço, a legenda ou um texto arrastado troca só
o que mudou. Num ajuste contínuo (girar um número, arrastar), ela sai primeiro na metade da resolução, logo, e depois
inteira.

**O vetorial num gesto:** **Ctrl+E** (ou o "Exportar" da barra da página) grava a figura no último arquivo dela,
sem o diálogo (a primeira vez pergunta onde); **Ctrl+Shift+E** abre as opções da exportação. A alça **Arrastar**, na barra da
página, leva o arquivo (em PDF, ou no vetorial escolhido) para o gerenciador de arquivos, o Inkscape, o LibreOffice
ou o navegador. O copiar põe a PNG, o SVG e o PDF. **"Manter exportada"**, nas opções da exportação, liga a figura a um
arquivo (o PDF que o LaTeX do artigo inclui): ele é gravado de novo a cada mudança da figura ou da vista ligada, e a
ligação vai com o projeto.

**Os perfis de exportação** (IEEE, Elsevier, relatório FAPESP, slide, ou "pelo modelo da página") dizem os formatos e
o dpi de cada destino; vários formatos saem de uma vez (o PDF e a PNG juntos), com o nome pelo modelo (`{figura}`,
`{data}`, `{hora}`, `{formato}`, `{dpi}`, `{projeto}`, `{n}`). **"Exportar todas"** grava as figuras do projeto numa
pasta, cada uma pelo perfil, com um aviso só no fim.

**O pgfplots** grava um `.tex` com um `axis` por painel, no mesmo lugar e tamanho, e cada curva numa tabela CSV na
pasta `<nome>-dados`, ao lado: no documento, `\usepackage{pgfplots}` e `\input{figura.tex}`. Os números e as letras
são os do documento. Copiada, a figura leva os dados dentro do `.tex`.


## O relatório da captura {#relatorio}

"Relatório da captura…" (Ctrl+Shift+R, também no menu do projeto) grava uma página com os traços visíveis da vista
de tempo aberta (ou da que a vista aberta segue), cada um no trecho inteiro e com a cadeia dele:

- de cada captura, o cabeçalho (o mesmo do inspetor), a integridade das amostras e os avisos;
- de cada traço, os índices de qualidade (as estatísticas das janelas de 10/12 ciclos, sem as marcadas), as 12
  bandas IEC de maior P95, os eventos e duas figuras (as bandas por frequência; o RMS e o THD no tempo);
- a proveniência: o canal, a captura e a cadeia de cada traço, a versão do aplicativo e a data.

Em `.html`, as figuras vão dentro da página (um arquivo só, que se abre no navegador e se imprime); em `.pdf`, sai em
A4. As contas rodam numa tarefa, como as das vistas, e os números seguem o separador decimal das configurações.

## A análise em lote {#lote}

"Análise em lote…" (no menu do projeto e na paleta) calcula os mesmos índices em cada captura de uma pasta (com as
subpastas: as sessões de vários dias), uma linha por captura e canal, no canal sem transformações (o valor físico
com o ganho da captura): a frequência e o RMS médios, o THD e o RMS de 2 a 9 kHz e de 9 a 150 kHz (o P95 das
janelas da IEC 61000-4-30, sem as marcadas), a maior banda IEC (o P95), os eventos, as janelas marcadas e a
integridade (o CRC). "Os primeiros 60 s" ou "10 min" de cada captura fazem um lote longo andar rápido. O gráfico
mostra a **tendência** da coluna escolhida no tempo (o início gravado no cabeçalho), um traço por canal; "Exportar
CSV…" grava a tabela, e um duplo clique numa linha abre a captura no projeto. Um `.h5` com o `.bin` do mesmo nome ao
lado fica de fora (é a exportação dele).

### A campanha

As mesmas contas juntam as bandas IEC de todas as capturas em **intervalos do relógio** (10 min, ou o que você escolher
antes de calcular): cada intervalo guarda o RMS das janelas que caem nele, de qualquer captura. As abas ao lado da
tendência mostram, por canal:

- **Percentis por banda**: o CP95 é o nível que a banda não passa em 95 % dos intervalos (e o CP99, o CP50 e o máximo).
- **Curva de duração**: em que parte do tempo o nível é alcançado, na banda escolhida ou na soma quadrática de todas.
- **Hora × banda**: o CP95 de cada hora do dia (a hora local), para ver o que liga à noite.

A **cobertura** diz quanto de cada intervalo tem dados: uma captura de 1 min a cada 10 cobre 10 %. Com a cobertura
mínima, os intervalos com menos que isso ficam de fora. "Exportar CSV…" grava os números da aba aberta.

A IEC 61000-4-30 agrega em 150/180 ciclos (uns 3 s) e em 10 min. Aqui os intervalos são de segundos contados no relógio,
e as janelas, de 200 ms; para uma avaliação com a norma, confira nela o intervalo, o percentil e a duração da campanha.

## O lote por uma receita e os scripts {#scripts}

Três caminhos dão o mesmo número que a tela, fora dela:

- **"Gravar as análises como um script Python…"** (no menu do projeto) grava um `.py` que abre as mesmas capturas, aplica as
  mesmas transformações e refaz a análise de cada vista aberta, no mesmo trecho. O começo do arquivo conta os passos do
  projeto. Ele usa só o pacote `supraharmonicos`: roda sem a janela, num servidor ou noutro computador.
- **O lote por uma receita** roda as análises que você escolher em muitas capturas: um arquivo de texto diz quais, e o
  `adc_tool.py lote` grava um resumo em CSV. Veja a seção "O lote por uma receita" do `docs/user-guide.md`.
- **O console**, aqui embaixo.

## O console Python {#console}

A aba **Console** do painel de baixo (Ctrl+Shift+K) roda Python com o projeto à mão:

| Nome | O que é |
|---|---|
| `projeto` | as capturas (`projeto.capturas`) e as vistas (`projeto.vistas`, `projeto.vista("Espectro")`) |
| `vista_ativa` | a vista à frente: o `tipo`, os `parametros` e os `tracos` |
| `api` | o motor, `supraharmonicos.api` |
| `np` | o NumPy |

```python
vista_ativa.analisar()  # a conta da vista, com as medidas
x = vista_ativa.tracos[0].entrada()  # o sinal do traço, no trecho da vista
np.percentile(np.abs(x.sinal), 99.9)
api.analisar("espectro", x, resolucao_hz=20)  # outra análise do mesmo trecho
```

O **Enter** roda um comando inteiro; num bloco (`for`, `def`), ele abre a linha seguinte, e uma linha vazia o termina. O
**Shift+Enter** sempre abre uma linha, o **Tab** completa o nome, as setas **↑** e **↓** trazem os comandos de antes, e o
**Ctrl+C** para o que está rodando. Uma conta longa não trava a janela.

O que o console enxerga é um retrato: mudar `projeto` ali não muda o projeto. Os nomes são refeitos a cada comando, e os
seus ficam.

## As extensões {#extensoes}

Uma extensão é uma análise escrita em Python, por você ou por outra pessoa. Ela aparece no menu **Análises**, em
"Extensões", com um campo para cada parâmetro, e vale também no console, no script gravado e no lote.

**Elas vêm desligadas.** Uma extensão é um programa, que roda com as suas permissões: pode ler, mudar e apagar os seus
arquivos. Ligue (em Configurações → Extensões) só se você escreveu as da pasta, ou se confia em quem as escreveu.

Para escrever uma: em Configurações → Extensões, "Criar o exemplo" grava um arquivo pequeno na pasta das extensões. Mude-o e
clique em "Recarregar".

```python
import numpy as np
from supraharmonicos.api import analise


@analise(nome="Pico em relação ao RMS", parametros={"percentil": 99.9})
def pico_sobre_rms(entrada, percentil):
    x = np.asarray(entrada.sinal)  # o trecho, na unidade do traço
    rms = np.sqrt(np.mean(x**2))
    return {
        "pico_sobre_rms": np.percentile(np.abs(x), percentil) / rms,  # um número: uma medida
        "rms": (rms, entrada.unidade),  # com a unidade
        "instante_s": np.arange(0, len(x), 100) / entrada.taxa_hz,  # os vetores: o gráfico
        "modulo": np.abs(x[::100]),  # (a primeira coluna é o x)
    }
```

- `entrada` tem o `sinal`, a `taxa_hz`, a `unidade`, o `inicio` (a amostra da captura em que o trecho começa), o perfil da
  sonda (`perfil`) e o cabeçalho (`cabecalho`).
- Com `entradas=2`, a análise compara dois traços: o outro vem em `entrada.segundo`.
- O tipo do padrão de cada parâmetro escolhe o campo: número, texto, ou ligado e desligado.
- Um erro dela aparece na vista, e o aplicativo continua.

Um pacote instalado no mesmo Python também pode trazer extensões, com o grupo de *entry points* `sh_analyzer.extensoes`. No
aplicativo dos instaladores, valem só os arquivos da pasta.

## Publicar os dados {#publicar}

"Preparar para publicar…" (no menu do projeto e na paleta) monta uma pasta pronta para um repositório de dados, como o
Zenodo, que é gratuito. Você preenche o título, a descrição, os autores (com o ORCID, se tiver), a licença e o
financiamento; **nada é enviado**. Dentro da pasta:

| Arquivo | O que é |
| --- | --- |
| `dados/*.h5` | cada captura do projeto em HDF5, com as amostras brutas e a calibração, conferida contra o CRC da placa |
| `analise.shproj` | o projeto, que reabre aqui com as capturas da pasta (as fotos das figuras vão em `imagens/`) |
| `proveniencia.json` | a origem de cada captura e a cadeia de cada traço, por extenso |
| `ro-crate-metadata.json`, `datacite.json` | os metadados para máquinas, nos formatos RO-Crate 1.1 e DataCite 4 |
| `README.md`, `CITATION.cff` | a descrição, a tabela das capturas, como ler em Python e como citar |
| `SHA256SUMS.txt` | a soma de cada arquivo |

Os caminhos deste computador não vão para a pasta. **O cabeçalho das capturas vai inteiro** (o título, a descrição, a placa
e a linha de comando): confira antes de enviar. Se o repositório deixa reservar o DOI antes, ponha-o no formulário, e ele
entra na citação e nos metadados.

## A aquisição {#aquisicao}

A área **Aquisição** fala com a placa (pelo USB, pela rede local ou pelo simulador): a **Visão geral** (a placa, o
sistema e a saúde), **Capturar** (os canais, as grandezas, as sondas, as faixas, a taxa e a duração; o progresso e o
sinal ao vivo), as **Rotinas**, os **Arquivos** (as capturas da placa, trazidas para o computador), o **Terminal**, o
**Diagnóstico** e a **Manutenção** (o firmware, o sistema, o resgate). A placa simulada permite experimentar tudo sem
a placa de verdade.

**O bloco.** A captura chega bloco a bloco: o bloco é o buffer da PRU, e nada aparece (nem o ao vivo, nem o arquivo)
antes do primeiro. No **Automático**, o padrão, cada bloco leva ~0,25 s em qualquer taxa (5 000 amostras a 20 kS/s,
100 000 a 400 kS/s) e, com uma duração, os blocos somam exatamente a duração. O **Personalizado** pede as amostras de
cada bloco (de 1 024 a 1 048 576, as de todos os canais juntos) e começa do tamanho que o automático daria; um bloco
maior só atrasa o primeiro, e o que leva mais de 5 s para encher ganha um aviso. O texto embaixo diz o tamanho e o
tempo de cada bloco. O **Conferir antes** mede 1 s, em qualquer taxa. Uma placa com o firmware de antes da v1.1.5
pede a atualização (na Manutenção).

Na placa, `./ler_adc resumo ARQUIVO.bin` mostra o sinal de cada canal de uma captura (o mínimo, o máximo, a média, o
RMS, o pico a pico, as saturadas e a frequência) sem a PRU e sem o `sudo`; o `coletar.sh` o usa para conferir cada
captura.

**Uma captura por vez.** A placa faz uma captura de cada vez: se outra já está rodando (de um terminal, do
`coletar.sh` ou de outro computador), a nova espera **na fila**, sem tocar na PRU, e começa quando a outra termina. A
barra diz "Na fila", e a saída mostra de quem é a captura que está na placa (o processo, o arquivo e a hora em que
começou). O **Parar** tira a captura da fila sem gravar nada.

**Durante a captura**, o chip da placa, na barra de cima, "respira": de qualquer área se vê que a placa está ocupada.

**A barra ao lado de cada gráfico ao vivo** é quanto da faixa do ADC o último bloco usou: verde, laranja acima de 90 % e
vermelha quando o sinal encosta no fim da faixa. Vermelha, o sinal foi **cortado**: pare e escolha uma faixa maior para o
canal. O traço fino é o maior valor desde o começo, e a dica dá os dois números. A barra tem a **retenção de pico** dos
instrumentos: sobe na hora e desce em 0,3 s, para dar para ver um pico curto. Em Configurações → Aparência dá para
desligá-la (a barra mostra cada bloco como ele veio); com o movimento reduzido, ela também não desce aos poucos. É só a
barra: nenhum número das medidas passa por ela.

## O teclado e o leitor de tela {#acessibilidade}

**O Tab anda na ordem em que a janela se lê.** Na Análise: a barra de cima, o projeto, as abas das vistas, a vista, o painel de
baixo, o inspetor e a barra de status. Do fim, volta ao começo, e o Shift+Tab faz o caminho inverso. Num grupo de botões de
escolha única (Análise, Figuras, Aquisição), o Tab para uma vez só, e as setas escolhem.

- **Num gráfico** com o foco: as setas andam, o + e o − aproximam e afastam, e o Esc solta o cursor ou a anotação escolhida.
- **Ctrl+K** abre a paleta: qualquer comando pelo nome, sem o mouse.
- **F1** abre este guia na seção do que está na tela.

**Com um leitor de tela** (o Orca no Linux, o NVDA no Windows, os dois gratuitos), cada controle tem um nome: os botões só com
ícone dizem o que fazem, os campos dizem o rótulo ("Sonda do canal 1"), e as vistas, o gráfico e a tabela dizem o nome da vista.
O que o gráfico desenha não é lido. Os números dele estão nas tabelas (as **Medidas** e a de cada análise), que se leem célula a
célula e se copiam com Ctrl+C.

**O que foi conferido.** A cada mudança do programa, um teste passa por todas as áreas, as vistas, as seções da placa e os
diálogos, e pergunta ao sistema o nome de cada controle em que o Tab para, o mesmo que o leitor recebe. A escuta com o Orca e com
o NVDA, por uma pessoa, **ainda não foi feita**. Se algo for lido errado, conte num relato o controle e o que o leitor disse.

## As configurações {#configuracoes}

Cada página agrupa as opções em cartões, com a explicação de cada uma ao lado; a página rola quando não cabe.
O tema, a **tela de carregamento** (a animação enquanto o aplicativo carrega, na partida: onze desenhos, numa grade de
miniaturas que se movem sob o mouse, a **Aleatória**, que sorteia entre os marcados na grade, ou **Nenhuma**; o **Ver** mostra a
escolhida no tamanho certo; a janela aparece já pronta), a **cor de acento** (a da seleção, do foco e dos botões principais), o **contraste** (o alto: o fundo puro, o
texto e as bordas bem marcados), a **densidade** (a compacta põe mais linhas na árvore e nas tabelas), a **escala** da interface (90 a 150 %,
também pelo Ctrl+= e Ctrl+−; vale ao reabrir; no Windows, sobre o tamanho que a interface tem no Linux na mesma tela,
ou sobre a escala do Windows com o **Seguir a escala do Windows**), o **idioma** (o português ou o inglês; "o do sistema" usa o
português num sistema em português e o inglês nos outros; vale ao reabrir), os **atalhos** (mudar um deles avisa do conflito), o idioma dos
números (o separador decimal), os prefixos do SI nos eixos, o **OpenGL nos gráficos** (a placa de vídeo desenha: ajuda
com muitos traços ao vivo; desligue se o gráfico piscar), as pastas (os dados, as sondas e o
cache), **reabrir o último projeto** ao abrir o aplicativo e o **cache**: as pirâmides, os traços transformados e os pacotes extraídos, cada um com o limite (passar dele
apaga os menos usados; o que está aberto fica) e o "Limpar".

**Voltar ao padrão:** uma opção fora do padrão ganha, ao lado, o botão de voltar só ela. Em **Redefinir**:

- **As configurações de fábrica** (o **Restaurar…**): todas as opções voltam ao padrão, e a janela e os painéis, à
  disposição de fábrica; o aplicativo reabre. Ficam os projetos e as capturas, os recentes, as suas unidades, os
  estilos e os modelos de figura salvos, as disposições e as placas conhecidas;
- **Os dados do aplicativo neste computador** (o **Apagar tudo…**), para desinstalar sem deixar restos ou reinstalar
  do zero: apaga a configuração inteira, o cache, o log, a recuperação automática, as curvas de limite salvas, a chave
  SSH da placa (a primeira conexão depois pede a senha dela de novo) e as senhas da placa no cofre do sistema. A
  confirmação mostra cada item com o tamanho. Os projetos, as capturas e as pastas escolhidas ficam (do cache
  escolhido, só sai o que o aplicativo criou dentro dele); o aplicativo fecha em seguida.

Os dois também estão na paleta de comandos (Ctrl+K).

**As atualizações:** ao abrir (no máximo uma vez por dia), o aplicativo pergunta ao GitHub qual é a última versão
publicada. Só isso vai na consulta, nada seu ([a privacidade](https://github.com/Canela-san/SH-Analyzer/blob/main/docs/privacy.md)).
Com uma versão nova, um aviso no canto de cima mostra a versão e as **Novidades** e oferece:

- **no Windows e no AppImage**, o **Atualizar agora**: baixa a versão nova, confere a soma SHA-256 publicada com ela,
  fecha o aplicativo (oferecendo salvar o projeto) e o abre de novo já atualizado. O AppImage novo toma o lugar do antigo,
  com o mesmo nome de arquivo, e o atalho do menu continua valendo;
- **no Linux instalado pelo apt**, nada a fazer aqui: a versão nova chega pelo Atualizador de Programas do sistema (ou
  `sudo apt upgrade`);
- **instalado pela Microsoft Store**, nada a fazer aqui: quem atualiza é a loja;
- **na pasta do `.tar.gz` e no macOS** (e num AppImage guardado numa pasta em que você não escreve), o **Baixar**, que abre
  a página da versão.

Fechado o aviso, um **botão amarelo com a versão nova** fica na barra de cima, ao lado do caderno, enquanto ela não
for instalada (também nas aberturas seguintes); o clique mostra o aviso de novo. O **Pular esta versão** o tira.

**Atualizado com ele aberto** (pelo apt, por exemplo), o aplicativo percebe ao voltar para a janela, e o botão amarelo
passa a **Reabrir**: ele fecha (oferecendo salvar o projeto) e abre a versão nova no mesmo projeto. Reabra logo: o que a
janela aberta ainda não carregou ficou no programa antigo. O cache das versões de antes é refeito, e sai do disco na
primeira abertura.

**No macOS, a primeira vez:** o aplicativo não é notarizado pela Apple (isso pede a conta paga dela), e o macOS recusa
o primeiro duplo clique. Do macOS 15 em diante, abra **Ajustes do Sistema → Privacidade e Segurança** e clique em
**Abrir Mesmo Assim** (perto do fim da página); nos anteriores, clique com o botão direito no SH-Analyzer, em
Aplicativos, e escolha **Abrir**. É só uma vez: depois, ele abre normalmente.

**Conferir um instalador baixado:** sem a assinatura paga do Windows e da Apple, a prova de que o arquivo veio do
repositório é outra. Cada release traz o `SHA256SUMS` (as somas de cada arquivo) e o SBOM (`.cdx.json`, a lista das
bibliotecas e versões que vão no pacote), e o GitHub guarda o atestado de procedência de cada arquivo: quem o
construiu (o workflow dos instaladores), de qual commit. Na pasta do arquivo baixado:

```bash
sha256sum -c SHA256SUMS --ignore-missing                              # a soma confere ("OK")
gh attestation verify sh-analyzer-1.1.5-windows-x64.exe --repo Canela-san/SH-Analyzer   # o atestado confere
```

O `gh` é a [linha de comando do GitHub](https://cli.github.com/). No Windows, sem o `sha256sum`, o PowerShell faz a
soma: `Get-FileHash sh-analyzer-1.1.5-windows-x64.exe`, e o resultado tem de ser a linha dele no `SHA256SUMS`.

**Pular esta versão** não avisa mais dela. A consulta pode ser desligada em Configurações → Atualizações, onde também
há o **Procurar agora**.

**Sobre:** a versão, os créditos (criado por Gabriel Canela, [@Canela-san](https://github.com/Canela-san) no GitHub), o
[repositório](https://github.com/Canela-san/SH-Analyzer), a licença (PolyForm Noncommercial 1.0.0: livre para pesquisa, ensino e uso pessoal), as notas da versão e dois botões de copiar:
a **citação** do software (para a bibliografia) e as **informações do sistema** (as versões do aplicativo, do Python,
do Qt e das bibliotecas), para colar num relato de problema. Abre também pelo clique na versão, no canto da barra de
status, e pela paleta ("Sobre o SH-Analyzer").

**Quando um gráfico desenha errado** (um traço que some num zoom, um desenho que muda por onde o mouse passa):

1. **antes de fechar a vista**, aperte **Ctrl+Alt+Shift+G** ("Registrar o estado dos gráficos", também na paleta).
   Ele grava um arquivo `graficos-….txt` na pasta do log (o aviso diz onde) com a geometria de cada gráfico aberto e as
   últimas mudanças de zoom, sem os dados;
2. depois, **Ctrl+Shift+F5** ("Redesenhar os gráficos") refaz e repinta todos. Se ele conserta, conte isso no relato;
3. mande o arquivo com o relato (o que você fez antes, se lembrar).

**Quando um gráfico engasga:** **Ctrl+Alt+Shift+Q** ("Mostrar o tempo dos quadros") mostra, no canto da janela, quanto cada
quadro demora enquanto você arrasta e dá zoom. Abaixo de 16 ms é fluido numa tela de 60 Hz. Com ele ligado, o
Ctrl+Alt+Shift+G grava também esses números.

**Os comandos do aplicativo**, todos na paleta (Ctrl+K):

- **O que há de novo:** as novidades desta versão;
- **Relatar um problema…:** junta num `.zip` o registro do aplicativo, o estado dos gráficos e as versões, para mandar a quem cuida do programa (as capturas e os projetos ficam de fora);
- **Alternar o tema claro e escuro;**
- **Aumentar a interface** (Ctrl+=) e **Diminuir a interface** (Ctrl+-): a escala de tudo, a letra e os botões;
- **Restaurar as configurações de fábrica…:** todas as opções voltam ao padrão (o mesmo que **Configurações**, **Redefinir**);
- **Apagar os dados do aplicativo neste computador…:** para desinstalar sem deixar restos, ou reinstalar do zero;
- **Reabrir o aplicativo:** fecha (perguntando pelo projeto não salvo) e abre de novo.

