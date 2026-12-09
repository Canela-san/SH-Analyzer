# 0001 — A interface em PySide6 com Qt Widgets

- **Data:** 12/11/2026 · **Estado:** aceita

**Contexto.** A interface precisava reaproveitar o motor em Python (`supraharmonicos`) sem ponte, desenhar sinais de
horas com fluidez e caber no trabalho de uma pessoa. A comparação do `docs/gui-plan.md` (seção 5) pesou o PySide6
com Qt Widgets, o PySide6 com QML, uma interface web (Tauri ou Electron) com o Python ao lado, o Dear PyGui e o
Flutter ou o Avalonia; o PySide6 com Qt Widgets somou mais (171 pontos, contra 141 do segundo).

**Decisão.** PySide6 (Qt 6, LGPLv3), versão mínima 6.8 (a LTS), com Qt Widgets, o estilo Fusion de base e a aparência
inteira vinda dos tokens do tema (a `QPalette` e a folha QSS geradas deles; os componentes que fazem a cara do
aplicativo pintados com `QPainter`). Não o PyQt6: ele é GPL e obrigaria a interface a ser GPL.

**Consequências.**
- As bibliotecas do Qt vão no instalador como arquivos separados (o que a LGPLv3 pede), com o aviso em
  `empacotamento/AVISOS.txt`.
- Na Python 3.10 e 3.11 o PySide6 fica abaixo do 6.12 (o 6.12.0 tira uma referência do `None` a cada chamada sem
  retorno, e ali a interface morria em minutos); o `tests/test_gui_pyside.py` cobrava, até o mínimo subir para a 3.13 (09/12/2026).
- A beleza vem do sistema de design, e não do toolkit: cada componente novo segue os tokens (`tema/`).
