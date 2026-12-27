<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/banner-logo-spectrum-dark.svg">
    <img src="docs/images/banner-logo-spectrum-light.svg" alt="SH-Analyzer: analisador de supraharmônicos" width="100%">
  </picture>
</p>

<p align="center">
  <a href="https://github.com/Canela-san/SH-Analyzer/actions/workflows/ci.yml"><img src="https://github.com/Canela-san/SH-Analyzer/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="https://github.com/Canela-san/SH-Analyzer/releases/latest"><img src="https://img.shields.io/github/v/release/Canela-san/SH-Analyzer?label=release" alt="Última release"></a>
  <img src="https://img.shields.io/badge/python-3.13%20%7C%203.14-3776AB?logo=python&logoColor=white" alt="Python 3.13 e 3.14">
  <img src="https://img.shields.io/badge/BeagleBone%20Black-PRU%20%2B%20ARM-E35A20" alt="BeagleBone Black: PRU e ARM">
  <a href="LICENSE"><img src="https://img.shields.io/badge/licen%C3%A7a-PolyForm%20Noncommercial-blue" alt="Licença PolyForm Noncommercial 1.0.0"></a>
</p>

<p align="center">
  Um projeto de hardware e software embarcado de alto desempenho para a identificação e análise de supraharmônicos em redes e cargas elétricas, utilizando uma PCB customizada e o microcomputador industrial BeagleBone.
</p>

<p align="center">
  <a href="https://canela-san.github.io/SH-Analyzer/"><b>Site</b></a> ·
  <a href="#-início-rápido"><b>Início rápido</b></a> ·
  <a href="https://canela-san.github.io/SH-Analyzer/manual/"><b>Manual</b></a> ·
  <a href="docs/user-guide.md"><b>Guia de uso</b></a> ·
  <a href="docs/lab-procedure.md"><b>Roteiro de laboratório</b></a> ·
  <a href="#-medido-em-bancada"><b>Resultados</b></a> ·
  <a href="#-contexto-acadêmico"><b>Como citar</b></a>
</p>

## 📖 Por que supraharmônicos

Inversores fotovoltaicos, carregadores de carro elétrico, lâmpadas LED e fontes chaveadas injetam na rede perturbações de **2 a 150 kHz**: os **supraharmônicos**. Elas aquecem capacitores, geram ruído audível e atrapalham a comunicação pela rede elétrica, numa faixa que os analisadores de qualidade de energia convencionais mal enxergam.

O SH-Analyzer mede essa faixa do sensor ao espectro, com o hardware e o software abertos:

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/cadeia-dark.svg">
    <img src="docs/images/readme/cadeia-light.svg" alt="A cadeia do sinal: a rede com os supraharmônicos, os sensores de tensão e corrente e o ADC ADS8688 na PCB própria, a PRU (tempo real, 400 kS/s) e o ARM (um .bin com CRC-32) na BeagleBone Black, e o aplicativo SH-Analyzer no seu computador" width="100%">
  </picture>
</p>

A PRU, o microcontrolador de tempo real da BeagleBone, amostra o ADC com o tempo exato; o Linux só grava. Cada captura sai num `.bin` que se descreve sozinho (a taxa, os canais, as sondas e a integridade, protegidos por CRC-32), e a análise acontece depois, no computador. Os detalhes estão na [referência técnica](docs/project-context.md).

## 🖥️ O aplicativo

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/readme/aplicativo-escuro.webp">
    <img src="docs/images/readme/aplicativo-claro.webp" alt="O SH-Analyzer com a captura de exemplo: em cima, três ciclos da rede de 60 Hz com a ondulação dos supraharmônicos; embaixo, o espectro de Welch com os picos em 16, 40 e 72 kHz" width="100%">
  </picture>
  <br>
  <sub>A captura de exemplo que vem com o aplicativo: a rede de 60 Hz e os supraharmônicos de 16, 40 e 72 kHz, no tempo e no espectro.</sub>
</p>

* 🔬 **Análise:** o espectro (FFT e Welch), os harmônicos da IEC 61000-4-7, as bandas de 2 a 150 kHz, os eventos e a qualidade de energia, com as anotações no próprio gráfico.
* 📐 **Figuras para artigo, slide ou banner:** a página montada com o mouse (gráficos, textos, formas, balões e imagens, com guias de alinhamento), conferida antes de exportar e gravada em PDF, SVG ou pgfplots.
* 📡 **Aquisição:** a placa conectada, a captura ao vivo e a manutenção da BeagleBone, sem a linha de comando.
* 🔁 **Reprodutível:** cada figura pode sair num pacote com os dados e o programa que a refaz.

O [guia do aplicativo](docs/gui-guide.md) mostra tudo, vista a vista (e está dentro dele: o "?" de cada painel e o F1).

## 📏 Medido em bancada

Um supraharmônico de 25 kHz, 40 dB abaixo de um 60 Hz de 16 Vpp, a 400 kS/s. O filtro interno do ADC o mostra 6,9 dB abaixo do real; corrigido pela resposta medida da cadeia, ele volta ao nível do gerador, a 0,03 dB:

<p align="center">
  <img src="docs/images/supraharmonic-spectrum.svg" alt="Espectro de 20 Hz a 200 kHz: o 60 Hz em 0 dBc e um tom de 25 kHz em −40 dBc; a curva corrigida pelo perfil devolve o tom ao nível nominal, e o piso de ruído sobe com a correção acima de 20 kHz" width="800">
</p>

| Medida | Resultado |
|---|---|
| **Taxa** | 400 kS/s, com 0 amostras atrasadas em ~140 milhões de quadros |
| **Ruído** (entrada em curto) | 62 µV RMS na faixa de ±2,56 V, o do datasheet |
| **Resposta da cadeia** | magnitude e fase até 178 kHz, conferidas por senoides a ±0,05 dB |
| **Mais fraco medido** | um tom de 9 kHz a −70 dBc do 60 Hz |
| **Diafonia** | −95,5 dB entre canais |

Os números completos, com a data e os dados de cada um, estão nos [resultados de bancada](docs/bench-results.md); o andamento, teste a teste, no [estado da campanha](docs/lab-procedure.md#estado-da-campanha).

## 🚀 Início rápido

**Ubuntu, Pop!_OS e Debian** (Ubuntu 22.04 ou mais novo, Debian 12 ou mais novo):

```bash
sudo wget -qO /usr/share/keyrings/sh-analyzer.gpg https://canela-san.github.io/SH-Analyzer/sh-analyzer.gpg
sudo wget -qO /etc/apt/sources.list.d/sh-analyzer.sources https://canela-san.github.io/SH-Analyzer/sh-analyzer.sources
sudo apt update && sudo apt install sh-analyzer
```

**Windows 10 e 11:** o instalador `sh-analyzer-…-windows-x64.exe` está na [última release](https://github.com/Canela-san/SH-Analyzer/releases/latest). Ele ainda não é assinado: se o Windows avisar, clique em **Mais informações → Executar assim mesmo**.

**Fedora, Arch, openSUSE e outras distribuições Linux:** o `sh-analyzer-…-linux-x86_64.AppImage` da [última release](https://github.com/Canela-san/SH-Analyzer/releases/latest) roda sem instalar: marque-o como executável (nas propriedades do arquivo, ou `chmod +x`) e abra com dois cliques.

**macOS** (12 ou mais novo): o `.dmg` da [última release](https://github.com/Canela-san/SH-Analyzer/releases/latest) (`macos-arm64` nos Macs com Apple Silicon, `macos-x86_64` nos com Intel); abra e arraste o SH-Analyzer para Aplicativos. Ele não é notarizado pela Apple: na primeira vez, vá em **Ajustes do Sistema → Privacidade e Segurança → Abrir Mesmo Assim** (no macOS 14 e anteriores, clique com o botão direito no aplicativo → **Abrir**).

As versões novas chegam sozinhas (pelo Atualizador de Programas no Linux, pelo próprio aplicativo no Windows e no AppImage); no macOS, o aplicativo avisa e abre a página da versão nova. Para capturar e analisar pela **linha de comando**, comece pelo [guia de uso](docs/user-guide.md#preparar-a-beaglebone).

## 📚 Documentação

| Documento | O que tem |
|---|---|
| 🌐 [Manual na internet](https://canela-san.github.io/SH-Analyzer/manual/) | tudo o que está abaixo, com busca, e cinco receitas prontas em Python |
| 🖥️ [Guia do aplicativo](docs/gui-guide.md) | a interface, vista a vista |
| 🧰 [Guia de uso](docs/user-guide.md) | a placa, a captura, a linha de comando e a calibração das sondas |
| 🧪 [Roteiro de laboratório](docs/lab-procedure.md) | os testes de bancada, T0 a T11 |
| 📏 [Resultados de bancada](docs/bench-results.md) | os números medidos, para citar |
| ✅ [Relatório de validação](docs/validation-report.md) | o quanto os números batem com uma referência |
| ± [Incerteza de medida](docs/uncertainty.md) | de onde vem o ± de cada número, e como ele foi conferido |
| 🏗️ [Arquitetura do software](docs/software-architecture.md) | os módulos, os testes e a CI, para quem vai mexer no código |
| 📘 [Referência técnica](docs/project-context.md) | o firmware, a análise e os limites conhecidos |
| 🧾 [O formato SHAN](docs/shan-format.md) | o `.bin` campo a campo, com o Kaitai e os vetores de teste, para ler sem o aplicativo |

## 🤝 Contribuindo

Nenhum teste precisa de hardware. A CI do GitHub roda o mesmo script que você roda na sua máquina:

```bash
scripts/ci.sh rapido      # antes de cada commit
scripts/ci.sh             # tudo o que a CI roda
```

Comece pelo [CONTRIBUTING](CONTRIBUTING.md) e pela [arquitetura do software](docs/software-architecture.md). O que mudou em cada versão está no [CHANGELOG](CHANGELOG.md).

## 🎓 Contexto acadêmico

Resultado prático de uma pesquisa de Iniciação Científica no curso de Engenharia de Controle e Automação da **Unicamp**, vinculada ao projeto "Sistema de identificação da presença de supraharmônicos em redes e cargas elétricas", com apoio da **FAPESP** (processo 2025/22891-1).

* **Orientação:** Prof. Dr. José Antenor Pomilio.
* **Coorientação:** Dr. Mateus Pinheiro Dias.

Um agradecimento especial a ambos pela orientação contínua, pela excelência técnica e pelo suporte ao longo de toda a pesquisa.

**Como citar:** o botão "Cite this repository", na lateral da página, gera a referência em APA e BibTeX a partir do [`CITATION.cff`](CITATION.cff).

## 📄 Licença

[PolyForm Noncommercial 1.0.0](LICENSE): livre para uso pessoal, pesquisa e ensino, inclusive em universidades e institutos de pesquisa. O autor mantém os direitos sobre o projeto, e o **uso comercial** pede uma licença paga: [como obter](docs/commercial-use.md).
