# Relatório de validação

O quanto os números do SH-Analyzer batem com valores conhecidos, com as incertezas dos dois lados. São três conferências: as
contas contra respostas exatas, o orçamento de incerteza contra um Monte Carlo e o instrumento inteiro contra a bancada.

| O quê | Contra o quê | Resultado | Estado |
|---|---|---|---|
| A amplitude, de 60 Hz a 130 kHz | o gerador, e um perfil medido por outro método | desvio ≤ 0,05 dB; \|En\| ≤ 0,11 | ✅ em ±2,56 V |
| A tensão contínua | Fluke 289 | −0,2 % (a razão real do divisor), linear | 🟡 falta a incerteza do Fluke |
| A frequência | o gerador | −43,3 ppm, os dois relógios somados | 🟡 falta separar os dois |
| O THD e os harmônicos | um analisador de qualidade de energia | — | ⬜ bancada |
| As bandas de 200 Hz | um analisador ou um sinal calibrado | — | ⬜ bancada |
| A corrente | a ponteira de referência | [perfil do SCT-013](probe-profile-audit.md) | 🟡 falta pôr nesta tabela |
| As contas | respostas exatas (sinais sintéticos) | os testes do motor | ✅ a cada mudança do código |
| As incertezas | um Monte Carlo independente | [3 % a 15 %](uncertainty.md#como-foi-conferido) | ✅ a cada mudança do código |

**O erro normalizado** compara o desvio com as incertezas expandidas (k = 2) dos dois lados:
`En = (medido − esperado) / √(U² + U_ref²)`. Até 1, os dois concordam dentro do que se sabe deles. De onde vem o U do
aplicativo está no [documento da incerteza](uncertainty.md).

## A bancada

<!-- as tabelas: adc_tool.py validar (início) -->

### A amplitude por frequência, de 60 Hz a 130 kHz

23/10/2026, o T9 dos [resultados de bancada](bench-results.md#t9-e-t8-sinais-de-espectro-conhecido-e-aliasing): 60 Hz de 16 Vpp somado a um tom, gerador Siglent SDG1032X em High-Z, canal 1, faixa de ±2,56 V, 30 s a 400 kS/s (o último, 10 s a 320 kS/s). O nível sai na entrada do divisor (ganho nominal de 19,357), com a correção do perfil `cadeia_tensao_fase`, que foi medido por outro método (ondas quadradas). A referência é a amplitude nominal do gerador, com a exatidão do datasheet da série SDG1000X: ±(1 % + 1 mVpp) em 10 kHz e ±0,3 dB de planura.

| Caso | Esperado (U) | Medido (U) | Desvio | En | Dentro |
|---|---:|---:|---:|---:|:--:|
| 60 Hz, 16 Vpp | 5,66 ± 0,24 V | 5,6384 ± 0,0038 V \* | −0,028 dB | −0,08 | ✅ |
| 9 kHz, 5 mVpp (−70 dBc) | 1,77 ± 0,42 mV | 1,777 ± 0,060 mV \* | +0,048 dB | +0,02 | ✅ |
| 9 kHz, 16 mVpp (−60 dBc) | 5,66 ± 0,47 mV | 5,673 ± 0,060 mV \* | +0,025 dB | +0,03 | ✅ |
| 25 kHz, 0,16 Vpp (−40 dBc) | 56,6 ± 2,4 mV | 56,39 ± 0,12 mV \* | −0,027 dB | −0,07 | ✅ |
| 40 kHz, 0,5 Vpp (a portadora da AM) | 176,8 ± 7,5 mV | 175,96 ± 0,25 mV \* | −0,040 dB | −0,11 | ✅ |
| 130 kHz, 0,5 Vpp | 176,8 ± 7,5 mV | 176,6 ± 1,8 mV \* | −0,007 dB | −0,02 | ✅ |
| 130 kHz, 0,5 Vpp, a 320 kS/s | 176,8 ± 7,5 mV | 176,6 ± 1,8 mV \* | −0,008 dB | −0,02 | ✅ |

\* sem a incerteza da sonda ou do divisor, que ninguém informou.

### A tensão contínua

19/10/2026, o [T2](bench-results.md#t2-tensão-contínua): um Fluke 289 no nó de entrada do divisor, canal 1, faixa de ±10,24 V, 10 s a 100 kS/s. O ganho é o nominal do divisor (19,357), e o offset do canal, medido com a entrada em curto (3,49 mV no pino), está descontado.

| Caso | Esperado (U) | Medido (U) | Desvio | En | Dentro |
|---|---:|---:|---:|---:|:--:|
| +10 V | 9,989 V | 9,967 ± 0,034 V \* | −21,9 mV | — | falta a incerteza da referência |
| +5 V | 4,9924 V | 4,983 ± 0,034 V \* | −9 mV | — | falta a incerteza da referência |
| 0 V | 0,0019 V | 2 ± 34 mV \* | +0,238 mV | — | falta a incerteza da referência |
| −5 V | −4,9924 V | −4,982 ± 0,034 V \* | +10,5 mV | — | falta a incerteza da referência |
| −10 V | −9,988 V | −9,968 ± 0,034 V \* | +20,1 mV | — | falta a incerteza da referência |

\* sem a incerteza da sonda ou do divisor, que ninguém informou.

### A frequência da rede

O mesmo 60 Hz do gerador, pela conta da f₁ (os cruzamentos por zero de 30 s). A referência é a frequência nominal do gerador; a exatidão do relógio dele ainda não foi conferida no manual.

| Caso | Esperado (U) | Medido (U) | Desvio | En | Dentro |
|---|---:|---:|---:|---:|:--:|
| 60 Hz, 30 s | 60 Hz | 59,9974 ± 0,0035 Hz | −43,3 ppm | — | falta a incerteza da referência |

<!-- as tabelas: adc_tool.py validar (fim) -->

## O que as tabelas dizem

- **A amplitude bate melhor que a referência promete.** O desvio é de até 0,05 dB, e o gerador só garante ±0,3 dB. Por isso o
  En fica perto de zero: esta bancada não tem como achar um erro menor que ~4 %. Uma referência melhor apertaria o teste.
- **Dois métodos independentes concordam.** O perfil que corrige a queda da cadeia (−30,6 dB em 130 kHz) veio das ondas
  quadradas, sem referência nenhuma, e as senoides do gerador o confirmam.
- **A tensão contínua tem um erro de ganho de −0,2 %**, igual nos cinco pontos: é a tolerância do divisor (19,397 medido contra
  19,357 nominal). O offset do canal, de 3,49 mV no pino, passa do limite do datasheet (±0,75 mV); a suspeita é a ligação do
  divisor. Os dois se corrigem com a calibração da captura.
- **A frequência tem −43,3 ppm**, e o [T4](bench-results.md#t4-taxa-de-amostragem-real) tinha medido −43,2 ppm com um tom de
  10 kHz, por outra conta. É o relógio da placa somado ao do gerador.

## O que falta

| Medida | O que precisa |
|---|---|
| A faixa de ±10,24 V, a de produção | repetir os tons nela (`./coletar.sh calibrar`) |
| O THD e os harmônicos | a mesma tensão no SH-Analyzer e num analisador de qualidade de energia |
| As bandas de 2 a 150 kHz | um ruído ou um conjunto de tons de nível conhecido, ou um analisador com as mesmas bandas |
| A incerteza do Fluke 289 e do relógio do gerador | os manuais deles: entram no JSON, e o En sai sozinho |
| A incerteza do perfil da sonda | o campo `incerteza_estimada_pct` do perfil ([como](uncertainty.md#como-informar-a-incerteza-da-sonda)) |
| Os dados abertos | as capturas destas tabelas num repositório com DOI (CIE-11) |

## Como refazer, e como acrescentar um caso

Os casos estão em [`validation-cases.json`](validation-cases.json): a captura, o canal, o que medir (`media`, `rms`,
`frequencia` ou `tom`), o valor da referência e os limites de erro do manual dela (em fração, em dB ou na unidade). O comando
mede tudo e troca as tabelas deste arquivo:

```bash
uv run scripts/adc_tool.py validar docs/validation-cases.json --dados ~/Documents/sh-analyzer-data --saida docs/validation-report.md
```

A exatidão do gerador é a do [datasheet da série SDG1000X](https://int.siglent.com/u_file/download/25_04_27/SDG1000X_DataSheet_EN01I.pdf).
