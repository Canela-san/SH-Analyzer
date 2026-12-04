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

A v1.1.4 deixa o aplicativo igual no Windows e no Linux e nítido em qualquer escala da tela, e traz o voltar ao padrão e a limpeza dos dados:

- **O mesmo tamanho no Windows:** na mesma tela, a interface tem o tamanho que tem no Linux (o Windows amplia um degrau a mais, 125 % num notebook de 15", e tudo saía 25 % maior). Quem preferir a escala do Windows liga o **Seguir a escala do Windows**, em Configurações → Aparência;
- **nítido em qualquer escala:** os ícones e a marca são desenhados na escala da tela (125 %, 150 %, 300 %), e não mais esticados de um desenho menor, que borrava;
- **sem janelas piscando na abertura:** no Windows, janelinhas abriam e fechavam enquanto a tela de carregamento estava à vista; não abrem mais;
- **as Figuras antes da primeira figura:** a página diz o passo seguinte, com o botão dele (plotar na Análise, ou a figura nova quando já há um gráfico), e as propriedades ficam apagadas até a figura existir, em vez de parecerem travadas;
- **voltar ao padrão:** nas Configurações, uma opção mudada ganha ao lado o botão que a volta ao padrão; e a página nova **Redefinir** traz as configurações de fábrica (todas as opções de uma vez; ficam os projetos, os recentes, as suas unidades, os estilos e as placas conhecidas);
- **apagar os dados do aplicativo:** também em Redefinir, para desinstalar sem deixar restos ou reinstalar do zero: apaga a configuração, o cache, o log, a recuperação automática, a chave SSH da placa e as senhas dela (os projetos e as capturas ficam);
- **as setas nos dois eixos:** ↑ e ↓ andam o Y nas vistas do tempo e do espectro (antes não faziam nada), e o passo caiu pela metade: 5 % da faixa (Ctrl: 10 %; Shift: 50 %).

Os projetos continuam no formato 9, o da v1.0.

O SH-Analyzer é distribuído sob a **PolyForm Noncommercial 1.0.0**.
