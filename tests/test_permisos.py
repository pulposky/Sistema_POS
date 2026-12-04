# Prueba de permisos y bitácora sin base real.
# Ejecutar: .venv\Scripts\python tests\test_permisos.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from models import bitacoraModel
from utils import permisos

ADMIN = {"rol": "admin"}
FACT = {"rol": "facturador", "permisos": {}}

assert list(permisos.CATALOGO)[:3] == ["vender", "vender_sin_stock", "editar_productos"] and len(permisos.CATALOGO) == 11 and "ver_costos" not in permisos.CATALOGO
assert all(permisos.tiene(ADMIN, p) for p in permisos.CATALOGO)  # test_admin_tiene_todo
assert [p for p in permisos.CATALOGO if permisos.tiene(FACT, p)] == ["vender"]  # solo vender
assert permisos.tiene({"rol": "facturador"}, "vender") and not permisos.tiene({"rol": "facturador"}, "credito")
assert permisos.tiene({"rol": "facturador", "permisos": {"credito": None}}, "credito")
assert permisos.tope_descuento(ADMIN) is None
assert permisos.tope_descuento(FACT) == 0.0
assert permisos.tope_descuento({"rol": "facturador", "permisos": {"descuentos": 10.0}}) == 10.0


def falla():
    raise RuntimeError("sin base")


bitacoraModel.conectar = falla
assert bitacoraModel.registrar(1, "x") is None
bitacoraModel.conectar = lambda: None  # sin base: conectar devuelve None
assert bitacoraModel.registrar(1, "x") is None

# --- test_cinco_fallos_bloquea_clave_admin ---
from types import SimpleNamespace
import flet as ft
from utils import solicitarAdmin, autorizar

solicitarAdmin.autenticar_admin = lambda password: None
anotadas = []
bitacoraModel.registrar = lambda *a, **k: anotadas.append(a)
pag = SimpleNamespace(update=lambda: None)
respuestas, bloqueos = [], []
d = solicitarAdmin.solicitar_password_admin(pag, respuestas.append, 7, lambda: bloqueos.append(1))
d.open = True
aceptar = d.actions[1]
for i in range(4):
    aceptar.on_click(None)
    assert d.open is True and respuestas == [], i  # aún reintenta
aceptar.on_click(None)
assert d.open is False and respuestas == [False] and bloqueos == [1]
assert anotadas == [(7, "clave_admin_fallida", "5 intentos fallidos")], anotadas
aceptar.on_click(None)  # ya cerrado: no repite nada
assert respuestas == [False] and len(anotadas) == 1

# --- test_pedir_motivo_minimo_5 ---
res = []
m = autorizar.pedir_motivo(pag, "Motivo", res.append)
campo, boton = m.content.content.controls[-1], m.actions[1]
assert m.scrollable is True  # M9: el contenido largo hace scroll
assert boton.disabled is True
campo.value = " a b c d  "  # 4 letras con espacios
campo.on_change(None)
assert boton.disabled is True
boton.on_click(None)
assert res == []
campo.value = " ab cde "
campo.on_change(None)
assert boton.disabled is False
boton.on_click(None)
assert res == ["ab cde"]
res2 = []
m2 = autorizar.pedir_motivo(pag, "Motivo", res2.append)
m2.open = True
m2.actions[0].on_click(None)
assert res2 == [False] and m2.open is False

print("OK")
