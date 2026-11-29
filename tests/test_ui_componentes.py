# Prueba del tema y los componentes comunes. Ejecutar: .venv\Scripts\python tests\test_ui_componentes.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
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
assert isinstance(tema, ft.Theme) and tema.color_scheme_seed == "#39A900"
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

print("OK")
