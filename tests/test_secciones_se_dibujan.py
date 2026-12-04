# Cada sección debe pasar la validación de Flet recién construida: un control inválido tumba toda la app.
# Ejecutar: .venv\Scripts\python tests\test_secciones_se_dibujan.py
import dataclasses
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from database import bd
bd.conectar = lambda *a, **k: None  # antes de importar los modelos: sin tocar la base real
import flet as ft
from flet.utils.validation import validate
from models import configModel
configModel._cache = dict(configModel.DEFECTOS)
from routers.navegacion import registrar_secciones
from ui.shell import Contexto, Shell


class PaginaFalsa:
    def __init__(self):
        self.overlay, self.services, self.controls = [], [], []
        self.window = SimpleNamespace(maximized=False)
        self.width, self.height = 1900, 1000

    def update(self, *a):
        pass

    def run_task(self, *a):
        pass

    def run_thread(self, *a):
        pass


def revisar(control, vistos):
    if id(control) in vistos or isinstance(control, PaginaFalsa):
        return
    vistos.add(id(control))
    if isinstance(control, (list, tuple)):
        for c in control:
            revisar(c, vistos)
    elif isinstance(control, ft.BaseControl):
        validate(control)
        for campo in dataclasses.fields(control):
            if campo.name not in ("parent", "page"):
                revisar(getattr(control, "_" + campo.name, None) or control.__dict__.get(campo.name), vistos)


shell = Shell(PaginaFalsa())
registrar_secciones(shell)
revisadas = 0
for clave, fabrica in shell._fabricas.items():
    contexto = Contexto(pagina=shell.pagina, usuario={"id_usuario": 1, "nombre": "A", "rol": "Administrador"},
                        ir_a=lambda *a, **k: None, pedir_admin=lambda *a: None, exigir=lambda *a, **k: None)
    try:
        seccion = fabrica(contexto)
    except Exception as err:
        raise AssertionError(f"la sección {clave} no se pudo construir: {err}") from err
    vistos = set()
    try:
        revisar(seccion.contenido, vistos)
    except ValueError as err:
        raise AssertionError(f"la sección {clave} tiene un control inválido: {err}") from err
    assert len(vistos) > 5, f"{clave}: no se recorrió el contenido"
    revisadas += 1
assert revisadas >= 9, revisadas
print("OK")
