# Pantalla Compras con página falsa (sin BD ni impresora).
# Ejecutar: .venv\Scripts\python tests\test_compras_logica.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
import flet as ft
import views.comprar as vista


def _por_data(control, etiqueta):
    """Control de la pantalla marcado con data=etiqueta (tabla, pestanas, encabezado)."""
    if getattr(control, "data", None) == etiqueta:
        return control
    hijos = list(getattr(control, "controls", None) or [])
    if getattr(control, "content", None) is not None:
        hijos.append(control.content)
    for hijo in hijos:
        if (hallado := _por_data(hijo, etiqueta)) is not None:
            return hallado

from controllers import comprasController as cc
from ui.shell import Contexto


class Pagina:
    def __init__(self):
        self.overlay = []
    def update(self):
        pass
    def run_task(self, fn, *a):
        pass


abono = {"id": 1, "nombre": "Abono", "precio": 1000, "unidad": "UND", "cantidad": 1}
prov = {"id_proveedor": 4, "nombre": "Agro SA", "nit": "9"}
vista.buscar_producto_view = lambda pag, cb, **kw: cb(dict(abono)) or ft.AlertDialog()
vista.buscar_proveedor_view = lambda pag, cb: cb(prov) or ft.AlertDialog()
pagos = []
vista.metodo_pago_view = lambda pag, total, cb: pagos.append((total, cb)) or ft.AlertDialog()
guardadas = []
confirmar_real = cc.confirmar_compra
cc.confirmar_compra = lambda **kw: guardadas.append(kw) or {"id_compra": len(guardadas), "ruta_pdf": "x.pdf"}
cc.listar_compras = lambda: [{"id_compra": 7}]
cc.cargar_compra = lambda i: {"compra": {"estado": "ACTIVA", "nombre_usuario": "Ana", "fecha": None},
                              "proveedor": prov, "productos": [dict(abono, subtotal=1000)]}

pag = Pagina()
admin = {"nombre": "Caja", "usuario": "c", "id_usuario": 1, "rol": "Administrador"}
sec = vista.compras_view(Contexto(pag, admin, lambda *a, **k: None, None))
tecla = lambda k, **m: sec.al_teclado(type("T", (), dict(key=k, **m))())
pestanas = _por_data(sec.contenido, "pestanas")
tabla = _por_data(sec.contenido, "tabla")
encabezado = _por_data(sec.contenido, "encabezado")
avisos = lambda: [c.content.value for c in pag.overlay if isinstance(c, ft.SnackBar)]
cerrar_dialogos = lambda: [setattr(d, "open", False) for d in pag.overlay if isinstance(d, ft.AlertDialog)]

# F4 con la compra vacía: aviso, nada en espera
assert tecla("F4") and "vacía" in avisos()[-1] and sec.puede_salir() is None
tecla("F3"); tecla("F3")
assert len(tabla.rows) == 2 and sec.puede_salir() == "Tienes una compra sin guardar."
# Con modificadores no son atajos
assert tecla("F4", alt=True) is False and len(tabla.rows) == 2
# F4: la compra pasa a espera y la pantalla queda limpia
assert tecla("F4") and not tabla.rows and pestanas.visible
assert sec.puede_salir() == "Tienes 1 compras en espera." and "Tienes 1 en espera" in avisos()[-1]
# Nueva compra con una línea; retomar intercambia
tecla("F3")
pestanas.controls[1].on_click(None)
assert len(tabla.rows) == 2 and sec.puede_salir() == "Tienes una compra sin guardar. Tienes 1 compras en espera."
pestanas.controls[1].on_click(None)  # vuelve a la de una línea
assert len(tabla.rows) == 1

# nan/inf rechazados; Enter aplica
cantidad = lambda: tabla.rows[0].cells[1].content.controls[1]
for malo in ("nan", "inf"):
    cantidad().value = malo; cantidad().on_submit(None)
    assert "no válido" in avisos()[-1]
assert tabla.rows[0].cells[5].content.value == "$1,000.00"
cantidad().value = "3"; cantidad().on_submit(None)
assert tabla.rows[0].cells[5].content.value == "$3,000.00"
# Sin Enter no se aplica: vuelve al valor guardado
cantidad().value = "9"; cantidad().on_blur(None)
assert cantidad().value == "3" and "Enter" in avisos()[-1]

# Sin proveedor no se guarda
tecla("F2"); assert not pagos and "proveedor" in avisos()[-1]
tecla("F1")
tecla("F2"); assert len(pagos) == 1 and pagos[0][0] == 3000
tecla("F2"); assert len(pagos) == 1  # diálogo abierto: no abre otro
# Mientras el diálogo está abierto la compra pasa a espera: se guarda la que se abrió
total, cb = pagos[0]
tecla("F4")
cb({}); cb({})  # llamado dos veces: se guarda una sola
assert len(guardadas) == 1 and guardadas[0]["productos"][0]["cantidad"] == 3
assert len(pestanas.controls) == 2 and sec.puede_salir() == "Tienes 1 compras en espera."  # la guardada salió de la esperaassert "Compra #1 guardada" in avisos()[-1]

# La BD falla: aviso y sigue abierta; se puede volver a guardar
def bd_caida(**kw):
    raise RuntimeError("sin conexión")
tecla("F3"); tecla("F1")
cerrar_dialogos(); tecla("F2")
cc.confirmar_compra = bd_caida
pagos[-1][1]({})
assert "No fue posible guardar" in avisos()[-1] and len(tabla.rows) == 1
cc.confirmar_compra = lambda **kw: {"id_compra": 9, "ruta_pdf": None}
pagos[-1][1]({})
assert not tabla.rows and "no se pudo generar el PDF" in avisos()[-1]

# Consultar: solo lectura; F4 vuelve a la compra actual; anular pide permiso
tecla("F3")
assert tecla("F6") and "Compra #0007" in encabezado.value
assert isinstance(tabla.rows[0].cells[1].content, ft.Text) and "sin guardar" in sec.puede_salir()
n =len(pag.overlay); tecla("F3"); assert len(pag.overlay) == n + 1 and "consultando" in avisos()[-1]
assert tecla("F4") and encabezado.value == "Compra nueva" and len(tabla.rows) == 1
facturador = dict(admin, rol="Facturador")
# I5: anular pasa por exigir("anular_editar", motivo=True) y por anular_documento (con su bitácora)
pedidas, anuladas = [], []
sec2 = vista.compras_view(Contexto(pag, facturador, lambda *a, **k: None, None,
                                   exigir=lambda permiso, al, **k: pedidas.append((permiso, al, k))))
vista.anular_documento = lambda *a: anuladas.append(a)
sec2.al_teclado(type("T", (), dict(key="F6"))()); sec2.al_teclado(type("T", (), dict(key="F5"))())
assert [(p, k) for p, _, k in pedidas] == [("anular_editar", {"motivo": True})] and anuladas == []
pedidas[0][1](None, "error de captura")
assert anuladas[0][0] == "COMPRA" and anuladas[0][1] == 7 and anuladas[0][4] == "error de captura"
assert "anulada" in avisos()[-1]

# Controlador real: ya guardada pero el PDF revienta -> se devuelve la compra sin PDF
cc.guardar_compra = lambda datos, productos: 11
def pdf_revienta(**_):
    raise OSError("disco lleno")
cc.generar_factura_pdf = pdf_revienta
r = confirmar_real(prov, [dict(abono, subtotal=1000)], admin)
assert r["id_compra"] == 11 and r["ruta_pdf"] is None, r
print("OK")
