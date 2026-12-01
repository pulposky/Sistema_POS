# Prueba de guardar_permisos sin base real.
# Ejecutar: .venv\Scripts\python tests\test_admin_permisos.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from controllers import adminController as ac

ADMIN = {"id_usuario": 1, "nombre": "Ana", "rol": "Admin"}
USUARIOS = {1: {"id_usuario": 1, "nombre": "Ana", "rol": "Admin"},
            2: {"id_usuario": 2, "nombre": "Luis", "rol": "Facturador"}}
guardados, anotadas = [], []
ac.adminModel.obtener_usuario = USUARIOS.get
ac.permisosModel.cargar = lambda i: {"vender": None}
ac.permisosModel.guardar = lambda i, p: guardados.append((i, p))
ac.bitacoraModel.registrar = lambda *a, **k: anotadas.append(a)


def falla(*args):
    try:
        ac.guardar_permisos(*args)
    except ValueError:
        assert not guardados and not anotadas
        return
    raise AssertionError("debía lanzar ValueError")


falla(ADMIN, 1, {"vender": None})  # test_no_editar_permisos_de_admin
falla(ADMIN, 99, {"vender": None})  # no existe
falla(USUARIOS[2], 2, {"vender": None})  # test_solo_admin_edita
falla(ADMIN, 2, {"volar": None})  # test_clave_desconocida
falla(ADMIN, 2, {"descuentos": 101.0})  # test_tope_fuera_de_rango
falla(ADMIN, 2, {"descuentos": -1.0})

# test_registra_bitacora
ac.guardar_permisos(ADMIN, 2, {"vender": None, "descuentos": 10.0})
assert guardados == [(2, {"vender": None, "descuentos": 10.0})]
assert anotadas == [(1, "cambiar_permisos", "Luis: vender → vender, descuentos=10")], anotadas
print("OK")
