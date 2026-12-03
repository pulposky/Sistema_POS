# Pruebas de crear_cajeros_prueba (funciones falsas, no toca la base).
# Ejecutar: .venv\Scripts\python tests\test_cajeros_prueba.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from database import crear_cajeros_prueba


def test_crea_cuatro():
    hechos = []
    creados = crear_cajeros_prueba.crear(
        "clave123", crear=lambda *a: hechos.append(a), existe=lambda u: False)
    assert creados == ["cajero1", "cajero2", "cajero3", "cajero4"]
    assert hechos[0] == ("Cajero 1", "cajero1", "clave123", "Facturador")
    assert len(hechos) == 4


def test_salta_existentes():
    hechos = []
    creados = crear_cajeros_prueba.crear(
        "clave123", crear=lambda *a: hechos.append(a), existe=lambda u: u in ("cajero1", "cajero3"))
    assert creados == ["cajero2", "cajero4"]
    assert [h[1] for h in hechos] == creados


test_crea_cuatro()
test_salta_existentes()
print("OK")
