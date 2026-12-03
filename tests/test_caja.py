# Prueba de la caja por turno (pagos, resumen, cierre, turno viejo y anular tarde) sin tocar la base real.
# Ejecutar: .venv\Scripts\python tests\test_caja.py
import os
import sys
from datetime import datetime, timedelta

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from controllers import cajaController as cc, facturasController as fc
from models import cajaModel

# --- test_pagos_por_metodo: los 6 métodos ---
base = {'dinero_recibido': 0, 'efectivo': 0, 'transferencia': 0, 'cambio': 0}
assert cc.pagos(dict(base, metodo_pago='Efectivo', efectivo=25000, cambio=5000), 20000) == (20000, 0)
assert cc.pagos(dict(base, metodo_pago='Transferencia'), 20000) == (0, 20000)
assert cc.pagos(dict(base, metodo_pago='Nequi'), 20000) == (0, 20000)
assert cc.pagos(dict(base, metodo_pago='Tarjeta'), 20000) == (0, 20000)
assert cc.pagos(dict(base, metodo_pago='Mixto', efectivo=10000, transferencia=10000), 20000) == (10000, 10000)
assert cc.pagos(dict(base, metodo_pago='Credito'), 20000) == (0, 0)

# --- test_mixto_con_cambio ---
assert cc.pagos(dict(base, metodo_pago='Mixto', efectivo=40000, transferencia=20000, cambio=10000), 50000) == (30000, 20000)

# --- test_resumen_cuadra ---
v = lambda metodo, total, efectivo, transf, estado='ACTIVA', apartado=None: {
    'metodo_pago': metodo, 'total': total, 'estado': estado, 'pago_efectivo': efectivo,
    'pago_transferencia': transf, 'id_apartado': apartado}
ventas = [v('Efectivo', 20000, 20000, 0), v('Efectivo', 20000, 20000, 0), v('Nequi', 30000, 0, 30000),
          v('Efectivo', 5000, 5000, 0, estado='ANULADA'), v('Efectivo', 15000, 15000, None, apartado=9)]
r = cc.resumen({'base_efectivo': 100000}, ventas, [v('Efectivo', 8000, 8000, 0)])
assert r['esperado_efectivo'] == 147000 and r['base'] == 100000
assert r['por_metodo'] == {'Efectivo': {'cantidad': 2, 'total': 40000.0}, 'Nequi': {'cantidad': 1, 'total': 30000.0}}
assert r['anuladas'] == {'cantidad': 1, 'total': 5000} and r['web'] == {'cantidad': 1, 'total': 15000, 'efectivo': 15000}
assert r['devoluciones'] == {'cantidad': 1, 'efectivo': 8000}
r = cc.resumen({'base_efectivo': 0}, [v('Mixto', 50000, 30000, 20000)], [])
assert (r['mixto_efectivo'], r['mixto_transferencia'], r['esperado_efectivo']) == (30000, 20000, 30000)

# --- test_turno_viejo_no_cobra ---
turno = {}
cajaModel.turno_abierto = lambda id_usuario: turno.get('t')
assert cc.puede_cobrar({'id_usuario': 1}) == (False, 'Abre la caja para cobrar')
ayer = datetime.now() - timedelta(days=1)
turno['t'] = {'id_turno': 1, 'apertura': ayer}
assert cc.puede_cobrar({'id_usuario': 1}) == (False, f"Tienes una caja abierta desde el {ayer:%d/%m}; ciérrala para seguir")
turno['t'] = {'id_turno': 1, 'apertura': datetime.now()}
assert cc.puede_cobrar({'id_usuario': 1}) == (True, None)

# --- test_abrir_dos_veces_lanza (base falsa que ya tiene un turno abierto) ---
class Cur:
    def __init__(self, bd): self.bd, self.lastrowid = bd, 7
    def execute(self, sql, params=()):
        self.bd.sqls.append(sql)
    def fetchone(self): return (3,) if self.bd.abierto else None
    def close(self): pass
class BD:
    def __init__(self, abierto): self.abierto, self.sqls, self.confirmada = abierto, [], False
    def cursor(self, **_): return Cur(self)
    def commit(self): self.confirmada = True
    def rollback(self): pass
    def close(self): pass
bd = BD(abierto=True)
cajaModel.conectar = lambda: bd
try:
    cajaModel.abrir(1, 50000); raise SystemExit('debió lanzar')
except ValueError:
    assert not any('INSERT' in s for s in bd.sqls) and not bd.confirmada
bd = BD(abierto=False)
assert cajaModel.abrir(1, 50000) == 7 and bd.confirmada

# --- cerrar_turno: guarda y escribe la bitácora (cerrar_caja o forzar_cierre) ---
guardado, bitacora = [], []
cajaModel.ventas_del_turno = lambda i: [v('Efectivo', 20000, 20000, 0)]
cajaModel.devoluciones_en_turno = lambda i: []
cajaModel.cerrar = lambda *a: guardado.append(a)
cc.bitacoraModel.registrar = lambda *a, **k: bitacora.append(a[:2])
t = {'id_turno': 5, 'id_usuario': 1, 'base_efectivo': 10000, 'apertura': datetime.now()}
r = cc.cerrar_turno({'id_usuario': 1}, t, 29000)
assert (r['esperado_efectivo'], r['contado'], r['diferencia']) == (30000, 29000, -1000)
assert guardado[0][:3] == (5, 29000, 30000) and guardado[0][4] == 1 and bitacora[-1] == (1, 'cerrar_caja')
r = cc.cerrar_turno({'id_usuario': 9}, t, None, forzado_por={'id_usuario': 9, 'rol': 'admin'})
assert r['diferencia'] is None and guardado[1][4] == 9 and bitacora[-1] == (9, 'forzar_cierre')

# --- test_forzar_sin_admin_lanza ---
n = len(guardado)
try:
    cc.cerrar_turno({'id_usuario': 2}, t, None, forzado_por={'id_usuario': 2, 'rol': 'facturador'})
    raise AssertionError('debía lanzar PermissionError')
except PermissionError:
    pass
assert len(guardado) == n  # no cerró nada

# --- test_anular_tarde_sin_turno_falla ---
anuladas = []
fc.borrar_factura = lambda numero, devolver=None, id_turno_anula=None: anuladas.append(id_turno_anula) or True
fc.bitacoraModel.registrar = lambda *a, **k: None
cajaModel.turno_de_venta = lambda id_venta: {'id_turno': 2, 'estado': 'CERRADO'}
admin = {'id_usuario': 1, 'rol': 'Administrador'}
cajaModel.turno_abierto = lambda id_usuario: None
try:
    fc.anular_documento('VENTA', 10, admin, None, 'se equivocó', None); raise SystemExit('debió lanzar')
except ValueError as e:
    assert str(e) == 'Abre tu caja para anular ventas de otro turno' and anuladas == []
cajaModel.turno_abierto = lambda id_usuario: {'id_turno': 8}
fc.anular_documento('VENTA', 10, admin, None, 'se equivocó', None)
assert anuladas == [8]
# Venta del turno abierto sin turno propio abierto no existe; venta vieja sin turno y sin caja: anula con NULL.
cajaModel.turno_abierto = lambda id_usuario: None
cajaModel.turno_de_venta = lambda id_venta: None
fc.anular_documento('VENTA', 11, admin, None, 'se equivocó', None)
assert anuladas == [8, None]

# --- test_anular_ajeno_sin_turno_falla: venta de un turno ABIERTO ajeno, sin caja propia ---
cajaModel.turno_abierto = lambda id_usuario: None
cajaModel.turno_de_venta = lambda id_venta: {'id_turno': 2, 'estado': 'ABIERTO'}
antes = len(anuladas)
try:
    fc.anular_documento('VENTA', 10, admin, None, 'se equivocó', None); raise SystemExit('debió lanzar')
except ValueError as e:
    assert 'otro turno' in str(e) and len(anuladas) == antes

# --- test_anular_venta_de_turno_abierto_ajeno: el efectivo se resta una sola vez, en la caja de B ---
A, B = {'id_turno': 2, 'base_efectivo': 0}, {'id_turno': 3, 'base_efectivo': 0}
venta_a = dict(v('Efectivo', 10000, 10000, 0, estado='ANULADA'), anulada_en_turno=3)
rA = cc.resumen(A, [venta_a], [])
rB = cc.resumen(B, [], [venta_a])  # devoluciones_en_turno(3): anulada_en_turno = 3 e id_turno != 3
assert rA['esperado_efectivo'] == 10000 and rA['anuladas']['cantidad'] == 0 and rA['por_metodo']['Efectivo']['cantidad'] == 1
assert rB['esperado_efectivo'] == -10000
assert rA['esperado_efectivo'] + rB['esperado_efectivo'] == 0  # una sola vez en total
# Anulada dentro del mismo turno (o venta vieja sin turno de anulación): va a anuladas.
r = cc.resumen(A, [dict(venta_a, anulada_en_turno=2), dict(venta_a, anulada_en_turno=None)], [])
assert r['anuladas']['cantidad'] == 2 and r['esperado_efectivo'] == 0
print('OK: caja por turno')
