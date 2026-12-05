# 0002 — Os gráficos no PyQtGraph, sobre uma pirâmide mín/máx

- **Data:** 12/11/2026 · **Estado:** aceita

**Contexto.** Uma captura de 1 h a 400 kS/s tem 1,44 bilhão de amostras. Medido em 12/11/2026
(`scripts/benchmarks/plotagem_gui.py`, i7-7700HQ, sem GPU): o Matplotlib levava 178 ms por quadro com 1 M pontos e
1,5 s com 10 M; o PyQtGraph, 74 ms com 1 M pontos crus. O gargalo não era a biblioteca, e sim desenhar mais pontos
do que a tela tem colunas.

**Decisão.** Duas camadas próprias: os dados numa pirâmide mín/máx (M4) em disco, que devolve qualquer janela em
1 600 colunas em ~0,12 ms (construção a ~308 M amostras/s, 7,1 % do arquivo de espaço extra); o desenho num item
próprio (`TracoLOD`) sobre o PyQtGraph, a banda densa como um polígono e a linha de 1 px de perto. O Matplotlib fica
só na exportação das figuras (SVG, PDF, EPS, PGF, PNG, TIFF), onde a qualidade de impressão manda.

**Consequências.**
- A navegação é imediata em qualquer zoom, mesmo em capturas de horas; a pirâmide vai para o cache.
- Duas pilhas de desenho: o que a tela mostra e o que a figura exporta precisam concordar (os testes das Figuras
  conferem).
- Uma troca do PyQtGraph mexe só no item de desenho e nos eixos (`graficos/`).
