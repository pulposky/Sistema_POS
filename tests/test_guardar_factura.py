# Prueba de guardar_factura con una conexión falsa (no toca la base real).
# Ejecutar: .venv\Scripts\python tests\test_guardar_factura.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from models import ventasModel


class CursorFalso:
    def __init__(self, bd):
        self.bd, self.rowcount, self.lastrowid = bd, 0, 1

    def execute(self, sql, params=()):
        self.bd.sqls.append(sql)
        if 'INSERT INTO venta' in sql:
            self.bd.sql_venta, self.bd.venta = sql, params
        elif 'INSERT INTO detalle_venta' in sql:
            self.bd.detalles.append(params)
        elif sql.lstrip().startswith('UPDATE producto SET stock'):
            cant, idp = params[:2]
            ok = len(params) == 2 or self.bd.stock[idp] >= cant  # 2 parámetros: sin tope de stock
            if ok:
                self.bd.stock[idp] -= cant
            self.rowcount = int(ok)

    def close(self):
        pass


class BDFalsa:
    def __init__(self, stock):
        self.stock, self.sqls, self.detalles = stock, [], []
        self.confirmada = False

    def cursor(self, **_):
        return CursorFalso(self)

    def commit(self):
        self.confirmada = True

    def rollback(self):
        pass

    def close(self):
        pass


def correr(bd, factura, detalles):
    ventasModel.conectar = lambda: bd
    return ventasModel.guardar_factura(factura, detalles)


linea = lambda idp, cant: {'id_producto': idp, 'cantidad': cant, 'nombre': 'x', 'unidad': 'und', 'precio': 1, 'subtotal': cant}

# Venta directa con stock suficiente: descuenta.
bd = BDFalsa({1: 10})
assert correr(bd, {}, [linea(1, 3)]) == 1 and bd.stock[1] == 7 and bd.confirmada

# Sin stock suficiente: no guarda nada y el stock no queda negativo.
bd = BDFalsa({1: 2})
assert correr(bd, {}, [linea(1, 3)]) is None and bd.stock[1] == 2 and not bd.confirmada

# limite_venta ya no se toca.
assert not any('limite_venta' in s for s in bd.sqls)

# --- Presentaciones ---
from controllers import ventasController as vc

# 2 cajas x10 con stock 25: descuenta 20 y el detalle va en unidad mínima.
caja = dict(linea(1, 2), factor=10, precio=45000, subtotal=90000)
bd = BDFalsa({1: 25})
assert correr(bd, {}, [caja]) == 1 and bd.stock[1] == 5
_, _, cant_det, precio_det, sub_det = bd.detalles[0]
assert cant_det == 20 and precio_det == 4500 and sub_det == 90000

# 3 cajas x10 con stock 25: no alcanza, nada cambia.
bd = BDFalsa({1: 25})
assert correr(bd, {}, [dict(caja, cantidad=3)]) is None and bd.stock[1] == 25

# Aviso de stock en pantalla cuenta el factor.
assert vc.obtener_stock_restante({'stock': 25, 'cantidad': 3, 'factor': 10}) == -5

# Cambiar a Caja x10 con descuento manual del 10 %.
fila = {'precio': 4500, 'precio_unidad': 4500, 'precio_original': 4500, 'precio_original_unidad': 4500,
        'cantidad': 2, 'descuento': 10, 'unidad': 'UND', 'factor': 1,
        'presentaciones': [{'nombre': 'UND', 'factor': 1}, {'nombre': 'Caja x10', 'factor': 10}]}
vc.cambiar_presentacion(fila, 10)
assert fila['precio'] == 45000 and fila['subtotal'] == 81000 and fila['unidad'] == 'Caja x10'
vc.cambiar_presentacion(fila, 1)
assert fila['precio'] == 4500 and fila['unidad'] == 'UND'

# Opciones: la unidad mínima va primero si no hay presentación de factor 1.
assert vc.armar_presentaciones('UND', [{'nombre': 'Caja x100', 'factor': 100}]) == [
    {'nombre': 'UND', 'factor': 1}, {'nombre': 'Caja x100', 'factor': 100}]
assert vc.armar_presentaciones('UND', [{'nombre': 'Unidad', 'factor': 1}, {'nombre': 'Par', 'factor': 2}])[0]['nombre'] == 'Unidad'

# Línea autorizada sin stock: stock 2, vende 5 -> queda en -3 y se confirma.
bd = BDFalsa({1: 2})
assert correr(bd, {}, [dict(linea(1, 5), sin_stock_autorizado=True)]) == 1 and bd.stock[1] == -3 and bd.confirmada

# Autorizada + otra normal sin stock: rollback; el stock de las dos queda como estaba.
# (La BD falsa no revierte sola: se compara con lo que había antes de la venta no confirmada.)
class BDConRollback(BDFalsa):
    def __init__(self, stock):
        super().__init__(stock)
        self.antes = dict(stock)
    def rollback(self):
        self.stock = dict(self.antes)
bd = BDConRollback({1: 2, 2: 1})
assert correr(bd, {}, [dict(linea(1, 5), sin_stock_autorizado=True), linea(2, 3)]) is None
assert not bd.confirmada and bd.stock == {1: 2, 2: 1}

# test_guarda_turno_y_pagos: el INSERT de venta lleva id_turno, pago_efectivo y pago_transferencia.
bd = BDFalsa({1: 10})
correr(bd, {'id_turno': 4, 'pago_efectivo': 30000, 'pago_transferencia': 20000}, [linea(1, 1)])
assert all(c in bd.sql_venta for c in ('id_turno', 'pago_efectivo', 'pago_transferencia'))
assert bd.venta[-3:] == (4, 30000, 20000)
# Sin esos datos (ventas viejas o sin turno) van NULL.
bd = BDFalsa({1: 10})
correr(bd, {}, [linea(1, 1)])
assert bd.venta[-3:] == (None, None, None)

# confirmar_factura arma el turno abierto y los pagos con cajaController.pagos (el cambio sale del efectivo).
vistos = []
vc.guardar_factura = lambda datos, productos: vistos.append(datos) or None
vc.cajaModel.turno_abierto = lambda id_usuario: {'id_turno': 4}
pago = {'metodo_pago': 'Mixto', 'dinero_recibido': 60000, 'cambio': 10000, 'efectivo': 40000, 'transferencia': 20000}
vc.confirmar_factura(pago, [{'subtotal': 50000}], None, {'id_usuario': 2})
assert (vistos[0]['id_turno'], vistos[0]['pago_efectivo'], vistos[0]['pago_transferencia']) == (4, 30000, 20000)
# M2: sin turno abierto (un admin forzó el cierre) se rechaza ANTES de guardar, con el motivo a la vista.
vc.cajaModel.turno_abierto = lambda id_usuario: None
assert vc.confirmar_factura(dict(pago, metodo_pago='Tarjeta', efectivo=0, transferencia=50000, cambio=0), [{'subtotal': 50000}], None, {'id_usuario': 2}) is None
assert len(vistos) == 1 and 'caja' in vc.ultimo_error_venta()
# M1: stock 5; A (5, sin marca) y B (1, autorizada) -> A descuenta primero con `stock >=` y B deja -1
bd = BDFalsa({1: 5})
correr(bd, {}, [dict(linea(1, 1), sin_stock_autorizado=True), linea(1, 5)])
assert bd.stock == {1: -1}, bd.stock
print('OK: 16 casos')
