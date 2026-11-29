# Lógica de la pantalla Vender sin base de datos ni impresora.
# Ejecutar: .venv\Scripts\python tests\test_vender_logica.py
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
import utils.generarFactura as gf
from controllers import ventasController as vc

carpeta = tempfile.mkdtemp()
gf._carpeta_facturas = lambda tipo=None: carpeta

lineas = [{"id": 7, "nombre": "Resma", "cantidad": 1, "unidad": "UND", "precio": 10000,
           "subtotal": 10000, "lugar": "SenaEmpresa"}]
vc.cargar_factura = lambda id_venta: {
    "factura": {"total": 10000, "metodo_pago": "Efectivo", "dinero_recibido": 10000, "cambio": 0,
                "fecha": "2026-11-29 10:00:00", "notas_empresa": {}},
    "cliente": {"nombre": "Ana"}, "productos": lineas, "usuario_factura": {"nombre": "Caja"},
}
usuario = {"nombre": "Caja", "id_usuario": 1}

# Sin impresora: devuelve el PDF ya generado (sin abrirlo)
vc.imprimir_factura_datos = lambda **_: False
impreso, ruta = vc.imprimir_o_ofrecer_pdf(5, usuario)
assert impreso is False and ruta and os.path.isfile(ruta) and os.path.getsize(ruta) > 0, ruta

# La impresora lanza una excepción: cuenta como no impreso y se ofrece el PDF
def revienta(**_):
    raise OSError("impresora desconectada")
vc.imprimir_factura_datos = revienta
impreso, ruta = vc.imprimir_o_ofrecer_pdf(5, usuario)
assert impreso is False and ruta and os.path.isfile(ruta), ruta

# Con impresora: no hace falta PDF
vc.imprimir_factura_datos = lambda **_: True
assert vc.imprimir_o_ofrecer_pdf(5, usuario) == (True, None)

# Venta que no existe: nada que imprimir
vc.cargar_factura = lambda id_venta: None
assert vc.imprimir_o_ofrecer_pdf(99, usuario) == (False, None)

# Cobro completo: imprime con los datos en memoria y archiva el PDF; sin impresora ofrece el PDF
pago = {"metodo_pago": "Efectivo", "dinero_recibido": 10000, "cambio": 0}
vc.guardar_factura = lambda datos, productos: 7
vc.imprimir_factura_datos = lambda **kw: kw["productos"] == lineas
r = vc.confirmar_factura(pago, lineas, None, usuario)
assert r["id_factura"] == 7 and r["impreso"] is True and os.path.isfile(r["ruta_pdf"]), r
vc.imprimir_factura_datos = lambda **_: False
r = vc.confirmar_factura(pago, lineas, None, usuario)
assert r["impreso"] is False and os.path.isfile(r["ruta_pdf"]), r
vc.guardar_factura = lambda datos, productos: None
assert vc.confirmar_factura(pago, lineas, None, usuario) is None

# Código exacto agrega directo; si no, se muestra la lista
p1 = {"id_producto": 1, "codigo": "770123", "nombre": "Abono"}
p2 = {"id_producto": 2, "codigo": "7701234", "nombre": "Abono grande"}
assert vc.producto_por_codigo_exacto("770123", [p1, p2]) is p1
assert vc.producto_por_codigo_exacto(" 770123 ", [p1, p2]) is p1
assert vc.producto_por_codigo_exacto("7701", [p1, p2]) is None
assert vc.producto_por_codigo_exacto("abono", [p1, p2]) is None
assert vc.producto_por_codigo_exacto("770123", [p1, dict(p1, id_producto=3)]) is None  # código repetido
print("OK")
