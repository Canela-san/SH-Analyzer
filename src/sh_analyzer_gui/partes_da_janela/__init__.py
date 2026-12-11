"""As partes da janela principal (EST-01 do docs/master-plan.md): cada módulo é um mixin de uma responsabilidade, e
a ``JanelaPrincipal`` (``sh_analyzer_gui/janela.py``) só os compõe. Os mixins não se importam entre si nem importam a
janela (``tests/test_arquitetura.py``): o que um usa do outro chega por ``self``."""
