"""Os itens de gráfico da interface, sobre o PyQtGraph: o ``TracoLOD`` (um canal de qualquer tamanho, pela pirâmide)
e, nas próximas fases, os cursores, a legenda de chips e as vistas (docs/gui-plan.md, seções 6 e 9).

Importar o pacote aplica os remendos no PyQtGraph (``remendos.py``): todo gráfico do aplicativo passa por aqui."""

from .remendos import remendar

remendar()
