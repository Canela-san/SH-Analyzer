# A Microsoft Store e o winget

O que a CI já faz e o que só o dono do projeto pode fazer, por ser um cadastro ou um envio no nome dele.

## A Microsoft Store (DIS-01)

O cadastro de pessoa física é gratuito desde 09/2025, e a Microsoft assina o pacote: quem instala pela loja não vê o aviso
do SmartScreen. A CI dos instaladores monta o MSIX (`empacotamento/msix.py`), instala, abre e remove, a cada versão.

**Uma vez, com o cadastro:**

1. Cadastre-se em <https://storedeveloper.microsoft.com> como **Individual developer** (a conta da Microsoft, um documento
   com foto e uma selfie).
2. No [Partner Center](https://partner.microsoft.com/dashboard), crie o aplicativo (**MSIX or PWA app**) e reserve o nome
   **SH-Analyzer**.
3. Em **Product identity**, copie os três valores para as variáveis do repositório (Settings → Secrets and variables →
   Actions → **Variables**):

   | No Partner Center | A variável |
   |---|---|
   | Package/Identity/Name | `SH_LOJA_NOME` |
   | Package/Identity/Publisher (`CN=…`) | `SH_LOJA_EDITOR` |
   | Package/Properties/PublisherDisplayName | `SH_LOJA_EDITOR_VISIVEL` |

4. Rode os **Instaladores** (Run workflow) e baixe o artefato `loja`: o `.msix` já sai com essa identidade.

**A cada versão:** uma nova *submission* com o `.msix` do artefato `loja` da tag. Na primeira, a loja pergunta por que o
pacote usa o `runFullTrust`; a resposta:

> SH-Analyzer is a desktop measurement application (Python and Qt). It reads capture files chosen by the user and controls a
> BeagleBone data-acquisition board over USB networking and SSH, which requires a full-trust desktop process.

**Os textos da página:** os mesmos do winget (`TEXTOS` em `empacotamento/winget.py`), em português e em inglês. A categoria
é **Developer tools** ou **Education**; o preço, gratuito; as fotos, as do README; a política de privacidade, o endereço
do `docs/privacy.md`. Nos termos de licença, o endereço do `LICENSE`: o uso comercial pede uma licença à parte
(`docs/commercial-use.md`).

## O winget (DIS-02)

A cada release publicada, o `.github/workflows/winget.yml` gera o manifesto, o valida e instala o aplicativo por ele. O
manifesto fica no artefato `winget-X.Y.Z`.

**Enviar:** um pull request no [microsoft/winget-pkgs](https://github.com/microsoft/winget-pkgs) com a pasta
`manifests/c/Canela-san/SH-Analyzer/X.Y.Z` do artefato. Na primeira vez, um robô pede o aceite do contrato de contribuição da
Microsoft (o CLA), por um comentário. Aprovado, vale o `winget install Canela-san.SH-Analyzer`, e cada versão nova é outro pull
request igual. O winget instala o `.exe` da release, o mesmo de quem baixa pela página.

## O que ficou de fora

- **O Flathub**, por enquanto. As [regras de 10/2026](https://docs.flathub.org/docs/for-app-authors/requirements) pedem que
  uma pessoa escreva o manifesto e abra o envio, com as declarações de origem do conteúdo, e cada revisor decide. É uma
  escolha do dono; o AppImage já cobre as outras distribuições, e se atualiza sozinho.
- **A notarização da Apple** pede o programa pago, e o Homebrew passou a exigi-la: o `.dmg` segue com o "Abrir Mesmo Assim",
  explicado no guia.
- **A SignPath** só assina de graça projetos com licença aprovada pela OSI e sem licenciamento comercial duplo.
