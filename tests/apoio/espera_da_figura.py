"""A espera do redesenho da figura nos testes: o sinal que chega tem de ser o do gesto do teste."""

from contextlib import contextmanager


@contextmanager
def figura_redesenhada(qtbot, area, timeout: int):
    """Faz o gesto de dentro do ``with`` e espera a página com ele. Antes, espera a página parar: um desenho pedido antes
    (as pirâmides que ficaram prontas, a página que mudou de tamanho) e ainda em curso também emite a ``desenhada``, com
    a página de antes do gesto. Numa máquina lenta, era essa que o teste lia."""
    qtbot.waitUntil(
        lambda: area._desenhando is None and not area._de_novo and not area.espera.isActive(), timeout=timeout
    )
    with qtbot.waitSignal(area.desenhada, timeout=timeout):
        yield
