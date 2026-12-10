"""Os testes dos ``dados/`` da interface, que rodam sem o Qt; os poucos que abrem um widget o pedem (``importorskip``) e
usam o mesmo conftest dos de ``tests/gui/``."""

from qt_dos_testes import (  # noqa: F401 (as fixtures e o gancho valem para os testes desta pasta)
    _apagar_os_widgets_do_teste,
    _coletar_os_textos_sem_traducao,
    config_limpa,
    pytest_fixture_post_finalizer,
)
