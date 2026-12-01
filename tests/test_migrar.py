# Pruebas del runner de migraciones (conexión falsa, no toca la real).
# Ejecutar: .venv\Scripts\python tests\test_migrar.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from database import migrar


class Cursor:
    def __init__(self, con):
        self.con = con

    def execute(self, sql, params=None):
        if self.con.falla_en and self.con.falla_en in sql:
            raise ValueError('boom')
        self.con.sqls.append((sql, params))

    def fetchall(self):
        return [(n,) for n in self.con.hechas]


class Conexion:
    def __init__(self, hechas=(), falla_en=None):
        self.hechas, self.falla_en, self.sqls = list(hechas), falla_en, []

    def cursor(self):
        return Cursor(self)

    def commit(self):
        pass


def test_aplica_en_orden_y_salta_aplicadas():
    con = Conexion(hechas=['000_integracion_web.sql'])
    assert migrar.aplicar(con) == ['001_apartado_venta.sql', '002_pos_seguridad_caja.sql']
    registros = [p[0] for s, p in con.sqls if p]
    assert registros == ['001_apartado_venta.sql', '002_pos_seguridad_caja.sql']
    # PREPARE/EXECUTE van como sentencias separadas y los ';' de comentarios no cortan
    assert any(s.startswith('PREPARE stmt') for s, _ in con.sqls)
    assert not any(s.startswith('--') for s, _ in con.sqls)


def test_falla_con_nombre():
    con = Conexion(hechas=['000_integracion_web.sql', '001_apartado_venta.sql'], falla_en='pos_bitacora')
    try:
        migrar.aplicar(con)
    except RuntimeError as e:
        assert '002_pos_seguridad_caja.sql' in str(e)
    else:
        raise AssertionError('debía lanzar RuntimeError')


test_aplica_en_orden_y_salta_aplicadas()
test_falla_con_nombre()
print('OK: 2 casos')
