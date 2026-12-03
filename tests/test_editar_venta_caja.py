# Editar una venta mantiene cuadrada la caja (C2) y no exige stock por lo que no aumenta (M4).
# Ejecutar: .venv\Scripts\python tests\test_editar_venta_caja.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from models import actualizarDocumentosModel as m


class CursorFalso:
    def __init__(self, bd):
        self.bd, self.fila = bd, None

    def execute(self, sql, params=()):
        s = ' '.join(sql.split())
        if s.startswith('SELECT estado, id_apartado'):
            self.fila = self.bd.venta
        elif s.startswith('SELECT id_producto, cantidad FROM detalle_venta'):
            self.fila = self.bd.lineas
        elif s.startswith('SELECT estado FROM pos_turno_caja'):
            self.fila = {'estado': self.bd.turno}
        elif s.startswith('SELECT stock FROM producto'):
            self.fila = {'stock': self.bd.stock[params[0]]}
        elif s.startswith('UPDATE producto'):
            self.bd.stock[params[1]] += params[0]
        elif s.startswith('UPDATE venta'):
            self.bd.update = params

    def fetchone(self):
        return self.fila

    def fetchall(self):
        return self.fila

    def close(self):
        pass


class BDFalsa:
    def __init__(self, turno='ABIERTO', metodo='Efectivo', id_turno=3, stock=0, total=100.0, trans=0):
        self.turno, self.update, self.commits, self.rollbacks = turno, None, 0, 0
        self.stock = {1: stock}
        self.lineas = [{'id_producto': 1, 'cantidad': 1}]
        self.venta = {'estado': 'ACTIVA', 'id_apartado': None, 'total': total, 'metodo_pago': metodo,
                      'id_turno': id_turno, 'pago_efectivo': total - trans, 'pago_transferencia': trans}

    def cursor(self, **_):
        return CursorFalso(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        pass


def editar(bd, metodo, precio=100.0, cantidad=1):
    m.conectar = lambda: bd
    cab = {'fecha': '2026-01-01', 'metodo_pago': metodo, 'id_tercero': 1, 'notas': ''}
    return m.actualizar_documento('VENTA', 5, cab, [{'id': 1, 'cantidad': cantidad, 'precio': precio}])


def test_abierto_recalcula_pagos():
    bd = BDFalsa(metodo='Efectivo')
    assert editar(bd, 'Transferencia', 150)[0] and bd.update[-3:-1] == (0, 150.0)
    bd = BDFalsa(metodo='Transferencia')
    assert editar(bd, 'Efectivo', 80)[0] and bd.update[-3:-1] == (80.0, 0)
    bd = BDFalsa(metodo='Efectivo')
    assert editar(bd, 'Credito')[0] and bd.update[-3:-1] == (0, 0)


def test_mixto_conserva_transferencia_con_tope():
    bd = BDFalsa(metodo='Mixto', trans=30)
    assert editar(bd, 'Mixto', 120)[0] and bd.update[-3:-1] == (90.0, 30.0)
    bd = BDFalsa(metodo='Mixto', trans=30)
    assert editar(bd, 'Mixto', 20)[0] and bd.update[-3:-1] == (0.0, 20.0)


def test_turno_cerrado_rechaza_cambio_de_total_o_metodo():
    for metodo, precio in (('Efectivo', 150), ('Nequi', 100)):
        bd = BDFalsa(turno='CERRADO')
        ok, msg = editar(bd, metodo, precio)
        assert not ok and 'cerrado' in msg and bd.update is None and bd.rollbacks == 1
    bd = BDFalsa(turno='CERRADO')  # sin cambiar total ni método sí se puede (fecha, notas)
    assert editar(bd, 'Efectivo')[0] and bd.update[-3:-1] == (100.0, 0)


def test_venta_vieja_sin_turno_deja_pagos():
    bd = BDFalsa(id_turno=None)
    bd.venta['pago_efectivo'] = bd.venta['pago_transferencia'] = None
    assert editar(bd, 'Transferencia', 150)[0] and bd.update[-3:-1] == (None, None)


def test_metodo_libre_rechazado_pero_viejo_se_conserva():
    assert not editar(BDFalsa(), 'Cheque')[0]
    bd = BDFalsa(metodo='Cheque', id_turno=None)
    assert editar(bd, 'Cheque')[0]


def test_editar_notas_sin_stock_no_falla():  # M4
    assert editar(BDFalsa(stock=-1), 'Efectivo')[0]
    ok, msg = editar(BDFalsa(stock=-1), 'Efectivo', cantidad=2)
    assert not ok and 'Stock insuficiente' in msg


for nombre, f in list(globals().items()):
    if nombre.startswith('test_'):
        f()
print("OK")
