"""Duas partes do SciPy ficam fora do pacote (DES-07), ~16 MB que nenhuma conta do aplicativo chama:

- o HiGHS, o resolvedor de programação linear, que o ``scipy.optimize`` importa no topo;
- o ``scipy.stats``, que o ``scipy.signal`` importa por uma função do ``find_peaks_cwt``.

Este hook, que o PyInstaller roda antes do aplicativo, põe no lugar delas módulos que só reclamam quando são usados. Quem
roda do código tem o SciPy inteiro."""

import sys
import types


class _Fora(type):
    """Um nome que não veio: os de dentro dele (os das enumerações do HiGHS, lidos na importação) existem; usar, não."""

    def __getattr__(cls, nome):
        if nome.startswith("__"):
            raise AttributeError(nome)
        membro = _Fora(f"{cls.__name__}.{nome}", (), {})
        setattr(cls, nome, membro)
        return membro

    def __call__(cls, *_a, **_k):
        raise NotImplementedError(f"esta parte do SciPy não vem no aplicativo instalado ({cls.__name__})")


class _ModuloFora(types.ModuleType):
    def __getattr__(self, nome):
        if nome.startswith("__"):
            raise AttributeError(nome)
        fora = _Fora(f"{self.__name__}.{nome}", (), {})
        setattr(self, nome, fora)
        return fora


for _nome in ("scipy.optimize._highspy._core", "scipy.stats"):
    sys.modules[_nome] = _ModuloFora(_nome)
