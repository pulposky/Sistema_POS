# Prueba del tema y los componentes comunes. Ejecutar: .venv\Scripts\python tests\test_ui_componentes.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from models import configModel
configModel._cache = dict(configModel.DEFECTOS)  # sin tocar la base real
import flet as ft
from ui.tema import crear_tema
from ui.componentes import aviso, aviso_pdf, boton_accion
from utils.notificaciones import mostrar_notificacion


def textos(control):
    """Recorre el árbol buscando ft.Text y devuelve sus valores."""
    if isinstance(control, ft.Text):
        yield control.value
    for nombre in ("content", "controls"):
        hijo = getattr(control, nombre, None)
        for h in (hijo if isinstance(hijo, list) else [hijo]):
            if h is not None and not isinstance(h, str):
                yield from textos(h)


class PaginaFalsa:
    def __init__(self):
        self.overlay = []
        self.actualizaciones = 0

    def update(self):
        self.actualizaciones += 1


tema = crear_tema()
assert isinstance(tema, ft.Theme) and tema.color_scheme_seed == "#1E5AA8"
assert tema.surfaces == ft.ThemeSurfaces.TONAL

boton = boton_accion("Cobrar", ft.Icons.PAYMENTS, lambda e: None, "F2", "cobrar")
assert "Cobrar (F2)" in list(textos(boton))
assert "Cobrar" in list(textos(boton_accion("Cobrar", ft.Icons.PAYMENTS, lambda e: None)))
for tipo in ("normal", "borrar"):
    boton_accion("X", ft.Icons.DELETE, lambda e: None, tipo=tipo)
try:
    boton_accion("X", ft.Icons.DELETE, lambda e: None, tipo="desconocido")
    raise AssertionError("debía lanzar ValueError")
except ValueError:
    pass

pag = PaginaFalsa()
aviso(pag, "Hecho", "exito")
assert len(pag.overlay) == 1 and isinstance(pag.overlay[0], ft.SnackBar)
assert pag.overlay[0].open and pag.actualizaciones == 1
mostrar_notificacion(pag, "Falló", error=True)
assert len(pag.overlay) == 2 and pag.overlay[1].open

aviso_pdf(pag, "No se imprimió", "x.pdf")
assert pag.overlay[2].action.label == "Abrir PDF"

# Celda editable: solo Enter aplica; nan/inf y lo que no supera el mínimo se rechazan; blur restaura
from ui.componentes import celda_editable
prod, hechos = {"nombre": "Abono", "cantidad": 1}, []
aplicar = lambda p, n: p.__setitem__("cantidad", n)
c = celda_editable(pag, prod, "1", aplicar, 0, lambda: hechos.append(1), invalido="Cantidad no válida").content
for malo in ("nan", "inf", "0", "abc"):
    c.value = malo; c.on_submit(None)
    assert prod["cantidad"] == 1 and not hechos and c.value == "1", malo
assert "Cantidad no válida para Abono" in pag.overlay[-1].content.value
c.value = "5"; c.on_blur(None)  # sin Enter: vuelve al valor y avisa, no aplica
assert prod["cantidad"] == 1 and c.value == "1" and "Enter" in pag.overlay[-1].content.value
c.value = "2,5"; c.on_submit(None); c.on_submit(None)  # aplica una sola vez
assert prod["cantidad"] == 2.5 and hechos == [1]
c.value = "9"; c.on_blur(None)  # ya aplicada: la fila se redibuja, el blur no hace nada
assert prod["cantidad"] == 2.5 and c.value == "9"

# Admin: la tabla de Usuarios se carga al construir la vista, sin apretar Recargar
from controllers import adminController
from ui.shell import Contexto
from views.adminPanel import admin_panel_view


def tablas(c):
    if isinstance(c, ft.DataTable):
        yield c
    for h in (getattr(c, "controls", None) or [getattr(c, "content", None)]):
        if h is not None:
            yield from tablas(h)


class PaginaAdmin(PaginaFalsa):
    services = []


adminController.listar_usuarios = lambda: [
    {"id_usuario": 1, "nombre": "Ana", "usuario": "ana", "rol": "admin"},
    {"id_usuario": 2, "nombre": "Luis", "usuario": "luis", "rol": "facturador"}]
admin = {"id_usuario": 1, "nombre": "Ana", "rol": "admin"}
seccion_admin = admin_panel_view(Contexto(PaginaAdmin(), admin, lambda *a: None, lambda f: None, admin=admin))
assert any(len(t.rows) == 2 for t in tablas(seccion_admin.contenido)), "Usuarios debe cargar al abrir"
assert "Cerrar panel" not in list(textos(seccion_admin.contenido))

print("OK")
