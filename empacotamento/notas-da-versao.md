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

A v1.3.5 arruma a casa por dentro: o mesmo aplicativo, com o código em partes menores e mais testes. O que muda para quem usa:

- **o firmware da placa, mais conferido:** o programa da BeagleBone foi dividido em 15 partes, cada uma com os próprios testes, e passou por milhões de entradas sorteadas sem falhar. Pede a atualização, em Aquisição → Manutenção (a compilação na placa leva ~35 s);
- **uma duração impossível é recusada:** `--duracao` com `nan`, `inf` ou um número enorme era aceito, e a conta dos blocos saía errada. O máximo agora é um ano (8 760 h), na placa e no aplicativo; para gravar sem fim, continua o `--blocos 0`;
- **a chave da placa instalada sozinha:** com a senha guardada no cofre, uma placa sem a chave do aplicativo (regravada, por exemplo) avisava a cada conexão que a chave não foi instalada, e nada a instalava. Agora ela é instalada nessa conexão; quem desmarca a opção não ouve o aviso de novo;
- **um arquivo estragado não trava mais a leitura:** uma captura antiga com o número de canais corrompido no cabeçalho dá um erro claro, em vez de encher a memória;
- **os três sistemas conferidos a cada mudança:** abrir o exemplo, ver o espectro, exportar a figura, salvar e reabrir o projeto agora rodam sozinhos no Windows e no macOS, além do Linux.

Os projetos continuam no formato 9, o da v1.0.

O SH-Analyzer é distribuído sob a **PolyForm Noncommercial 1.0.0**.
