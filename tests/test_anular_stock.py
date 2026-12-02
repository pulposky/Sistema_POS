# eliminar_factura con una conexión falsa: anula y devuelve stock en una sola transacción.
# Ejecutar: .venv\Scripts\python tests\test_anular_stock.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from models import ventasModel


class CursorFalso:
    def __init__(self, bd):
        self.bd, self.rowcount = bd, 0

    def execute(self, sql, params=()):
        if self.bd.falla and sql.lstrip().startswith('UPDATE producto'):
            raise RuntimeError('falla')
        if sql.lstrip().startswith('UPDATE venta'):
            turno, id_venta = params
            if self.bd.estado == 'ACTIVA':
                self.bd.estado, self.bd.turno = 'ANULADA', turno
                self.rowcount = 1
        elif sql.lstrip().startswith('UPDATE producto'):
            id_venta, idp, _ = params
            self.bd.stock[idp] += sum(c for p, c in self.bd.lineas if p == idp)

    def close(self):
        pass


class BDFalsa:
    def __init__(self, falla=False):
        self.stock, self.lineas = {1: 10, 2: 5}, [(1, 3), (2, 2)]
        self.estado, self.turno = 'ACTIVA', None
        self.falla = falla
        self.confirmada = self.revertida = False

    def cursor(self, **_):
        return CursorFalso(self)

    def commit(self):
        self.confirmada = True

    def rollback(self):
        self.revertida = True

    def close(self):
        pass


def correr(bd, *args, **kw):
    ventasModel.conectar = lambda: bd
    return ventasModel.eliminar_factura(*args, **kw)


def test_devolver_todo():
    bd = BDFalsa()
    assert correr(bd, 7, [1, 2], 4) is True
    assert bd.stock == {1: 13, 2: 7} and bd.estado == 'ANULADA' and bd.turno == 4 and bd.confirmada


def test_no_devolver():
    bd = BDFalsa()
    assert correr(bd, 7) is True and correr(BDFalsa(), 7, []) is True
    assert bd.stock == {1: 10, 2: 5} and bd.estado == 'ANULADA' and bd.turno is None


def test_devolver_una_linea():
    bd = BDFalsa()
    assert correr(bd, 7, [2]) is True
    assert bd.stock == {1: 10, 2: 7}


def test_devolver_ids_repetidos_no_duplica():
    bd = BDFalsa()
    bd.lineas = [(1, 3), (1, 2), (2, 2)]
    assert correr(bd, 7, [1, 1]) is True
    assert bd.stock == {1: 15, 2: 5}


def test_falla_revierte():
    bd = BDFalsa(falla=True)
    assert correr(bd, 7, [1]) is False
    assert bd.revertida and not bd.confirmada


def test_ya_anulada_no_devuelve_stock():
    bd = BDFalsa()
    bd.estado = 'ANULADA'
    assert correr(bd, 7, [1, 2]) is False
    assert bd.stock == {1: 10, 2: 5} and bd.revertida


for nombre, f in list(globals().items()):
    if nombre.startswith('test_'):
        f()
print("OK")
