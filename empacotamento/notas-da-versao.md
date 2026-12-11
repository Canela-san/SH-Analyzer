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

A v1.4.1 completa a edição dos dados no gráfico, abre mais rápido e ocupa menos memória e menos disco:

- **marcar um trecho como ruim:** um conector solto ou uma saturação no meio da captura não estraga mais o resto. Selecione o trecho com o "Editar os dados" (E) e marque-o: ele aparece hachurado, e o RMS, as estatísticas, o Welch, o espectrograma, as bandas, a qualidade de energia e os eventos passam a pulá-lo. As amostras não mudam;
- **mais edições, cada uma com o seu Desfazer:** tirar um trecho do meio, dividir a captura, um arquivo por região marcada, ficar só com alguns canais e reduzir a taxa (com um filtro de 100 dB contra o aliasing). O arquivo original nunca é tocado;
- **corrigir os dados da captura:** o título, a descrição, a grandeza, a sonda e o ganho de cada canal, numa cópia com as mesmas amostras e os valores de antes guardados;
- **a tela inicial:** sem um projeto aberto, a janela mostra os projetos recentes em cartões, com o desenho da primeira vista, e um clique abre o projeto;
- **abre mais rápido e usa menos memória:** montar a janela leva 0,2 s (eram 1,6 s), e quatro capturas de 10 min abertas ocupam 0,4 GB (eram 2,2 GB). Cada passo de um arrasto no gráfico pinta uma vez só (30 a 45 % mais rápido), e os índices de qualidade de uma captura longa saem em menos da metade do tempo;
- **o instalador menor:** o `.deb` cai de 114 para 86 MB, e o aplicativo instalado, de 396 para 276 MB, sem perder nenhuma função;
- **a interface mais polida:** os painéis deslizam ao abrir e ao recolher, os ícones são todos de uma família só (a Lucide), e o que flutua tem uma sombra leve;
- **as medidas da aba certa:** trocar de aba ou de projeto no meio de um cálculo podia deixar na tabela as medidas da aba anterior.

Os projetos continuam no formato 9, o da v1.0.

O SH-Analyzer é distribuído sob a **PolyForm Noncommercial 1.0.0**.
