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

Os projetos continuam no formato 9, o da v1.0.

O SH-Analyzer é distribuído sob a **PolyForm Noncommercial 1.0.0**.
