"""Os ganchos do MkDocs: as docstrings do motor usam as referências do Sphinx (``:func:`x```), que o Markdown mostraria cruas."""

import re

REFERENCIA = re.compile(r":(?:func|class|data|meth|attr|mod|exc):(?=<code>)")


def on_page_content(html: str, **_resto) -> str:
    return REFERENCIA.sub("", html)
