"""O h5py nos testes, com os tipos que o pyright confere. O ``arquivo["nome"]`` do h5py pode ser um grupo, um dataset ou
um tipo, e o ``.attrs["nome"]``, um valor de vários tipos (o número, o texto, o vetor, o vazio): aqui, cada um é o que o
teste espera, e o teste falha na hora, com o nome, se não é."""

from typing import Any

import h5py


def dataset(pai: h5py.Group, nome: str) -> h5py.Dataset:
    """O dataset ``nome`` de um arquivo ou grupo."""
    achado = pai[nome]
    assert isinstance(achado, h5py.Dataset), f"{nome} não é um dataset do HDF5"
    return achado


def grupo(pai: h5py.Group, nome: str) -> h5py.Group:
    """O grupo ``nome`` de um arquivo ou grupo."""
    achado = pai[nome]
    assert isinstance(achado, h5py.Group), f"{nome} não é um grupo do HDF5"
    return achado


def atributo(dono: h5py.Group | h5py.Dataset, nome: str) -> Any:
    """O atributo ``nome``, como o h5py o devolve (o teste compara, itera ou converte)."""
    return dono.attrs[nome]
