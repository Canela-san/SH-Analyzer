---
description: Os termos técnicos que o manual do SH-Analyzer usa, em ordem alfabética.
---

# O glossário

Os termos que o manual usa. Em qualquer página, um termo sublinhado com pontos mostra a definição ao passar o mouse
sobre ele.

ADC
:   O conversor analógico-digital: transforma a tensão de cada canal em números. Na placa atual, o ADS8688.

aliasing
:   O rebatimento: um sinal acima da frequência de Nyquist aparece numa frequência falsa, mais baixa. Um tom de 13 kHz
    amostrado a 20 kS/s aparece em 7 kHz (a demonstração do [modo didático](guia/didatico.md) mostra).

AppImage
:   Um aplicativo Linux inteiro num arquivo só, que roda sem instalar.

BeagleBone
:   O computador de placa única da captura: a PRU dele amostra o ADC, e o Linux grava as capturas.

CRC-32
:   Uma soma de conferência de 32 bits: se algum byte do arquivo mudar, ela deixa de bater, e o aplicativo avisa.

CSV
:   Texto com os valores separados por vírgulas, que qualquer planilha abre.

dBc
:   O nível em decibéis em relação à portadora; aqui, em relação à fundamental da rede (o 60 Hz).

ENBW
:   A largura de banda equivalente de ruído de uma janela: quanto ruído cada ponto do espectro junta.

ENOB
:   O número efetivo de bits: quantos bits teria um ADC ideal com o mesmo SINAD que foi medido.

espectrograma
:   O espectro ao longo do tempo: cada coluna é o espectro de um trecho curto, e a cor é o nível. Veja
    [o espectrograma](guia/espectrograma.md).

FFT
:   A transformada rápida de Fourier: leva um trecho do sinal do tempo para a frequência.

flat-top
:   A janela de topo plano: lê a amplitude de um tom com o menor erro, mesmo entre dois pontos do espectro, em troca de
    uma resolução pior.

Hann
:   A janela de Hann: atenua as pontas de cada trecho para reduzir o vazamento. É a mais usada nos espectros.

HDF5
:   Um formato de arquivo científico para dados grandes. O `adc_tool` grava as capturas nele, e o aplicativo também o
    abre.

IEC 61000-4-7
:   A norma da IEC dos instrumentos de medição de harmônicos e inter-harmônicos, com a faixa de 2 a 9 kHz no anexo B.

IEC 61000-4-30
:   A norma da IEC dos métodos de medição da qualidade de energia.

kS/s
:   Mil amostras por segundo: 400 kS/s são 400 000 amostras a cada segundo.

multitaper
:   O espectro de Thomson: a média de várias janelas ortogonais sobre o mesmo trecho, com menos ruído sem perder tanta
    resolução quanto o Welch.

Nyquist
:   A frequência de Nyquist, a metade da taxa de amostragem de um canal: a maior que a captura representa sem aliasing.

pgfplots
:   O pacote do LaTeX que desenha gráficos: a figura exportada nele fica com a letra do texto do artigo.

PRU
:   A unidade de tempo real da BeagleBone: um processador à parte que amostra o ADC com o tempo exato, sem depender do
    Linux.

RMS
:   O valor eficaz: a raiz quadrada da média dos quadrados do sinal.

SHAN
:   O formato das capturas `.bin` do projeto: um cabeçalho que descreve a captura (a taxa, os canais, as sondas) e as
    amostras, protegidos por CRC-32. Veja [o formato SHAN](formato.md).

SINAD
:   A razão entre o sinal e tudo o mais que a captura tem (o ruído e a distorção), em decibéis.

supraharmônicos
:   As perturbações de 2 a 150 kHz na tensão e na corrente da rede elétrica, injetadas por inversores, carregadores,
    lâmpadas LED e fontes chaveadas.

THD
:   A distorção harmônica total: o valor eficaz dos harmônicos dividido pelo da fundamental.

vazamento
:   O vazamento espectral: a energia de um tom que não cai exatamente sobre um ponto do espectro se espalha pelos
    vizinhos. A janela escolhida controla o quanto.

Welch
:   O método de Welch: o espectro médio de muitos trechos curtos e sobrepostos, com menos ruído em troca de menos
    resolução.

zpaq
:   O compressor sem perdas que guarda as capturas em pacotes `.zpaq.tar`, bem menores que os `.bin`.
