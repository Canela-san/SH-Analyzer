A v1.1.5 faz a captura aparecer logo em qualquer taxa, deixa uma captura por vez na placa e completa o inglês:

- **O primeiro bloco em ~0,25 s:** a captura chega bloco a bloco, e o bloco agora acompanha a taxa. No **Automático**, o padrão, cada bloco leva ~0,25 s em qualquer taxa (a 20 kS/s, o primeiro bloco aparecia depois de 52 s); o **Personalizado**, em Nova captura → Bloco, escolhe as amostras de cada bloco. Pede a atualização do firmware da placa, em Aquisição → Manutenção;
- **um cartão lento não perde amostras:** os blocos esperam numa fila na memória da placa enquanto são gravados, e o resumo do `ler_adc` diz quanto da fila foi usado;
- **o ao vivo mais leve:** com os blocos pequenos, um quadro do ao vivo a 400 kS/s leva ~3 ms (eram ~37 ms), e a interface recebe no máximo 10 avisos de progresso por segundo;
- **uma captura por vez:** com outra captura já rodando na placa (de um terminal, do `coletar.sh` ou de outro computador), a nova espera na fila e começa quando a outra termina; a barra diz "Na fila", e a saída mostra de quem é a captura. Antes, as duas misturavam os blocos;
- **o inglês por inteiro:** a árvore do projeto, as janelas do espectro, o desfazer, as grandezas e as unidades e os textos do cabeçalho da captura, que ainda saíam em português;
- **os primeiros passos fora do caminho:** a lista fica no pé do painel do projeto e se recolhe no primeiro clique num gráfico, numa pílula da barra de status ("Primeiros passos · 2 de 4") que a abre de novo;
- **a troca de tema ~10 % mais rápida;**
- **os instaladores conferíveis:** cada versão traz a lista dos componentes (o SBOM), as somas SHA-256 e o atestado de procedência de cada arquivo, e o guia ensina a conferir um instalador baixado.

A v1.1.4 deixa o aplicativo igual no Windows e no Linux e nítido em qualquer escala da tela, e traz o voltar ao padrão e a limpeza dos dados:

- **O mesmo tamanho no Windows:** na mesma tela, a interface tem o tamanho que tem no Linux (o Windows amplia um degrau a mais, 125 % num notebook de 15", e tudo saía 25 % maior). Quem preferir a escala do Windows liga o **Seguir a escala do Windows**, em Configurações → Aparência;
- **nítido em qualquer escala:** os ícones e a marca são desenhados na escala da tela (125 %, 150 %, 300 %), e não mais esticados de um desenho menor, que borrava;
- **sem janelas piscando na abertura:** no Windows, janelinhas abriam e fechavam enquanto a tela de carregamento estava à vista; não abrem mais;
- **as Figuras antes da primeira figura:** a página diz o passo seguinte, com o botão dele (plotar na Análise, ou a figura nova quando já há um gráfico), e as propriedades ficam apagadas até a figura existir, em vez de parecerem travadas;
- **voltar ao padrão:** nas Configurações, uma opção mudada ganha ao lado o botão que a volta ao padrão; e a página nova **Redefinir** traz as configurações de fábrica (todas as opções de uma vez; ficam os projetos, os recentes, as suas unidades, os estilos e as placas conhecidas);
- **apagar os dados do aplicativo:** também em Redefinir, para desinstalar sem deixar restos ou reinstalar do zero: apaga a configuração, o cache, o log, a recuperação automática, a chave SSH da placa e as senhas dela (os projetos e as capturas ficam);
- **as setas nos dois eixos:** ↑ e ↓ andam o Y nas vistas do tempo e do espectro (antes não faziam nada), e o passo caiu pela metade: 5 % da faixa (Ctrl: 10 %; Shift: 50 %).

A v1.1.3 deixa as Configurações mais claras e corrige o espectro de um sinal filtrado:

- **As Configurações redesenhadas:** as opções em cartões, com a explicação de cada uma ao lado, e as páginas que rolam (nada mais fica espremido nem cortado, como a linha do Contraste); um interruptor no lugar das caixas de marcar;
- **o espectro de um sinal filtrado:** um ponto isolado no primeiro bin depois do 0 Hz (em 190 mHz na FFT, em 100 Hz no Welch), ~100 dB acima do resto depois de um passa-faixa, não aparece mais;
- **a tela de carregamento:** sem o contorno que o sistema desenhava em volta dela (o da janela ativa), o Espectro como padrão e a opção Aleatória, um estilo diferente a cada partida.
- **a versão nova sempre à vista:** além do aviso no canto, um botão amarelo com a versão nova fica na barra de cima, ao lado do caderno, até ela ser instalada; o clique mostra o aviso de novo.

A v1.1.2 traz a tela de carregamento e os limites digitados nos eixos, e corrige as bordas da correção de sonda:

- **A tela de carregamento:** uma animação enquanto o aplicativo carrega, e a janela aparece já pronta, sem os segundos em que nada respondia. Três estilos (o Ciclo, o Espectro e o Lissajous), escolhidos em Configurações → Aparência, junto do tema, com o **Ver** para cada um; Nenhuma volta ao de antes;
- **os limites digitados:** o duplo clique nos números de qualquer eixo abre dois campos nas pontas dele, para escrever onde ele começa e termina (de 100 Hz a 900 Hz, por exemplo);
- **a correção de sonda nas bordas:** o primeiro e o último pontos da captura saíam com valores absurdos (1,4 kV numa tensão de 180 V de pico), e os vizinhos deles também; agora saem certos;
- **o espectro começa acima de 0 Hz:** o primeiro ponto não desce mais a −240 dB;
- **a faixa da sonda no espectro** pode ser escondida, no Exibir (o olho), para ver as bordas dela.

A v1.1.1 corrige o que apareceu na v1.1.0:

- **A exportação das Figuras** em SVG, PDF, EPS e PGF no aplicativo instalado (só o PNG e o TIFF saíam);
- **as propriedades das Figuras**, que ficavam cortadas na lateral: tudo cabe, e nada rola de lado;
- **o "Notas desta versão"** da página Sobre, que abria uma página que não existe;
- a unidade nova de um traço no eixo, mesmo com a captura ainda carregando, e o relatório de uma captura que saiu do disco.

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

Os projetos continuam no formato 9, o da v1.0.

O SH-Analyzer é distribuído sob a **PolyForm Noncommercial 1.0.0**.
