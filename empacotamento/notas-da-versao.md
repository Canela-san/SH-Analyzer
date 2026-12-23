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

**Fedora, Arch, openSUSE e as outras distribuições Linux:** baixe o `sh-analyzer-…-linux-x86_64.AppImage`, marque-o como executável (clique direito → Propriedades → Permitir executar, ou `chmod +x` no terminal) e abra-o com dois cliques. Ele roda sem instalar nada, e as versões seguintes são oferecidas pelo próprio aplicativo. A pasta do `.tar.gz` também serve: descompacte-a e rode o `sh-analyzer-gui` de dentro dela.

**macOS 12 ou mais novo:** baixe o `.dmg` do seu Mac (`macos-arm64` para o Apple Silicon, M1 em diante; `macos-x86_64` para o Intel), abra-o e arraste o SH-Analyzer para Aplicativos. O aplicativo não é notarizado pela Apple, então a primeira abertura é recusada. No macOS 15 ou mais novo, vá em **Ajustes do Sistema → Privacidade e Segurança** e clique em **Abrir Mesmo Assim**; nos anteriores, clique com o botão direito no aplicativo → **Abrir**. Depois disso, ele abre normalmente.

Para conferir o que baixou, as somas SHA-256 de cada arquivo estão no `SHA256SUMS`.

## O que há de novo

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

Os projetos continuam no formato 9, o da v1.0.

O SH-Analyzer é distribuído sob a **PolyForm Noncommercial 1.0.0**.
