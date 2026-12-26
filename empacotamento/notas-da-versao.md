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

A v1.4.9 é a dos gráficos: o ímã que acha os zeros e os picos da onda, a aparência de cada traço e oito telas de carregamento novas:

- **o ímã (F3):** os cursores e os desenhos se prendem nos zeros e nos picos da fundamental, e não nos cruzamentos da ondulação do chaveamento. Um ciclo medido assim no exemplo erra menos de 1 mHz: a olho, errava 0,34 Hz. No rodapé se escolhe o que ele pega (os ângulos da onda, as amostras, os picos do espectro, as pontas e os centros dos outros desenhos...), e o Ctrl o inverte durante um gesto;
- **os passos de ângulo (F10):** as linhas e as setas param de 15 em 15 graus, ou no passo que você quiser, com o ângulo ao lado do mouse; e os retângulos, as elipses, os textos e os marcadores agora giram;
- **C1 e C2 em N ciclos:** a setinha dos cursores os põe em 1, 2, 5, 10 ou 12 ciclos inteiros da rede, e as Medidas dão a frequência com a incerteza e a fase entre os traços;
- **a aparência de cada traço:** a espessura, o tracejado, a opacidade, os marcadores, os degraus, as hastes, a área até o zero, a envoltória, outra cor acima de um limite, o contorno e o nome na ponta da curva. As figuras, os pacotes de publicação e o PGFPlots saem iguais à tela;
- **a barra na curva:** um clique num traço abre, ao lado dele, o mais usado: a cor, a espessura, o traço, o desenho e a opacidade;
- **mais cores:** três paletas (uma segura para o daltonismo), as recentes, o código e um conta-gotas;
- **a captura inteira sem a falsa modulação:** de longe, uma senoide constante parecia subir e descer. Agora uma faixa clara atrás do traço mostra o mínimo e o máximo do ciclo inteiro;
- **a cor certa nas telas com escala:** a 150 % e a 200 %, os traços da Análise saíam com metade da cor, e os pontos das amostras, pequenos demais;
- **mais fluido em tela 4K:** arrastar a captura inteira, com dois traços a 200 %, passou de 20 para menos de 16 ms por quadro;
- **onze telas de carregamento:** Fasores, Cascata, Relevo, PWM, Trifásica, Fósforo, Harmônicos e Trilhas se juntam às três de antes. Nas Configurações, cada miniatura se move sob o mouse, e a Aleatória sorteia só entre as marcadas.

Os projetos continuam no formato 9, o da v1.0.

O SH-Analyzer é distribuído sob a **PolyForm Noncommercial 1.0.0**.
