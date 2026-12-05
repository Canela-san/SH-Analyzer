# 0005 — Os identificadores em português

- **Data:** desde o início do projeto · **Estado:** aceita

**Contexto.** O projeto é escrito e usado no Brasil, num laboratório onde o roteiro de bancada, os comandos da placa
e os perfis de sonda são em português.

**Decisão.** Os módulos, as funções, as variáveis, os comandos e as opções da linha de comando em português sem
acento (`ler_adc --amostras-por-bloco`, `PedidoDeCaptura`); os comentários e as mensagens em português, explicando o
porquê. As pastas e os documentos têm nomes em inglês, minúsculos, com hífen (`docs/lab-procedure.md`). A interface
tem o inglês como segunda língua, por um dicionário (`recursos/traducoes/en.json`).

**Consequências.**
- Trocar o idioma do código quebraria os comandos do roteiro, os scripts já instalados na BeagleBone e os nomes
  gravados nos perfis: não se troca.
- Quem não lê português usa a interface em inglês e os guias em inglês; o código pede o português.
