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

A v1.1.5 faz a captura aparecer logo em qualquer taxa, deixa uma captura por vez na placa e completa o inglês:

- **O primeiro bloco em ~0,25 s:** a captura chega bloco a bloco, e o bloco agora acompanha a taxa. No **Automático**, o padrão, cada bloco leva ~0,25 s em qualquer taxa (a 20 kS/s, o primeiro bloco aparecia depois de 52 s); o **Personalizado**, em Nova captura → Bloco, escolhe as amostras de cada bloco. Pede a atualização do firmware da placa, em Aquisição → Manutenção;
- **um cartão lento não perde amostras:** os blocos esperam numa fila na memória da placa enquanto são gravados, e o resumo do `ler_adc` diz quanto da fila foi usado;
- **o ao vivo mais leve:** com os blocos pequenos, um quadro do ao vivo a 400 kS/s leva ~3 ms (eram ~37 ms), e a interface recebe no máximo 10 avisos de progresso por segundo;
- **uma captura por vez:** com outra captura já rodando na placa (de um terminal, do `coletar.sh` ou de outro computador), a nova espera na fila e começa quando a outra termina; a barra diz "Na fila", e a saída mostra de quem é a captura. Antes, as duas misturavam os blocos;
- **o inglês por inteiro:** a árvore do projeto, as janelas do espectro, o desfazer, as grandezas e as unidades e os textos do cabeçalho da captura, que ainda saíam em português;
- **os primeiros passos fora do caminho:** a lista fica no pé do painel do projeto e se recolhe no primeiro clique num gráfico, numa pílula da barra de status ("Primeiros passos · 2 de 4") que a abre de novo;
- **a troca de tema ~10 % mais rápida;**
- **os instaladores conferíveis:** cada versão traz a lista dos componentes (o SBOM), as somas SHA-256 e o atestado de procedência de cada arquivo, e o guia ensina a conferir um instalador baixado.

Os projetos continuam no formato 9, o da v1.0.

O SH-Analyzer é distribuído sob a **PolyForm Noncommercial 1.0.0**.
