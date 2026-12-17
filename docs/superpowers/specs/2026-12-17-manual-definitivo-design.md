# O manual definitivo do SH-Analyzer: o desenho

17/12/2026. O dono pediu "o manual definitivo": tudo sobre instalar, usar o aplicativo e cada função dele, num site
bonito e impressionante.

## Por quê

Um pesquisador ou um aluno instala e usa o SH-Analyzer inteiro sozinho, sem perguntar ao autor. A página do projeto
(`site/`, na raiz do Pages) é a porta de entrada; o manual (`/manual/`) é onde se consulta.

## O que o dono decidiu

- **Só em português.** O site perde a versão em inglês. O `docs/gui-guide.en.md` fica: é a ajuda F1 do aplicativo
  quando ele está em inglês.
- **Formato de manual:** capítulos numerados, passos numerados, avisos, tabelas de problema e solução, uma versão para
  imprimir.
- O resto ficou a meu critério ("faça o que achar melhor").

## Objetivos, não objetivos e anti-objetivos

- **Objetivos:** instalar, os primeiros passos, cada função do aplicativo, tarefas de ponta a ponta, a placa, a
  referência, os fundamentos e a ajuda; a mesma identidade da página do projeto; sempre atualizado (as referências e
  as fotos geradas, um teste de cobertura).
- **Não objetivos:** o inglês; versões antigas do manual (um manual só, o do `main`); trocar o motor do site agora.
- **Anti-objetivos** (um fracasso mesmo funcionando):
  - o manual dizer algo que o aplicativo não faz, ou um número que ninguém conferiu;
  - fotos de uma versão velha;
  - carregar qualquer coisa de fora (fontes do Google, CDN);
  - quebrar a ajuda F1: os identificadores `{#id}` das seções do `docs/gui-guide.md` e os endereços
    `manual/guia/<id>/` (a página do projeto e o README apontam para eles) continuam os mesmos;
  - o `docs/gui-guide.md` ganhar sintaxe que só o site entende (ele é lido pelo aplicativo e pelo GitHub).

## As abordagens

- **A. Ficar no MkDocs com o Material 9.8, travado (a escolhida).** Funciona hoje, com as receitas rodadas e a api
  pelo mkdocstrings. O Material saiu de manutenção em 11/2026, mas o conteúdo, que é o grosso do trabalho, é Markdown
  e muda de ferramenta depois sem ser reescrito.
- **B. Migrar já para o Zensical** (o sucessor, dos mesmos autores): sem garantia de que roda o mkdocstrings; o
  trabalho poderia parar no meio.
- **C. Um gerador próprio**, como o da página do projeto: controle total, mas a busca, a navegação e a api teriam de
  ser refeitas; muito trabalho fora do conteúdo.

## A estrutura: dez capítulos numerados

O início é um portal (o título, a versão, a busca e um cartão por capítulo). Os capítulos, na barra da esquerda, com
as páginas numeradas (3.1, 3.2...):

1. **Instalar:** cada sistema passo a passo, atualizar, desinstalar, conferir o download e os problemas na instalação.
2. **Primeiros passos:** o roteiro do exemplo à primeira medida e o passeio pela janela.
3. **Trabalhar com capturas:** abrir, gerar um sinal, o projeto, o inspetor, a barra da vista, recortar, os trechos
   ruins, corrigir, alinhar, as transformações.
4. **As análises:** o tempo, o espectro, os tons, as bandas, o espectrograma, os harmônicos, o XY, o histograma, os
   eventos, a qualidade de energia, a transferência, as métricas, o aliasing, as medidas e a incerteza.
5. **Anotar, documentar e publicar:** as anotações, o caderno, as figuras, o relatório, publicar.
6. **A placa e a aquisição:** o Instrumento, a aquisição, os perfis de sonda, a linha de comando da placa e o
   roteiro de laboratório.
7. **Automatizar:** o lote, os scripts, o console, as extensões, as receitas e a api.
8. **Aprender:** o modo didático e, depois, os fundamentos (FFT, Welch, janelas, resolução, aliasing, bandas IEC).
9. **Referência:** as configurações, o teclado e o leitor de tela, o formato SHAN, a incerteza de medida, a
   validação, a arquitetura e, depois, os comandos e atalhos gerados do aplicativo.
10. **Ajuda:** o glossário, as novidades, contribuir, o uso comercial, a privacidade e, depois, os problemas e as
    perguntas frequentes.

Cada seção do guia mora em exatamente um capítulo (um teste cobra).

## A página de cada função (o molde, da etapa 2)

O título; a foto da tela tirada pelo próprio aplicativo nos dois temas; para que serve; o passo a passo numerado; as
opções numa tabela; os atalhos; dicas e avisos; "veja também". O texto cresce no `docs/gui-guide.md` (melhora o F1
também); a foto, só o site põe.

## Os recursos do site

- A identidade da página do projeto: as cores do aplicativo, a Atkinson Hyperlegible Next servida do próprio site,
  o cabeçalho claro, o tema claro e o escuro; o logo leva à página do projeto.
- Abas por sistema que lembram a escolha em todas as páginas; teclas desenhadas (++ctrl+k++); o glossário que mostra
  a definição ao passar o mouse sobre o termo, em qualquer página; avisos e dicas; diagramas.
- Navegação instantânea com a barra de progresso, o caminho no topo, anterior e próximo no pé, o índice que segue a
  leitura, a busca com o termo destacado e o link de uma busca.
- Depois: as fotos ampliáveis (etapa 2) e a versão para imprimir com o PDF gerado na publicação (etapa 4).

## Sempre atualizado

- Os links de download do capítulo 1 são os da última release publicada (o workflow passa a versão); os comandos do
  apt saem do `empacotamento/repositorio_apt.py`, como na página do projeto.
- Etapa 2: as fotos geradas pelo aplicativo na publicação. Etapa 3: os comandos e os atalhos gerados das ações da
  janela, e um teste que falha se uma ação não aparecer no manual.
- Uma mudança no manual, no `main`, publica o site (como a página do projeto).

## As etapas (cada uma numa versão 1.4.x)

1. **A cara nova e o começo:** só português, a identidade, o portal, os capítulos numerados, o capítulo 1 inteiro, os
   primeiros passos ampliados, o glossário ao passar o mouse, as teclas e as abas. (v1.4.6)
2. **As funções:** o molde em cada seção do guia, as fotos geradas e o passeio numerado pela janela.
3. **A referência gerada e o teste de cobertura.**
4. **Os fundamentos, a ajuda, a versão para imprimir e o PDF.**

## O que fica para quem constrói

Os textos (sempre conferidos no código ou no próprio aplicativo), a ordem das páginas dentro de cada capítulo, os
ícones dos cartões e o desenho fino do CSS.
