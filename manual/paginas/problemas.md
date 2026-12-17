---
description: O que fazer quando algo dá errado no SH-Analyzer, e as perguntas mais comuns, com as respostas.
---

# Problemas e perguntas frequentes

Quando algo dá errado, comece pela tabela do que aparece na tela. Um erro do aplicativo diz o que houve e o que fazer,
e muitos trazem o botão **Ver no guia**, que abre a parte deste manual que o explica.

## No aplicativo

| O que acontece | O que fazer |
|---|---|
| Um gráfico desenha errado ou pela metade | **Redesenhar os gráficos** (++ctrl+shift+f5++) refaz todos |
| Os painéis ficaram fora do lugar, ou sumiram | **Voltar ao layout padrão**, no botão das disposições ou na paleta (++ctrl+k++); ++ctrl+b++, ++ctrl+i++ e ++ctrl+j++ mostram o Projeto, o Inspetor e o painel de baixo |
| A letra e os botões pequenos ou grandes demais | **Aumentar a interface** (++ctrl+equal++) ou **Diminuir a interface** (++ctrl+minus++); nas [configurações](guia/configuracoes.md), a escala fica guardada |
| Uma conta demora | Ela roda em segundo plano: a aba **Tarefas**, no painel de baixo (++ctrl+j++), mostra o progresso e cancela. A janela não trava |
| O aplicativo está em inglês | Nas [configurações](guia/configuracoes.md), o **idioma**: o português, o inglês ou o do sistema; vale ao reabrir |
| Algo ficou estranho depois de mexer nas configurações | **Restaurar as configurações de fábrica…**, na paleta: todas as opções voltam ao padrão |
| Um canal de corrente sem a sonda, ou com o ganho errado | **Corrigir os dados da captura…** ([3.8](guia/corrigir.md)): a grandeza, a sonda e o ganho, numa cópia; o original não muda |
| O Inspetor ou a barra de baixo diz que o CRC das amostras não confere | O cabeçalho guarda o CRC das amostras, e elas mudaram: a cópia do arquivo veio cortada ou corrompida. Copie de novo e compare o tamanho dos dois |

Os problemas da instalação estão no [capítulo 1](instalar.md#problemas-na-instalação), e os da placa e da linha de
comando, no [guia da placa](linha-de-comando.md#problemas-comuns).

## Relatar um problema

1. Na paleta (++ctrl+k++), escolha **Relatar um problema…**. O aplicativo junta num `.zip` o registro dele, o estado dos
   gráficos e as versões. As capturas e os projetos ficam de fora.
2. Abra uma [issue no GitHub](@PROJETO@/issues), conte o que fez e o que esperava, e anexe o `.zip`.

Uma falha de segurança vai pelo [SECURITY.md](@PROJETO@/blob/main/SECURITY.md), e não numa issue pública.

## Perguntas frequentes

??? question "Preciso da placa para usar o aplicativo?"
    Não. O aplicativo abre capturas, analisa, gera sinais e faz as figuras sem a placa. Para experimentar a aquisição,
    a placa simulada vem junto (capítulo 6).

??? question "Que arquivos o SH-Analyzer abre?"
    As capturas da placa (`.bin`, no [formato SHAN](formato.md)), o `.csv` e o `.h5` do `adc_tool` e os pacotes
    `.zpaq.tar`. Com **Importar dados de fora…** (++ctrl+shift+i++), também um registro de osciloscópio (`.csv`, `.txt`,
    `.m`, `.mat`), um CSV qualquer, um WAV ou um COMTRADE. Veja [Abrir capturas e pacotes](guia/abrir.md).

??? question "Os números da tela são os mesmos do Python?"
    São. A interface, o lote, as extensões e a [api em Python](api.md) usam as mesmas contas, e os números saem iguais
    nos quatro.

??? question "O aplicativo manda os meus dados para algum lugar?"
    Não. Ao abrir, no máximo uma vez por dia, ele pergunta ao GitHub qual é a última versão publicada; só isso vai na
    consulta. O resto está em [A privacidade](privacidade.md).

??? question "Posso usar o SH-Analyzer num trabalho comercial?"
    A licença, a PolyForm Noncommercial 1.0.0, deixa livre o uso pessoal, a pesquisa e o ensino, inclusive em
    universidades e institutos de pesquisa. O uso comercial pede uma licença paga: veja [O uso comercial](uso-comercial.md).

??? question "Como cito o SH-Analyzer num artigo?"
    A [página do projeto](@SITE@#pesquisa) traz a referência em BibTeX, com o botão de copiar. No GitHub, o botão
    "Cite this repository" dá a mesma referência em APA.

??? question "Onde ficam os meus projetos e as capturas?"
    Onde você os salvou: o projeto é um arquivo `.shproj`, e as capturas são os arquivos delas. O aplicativo não os
    move, e desinstalar não os apaga.
