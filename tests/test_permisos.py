# Prueba de permisos y bitácora sin base real.
# Ejecutar: .venv\Scripts\python tests\test_permisos.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from models import bitacoraModel
from utils import permisos

ADMIN = {"rol": "admin"}
FACT = {"rol": "facturador", "permisos": {}}

assert list(permisos.CATALOGO)[:3] == ["vender", "vender_sin_stock", "editar_productos"] and len(permisos.CATALOGO) == 12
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
print("OK")
