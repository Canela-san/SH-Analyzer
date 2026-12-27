# As decisões de arquitetura (ADRs)

Cada decisão que pesa no projeto inteiro fica num registro curto: o contexto, a decisão e as consequências. Uma
decisão não se apaga: uma nova a substitui e diz qual. O roteiro do que falta é o [`docs/master-plan.md`](../master-plan.md).

| Nº | Decisão | Data |
|---|---|---|
| [0001](0001-pyside6-not-pyqt6.md) | A interface em PySide6 (Qt 6, LGPLv3) com Qt Widgets, e não o PyQt6 | 12/11/2026 |
| [0002](0002-pyqtgraph-with-minmax-pyramid.md) | Os gráficos no PyQtGraph, sobre uma pirâmide mín/máx em disco; o Matplotlib só na exportação | 12/11/2026 |
| [0003](0003-polyform-noncommercial-license.md) | A licença PolyForm Noncommercial 1.0.0 a partir da v1.0 | 29/11/2026 |
| [0004](0004-shan-capture-header.md) | O cabeçalho binário "SHAN" em cada captura, versionado, com o CRC das amostras | 14/09/2026 |
| [0005](0005-portuguese-identifiers.md) | Os identificadores e os textos em português; as pastas e os documentos com nomes em inglês | desde o início |
| [0006](0006-window-ready-before-showing.md) | A janela aparece já pronta, com a tela de carregamento num processo à parte | 03/12/2026 |
| [0007](0007-layered-figure-page.md) | A página das Figuras em camadas: o Matplotlib desenha cada uma, e o Qt as empilha | 26/12/2026 |
