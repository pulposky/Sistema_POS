# guardar_remision con una conexión falsa (no toca la base real).
# Ejecutar: .venv\Scripts\python tests\test_remision_modelo.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from models import remisionesModel


class CursorFalso:
    lastrowid = 5

    def __init__(self, bd):
        self.bd = bd

    def execute(self, sql, params=()):
        self.bd.sqls.append((sql, params))

    def close(self):
        pass


class BDFalsa:
    def __init__(self):
        self.sqls, self.confirmada, self.revertida = [], False, False

    def cursor(self, **_):
        return CursorFalso(self)

    def commit(self):
        self.confirmada = True

    def rollback(self):
        self.revertida = True

    def close(self):
        pass


bd = BDFalsa()
remisionesModel.conectar = lambda: bd
datos = {"fecha": "2026-11-29 10:00:00", "tipo_remision": "Retiro por Donacion",
         "id_cliente": 3, "id_usuario": 2, "notas": "para el vivero"}
assert remisionesModel.guardar_remision(datos, [{"id": 8, "cantidad": 2}]) == 5
assert bd.confirmada and not bd.revertida
assert bd.sqls[0][1][-1] == "para el vivero"  # las notas llegan a la cabecera
assert bd.sqls[1][1] == (5, 8, 2) and bd.sqls[2][1] == (2, 8)  # detalle y descuento de stock

# Sin notas: cadena vacía, también guarda
bd = BDFalsa()
remisionesModel.conectar = lambda: bd
assert remisionesModel.guardar_remision({k: v for k, v in datos.items() if k != "notas"}, []) == 5
assert bd.sqls[0][1][-1] == "" and bd.confirmada
print("OK")
