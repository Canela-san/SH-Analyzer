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

A v1.4.3 abre o SH-Analyzer para fora da tela: um console Python com o projeto à mão, extensões, um lote descrito num arquivo de texto e um manual na internet:

- **o console Python:** uma aba nova no painel de baixo (Ctrl+Shift+K) roda Python com as capturas, a vista e as suas transformações à mão, e mostra as figuras. Uma conta que trava é interrompida sem fechar o aplicativo;
- **gravar como script:** no menu do projeto, "Gravar as análises como um script Python…" grava um `.py` que refaz, sem a janela, as análises das vistas abertas, com os mesmos números;
- **as extensões:** uma análise escrita por você aparece no menu Análises, no console e no lote. Elas vêm desligadas: uma extensão é um programa, e ligar é em Configurações → Extensões, com um exemplo para começar;
- **o lote por uma receita:** um arquivo de texto diz quais capturas e quais análises, e o `adc_tool.py lote` grava a tabela;
- **o manual na internet:** o guia em português e em inglês com busca, a referência da api e cinco receitas prontas, da primeira medida ao artigo, em https://canela-san.github.io/SH-Analyzer/manual/;
- **as mensagens de erro dizem o próximo passo:** cada uma traz o que fazer, e muitas, um botão que abre a seção certa do guia;
- **os avisos no canto:** até quatro empilhados, com o botão do que se costuma fazer em seguida (abrir a pasta, desfazer);
- **a faixa do conversor ao vivo:** na captura, uma barra por canal mostra quanto da faixa o sinal ocupa, antes de saturar;
- **o AppImage se atualiza sozinho:** o "Atualizar agora", que só havia no Windows, baixa a versão nova, confere a soma e troca o arquivo;
- **o pacote reproduzível da figura:** "Pacote reproduzível…" falhava no aplicativo instalado, porque o programa que redesenha a figura ficava fora do instalador. Agora ele vai junto;
- **o texto livre da figura:** mudar o texto pelo campo da lateral não fazia nada (só o duplo clique na página mudava). Agora os dois mudam;
- **Parquet e TDMS:** importar e exportar os dois, para quem roda pelo código-fonte; e o formato `.bin` documentado campo a campo, com leitores prontos para outras linguagens.

Os projetos continuam no formato 9, o da v1.0.

O SH-Analyzer é distribuído sob a **PolyForm Noncommercial 1.0.0**.
