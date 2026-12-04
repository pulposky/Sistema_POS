# Pantalla Remisiones con página falsa (sin BD ni impresora).
# Ejecutar: .venv\Scripts\python tests\test_remision_logica.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
import flet as ft
import views.remision as vista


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

from controllers import remisionController as rc
from ui.shell import Contexto


class Pagina:
    def __init__(self):
        self.overlay = []
    def update(self):
        pass
    def run_task(self, fn, *a):
        pass


abono = {"id": 1, "nombre": "Abono", "precio": 1000, "unidad": "UND", "cantidad": 1}
vista.buscar_producto_view = lambda pag, cb, **kw: cb(dict(abono)) or ft.AlertDialog()
guardadas = []
confirmar_real = rc.confirmar_remision
rc.confirmar_remision = lambda **kw: guardadas.append(kw) or {"id_remision": len(guardadas), "ruta_pdf": "x.pdf"}
rc.listar_remisiones = lambda: [{"id_remision": 7}]
rc.cargar_remision = lambda i: {
    "remision": {"tipo_remision": "Retiro por Donacion", "nombre_usuario": "Ana", "fecha": None, "notas": "n"},
    "cliente": {"nombre": "Luis", "rol": "Aprendiz"}, "productos": [dict(abono)]}

pag = Pagina()
admin = {"nombre": "Caja", "usuario": "c", "id_usuario": 1, "rol": "Administrador"}
sec = vista.remision(Contexto(pag, admin, lambda *a, **k: None, None))
tecla = lambda k, **m: sec.al_teclado(type("T", (), dict(key=k, **m))())
encabezado = _por_data(sec.contenido, "encabezado")
pestanas = _por_data(sec.contenido, "pestanas")
tabla = _por_data(sec.contenido, "tabla")
avisos = lambda: [c.content.value for c in pag.overlay if isinstance(c, ft.SnackBar)]
dialogo = lambda: [d for d in pag.overlay if isinstance(d, ft.AlertDialog)][-1]
cerrar_dialogos = lambda: [setattr(d, "open", False) for d in pag.overlay if isinstance(d, ft.AlertDialog)]

# F4 vacía: aviso; con líneas: a espera
assert tecla("F4") and "vacía" in avisos()[-1] and sec.puede_salir() is None
tecla("F3"); tecla("F3")
assert sec.puede_salir() == "Tienes una remisión sin generar."
assert tecla("F4", alt=True) is False and len(tabla.rows) == 2
assert tecla("F4") and not tabla.rows and pestanas.visible
assert sec.puede_salir() == "Tienes 1 remisiones en espera."
tecla("F3")
pestanas.controls[1].on_click(None)
assert len(tabla.rows) == 2 and "Tienes 1 remisiones en espera" in sec.puede_salir()
pestanas.controls[1].on_click(None)
assert len(tabla.rows) == 1

# nan/inf rechazados; Enter aplica; sin Enter no
cantidad = lambda: tabla.rows[0].cells[1].content.controls[1]
for malo in ("nan", "inf"):
    cantidad().value = malo; cantidad().on_submit(None)
    assert "no válida" in avisos()[-1]
cantidad().value = "4"; cantidad().on_submit(None)
assert cantidad().value == "4"
cantidad().value = "9"; cantidad().on_blur(None)
assert cantidad().value == "4" and "Enter" in avisos()[-1]

# Generar: el diálogo se abre una vez; Enter repetido guarda una sola vez
tecla("F2"); d = dialogo(); assert d.open
n = len(pag.overlay); tecla("F2"); assert len(pag.overlay) == n
tecla("F4")  # mientras el diálogo está abierto la remisión pasa a espera
d.al_teclado(type("T", (), dict(key="Enter"))()); d.al_teclado(type("T", (), dict(key="Enter"))())
assert len(guardadas) == 1 and guardadas[0]["tipo_remision"] == "Retiro Transformacion"
assert guardadas[0]["productos"][0]["cantidad"] == 4
assert len(pestanas.controls) == 2 and "Remisión #1 guardada" in avisos()[-1]  # la otra sigue en espera

# Esc cierra sin guardar
tecla("F3"); tecla("F2"); d = dialogo()
d.al_teclado(type("T", (), dict(key="Escape"))())
assert not d.open and len(guardadas) == 1

# La BD falla: aviso, sigue abierta, se puede reintentar; PDF fallido igual cierra
def bd_caida(**kw):
    raise RuntimeError("sin conexión")
rc.confirmar_remision = bd_caida
tecla("F2"); d = dialogo(); d.al_teclado(type("T", (), dict(key="Enter"))())
assert "No fue posible guardar" in avisos()[-1] and len(tabla.rows) == 1
rc.confirmar_remision = lambda **kw: {"id_remision": 9, "ruta_pdf": None}
tecla("F2"); d = dialogo(); d.al_teclado(type("T", (), dict(key="Enter"))())
assert not tabla.rows and "no se pudo generar el PDF" in avisos()[-1]

# Consultar: solo lectura, F4 vuelve, un facturador no anula
tecla("F3")
assert tecla("F6") and "Remisión #0007" in encabezado.value and isinstance(tabla.rows[0].cells[1].content, ft.Text)
n = len(pag.overlay); tecla("F3"); assert len(pag.overlay) == n + 1 and "consultando" in avisos()[-1]
assert tecla("F4") and encabezado.value == "Remisión nueva" and len(tabla.rows) == 1
# I5: anular pasa por exigir("anular_editar", motivo=True) y por anular_documento (con su bitácora)
pedidas, anuladas = [], []
sec2 = vista.remision(Contexto(pag, dict(admin, rol="Facturador"), lambda *a, **k: None, None,
                               exigir=lambda permiso, al, **k: pedidas.append((permiso, al, k))))
vista.anular_documento = lambda *a: anuladas.append(a)
for k in ("F6", "F5"):
    sec2.al_teclado(type("T", (), dict(key=k))())
assert [(p, k) for p, _, k in pedidas] == [("anular_editar", {"motivo": True})] and anuladas == []
pedidas[0][1](None, "error de captura")
assert anuladas[0][:2] == ("REMISION", 7) and anuladas[0][4] == "error de captura"
assert "anulada" in avisos()[-1]

# Controlador real: guardada pero el PDF revienta -> se devuelve igual, sin PDF
rc.guardar_remision = lambda datos, productos: 12
def pdf_revienta(**_):
    raise OSError("disco lleno")
rc.generar_factura_pdf = pdf_revienta
r = confirmar_real("Retiro por Donacion", [dict(abono)], None, admin)
assert r["id_remision"] == 12 and r["ruta_pdf"] is None, r
print("OK")
