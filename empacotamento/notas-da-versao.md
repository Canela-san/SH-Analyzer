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

Os projetos continuam no formato 9, o da v1.0.

O SH-Analyzer é distribuído sob a **PolyForm Noncommercial 1.0.0**.
