# Pruebas de configModel (conexión falsa, no toca la real).
# Ejecutar: .venv\Scripts\python tests\test_config.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from models import configModel as cm

tabla = {}


class Cursor:
    def execute(self, sql, params=None):
        if sql.startswith('INSERT'):
            tabla[params[0]] = params[1]

    def fetchall(self):
        return list(tabla.items())


class Conexion:
    def cursor(self):
        return Cursor()

    def commit(self):
        pass

    def close(self):
        pass


cm.conectar = Conexion

# Sin base: defectos sin AttributeError
cm.conectar = lambda: None
assert cm.obtener('nombre_negocio') == 'Mi Negocio'
cm.conectar = Conexion

# Un NULL en la tabla no pisa el defecto
tabla['telefono'] = None
tabla['nit'] = None
assert cm.obtener('logo') == 'assets/logo_generico.png' and cm.obtener('telefono') == ''
tabla.clear()
cm._cache = None

# Tabla vacía: devuelve el defecto
assert cm.obtener('nombre_negocio') == 'Mi Negocio'
assert cm.obtener('no_existe', 'x') == 'x'

# guardar refresca la caché
cm.guardar({'nombre_negocio': 'Tienda Ana', 'nit': '123'})
assert cm.obtener('nombre_negocio') == 'Tienda Ana'
assert cm.todas()['nit'] == '123' and cm.todas()['dias_vigencia_cotizacion'] == '15'
print('OK: 4 casos')
