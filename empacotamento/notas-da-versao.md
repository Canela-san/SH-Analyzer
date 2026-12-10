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

A v1.4.0 traz o recorte de uma captura, uma exportação que não filtra sem avisar e as análises longas com pouca memória:

- **recortar no gráfico:** o botão novo "Editar os dados" (E), na vista de tempo, seleciona um trecho: arraste no gráfico, puxe as bordas ou digite o tempo de cada lado, em segundos ou na hora do relógio. Um clique em Recortar e o resto some; o Ctrl+Z o traz de volta. Por trás, o trecho vai sem perda para uma captura nova, e o arquivo original não é tocado. Dez segundos de 1 h a 400 kS/s: 8 MB no lugar de 2,9 GB, em menos de 1 s;
- **exportar os dados originais:** "Exportar os dados da vista…" gravava cada traço já filtrado, sem dizer. Agora saem os originais. Aplicar as transformações, ou um filtro só daquela exportação, é uma opção que começa desmarcada e mostra o que cada traço leva, e o arquivo diz que os originais não estão nele;
- **a captura derivada de qualquer tamanho:** a saída Captura parava em 40 milhões de valores (100 s a 400 kS/s). Uma hora filtrada agora sai com 135 MB de memória, sem esperar a tela, e os `.h5` abrem na hora, do disco;
- **uma hora cabe na memória:** o Welch, as bandas e as janelas sincronizadas de 1 h a 400 kS/s usam menos de 0,5 GB (antes, 11,5 GB só para converter). Numa captura de 60 milhões de amostras, o Welch ficou 21 % mais rápido, e o espectrograma, 27 %;
- **todas as contas em 64 bits:** o traço transformado na tela, o `/tensao_v` do HDF5 e o WAV eram arredondados para 32 bits ao gravar. Agora ficam com todos os algarismos da conta;
- **a unidade certa na exportação:** a derivada de uma tensão saía em V, e agora sai em V/s;
- **a Capturar numa tela de 1 280 px:** com o diário de bancada aberto, o botão Capturar ficava cortado. Agora ele aparece inteiro.

Os projetos continuam no formato 9, o da v1.0.

O SH-Analyzer é distribuído sob a **PolyForm Noncommercial 1.0.0**.
