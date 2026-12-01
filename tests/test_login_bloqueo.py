# Prueba del bloqueo de login con una base falsa.
# Ejecutar: .venv\Scripts\python tests\test_login_bloqueo.py
import os
import sys
from datetime import datetime, timedelta

import bcrypt

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from models import loginModel

HASH = bcrypt.hashpw(b"buena", bcrypt.gensalt()).decode()
USUARIOS = {"luis": {"id_usuario": 2, "usuario": "luis", "rol": "Facturador", "password": HASH}}
BLOQUEOS = {}  # usuario -> {"intentos", "bloqueado_hasta"}


class Cursor:
    def execute(self, sql, params=()):
        self.fila = None
        if sql.startswith("SELECT * FROM usuarios"):
            self.fila = USUARIOS.get(params[0])
        elif sql.startswith("SELECT intentos"):
            self.fila = BLOQUEOS.get(params[0])
        elif sql.startswith("INSERT INTO pos_bloqueo_login"):
            BLOQUEOS[params[0]] = {"intentos": params[1], "bloqueado_hasta": params[2]}
        elif sql.startswith("UPDATE pos_bloqueo_login"):
            BLOQUEOS[params[0]] = {"intentos": 0, "bloqueado_hasta": None}
        else:
            raise AssertionError(sql)

    def fetchone(self):
        return dict(self.fila) if self.fila else None

    def close(self):
        pass


class Conexion:
    cursor = lambda self, dictionary=False: Cursor()
    commit = close = lambda self: None


anotadas = []
loginModel.conectar = Conexion
loginModel.bitacoraModel.registrar = lambda *a, **k: anotadas.append(a)
T0 = datetime(2026, 12, 1, 10, 0)


def entrar(clave, ahora=T0, usuario="luis"):
    return loginModel.iniciar_sesion(usuario, clave, _ahora=ahora)


# test_cinco_fallos_bloquea
for _ in range(4):
    assert entrar("mala") is None and loginModel.ultimo_bloqueo is None
assert entrar("mala") is None
assert loginModel.ultimo_bloqueo == T0 + timedelta(minutes=15)
assert anotadas == [(2, "login_bloqueado", "usuario: luis")], anotadas

# test_bloqueado_no_entra_con_clave_buena
assert entrar("buena", T0 + timedelta(minutes=14)) is None
assert loginModel.ultimo_bloqueo == T0 + timedelta(minutes=15)

# test_vence_a_los_15_min
assert entrar("buena", T0 + timedelta(minutes=15))["id_usuario"] == 2
assert loginModel.ultimo_bloqueo is None
assert BLOQUEOS["luis"] == {"intentos": 0, "bloqueado_hasta": None}

# test_acierto_resetea
for _ in range(4):
    entrar("mala")
assert entrar("buena") is not None and BLOQUEOS["luis"]["intentos"] == 0
for _ in range(4):
    entrar("mala")
assert loginModel.ultimo_bloqueo is None  # cuatro fallos tras el acierto: no bloquea

# usuario inexistente también cuenta, por su nombre
BLOQUEOS.clear(); anotadas.clear()
for _ in range(5):
    entrar("x", usuario="fantasma")
assert loginModel.ultimo_bloqueo is not None and anotadas == [(0, "login_bloqueado", "usuario: fantasma")]
print("OK")
