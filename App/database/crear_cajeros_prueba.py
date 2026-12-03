r"""Crea cajero1 a cajero4 (rol Facturador) para probar el POS. Salta los que ya existen.

Uso: .\.venv\Scripts\python.exe App\database\crear_cajeros_prueba.py <clave>
La clave se pasa por argumento: nunca se escribe en el repo.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


def crear(clave, crear=None, existe=None):
    """Crea los cajeros que falten y devuelve los logins creados."""
    if crear is None or existe is None:
        from controllers import adminController
        from models import adminModel
        crear = crear or adminController.crear_usuario_admin
        existe = existe or adminModel.existe_usuario
    creados = []
    for n in range(1, 5):
        login = f"cajero{n}"
        if existe(login):
            continue
        crear(f"Cajero {n}", login, clave, "Facturador")
        creados.append(login)
    return creados


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(r"Uso: python App\database\crear_cajeros_prueba.py <clave>")
        sys.exit(1)
    print("Creados:", ", ".join(crear(sys.argv[1])) or "ninguno (ya existían)")
