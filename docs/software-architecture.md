# SH-Analyzer — arquitetura do software de pós-processamento

Guia para quem vai **modificar** o código Python do projeto. Cobre: onde cada coisa mora, as regras que mantêm a estrutura saudável, como rodar e escrever testes, e receitas para as mudanças mais comuns. O firmware (C/Assembly da BeagleBone) está fora do escopo — ver `docs/project-context.md`.

> Regra de ouro do projeto (instrução do repositório): o código deve ser otimizado para desempenho, para suportar altas taxas de amostragem sem sobrecarregar o hardware nem corromper os dados medidos. Veja a seção [Desempenho](#6-desempenho-regras-para-quem-mexe-no-caminho-quente).

---

## 1. Visão geral em 30 segundos

```
firmware/ler_adc  ──grava──▶  captura.bin  (cabeçalho "SHAN" de 4096 B + amostras uint16 intercaladas)
                                   │
firmware/coletar.sh sonda ──▶ capturas/<sonda>/calibracao_*.bin   (os outros modos: CAL_*, ALS_*, RUIDO_*, TETO_*, T7*_)
                                   │
scripts/gerar_perfil_sonda.py ──▶ scripts/sondas/<id>.json   (perfil de resposta em frequência da sonda)
                                   │
scripts/adc_tool.py captura.bin  ──▶ gráfico / espectro (FFT, Welch, picos, bandas) / .csv / .h5
scripts/medir_captura.py captura.bin ──▶ números para o relatório (ruído, THD, SINAD, ENOB, SFDR, continuidade, jitter, diafonia) / .csv
scripts/compactar_amostras.py pasta/ ──▶ pasta_<data>.zpaq.tar  (arquivamento sem perdas, conferido pelo SHA-256)
```

Todo o código Python vive no **pacote `src/supraharmonicos/`**. Os quatro arquivos `scripts/adc_tool.py`, `scripts/gerar_perfil_sonda.py`, `scripts/medir_captura.py` e `scripts/compactar_amostras.py` são **entradas finas** (menos de 45 linhas, com a `src/` no caminho): só chamam `main()` do pacote. Eles mantêm o bloco PEP 723 (`# /// script`), então `uv run scripts/adc_tool.py ...` continua funcionando sem instalar nada.

Três ideias organizam tudo:

1. **Camadas sem ciclos.** Cada módulo só importa módulos de camada inferior (tabela na seção 3; imposto por `tests/test_arquitetura.py`).
2. **Biblioteca não fala com o usuário nem encerra o programa.** Erros viram exceções (`ErroSHAN`); mensagens viram `logging`. Só a "borda" (`cli_*.py`) imprime e escolhe o código de saída.
3. **Dados grandes nunca são materializados à toa.** `.bin` é lido por `numpy.memmap`; conversão e exportação trabalham em blocos.

### 1.1 Os diagramas

De fora para dentro, nos níveis do modelo C4. O GitHub e o site desenham.

**O contexto:** quem usa e com o que o sistema fala.

```mermaid
flowchart LR
    pesquisador(["Quem mede"])
    rede[["A rede elétrica e as cargas"]]
    sondas["Sensores de tensão e de corrente<br/>(LEM LV 20-P, SRS)"]
    subgraph sistema["SH-Analyzer"]
        placa["A placa<br/>(BeagleBone Black + ADS8688)"]
        app["O aplicativo e a linha de comando<br/>(o computador)"]
    end
    fora["Outros programas<br/>(MATLAB, LaTeX, LabVIEW, Python)"]
    github["GitHub<br/>(as versões novas e as issues)"]
    rede --> sondas --> placa -- "SSH, pelo USB ou pela rede" --> app
    pesquisador --> app
    app -- "CSV, HDF5, MAT, COMTRADE, figuras" --> fora
    github -. "só a conferência da versão" .-> app
```

**Os contêineres:** o que roda em cada lado.

```mermaid
flowchart TB
    subgraph bbb["BeagleBone Black (Linux, ARM)"]
        pru["PRU0: spi_core.asm<br/>lê o ADC no ciclo exato"]
        ler["ler_adc (C)<br/>configura, grava o .bin, mede a integridade"]
        agente["shan_agente.py<br/>só a biblioteca padrão; responde em JSON"]
        pru -- "dois buffers na DDR" --> ler
        agente -- "estado, arquivos, diagnóstico" --- ler
    end
    subgraph pc["O computador"]
        gui["sh_analyzer_gui (PySide6)<br/>as áreas Análise, Figuras e Aquisição"]
        cli["scripts/*.py<br/>a linha de comando"]
        placa["sh_placa<br/>a conexão, a captura e o simulador, sem Qt"]
        motor["supraharmonicos<br/>o motor: NumPy e SciPy, sem Qt e sem rede"]
        gui --> placa
        gui -- "só pela api" --> motor
        cli --> motor
        placa -- "o cabeçalho e a conferência" --> motor
    end
    agente <-- "SSH" --> placa
    ler -- "a captura, bloco a bloco" --> placa
```

**Os componentes da interface:** quem chama quem (`tests/test_arquitetura.py` cobra a ordem).

```mermaid
flowchart TB
    janela["janela.py e partes_da_janela/<br/>as ações, os painéis, a paleta"]
    areas["areas/<br/>analise, figuras, aquisicao"]
    componentes["componentes/<br/>botões, campos, toasts, console"]
    graficos["graficos/<br/>o traço por pirâmide, os eixos, as anotações"]
    servicos["servicos/<br/>as tarefas, os caches, a placa"]
    modelo["modelo/<br/>o projeto e os comandos do desfazer"]
    dados["dados/<br/>sem Qt: as receitas, as contas, os arquivos"]
    tema["tema/<br/>as cores, os ícones, o movimento"]
    api["supraharmonicos.api"]
    janela --> areas --> componentes --> tema
    areas --> graficos --> tema
    areas --> servicos --> dados
    janela --> modelo --> dados
    areas --> modelo
    dados --> api
```

**O ARM, a PRU e o ADC:** como uma amostra vira um byte no arquivo. O ARM não participa do instante de nenhuma amostra.

```mermaid
sequenceDiagram
    participant ARM as ARM (ler_adc)
    participant RAM as Memória da PRU (shared_control)
    participant PRU as PRU0 (spi_core.asm)
    participant ADC as ADS8688
    participant DDR as DDR (buffers 0 e 1)
    ARM->>RAM: a taxa, os canais, as faixas e os endereços
    ARM->>RAM: config_ready = 1
    PRU->>ADC: a configuração, pelo SPI
    loop cada amostra, no ciclo exato da grade
        PRU->>ADC: CS baixo, 32 clocks
        ADC-->>PRU: 16 bits
        PRU->>DDR: o código, no buffer ativo
    end
    PRU->>RAM: buffer_0_ready = 1 (e passa para o outro)
    ARM->>DDR: copia o buffer 0
    ARM->>RAM: buffer_0_ready = 0
    Note over ARM: as estatísticas, o CRC e a gravação
    Note over PRU,RAM: se o buffer seguinte ainda está pronto, a PRU conta um buffer sobrescrito e não espera
```

---

## 2. Mapa do repositório

```
firmware/                 C/Assembly (ARM + PRU) — fora deste guia — e o coletar.sh (bash; os modos em coleta/)
                          e o agente da placa (agente/shan_agente.py: Python só com a biblioteca padrão, responde em JSON)
                          (coleta interativa de calibração de sonda, bash puro)
src/                      os três pacotes (até a v1.4.2, em scripts/)
  supraharmonicos/        ← TODA a lógica Python (seção 3)
  sh_placa/               a BeagleBone vista do computador, sem Qt: o cliente do agente, o diagnóstico, o simulador
  sh_analyzer_gui/        a interface gráfica (PySide6): chama o supraharmonicos, nunca o contrário
                          (docs/gui-plan.md); recursos/ leva uma cópia do ícone da marca
scripts/
  adc_tool.py             entrada fina: CLI de análise/conversão/exportação
  gerar_perfil_sonda.py   entrada fina: CLI do gerador de perfis de sonda
  medir_captura.py        entrada fina: CLI das métricas de captura (para o relatório)
  compactar_amostras.py   entrada fina: arquivar/restaurar capturas sem perdas (pacote .zpaq.tar)
  sondas/*.json           perfis de sonda gerados (dados, não código); a pasta nasce no 1º perfil
  benchmarks/             as medidas que decidiram o motor de gráficos da interface (docs/gui-plan.md, seção 6.2)
  ci.sh                   o que a CI roda, igual na sua máquina (seção 7.1)
tests/                    pytest, uma pasta por pacote (seção 7)
report/gerar_figuras.py   figuras do relatório/artigo (estilo único, PDF vetorial + macros siunitx);
                          importa o pacote, mas não faz parte dele (receita na seção 8)
report/figures/           saída do script acima (gerada, fora do git)
report/gerar_marca.py     a marca em SVG (banner do README, logo, ícone do aplicativo), gravada em docs/images/;
                          só biblioteca padrão, saída determinística (os SVGs são commitados)
docs/                     documentação (este arquivo, shan-format.md, o formato do .bin, user-guide.md, lab-procedure.md, project-context.md...)
                          e referências (datasheets/, fapesp/, images/); os mockups da interface em gui-mockups/
manual/                   o manual (montar.py, com o MkDocs: os dez capítulos em CAPITULOS), as páginas próprias dele (paginas/: o
                          início, a instalação, o glossário, os comandos gerados por comandos.py), a capa do manual inteiro
                          (capa.html: o print_page/ e o PDF) e o executor das receitas (executar.py)
site/                     a página do projeto, na raiz do Pages (montar.py: o modelo, a versão, os números do README e o espectro do topo)
                          e a prévia social (previa_social.py: docs/images/social-preview.png, a og:image e o Social preview)
examples/                 a receita do lote, a extensão de exemplo e as receitas do site (recipes/), rodadas pela CI
empacotamento/            a receita do PyInstaller do aplicativo (sh-analyzer-gui.spec, entrada.py; docs/gui-plan.md, 15)
hardware/DAQ_Module/      projeto da PCB (Altium)
.github/workflows/ci.yml  testes automáticos no GitHub (seção 7.1)
pyproject.toml            dependências, configuração de pytest e ruff
.gitattributes            fim de linha LF e binários marcados; .editorconfig: o mesmo estilo em qualquer editor
CITATION.cff              como citar o projeto
```

**Convenção de nomes.** Pastas e documentos: inglês, minúsculas, palavras separadas por hífen, sem espaço nem acento
(`docs/lab-procedure.md`, `docs/images/`). Código (módulos, funções, comandos, opções de linha de comando) e o texto
dos documentos: português sem acento nos identificadores, como no resto do projeto. Trocar o idioma do código
quebraria todos os comandos do roteiro, os scripts já instalados na BeagleBone e os nomes gravados nos perfis.

**Dados fora do repositório.** Capturas, `resultados.csv` e pacotes `.zpaq.tar` ficam numa pasta própria (no
computador do projeto, `~/Documents/sh-analyzer-data`, variável `DADOS`; ver `docs/user-guide.md`). O `.gitignore`
ainda recusa `*.bin` e `*.zpaq.tar`, mas só para que nada seja versionado por engano: dentro do repositório, um
`git clean -xfd` apagaria os dados.

**Por que `supraharmonicos`?** O nome do pacote é o que se escreve em `import`, então precisa ser um identificador Python (sem hífen) e não deve repetir o nome do repositório (`SH-Analyzer/`), para não haver duas coisas com o mesmo nome em níveis diferentes. Ele é o assunto do projeto, não o nome dele. Se um dia for trocado, o rename é mecânico: renomear a pasta, trocar o nome em `pyproject.toml` (`include`), nos testes e no `NOME_RAIZ` de `registro.py`. Um `grep -rn nome_antigo .` (fora de `firmware/`) acha o resto; os testes acusam qualquer import esquecido, mas `include` do `pyproject.toml` só aparece ao instalar o pacote.

---

## 3. Módulos de `src/supraharmonicos/`

Camada = quem pode importar quem (um módulo só importa camadas **menores**).

| Camada | Módulo | Responsabilidade | Símbolos principais |
|:--:|---|---|---|
| 0 | `erros` | Hierarquia de exceções | `ErroSHAN`, `ErroUso` |
| 0 | `constantes` | Constantes compartilhadas (inclusive as que espelham o firmware) | `FORMATOS_NUMPY`, `GRANDEZA_*`, `ADS8688_MAX_CANAIS`, defaults de Welch/filtro |
| 0 | `registro` | Liga o `logging` ao console no formato histórico (stdout/stderr) | `configurar_logging_cli` |
| 0 | `formato_shan` | A tabela do cabeçalho SHAN (EST-05): cada campo com o nome da struct do `ler_adc.c`, o tipo do `struct`, a contagem, a versão em que entrou e o rótulo; dela saem o formato de cada versão, a leitura e a escrita | `Campo`, `LEIAUTES`, `EXTENSAO_V9`, `RESERVA_V9`, `ler`, `escrever`, `leiaute` |
| 0 | `sinal_em_blocos` | O sinal longo que nunca está inteiro na memória (DES-02): faz as vezes da matriz, e `sinal[a:b]` lê só aquele pedaço, já em volts, com a sonda e os filtros aplicados com a margem de cada um. O Welch, o espectrograma, as bandas e os cruzamentos o percorrem como a uma matriz | `SinalEmBlocos`, `na_memoria_ou_em_blocos`, `margem_do_filtro` |
| 0 | `decimacao` | A redução da taxa: o FIR antialias (plano até 80 % da nova metade, 100 dB de rejeição dela em diante) e uma amostra a cada N, em blocos e em várias threads | `reduzir_em_blocos`, `filtro_antialias`, `faixa_util_hz` |
| 0 | `trechos_ruins` | A conta de intervalos dos trechos marcados como ruins: juntar, cortar e saber quais janelas tocam num deles | `juntar`, `dentro`, `fora`, `sem`, `tocam` |
| 1 | `cabecalho` | Lê/valida o cabeçalho "SHAN" v1 a v9 (4096 bytes desde a v9: as amostras começam em `CabecalhoArquivo.tamanho_cabecalho`; a extensão da v9 traz o CRC-32 das amostras, `conferir_crc_das_amostras`, o ganho declarado e o sinal de cada canal) (magic, CRC-32, campos, faixa do ADC por canal, contadores de integridade, versão do firmware, taxa medida pelo ARM, a grade de tempo publicada pela PRU, o modo do SPI e as divergências; na v8, o sistema, a placa, o relógio e o disco da BeagleBone; consistência); a taxa que a PRU gera (`frequencia_pru_hz` = clock ÷ ticks) | `ler_cabecalho`, `CabecalhoArquivo`, `conferir_consistencia_cabecalho`, `reescrever_campos` |
| 1 | `amostras` | Lê `.bin` (memmap) e `.csv`; código → volts; acha o transitório de uma troca de faixa no começo de um canal | `carregar_amostras_bin`, `converter_para_tensao`, `selecionar_intervalo`, `detectar_transitorio_inicial` |
| 1 | `canais` | Listas de canais/calibração, desintercalação, offsets, `--faixa` por canal | `analisar_lista_canais`, `desintercalar`, `resolver_faixas`, `resolver_offsets_por_canal` |
| 1 | `filtros` | Butterworth SOS, fase zero | `aplicar_filtro_digital`, `validar_corte_filtro` |
| 1 | `fundamental` | Fundamental da rede: cruzamentos por zero (base da `--fft` e das janelas sincronizadas), corte em ciclos inteiros, refino parabólico | `cruzamentos_da_fundamental`, `recortar_ciclos_inteiros`, `refinar_pico_parabolico` |
| 1 | `sonda` | Perfil de sonda (JSON), interpolação PCHIP, correção em frequência, idade do perfil | `PerfilSonda`, `carregar_perfil_sonda`, `resolver_perfil_canal`, `aplicar_correcao_sonda`, `conferir_idade_perfil` |
| 1 | `plotagem` | Gráficos (único módulo que importa `matplotlib` no topo) | `plotar_multicanal` |
| 1 | `referencia` | O que foi injetado numa calibração: amplitude com unidade e tipo (`500mVpp`), frequência e o marcador `ref: f=.. amp=..` dos metadados | `analisar_amplitude`, `pico_fisico`, `extrair_referencia`, `formatar_referencia` |
| 1 | `harmonicos` | Tabela de harmônicos sobre ciclos inteiros: componente e grupo (IEC 61000-4-7), % da fundamental, fase no referencial seno, THD/THDG (só numpy) | `calcular_harmonicos`, `TabelaHarmonicos` |
| 1 | `tons` | Os tons de uma faixa sem o erro dos bins (CIE-04): a DFT interpolada, o Goertzel, o ESPRIT e o MUSIC, e o ajuste do RMS e da fase de todos juntos | `dft_interpolada`, `goertzel`, `esprit`, `music`, `ajustar_tons` |
| 1 | `bandas_iec` | Bandas de 200 Hz em janelas sem lacunas (IEC 61000-4-7, anexo B): 200 ms fixos ou, como extra, 10/12 ciclos sincronizados (as janelas vêm de quem chama); série no tempo, estatísticas (RMS, máximo, P95, mínimo) e, como extra, a agregação de 3 s/10 min da IEC 61000-4-30 (só numpy) | `calcular_bandas_iec`, `BandasIEC`, `janelas_dos_cruzamentos`, `agregar_iec` |
| 1 | `fase_quadrada` | A resposta da cadeia (magnitude E fase) por uma captura de onda quadrada: harmônicos ímpares, `arg Xₙ − n·arg X₁` (independe do instante da captura e de um atraso puro), duty pelo 2º harmônico, aliasing previsto e descartado, ajuste do 2ª ordem com um polo real opcional (conjunto, só magnitude, só fase; o erro da fase da fundamental, o INL, sai por captura), a costura das capturas e a grade combinada; com a entrada medida (o osciloscópio), cada harmônico dividido pelo da entrada, sem supor a quadrada ideal (o duty e a borda do gerador saem da conta) | `medir_quadrada`, `RespostaQuadrada`, `dividir_pela_entrada`, `desvio_da_quadrada_ideal`, `ajustar_segunda_ordem`, `fase_absoluta`, `fase_do_modelo`, `costurar`, `combinar_em_grade` |
| 1 | `osciloscopio` | Forma de onda do osciloscópio (`.m`/`.mat`/`.csv`) e medida da senoide por mínimos quadrados | `ler_forma_de_onda`, `medir_senoide`, `localizar_arquivo_osciloscopio` |
| 1 | `perfil_complexo` | Respostas complexas lidas de arquivo: um perfil de sonda com `fase_rad` e a impedância de um shunt (o CSV do `medir_shunt.py`), interpoladas em log f | `ler_perfil_complexo`, `PerfilComplexo`, `ler_shunt`, `resistencia_pura` |
| 2 | `espectro` | Janelas, FFT única, Welch, espectrograma, bandas, picos | `calcular_espectro`, `calcular_espectro_welch`, `calcular_espectrograma`, `agrupar_em_bandas`, `encontrar_picos_espectro` |
| 2 | `exportacao` | Resultados da análise em CSV + JSON de metadados (`--exportar`) e em `.mat` do MATLAB/Octave (`--exportar-mat`; scipy.io só ao usar) | `exportar_csv`, `exportar_mat` |
| 2 | `conversao` | `.bin` ↔ `.csv` em blocos | `converter_arquivo` |
| 2 | `hdf5` | `.bin` → `.h5` em blocos (`h5py` importado só ao usar) | `exportar_hdf5` |
| 3 | `incerteza` | A incerteza de medida (CIE-02): o orçamento do GUM de cada grandeza (a média, o RMS, o pico, a frequência, um tom, uma banda) com os limites do ADS8688, a janela e a sonda, e o Monte Carlo do Suplemento 1 ([`uncertainty.md`](uncertainty.md)) | `CadeiaDeMedida`, `Orcamento`, `Componente`, `ADS8688`, `monte_carlo` |
| 3 | `recorte` | Um trecho da captura numa captura nova, sem perda (DAD-01): os códigos copiados em blocos, o cabeçalho refeito (a contagem, o CRC, o sinal de cada canal) com a origem e o trecho na zona da edição, e a releitura que confere; o que não tem cabeçalho sai em `.h5`; também só com alguns canais, ou com a taxa reduzida (DAD-02) | `recortar_bin`, `recortar_hdf5`, `Edicao`, `Reducao`, `juntar_edicoes` |
| 3 | `importacao` | Os dados de fora (osciloscópio, CSV genérico, WAV, COMTRADE) lidos e gravados num `.h5` que abre como captura, com a taxa e a calibração exatas; a escrita em COMTRADE 1999 | `ler`, `previa_do_csv`, `ler_csv`, `gravar_como_captura`, `gravar_comtrade` |
| 1 | `interoperabilidade` | O Parquet (pyarrow) e o TDMS (npTDMS), opcionais: a leitura e a escrita em blocos, com a taxa, as unidades e a proveniência nos metadados; sem a biblioteca, o erro diz como instalá-la | `gravar_parquet`, `ler_parquet`, `gravar_tdms`, `ler_tdms`, `disponivel` |
| 2 | `metricas_captura` | Métricas de uma captura, sem I/O: estatística, ruído, tom, THD/SINAD/SNR/ENOB/SFDR, continuidade, salto nas trocas de buffer, diafonia/atraso (FFT única, janela Kaiser β = 14) | `analisar_espectro`, `verificar_continuidade`, `comparar_trocas_de_buffer`, `calcular_acoplamento`, `calcular_basicas` |
| 2 | `compactacao` | Pacote `.zpaq.tar` sem perdas: formato (tar + manifesto JSON + peças zpaq/xz independentes), desentrelaçamento reversível dos canais, compressores em paralelo (cabe na RAM livre), verificação por SHA-256, extração segura | `compactar`, `Pacote`, `descobrir_entradas`, `Desentrelacamento`, `remover_originais` |
| 2 | `saida_continua` | A captura que chega pela saída contínua do `ler_adc` (`-o - --progresso-json`), gravada num arquivo do computador: as linhas de progresso (`Acompanhamento`) e o fechamento (`fechar`): o cabeçalho final no lugar do provisório; na queda, os blocos inteiros, o CRC e o sinal de cada canal medidos aqui, os contadores e o tempo das linhas de progresso e a marca `fim_pelo_computador` na reserva da v9 (sem rede e sem Qt: quem recebe é o `sh_placa`) | `fechar`, `Fechamento`, `Acompanhamento`, `CapturaVazia` |
| 2 | `conferencia` | O "Conferir antes" da captura: uma captura curta medida com as regras do `coletar.sh conferir` (a integridade do cabeçalho; em cada canal o nível, o offset, o ruído em LSB, a frequência pelas subidas com histerese, a saturação, o canal parado e a menor faixa que comporta o pico com 15 % de folga, ou a maior no canal saturado, como a `faixa_automatica` do `comum.sh`; o que o cabeçalho diz do sistema), sobre a captura inteira (1 s desde a v1.1.5; sem rede e sem Qt: quem captura é o `sh_placa`) | `conferir_captura`, `Conferencia`, `NivelDoCanal`, `faixa_para_o_pico` |
| 2 | `contexto` | "O que esta captura é": cabeçalho + canais + calibração + grandeza/sonda por canal, resolvidos uma vez (`resolver_contexto(args)` é o adaptador da CLI; `resolver_contexto_explicito` recebe cada flag como parâmetro); a correção de cada canal pelo perfil da sua sonda (usada pelo `adc_tool`, pelo `medir_captura` e, via `perfil_para_correcao`, pela `api`) | `ContextoCaptura`, `resolver_contexto`, `aplicar_correcao_sondas` |
| 2 | `razao_quadrada` | A razão H_a/H_b por harmônico entre dois canais capturados juntos (a mesma onda nos dois): média coerente por blocos, o atraso entre os canais da varredura descontado, a fase absoluta sem modelo nem fase mínima; a subtração da diafonia; acima da Nyquist de dois canais, a razão de duas capturas separadas de um canal (cada harmônico girado pela própria fundamental), ancorada na captura de dois canais da mesma quadrada | `medir_razao`, `RazaoQuadrada`, `subtrair_diafonia`, `pontos_da_razao`, `medir_razao_separada`, `ancorar_na_dupla` |
| 2 | `ancora_perfil` | A âncora num perfil com fase absoluta (do método de um canal, ou da razão de outra sessão): K e o atraso pela sobreposição, o relato do resíduo e o perfil combinado | `ajustar_a_ancora`, `curva_ancorada`, `pontos_combinados`, `relatar_ancora` |
| 3 | `aliasing` | Imagens de aliasing por duas capturas em taxas diferentes: onde uma entrada aparece em cada taxa (`dobrar`), as entradas que explicam um pico, o pareamento dos picos das duas (amplitude que bate primeiro, a entrada mais baixa depois) e as posições que duas taxas não separam | `dobrar`, `entradas_possiveis`, `picos_do_sinal`, `parear`, `entradas_ambiguas`, `Componente` |
| 3 | `modos` | Os 3 modos do `adc_tool` (plotagem, conversão, HDF5); a plotagem é um pipeline de etapas pequenas (espectros, harmônicos, bandas IEC, espectrograma, exportação, gráficos) | `executar_plotagem`, `executar_conversao`, `executar_exportacao_hdf5`, `montar_metadados` |
| 3 | `calibracao_sonda` | Medir tons de calibração (Welch localiza, FFT única mede), ganho vs o que foi injetado (amplitude conhecida, osciloscópio, shunt), agregar repetições, resumir a resposta do conjunto | `medir_tom`, `processar_captura`, `agregar_por_frequencia`, `resumir_resposta` |
| 4 | `campanhas` | A estatística de dias ou semanas de capturas (CIE-06): as bandas IEC em intervalos do relógio, os percentis, a curva de duração e o mapa hora × banda | `SomadorDaCampanha`, `Campanha` |
| 4 | `cristas` | Seguir uma emissão que muda de frequência (CIE-05): o caminho mais forte de uma faixa do espectrograma, por programação dinâmica, e a gravação dele como captura (a frequência e o nível no tempo) | `seguir`, `gravar`, `Crista` |
| 4 | `sinteticos` | Os sinais sintéticos (CIE-07): a rede, os harmônicos, os tons (com AM e varredura), as bandas de ruído e os eventos, com as mesmas amostras em qualquer trecho; o conversor (ruído, saturação e 16 bits) e a gravação num `.h5` que abre como captura | `SinalSintetico`, `Conversor`, `CanalSintetico`, `gravar`, `MODELOS` |
| 1 | `estatisticas` | As estatísticas e o histograma de um sinal, em blocos (os momentos combináveis de Chan, os percentis exatos até 32 M amostras); dos códigos do ADC, a contagem exata. |
| 1 | `disparo` | Os ciclos sobrepostos no disparo, como num osciloscópio: o gatilho com histerese e tempo morto, a persistência e o ciclo médio. |
| 1 | `expressao` | A expressão com os canais (`c0 * c1`, `integral(x)`): a gramática fechada, sem `eval`, e a avaliação em blocos | `compilar`, `validar_simbolo`, `ContaCompilada` |
| 2 | `qualidade` | Os índices da IEC 61000-4-30 em janelas sincronizadas de 10/12 ciclos (a frequência, o RMS, o THD, os fatores, os supraharmônicos), os agregados e as estatísticas. |
| 2 | `potencia` | A potência pela IEEE 1459-2010 e o XY de dois sinais. |
| 2 | `transferencia` | A função de transferência H₁ entre dois sinais, a coerência e os intervalos de confiança. |
| 3 | `eventos` | Os afundamentos, as elevações, as interrupções, os picos de supraharmônicos, a saturação e os saltos, em ordem de tempo. |
| 3 | `bancada` | As métricas do `medir_captura` sobre um sinal, numa chamada só. |
| 5 | `api` (um pacote: `api/_abertura.py`, `api/_espectro.py`...; o `__all__` é o que é público) | A fachada sem `argparse` para a interface gráfica (e notebooks): abrir uma captura com as regras do `adc_tool` sem flags, os canais como visões do memmap, a conversão para a unidade física, o perfil de cada canal (sem aplicar) e os avisos do motor como dados. Diferença deliberada da CLI: um perfil que falta vira `problema_sonda` no canal em vez de erro | `abrir_captura`, `abrir_ao_vivo` (o `.parcial` de uma captura em curso: o cabeçalho provisório e os blocos inteiros), `sinal_do_canal`, `Captura`, `CanalDaCaptura`, `capturar_avisos` |
| 4 | `escrita_perfil` | Monta o JSON do perfil, grava com segurança (`.tmp` → validação → `.bak` → troca), gráfico de diagnóstico e o diagrama de Bode das quadradas | `montar_perfil_json`, `gravar_perfil_validado`, `gerar_grafico_bode` |
| 4 | `cli_adc_tool` | **Borda**: flags do `adc_tool` e `main()` | `montar_parser`, `main` |
| 4 | `cli_aliasing` | **Borda**: `adc_tool.py aliasing`: lê as duas capturas (a taxa do cabeçalho, o sinal em V no pino), acha os picos, pareia, imprime a tabela e as posições ambíguas, grava o CSV | `montar_parser`, `main` |
| 4 | `cli_info` | **Borda**: `adc_tool.py info`, o resumo de cada captura e as estatísticas por canal em blocos (só numpy) | `montar_parser`, `main` |
| 5 | `cli_lote` | **Borda**: `adc_tool.py lote receita.toml`, as análises de uma receita sobre muitas capturas, em CSV e JSON (`api/_receita.py`) | `montar_parser`, `main` |
| 4 | `cli_compactar` | **Borda**: comandos `compactar`/`extrair`/`listar`/`verificar` e a interface (`rich`: tabelas, barras com estimativa de tempo, confirmações) | `montar_parser`, `main`, `Painel` |
| 4 | `cli_medir_captura` | **Borda**: flags do `medir_captura`, saída em texto e CSV (`COLUNAS_CSV`) | `montar_parser`, `main`, `medir_arquivo` |
| 5 | `cli_gerar_perfil` | **Borda**: flags do gerador e `main()`; `--reter` (hold-out) e `--comparar-com` (outro perfil) | `montar_parser`, `main`, `executar_geracao`, `relatar_erros` |
| 5 | `analise_razao` | O modo de dois canais do `medir_fase.py` (`--canal-referencia`): lê os dois canais, mede a razão, subtrai a diafonia, compara as taxas, os pares de `--separadas` (um canal de cada vez, ancorados na captura de dois canais da mesma quadrada), a resposta absoluta pelo perfil de referência e o shunt, a emenda num perfil de outra sessão (`--ancora`), o CSV, o gráfico e o perfil com a razão | `executar_razao`, `montar_perfil_da_razao` |
| 5 | `cli_medir_shunt` | **Borda**: `medir_shunt.py`, Z(f) de um resistor pelo osciloscópio (tensão e corrente na mesma captura), R + jωL e o CSV do `--shunt` | `montar_parser`, `main`, `ajustar_r_l` |
| 6 | `validacao` | A validação contra uma referência (CIE-12): os casos com o valor esperado e os limites da referência, medidos pelas contas do aplicativo, e o erro normalizado En | `Caso`, `Grupo`, `Resultado`, `ler_casos`, `medir`, `tabela` |
| 6 | `cli_medir_fase` | **Borda**: `medir_fase.py`: lê as capturas de quadrada, mede em passadas (o modelo de partida, o ajustado, o piso das variantes, o polo), com `--entrada`, mede as formas de onda da entrada (modelo plano, sem aliasing previsto), casa cada captura com a sua (a f₁ e o nome `ref_<entrada>`) e divide; escolhe o polo real a mais pelo BIC (`--polo`), ajusta, confere a coerência, grava o CSV, o Bode e o perfil com a fase (`fase_rad` por ponto); `--ancora` (K e o atraso por um perfil absoluto), `--passa-alta` (a conferência do TC) e, com `--canal-referencia`, o modo de dois canais (`analise_razao`) | `montar_parser`, `main`, `montar_perfil_com_fase` |
| 7 | `cli_validar` | **Borda**: `adc_tool.py validar`: mede os casos de um JSON e põe as tabelas no relatório, entre as duas marcas | `montar_parser`, `main`, `gravar` |
| 8 | `cli_principal` | **Porta de entrada** do `adc_tool.py`: escolhe o subcomando (`analisar`, `info`, `medir`, `perfil`, `compactar`) e importa a CLI dele só nessa hora; sem subcomando, a análise. Único módulo que pode importar as outras CLIs | `main`, `SUBCOMANDOS` |

### Pipeline do modo de plotagem (`modos.executar_plotagem`)

Cada etapa é uma função pequena e testável; **a ordem importa**:

```
_resolver_frequencia → _validar_parametros → _avisar_combinacoes_arriscadas
→ _carregar_sinal (memmap → volts por canal)
→ aplicar_correcao_sondas   ← ANTES de tudo que é espectral
→ _aplicar_filtros_usuario   (Butterworth opcional)
→ _resumir_dados → _analisar_fft (+ harmônicos) / _analisar_welch
→ _analisar_bandas_iec / _analisar_espectrograma
→ _exportar (CSV/JSON/MAT, com montar_metadados)
→ plotagem.plotar_multicanal (+ plotar_espectrogramas, plotar_bandas_iec), se houver onde desenhar
```

Os resultados de cada etapa vão para um dicionário `resultados` (por canal: `fft`, `welch`, `*_bandas`, `harmonicos`, `bandas_iec`, `espectrograma`, mais os `picos`), que a exportação grava e os gráficos desenham. A exportação vem antes do gráfico: os arquivos ficam prontos mesmo que a janela do gráfico fique aberta.

A correção de sonda vem antes do filtro e do espectro para que nenhuma dessas etapas precise saber que existe uma sonda. Ela corrige só a **magnitude** (não a fase): serve para espectro/picos, **não** para potência ou impedância entre canais (`docs/probe-profile-audit.md`, §4.1).

### Hierarquia de resolução de parâmetros

Para canais, calibração, grandeza e sonda vale sempre: **flag explícita na CLI > cabeçalho da captura (v2 em diante) > padrão histórico** (tensão, sem sonda, `--faixa 20.48`, a faixa de reset do ADC). A faixa de entrada do ADC de cada canal vem do cabeçalho (v3 em diante; `canais.resolver_faixas`). Quem implementa isso é `contexto.resolver_contexto` (não espalhe esse `if` em outros lugares).

---

## 4. Convenções (leia antes do primeiro PR)

### 4.1 Erros: `ErroSHAN`, nunca `SystemExit`

```python
from .erros import ErroSHAN, ErroUso

raise ErroSHAN(f"arquivo '{caminho}' não encontrado.")  # SEM o prefixo "Erro: "
raise ErroUso("-o/--saida é obrigatório junto com -c/--converter.")  # combinação inválida de flags
```

* A mensagem é o texto final em português, com contexto (caminho, nome da flag, valor recebido). **Sem** `"Erro: "` na frente — a CLI coloca.
* `ErroSHAN` → a CLI imprime `Erro: <mensagem>` no stderr e sai com **código 1**.
* `ErroUso` (subclasse) → a CLI chama `parser.error(...)`: mostra o *usage* e sai com **código 2**.
* Bug de verdade (exceção inesperada) **não** é capturado: aparece com traceback. Só capture o que você sabe explicar ao usuário.
* Para reaproveitar uma exceção como aviso: `log.warning(f"pulando '{nome}' -- {e}")` (por isso a mensagem não tem prefixo).

### 4.2 Saída: `logging`, nunca `print`

```python
import logging

log = logging.getLogger(__name__)

log.info("Arquivo: ...")  # progresso/resultado → stdout, sem prefixo
log.warning("--welch sem filtro")  # aviso → stderr, o handler põe "Aviso: " na frente
```

* Não escreva `"Aviso: "` na mensagem.
* Só `cli_*.main` chama `registro.configurar_logging_cli()`. Usado como biblioteca (notebook, teste), o pacote fica **silencioso** até você configurar o `logging` como quiser.
* Testes capturam avisos com `caplog` (ver `tests/motor/test_sonda.py`).

### 4.3 Dependências pesadas: importadas só quando usadas

Cada comando carrega só o que usa. Antes desta regra, `adc_tool.py --help` levava 2,5 s, quase tudo para importar o SciPy; hoje leva 0,4 s, e o `info`, a conversão, o HDF5 e a análise sem espectro não carregam nem o SciPy nem o matplotlib. `tests/motor/test_analise_pesquisa.py` confere isso num processo limpo, comando a comando.

* **SciPy:** nunca no topo de um módulo (`tests/test_arquitetura.py` confere). Cada função importa a parte que usa, na primeira linha que precisa dela: `from scipy.signal import butter, sosfiltfilt  # sob demanda`. O Python guarda o módulo depois da primeira importação, então chamar a função de novo não custa nada.
* `matplotlib`: só em `plotagem.py` (topo) e dentro de `escrita_perfil.gerar_grafico` (para `--plot`). `modos` importa `plotagem` **dentro** de `executar_plotagem`, e só quando vai desenhar (há `-o` ou uma tela, e não há `--sem-grafico`).
* As CLIs: `cli_principal` importa a de cada subcomando dentro de uma função, só quando ele é pedido.
* `h5py`: só dentro das funções do `hdf5` (a exportação, a leitura e a gravação dos dados importados).
* `rich` (interface do `compactar_amostras`): só em `cli_compactar`. O formato e a verificação (`compactacao`) não dependem dele.
* Dependências novas: declare em **dois** lugares — `pyproject.toml` e o bloco PEP 723 de cada script que a usa (`tests/test_dependencias.py` falha se faltar no bloco algo que o script importa ao carregar, ou se as versões divergirem).

### 4.4 Constantes que o firmware também tem

`ADS8688_MAX_CANAIS`, `GRANDEZA_*`, tamanho/versão/layout do cabeçalho existem em C **e** em Python, sem arquivo compartilhado. `tests/firmware/test_contrato_firmware.py` lê o C do `ler_adc` (e o `memoria_pru.h`) e confere valores e o **layout campo a campo** da `struct cabecalho_arquivo_campos` contra `cabecalho._FORMATO_CABECALHO_V2`. Mudou o cabeçalho de um lado → o teste falha até o outro acompanhar.

### 4.5 Estilo

* Nomes, comentários e mensagens em **português**; comentários explicam o *porquê* (física, formato, armadilha), não o *quê*.
* `ruff format .` (o `scripts/ci.sh formatar`) e `ruff check .` limpo (regras `E W F I UP B T20`; `T20` proíbe `print`).
  Uma versão nova do `ruff` no `uv.lock` pode mudar o formato: o PR das dependências do mês sai vermelho, e o `formatar`
  resolve. O commit que aplicou o formato em tudo está no `.git-blame-ignore-revs`.

### 4.6 O C do `ler_adc`

O `firmware/ler_adc.c` só tem o `main`, que escolhe o comando. O resto são módulos em `firmware/modulos/`, cada um com o
seu `.h`, compilado sozinho; um módulo só inclui os das camadas de baixo e os da mesma, sem ciclos:

| Camada | Módulo | O que tem |
|---|---|---|
| base | `constantes.h`, `terminal`, `execucao` | os limites e os códigos de saída; as mensagens, as cores e a linha de progresso; os sinais e o relógio |
| dados | `cabecalho`, `estatistica`, `espectro` | as structs do `.bin` e o CRC-32; o mínimo, o máximo e a média de cada canal; a FFT do `verificar` |
| placa | `sistema`, `trava`, `pru`, `saida` | o que a placa diz de si; uma captura por vez; o remoteproc, os pinos, a DDR e o `/dev/mem`; a saída contínua |
| captura | `parsing`, `gravacao`, `relatorio`, `captura` | a linha de comando; a fila e a thread que grava; o que se imprime; a captura, passo a passo |
| comandos | `verificar`, `resumo` | os dois subcomandos |

* **Um módulo novo** entra na lista `MODULOS` do `firmware/Makefile` (um teste confere). A lista é escrita, e não um
  `*.c`, porque o envio não apaga nada na placa: um arquivo de outra versão que ficou lá não pode ser compilado.
* **A velocidade:** o `-flto` deixa o gcc embutir uma função de um módulo no outro, como no arquivo único de antes.
* **Na placa, `_FILE_OFFSET_BITS=64`** vem da linha de comando para todos os módulos: com um de fora, a mesma struct
  teria dois tamanhos no programa.
* **O clangd** lê o `compile_flags.txt` e o `.clangd` da raiz (cada arquivo inclui o que usa, e só isso), e o
  `clang-tidy` da CI, o `.clang-tidy`. Os três ficam na raiz porque tudo o que está em `firmware/` vai para a placa.
* **Os testes em C** (`tests/firmware/c/teste_*.c`) são programas com asserts simples (`conferir.h`), compilados com os
  sanitizers pelo `test_modulos_do_ler_adc.py`. Os alvos dos fuzzers (`fuzz_*.c`) estão na mesma pasta; as sementes, em
  `tests/apoio/sementes_do_ler_adc.py`. Um harness em Python é ligado aos módulos pelo `tests/apoio/compilar_ler_adc.py`.

---

## 5. Ambiente

| Quero… | Comando |
|---|---|
| Rodar uma ferramenta sem instalar nada | `uv run scripts/adc_tool.py captura.bin --welch ...` (usa o bloco PEP 723), ou direto `./scripts/adc_tool.py ...` (o shebang `#!/usr/bin/env -S uv run --script` chama o uv) |
| Ambiente de desenvolvimento | `uv sync --extra dev` **ou** `pip install -e ".[dev]"` |
| Usar o pacote em um notebook | `pip install -e .` e `from supraharmonicos.espectro import calcular_espectro_welch` |
| Backend gráfico interativo (`plt.show()`) | extra `gui` (`PySide6`, também a base da interface gráfica); para salvar PNG (`-o`) não precisa |

O `.gitignore` do repositório já ignora `.venv/`, `__pycache__/`, `.pytest_cache/`, `.ruff_cache/` e `*.egg-info/`. O `uv.lock` é versionado desde a v1.1.5: são as versões exatas que a CI testa, que os instaladores levam, que o SBOM lista e que o `pip-audit` confere. O `pyproject.toml` continua só com os limites mínimos, e o workflow mensal das dependências (`.github/workflows/dependencias.yml`) roda o `uv lock --upgrade` e abre um PR com a CI inteira. Até a v1.1.4 o `uv.lock` era ignorado, e a CI resolvia as versões mais recentes a cada execução; com o SBOM e a auditoria, as versões tinham de ser as mesmas da construção até a release.

Atenção: a pasta padrão de perfis (`sondas.SONDAS_DIR_PADRAO`) é a `scripts/sondas/` do repositório (no aplicativo instalado, a `sondas/` ao lado dos pacotes) — vale para o repositório e para instalação editável (`-e`). Fora disso, use `--sondas-dir`.

---

## 6. Desempenho: regras para quem mexe no caminho quente

O caminho quente é tudo que toca **todas** as amostras de uma captura (dezenas de milhões em capturas longas a centenas de kS/s).

1. **Nada de laço Python por amostra.** Use operações vetorizadas do numpy/scipy.
2. **Não materialize a captura inteira.** `.bin` entra por `numpy.memmap` (`amostras.carregar_amostras_bin`); conversão e HDF5 processam em blocos de `--tamanho-chunk` amostras (memória ~constante).
3. **Prefira *views* a cópias.** `desintercalar` usa `reshape(-1, n_canais)` (view; funciona em memmap).
4. **FFT em tamanho "rápido".** `scipy.fft.next_fast_len` (a correção de sonda usa isso: com N primo grande a FFT cai no algoritmo de Bluestein, ~8× mais lenta).
5. **Welch em lotes** (`TAMANHO_LOTE_WELCH_PADRAO` segmentos por vez via `sliding_window_view`): equilíbrio entre FFT vetorizada e memória.
6. **Importações caras sob demanda** (matplotlib, h5py) — veja 4.3.
7. **Meça antes de "otimizar".** Antes/depois com uma captura grande (ex.: 20 s × 2 canais a 400 kS/s = 16 MB) e `time`/`resource.getrusage`. A refatoração que criou este pacote foi medida assim: tempo de plotagem equivalente (mesma mediana dentro do ruído), e conversão/HDF5/`--help` **mais rápidos** (≈20–27 %) e com ≈ 33 MB a menos de RAM, só por não importar matplotlib quando não é preciso.

---

## 7. Testes

```bash
uv run --extra dev pytest                 # tudo: 1128 testes (~3 min)
uv run --extra dev pytest -m "not e2e"    # rápido: 934 testes (~1 min) — use no dia a dia
uv run --extra dev pytest -m e2e          # só ponta a ponta: 194 testes (a maior parte do tempo)
uv run --extra dev pytest -n0 tests/motor/test_dsp.py::TestFiltros   # um teste só, sem paralelismo (pdb/breakpoint)
uv run --extra dev pytest --cov=src/supraharmonicos --cov-report=term-missing   # cobertura do motor (~90 %)
scripts/ci.sh cobertura                   # a do motor, da interface e do sh_placa ([tool.coverage] do pyproject.toml)
uv run --extra dev ruff check .
```

Os testes ficam numa **pasta por pacote** (EST-09 do `docs/master-plan.md`):

| Pasta | O que testa |
|---|---|
| `tests/motor/` | o `supraharmonicos` (a biblioteca e as CLIs) |
| `tests/placa/` | o `sh_placa` e o agente (`firmware/agente/`) |
| `tests/dados/` | os `dados/` da interface, sem o Qt (o projeto, a figura, a cadeia, os espectros) |
| `tests/gui/` | a interface, com o Qt e sem tela; sem o PySide6, nada daqui é coletado (`tests/conftest.py`) |
| `tests/firmware/` | o `ler_adc` no computador (e os testes em C dele, em `c/`), o assembly da PRU, o contrato C ↔ Python e os scripts de coleta |
| `tests/e2e/` | o perfil de sonda de ponta a ponta |
| `tests/apoio/` | o que os testes importam: as capturas sintéticas, a PRU e o `ler_adc` falsos, o servidor SSH, os diálogos falsos, o mouse, o que os testes com o Qt precisam em volta de cada um (`qt_dos_testes.py`) e os tipos que o pyright confere: o dataset, o grupo e o atributo do HDF5 (`hdf5_dos_testes.py`) e o widget de uma vista (`vistas_dos_testes.py`) |
| `tests/` (a raiz) | o repositório inteiro: a arquitetura, as dependências, o empacotamento, a marca, as figuras do relatório e os benchmarks |

As pastas estão no `pythonpath` do pytest (`pyproject.toml`): um teste importa um falso pelo nome (`from capturas_sinteticas import escrever_bin`), e por isso dois arquivos não podem ter o mesmo nome. Um teste novo da interface que não precisa do Qt vai em `tests/dados/`: ele roda também no job sem o Qt.

A suíte roda **em paralelo** (`pytest-xdist`, `-n auto --dist worksteal` em `pyproject.toml`): um processo por núcleo; o tempo cai de ~6 min para ~1 min 15 s (i7 de 4 núcleos/8 threads; ~1 min 40 s antes de o SciPy passar a ser importado sob demanda, porque cada processo o carregava na largada). Por isso cada teste precisa ser independente: nada de estado em arquivo fora do `tmp_path`, nem de ordem entre testes. Para onde vai o tempo que sobra:

* **Coleta** (~6 s por processo): os módulos de teste importam o pacote, e `import scipy.signal` sozinho custa ~2 s (a SciPy recente puxa `scipy.stats` e a camada de "array API").
* **`test_coletar_sonda.py`** (102 testes de ~1 s cada, em série): o script bash de verdade, um `ler_adc` falso por captura (~0,35 s de Python + numpy) e a conferência rápida de cada captura, em awk (~0,7 s no PC).
* **`e2e/test_perfil_sonda_e2e.py`**: só o perfil base e a correção principal passam pelas entradas reais via subprocess (cada um paga ~1–3 s de importações); os outros casos chamam `main()` no mesmo processo, com capturas e pastas de calibração menores onde a precisão do perfil não é o que se testa.

Quando acrescentar um teste: prefira `main([...])` no mesmo processo (fixture `cli`) a subprocess, e capturas curtas (`--fim`, `dur_s`) quando o que se confere é um aviso ou um erro. Ruído sintético sempre com semente (`np.random.default_rng(semente)`); o `ler_adc` falso usa o nome da pasta do teste e o número da rodada (`SIM_SEMENTE`).

| Arquivo | O que garante |
|---|---|
| `test_registro_e_erros.py` | formato stdout/stderr do logging; hierarquia de erros |
| `test_cabecalho.py` | cabeçalho v1 a v6, CRC, magic, faixa do ADC por canal, contadores de integridade, versão do firmware e taxa medida, a grade de tempo (folga, atraso, protocolo), conferência de consistência; nos limites (QLD-05): a faixa fora da lista, os atrasos de uma edição, os avisos do total e dos bytes, o CRC em blocos de 16 MiB com o andamento, o tamanho plausível da v9 e o CRC refeito só do cabeçalho |
| `test_canais_e_amostras.py` | listas de canais/calibração, desintercalação, código→volts, leitura de `.bin`/`.csv` |
| `test_sinteticos.py` | o gerador de sinais (CIE-07): cada componente com o valor pedido, as mesmas amostras em qualquer trecho, o conversor, a gravação e a receita de volta |
| `test_sonda.py` | validação do JSON (NaN, ids inseguros, faixa), interpolação, avisos, correção restaura amplitude |
| `test_campanhas.py` | a estatística de uma campanha (CIE-06): uma semana sintética com os percentis, a curva de duração e o mapa por hora conhecidos, os intervalos do relógio, as taxas diferentes e os trechos ruins |
| `test_cristas.py` | a crista do espectrograma (CIE-05): uma varredura e uma frequência modulada conhecidas, uma emissão vizinha mais forte, as falhas, o ruído sozinho e a captura gravada |
| `test_tons.py` | os tons (CIE-04): cada método contra frequências, níveis e fases conhecidos, os tons mais próximos que 1/T, o falso alarme e o multitaper e o zoom do espectro |
| `test_dsp.py` | filtros, fundamental, janelas, FFT/Welch, bandas, picos (com sinais de amplitude conhecida) |
| `test_fundamental.py` | a fundamental nos limites (QLD-05): o pico parabólico, a busca com os dois extremos, a estimativa de um sinal longo por pedaços, os cruzamentos da borda refeitos com o período do miolo, as duas passadas em blocos iguais à do sinal inteiro, o limiar de 60 dB e o recorte em ciclos inteiros |
| `test_espectro.py` | o espectro nos limites (QLD-05): os graus de liberdade do Welch contra Percival e Walden, as bandas (início, fim], o vértice do pico refinado, o Nyquist que não dobra (zoom e multitaper), o espectrograma de uma coluna igual ao Welch, o lote de segmentos ruins pulado, o multitaper em lotes igual ao de uma vez |
| `test_harmonicos.py` | a tabela de harmônicos nos limites (QLD-05): os grupos da IEC 61000-4-7 com os bins da borda pela metade, o THDG e o THDS, a fase de um harmônico par, o bin de Nyquist só quando existe e o subgrupo de ±5 Hz em 50 e em 60 Hz |
| `test_bandas_iec.py` | as bandas da IEC 61000-4-7 nos limites (QLD-05): as bordas (b − 100, b + 100], o Nyquist de uma janela par e o último bin de uma ímpar, o `freq_max` nos dois caminhos, as janelas sincronizadas (o tempo, os comprimentos, os limites válidos e os inválidos, os lotes) e os 10 min exatos |
| `test_conversao.py` | round-trip `.bin`↔`.csv`, exportação HDF5 (dados e metadados); as linhas exatas de 1 e de vários canais, o trecho do `.csv` (as linhas em branco fora da conta), os avisos da coluna `canal` fora do ciclo e do `--fim` além do arquivo |
| `test_calibracao_sonda.py` | `medir_tom` (amplitude exata com o tom em qualquer posição do bin), resolução de canais, agregação, resumo da resposta, CLI do gerador (os quatro modos de referência: `amplitude` por metadados/constante, `osciloscopio`, `externa`, `shunt`) |
| `test_referencia.py` | amplitude com unidades (pp/pico/rms, prefixos, entradas ambíguas recusadas), frequência, `ref:` dos metadados (ida e volta, texto livre ao redor) |
| `test_osciloscopio.py` | leitor de `.m`/`.mat`/`.csv` (variáveis, matriz tempo×valor, escalares de taxa, erros que listam o que foi achado) e ajuste de senoide por mínimos quadrados (amplitude, frequência, DC, poucos ciclos) |
| `test_fase_quadrada.py` | a fase e a magnitude da cadeia por quadradas sintéticas (2ª ordem, atraso puro, 43 ppm, aliasing, ruído): erro de fase < 0,3° em 0,3 s, o atraso puro some, quadrada invertida dá o mesmo, duty estimado e corrigido, harmônicos perto de um nulo do duty e sob aliasing descartados, f0/Q pela fase sozinha, o polo real a mais achado pelo BIC (e o aviso sem ele), o erro da fase da fundamental fora do ajuste, da costura e do piso das variantes, a entrada medida (a borda do gerador e o duty saem; sem ela, a borda vira um polo da cadeia; as variantes casadas pelo nome; a captura sem entrada recusada; o registro com poucos períodos por bloco recusado), o aviso do canal de corrente, e a CLI (CSV, Bode, perfil com fase que carrega) |
| `test_razao_quadrada.py` | a razão de dois canais (sintéticos, o b 1/taxa total depois do a): a mesma cadeia dá 1 com o atraso descontado, H_a/H_b com qualquer entrada (borda, duty, o passa-alta do TC), a diafonia medida e subtraída; o `medir_fase.py --canal-referencia` (o perfil absoluto com a fase e a razão, só a razão, as recusas); o `medir_shunt.py` (R e L, e o CSV no `--shunt`); a âncora e o `--passa-alta` (o passa-alta não vira atraso; acima da âncora, a curva certa); as capturas separadas (a razão acima da Nyquist de dois canais, com a mudança de amplitude entre elas desfeita; o `--separadas` estende o perfil, `--ancora` o emenda noutro; as recusas) |
| `test_metricas_captura.py` | `medir_captura`: tom, ruído, THD/SINAD/ENOB/SFDR contra sinais de verdade conhecida, continuidade (amostra removida/duplicada), atraso fixo nas trocas de buffer (1, 2 e 8 canais), jitter de amostragem e degraus de tempo em ns (contra jitter e degraus injetados), transitório do começo, taxa da PRU × pedida, diafonia/atraso, CLI, CSV, correção de sonda e comparação com instrumento |
| `test_cli_adc_tool.py` | CLI no mesmo processo: códigos de saída 0/1/2, stdout×stderr, arquivos gerados (CSV conferido linha a linha); `--fft` em ciclos inteiros (f0 e harmônicos com amplitude exata); gráfico de eixo único (1 canal e `sobrepostos`); `--grandeza`/`--sonda-perfil` (formato, canal fora da captura) |
| `test_contrato_firmware.py` | C ↔ Python: constantes, layout do cabeçalho (v7, com o modo do SPI), a versão do firmware passada pelo `Makefile` e o nº de buffers igual ao que o `ler_adc` mapeia, códigos de faixa do ADC, offsets da memória compartilhada da PRU (inclusive os contadores, os atrasos de CS e a grade de tempo que o assembly lê/escreve em bloco), a versão do protocolo igual no C e no assembly e os atrasos padrão iguais no C e no assembly |
| `test_faixa_adc.py` | `--faixa` por canal: cabeçalho (v3+) > padrão, aviso se divergir, amplitude certa em cada faixa, perfil de sonda e `faixa_v_confiavel` |
| `test_pru_asm.py` (+ `pru_sim.py`) | lógica do `firmware/spi_core.asm` num mini-simulador de PRU: palavras enviadas na configuração (`AUTO_SEQ_EN`, `RANGE_SELn`, `AUTO_RST`), ordem, ciclos de SCLK, laço gravando na DDR, IMEM e alcance dos desvios; a **grade de tempo** das amostras em ciclos: desde 22/10/2026, **exata** (todo intervalo entre descidas do CS = o período, ao ciclo), na troca de buffer, no rebase do contador (que trava em 2³² e que uma escrita zera, como na BeagleBone), com latências de memória hipotéticas (`Latencias`: custo de LBBO/SBBO, ciclo da leitura do contador, atraso do zero) e escritas na DDR que demoram ao acaso; a folga publicada é a margem de verdade (com o período `folga` ciclos mais curto, nenhuma atrasada; 1 a menos, atrasadas); amostra atrasada volta à grade e os contadores de integridade (atrasadas, buffers sobrescritos, preâmbulo); atrasos de CS configuráveis com o padrão igual ao validado (transação de 1.165 ciclos); o **quadro de duração fixa** (o mesmo tempo para 0x0000 e 0xFFFF), o **SPI rápido** (bits de 13 ciclos, a palavra certa nas 3 fases de leitura, as divergências quando o caminho de volta do SDO, modelado em `ModeloADC.atraso_ciclos`, é longo ou curto demais, a grade exata a 400 kS/s), a troca de buffer espalhada (no máximo 1 acesso à RAM compartilhada por amostra, o rebase adiado numa amostra com evento) e as latências calibradas na placa (`LATENCIAS_PRU_REAL`: o simulador reproduz a folga do T7f e prevê a do firmware novo). Não substitui compilar com `clpru` nem testar no hardware |
| `test_modulos_do_ler_adc.py` | os módulos do `ler_adc` com o AddressSanitizer e o UndefinedBehaviorSanitizer: cada `.h` compila sozinho, a lista do Makefile é a da pasta, o `make arm` usa o `-flto`, os testes em C de `tests/firmware/c/` (a linha de comando, o cabeçalho, o sistema, a estatística e a FFT) e os alvos dos fuzzers com as sementes e 3 000 mudanças sorteadas de cada uma |
| `test_ler_adc_host.py` | partes do `ler_adc` chamadas no PC por um harness: a reserva da DDR no `/proc/iomem`, a frequência lida inteira, o teto da PRU contra o simulador (16 combinações de SPI e esperas de CS), os pinos da PRU num sysfs falso (reconfigurados depois de um reinício, já certos sem escrita, sem o pinmux só um aviso, modo recusado = erro) e iguais aos do `setup.sh`, o ADC mudo, o resumo final lido com os mesmos `sed` do `coletar.sh bancada`, a ajuda e os códigos de saída do binário |
| `test_ler_adc_captura.py` (+ `pru_falsa.py`) | **o `main` do `ler_adc` de ponta a ponta** (11/11/2026): o programa de verdade, compilado com os caminhos da placa trocados (os `#ifndef` dos módulos), contra um arquivo esparso no lugar do `/dev/mem` e uma thread que faz o papel da PRU (o aviso de "pronta", a configuração, a versão do protocolo, os buffers alternados, os contadores). Confere a configuração que chega à PRU, os blocos na ordem em que encheram, o cabeçalho v8 lido pelo `supraharmonicos.cabecalho`, os códigos de saída 1 (outro protocolo, PRU sem resposta, erro ao fechar em `/dev/full`), 3 (buffer sobrescrito, com o bloco misturado), 4 (ADC mudo) e 5 (Ctrl+C, kill e SIGHUP numa captura de blocos contados), o SIGHUP herdado como ignorado, a hora do cabeçalho (a de quando a PRU é solta), a taxa medida com um disco que demora (a saída num pipe lido devagar) e os contadores de integridade quando o disco trava no último bloco (os dos blocos gravados, e não os da troca seguinte da PRU). Desde 16/11/2026, a saída contínua (`-o -`): o fluxo remontado é o arquivo do `-o ARQUIVO` (as amostras byte a byte, o cabeçalho campo a campo), quem recebe e para no meio dá o código 6 com a PRU parada (fechando o pipe, ou sumindo sem fechar: 1 s sem andar no teste, e 2 s com o SIGINT), o Ctrl+C fecha o fluxo com o cabeçalho final, num terminal é recusado; e o `--progresso-json` (uma linha por bloco, os contadores do cabeçalho, o fim com o CRC das amostras) |
| `test_ler_adc_verificar.py` (+ `pru_falsa.py`) | o `ler_adc verificar` de ponta a ponta (13/11/2026): a PRU falsa entrega um sinal sintético na taxa configurada e é reiniciada a cada taxa; 0 com a rede limpa, 1 com um tom de 25 kHz (a frequência e o nível no relatório), a imagem de 270 kHz que não conta (e conta com uma taxa só), `--de`/`--limiar`, o canal e a faixa que chegam à PRU, a saturação e o ADC mudo como erro com o stdout vazio, os argumentos inválidos |
| `test_aliasing.py` | onde uma entrada aparece em cada taxa, as entradas possíveis e as ambíguas (360 kHz em 40 kHz com 400 e 320 kS/s), o pareamento (real, imagem nas duas, real em A e imagem acima da Nyquist de B, sem par, ambíguo, amplitude que bate primeiro) e a CLI de ponta a ponta com capturas sintéticas a 400 e 320 kS/s (CSV, aviso das ambíguas, mesma taxa recusada) |
| `test_arquitetura.py` | camadas sem ciclo; a área das Figuras importada sem carregar o Matplotlib e nenhuma parte do desenho das figuras (`dados/desenho/`) com mais de 400 linhas; as partes da janela (`sh_analyzer_gui/partes_da_janela/`, os mixins que a `JanelaPrincipal` compõe) sem importar umas às outras nem a janela; sem `print`/`SystemExit` em biblioteca, matplotlib/h5py confinados, entradas finas |
| `test_api.py` | a `supraharmonicos.api`: os mesmos canais, faixas, ganhos, offsets, volts e correção de sonda que o caminho da CLI (`resolver_contexto` + `aplicar_correcao_sondas`); os avisos como dados, com o logging restaurado; um perfil que falta não impede de abrir; erros como `ErroSHAN`; arquivo cortado no meio de um quadro; o cabeçalho para o HDF5 igual ao do `--export-hdf5`, do `.bin` e do `.h5` |
| `test_dependencias.py` | todo script com `if __name__ == "__main__"` (em `scripts/`, `relatorio/`, `tests/`, `firmware/`) roda com `uv run`: shebang do uv, permissão de execução, bloco PEP 723 com tudo o que ele importa ao carregar (seguindo o pacote e os módulos vizinhos) e versões iguais às do `pyproject.toml` |
| `test_coletar_sonda.py` (+ `ler_adc_falso.py`) | `firmware/coleta/sonda.sh` de ponta a ponta contra um `ler_adc` falso: plano de frequências, conferência de cada captura (saturação, nível, frequência, CRC, disco cheio), menu C/R/P/A, modos `retomar`/`refinar`/`adensar`/`refazer`/`resumo`, Ctrl+C, `--amplitude`/`--amplitude-por-ponto` (metadados `ref:` no `.bin`, manifesto, plano, menu interativo, perfil gerado sem flag), `--grandeza tensao` (cabeçalho, textos, coluna `tensao_rms_V`, 2 canais, plano antigo = corrente), e que as constantes do cabeçalho e a gramática de amplitude batem com o firmware e o Python. Marcado `e2e` (usa `bash`; é pulado fora do Linux) |
| `test_relatorio.py` | `report/gerar_figuras.py`: o ajuste do passa-baixa recupera K, f0 e Q conhecidos (com e sem pesos medidos) e vence os outros modelos pelo BIC; f−3dB, polos e incerteza no formato do siunitx; a figura e as macros são geradas (sem LaTeX, para rodar no CI); a figura do README sai em SVG, igual a cada execução; as figuras de 23/10 (`validacao_cadeia_senoides`, `espectro_supraharmonicos`) com capturas sintéticas na amplitude do modelo do T3f dão ~0 dB, diretas e dobradas, e as bandas laterais de uma AM de 80 %; sem as capturas, são puladas |
| `test_comunidade.py` | os arquivos de comunidade e os links deles, os modelos de issue e o `CHANGELOG.md` em dia com as novidades do aplicativo (`empacotamento/changelog.py`) e a foto do aplicativo no README com a versão atual (DOC-05) |
| `test_marca.py` | `report/gerar_marca.py`: os SVGs da marca commitados em `docs/images/` são byte a byte os que o script gera (nenhum editado à mão nem esquecido depois de mudar o desenho); XML válido com título e descrição; `--saida` grava os seis arquivos; a cópia do ícone em `src/sh_analyzer_gui/recursos/` é a de `docs/images/` |
| `test_interface.py` | a interface gráfica sem tela (pytest-qt, `QT_QPA_PLATFORM=offscreen` no `conftest.py`): a aplicação com o nome, a versão e o ícone desenhado em cada tamanho, e a janela principal. Pulado sem o extra `gui-dev`: roda no `scripts/ci.sh interface` |
| `test_gui_piramide.py` | a pirâmide mín/máx da interface (`sh_analyzer_gui/dados/piramide.py` e `cache.py`), sem Qt: cada nível igual à força bruta (1 a 100 003 amostras, `int16`/`uint16`/`float` com NaN, 1 a 8 canais intercalados, memmap de um `.bin`), progresso e cancelamento, o arquivo `.shpir` (atômico, em memmap, estragado = recusado) e o cache (reaproveita, refaz, limite de tamanho, chave pelo CRC) |
| `test_gui_consulta.py` | a consulta da janela visível (`dados/consulta.py`), sem Qt: janelas aleatórias em todos os zooms contra a força bruta (cada amostra numa coluna só, mín e máx exatos), os três regimes, as pontas, canais intercalados, NaN, a conversão afim |
| `test_gui_captura.py` | abrir um `.bin` para a interface (`dados/captura.py`), sem Qt: canais como visões do memmap, taxa por canal, volts iguais aos da CLI, chave do cache pelo CRC (v9) |
| `test_gui_traco_lod.py` | o item de gráfico `TracoLOD` (pytest-qt, sem tela): o portão G4 de fidelidade (os extremos de cada coluna de pixel pintados por inteiro, nada inventado, colunas nos pixels), os regimes, uma consulta por ciclo de eventos, a conversão afim, NaN, sinal constante. Pulado sem o extra `gui-dev` |
| `test_gui_envoltoria_de_ciclos.py` | a envoltória sem batimento (GRA-01): a captura inteira de uma senoide com a amplitude constante, o pico isolado que não se alarga, os buracos; os três jeitos de pintar as colunas (`graficos/colunas.py`) com os mesmos pixels, a cor inteira a 200 % e as colunas largas só enquanto a janela anda |
| `test_gui_pincel_do_traco.py`, `test_gui_aparencia_do_traco.py`, `test_aparencia_do_traco.py`, `test_aparencia_na_figura.py` | a aparência de cada traço (TRA-01 a 03): o modelo e o que vai para o projeto, a espessura certa em qualquer zoom, o tracejado que não corre no arrasto, o orçamento do quadro, o editor do inspetor, a barra na curva, a escolha de cor, e as figuras e os pacotes iguais à tela |
| `test_pontos_da_onda.py`, `test_ima.py`, `test_gui_ima.py`, `test_gui_rodape_do_ima.py` | o ímã (IMA-01 a 04): os zeros e os picos da fundamental contra um sinal de resposta conhecida, a escolha do ponto mais perto, os pontos dos desenhos, a chave do rodapé e as preferências |
| `test_angulo.py`, `test_gui_angulo.py`, `test_gui_medir_ciclos.py` | os passos de ângulo e o giro das formas (ANG-01), e C1 e C2 em N ciclos, com a frequência, a incerteza e a fase (CUR-01) |
| `test_gui_prototipo.py` | o protótipo `prototipos/navegar.py`: o sinal sintético em disco e a linha de comando |
| `test_gui_desempenho.py` | os portões de desempenho da interface (docs/gui-plan.md, 6.7): a pirâmide a ≥ 200 M amostras/s e a consulta em < 1 ms. Marcados `desempenho`: só rodam com `pytest --desempenho` |
| `test_tema.py` e `test_gui_tema.py` | o sistema de design da interface: os tokens iguais aos do CSS dos mockups, as cores dos traços nas contas de contraste e de daltonismo, a `QPalette` e o QSS de cada tema, a troca de tema sem reiniciar, as fontes embutidas (o manifesto, o registro e a escolha) |
| `test_gui_movimento.py` | o movimento (`tema/movimento.py`, MOV-01 e MOV-11 do plano mestre): sem animação tudo termina no mesmo passo, com ela o estado final é o pedido, a animação nova cancela a anterior, a página nova recebe o clique no primeiro quadro, a imagem da tela igual à do `grab()`, e nenhum `QGraphicsOpacityEffect` nem `QGraphicsDropShadowEffect` na janela (só o toast) |
| `test_gui_tour.py` | o tour do primeiro uso (UX-02): a jornada pelas cinco etapas a partir do guia, com o buraco do véu no alvo e o clique passando; o Esc pula; o véu parado não se redesenha |
| `test_gui_tela_inicial.py` | a tela inicial (VIS-10): a miniatura (`dados/miniatura.py`) em milésimos da faixa, recusada quando o arquivo do cache não serve, e nas cores do tema; do projeto salvo ao cartão, e do cartão ao projeto num clique ou no Enter; o "Novo projeto…" com o arquivo primeiro |
| `test_gui_elevacao.py` | a sombra do que flutua (`tema/elevacao.py`, VIS-09): as nove partes, o lugar e a ordem atrás do elevado, a de um popup na janela que ele cobre, e o clique que a atravessa |
| `test_gui_contrato_das_vistas.py` | o contrato comum das vistas (EST-02, `areas/analise/vista_base.py`): uma vista de cada tipo do registro, aberta pela janela, herda da `VistaBase` e tem o tipo, a barra, a seção da ajuda, as anotações (ou nenhuma), a imagem que se exporta, soltar e emitir a região; e nenhum módulo das vistas de tempo e de espectro passa de 600 linhas |
| `test_gui_tipos_de_vista.py` | o registro único dos tipos de vista (EST-03, `dados/tipos_de_vista.py`): um tipo novo registrado num lugar só aparece no menu das análises, abre a vista com a classe dele, desenha na figura pelo desenhista genérico e volta com o projeto salvo e aberto; o registro de um teste não vaza |
| `test_gui_dependencias.py` | as bibliotecas da placa que faltam neste Python (o código-fonte sem a parte `placa`): um aviso no painel de Avisos (erro quando falta o asyncssh ou o keyring) e um toast na partida, sem importar nada; conferir de novo não repete o aviso |
| `test_gui_visual.py` | os itens visuais da Onda 1 (VIS-03 a VIS-12): o chip do canal, a largura do painel do projeto, as listas das Figuras, o painel de baixo recolhido, a linha de informação numa linha e as barras numa linha com o "Mais" |
| `test_contra_a_verdade.py` e `test_gui_contra_a_verdade.py` | cada número contra um sinal de resposta conhecida (GAR-01): as mesmas grandezas em cada caminho do motor e, na tela, em cada tipo de vista que mostra um número; um tipo novo sem a sua linha falha |
| `test_gui_tela_de_notebook.py` (+ `apoio/textos_cortados.py`) | a janela em tela de notebook (GAR-02): em três larguras e nos dois idiomas, nenhum painel sobre o outro, nenhum texto cortado e nenhum número mal escrito (o hífen no lugar do menos, o ponto decimal em português) |
| `test_gui_acabamento.py` | os consertos do acabamento (DEF-06 a DEF-12): o ícone do botão desligado, o vão até o texto, os separadores da barra, as tabelas com a largura do texto e os eixos alinhados da Transferência |
| `test_selo_dos_caches.py` e `test_gui_faxina.py` | o selo do programa nos caches (`dados/selo.py`, CAC-01): nada do que outra versão gravou é usado, cada pasta de cache está no registro único, e a primeira abertura de cada versão apaga o que as de antes deixaram |
| `test_gui_programa_trocado.py` | o programa trocado no disco com ele aberto (CAC-02): percebido ao voltar para a janela, com o convite para reabrir no mesmo projeto |
| `test_gui_pagina_na_hora.py` | a folha em branco no clique, no tamanho da página, e o Matplotlib preparado em partes com o programa parado (`servicos/ociosidade.py`, `dados/desenho/aquecimento.py`; FIG-08) |
| `test_gui_tela_no_x11.py` | a tela de carregamento num servidor X11 de verdade (o Xvfb): no centro do monitor, também com a janela maximizada (GAR-03). Pulado sem o Xvfb: roda na CI |
| `test_gui_numeros.py` e `test_gui_componentes.py` | os números com prefixo do SI (ler e escrever, sem Qt) e os componentes da galeria: botão, campo com unidade, seletor segmentado, chip de traço, cartão de medida e toast |
| `test_gui_janela.py` | a janela do Estúdio (F1.1), com a configuração numa pasta temporária (a fixture `config_limpa`): cada região no lugar, o título dos painéis sem cobrir o conteúdo, só a Análise habilitada, Ctrl+B/I/J recolhendo os painéis, o layout salvo ao fechar e restaurado (um inválido ou de outra versão cai no padrão), desfazer e refazer seguindo a pilha, o tema e as fontes gravados, a barra compacta numa janela estreita, o chip da placa e os contadores das abas |
| `test_gui_receita.py` | a receita do traço (`dados/receita.py`), sem Qt: os padrões, a mudança imutável (só dos campos editáveis; a fonte e o canal não), cada campo inválido recusado com a mensagem, a conversão afim que junta a calibração do canal ao ganho e ao offset, e a próxima cor livre da paleta |
| `test_gui_modelo.py` | o modelo e o desfazer (F1.2): adicionar, remover (cada um de volta à sua posição), mudar vários traços num passo só, as mudanças que se juntam (arrastar), a mudança inválida que não entra na pilha, as vistas, fechar uma fonte (os traços dela saem de todas as vistas, e o desfazer devolve tudo), os sinais que sobem do traço ao projeto, a seleção que segue o projeto, o projeto modificado e a janela trocando de projeto |
| `test_gui_projeto.py` | o arquivo `.shproj` (`dados/projeto.py`), sem Qt: a ida e a volta pelo JSON, a gravação atômica (nenhum temporário sobrando), cada projeto inválido recusado com a mensagem (inclusive o de uma versão mais nova), o layout inválido ignorado, a recuperação pendente pelas datas, e a captura reencontrada pelo caminho relativo, pelo absoluto ou pelo CRC (o tamanho filtra antes de ler o cabeçalho; sem CRC, o tamanho sozinho não basta) |
| `test_gui_figura.py` | o modelo da figura (`dados/figura.py`, F5.1), sem Qt: os modelos de página, a figura nova e os rótulos (a), (b)… na ordem de leitura, o que não vale (o painel fora da grade ou sobreposto, o modelo, a altura, o idioma, o estilo), a ida e a volta pelo `.shproj` (a versão 5, um painel ligado e um congelado), o projeto da versão 4 sem figuras, as recusas com a razão e, com o Qt, a figura pelo projeto aberto |
| `test_gui_controle_projeto.py` | os arquivos do projeto na janela (`controle_do_projeto.py`), com os diálogos respondidos pelo teste (`dialogos_falsos.py`): salvar e abrir de volta (com o layout), a captura movida e reencontrada, a que sumiu (ausente, sem perder os traços, e salva de novo como veio), as perguntas antes de perder trabalho (novo e fechar a janela), o salvamento automático, a recuperação depois de uma queda (com e sem título), o projeto de uma versão mais nova recusado e os recentes |
| `test_gui_abrir_capturas.py` | abrir capturas e o painel do projeto (F1.4): as tarefas em segundo plano (o progresso, o cancelamento, a falha e o encerrar), a pirâmide e o CRC conferido de cada captura (o que não confere e o sem CRC), a árvore conferida pelo `QAbstractItemModelTester` do Qt a cada mudança, o inspetor do cabeçalho, a barra de status, os avisos que entram e saem com a captura, plotar um canal (a vista criada no mesmo passo de desfazer), o Ctrl+O com capturas e projetos, o arrastar e soltar, os recentes e a captura ausente |
| `test_gui_vista_tempo.py` | a vista de tempo (F1.5): plotar abre a aba e põe os canais em faixas pela unidade, os traços seguem a receita (a cor, o ganho e o offset, o deslocamento, a visibilidade e a faixa, e o desfazer), a pirâmide que chega depois, o pico de uma amostra visível na vista (o G4), o histórico do zoom e o ajustar (com o minimapa), a seleção pelo clique, pelo chip, pela árvore e com Ctrl, o Del, as abas (nova e fechar, desfazível), a vista vazia, o tema, a legenda que quebra a linha e a grade nas marcas do eixo |
| `test_gui_inspetor_traco.py` | o inspetor do traço (F1.6): selecionar mostra o traço; cada campo (o nome, a cor, o ganho, o offset, o deslocamento, a faixa, a visibilidade) é um passo de desfazer, e o inspetor acompanha o desfazer; um valor igual ou recusado (o ganho zero) não entra; vários traços mostram "vários" onde diferem e mudam juntos num passo só (o inverter também) |
| `test_gui_medidas.py` | os cursores e as medidas (F1.7): sem cursores, a janela visível medida pela `api` (os mesmos números de `medir_regiao` para o mesmo trecho); os cursores iguais em todas as faixas, movidos amostra a amostra, e o Δy; o ganho e o offset do traço nas medidas; copiar para a planilha (tabulação e vírgula decimal); a região grande demais; trocar de aba mede a vista aberta, e a vazia limpa a tabela; as contas rápidas fora do painel de tarefas |
| `test_gui_paleta.py` | a paleta de comandos e os atalhos (F1.8): a busca sem acentos nem maiúsculas e a ordem dos resultados (começa com, palavra, contém, letras em ordem), achar e rodar uma ação pelo teclado (as da janela e as da vista aberta), a desabilitada que aparece e não roda, e a lista dos atalhos com os gestos do mouse |
| `test_gui_fluidez.py` | o que deixa a vista de tempo fluida: as faixas sincronizadas aos poucos (os itens movidos, não recriados; as linhas compactadas; a nova principal manda no tempo), o traço escondido que não consulta, as marcas rápidas do eixo iguais às do PyQtGraph, o medidor de texto igual ao pintor e o minimapa leve |
| `test_gui_botao_do_meio.py` | o botão do meio na vista de tempo: arrastar em cima de um traço move só ele (o offset e o deslocamento, um passo de desfazer por arrasto, a vista parada); fora dos traços, move a vista nas duas direções sem mudar a escala (o tempo em todas as faixas); o clique rápido põe o 0 no meio (e tira o offset do traço clicado ou dos selecionados); e o mesmo pelo caminho real, com eventos de mouse pela cena do PyQtGraph |
| `test_agente.py` | o agente da placa (`firmware/agente/shan_agente.py`) sobre o sistema de arquivos falso do simulador: cada campo, o que falta vira null, a EEPROM inválida, o comando desconhecido (código 2), só a biblioteca padrão e a sintaxe do Python 3.7 |
| `test_sh_placa.py` | o `sh_placa`: o diagnóstico de cada cenário do simulador (PRU parada, pinos errados, sem `mem=496M`, firmware antigo, sem compilar), o relógio, o disco e a temperatura, as respostas que não se entendem |
| `test_saida_continua.py` | o fechamento da captura que chega pela saída contínua (`supraharmonicos.saida_continua`): o fluxo inteiro vira o arquivo do cartão byte a byte; o CRC calculado por quem recebeu e o da releitura; a queda no meio de um bloco (os blocos inteiros, o CRC e o sinal de cada canal medidos, os contadores, o tempo e a taxa das linhas de progresso, a marca do fim); sem a linha do último bloco e sem nenhuma; a queda antes do 1º bloco; o que não é uma saída contínua, recusado sem mexer no arquivo; fechar de novo; e o `ler_adc` de verdade (a PRU falsa) cortado no meio do 3º bloco com 1, 3 e 7 canais, contra a mesma captura de 2 blocos no cartão |
| `test_conferencia.py` | a conferência de uma captura curta (`supraharmonicos.conferencia`): o nível de cada canal e a faixa para o pico contra o `medir_sinal` e o `faixa_para_o_pico` do `comum.sh` (o bash e o awk de verdade, com senoide, quadrada, ruído, sinal parado e saturado, em duas faixas); a frequência; a faixa sugerida (a maior no saturado) e o pico sem a folga; a captura da placa simulada (a saturação, o disco quase cheio, a integridade, o ADC mudo) |
| `test_sh_placa_captura.py` | a captura contínua pelo SSH (`sh_placa/captura.py`), com o `ler_adc` de verdade (a PRU falsa) na placa do servidor do teste: a captura inteira (o arquivo do cartão, o progresso, o texto à parte, a senha em lugar nenhum), o Parar (código 0 e 5; antes de começar), a queda da conexão e o disco daqui que falha (fechados aqui), o firmware de antes da saída contínua, sem o `ler_adc`, a senha errada, o pedido recusado, a captura que já existe e o `.parcial` recuperado. Desde 18/11/2026, **a captura no cartão** (`sh_placa/captura_no_cartao.py`): o `ler_adc` num `setsid` que sobrevive à conexão, a queda e a retomada por uma conexão nova (`em_curso`), o Parar, o nome que já existe, outra captura rodando e o `limpar` |
| `test_sh_placa_pedido.py` | o pedido de captura (`sh_placa/pedido.py`), sem Qt: **o contrato com o C** (o `analisar_argumentos` do `ler_adc` de verdade, compilado num harness, lê os argumentos de cada pedido e dá o mesmo que o `ler_argumentos` daqui, nos aceitos e nos recusados, e o teto da PRU portado dá o do C em cada SPI e espera de CS); os argumentos e o comando visível; a validação por campo (o título e a descrição em bytes, as faixas, o ganho, a taxa até o teto com a Nyquist, a duração em blocos, o espaço no destino, a vazão do enlace, a sonda e o perfil dela); a ida e a volta pelo dicionário do projeto |
| `test_gui_capturar.py` | a seção Capturar da Aquisição (F4.3): o formulário monta o pedido e o comando, os erros por campo, o canal desligado e religado com o que tinha, a ida e a volta do pedido pelo formulário, o destino e o espaço, os modelos no projeto com o desfazer, o pedido da última vez; o bloco automático ou personalizado; o "Conferir antes" na placa simulada (a faixa sugerida e o clique que a usa, a saturação que manda para a maior faixa, a folga, a senha do sudo perguntada, recusada e lembrada, o firmware de antes da saída contínua, a conferência que some com a placa) |
| `test_gui_captura_na_tela.py` | a captura na tela (F4.4), na placa simulada: o botão Capturar, o cockpit (o progresso, o sinal e o espectro ao vivo, conferidos contra a tomada simulada), o fim com o CRC e a captura no projeto, Abrir na Análise e Mostrar na pasta; o Parar no último bloco; a queda no computador (fechada com o que chegou); no cartão, a queda que não para a captura, a retomada e a transferência conferida; a senha do sudo perguntada; o `.parcial` da sessão fechado; fechar a janela no meio; o nome livre; o quadro do ao vivo pela `api`, sem Qt; desde a F4.5, as entradas automáticas do caderno nesses fluxos (o começo com o comando, o fim, a queda e a volta no cartão, a transferência, a conferência e o relatório do diagnóstico) |
| `test_gui_jornada_curta.py` | a jornada que roda nos três sistemas (QLD-07): o exemplo, o espectro com os tons dele, a figura em PDF, o projeto salvo e reaberto com os mesmos números, numa pasta com espaço e acento |
| `test_fotografar.py` | as fotos da interface (QLD-06): o que conta como mudança (um bloco, só uma cor, a borda) e o que não conta (um nível de cor, o serrilhado), as pastas comparadas pelo nome, um processo de verdade com uma cena de cada área sem tocar na pasta do usuário, o `--codigo` que abre a versão pedida e a foto do README nos dois temas, com a versão gravada |
| `test_gui_caderno.py` | o caderno de bancada (F4.5): o formato do `anotacoes.md` (o arquivo novo com o título do dia; o do modelo do `lab` só ganha linhas no fim, byte a byte; a seção de novo depois de uma seção do usuário; as entradas de várias linhas e as escritas à mão), o caderno da sessão (as notas e as automáticas, o arquivo mudado no editor, inclusive por troca, como o `nvim`; o dia que vira; o disco que recusa, sem perder a nota), a coluna da seção Capturar (a mais nova em cima, abrir no editor, esconder e trazer, lembrado), as frases (a correção, a transferência, as marcas ✓ ! ✗) e a seção Notas do projeto com o inspetor |
| `test_gui_rotinas.py` | a seção Rotinas da Aquisição (F4.6): o formulário de cada modo preenchido pelo pedido da Capturar, a linha de comando, as outras opções recusadas com as aspas abertas, os valores de cada modo que ficam, e, com o servidor SSH dos testes (o `coletar.sh` do repositório na pasta do firmware), a rotina com `--simular` numa aba nova do Terminal, a entrada no caderno e a ajuda do modo lida da placa |
| `test_gui_desenho_da_figura.py` | o desenho da figura com o Matplotlib (`dados/desenho_da_figura.py`, F5.2), sem Qt: o M4 de cada coluna (em lotes, com os NaN, pela pirâmide), os extremos exatos pela pirâmide, a fidelidade (a curva reduzida contra a de todos os pontos, pixel a pixel: 1 pixel de Hausdorff, nenhum impulso perdido), a página no tamanho do modelo, as faixas com o tempo compartilhado, o prefixo do SI, o separador e o menos do idioma, o y compartilhado, o espectro linear e log, os painéis sem desenho, o congelado, a coleta para a outra thread, a grandeza do canal e as fontes |
| `test_gui_figuras.py` | as figuras no projeto aberto (F5.3): pôr, trocar e tirar um painel, trocar o modelo, e os comandos com desfazer (a figura nova, a mudada com os passos que se juntam, a apagada); fechar a vista congela os painéis ligados, fechar a captura a tira das cópias congeladas, e o projeto continua salvável |
| `test_gui_exportar_figura.py` | a exportação da figura (`dados/exportar_figura.py`, F5.4), sem Qt: o PDF (o tamanho da página, as fontes TrueType embutidas, a proveniência no `Subject`), o SVG com o texto editável ou em curvas, o EPS e o PGF (compilado pelo LaTeX, se houver) com a proveniência no comentário, o PNG e o TIFF no dpi pedido (o TIFF em LZW), a imagem na memória igual à do arquivo, as recusas com a razão (o formato, o dpi, o pôster grande demais, o PGF sem LaTeX), as curvas rasterizadas, todos os pontos e a conta deles, o progresso, o cancelar sem arquivo pela metade, e a proveniência da figura |
| `test_gui_recorte.py` | o que anda no tempo com o recorte (`dados/recorte.py`, DAD-01), sem Qt: os traços, as anotações, a janela, os cursores e os painéis das figuras |
| `test_gui_incerteza.py` | a incerteza na interface (CIE-02): a cadeia de medida do canal e do traço, por que um traço não tem ±, os níveis do espectro e as bandas |
| `test_gui_trechos_ruins.py` | as contas das vistas com trechos marcados como ruins: as estatísticas, o espectro, as bandas, a qualidade, os eventos, as métricas e o instrumento, contra a conta direta nas amostras boas |
| `test_gui_recortar.py` | o recorte pelo diálogo: a gravação, a troca no projeto, o Desfazer, a vista com duas capturas, a escala própria do tempo, a lixeira e o projeto reaberto sem o original |
| `test_gui_edicao_dos_dados.py` | o botão "Editar os dados": a seleção arrastada e digitada, a hora do relógio, o recorte sem perguntas e já desenhado, as duas capturas num passo só e o Desfazer com a janela de antes |
| `test_gui_outras_edicoes.py` | as outras edições (DAD-02): os canais e a taxa no recorte, tirar um trecho, dividir, um arquivo por região corrigir os dados da captura e marcar um trecho como ruim, contra a conta direta no NumPy e com o Desfazer |
| `test_gui_montagem_tardia.py` | o que só é montado no primeiro uso (DES-05): as seções da Aquisição, no lugar do esqueleto delas, e as páginas das Configurações |
| `test_gui_memoria.py` | o teto de memória (DES-04): o LRU por bytes dos resultados das vistas (o que sai, o que fica, o orçamento pela RAM da máquina), as páginas dos arquivos mapeados devolvidas, quatro capturas dentro do orçamento e a volta imediata a um trecho já calculado |
| `test_gui_quadros.py` | um quadro, uma pintura (DES-06): cada passo do arrasto pinta cada gráfico uma vez e já com a consulta da janela nova; a tira estreita igual, pixel a pixel, ao traço inteiro; a etiqueta com o tempo dos quadros |
| `test_gui_relogio.py` | o tempo escrito e digitado (`componentes/relogio.py`): segundos, prefixos, minutos, o tempo passado e a hora do dia |
| `test_gui_atalhos_completos.py` | a folha de atalhos (UX-07): todo atalho registrado na janela, nas vistas, nas Figuras, no caderno e no terminal aparece nela, e não há dois que valham ao mesmo tempo na mesma área |
| `test_recorte.py` | o recorte no motor: os códigos iguais em todas as versões do cabeçalho e com 1 a 8 canais, o `.h5`, o CRC, o recorte do recorte, o original intacto e (com `--desempenho`) 10 s de 1 h em menos de 1 s |
| `test_reducao.py` | o recorte só com alguns canais e com a taxa reduzida (DAD-02): os códigos contra a conta direta, a rejeição medida acima da nova metade da taxa, a taxa exata, o atraso entre os canais, a saturação contada |
| `test_correcao.py` | corrigir os dados sobre a captura (DAD-02): o título, a grandeza, a sonda e o ganho numa cópia com as mesmas amostras, os valores de antes na edição e o que cada versão do cabeçalho guarda |
| `test_interoperabilidade.py` | o Parquet e o TDMS: a ida e volta com os mesmos valores, os arquivos de outros programas, um arquivo estragado e a falta da biblioteca |
| `test_tres_portas.py` | a interface, a api e a linha de comando dão o mesmo número em cada análise (CIE-13) |
| `test_receita_e_extensoes.py` | a receita do lote e as extensões (EST-07): o registro, os parâmetros, os erros e o esquecer |
| `test_demonstracoes.py` e `test_gui_demonstracoes.py` | o modo didático (CIE-08): as receitas das três demonstrações (o tom entre dois bins, as amostras lentas sobre a onda rápida, os dois tons que o Welch de 200 Hz não separa), os arquivos gerados uma vez no cache, cada uma aberta arrumada na janela, o botão do guia e o menu do projeto |
| `test_manual.py` | o manual sem o MkDocs: só em português, com a letra do aplicativo; cada seção do guia num capítulo, a navegação numerada, a instalação com os comandos do apt e os downloads da release, o portal, o glossário virando as dicas do mouse, as fotos de cada função no alto da página dela, os links e o executor das receitas |
| `gui/test_manual_comandos.py` | o manual de todas as funções: cada ação da janela tem a sua seção do guia, que a cita pelo nome ou pelo atalho, e a página dos comandos é a gerada do aplicativo |
| `test_site.py` | a página do projeto: a versão, os comandos do apt e os números do README nela, cada link local levando a um arquivo ou a uma página do manual, nada carregado de fora, e o espectro do topo refeito da captura de exemplo |
| `test_formato_publicado.py` | a especificação do SHAN em dia com a tabela, e o leitor do Kaitai lendo os vetores de cada versão |
| `test_mensagens_de_erro.py` | as mensagens em três partes (UX-06): cada erro da `api` e do `sh_placa` diz o que fazer, e a seção do guia que ele cita existe |
| `test_mutantes.py` | o `scripts/mutantes.py` (QLD-05): a tabela por módulo com a taxa de mortos, os mutantes que não rodaram, o mínimo que reprova e o resumo do job |
| `test_taxa_de_falhas.py` | o `scripts/taxa_de_falhas.py` (QLD-08): os testes em quarentena achados também nas subpastas de `tests/`, e a tabela que separa o instável novo do que está na quarentena |
| `test_incerteza.py` | a incerteza (CIE-02): o orçamento da média, do RMS, do pico, de um tom e de uma banda contra um Monte Carlo independente, que simula o conversor e mede pela `api`; a incerteza do perfil da sonda |
| `test_validacao.py` | a validação contra uma referência (CIE-12): uma captura sintética de valores conhecidos, o En, o JSON dos casos e as marcas do relatório |
| `test_trechos_ruins.py` | os trechos ruins (DAD-02): os intervalos e o Welch, o espectrograma e as bandas IEC que pulam as janelas deles, contra a média direta das janelas boas no NumPy |
| `test_gui_exportar_dados.py` | a exportação dos dados (`dados/exportar_dados.py`, F5.5, e o `dados/sinal_da_cadeia.py`, o canal filtrado a cada bloco, DAD-03), sem Qt: o trecho de cada traço e as recusas (as taxas diferentes, o trecho vazio, os crus de um traço transformado), o CSV nos três separadores com 15 algarismos, o HDF5 com o cabeçalho da captura no grupo `/captura`, os crus no tipo da captura, o NPZ, o MAT v5 lido pelo SciPy e o v7.3 com o cabeçalho do MATLAB, a memória que não cresce com o trecho, o progresso, o cancelar e a proveniência com os comandos da CLI |
| `test_gui_jornada_dados.py` | a exportação dos dados pela janela (F5.5): o diálogo (as opções desabilitadas com a razão, o resumo, a memória da escolha), a captura inteira em HDF5, a janela em CSV, os cursores em NPZ, e um traço transformado como na tela, sem as transformações e em códigos do ADC |
| `test_gui_pacote.py` | o pacote reproduzível (`dados/pacote.py`, F5.6), sem Qt: o `refazer_figura.py` num processo sem o SH-Analyzer refaz com os mesmos pixels as figuras de tempo, com legenda, de espectro em log e com painéis sem desenho numa fonte do aplicativo; o conteúdo, as fontes com as licenças, a figura em imagem, o script em PDF, a referência em dpi alto, a recusa do que a descrição não conhece e o cancelar |
| `test_gui_estilo_da_figura.py` | o estilo de cada elemento da figura (F5.7), sem Qt: o estilo de cada traço e o que ele recusa, o estilo e o painel pelo projeto (e o da versão 5), os modelos de estilo em JSON, cada propriedade do traço nos artistas (a cor, a espessura, o tracejado, o marcador espaçado, o nome), a legenda em cada lugar (fora do eixo, uma só para as faixas), os nomes, os prefixos e os limites dos eixos, o estilo da figura nos `rcParams` (a moldura, as marcas para fora, a grade), a matemática que não se desenha, a visão em cinza e com os daltonismos e o pacote com o estilo mudado (os mesmos pixels) |
| `test_gui_jornada_estilo.py` | o estilo pela janela (F5.7): quinze propriedades das seções Estilo, Eixos e Traços, cada uma mudando a prévia e num passo de desfazer, no SVG exportado, e a página de volta depois de desfazer tudo; o modelo de estilo salvo aplicado a outra figura e apagado; a visão que muda só a prévia |
| `test_gui_anotacoes.py` | as anotações e o inset (F5.8), sem Qt: o que a anotação recusa, o texto da cota, as anotações pelo projeto, cada uma na faixa dela e nas unidades do eixo, a que fica fora dos limites, a vista que sobrepõe, o inset com a redução nas colunas dele, o y automático, as ligações e os pontos, o inset do espectro em log e o pacote com o inset e as quatro anotações (os mesmos pixels) |
| `test_gui_jornada_anotacoes.py` | as anotações e o inset pela janela (F5.8): o clique direito na vista de tempo, as quatro anotações pelo menu (entre os cursores), com desfazer; a figura que as leva, a seção Anotações que muda uma (a Análise acompanha), o inset; a figura igual na prévia, no PDF (rasterizado pelo `pdftoppm`) e no pacote |
| `test_gui_grade_de_vistas.py` | a grade das vistas (F5.9): uma célula como as abas, as células preenchidas e a que segue a aba, a troca pelo menu do nome, o clique que ativa, as colunas do 2 × 2 juntas; na janela, as vistas de tempo e os espectros que andam juntos (em Hz, um linear e outro log), desligar e religar, e a grade que volta com o projeto |
| `test_gui_alinhamento.py` | o alinhamento de traços, sem Qt (F5.9): o atraso fracionário exato sem ruído pelas duas maneiras, os erros do ruído, o ruído branco, as taxas diferentes, o sinal periódico (o menor atraso) e o zero de um número inteiro de períodos, e os trechos que não dão um atraso |
| `test_gui_jornada_alinhar.py` | o alinhamento pela janela (F5.9): o "Alinhar…" do inspetor com as duas maneiras, o "Aplicar" num passo de desfazer, o trecho dos cursores, a busca que encolhe a referência e a que não cabe, e o Alt + arrastar (um gesto, um passo) |
| `test_gui_perfis_de_sonda.py` | os perfis de sonda (F5.9): a curva do motor, as barras de erro e a fase do arquivo; na janela, a lista (em uso e da pasta), o Bode com a faixa válida, o valor sob o mouse, qual perfil cada canal usa e por quê, os perfis marcados com desfazer e no projeto (a versão 7) |
| `test_gui_jornada_fase5.py` | a jornada da Fase 5 (F5.10): da captura com a sonda registrada à figura IEEE em PDF (88 mm, o texto, a proveniência) e no pacote (os mesmos pixels sem o aplicativo), com a correção, o alinhamento, a grade e a cota; o projeto reaberto com a mesma página |
| `test_gui_area_de_transferencia.py` | a área de transferência com vários formatos: copiar e sair sem a queda do PySide6 6.12, e a limpeza da saída que só apaga o que o aplicativo pôs |
| `test_gui_jornada_figura.py` | a jornada da figura (F5.3, o "pronto quando"), na janela e pelos gestos: a vista vira figura IEEE com um clique, o segundo painel entra na grade e é congelado, a vista muda e o ligado acompanha, o desfazer, salvar e abrir de novo com a mesma página; e o espectro que vira figura com o que a vista calculou; e exportar (o PDF com a proveniência da captura, o PNG no dpi pedido, numa tarefa que não trava a interface) e copiar a figura pela janela, com o aviso de todos os pontos e a recusa do dpi; e o pacote reproduzível pela janela, refeito com os mesmos pixels |
| `test_gui_jornada_captura.py` | a jornada da captura de ponta a ponta (F4.7, o "pronto quando" da Fase 4), na janela e pelos gestos, com o simulador: o pedido no formulário e o título digitado, o "Conferir antes", a captura direto no computador com o ao vivo, o Parar, a captura no projeto e plotada na Análise, a captura no cartão com a queda do cabo, a volta e a cópia conferida, e o caderno da sessão na ordem |
| `test_sh_placa_rotinas.py` | as rotinas do `coletar.sh` (`sh_placa/rotinas.py`): cada modo e cada opção da tabela contra a ajuda do script, o `--simular` e o `--continuar` só nos modos que os aceitam, o pedido que preenche só a bancada, o comando com as aspas do shell, e os comandos montados aceitos pelo `coletar.sh` de verdade (com `--simular`, sem placa) |
| `test_sh_placa_simulador.py` | a placa simulada servida por SSH (`sh_placa/servidor_do_simulador.py`, F3.9): só a chave dela entra, a vazão do USB, a conexão que cai no meio da transferência e a retomada, os cenários (o cartão cheio, o relógio errado e o acerto, o ADC mudo), a rede com supraharmônicos, a captura contínua com o Parar e a queda, o `ler_adc` simulado que grava no cartão e recusa o que o de verdade recusa, a captura no cartão com a transferência e, desde a F4.5, a placa que para leva junto a captura no cartão que roda (sem isso, uma "até parar" seguiria neste computador) |
| `test_analise_pesquisa.py` | As ferramentas para pesquisa: harmônicos (amplitudes, fases no referencial seno em qualquer início, THD, grupo com inter-harmônico, Nyquist, erro sem fundamental e com f0 fora da busca), bandas IEC (centros e bordas da norma, estatísticas de um tom que liga no meio), espectrograma (quando o tom liga, mesmo nível do Welch), exportação CSV/JSON/MAT (lida de volta com `loadmat`), a análise completa pela CLI, as figuras extras, os subcomandos e o que cada comando carrega (SciPy, matplotlib, h5py, rich) num processo limpo |
| `test_compactacao.py` | `compactar_amostras`: desentrelaçar e voltar é exato com cortes em qualquer byte; a receita do `LEIA-ME.txt` (só numpy) reconstrói o original; ida e volta devolve bytes, datas e permissões; peça corrompida é detectada e o arquivo estragado não é gravado; falha ou Ctrl+C no meio não deixa pacote nem temporários nem `zpaq` órfão; caminho malicioso no manifesto é recusado; `--remover-originais` só apaga o que continua idêntico; CLI. Os testes com o `zpaq` de verdade são `e2e` (pulados sem ele) |
| `test_plotagem.py` | `supraharmonicos.plotagem`: a forma de onda mostra todas as amostras por padrão; a envoltória mín/máx só com `max_pontos`; o zoom (limites do eixo X) refaz o trecho visível com as amostras de verdade e marca cada uma quando são até 400 |
| `test_propriedades.py` | os testes de propriedades com o Hypothesis (QLD-04): o cabeçalho de qualquer versão volta com os mesmos campos e acusa qualquer bit trocado; o `.bin` → `.csv` → `.bin` e os códigos → volts → códigos exatos; o Parseval na FFT com qualquer janela e no Welch; a linearidade e o nível constante no espectro; os filtros projetados estáveis; o desentrelaçamento da compactação; a linha de comando do pedido como ponto fixo. Reprodutíveis no push (`derandomize`, perfis no `conftest.py`); a busca longa na rodada noturna (`HYPOTHESIS_PROFILE=noturno`) |
| `test_scripts_shell.py` | `scripts/BeagleBone_Setup.sh`, num repositório de brinquedo, com `ssh`, `sudo`, `date` e `sshfs` falsos (o ssh falso roda o comando num home falso): a ordem de prioridade do acesso (opção, variável, arquivo, padrão), o askpass, o `hora` (o tempo do sudo descontado), o `enviar` (só arquivos versionados, a versão, o plano B sem as capturas, a recusa com mudanças não commitadas), o `setup` e o `ssh` com a senha do sudo sem perguntar e sem deixá-la para trás, o `status`, o `montar` (recusa dentro do repositório; as opções do sshfs) e o `preparar`; o `firmware/Makefile` (acha a instalação do clpru, não o `/usr/include` do Linux); e o `firmware/coleta/campanha.sh` com um `ler_adc` falso (o plano inteiro, o resumo, as pausas, 1 bloco no curto). Marcado `e2e` |
| `test_scripts_shell.py` (o `coletar.sh`) | os modos em lote numa pasta de firmware falsa (o `coletar.sh` e `coleta/` copiados, `sudo` e `ler_adc` falsos): o `bancada` (as partes do T7, `--grade`, `--spi`, `--limite`, `--validar`, as recusas de firmware antigo, a pausa sem terminal, `--continuar`, a queda do ssh) e o `calibrar` (as 17 quadradas × 2 taxas × 2 faixas, `--referencia` e a corrente, as opções e o `--continuar` com as opções da coleta, as recusas); com um `ler_adc` falso que grava `.bin` de verdade, o `conferir` (nível, offset, a faixa sugerida, o sinal errado na entrada, o ADC mudo, a saturação), o `aliasing` (a faixa automática, as 3 taxas sem `--forcar-taxa`, as opções e o `--continuar` com as opções da coleta), o `ruido` (o curto e as 3 faixas) e o `teto` (a estimativa pela folga, a varredura de 1 tick, a confirmação longa e a taxa de trabalho); a ajuda de cada modo |
| `e2e/test_perfil_sonda_e2e.py` | fluxo completo (o perfil base e a correção principal por subprocess nas entradas reais; o resto com `main()` no mesmo processo): calibração → perfil → correção (inclui as 7 correções da auditoria) |

**Testando um script de shell.** `tests/apoio/ler_adc_falso.py` imita a linha de comando do `ler_adc` e grava um `.bin` v5 sintético (aceita `--faixa-adc`; `cab_v1` a `cab_v4` imitam firmware antigo e `atrasada`/`sobrescrita`/`preambulo` gravam contadores de integridade não nulos); o arquivo `cenario` (uma diretiva por chamada: `ok`, `sat_sonda`, `falha`, `truncar`, `travar`, ...) faz cada captura falhar de um jeito específico. É assim que se testa o tratamento de erros do `coletar.sh sonda` sem a BeagleBone.

**A suíte é paralela** (`-n auto` no `pyproject.toml`, a interface também: cada processo do xdist abre o seu Qt) e cabe em poucos minutos. Para que continue assim: (1) **uma janela aberta pelo teste é apagada no fim**, com `deleteLater()` na fixture ou registrada com `qtbot.addWidget`: o `conftest.py` apaga de verdade o que foi mandado apagar e acusa a janela do aplicativo que ficou viva (uma esquecida deixava os testes seguintes do mesmo processo 20 vezes mais lentos, e a interface em série chegou a 52 min); (2) **um sinal sintético com muitos harmônicos sai de uma transformada**, não da soma termo a termo: `serie_harmonica` (chirp-z em blocos, em `capturas_sinteticas.py`) nos instantes de uma captura, uma `irfft` para um período; (3) um teste que passa de ~5 s no `--durations` merece uma olhada.

**Escrevendo um teste novo.** `tests/apoio/capturas_sinteticas.py` monta `.bin` v1 a v6 a partir de sinais em Volts (`escrever_bin`; `faixas_adc_total_v=(20.48, 5.12)` dá cabeçalho v3 e codifica cada canal na sua faixa; `versao=4` com `integridade=` e `atrasos_cs=` preenche os campos v4; `versao=5` com `versao_firmware=` e `taxa_medida_hz=`, os da v5; `versao=6` com `grade=(folga, atraso, ciclos_rebase, protocolo)` e `blocos=`, os da v6; `amostras_por_buffer=` encolhe o bloco para uma captura curta ter trocas de buffer; os ticks saem de `200 MHz ÷ fs_total`, como no `ler_adc`), uma sonda de resposta conhecida (`planta_h`) e pastas de calibração (`criar_pasta_calibracao`). A fixture `cli` (em `conftest.py`) roda `main([...])` no mesmo processo e devolve `(código, stdout, stderr)`. Nenhum teste precisa de hardware.

**Mudança de comportamento intencional?** Teste que valida comportamento *antigo* deve ser atualizado no mesmo PR, com a razão no commit.

### 7.1 Integração contínua (GitHub Actions)

**Rodar a CI na sua máquina:** `scripts/ci.sh`. O workflow chama esse mesmo script, então os comandos e as versões das ferramentas ficam num lugar só, e o que passa local passa no GitHub:

```bash
scripts/ci.sh                 # tudo: o firmware, a suíte inteira em 3.13 (com a interface) e em 3.14 (sem o Qt e sem os e2e)
scripts/ci.sh rapido          # ruff + pytest -m "not e2e" sem o Qt (3.13) + firmware: antes de cada commit
scripts/ci.sh testes 3.14     # uma versão do Python, sem o Qt: o motor, o sh_placa e o agente (o resto vai ao pytest)
scripts/ci.sh firmware        # o C do ler_adc (gcc x86 e ARM, cppcheck, clang-tidy, sanitizers) + shellcheck
scripts/ci.sh fuzz 600        # o libFuzzer na linha de comando e no .bin do resumo, 10 min em cada um (pede o clang)
scripts/ci.sh interface       # os testes da interface gráfica (tests/gui/ e tests/dados/, sem tela)
scripts/ci.sh interface 1/2   # só a primeira metade deles (--parte K/N: um teste para cada parte, em rodízio)
scripts/ci.sh jornada         # a jornada curta da interface neste sistema (a CI a roda no Windows e no macOS)
scripts/ci.sh fotos /tmp/antes/src  # as fotos da interface, e o que mudou contra outra versão do código
scripts/ci.sh mutacao         # os testes de mutação do motor (mutmut): a taxa de mortos e .mutantes/sobreviventes.txt
scripts/ci.sh complexidade    # a catraca: as funções acima de 10 (o C901) não passam de MAXIMO_DE_COMPLEXAS, nenhuma de 30
scripts/ci.sh instaveis 5     # a interface 5 vezes com os testes em quarentena: a taxa de falha de cada teste
scripts/ci.sh auditoria       # o pip-audit sobre as versões travadas no uv.lock (as vulnerabilidades conhecidas)
scripts/ci.sh benchmarks      # os benchmarks contínuos: .benchmarks/<commit>.json (o tempo e a memória de cada caso)
scripts/ci.sh fraco           # os gestos do aplicativo num computador fraco (um núcleo a 40 %), com um limite para cada um
```

**Os benchmarks contínuos** (desde 05/12/2026, DES-01): `scripts/benchmarks/` tem 16 casos pequenos e
determinísticos, cada um num processo novo (a importação é a de quem abre o aplicativo, e a memória de pico é a do
caso, pelo `os.wait4`): importar o motor e a interface, criar a janela, montar as áreas, abrir o exemplo, trocar o
tema, desenhar e exportar uma figura, abrir e conferir 1 min de captura a 400 kS/s, a pirâmide, o Welch (o
sinal na memória e em blocos) e o espectrograma de 60 M amostras, as bandas IEC e os índices de qualidade de 1 min, e a exportação em HDF5. Cada caso
vale a mediana de 3 rodadas. Com `--codigo hoje=src --codigo ontem=OUTRA/src`, os dois lados se alternam caso a
caso na mesma máquina, e o `scripts/benchmarks/comparar.py` alerta acima de 15 % (com um piso de 20 ms e de 20 MB,
abaixo do qual a diferença é ruído). O job noturno `benchmarks` compara o commit de hoje com o de 24 h atrás e guarda o
JSON e a tabela de cada noite no branch `benchmarks`; ele falha com o alerta. Para medir uma mudança antes do commit:

```bash
git worktree add /tmp/antes HEAD
scripts/ci.sh benchmarks --codigo depois=src --codigo antes=/tmp/antes/src --saida /tmp/m.json
python3 scripts/benchmarks/comparar.py /tmp/m.json --antes antes --depois depois
```

**O computador fraco** (desde 23/12/2026, FLU-04): o `scripts/benchmarks/gestos.py` abre o aplicativo inteiro, sem tela, num
núcleo só, com o processo parado 60 % do tempo, e mede quanto cada gesto prende a janela: abrir, arrastar, o zoom, trocar de
aba e de tema, entrar em cada área e desenhar uma figura. Cada gesto tem um limite, perto do dobro do medido, e o job noturno
`fraco` falha se um passa dele. São ~30 s; com `--cpu 100`, mede o computador como ele é e não reprova nada.

**As fotos da interface** (desde 10/12/2026, QLD-06): o `scripts/fotografar.py tirar PASTA` abre o aplicativo sem tela
com a captura de exemplo e fotografa cada tipo de vista, as Figuras e cada seção da Aquisição, nos temas claro, escuro e
de alto contraste, a 1 280 e a 1 920 px, em português e em inglês (300 fotos, uns 2 min). O `comparar ANTES DEPOIS` acusa
os blocos de 16 × 16 pixels que mudaram de um jeito visível. Para ver o que uma mudança fez na tela, antes do commit:

```bash
git worktree add /tmp/antes HEAD
scripts/ci.sh fotos /tmp/antes/src      # .fotos/comparacao.md e .fotos/diferencas/ (antes, depois e os blocos)
```

O `scripts/ci.sh readme` refaz a foto do aplicativo no README (DOC-05), a cada versão: a versão do rodapé vai na tag
Software do EXIF da WebP, e o `test_comunidade.py` cobra que seja a do `pyproject.toml`.

O job noturno `fotos` faz o mesmo com o commit de 24 h atrás. Uma vista nova entra sozinha (pelo registro dos tipos); uma
área nova, no `cenas` do script.

**Os três sistemas** (desde 10/12/2026, QLD-07): o job `jornada` roda o `tests/gui/test_gui_jornada_curta.py` no Windows
e no macOS a cada push: abrir o exemplo, o espectro, exportar a figura, salvar e reabrir o projeto.

**A segurança gratuita** (desde 05/12/2026, QLD-10):

* o job `auditoria` da CI roda o `pip-audit` sobre o `uv export` (as versões exatas do `uv.lock`, com os hashes) a
  cada push, PR e de madrugada;
* o `.github/workflows/codeql.yml` analisa o Python e o C do ARM (o `ler_adc`) a cada push, PR e toda
  segunda; os alertas ficam em Security > Code scanning;
* o `.github/dependabot.yml` só cuida das GitHub Actions (um PR por mês). As actions estão fixadas por SHA, com a
  versão num comentário, e o Dependabot troca os dois juntos;
* as dependências do Python vêm do `.github/workflows/dependencias.yml`, no dia 3 de cada mês: o `uv lock --upgrade`
  num branch `dependencias/AAAA-MM`, um PR com a tabela das versões e a CI inteira pedida no branch. O Dependabot
  do uv ficou de fora porque reescreve o limite inferior do `pyproject.toml` e quebraria a igualdade com os blocos
  PEP 723, que o `tests/test_dependencias.py` cobra.

Duas opções do repositório completam isso, e só o dono as liga: os alertas do Dependabot (Settings > Code security)
e "Allow GitHub Actions to create and approve pull requests" (Settings > Actions > General). Sem a segunda, o
workflow mensal sobe o branch e a CI, e o resumo do job traz o link para abrir o PR à mão.

**Os testes instáveis** (desde 05/12/2026): um teste que falha às vezes e cuja causa ainda não foi achada ganha
`@pytest.mark.instavel(motivo="...", desde="AAAA-MM-DD")`. Ele sai do conjunto padrão por 30 dias e só roda com
`--instaveis`, no job noturno `instaveis`, que roda a suíte com a interface 5 vezes e publica no resumo a taxa de falha
de cada teste (`scripts/taxa_de_falhas.py`), e guarda a saída de cada rodada no artefato `rodadas-dos-instaveis` (a
mensagem de uma falha que não se repete na máquina). O job falha se um teste fora da quarentena falhou alguma vez. Vencidos os
30 dias, o teste volta ao conjunto padrão: a causa tem de ser achada, ou a quarentena renovada com o motivo novo.

**Os testes de mutação** (desde 16/12/2026, QLD-05): a cobertura diz que o código roda, não que um teste acusa um
erro nele. O job noturno `mutacao` roda o `mutmut` (versão fixa no `scripts/ci.sh`) sobre as contas principais do motor
(`espectro.py`, `harmonicos.py`, `bandas_iec.py`, `conversao.py`, `cabecalho.py` e `fundamental.py`, o `[tool.mutmut]`
do `pyproject.toml`): ele troca uma operação por vez (um `<` por `<=`, um sinal, um número, um argumento) e roda os
testes do motor que passam pela função trocada. Um mutante que nenhum teste mata é uma troca que passaria sem ninguém ver.
O `scripts/mutantes.py` põe a tabela por módulo no resumo do job, e o artefato `mutantes-sobreviventes` traz cada
sobrevivente com a troca dele. O job falha se a taxa dos mortos cai abaixo do `MINIMO_DE_MORTOS` (85 %; 89,5 % em
16/12/2026). As trocas de texto ficam de fora (são as palavras das mensagens), e os testes lentos que só passam por
estas contas também (a incerteza por Monte Carlo, a fase, a razão, a calibração): com eles, a rodada levava o triplo e
matava os mesmos. Um sobrevivente se resolve com o teste que o acusa, no arquivo da conta (`test_espectro.py`,
`test_harmonicos.py`...), ou fica registrado como equivalente: `dtype=None` num vetor que já é `float64`, o número de
núcleos do FFT, o tamanho do bloco de leitura. Na máquina: `scripts/ci.sh mutacao` (cerca de 30 min em 8 núcleos; a
segunda rodada refaz só o que os testes ou o código mudaram).

**A catraca de complexidade** (desde 05/12/2026): o `MAXIMO_DE_COMPLEXAS` do `scripts/ci.sh` é o número de funções com
complexidade ciclomática acima de 10 no aplicativo e no agente, e só desce; nenhuma passa de 20. Uma função nova que
passe de 10 pede outra simplificada; o jeito usado até aqui é dividir em passos com nome, na mesma ordem (o
`__post_init__` da `Figura`, o `ler_argumentos` do pedido, a `conferir` do agente). O caminho quente não muda: os
passos são chamadas de microssegundos, fora dos laços sobre as amostras.

Precisa do `uv` (ele baixa sozinho o Python 3.14 e o `shellcheck`) e do `gcc`. Sem o `zpaq`, os testes do `compactar_amostras` são pulados e o script avisa (a CI o instala).

`.github/workflows/ci.yml` tem três jobs (cinco execuções em paralelo), a cada push na `main` e no `feat/interface` (a interface gráfica até a v0.9) e a cada pull request, num Ubuntu de versão fixa (`ubuntu-24.04`, não `ubuntu-latest`, para que uma troca de imagem não mude as ferramentas sem aviso):

* **testes:** instala o `uv` e roda `scripts/ci.sh testes <versão>` em duas versões do Python: **3.13** (o mínimo declarado em `requires-python` e o dos instaladores) e **3.14** (a mais nova), com o extra `placa` e sem o Qt: o motor, o `sh_placa` e o agente na mesma rodada (os testes da arquitetura conferem num processo novo que a rede e o Qt não vazam para o motor). Os e2e (os scripts de shell e os programas de fora, que rodam igual em qualquer Python) e as ferramentas do `apt` que só eles e o C usam (o `zpaq` e o compilador cruzado do ARM) ficam no 3.13. O `apt` tenta primeiro sem o `apt-get update` (~25 s), que só roda se a lista da imagem não acha os pacotes.
* **firmware:** `scripts/ci.sh firmware`: compila os módulos do `ler_adc` no x86 e para o ARM de 32 bits com `gcc -Wall -Wextra -Werror -fsyntax-only` (pega erros que só apareceriam no `make` da BeagleBone), passa o `cppcheck` e o `clang-tidy` neles, roda a captura simulada com os sanitizers e passa o `shellcheck` em `firmware/*.sh` e `scripts/*.sh`. O `shellcheck` vem numa **versão fixa** (`shellcheck-py`, pelo `uvx`): o do `apt` do Ubuntu era o 0.9, que acusava um `A && B || C` que o 0.11 local não via, e a CI falhou por isso. O `spi_core.asm` e o `pru_main.c` precisam do `clpru` (proprietário, da TI): ficam de fora, e o simulador `tests/apoio/pru_sim.py` cobre a lógica do assembly.
* **interface:** `scripts/ci.sh interface 1/2` e `2/2`, em dois jobs paralelos (era o mais longo: ~3 min de pytest em 4 núcleos): instala o extra `gui-dev` (PySide6, pyqtgraph e pytest-qt) e as bibliotecas do sistema que o Qt usa sem tela (só as que faltam na imagem), e roda os testes da interface (`tests/gui/` e `tests/dados/`; os de desempenho só com `--desempenho`), da arquitetura (o motor e a camada de dados sem o Qt) e da marca. Os outros jobs não instalam o Qt: o motor não depende dele.

Para o CI *impedir* um merge que quebra algo, o resultado precisa ser exigido nas configurações do repositório (**Settings → Rules → Rulesets** ou **Branches → Branch protection rule**, na branch `main`): marcar *Require a pull request before merging* e *Require status checks to pass before merging*, e escolher os checks `testes (Python 3.10)`, `testes (Python 3.13)` e `firmware (C do ARM e scripts de shell)` (eles só aparecem na lista depois da primeira execução do workflow).

Os testes não precisam de hardware nem de arquivos `.bin` do repositório (`*.bin` está no `.gitignore`): eles geram suas próprias capturas sintéticas.

---

## 8. Receitas

**Adicionar uma flag ao `adc_tool`.** (1) `cli_adc_tool.montar_parser`: declare a flag; (2) leia-a em `modos.py` (ou em `contexto.resolver_contexto` se for sobre "o que é a captura"); (3) valide cedo — antes de abrir a captura — levantando `ErroSHAN`/`ErroUso`; (4) teste em `test_cli_adc_tool.py`; (5) documente em `docs/project-context.md` (`<pipeline_dsp_python>`).

**Novo tipo de perfil de sonda** (ex.: `polinomio`/`tabela` para temperatura — hoje não implementado). Em `sonda.py`: acrescente o tipo em `TIPOS_PERFIL_SUPORTADOS`, valide os campos em `carregar_perfil_sonda`, trate-o em `PerfilSonda.ganho_em`, e decida em `contexto.aplicar_correcao_sondas` a quais grandezas se aplica. Teste em `test_sonda.py`.

**Novo campo no cabeçalho do `.bin`.** Firmware (`modulos/cabecalho.h`: a struct e o `CABECALHO_VERSAO`) → um `Campo` na tabela de `formato_shan.py` (uma versão nova é uma entrada a mais em `LEIAUTES`; os `_FORMATO_CABECALHO_Vn` saem dela) → `CabecalhoArquivo` e, se for mostrado, uma parte do `RESUMO` em `cabecalho.py` → fixture (`montar_cabecalho` em `tests/apoio/capturas_sinteticas.py`) → rode `test_contrato_firmware.py`, que aponta qualquer divergência de layout. Leitores **nunca** assumem a versão mais nova: o formato antigo continua suportado.

**Novo script executável** (qualquer `.py` com `if __name__ == "__main__"`). Primeira linha `#!/usr/bin/env -S uv run --script`, logo abaixo o bloco PEP 723 (`# /// script` ... `# ///`) com as dependências e `chmod +x`; o `test_dependencias.py` acusa o que faltar. Assim `uv run arquivo.py` e `./arquivo.py` funcionam sem instalar nada. Se a lógica for de biblioteca, ela vai para o pacote e o script fica fino (como os de `scripts/`).

**Novo módulo.** Escolha a camada pela regra "só importo camadas menores"; registre-o em `CAMADAS` (`tests/test_arquitetura.py`) e na tabela da seção 3; escreva o `"""docstring"""` dizendo de quem depende.

**Nova ferramenta de análise** (como `--harmonicos` ou `--bandas-iec`). O cálculo vai num módulo de camada 1 ou 2, sem I/O nem impressão, com um resultado em dataclass (ver `harmonicos.py`). Em `modos`: uma função `_analisar_x(args, ctx, por_canal_tensao, fs_efetiva, resultados)` que guarda o resultado em `resultados["canais"][canal]["x"]` e imprime o resumo por `log.info`; a validação das flags em `_validar_parametros`. Em `exportacao`: o CSV (`exportar_csv`) e a conversão para o `.mat` (`_para_mat`). Em `cli_adc_tool`: a flag, no grupo "Análise para pesquisa e exportação". Teste com um sinal sintético de resposta conhecida e um teste pela CLI em `tests/motor/test_analise_pesquisa.py`.

**Nova figura do relatório.** Em `report/gerar_figuras.py`, escreva uma função `nome(estilo) -> Resultado` com `@figura("nome", "descrição")`: crie a figura com `estilo.nova_figura(proporcao)`, use as cores de `COR` (o texto sempre em tinta, nunca na cor da série), os rótulos de `estilo.t(...)` (acrescente as chaves em `TEXTOS`, em `pt` e `en`) e formate números com `estilo.num`/`estilo.qty` (vírgula decimal em português). Os dados vêm do projeto (perfis, capturas, pacote), nunca copiados à mão; números que o texto vai citar voltam em `Resultado.macros` e viram `report/figures/nome.tex`. Teste a lógica (ajustes, contas) em `tests/test_relatorio.py`. O script fica fora do pacote de propósito: é código do relatório, não biblioteca, e por isso pode usar matplotlib à vontade (o logging vai pelo logger `supraharmonicos.relatorio`, que herda o formato do console).

**Nova etapa no pipeline de plotagem.** Uma função `_nome_da_etapa` em `modos.py`, chamada na ordem certa em `executar_plotagem`; se mexe no sinal, pense onde ela entra em relação à correção de sonda e ao filtro.

**Novo tipo de vista na interface.** Um `TipoDeVista` em `sh_analyzer_gui/dados/tipos_de_vista.py` (o nome, o ícone, a ajuda, a classe do widget e a das opções, a ação do menu e o desenhista das figuras); a classe do widget herda de `VistaLigada` (ou de `VistaBase`, `areas/analise/vista_base.py`, o contrato comum: o tipo, a barra, as anotações, a imagem e a ajuda). `tests/gui/test_gui_contrato_das_vistas.py` a abre e confere o contrato sem mudança no teste. Uma vista grande vai em partes, como a de tempo (`partes_do_tempo/`: a barra, a interação, os pedidos à cadeia e o desenho, um mixin cada).

**Novo gráfico / backend.** Só em `plotagem.py` (ou `escrita_perfil.gerar_grafico`), com `matplotlib` importado ali.

---

## 9. Checklist de PR

- [ ] `scripts/ci.sh rapido` verde (e `scripts/ci.sh` completo se mexeu em sonda/calibração/CLI ou no firmware)
- [ ] Sem `print`, sem `SystemExit`, sem importar camada superior
- [ ] Caminho quente: sem laço por amostra, sem cópia desnecessária, sem materializar a captura
- [ ] Teste novo para o comportamento novo/corrigido
- [ ] Mudou formato do cabeçalho ou constante espelhada no firmware? Lado C e `test_contrato_firmware.py` no mesmo PR
- [ ] Mudou flag ou comportamento visível? Atualize `docs/project-context.md`

---

## 10. Histórico: como esta estrutura nasceu

Antes, a lógica estava em dois arquivos: `adc_tool.py` (~2950 linhas, `main()` de ~400 linhas com funções aninhadas) e `gerar_perfil_sonda.py` (que importava o primeiro via `sys.path`). A refatoração foi feita em cinco passos, **preservando flags, saídas e códigos de saída**: (1) `main()` fatiado em modos e etapas; (2) `SystemExit` → `ErroSHAN`; (3) pacote em camadas + entradas finas; (4) `print` → `logging`; (5) `pyproject.toml`, testes unitários, contrato C↔Python e teste de arquitetura.

Verificação: 61 execuções da CLI (flags, modos, erros) comparadas antes/depois — stdout, stderr, código de saída e *hash* dos arquivos gerados. 57 idênticas byte a byte; 4 mudaram **de propósito**, só no texto de mensagens, para unificar a convenção `Aviso:`/`Erro:`:

| Caso | Antes | Depois |
|---|---|---|
| CRC do cabeçalho errado | `  ⚠️  CRC-32 do cabeçalho NÃO confere ...` (stderr, sem prefixo) | `Aviso: CRC-32 do cabeçalho NÃO confere ...` |
| `.bin` truncado | `Erro ao abrir '...'` | `Erro: falha ao abrir '...'` |
| Canal de corrente sem perfil | `  Canal 1: canal de corrente sem sonda/perfil resolvido ...` (stderr, sem prefixo) | `Aviso: canal 1 é de corrente mas não tem sonda/perfil resolvido ...` |
| Perfil gerado que não recarrega | `Erro: ... via adc_tool.py -- Erro: 'faixa_freq_valida_hz' ...` (prefixo duplicado) | `Erro: ... via adc_tool.py -- 'faixa_freq_valida_hz' ...` |

Efeitos colaterais benéficos: `--export-hdf5`/`-c` não importam mais `matplotlib`; `PerfilSonda.silenciar_aviso_fora_da_faixa()` substitui um acesso a atributo privado que o gráfico do gerador fazia.
