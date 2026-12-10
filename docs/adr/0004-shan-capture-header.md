# 0004 — O cabeçalho "SHAN" em cada captura

- **Data:** 14/09/2026 (a versão 1); a versão 9 desde 11/11/2026 · **Estado:** aceita

**Contexto.** Uma captura sem metadados depende do caderno de quem a fez: a taxa, os canais, a faixa do ADC, a
sonda e o ganho se perdem, e a análise pode sair errada sem aviso.

**Decisão.** Todo `.bin` do `ler_adc` começa com um cabeçalho binário de tamanho fixo, com o número mágico `SHAN`
e a versão do formato: 1024 bytes até a versão 8 e 4096 desde a 9, que traz o CRC-32 das amostras, o sinal de cada
canal e o ganho declarado. A versão só sobe; cada campo novo vai para um lugar que estava livre, e os antigos não mudam
de lugar. O C (`firmware/modulos/cabecalho.h`) e o Python (`supraharmonicos/cabecalho.py`) têm os mesmos nomes, e o
`tests/firmware/test_contrato_firmware.py` confere os dois.

**Consequências.**
- A análise lê qualquer versão, e um arquivo sem o mágico ainda abre (pedindo a taxa e os canais).
- Mudar o cabeçalho é mexer nos dois lados e no teste do contrato; a EST-05 do plano mestre propõe guiá-lo por uma
  tabela.
- A captura carrega a própria prova: o CRC confere a cópia, e os contadores de integridade dizem se faltou amostra.
