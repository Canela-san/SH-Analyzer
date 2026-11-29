## Instalar

**Ubuntu, Pop!_OS e Debian** (Ubuntu 22.04 ou mais novo, Debian 12 ou mais novo): num terminal, uma vez só:

```bash
sudo wget -qO /usr/share/keyrings/sh-analyzer.gpg https://canela-san.github.io/SH-Analyzer/sh-analyzer.gpg
sudo wget -qO /etc/apt/sources.list.d/sh-analyzer.sources https://canela-san.github.io/SH-Analyzer/sh-analyzer.sources
sudo apt update
sudo apt install sh-analyzer
```

Depois disso, o SH-Analyzer aparece no menu de aplicativos. As versões novas chegam pelo Atualizador de Programas do sistema (ou com `sudo apt upgrade`). Também dá para instalar só o `.deb` desta página, com dois cliques: ele já configura o repositório para as próximas versões.

**Windows 10 e 11** (64 bits): baixe e abra o `sh-analyzer-…-windows-x64.exe`. Ele instala para o seu usuário, sem pedir o administrador, e cria o atalho na área de trabalho. O instalador ainda não é assinado, então o Windows pode mostrar "O Windows protegeu o computador". Nesse caso, clique em **Mais informações → Executar assim mesmo**. As versões seguintes são oferecidas pelo próprio aplicativo, que as instala com um clique.

**Outras distribuições Linux:** use a pasta do `.tar.gz`. Descompacte-a e rode o `sh-analyzer-gui` de dentro dela.

Para conferir o que baixou, as somas SHA-256 de cada arquivo estão no `SHA256SUMS`.

## O que há de novo

A v1.0.1 corrige um erro que podia aparecer ao fechar a janela no meio de uma exportação automática (a "Manter exportada" das Figuras).

A v1.0 é a versão completa do SH-Analyzer: as figuras editáveis com o mouse, os painéis lado a lado ou por cima e a aparência do seu jeito.

- **As figuras, direto na página:**
  - escolher, arrastar, esticar e escrever no lugar qualquer elemento (a legenda, os nomes dos eixos, o rótulo, as anotações, o inset), com as guias, a régua em mm e o zoom;
  - todos os tipos de vista viram painel; a imagem (a foto da bancada, o esquema) também; a grade com os pesos, o vão e as células vazias;
  - a composição livre (a prancheta): os painéis em qualquer lugar da página, com o Shift e o mouse;
  - o estilo inteiro: as paletas para daltonismo e para o cinza, as escalas log, o título do painel, os textos livres com seta, a legenda (colunas, moldura, ordem), os modelos de figura e "aplicar a todas";
  - a conferência antes de exportar acusa a letra pequena, a linha fina, o raster baixo, as cores que se confundem, os textos sobrepostos e o eixo sem a unidade, com o "Corrigir";
  - o LaTeX de verdade no texto, quando ele está instalado.
- **O vetorial num gesto:** o Ctrl+E sem diálogo, arrastar a página para fora do aplicativo, copiar como PDF, "manter exportada", "exportar todas" e os perfis de revista (IEEE, Elsevier, FAPESP, slide); e o **pgfplots**, com o código e os dados em tabela editáveis no LaTeX.
- **A janela:**
  - os painéis lado a lado ou por cima, com o alfinete, a opacidade e as abas que viram janelas;
  - o modo foco, as disposições salvas, o histórico do desfazer, os atalhos que se trocam e a escala da interface;
  - a busca (Ctrl+K) acha as vistas, os traços, as anotações e as páginas do caderno;
  - a cor de acento, o alto contraste, a troca de tema instantânea e a opção de reabrir o último projeto.
- **As anotações:** a lista de todas, o alvo que gruda no dado, a medida (o RMS, o pico a pico, a frequência) e os estilos salvos; copiar e colar entre vistas.
- **O caderno de notas:** as fórmulas, a exportação em PDF e em HTML, a página do projeto, as tabelas que se alinham sozinhas (o Tab anda nas células) e "citada em N páginas" no Inspetor.
- **A aquisição:** o resumo de cada canal calculado na placa, muito mais rápido (`ler_adc resumo`), e o OpenGL opcional nos gráficos.

Os projetos da v1.0 usam o formato 9: a v0.9.1 não os abre (ela pede para atualizar o aplicativo).

A partir da v1.0, o SH-Analyzer é distribuído sob a **PolyForm Noncommercial 1.0.0**: livre para pesquisa, ensino e uso pessoal; o uso comercial pede uma licença do autor. As versões anteriores continuam sob a MIT.
