# Fontes embutidas

As fontes que o aplicativo registra na partida, para ficar igual em qualquer máquina. A lista (a família, o papel,
os arquivos, a licença, a versão e de onde veio cada uma) está em `sh_analyzer_gui/tema/fontes_embutidas.py`, e o
`tests/dados/test_tema.py` confere que cada arquivo daqui está nela e tem a licença ao lado.

| Família | Papel | Versão | Licença |
|---|---|---|---|
| Inter | interface | 4.001 (o arquivo variável, todos os pesos) | `Inter-OFL.txt` (SIL OFL 1.1) |
| JetBrains Mono | números alinhados e terminal | 2.304 (Regular, Medium, Bold) | `JetBrainsMono-OFL.txt` (SIL OFL 1.1) |
| Atkinson Hyperlegible Next | interface (opção de acessibilidade) | 2.001 (Regular, Medium, SemiBold, Bold) | `AtkinsonHyperlegibleNext-OFL.txt` (SIL OFL 1.1) |

O `Inter-Bold.ttf`, o `Inter-Italic.ttf` e o `Inter-BoldItalic.ttf` são só das Figuras (o Matplotlib não lê os pesos de
uma fonte variável): saem da Inter variável pelo `scripts/gerar_fontes_das_figuras.py`. O itálico é a letra reta inclinada.

São três famílias, no máximo (VIS-08 do plano mestre): uma sans, uma mono e a opção de acessibilidade. A IBM Plex Sans
e a IBM Plex Mono saíram na v1.2 (um projeto com a Plex Sans numa figura abre com a Inter).

Para pôr uma fonte nova (para o usuário escolher nas configurações): os arquivos e a licença nesta pasta, e uma entrada
em `fontes_embutidas.py`. Só licenças livres que permitem embutir (OFL, Apache, MIT).
