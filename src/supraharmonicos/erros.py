"""Exceções do SH-Analyzer.

Convenção para quem for contribuir
----------------------------------
Código de biblioteca (tudo em ``supraharmonicos`` exceto os módulos ``cli_*``)
NUNCA chama ``sys.exit``/``raise SystemExit`` nem ``print`` direto para erros:
levanta uma exceção desta hierarquia. Quem decide o que fazer com ela é a
borda do programa (``cli_adc_tool.main``/``cli_gerar_perfil.main``), que
imprime ``Erro: <mensagem>`` no stderr e devolve o código de saída 1 (ou
dispara ``parser.error`` -> código 2 para :class:`ErroUso`).

A mensagem NÃO leva o prefixo ``"Erro: "`` -- ele é colocado pela CLI. Assim a
mesma exceção pode ser reaproveitada como texto de um aviso (``"Aviso: pulando
... -- <mensagem>"``) sem gambiarra de remover prefixo.
"""


class ErroSHAN(Exception):
    """Erro esperado e explicável ao usuário (arquivo ruim, flag inválida,
    perfil de sonda inconsistente...). A mensagem é o texto final, em
    português, já com o contexto necessário (caminho do arquivo, nome da
    flag, valor recebido).

    ``o_que_fazer``: o passo que resolve, quando a mensagem já não o diz ("use
    o Welch"). ``ajuda``: a seção do guia que explica (o ``{#id}`` dela), para a
    interface abrir. ``str()`` junta a mensagem e o passo."""

    def __init__(self, mensagem: object = "", *resto: object, o_que_fazer: str = "", ajuda: str = ""):
        super().__init__(mensagem, *resto)
        self.mensagem, self.o_que_fazer, self.ajuda = str(mensagem), o_que_fazer, ajuda

    def __str__(self) -> str:
        if not self.o_que_fazer:
            return super().__str__()
        return f"{self.mensagem.rstrip('.')}. {self.o_que_fazer}"


class ErroUso(ErroSHAN):
    """Combinação inválida de argumentos de linha de comando (modos
    incompatíveis, flag obrigatória ausente...). A CLI trata como
    ``parser.error`` (mensagem de uso + código de saída 2) em vez de um erro
    comum (código 1)."""


class Cancelado(Exception):
    """Uma conta longa foi interrompida a pedido: o ``cancelado()`` que quem chamou passou devolveu verdadeiro.

    Não é um erro e não herda de :class:`ErroSHAN`: quem cancelou sabe que cancelou, e nada vira mensagem."""


def conferir_cancelamento(cancelado) -> None:
    """Levanta :class:`Cancelado` se ``cancelado`` (uma função sem argumentos, ou None) devolver verdadeiro."""
    if cancelado is not None and cancelado():
        raise Cancelado()
