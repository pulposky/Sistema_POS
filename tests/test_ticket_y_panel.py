# Prueba del ticket con envío/descuento. Ejecutar: .venv\Scripts\python tests\test_ticket_y_panel.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from models import configModel
configModel._cache = dict(configModel.DEFECTOS)  # sin tocar la base real
from utils.generarFactura import _crear_texto_ticket

base = dict(
    id_factura=1, fecha_actual="01/01/2026 10:00 AM", etiqueta_documento="Factura",
    titulo_documento="FACTURA DE VENTA", nombre_cliente="Ana", doc_cliente="123",
    nombre_usuario="Caja", metodo_pago_txt="Efectivo",
    productos=[{"nombre": "Resma", "cantidad": 1, "unidad": "UND", "precio": 10000,
                "subtotal": 10000, "id": 7}],
    total=12500, dinero_recibido=12500, cambio=0, mostrar_precios=True, es_mixto=False,
)

con = _crear_texto_ticket(**base, envio=6000, descuento=3500)
assert "Descuento:" in con and "$3,500" in con.split("Descuento:")[1].split("\n")[0]
assert "Envío:" in con and "$6,000" in con.split("Envío:")[1].split("\n")[0]

# El encabezado sale de la configuración del negocio, no del SENA
assert "Mi Negocio" in con and "SENA" not in con.upper()

# Un nombre largo se envuelve: ninguna línea del encabezado pasa del ancho
configModel._cache = {**configModel.DEFECTOS, "nombre_negocio": "Distribuidora de Papelería y Útiles " + "X" * 14}
largo = _crear_texto_ticket(**base)
encabezado = largo.split("-" * 32)[0].splitlines()
assert all(len(l) <= 32 for l in encabezado), encabezado
assert len([l for l in encabezado if l.strip()]) >= 3
configModel._cache = dict(configModel.DEFECTOS)

def test_ticket_sin_empresa():
    dos = dict(base, productos=base["productos"] + [{"nombre": "Lapiz", "cantidad": 2, "unidad": "UND",
                                                      "precio": 500, "subtotal": 1000, "id": 8}])
    t = _crear_texto_ticket(**dos, notas="Banco: ref 123\nSegunda línea")
    for prohibido in ("SenaEmpresa", "Campesena", "EMPRESA", "Empresa"):
        assert prohibido not in t, prohibido
    assert "NOTAS" in t and "Banco: ref 123" in t and "Segunda línea" in t
    assert "NOTAS" not in _crear_texto_ticket(**dos)
test_ticket_sin_empresa()

sin = _crear_texto_ticket(**base)
assert "Envío" not in sin
assert sin == _crear_texto_ticket(**base, envio=0, descuento=0)

# El PDF se arma de verdad (un append mal escrito rompía todos los tickets sin que ningún test lo viera)
import tempfile
import utils.generarFactura as gf
gf._carpeta_facturas = lambda tipo=None: tempfile.mkdtemp()
ruta = gf.generar_factura_pdf(1, {"nombre": "Ana"}, {"nombre": "Caja"}, base["productos"],
                              12500, "Efectivo", 12500, 0, abrir=False, envio=6000, descuento=3500)
assert ruta and os.path.getsize(ruta) > 0, ruta

# Ticket de cierre de caja: 42 columnas, con las cuentas del turno
def test_texto_cierre():
    from controllers import cajaController as cc
    v = lambda m, t, e, tr: {"metodo_pago": m, "total": t, "estado": "ACTIVA", "pago_efectivo": e,
                             "pago_transferencia": tr, "id_apartado": None}
    r = cc.resumen({"base_efectivo": 100000}, [v("Efectivo", 20000, 20000, 0), v("Nequi", 30000, 0, 30000)], [])
    r["contado"], r["diferencia"] = 115000, 115000 - r["esperado_efectivo"]
    lineas = gf.texto_cierre(r, {"nombre": "Caja"}, {"id_turno": 3, "apertura": "2026-01-01 08:00:00"})
    t = "\n".join(lineas)
    for esperado in ("CIERRE DE CAJA", "Mi Negocio", "Efectivo (1)", "$20,000", "Nequi (1)", "$30,000",
                     "Esperado", "$120,000", "Contado", "$115,000", "Diferencia", "-$5,000"):
        assert esperado in t, esperado
    assert all(len(l) <= 32 for l in lineas), [l for l in lineas if len(l) > 32]
    # montos grandes y un cajero de nombre largo tampoco pasan de 32
    r2 = dict(r, base=12345678.90, esperado_efectivo=12345678.90, contado=9999999999.0, diferencia=-12345678.90)
    r2["por_metodo"] = {"Transferencia": {"cantidad": 12, "total": 12345678.90}, "Mixto": {"cantidad": 3, "total": 12345678.90}}
    r2["mixto_efectivo"] = r2["mixto_transferencia"] = 12345678.90
    largo = gf.texto_cierre(r2, {"nombre": "Maria Fernanda de los Angeles Rodriguez"}, {"id_turno": 123456})
    assert all(len(l) <= 32 for l in largo), [l for l in largo if len(l) > 32]
    r["contado"], r["diferencia"] = None, None  # cierre forzado
    assert "sin conteo" in "\n".join(gf.texto_cierre(r, {"nombre": "Caja"}, {"id_turno": 3}))
    ruta = gf.generar_cierre_pdf(r, {"nombre": "Caja"}, {"id_turno": 3})
    assert ruta and os.path.getsize(ruta) > 0, ruta
test_texto_cierre()
print("OK")
