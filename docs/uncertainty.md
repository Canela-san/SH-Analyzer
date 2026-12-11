# A incerteza de medida

Cada número do aplicativo tem um erro possível, e este documento diz de quanto, de onde ele vem e como foi conferido. A conta
segue o GUM (JCGM 100) e, para o que não é linear, o Suplemento 1 (JCGM 101, o Monte Carlo). O código é o
`scripts/supraharmonicos/incerteza.py`; os testes, o `tests/motor/test_incerteza.py`.

## O modelo

O conversor lê a tensão no pino, `v`, e o aplicativo mostra

    y = escala · [(1 + g) · v + o + ruído] + somado

- `escala`: as unidades físicas por volt (o ganho da captura vezes o do traço);
- `g`: os erros proporcionais à leitura (o ganho do ADC, a referência, a temperatura, a sonda);
- `o`: o offset do conversor;
- `somado`: o offset do traço, que é exato.

Cada fonte de erro vira uma **incerteza padrão** `u`, na unidade do número. A combinada é a raiz da soma dos quadrados, e o
que se mostra é a **expandida**, `U = 2u` (k = 2, ~95 %). Um limite `±a` do datasheet é tomado como uma distribuição
retangular: `u = a/√3`.

## As componentes

| Componente | Valor | De onde | Pesa em |
|---|---|---|---|
| ganho do ADC | ±0,05 % | datasheet, máximo a 25 °C | tudo, na proporção da leitura |
| referência do ADC | ±1 mV em 4,096 V (±0,024 %) | datasheet, máximo a 25 °C | idem |
| temperatura | ±15,5 ppm/°C × 10 °C | datasheet: as derivas do ganho, da referência e do buffer dela | idem |
| sonda | a do perfil | o `incerteza_estimada_pct` do perfil (a expandida) e o `desvio_pct` de cada ponto | idem, na frequência do número |
| offset do ADC | ±0,75, ±1 ou ±1,5 mV (±10,24, ±5,12 e ±2,56 V), mais 3 ppm da faixa por °C | datasheet, máximo | a média e o pico, inteiro; o RMS, na proporção média/RMS |
| linearidade do ADC | ±2 LSB | datasheet, máximo | os números no tempo |
| ruído e quantização | o que falta para a SNR mínima (90, 89 e 87,5 dB) | datasheet, mínimo | dividido por √N numa média; inteiro no pico |
| relógio | ±50 ppm | o cristal da BeagleBone; o [T4](bench-results.md#t4-taxa-de-amostragem-real) mediu −43 ppm, somado ao do gerador | a frequência |
| escalonamento da janela | pelo nível do bin vizinho | a resposta da janela | o nível de um tom |
| vazamento da rede | os lóbulos da janela na distância até a maior componente | a resposta da janela | um tom ou uma banda |
| distorção do ADC | −102 dB da maior componente | datasheet, **típico** (não há um máximo) | um tom |
| ruído no bin | a mediana dos bins em volta, com as médias do Welch | os dados (tipo A) | um tom |
| estatística | `1/(2√(B·T))`, com `B·T` as estimativas independentes da potência | os dados (tipo A) | uma banda |
| ruído somado ao nível | `√(S² + σ²) − S` | os dados ou o datasheet | o RMS, um tom, uma banda |

O datasheet é o do ADS8688, SBAS582C, em [`datasheets/ads8688.pdf`](datasheets/ads8688.pdf).

**A resposta em frequência da cadeia não é incerteza.** A queda da sonda e do filtro é um erro conhecido, que se corrige com o
perfil. A incerteza é a do próprio perfil.

**O que falta é dito.** Um perfil sem a `incerteza_estimada_pct`, ou um ganho declarado à mão, não diz o quanto a sonda erra.
O ± passa a ser só o do conversor e o da conta, e o aplicativo escreve "sem a sonda". Quase sempre ela é a maior parcela.

## Um exemplo à mão

2 V RMS sem nível constante, na faixa de ±5,12 V, 1 s a 400 kS/s, medidos no pino:

| Componente | Conta | u |
|---|---|---:|
| ganho | 2 V × 0,0005 / √3 | 577 µV |
| referência | 2 V × 0,001/4,096 / √3 | 282 µV |
| linearidade | 2 × 156,25 µV / √3 | 180 µV |
| temperatura | 2 V × 155 ppm / √3 | 179 µV |
| ruído | 128 µV / √400 000 | 0,2 µV |
| **combinada** | a raiz da soma dos quadrados | **691 µV** |

`U = 1,4 mV`, ou 0,07 %: 2,0000 ± 0,0014 V. Os outros números, nas mesmas condições:

| Número | Expandida | O que domina |
|---|---:|---|
| a média (perto de zero) | 1,5 mV | o offset |
| um pico de 2,83 V | 2,5 mV | o ganho e o offset |
| um tom de 10 mV a 20 kHz, centrado no bin | 0,2 % | a distorção do ADC por causa da rede |
| um tom de 1 mV a 20 kHz, centrado no bin | 1,8 % (0,16 dB) | idem |
| um tom em qualquer lugar entre dois bins da Hann | 14 % (1,2 a 1,4 dB) | o escalonamento da janela |
| o RMS de uma banda de 200 Hz em 1 s de ruído | 7 % (0,6 dB) | a estatística |
| 127 V por uma sonda de 2 % | 2,5 V (2 %) | a sonda |
| a f₁ de 60 Hz | 3,5 mHz | o relógio |

## Em dB

O logaritmo não é linear: ±10 % são −0,92 e +0,83 dB. O intervalo em dB é o da unidade física com as duas pontas
transformadas, e por isso não é simétrico. O aplicativo mostra o maior dos dois lados. Perto do ruído, quando o intervalo
chega a zero, não há um limite de baixo em dB, e o ± some (a dica continua com o orçamento na unidade física).

## Como foi conferido

Os testes simulam o conversor inteiro, e não a fórmula: sorteiam o ganho, a referência, a temperatura, o offset, o ruído e a
sonda de cada ensaio, digitalizam um sinal conhecido e medem pelas contas do aplicativo. O desvio dos erros tem de bater com
a incerteza combinada do orçamento:

| Número | Ensaios | Tolerância do teste |
|---|---:|---:|
| a média, o RMS, o RMS sem o DC | 3 000 | 5 % |
| o pico e o pico a pico | 40 000 | 3 % |
| o nível de um tom (Hann, Blackman-Harris e flat-top) | 600 | 10 % |
| o ruído num tom fraco | 3 000 | 6 % |
| o RMS de uma banda | 3 000 bandas | 8 % |
| a f₁ | 300 | 15 % |

Com a linearidade no pior formato (uma cúbica sorteada dentro do limite), ±U contém o valor certo em pelo menos 95 % de
2 000 ensaios.

## As hipóteses

- **Os limites são os de 25 °C**, e a placa fica a até 10 °C disso.
- **As fontes são independentes.** Dois canais da mesma placa dividem a referência: a razão entre eles erra menos que a conta.
- **Os filtros da cadeia** só diminuem o ruído; o orçamento usa o de antes deles. Um passa-altas e o "−DC" tiram o offset.
- **A estatística de uma banda** é a de um sinal aleatório. Um tom estável flutua menos.
- **Um tom sozinho no bin.** Dois tons a menos de dois bins um do outro se somam, e nenhum orçamento vê isso.
- **O que o conversor não vê** (o ruído captado pelos cabos, o aterramento, uma sonda fora da faixa calibrada) não está na conta.

## Como informar a incerteza da sonda

No gerador de perfis, `--incerteza-estimada-pct 2` grava a incerteza **expandida** (k = 2) do ganho, com a da referência usada
na calibração. Num perfil que já existe, é o campo `incerteza_estimada_pct` do `.json`. O `desvio_pct` de cada ponto, que o
gerador já mede com as repetições, soma-se a ela na frequência do número.
