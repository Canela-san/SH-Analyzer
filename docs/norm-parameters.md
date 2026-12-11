# Os parâmetros das normas, para conferir

A lista do CIE-01 do [`master-plan.md`](master-plan.md): tudo o que os métodos de 9 a 150 kHz precisam tirar do texto das
normas, e o que o programa já usa e ainda não foi conferido nele. **Nenhum valor daqui veio da memória**: a coluna "Hoje no
programa" é o que está no código, com o lugar; onde não há nada, o método ainda não existe e espera a norma.

## Como responder

1. Com a norma na mão, preencha a coluna **Na norma** com o valor e a cláusula (por exemplo: `… ms, C.3`). Uma linha que a
   norma não define fica com "não define".
2. Se for mais fácil, ponha o PDF numa pasta **fora do repositório** (as normas são pagas e não podem ir para o GitHub) e
   diga onde ela está. A lista é preenchida a partir dele, com a cláusula de cada valor.
3. Diga a **edição** de cada uma. Os métodos de 9 a 150 kHz mudaram entre as edições.

**Por onde começar:** as partes A e C liberam os métodos novos. A parte B só confirma o que já funciona.

| Norma | Para quê | Edição que você tem |
|---|---|---|
| IEC 61000-4-30 (ou a ABNT NBR IEC 61000-4-30) | A: 9 a 150 kHz; B: a agregação, a marcação e os eventos | |
| IEC 61000-4-7, com o anexo B | B: as bandas de 2 a 9 kHz, os grupos e os subgrupos | |
| CISPR 16-1-1 (ou a ABNT equivalente) | C: o receptor e os detectores | |
| CISPR 16-2-1, se houver | C: o tempo de medida e o passo em frequência | |

## A. IEC 61000-4-30, o anexo de 2 a 150 kHz

O método de 9 a 150 kHz ainda não existe no programa. Acima de 9 kHz ele usa as bandas de 200 Hz da IEC 61000-4-7, e avisa
que isso é uma extensão (`bandas_iec.py`). O texto de ajuda cita "janelas de 0,5 ms com lacunas e bins de 2 kHz" sem a
cláusula: são as linhas A3 e A6.

| | O parâmetro | Hoje no programa | Na norma (valor e cláusula) |
|---|---|---|---|
| A1 | A faixa de frequência do método: o começo e o fim | — | |
| A2 | Os métodos que o anexo aceita e qual é a referência | — | |
| A3 | A duração de cada janela | citado: 0,5 ms | |
| A4 | Quantas janelas por intervalo, e o espaço entre elas (as lacunas) | — | |
| A5 | A função da janela (retangular, Hann, outra) | — | |
| A6 | A largura e o centro de cada bin ou banda | citado: 2 kHz | |
| A7 | O que se guarda de cada intervalo: o mínimo, a média, o RMS, o máximo | — | |
| A8 | A conta de cada um desses valores: sobre a tensão ou sobre a potência | — | |
| A9 | Como agregar no tempo: os intervalos e a conta | — | |
| A10 | O filtro de entrada: a frequência e a atenuação da rede e do que passa de 150 kHz | — | |
| A11 | A taxa de amostragem e a resolução mínimas | — | |
| A12 | A incerteza exigida e a faixa de medida | — | |
| A13 | Se a saída do receptor da CISPR vale como alternativa, e com qual detector | — | |

**O que cada um libera:** A1 a A8, o método (`--bandas-iec` com o método novo e a vista de bandas); A9, as séries de uma
campanha; A10 a A12, o aviso de quando a captura da placa não atende; A13, a comparação com a parte C.

## B. O que já funciona e falta conferir

### IEC 61000-4-30: a janela, a agregação e a marcação

| | O parâmetro | Hoje no programa | Na norma (valor e cláusula) |
|---|---|---|---|
| B1 | A janela básica, em ciclos, a 50 e a 60 Hz | 10 e 12 ciclos (`bandas_iec.py`, `qualidade.py`) | |
| B2 | O agregado curto | 15 janelas, 150/180 ciclos (`JANELAS_POR_INTERVALO_3S`) | |
| B3 | O agregado de 10 min: o que entra e como alinha ao relógio | `--bandas-iec-agregar`: do início da captura; o lote: do relógio (`campanhas.py`) | |
| B4 | A janela que cruza a virada dos 10 min: de qual intervalo ela é, e se há sobreposição | o lote: no intervalo em que está o meio dela; `--bandas-iec-agregar`: no em que começa | |
| B5 | O agregado de 2 h: de que valores sai, e como alinha | não há (o lote vai até 1 h) | |
| B6 | A conta da agregação | a raiz da média dos quadrados | |
| B7 | O que marca uma janela (*flagging*) | um RMS de meio ciclo abaixo de 90 % ou acima de 110 % da referência | |
| B8 | Se um agregado com uma janela marcada fica marcado, e se sai das estatísticas | fica marcado; as estatísticas sem as marcadas são mostradas à parte | |
| B9 | A cobertura mínima para um agregado valer | o lote deixa escolher | |
| B10 | A frequência: a duração do intervalo e a conta | os ciclos ÷ o tempo deles, em cada janela | |

### IEC 61000-4-30: os eventos

| | O parâmetro | Hoje no programa (`qualidade.py`) | Na norma (valor e cláusula) |
|---|---|---|---|
| B11 | O RMS usado (o de um ciclo, atualizado a cada meio ciclo) e onde cada um começa | a cada meio ciclo | |
| B12 | O limiar do afundamento, da elevação e da interrupção | 90 %, 110 % e 5 % | |
| B13 | A histerese | 2 % | |
| B14 | A referência: a declarada ou a deslizante, e o filtro da deslizante | a dada, ou a mediana do trecho | |
| B15 | Como se contam a duração e a profundidade | do primeiro RMS fora ao primeiro de volta; o menor (ou o maior) RMS | |

### IEC 61000-4-7

| | O parâmetro | Hoje no programa | Na norma (valor e cláusula) |
|---|---|---|---|
| B16 | Anexo B: a duração da janela e a função dela | 200 ms, retangular | |
| B17 | Anexo B: a largura e o centro das bandas, e de quais bins cada uma soma | 200 Hz; centros 2100, 2300… Hz; de *b* − 95 a *b* + 100 Hz | |
| B18 | Anexo B: a faixa de frequência | começa em 2 kHz; o fim é opção | |
| B19 | O erro de sincronismo aceito | ±0,03 %, citado em 4.4.1 | |
| B20 | O grupo harmônico: os bins e o peso dos das bordas | até a metade do caminho; as bordas com metade da potência | |
| B21 | O subgrupo harmônico | o harmônico e um bin de cada lado | |
| B22 | A ordem máxima do THD, do THDG e do THDS | 40 | |
| B23 | A suavização dos harmônicos no tempo | não há | |

## C. CISPR 16-1-1: o receptor e os detectores

Nada disso existe no programa. Com estes números ele simula o receptor sobre a captura e dá o pico, o quase-pico e a média.

| | O parâmetro | Na norma (valor e cláusula) |
|---|---|---|
| C1 | A banda que cobre 9 a 150 kHz: o nome, o começo e o fim | |
| C2 | A largura de banda do filtro, e em que nível ela é definida (3 dB, 6 dB) | |
| C3 | A máscara do filtro: a atenuação mínima e a máxima em cada afastamento | |
| C4 | O quase-pico: a constante de tempo de carga | |
| C5 | O quase-pico: a constante de tempo de descarga | |
| C6 | O quase-pico: a constante de tempo do medidor (o ponteiro criticamente amortecido) | |
| C7 | A média: a constante de tempo do medidor, se houver | |
| C8 | O detector RMS-média: a frequência de transição, se for usado nessa banda | |
| C9 | O pulso de calibração: a área dele e o nível do seno equivalente | |
| C10 | **A tabela da resposta a pulsos**: a indicação relativa do quase-pico em cada taxa de repetição, com a tolerância | |
| C11 | A mesma tabela para o pico, a média e o RMS-média | |
| C12 | O que se exige de um receptor por FFT: a sobreposição, a janela, o tempo de medida | |
| C13 | CISPR 16-2-1: o tempo mínimo em cada frequência e o passo entre elas | |

**O teste que valida:** C9 e C10 dão a resposta conhecida. O gerador de sinais do programa monta os pulsos, e o detector tem
de dar as indicações da tabela dentro da tolerância dela.

## Depois de preenchida

1. Cada valor entra no código como constante com a cláusula ao lado, e este documento passa a dizer "conferido".
2. Onde o valor de hoje estiver diferente (parte B), a correção ganha um teste e uma linha nas novidades, porque muda
   números já publicados.
3. Os métodos novos entram no motor e na vista de bandas, com a vista que os compara na mesma captura. Os sinais sintéticos
   dos artigos que os compararam (a lista está no CIE-01) são a segunda conferência.

As **curvas de limite** (IEC 61000-2-2, EN 50065-1 e outras) não estão aqui: o programa já deixa digitar os pontos da sua cópia,
em "Editar as curvas…" na vista de bandas.
