# Lógica de la pantalla Vender sin base de datos ni impresora.
# Ejecutar: .venv\Scripts\python tests\test_vender_logica.py
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from models import configModel
configModel._cache = dict(configModel.DEFECTOS)  # sin tocar la base real
import utils.generarFactura as gf
from controllers import ventasController as vc

def test_notas_como_texto():
    assert vc.notas_como_texto('{"SenaEmpresa":"a","Campesena":"b"}') == "SenaEmpresa: a\nCampesena: b"
    assert vc.notas_como_texto("Banco ref 9") == "Banco ref 9"
    assert vc.notas_como_texto("123") == "123"
    assert vc.notas_como_texto(None) == ""
test_notas_como_texto()

carpeta = tempfile.mkdtemp()
gf._carpeta_facturas = lambda tipo=None: carpeta

lineas = [{"id": 7, "nombre": "Resma", "cantidad": 1, "unidad": "UND", "precio": 10000,
           "subtotal": 10000}]
vc.cargar_factura = lambda id_venta: {
    "factura": {"total": 10000, "metodo_pago": "Efectivo", "dinero_recibido": 10000, "cambio": 0,
                "fecha": "2026-11-29 10:00:00", "notas": '{"SenaEmpresa": "a"}'},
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

# Reimpresión: marcada como copia, con el usuario y la fecha originales; el cobro normal no
vistos = []
vc.imprimir_factura_datos = lambda **kw: vistos.append(kw) or True
vc.imprimir_o_ofrecer_pdf(5, {"nombre": "Otro"}, es_copia=True)
assert vistos[-1]["es_copia"] is True and vistos[-1]["usuario"] == {"nombre": "Caja"}, vistos[-1]
assert vistos[-1]["fecha_actual"] == "2026-11-29 10:00:00"
vc.imprimir_o_ofrecer_pdf(5, usuario)
assert "es_copia" not in vistos[-1] and vistos[-1]["usuario"] is usuario
vc.imprimir_factura_datos = lambda **_: False  # sin impresora la copia también ofrece el PDF
assert vc.imprimir_o_ofrecer_pdf(5, usuario, es_copia=True)[1]
vc.imprimir_factura_datos = lambda **_: True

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
vc.imprimir_factura_datos = revienta  # ya guardada: la impresora que revienta no propaga
r = vc.confirmar_factura(pago, lineas, None, usuario)
assert r["id_factura"] == 7 and r["impreso"] is False and os.path.isfile(r["ruta_pdf"]), r
# El PDF revienta (disco lleno, permisos): la venta guardada se devuelve igual, sin PDF
pdf_real = vc.generar_factura_pdf
def pdf_revienta(**_):
    raise OSError("disco lleno")
vc.generar_factura_pdf = pdf_revienta
for impresora in (lambda **_: True, lambda **_: False):
    vc.imprimir_factura_datos = impresora
    r = vc.confirmar_factura(pago, lineas, None, usuario)
    assert r["id_factura"] == 7 and r["ruta_pdf"] is None, r
vc.generar_factura_pdf = pdf_real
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

# Números del cajero: coma decimal; nan/inf y lo que no supera el mínimo se rechazan
assert vc.numero_valido("1,5", 0) == 1.5 and vc.numero_valido("0", None) == 0
for malo in ("nan", "inf", "-inf", "NaN", "abc", "", None):
    assert vc.numero_valido(malo, None) is None, malo
assert vc.numero_valido("0", 0) is None and vc.numero_valido("-2", 0) is None

# Autorización de stock: con factor 10, 1 caja y stock 9 pide; con stock 10 o ya autorizada no
assert vc.necesita_autorizacion_stock({"stock": 9, "factor": 10}, 1) is True
assert vc.necesita_autorizacion_stock({"stock": 10, "factor": 10}, 1) is False
assert vc.necesita_autorizacion_stock({"stock": 9, "factor": 10, "sin_stock_autorizado": True}, 1) is False

# Descuento con tope: 10 % de tope (cajero) y sin tope (admin)
cajero = {"rol": "Cajero", "permisos": {"descuentos": 10}}
assert vc.necesita_autorizacion_descuento(cajero, 10, {}) is False  # bajo/en el tope
assert vc.necesita_autorizacion_descuento(cajero, 15, {}) is True   # sobre el tope
assert vc.necesita_autorizacion_descuento(cajero, 15, {"descuento_autorizado": 15}) is False  # ya autorizado
assert vc.necesita_autorizacion_descuento(cajero, 20, {"descuento_autorizado": 15}) is True   # sube más
assert vc.necesita_autorizacion_descuento({"rol": "Administrador"}, 90, {}) is False

confirmar_real = vc.confirmar_factura

# ---------------- Pantalla Vender con página falsa (sin BD ni impresora) ----------------
import flet as ft
import views.vender as vista
from ui.shell import Contexto


class Pagina:
    def __init__(self):
        self.overlay = []
    def update(self):
        pass
    def run_task(self, fn, *a):
        pass


abono = {"id_producto": 1, "codigo": "770", "nombre": "Abono", "precio": 1000, "stock": 50,
         "unidad": "UND", "descuento": 0}
vista.buscar_productos_bd = lambda t: [abono]
vc.obtener_presentaciones = lambda idp: []
pagos = []  # (total, callback) de cada diálogo de pago abierto
vista.metodo_pago_view = lambda pag, total, cb, **kw: pagos.append((total, cb)) or ft.AlertDialog()
guardadas = []
vc.confirmar_factura = lambda **kw: guardadas.append(kw) or {"id_factura": len(guardadas), "ruta_pdf": None, "impreso": True}

pag = Pagina()
sec = vista.vender(Contexto(pag, {"nombre": "Caja", "usuario": "c", "id_usuario": 1}, lambda *a, **k: None, None))
tecla = lambda k, **mods: sec.al_teclado(type("T", (), dict(key=k, **mods))())
buscador = sec.contenido.controls[0].controls[0].controls[0]
tabla = sec.contenido.controls[0].controls[3].content.controls[0].controls[0]
avisos = lambda: [c.content.value for c in pag.overlay if isinstance(c, ft.SnackBar)]
campo_cantidad = lambda: tabla.rows[0].cells[2].content

buscador.value = "770"; buscador.on_submit(None)
assert sec.puede_salir() == "Tienes una venta sin cobrar."

# Sin Enter no se aplica: al perder el foco vuelve al valor cobrado y la tabla no se redibuja
fila = tabla.rows[0]
campo_cantidad().value = "5"; campo_cantidad().on_blur(None)
assert tabla.rows[0] is fila and campo_cantidad().value == "1" and "Enter" in avisos()[-1]
# Escrito sin Enter y F2: el diálogo cobra lo mismo que se guarda
campo_cantidad().value = "5"
assert tecla("F2")
total, cb = pagos[-1]
assert total == 1000 and campo_cantidad().value == "1"
# Segundo F2 con el diálogo abierto: no abre otro
assert pag.overlay[-1].open  # el diálogo de pago sigue abierto
tecla("F2"); assert len(pagos) == 1
# El diálogo llama dos veces: se guarda una sola vez
cb({"metodo_pago": "Efectivo"}); cb({"metodo_pago": "Efectivo"})
assert len(guardadas) == 1 and guardadas[0]["productos"][0]["cantidad"] == 1 and not tabla.rows

# nan/inf en cantidad o descuento: rechazados
buscador.value = "770"; buscador.on_submit(None)
for celda in (2, 5):
    for malo in ("nan", "inf"):
        c = tabla.rows[0].cells[celda].content
        c.value = malo; c.on_submit(None)
        assert "no válido" in avisos()[-1]
assert tabla.rows[0].cells[6].content.value == "$1,000.00"
# Enter sí aplica
campo_cantidad().value = "3"; campo_cantidad().on_submit(None)
assert tabla.rows[0].cells[6].content.value == "$3,000.00"

# La BD falla al cobrar: aviso y la venta sigue abierta, se puede volver a cobrar
def bd_caida(**kw):
    raise RuntimeError("sin conexión")
vc.confirmar_factura = bd_caida
for d in pag.overlay:  # el diálogo real se cierra antes de llamar
    if isinstance(d, ft.AlertDialog):
        d.open = False
tecla("F2"); pagos[-1][1]({"metodo_pago": "Efectivo"})
assert "No fue posible guardar" in avisos()[-1] and len(tabla.rows) == 1

# Con modificadores no son atajos (Alt+F4, Ctrl+F5)
assert tecla("F4", alt=True) is False and tecla("F5", ctrl=True) is False and len(tabla.rows) == 1
assert tecla("F4") and sec.puede_salir() == "Tienes 1 ventas en espera."
buscador.value = "770"; buscador.on_submit(None)
assert sec.puede_salir() == "Tienes una venta sin cobrar. Tienes 1 ventas en espera."

# Guardada pero el PDF revienta (confirmar_factura real): la venta se cierra y se avisa
vc.confirmar_factura = confirmar_real
vc.guardar_factura = lambda datos, productos: 20
vc.imprimir_factura_datos = lambda **_: True
vc.generar_factura_pdf = pdf_revienta
for d in pag.overlay:
    if isinstance(d, ft.AlertDialog):
        d.open = False
assert tecla("F2")
pagos[-1][1]({"metodo_pago": "Efectivo", "dinero_recibido": 1000, "cambio": 0})
assert not tabla.rows and "no se pudo generar el PDF" in avisos()[-1], avisos()[-1]
assert sec.puede_salir() == "Tienes 1 ventas en espera."
print("OK")
