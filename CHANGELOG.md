# Histórico de mudanças

O que mudou em cada versão, da mais nova para a mais velha, no formato [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).
Gerado das novidades do aplicativo por `empacotamento/changelog.py`: edite o `src/sh_analyzer_gui/recursos/novidades.md`, e não este arquivo.
As versões anteriores à v1.1.0 estão na [página das releases](https://github.com/Canela-san/SH-Analyzer/releases).

## [1.5.0] - 2026-12-27

A v1.5.0 é a do estúdio: a área Figuras foi refeita, e agora um artigo, um slide, um pôster ou um banner se monta com o mouse, na própria página:

- **a página se move com a mão:** arraste um texto, uma forma ou, na página livre, um gráfico, e ele anda na hora, a ~3 ms por quadro numa folha com 30 objetos. As alças esticam e giram, e soltar é um passo do Ctrl+Z;
- **catorze tipos de objeto:** texto, equação, linha, seta, linha quebrada, retângulo, elipse, polígono, chave, balão, número de chamada, imagem, legenda e código QR, com sombra, degradê, cantos redondos e transparência;
- **o painel de inserir:** as vistas, as formas, os modelos e as imagens à esquerda, com a busca. Arraste até a página, ou clique e desenhe nela. As ferramentas também têm letras: T texto, S seta, R retângulo...;
- **um clique, as edições certas:** clique numa curva, num eixo, na legenda, num texto ou numa imagem, e uma barra ao lado mostra só o que muda aquilo: a cor da curva, o preenchimento embaixo dela, a escala log, a ordem da legenda;
- **alinhar sem régua:** as guias aparecem quando uma borda ou o meio se alinha com outro objeto, e quando os vãos ficam iguais. Com vários escolhidos, a barra alinha, distribui e iguala. As guias valem também ao arrastar um desenho na Análise;
- **a página de qualquer tamanho:** em mm, cm, polegadas ou pixels, com folhas de A4 a A0, um banner de 90 × 120 cm, a cor ou a imagem do fundo, as margens e a sangria para a gráfica;
- **as camadas:** uma lista para mudar a ordem, esconder, travar e dar nome a cada item, com grupos e copiar e colar entre as figuras;
- **a figura nova já publicável:** o + traz três ciclos da rede e o espectro de Welch, com os títulos e as unidades;
- **a tela igual ao arquivo:** o desenho na página e o PDF, o SVG ou o PNG saem do mesmo lugar, e um teste compara os dois;
- **os projetos antigos continuam abrindo:** as notas e as setas de uma figura viram objetos, sempre na frente dos gráficos. Só o projeto que usa a página livre ou os objetos novos passa a um formato que a v1.4.9 não abre;
- **o espectro sem riscos claros:** com o "Valores" ligado, a faixa embaixo da curva não fica mais clara por onde o mouse passa. E copiar um banner não para mais a tela.

## [1.4.9] - 2026-12-26

A v1.4.9 é a dos gráficos: o ímã que acha os zeros e os picos da onda, a aparência de cada traço e oito telas de carregamento novas:

- **o ímã (F3):** os cursores e os desenhos se prendem nos zeros e nos picos da fundamental, e não nos cruzamentos da ondulação do chaveamento. Um ciclo medido assim no exemplo erra menos de 1 mHz: a olho, errava 0,34 Hz. No rodapé se escolhe o que ele pega (os ângulos da onda, as amostras, os picos do espectro, as pontas e os centros dos outros desenhos...), e o Ctrl o inverte durante um gesto;
- **os passos de ângulo (F10):** as linhas e as setas param de 15 em 15 graus, ou no passo que você quiser, com o ângulo ao lado do mouse; e os retângulos, as elipses, os textos e os marcadores agora giram;
- **C1 e C2 em N ciclos:** a setinha dos cursores os põe em 1, 2, 5, 10 ou 12 ciclos inteiros da rede, e as Medidas dão a frequência com a incerteza e a fase entre os traços;
- **a aparência de cada traço:** a espessura, o tracejado, a opacidade, os marcadores, os degraus, as hastes, a área até o zero, a envoltória, outra cor acima de um limite, o contorno e o nome na ponta da curva. As figuras, os pacotes de publicação e o PGFPlots saem iguais à tela;
- **a barra na curva:** um clique num traço abre, ao lado dele, o mais usado: a cor, a espessura, o traço, o desenho e a opacidade;
- **mais cores:** três paletas (uma segura para o daltonismo), as recentes, o código e um conta-gotas;
- **a captura inteira sem a falsa modulação:** de longe, uma senoide constante parecia subir e descer. Agora uma faixa clara atrás do traço mostra o mínimo e o máximo do ciclo inteiro;
- **a cor certa nas telas com escala:** a 150 % e a 200 %, os traços da Análise saíam com metade da cor, e os pontos das amostras, pequenos demais;
- **mais fluido em tela 4K:** arrastar a captura inteira, com dois traços a 200 %, passou de 20 para menos de 16 ms por quadro;
- **onze telas de carregamento:** Fasores, Cascata, Relevo, PWM, Trifásica, Fósforo, Harmônicos e Trilhas se juntam às três de antes. Nas Configurações, cada miniatura se move sob o mouse, e a Aleatória sorteia só entre as marcadas.

## [1.4.8] - 2026-12-23

A v1.4.8 é a dos consertos: os números que saíam errados, a tela de carregamento, os caches de uma versão para a outra e as telas de notebook:

- **o Instrumento com a frequência certa:** com a ondulação do chaveamento em cima do sinal, ele mostrava 59,945 Hz numa rede de 60,0055 Hz. Agora a frequência sai de todos os disparos da tela juntos, e o RMS e a média, de ciclos inteiros: antes, o RMS mudava até 6 % com a escala de tempo;
- **a potência só onde há potência:** o XY calculava uma "potência" até de uma corrente com ela mesma. Agora ele abre com a tensão num eixo e a corrente no outro, e diz por que não calcula quando falta uma das duas;
- **os picos do espectro no nível certo:** um tom entre duas raias da FFT era marcado até 2,7 dB abaixo do valor dele na janela retangular, e até 0,3 dB acima na Hann. Agora a marca usa a forma da janela e acerta o nível e a frequência;
- **o salto de fase das Métricas:** um sinal contínuo era acusado de ter um salto de 10 amostras. Agora o cartão só mostra o que dá para medir;
- **poucos ciclos nos harmônicos:** com menos de 5 ciclos na tela, a fundamental pode errar perto de 2 %, e agora a vista avisa;
- **a tela de carregamento no lugar:** no Pop!_OS, com o COSMIC, ela aparecia com o contorno de janela ativa e às vezes fora do centro. Agora aparece sem o contorno e no centro do monitor, também quando o programa foi fechado maximizado;
- **cada versão refaz os seus caches:** um traço filtrado, o exemplo ou uma demonstração feitos por uma versão antiga não são mais usados pela nova, que apaga os restos na primeira abertura;
- **atualizado com ele aberto:** se o sistema troca o programa durante o uso, o botão amarelo passa a "Reabrir" e volta ao mesmo projeto. Antes, a primeira figura depois da troca dava erro;
- **a figura na hora do clique:** a folha aparece logo, no tamanho da página, e a primeira figura sai em cerca de meio segundo. Antes, a área ficava vazia por até 3,4 s;
- **telas de notebook:** nas larguras de 1 280 a 1 536 pixels, nenhum painel cobre o outro e nenhum texto sai cortado: as tabelas usam a largura do texto, e os botões se dobram em duas linhas;
- **os números escritos do mesmo jeito:** o sinal de menos, os milhares e as casas decimais iguais em toda tela.

## [1.4.7] - 2026-12-17

A v1.4.7 completa o manual: todas as funções explicadas, com a foto de cada uma, e o manual inteiro para imprimir:

- **o guia (F1) explica todos os comandos:** os 76 comandos da janela estão no guia, cada um na seção da sua função, e um teste não deixa entrar um comando novo sem explicação;
- **a foto de cada função:** cada análise abre, no manual, com a foto da própria tela, tirada pelo aplicativo na hora de publicar, no tema claro e no escuro;
- **o passeio pela janela:** a seção da janela abre com a foto inteira e números sobre cada parte, explicados logo abaixo;
- **os comandos e os atalhos:** uma página com todos, cada um com o atalho e o link para a explicação, e os gestos do mouse;
- **os problemas e as perguntas frequentes:** o que fazer quando algo dá errado, e como relatar um problema;
- **o manual inteiro para imprimir:** numa página só, com a capa e o sumário, e em PDF, para ler sem internet;
- **o painel de baixo:** o guia dizia três abas, e são cinco: as Medidas, as Tarefas, os Avisos, as Anotações e o Console;
- **contornos nítidos:** o botão amarelo da versão nova, o da placa, os selos e os avisos tinham pontos mais fortes onde o canto arredondado encontra o lado, como se estivessem em baixa resolução. Agora o contorno é liso em qualquer escala de tela;
- **a versão nova pelo apt:** no Ubuntu, no Pop!_OS e no Debian, o Atualizador de Programas instalava a v1.4.6 quando a v1.4.7 já tinha saído. Agora ele recebe a versão nova assim que ela sai.

## [1.4.6] - 2026-12-17

A v1.4.6 ganha uma página na internet e um manual novo:

- **a página do projeto,** em https://canela-san.github.io/SH-Analyzer/: o espectro da captura de exemplo, o aplicativo, os números de bancada, como instalar em cada sistema e a busca no manual;
- **o manual, refeito:** em dez capítulos numerados, com a instalação passo a passo em cada sistema (atualizar, desinstalar, conferir o download e os problemas mais comuns), os primeiros passos em roteiro e um glossário que mostra a definição ao passar o mouse sobre o termo, em qualquer página;
- **os primeiros passos do guia (F1):** o roteiro do exemplo à primeira medida, com o que aparece na tela em cada passo. A captura de exemplo tem 5,2 s (o guia dizia 2,6 s).

## [1.4.5] - 2026-12-17

A v1.4.5 traz o modo didático, três demonstrações prontas para uma aula sobre o espectro:

- **a janela e o vazamento, o aliasing, a resolução e o tempo:** cada uma abre os sinais do gerador com as vistas já arrumadas, e o guia (F1, "O modo didático") explica o que olhar e o que mudar. Elas estão também no menu do projeto, em Demonstrações, e na paleta (Ctrl+K);
- **os links do guia:** dentro do aplicativo, um link para outra seção do guia agora a abre;
- **o que falhava calado vai para o log:** o console serial que não fecha, a cor de um ponto marcado que não se lê e o ajuste do ícone no Dock do macOS, quando falham, ficam registrados no log que vai junto no "Relatar um problema".

## [1.4.4] - 2026-12-16

A v1.4.4 corrige dois defeitos achados na revisão do código e põe à prova os testes do motor:

- **grudar no dado no espectro:** com a frequência na escala linear, a ponta da seta e o marcador não iam ao pico mais perto. Agora vão, como na escala logarítmica;
- **do .csv para o .bin:** uma linha em branco no meio do trecho tirava uma amostra do que o --inicio e o --fim pediam, e o aviso dizia que o arquivo acabava antes. Agora as linhas em branco ficam fora da conta;
- **os testes do motor à prova:** toda noite, o GitHub troca de propósito um sinal ou um número nas contas do espectro, dos harmônicos, das bandas, da fundamental, do cabeçalho e da conversão, e confere se algum teste acusa. As trocas que passavam sem ninguém ver ganharam testes.

## [1.4.3] - 2026-12-11

A v1.4.3 abre o SH-Analyzer para fora da tela: um console Python com o projeto à mão, extensões, um lote descrito num arquivo de texto e um manual na internet:

- **o console Python:** uma aba nova no painel de baixo (Ctrl+Shift+K) roda Python com as capturas, a vista e as suas transformações à mão, e mostra as figuras. Uma conta que trava é interrompida sem fechar o aplicativo;
- **gravar como script:** no menu do projeto, "Gravar as análises como um script Python…" grava um `.py` que refaz, sem a janela, as análises das vistas abertas, com os mesmos números;
- **as extensões:** uma análise escrita por você aparece no menu Análises, no console e no lote. Elas vêm desligadas: uma extensão é um programa, e ligar é em Configurações → Extensões, com um exemplo para começar;
- **o lote por uma receita:** um arquivo de texto diz quais capturas e quais análises, e o `adc_tool.py lote` grava a tabela;
- **o manual na internet:** o guia em português e em inglês com busca, a referência da api e cinco receitas prontas, da primeira medida ao artigo, em https://canela-san.github.io/SH-Analyzer/manual/;
- **as mensagens de erro dizem o próximo passo:** cada uma traz o que fazer, e muitas, um botão que abre a seção certa do guia;
- **os avisos no canto:** até quatro empilhados, com o botão do que se costuma fazer em seguida (abrir a pasta, desfazer);
- **a faixa do conversor ao vivo:** na captura, uma barra por canal mostra quanto da faixa o sinal ocupa, antes de saturar;
- **o AppImage se atualiza sozinho:** o "Atualizar agora", que só havia no Windows, baixa a versão nova, confere a soma e troca o arquivo;
- **o pacote reproduzível da figura:** "Pacote reproduzível…" falhava no aplicativo instalado, porque o programa que redesenha a figura ficava fora do instalador. Agora ele vai junto;
- **o texto livre da figura:** mudar o texto pelo campo da lateral não fazia nada (só o duplo clique na página mudava). Agora os dois mudam;
- **Parquet e TDMS:** importar e exportar os dois, para quem roda pelo código-fonte; e o formato `.bin` documentado campo a campo, com leitores prontos para outras linguagens.

## [1.4.2] - 2026-12-11

A v1.4.2 é a da ciência: cada número com a incerteza dele, métodos novos no espectro e uma campanha de dias num resumo:

- **o ± em cada número:** o botão **±** das Medidas mostra a incerteza expandida (95 %) da média, do RMS, do pico, da frequência, de um tom e de uma banda. A dica diz de onde ela vem: o conversor, a sonda, a janela, o ruído. A planilha leva as colunas `u` e `k`;
- **a frequência da rede mais exata:** numa captura de 1 s, a fundamental medida errava até 7 mHz por causa das bordas do filtro. Agora o erro fica em 0,004 mHz, e os harmônicos, as bandas sincronizadas e a qualidade saem dela;
- **medir os tons:** no espectro, "Medir os tons" dá a frequência e o RMS de cada linha, com a incerteza, por quatro métodos. Dois deles (o ESPRIT e o MUSIC) separam linhas mais próximas que a resolução da FFT. O espectro ganhou também o multitaper e o zoom numa faixa;
- **seguir a frequência de chaveamento:** em Exibir → Seguir a crista, o espectrograma acompanha uma emissão que muda de frequência, desenha o caminho dela e a transforma numa captura do projeto, com a frequência e o nível no tempo;
- **uma campanha de dias:** a análise em lote mostra os percentis de cada banda (CP50, CP95, CP99), a curva de duração e o mapa hora × banda, com a cobertura de cada intervalo;
- **gerar um sinal:** uma rede com harmônicos, tons, bandas de ruído, afundamentos e transitórios de valor conhecido, para testar um método ou para ensinar. O arquivo leva a marca "sintético";
- **publicar os dados:** "Preparar para publicar…" monta a pasta para um repositório como o Zenodo: as capturas em HDF5 conferidas, o projeto que reabre, a proveniência, a citação e os metadados. Nada é enviado;
- **o espectrograma com zoom:** as cores vão do nível mais alto que está à vista. Antes, a rede em 60 Hz apagava uma emissão de dezenas de kHz;
- **o teclado e o leitor de tela:** cada controle tem um nome para o Orca e o NVDA, e na Análise o Tab anda na ordem em que a janela se lê. Antes, o foco pulava entre os painéis e chegava ao gráfico por último;
- **os canais importados com o nome e a unidade do arquivo**, e os filtros novos que cabem em qualquer taxa: numa fonte de taxa baixa, adicionar um passa-faixa falhava sem aviso.

## [1.4.1] - 2026-12-10

A v1.4.1 completa a edição dos dados no gráfico, abre mais rápido e ocupa menos memória e menos disco:

- **marcar um trecho como ruim:** um conector solto ou uma saturação no meio da captura não estraga mais o resto. Selecione o trecho com o "Editar os dados" (E) e marque-o: ele aparece hachurado, e o RMS, as estatísticas, o Welch, o espectrograma, as bandas, a qualidade de energia e os eventos passam a pulá-lo. As amostras não mudam;
- **mais edições, cada uma com o seu Desfazer:** tirar um trecho do meio, dividir a captura, um arquivo por região marcada, ficar só com alguns canais e reduzir a taxa (com um filtro de 100 dB contra o aliasing). O arquivo original nunca é tocado;
- **corrigir os dados da captura:** o título, a descrição, a grandeza, a sonda e o ganho de cada canal, numa cópia com as mesmas amostras e os valores de antes guardados;
- **a tela inicial:** sem um projeto aberto, a janela mostra os projetos recentes em cartões, com o desenho da primeira vista, e um clique abre o projeto;
- **abre mais rápido e usa menos memória:** montar a janela leva 0,2 s (eram 1,6 s), e quatro capturas de 10 min abertas ocupam 0,4 GB (eram 2,2 GB). Cada passo de um arrasto no gráfico pinta uma vez só (30 a 45 % mais rápido), e os índices de qualidade de uma captura longa saem em menos da metade do tempo;
- **o instalador menor:** o `.deb` cai de 114 para 86 MB, e o aplicativo instalado, de 396 para 276 MB, sem perder nenhuma função;
- **a interface mais polida:** os painéis deslizam ao abrir e ao recolher, os ícones são todos de uma família só (a Lucide), e o que flutua tem uma sombra leve;
- **as medidas da aba certa:** trocar de aba ou de projeto no meio de um cálculo podia deixar na tabela as medidas da aba anterior.

## [1.4.0] - 2026-12-10

A v1.4.0 traz o recorte de uma captura, uma exportação que não filtra sem avisar e as análises longas com pouca memória:

- **recortar no gráfico:** o botão novo "Editar os dados" (E), na vista de tempo, seleciona um trecho: arraste no gráfico, puxe as bordas ou digite o tempo de cada lado, em segundos ou na hora do relógio. Um clique em Recortar e o resto some; o Ctrl+Z o traz de volta. Por trás, o trecho vai sem perda para uma captura nova, e o arquivo original não é tocado. Dez segundos de 1 h a 400 kS/s: 8 MB no lugar de 2,9 GB, em menos de 1 s;
- **exportar os dados originais:** "Exportar os dados da vista…" gravava cada traço já filtrado, sem dizer. Agora saem os originais. Aplicar as transformações, ou um filtro só daquela exportação, é uma opção que começa desmarcada e mostra o que cada traço leva, e o arquivo diz que os originais não estão nele;
- **a captura derivada de qualquer tamanho:** a saída Captura parava em 40 milhões de valores (100 s a 400 kS/s). Uma hora filtrada agora sai com 135 MB de memória, sem esperar a tela, e os `.h5` abrem na hora, do disco;
- **uma hora cabe na memória:** o Welch, as bandas e as janelas sincronizadas de 1 h a 400 kS/s usam menos de 0,5 GB (antes, 11,5 GB só para converter). Numa captura de 60 milhões de amostras, o Welch ficou 21 % mais rápido, e o espectrograma, 27 %;
- **todas as contas em 64 bits:** o traço transformado na tela, o `/tensao_v` do HDF5 e o WAV eram arredondados para 32 bits ao gravar. Agora ficam com todos os algarismos da conta;
- **a unidade certa na exportação:** a derivada de uma tensão saía em V, e agora sai em V/s;
- **a Capturar numa tela de 1 280 px:** com o diário de bancada aberto, o botão Capturar ficava cortado. Agora ele aparece inteiro.

## [1.3.5] - 2026-12-10

A v1.3.5 arruma a casa por dentro: o mesmo aplicativo, com o código em partes menores e mais testes. O que muda para quem usa:

- **o firmware da placa, mais conferido:** o programa da BeagleBone foi dividido em 15 partes, cada uma com os próprios testes, e passou por milhões de entradas sorteadas sem falhar. Pede a atualização, em Aquisição → Manutenção (a compilação na placa leva ~35 s);
- **uma duração impossível é recusada:** `--duracao` com `nan`, `inf` ou um número enorme era aceito, e a conta dos blocos saía errada. O máximo agora é um ano (8 760 h), na placa e no aplicativo; para gravar sem fim, continua o `--blocos 0`;
- **a chave da placa instalada sozinha:** com a senha guardada no cofre, uma placa sem a chave do aplicativo (regravada, por exemplo) avisava a cada conexão que a chave não foi instalada, e nada a instalava. Agora ela é instalada nessa conexão; quem desmarca a opção não ouve o aviso de novo;
- **um arquivo estragado não trava mais a leitura:** uma captura antiga com o número de canais corrompido no cabeçalho dá um erro claro, em vez de encher a memória;
- **os três sistemas conferidos a cada mudança:** abrir o exemplo, ver o espectro, exportar a figura, salvar e reabrir o projeto agora rodam sozinhos no Windows e no macOS, além do Linux.

## [1.2.0] - 2026-12-09

A v1.2.0 traz o movimento à interface, mais espaço para o gráfico e o tour do primeiro uso:

- **O movimento:** a troca de área, de aba de vista e de seção desliza em ~130 ms, a pílula do seletor desliza até a opção, e os diálogos, a paleta e os menus aparecem esmaecendo. O Ajustar, o Voltar, o Zoom e o ir até uma anotação deslizam em 200 ms; a roda, as setas e o arrastar continuam imediatos. O **Reduzido**, em Configurações → Aparência → Movimento (ou o do sistema operacional), desliga tudo;
- **o esqueleto:** um cálculo demorado mostra a forma do gráfico até terminar, e um anel na barra de status gira enquanto há tarefas;
- **o espectro sem o tapete:** a faixa entre o mínimo e o máximo de cada coluna fica a 30 %, com o contorno do máximo no tom inteiro, e o rótulo do piso vai para o canto;
- **a árvore legível:** o papel do canal num chip (V, I, T, com o nome na dica), e o painel do projeto com 220 px no mínimo; as vistas das Figuras com os ícones da árvore e as listas vazias com o passo seguinte;
- **mais espaço para o gráfico:** sem medida nem tarefa, o painel de baixo começa recolhido nas abas e abre sozinho na primeira medida (o gráfico ganha ~190 px). Aberto ou recolhido por você, ele fica como você deixou;
- **uma linha só:** a informação de cada vista fica numa linha (o texto inteiro na dica), e a barra de cada vista também, a 1 280 px. O que não cabe vai para um **Mais**, e nada se perde;
- **o tour guiado:** cinco marcas sobre a interface (abrir, plotar, o espectro, os cursores e exportar), pelo guia (F1), pela paleta ou pelo cartão dos primeiros passos;
- **as fontes:** ficam a Inter, a JetBrains Mono e a Atkinson Hyperlegible Next, a opção de acessibilidade. A IBM Plex saiu (1,3 MB de fontes a menos), e uma figura com ela abre com a Inter;
- **as abas inteiras no arrasto:** ao arrastar uma aba de vista (ou do terminal), a vizinha desliza com o texto junto do ícone e do ×; antes, o texto pulava para o lugar final;
- **a falta de uma biblioteca à vista:** rodado do código-fonte sem a parte da placa, o aplicativo avisa na partida, nos Avisos e numa mensagem, que a Aquisição não vai conectar e como instalar o que falta; antes, abria em silêncio;
- **do código-fonte, a Python 3.13 ou mais nova** (os instaladores já traziam a 3.13).

## [1.1.5] - 2026-12-06

A v1.1.5 faz a captura aparecer logo em qualquer taxa, deixa uma captura por vez na placa e completa o inglês:

- **O primeiro bloco em ~0,25 s:** a captura chega bloco a bloco, e o bloco agora acompanha a taxa. No **Automático**, o padrão, cada bloco leva ~0,25 s em qualquer taxa (a 20 kS/s, o primeiro bloco aparecia depois de 52 s); o **Personalizado**, em Nova captura → Bloco, escolhe as amostras de cada bloco. Pede a atualização do firmware da placa, em Aquisição → Manutenção;
- **um cartão lento não perde amostras:** os blocos esperam numa fila na memória da placa enquanto são gravados, e o resumo do `ler_adc` diz quanto da fila foi usado;
- **o ao vivo mais leve:** com os blocos pequenos, um quadro do ao vivo a 400 kS/s leva ~3 ms (eram ~37 ms), e a interface recebe no máximo 10 avisos de progresso por segundo;
- **uma captura por vez:** com outra captura já rodando na placa (de um terminal, do `coletar.sh` ou de outro computador), a nova espera na fila e começa quando a outra termina; a barra diz "Na fila", e a saída mostra de quem é a captura. Antes, as duas misturavam os blocos;
- **o inglês por inteiro:** a árvore do projeto, as janelas do espectro, o desfazer, as grandezas e as unidades e os textos do cabeçalho da captura, que ainda saíam em português;
- **os primeiros passos fora do caminho:** a lista fica no pé do painel do projeto e se recolhe no primeiro clique num gráfico, numa pílula da barra de status ("Primeiros passos · 2 de 4") que a abre de novo;
- **a troca de tema ~10 % mais rápida;**
- **os instaladores conferíveis:** cada versão traz a lista dos componentes (o SBOM), as somas SHA-256 e o atestado de procedência de cada arquivo, e o guia ensina a conferir um instalador baixado.

## [1.1.4] - 2026-12-04

A v1.1.4 deixa o aplicativo igual no Windows e no Linux e nítido em qualquer escala da tela, e traz o voltar ao padrão e a limpeza dos dados:

- **O mesmo tamanho no Windows:** na mesma tela, a interface tem o tamanho que tem no Linux (o Windows amplia um degrau a mais, 125 % num notebook de 15", e tudo saía 25 % maior). Quem preferir a escala do Windows liga o **Seguir a escala do Windows**, em Configurações → Aparência;
- **nítido em qualquer escala:** os ícones e a marca são desenhados na escala da tela (125 %, 150 %, 300 %), e não mais esticados de um desenho menor, que borrava;
- **sem janelas piscando na abertura:** no Windows, janelinhas abriam e fechavam enquanto a tela de carregamento estava à vista; não abrem mais;
- **as Figuras antes da primeira figura:** a página diz o passo seguinte, com o botão dele (plotar na Análise, ou a figura nova quando já há um gráfico), e as propriedades ficam apagadas até a figura existir, em vez de parecerem travadas;
- **voltar ao padrão:** nas Configurações, uma opção mudada ganha ao lado o botão que a volta ao padrão; e a página nova **Redefinir** traz as configurações de fábrica (todas as opções de uma vez; ficam os projetos, os recentes, as suas unidades, os estilos e as placas conhecidas);
- **apagar os dados do aplicativo:** também em Redefinir, para desinstalar sem deixar restos ou reinstalar do zero: apaga a configuração, o cache, o log, a recuperação automática, a chave SSH da placa e as senhas dela (os projetos e as capturas ficam);
- **as setas nos dois eixos:** ↑ e ↓ andam o Y nas vistas do tempo e do espectro (antes não faziam nada), e o passo caiu pela metade: 5 % da faixa (Ctrl: 10 %; Shift: 50 %).

## [1.1.3] - 2026-12-03

A v1.1.3 deixa as Configurações mais claras e corrige o espectro de um sinal filtrado:

- **As Configurações redesenhadas:** as opções em cartões, com a explicação de cada uma ao lado, e as páginas que rolam (nada mais fica espremido nem cortado, como a linha do Contraste); um interruptor no lugar das caixas de marcar;
- **o espectro de um sinal filtrado:** um ponto isolado no primeiro bin depois do 0 Hz (em 190 mHz na FFT, em 100 Hz no Welch), ~100 dB acima do resto depois de um passa-faixa, não aparece mais;
- **a tela de carregamento:** sem o contorno que o sistema desenhava em volta dela (o da janela ativa), o Espectro como padrão e a opção Aleatória, um estilo diferente a cada partida.
- **a versão nova sempre à vista:** além do aviso no canto, um botão amarelo com a versão nova fica na barra de cima, ao lado do caderno, até ela ser instalada; o clique mostra o aviso de novo.

## [1.1.2] - 2026-12-03

A v1.1.2 traz a tela de carregamento e os limites digitados nos eixos, e corrige as bordas da correção de sonda:

- **A tela de carregamento:** uma animação enquanto o aplicativo carrega, e a janela aparece já pronta, sem os segundos em que nada respondia. Três estilos (o Ciclo, o Espectro e o Lissajous), escolhidos em Configurações → Aparência, junto do tema, com o **Ver** para cada um; Nenhuma volta ao de antes;
- **os limites digitados:** o duplo clique nos números de qualquer eixo abre dois campos nas pontas dele, para escrever onde ele começa e termina (de 100 Hz a 900 Hz, por exemplo);
- **a correção de sonda nas bordas:** o primeiro e o último pontos da captura saíam com valores absurdos (1,4 kV numa tensão de 180 V de pico), e os vizinhos deles também; agora saem certos;
- **o espectro começa acima de 0 Hz:** o primeiro ponto não desce mais a −240 dB;
- **a faixa da sonda no espectro** pode ser escondida, no Exibir (o olho), para ver as bordas dela.

## [1.1.1] - 2026-12-03

A v1.1.1 corrige o que apareceu na v1.1.0:

- **A exportação das Figuras** em SVG, PDF, EPS e PGF no aplicativo instalado (só o PNG e o TIFF saíam);
- **as propriedades das Figuras**, que ficavam cortadas na lateral: tudo cabe, e nada rola de lado;
- **o "Notas desta versão"** da página Sobre, que abria uma página que não existe;
- a unidade nova de um traço no eixo, mesmo com a captura ainda carregando, e o relatório de uma captura que saiu do disco.

## [1.1.0] - 2026-12-03

A v1.1 traz o SH-Analyzer em inglês, os instaladores para o macOS e para as outras distribuições Linux, e as vistas mais limpas e iguais entre si.

- **Em inglês:** a interface inteira e o guia, escolhidos em Configurações → Aparência → Idioma (o do sistema é o padrão; vale ao reabrir). Sem um separador decimal escolhido, o inglês usa o ponto.
- **Em mais sistemas:**
  - **macOS** (Apple Silicon e Intel): o `.dmg` de arrastar para Aplicativos, e o duplo clique num `.shproj` abre o projeto;
  - **Fedora, Arch, openSUSE e as outras distribuições:** o AppImage, que roda sem instalar;
  - **Windows:** o instalador com o carregador compilado por nós, o que menos dispara os antivírus.
- **As vistas, iguais entre si:**
  - a mesma barra em todas, só com os ícones (os nomes ao lado são uma opção: o clique direito na barra);
  - o Valores, a Grade, o Ajustar, o Voltar e o Zoom em caixa em todos os gráficos; as setas e o + e o − andam e aproximam qualquer um;
  - a grade de leitura em dois passos (G: as linhas horizontais, depois as verticais), salva no projeto e levada para a figura;
  - a escala por divisão nas Medidas, como a de um osciloscópio ("1 ms/div · 100 V/div");
  - os harmônicos que aparecem: ligados no Exibir, a vista vai até o 50º, com a ordem de cada um.
- **Os gráficos:** o traço não some mais depois de alguns zooms; o projeto reaberto volta com o Y de cada faixa; Ctrl+Shift+F5 redesenha todos e Ctrl+Alt+Shift+G grava o estado deles, se algum desenhar errado.
- **As figuras:** a lupa pelo Ctrl e o arrasto nos dados (o trecho vira o inset), o duplo clique que volta os limites, as receitas (o tempo e o espectro; as vistas abertas numa grade), o menu rápido da curva na legenda, os atalhos da página e o Bode com as barras de erro.
- **E mais:** o "Relatar um problema…" (Ctrl+K) junta o que ajuda a entender um erro num `.zip` (sem as capturas nem o projeto); a mira ligada entre o tempo e os mapas; os índices de qualidade 2,2 vezes mais rápidos; o perfil do ADC da placa, pronto para o AD7606C.

Os projetos continuam no formato 9, o da v1.0; só passa ao 10, que a v1.5.0 em diante abre, o que usa a página livre ou os objetos novos.

O SH-Analyzer é distribuído sob a **PolyForm Noncommercial 1.0.0**.

[1.5.0]: https://github.com/Canela-san/SH-Analyzer/compare/v1.4.9...v1.5.0
[1.4.9]: https://github.com/Canela-san/SH-Analyzer/compare/v1.4.8...v1.4.9
[1.4.8]: https://github.com/Canela-san/SH-Analyzer/compare/v1.4.7...v1.4.8
[1.4.7]: https://github.com/Canela-san/SH-Analyzer/compare/v1.4.6...v1.4.7
[1.4.6]: https://github.com/Canela-san/SH-Analyzer/compare/v1.4.5...v1.4.6
[1.4.5]: https://github.com/Canela-san/SH-Analyzer/compare/v1.4.4...v1.4.5
[1.4.4]: https://github.com/Canela-san/SH-Analyzer/compare/v1.4.3...v1.4.4
[1.4.3]: https://github.com/Canela-san/SH-Analyzer/compare/v1.4.2...v1.4.3
[1.4.2]: https://github.com/Canela-san/SH-Analyzer/compare/v1.4.1...v1.4.2
[1.4.1]: https://github.com/Canela-san/SH-Analyzer/compare/v1.4.0...v1.4.1
[1.4.0]: https://github.com/Canela-san/SH-Analyzer/compare/v1.3.5...v1.4.0
[1.3.5]: https://github.com/Canela-san/SH-Analyzer/compare/v1.2.0...v1.3.5
[1.2.0]: https://github.com/Canela-san/SH-Analyzer/compare/v1.1.5...v1.2.0
[1.1.5]: https://github.com/Canela-san/SH-Analyzer/compare/v1.1.4...v1.1.5
[1.1.4]: https://github.com/Canela-san/SH-Analyzer/compare/v1.1.3...v1.1.4
[1.1.3]: https://github.com/Canela-san/SH-Analyzer/compare/v1.1.2...v1.1.3
[1.1.2]: https://github.com/Canela-san/SH-Analyzer/compare/v1.1.1...v1.1.2
[1.1.1]: https://github.com/Canela-san/SH-Analyzer/compare/v1.1.0...v1.1.1
[1.1.0]: https://github.com/Canela-san/SH-Analyzer/releases/tag/v1.1.0
