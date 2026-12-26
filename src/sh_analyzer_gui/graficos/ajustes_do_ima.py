"""O que o ímã e os passos de ângulo fazem, como o usuário deixou (docs/plan-v1.5.md, IMA-04 e ANG-01): ligados ou não,
o raio, o passo, e os pontos de cada tipo de vista. Um só para o aplicativo (:func:`ajustes`), guardado nas preferências.

* **Ligado, o raio e o ângulo** valem em todas as vistas: a chave do rodapé é uma só.
* **Os pontos** e **de quem são os zeros** ficam por tipo de vista: no tempo, os da onda; no espectro, os picos.
* **De fábrica:** o ímã ligado, só com os zeros e os picos da fundamental (os picos, no espectro) e os pontos dos
  desenhos; o ângulo ligado, de 15 em 15 graus.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field, replace

from PySide6.QtCore import QObject, Signal

from ..configuracao import gravar, ler_texto
from ..dados.pontos_da_onda import TIPOS_DE_REFERENCIA, Referencia
from ..idioma import N_
from .ima import RAIO_MAXIMO, RAIO_MINIMO, RAIO_PADRAO
from .pontos_do_desenho import GRUPOS as DOS_DESENHOS

CHAVE = "graficos/ima"
CHAVE_ANTIGA = "anotacoes/grudar_no_dado"  # o "Grudar no dado" da barra de anotação, até a v1.4.8

DA_ONDA = {
    "tempo": {
        "zeros": N_("Zeros"),
        "picos": N_("Picos"),
        "angulos": N_("Ângulos"),
        "picos_do_sinal": N_("Picos do sinal"),
        "amostras": N_("Amostras"),
        "cruzamentos": N_("Cruzamento de dois traços"),
        "niveis": N_("Cruzamento com um nível"),
        "eventos": N_("Começo e fim dos eventos"),
    },
    "espectro": {
        "picos": N_("Picos"),
        "harmonicos": N_("Múltiplos da fundamental"),
        "bandas": N_("Centro das bandas de 200 Hz"),
    },
}
"""Os pontos do sinal que cada tipo de vista oferece, com o nome de cada um."""
NOMES_DOS_DESENHOS = {
    "pontas": N_("Pontas, cantos e meios"),
    "centros": N_("Centros e quadrantes"),
    "intersecoes": N_("Interseções"),
    "perpendicular": N_("Perpendicular e tangente"),
    "proximo": N_("O ponto mais perto"),
}
DE_FABRICA = {
    "tempo": ("zeros", "picos", "pontas", "centros", "intersecoes"),
    "espectro": ("picos", "pontas", "centros", "intersecoes"),
}
PASSOS = (5.0, 10.0, 15.0, 22.5, 30.0, 45.0, 90.0)
PASSO_PADRAO = 15.0


@dataclass(frozen=True)
class DaVista:
    """O que o ímã pega num tipo de vista."""

    pontos: frozenset[str]
    referencia: Referencia = field(default_factory=Referencia)
    passo_da_onda: float = 30.0  # de quantos em quantos graus vão os ângulos da onda


SEM_PONTOS = DaVista(frozenset())


def _de_fabrica(tipo: str) -> DaVista:
    return DaVista(frozenset(DE_FABRICA[tipo]))


class AjustesDoIma(QObject):
    """``mudou()``: qualquer um deles mudou."""

    mudou = Signal()

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self.ligado, self.raio = True, RAIO_PADRAO
        self.angulo_ligado, self.passo, self.do_anterior = True, PASSO_PADRAO, False
        self._por_vista = {tipo: _de_fabrica(tipo) for tipo in DA_ONDA}
        self._ler()

    # ------------------------------------------------------------------ ler e gravar

    def _ler(self) -> None:
        try:
            salvo = json.loads(ler_texto(CHAVE, "") or "{}")
        except ValueError:
            salvo = {}
        if not isinstance(salvo, dict):
            salvo = {}
        if not salvo and ler_texto(CHAVE_ANTIGA) == "sim":  # quem usava o "Grudar no dado" continua com ele
            for tipo, ponto in (("tempo", "amostras"), ("espectro", "picos")):
                self._por_vista[tipo] = replace(self._por_vista[tipo], pontos=self._por_vista[tipo].pontos | {ponto})
        self.ligado = _sim(salvo.get("ligado"), True)
        self.raio = int(_entre(salvo.get("raio"), RAIO_MINIMO, RAIO_MAXIMO, RAIO_PADRAO))
        self.angulo_ligado = _sim(salvo.get("angulo_ligado"), True)
        self.passo = _entre(salvo.get("passo"), 1.0, 90.0, PASSO_PADRAO)
        self.do_anterior = _sim(salvo.get("do_anterior"), False)
        vistas = salvo.get("vistas")
        for tipo, dados in vistas.items() if isinstance(vistas, dict) else ():
            if tipo in self._por_vista and isinstance(dados, dict):
                self._por_vista[tipo] = _da_vista(tipo, dados)

    def _gravar(self) -> None:
        vistas = {
            tipo: {
                "pontos": sorted(v.pontos),
                "referencia": v.referencia.tipo,
                "ordem": v.referencia.ordem,
                "corte_hz": v.referencia.corte_hz,
                "passo_da_onda": v.passo_da_onda,
            }
            for tipo, v in self._por_vista.items()
            if v != _de_fabrica(tipo)
        }
        dados = {
            "ligado": self.ligado,
            "raio": self.raio,
            "angulo_ligado": self.angulo_ligado,
            "passo": self.passo,
            "do_anterior": self.do_anterior,
            "vistas": vistas,
        }
        gravar(CHAVE, json.dumps(dados, sort_keys=True))
        self.mudou.emit()

    # ------------------------------------------------------------------ mudar

    def ligar(self, ligado: bool) -> None:
        if ligado != self.ligado:
            self.ligado = bool(ligado)
            self._gravar()

    def definir_raio(self, raio: int) -> None:
        raio = int(min(max(raio, RAIO_MINIMO), RAIO_MAXIMO))
        if raio != self.raio:
            self.raio = raio
            self._gravar()

    def ligar_o_angulo(self, ligado: bool) -> None:
        if ligado != self.angulo_ligado:
            self.angulo_ligado = bool(ligado)
            self._gravar()

    def definir_passo(self, passo: float) -> None:
        """O passo dos ângulos, em graus (de 1 a 90)."""
        passo = float(passo)
        if not 1.0 <= passo <= 90.0:
            raise ValueError(f"o passo do ângulo vai de 1 a 90 graus: {passo!r}")
        if passo != self.passo:
            self.passo = passo
            self._gravar()

    def outro_passo(self, quantos: int) -> None:
        """O passo ``quantos`` lugares adiante na lista (a roda do mouse na chave do rodapé)."""
        passos = sorted({*PASSOS, self.passo})
        i = passos.index(self.passo) + quantos
        self.definir_passo(passos[min(max(i, 0), len(passos) - 1)])

    def contar_do_anterior(self, ligado: bool) -> None:
        if ligado != self.do_anterior:
            self.do_anterior = bool(ligado)
            self._gravar()

    # ------------------------------------------------------------------ por tipo de vista

    def da_vista(self, tipo: str) -> DaVista:
        """O que o ímã pega nas vistas do ``tipo`` (nada, nas que não têm pontos)."""
        return self._por_vista.get(tipo, SEM_PONTOS)

    def ligar_o_ponto(self, tipo: str, ponto: str, ligado: bool) -> None:
        v = self._por_vista[tipo]
        pontos = v.pontos | {ponto} if ligado else v.pontos - {ponto}
        self.mudar_a_vista(tipo, pontos=pontos)

    def mudar_a_vista(self, tipo: str, **campos) -> None:
        nova = replace(self._por_vista[tipo], **campos)
        if nova != self._por_vista[tipo]:
            self._por_vista[tipo] = nova
            self._gravar()


def _sim(valor, padrao: bool) -> bool:
    return valor if isinstance(valor, bool) else padrao


def _entre(valor, minimo: float, maximo: float, padrao: float) -> float:
    if isinstance(valor, bool) or not isinstance(valor, (int, float)) or not minimo <= valor <= maximo:
        return padrao
    return float(valor)


def _da_vista(tipo: str, dados: dict) -> DaVista:
    """O gravado de um tipo de vista; o que não valer fica no de fábrica."""
    fabrica, pontos = _de_fabrica(tipo), dados.get("pontos")
    conhecidos = {*DA_ONDA[tipo], *DOS_DESENHOS}
    try:
        referencia = Referencia(
            dados.get("referencia", "fundamental"), dados.get("ordem", 3), dados.get("corte_hz", 2000.0)
        )
    except (ValueError, TypeError):
        referencia = Referencia()
    return DaVista(
        frozenset(p for p in pontos if p in conhecidos) if isinstance(pontos, list) else fabrica.pontos,
        referencia,
        _entre(dados.get("passo_da_onda"), 1.0, 180.0, fabrica.passo_da_onda),
    )


_ajustes: AjustesDoIma | None = None


def ajustes() -> AjustesDoIma:
    """Os do aplicativo (lidos das preferências no primeiro uso)."""
    global _ajustes
    if _ajustes is None:
        _ajustes = AjustesDoIma()
    return _ajustes


def esquecer() -> None:
    """Larga os de agora: o próximo uso lê as preferências de novo (o "redefinir" e os testes)."""
    global _ajustes
    _ajustes = None


__all__ = [
    "DA_ONDA",
    "NOMES_DOS_DESENHOS",
    "PASSOS",
    "TIPOS_DE_REFERENCIA",
    "AjustesDoIma",
    "DaVista",
    "ajustes",
    "esquecer",
]
