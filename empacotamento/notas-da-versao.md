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

A v1.5.0 é a do estúdio: a área Figuras foi refeita, e agora um artigo, um slide, um pôster ou um banner se monta com o mouse, na própria página:

- **a página se move com a mão:** arraste um texto, uma forma ou, na página livre, um gráfico, e ele anda na hora, a ~3 ms por quadro numa folha com 30 objetos. As alças esticam e giram, e soltar é um passo do Ctrl+Z;
- **catorze tipos de objeto:** texto, equação, linha, seta, linha quebrada, retângulo, elipse, polígono, chave, balão, número de chamada, imagem, legenda e código QR, com sombra, degradê, cantos redondos e transparência;
- **o painel de inserir:** as vistas, as formas, os modelos e as imagens à esquerda, com a busca. Arraste até a página, ou clique e desenhe nela. As ferramentas também têm letras: T texto, S seta, R retângulo...;
- **um clique, as edições certas:** clique numa curva, num eixo, na legenda, num texto ou numa imagem, e uma barra ao lado mostra só o que muda aquilo: a cor da curva, o preenchimento embaixo dela, a escala log, a ordem da legenda;
- **alinhar sem régua:** as guias aparecem quando uma borda ou o meio se alinha com outro objeto, e quando os vãos ficam iguais. Com vários escolhidos, a barra alinha, distribui e iguala. As guias valem também ao arrastar um desenho na Análise;
- **a página de qualquer tamanho:** em mm, cm, polegadas ou pixels, com folhas de A4 a A0, um banner de 90 × 120 cm, a cor ou a imagem do fundo, as margens e a sangria para a gráfica;
- **as camadas:** uma lista para mudar a ordem, esconder, travar e dar nome a cada item, com grupos e copiar e colar entre as figuras;
- **a figura nova já publicável:** o + traz três ciclos da rede e o espectro de Welch, com os títulos e as unidades;
- **a tela igual ao arquivo:** o desenho na página e o PDF, o SVG ou o PNG saem do mesmo lugar, e um teste compara os dois;
- **os projetos antigos continuam abrindo:** as notas e as setas de uma figura viram objetos, sempre na frente dos gráficos. Só o projeto que usa a página livre ou os objetos novos passa a um formato que a v1.4.9 não abre;
- **o espectro sem riscos claros:** com o "Valores" ligado, a faixa embaixo da curva não fica mais clara por onde o mouse passa. E copiar um banner não para mais a tela.

Os projetos continuam no formato 9, o da v1.0; só passa ao 10, que a v1.5.0 em diante abre, o que usa a página livre ou os objetos novos.

O SH-Analyzer é distribuído sob a **PolyForm Noncommercial 1.0.0**.
