---
description: Como instalar, atualizar e desinstalar o SH-Analyzer no Linux, no Windows e no macOS.
---

# Instalar o SH-Analyzer

O SH-Analyzer roda no Linux, no Windows e no macOS. Este capítulo instala o aplicativo, mostra como ele se atualiza e
como removê-lo, e resolve os problemas mais comuns da instalação. A versão publicada agora é a **@VERSAO@**.

## Antes de começar

| Sistema | Versões | Como se instala |
|---|---|---|
| Ubuntu, Pop!_OS e Debian | Ubuntu 22.04 ou mais novo, Debian 12 ou mais novo | Pelo repositório apt, que traz as versões novas junto com as atualizações do sistema |
| Windows | 10 e 11 | Pelo instalador `.exe` |
| macOS | 12 ou mais novo, nos Macs com Apple Silicon e nos com Intel | Pelo `.dmg` |
| Outras distribuições Linux | Fedora, Arch, openSUSE e as demais | Pelo AppImage, que roda sem instalar |

!!! info "A placa não é necessária para começar"
    O aplicativo abre capturas, analisa e gera sinais sem a placa de aquisição. Ela só entra para capturar (capítulo 6),
    e mesmo isso dá para experimentar antes com a placa simulada, que vem junto.

## Instalar

Escolha o seu sistema. A escolha vale para as outras abas do manual.

=== "Ubuntu, Pop!_OS e Debian"

    1. Abra um terminal (++ctrl+alt+t++ no Ubuntu e no Pop!_OS).
    2. Cole os comandos abaixo. O `sudo` pede a sua senha uma vez.

        ```bash
        @COMANDOS_DO_APT@
        ```

    3. Abra o SH-Analyzer pelo menu de aplicativos, como qualquer outro programa.

    Os dois primeiros comandos põem no sistema a chave que assina o repositório e o endereço dele. A partir daí, o `apt`
    confere a assinatura de cada pacote antes de instalar, e as versões novas chegam pelo Atualizador de Programas.

=== "Windows"

    1. Baixe o [instalador do Windows](@BAIXAR_WINDOWS@) (`sh-analyzer-v@VERSAO@-windows-x64.exe`).
    2. Abra o arquivo baixado. O instalador é só para o seu usuário: não pede a senha de administrador nem pergunta a
       pasta.
    3. Se aparecer o aviso **O Windows protegeu o computador**, clique em **Mais informações** e depois em
       **Executar assim mesmo**.
    4. Escolha onde quer os atalhos (no menu Iniciar e na área de trabalho) e siga até o fim. Na última tela, o
       aplicativo pode abrir na hora.

    Os projetos do SH-Analyzer (`.shproj`) passam a abrir com dois cliques.

    !!! warning "Por que o Windows avisa"
        O instalador ainda não é assinado com um certificado de código, e o Windows avisa sobre todo programa assim. Para
        ter certeza de que o arquivo é o publicado, veja [Conferir o download](#conferir-o-download).

=== "macOS"

    1. Baixe o `.dmg` do seu Mac:
        - [Apple Silicon](@BAIXAR_MAC_ARM@) (os Macs com chip M1, M2 ou mais novo);
        - [Intel](@BAIXAR_MAC_INTEL@).

        Para saber qual é o seu: menu Apple, **Sobre Este Mac**. Aparece **Chip** nos Macs com Apple Silicon e
        **Processador** nos com Intel.
    2. Abra o `.dmg` e arraste o SH-Analyzer para a pasta **Aplicativos**.
    3. Abra o SH-Analyzer. Na primeira vez, o macOS recusa: vá em **Ajustes do Sistema**, **Privacidade e Segurança**, e
       clique em **Abrir Mesmo Assim**. No macOS 14 e anteriores, clique com o botão direito no aplicativo e escolha
       **Abrir**.

    !!! warning "Por que o macOS recusa"
        O aplicativo não é notarizado pela Apple, o que pede a conta paga dela. O macOS só pergunta na primeira vez.

=== "Outras distribuições Linux"

    1. Baixe o [AppImage](@BAIXAR_APPIMAGE@) (`sh-analyzer-v@VERSAO@-linux-x86_64.AppImage`).
    2. Marque o arquivo como executável: nas propriedades dele (a aba das permissões, "permitir executar como
       programa"), ou num terminal:

        ```bash
        chmod +x sh-analyzer-v@VERSAO@-linux-x86_64.AppImage
        ```

    3. Abra com dois cliques. Não há nada a instalar: o aplicativo inteiro está nesse arquivo.

    !!! tip "Sem FUSE"
        O AppImage não precisa da `libfuse2` do sistema. Num lugar sem FUSE nenhum (um contêiner, por exemplo), rode com
        `APPIMAGE_EXTRACT_AND_RUN=1` na frente do nome do arquivo.

=== "A partir do código"

    Para quem vai mexer no código: precisa do [uv](https://docs.astral.sh/uv/) e do Python 3.13 ou mais novo.

    1. Baixe o código:

        ```bash
        git clone @PROJETO@.git
        cd SH-Analyzer
        ```

    2. Abra o aplicativo (o `uv` instala o que falta na primeira vez):

        ```bash
        uv run --extra gui --extra placa python -m sh_analyzer_gui
        ```

    O resto está em [Contribuir](contribuir.md).

## Atualizar

Ao abrir (no máximo uma vez por dia), o aplicativo pergunta ao GitHub qual é a última versão publicada. Só isso vai na
consulta, nada seu. Com uma versão nova, um aviso no canto de cima mostra a versão e as novidades.

=== "Ubuntu, Pop!_OS e Debian"

    A versão nova chega pelo **Atualizador de Programas** do sistema, junto com as outras atualizações. Para atualizar
    na hora, num terminal:

    ```bash
    sudo apt update && sudo apt upgrade
    ```

=== "Windows"

    No aviso, clique em **Atualizar agora**. O aplicativo baixa a versão nova, confere a soma SHA-256 publicada com ela,
    fecha (oferecendo salvar o projeto) e abre de novo, já atualizado. As configurações e as capturas ficam.

=== "macOS"

    No aviso, clique em **Baixar**: abre a página da versão nova. Baixe o `.dmg` e arraste o SH-Analyzer para
    **Aplicativos** de novo, por cima do antigo.

=== "Outras distribuições Linux"

    No aviso, clique em **Atualizar agora**. O AppImage novo toma o lugar do antigo, com o mesmo nome de arquivo. Se o
    arquivo estiver numa pasta em que você não pode escrever, o aviso oferece o **Baixar** no lugar.

=== "A partir do código"

    ```bash
    git pull
    ```

Fechado o aviso, um botão amarelo com a versão nova fica na barra de cima enquanto ela não for instalada. O **Pular
esta versão** o tira. As novidades de cada versão estão em [As novidades de cada versão](versoes.md).

## Desinstalar

As configurações e as capturas não são apagadas: as capturas são arquivos seus, e ficam onde você as guardou.

=== "Ubuntu, Pop!_OS e Debian"

    ```bash
    sudo apt remove sh-analyzer
    ```

    Para tirar também o repositório do sistema:

    ```bash
    sudo rm @ARQUIVO_DA_FONTE@ @ARQUIVO_DA_CHAVE@
    sudo apt update
    ```

=== "Windows"

    Em **Configurações**, **Aplicativos**, **Aplicativos instalados**, clique nos três pontos ao lado do SH-Analyzer e
    em **Desinstalar**.

=== "macOS"

    Arraste o SH-Analyzer da pasta **Aplicativos** para o **Lixo**.

=== "Outras distribuições Linux"

    Apague o arquivo `.AppImage`.

=== "A partir do código"

    Apague a pasta do código.

## Conferir o download

Opcional, para quem quer ter certeza de que o arquivo baixado é o que o projeto publicou. Cada versão traz o arquivo
`SHA256SUMS`, com a soma de cada instalador, e um atestado de procedência gerado pela CI do GitHub.

1. Baixe o `SHA256SUMS` da [página da versão](@PROJETO@/releases/tag/v@VERSAO@) para a mesma pasta do instalador.
2. Confira a soma:

    === "Ubuntu, Pop!_OS e Debian"

        ```bash
        sha256sum -c SHA256SUMS --ignore-missing
        ```

        A linha do seu arquivo tem que terminar em `OK`.

    === "Windows"

        No PowerShell, na pasta do download:

        ```powershell
        Get-FileHash .\sh-analyzer-v@VERSAO@-windows-x64.exe
        ```

        O número tem que ser igual ao da linha do `.exe` no `SHA256SUMS`.

    === "macOS"

        ```bash
        shasum -a 256 -c SHA256SUMS --ignore-missing
        ```

        A linha do seu arquivo tem que terminar em `OK`.

    === "Outras distribuições Linux"

        ```bash
        sha256sum -c SHA256SUMS --ignore-missing
        ```

        A linha do seu arquivo tem que terminar em `OK`.

3. Para conferir também a procedência, com o [GitHub CLI](https://cli.github.com/):

    ```bash
    gh attestation verify NOME-DO-ARQUIVO --repo Canela-san/SH-Analyzer
    ```

## Problemas na instalação

| O que acontece | Por quê | O que fazer |
|---|---|---|
| O Windows mostra **O Windows protegeu o computador** | O instalador ainda não é assinado | Clique em **Mais informações** e em **Executar assim mesmo** |
| O macOS diz que não pode abrir o SH-Analyzer | O aplicativo não é notarizado pela Apple | **Ajustes do Sistema**, **Privacidade e Segurança**, **Abrir Mesmo Assim** |
| O `sudo apt update` reclama da assinatura (`NO_PUBKEY`) | A chave do repositório não foi baixada: o primeiro comando falhou | Rode o primeiro comando de novo e depois o `sudo apt update` |
| O `apt` diz **Impossível encontrar o pacote sh-analyzer** | O `apt update` não rodou depois de pôr o endereço do repositório | Rode `sudo apt update` e depois `sudo apt install sh-analyzer` |
| `wget: comando não encontrado` | Algumas instalações mínimas do Debian vêm sem o `wget` | `sudo apt install wget`, e os comandos de novo |
| O AppImage não abre com dois cliques | O arquivo não está marcado como executável | `chmod +x` no arquivo, ou a permissão nas propriedades dele |
| O AppImage não abre num contêiner | Não há FUSE no contêiner | Rode com `APPIMAGE_EXTRACT_AND_RUN=1` na frente |
| O aplicativo abre com os painéis fora do lugar | Uma disposição antiga guardada | **Voltar ao layout padrão**, no botão das disposições ou na paleta (++ctrl+k++) |

Se o problema não está aqui, a ação **Relatar um problema…** do aplicativo (na paleta, ++ctrl+k++) junta num `.zip` o
registro e a versão, sem as suas capturas, para anexar numa [issue no GitHub](@PROJETO@/issues).
