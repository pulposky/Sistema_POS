# Lógica de la sección Facturas sin base de datos.
# Ejecutar: .venv\Scripts\python tests\test_facturas_logica.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from controllers import facturasController as fc
fc.cajaModel.turno_abierto = lambda id_usuario: None  # sin tocar la base real
fc.cajaModel.turno_de_venta = lambda id_venta: None

lineas = [{"id": 1, "nombre": "A", "cantidad": 2, "precio": 5000, "subtotal": 10000}]


def falso(tipo, numero):
    cab = {"estado": "ACTIVA", "total": 12000, "fecha": None, "nombre_usuario": "Caja", "notas": "n",
           "metodo_pago": "Efectivo", "id_apartado": 9 if tipo == "VENTA" and numero == 2 else None,
           "pedido_envio": 4000, "pedido_descuento": 2000}
    if tipo == "REMISION":
        cab.pop("total")
    return {"cabecera": cab, "tercero": {"nombre": "Ana"}, "productos": lineas}


fc.cargar_documento = falso
normal, web = fc.vista_documento("VENTA", 1), fc.vista_documento("VENTA", 2)
assert not normal["web"] and web["web"]
# Venta web: el total guardado con envío y cupón que cuadran
assert web["total"] == 12000 and (web["envio"], web["descuento"]) == (4000, 2000)
assert fc.vista_documento("REMISION", 3)["total"] is None
assert fc.vista_documento("COMPRA", 3)["total"] == 12000

assert fc.acciones_permitidas(normal) == {"reimprimir": True, "editar": True, "anular": True}
assert fc.acciones_permitidas(web) == {"reimprimir": True, "editar": False, "anular": False}
assert fc.acciones_permitidas(fc.vista_documento("COMPRA", 3))["reimprimir"] is False
assert not any(fc.acciones_permitidas(dict(normal, estado="ANULADA")).values())

fc.cargar_documento = lambda t, n: None
assert fc.vista_documento("VENTA", 99) is None

assert not fc.acciones_permitidas(web)["anular"]  # web bloqueado para todos los roles

# --- anular_documento con permisos, motivo y bitácora ---
llamadas, bitacora = [], []
fc.borrar_factura = lambda n, devolver=None, id_turno_anula=None: llamadas.append(("v", n, devolver)) or True
fc.anular_compra = lambda n: llamadas.append(("c", n)) or False
fc.borrar_remision = lambda n: llamadas.append(("r", n)) or True
fc.bitacoraModel.registrar = lambda *a, **k: bitacora.append((a, k))
facturador = {"id_usuario": 5, "rol": "Facturador", "permisos": {}}
con_permiso = {"id_usuario": 6, "rol": "Facturador", "permisos": {"anular_editar": None}}
admin = {"id_usuario": 1, "rol": "Administrador"}


def lanza(tipo, *args, **kw):
    try:
        fc.anular_documento(tipo, *args, **kw)
    except (PermissionError, ValueError) as err:
        return type(err)


def test_anular_sin_permiso_ni_admin_lanza():
    assert lanza("VENTA", 1, facturador, None, "motivo largo") is PermissionError
    assert llamadas == [] and bitacora == []


def test_anular_sin_motivo_lanza():
    assert lanza("VENTA", 1, con_permiso, None, "  ab ") is ValueError
    assert llamadas == [] and bitacora == []


def test_anular_con_admin_registra_bitacora():
    fc.anular_documento("VENTA", 1, facturador, admin, "cliente devolvió", [3, 4])
    assert llamadas == [("v", 1, [3, 4])]
    (args, kw), = bitacora
    assert args[:2] == (5, "anular") and "VENTA #1" in args[2] and "[3, 4]" in args[2]
    assert kw == {"id_autoriza": 1, "motivo": "cliente devolvió"}


def test_anular_con_permiso_propio_y_fallo():
    fc.anular_documento("REMISION", 3, con_permiso, None, "error de captura")
    assert llamadas[-1] == ("r", 3) and bitacora[-1][1]["id_autoriza"] is None
    antes = len(bitacora)
    try:
        fc.anular_documento("COMPRA", 2, con_permiso, None, "error de captura")
        assert False
    except RuntimeError:
        assert len(bitacora) == antes  # no se anuló: no se registra


def test_una_casilla_por_producto():  # I4
    lineas = [{"id": 3, "nombre": "Abono", "cantidad": 2}, {"id": 4, "nombre": "Cal", "cantidad": 1},
              {"id": 3, "nombre": "Abono", "cantidad": 3}]
    assert fc.productos_a_elegir(lineas) == [{"id": 3, "nombre": "Abono", "cantidad": 5.0},
                                             {"id": 4, "nombre": "Cal", "cantidad": 1.0}]


for nombre, f in list(globals().items()):
    if nombre.startswith("test_"):
        llamadas.clear(), bitacora.clear()
        f()
print("OK")
