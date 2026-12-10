"""Os testes da interface com o Qt (sem tela): o que cada um precisa está em ``apoio/qt_dos_testes.py``."""

from qt_dos_testes import (  # noqa: F401 (as fixtures e o gancho valem para os testes desta pasta)
    _apagar_os_widgets_do_teste,
    _coletar_os_textos_sem_traducao,
    config_limpa,
    pytest_fixture_post_finalizer,
)
