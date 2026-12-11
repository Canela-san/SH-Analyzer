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

A v1.4.2 é a da ciência: cada número com a incerteza dele, métodos novos no espectro e uma campanha de dias num resumo:

- **o ± em cada número:** o botão **±** das Medidas mostra a incerteza expandida (95 %) da média, do RMS, do pico, da frequência, de um tom e de uma banda. A dica diz de onde ela vem: o conversor, a sonda, a janela, o ruído. A planilha leva as colunas `u` e `k`;
- **a frequência da rede mais exata:** numa captura de 1 s, a fundamental medida errava até 7 mHz por causa das bordas do filtro. Agora o erro fica em 0,004 mHz, e os harmônicos, as bandas sincronizadas e a qualidade saem dela;
- **medir os tons:** no espectro, "Medir os tons" dá a frequência e o RMS de cada linha, com a incerteza, por quatro métodos. Dois deles (o ESPRIT e o MUSIC) separam linhas mais próximas que a resolução da FFT. O espectro ganhou também o multitaper e o zoom numa faixa;
- **seguir a frequência de chaveamento:** em Exibir → Seguir a crista, o espectrograma acompanha uma emissão que muda de frequência, desenha o caminho dela e a transforma numa captura do projeto, com a frequência e o nível no tempo;
- **uma campanha de dias:** a análise em lote mostra os percentis de cada banda (CP50, CP95, CP99), a curva de duração e o mapa hora × banda, com a cobertura de cada intervalo;
- **gerar um sinal:** uma rede com harmônicos, tons, bandas de ruído, afundamentos e transitórios de valor conhecido, para testar um método ou para ensinar. O arquivo leva a marca "sintético";
- **publicar os dados:** "Preparar para publicar…" monta a pasta para um repositório como o Zenodo: as capturas em HDF5 conferidas, o projeto que reabre, a proveniência, a citação e os metadados. Nada é enviado;
- **o espectrograma com zoom:** as cores vão do nível mais alto que está à vista. Antes, a rede em 60 Hz apagava uma emissão de dezenas de kHz;
- **o teclado e o leitor de tela:** cada controle tem um nome para o Orca e o NVDA, e na Análise o Tab anda na ordem em que a janela se lê. Antes, o foco pulava entre os painéis e chegava ao gráfico por último;
- **os canais importados com o nome e a unidade do arquivo**, e os filtros novos que cabem em qualquer taxa: numa fonte de taxa baixa, adicionar um passa-faixa falhava sem aviso.

Os projetos continuam no formato 9, o da v1.0.

O SH-Analyzer é distribuído sob a **PolyForm Noncommercial 1.0.0**.
