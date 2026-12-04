## Instalar

**Ubuntu, Pop!_OS e Debian** (Ubuntu 22.04 ou mais novo, Debian 12 ou mais novo): num terminal, uma vez só:

```bash
sudo wget -qO /usr/share/keyrings/sh-analyzer.gpg https://canela-san.github.io/SH-Analyzer/sh-analyzer.gpg
sudo wget -qO /etc/apt/sources.list.d/sh-analyzer.sources https://canela-san.github.io/SH-Analyzer/sh-analyzer.sources
sudo apt update
sudo apt install sh-analyzer
```

Depois disso, o SH-Analyzer aparece no menu de aplicativos. As versões novas chegam pelo Atualizador de Programas do sistema (ou com `sudo apt upgrade`). Também dá para instalar só o `.deb` desta página, com dois cliques: ele já configura o repositório para as próximas versões.

**Windows 10 e 11** (64 bits): baixe e abra o `sh-analyzer-…-windows-x64.exe`. Ele instala para o seu usuário, sem pedir o administrador, e cria o atalho na área de trabalho. O instalador ainda não é assinado, então o Windows pode mostrar "O Windows protegeu o computador". Nesse caso, clique em **Mais informações → Executar assim mesmo**. As versões seguintes são oferecidas pelo próprio aplicativo, que as instala com um clique.

**Fedora, Arch, openSUSE e as outras distribuições Linux:** baixe o `sh-analyzer-…-linux-x86_64.AppImage`, marque-o como executável (clique direito → Propriedades → Permitir executar, ou `chmod +x` no terminal) e abra-o com dois cliques. Ele roda sem instalar nada. A pasta do `.tar.gz` também serve: descompacte-a e rode o `sh-analyzer-gui` de dentro dela.

**macOS 12 ou mais novo:** baixe o `.dmg` do seu Mac (`macos-arm64` para o Apple Silicon, M1 em diante; `macos-x86_64` para o Intel), abra-o e arraste o SH-Analyzer para Aplicativos. O aplicativo não é notarizado pela Apple, então a primeira abertura é recusada. No macOS 15 ou mais novo, vá em **Ajustes do Sistema → Privacidade e Segurança** e clique em **Abrir Mesmo Assim**; nos anteriores, clique com o botão direito no aplicativo → **Abrir**. Depois disso, ele abre normalmente.

Para conferir o que baixou, as somas SHA-256 de cada arquivo estão no `SHA256SUMS`.

## O que há de novo

A v1.1.4 deixa o aplicativo igual no Windows e no Linux e nítido em qualquer escala da tela:

- **O mesmo tamanho no Windows:** na mesma tela, a interface tem o tamanho que tem no Linux (o Windows amplia um degrau a mais, 125 % num notebook de 15", e tudo saía 25 % maior). Quem preferir a escala do Windows liga o **Seguir a escala do Windows**, em Configurações → Aparência;
- **nítido em qualquer escala:** os ícones e a marca são desenhados na escala da tela (125 %, 150 %, 300 %), e não mais esticados de um desenho menor, que borrava;
- **sem janelas piscando na abertura:** no Windows, janelinhas abriam e fechavam enquanto a tela de carregamento estava à vista; não abrem mais.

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

O SH-Analyzer é distribuído sob a **PolyForm Noncommercial 1.0.0** desde a v1.0: livre para pesquisa, ensino e uso pessoal; o uso comercial pede uma licença do autor.
