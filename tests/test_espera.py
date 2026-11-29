# Prueba de documentos en espera (sin UI).
# Ejecutar: .venv\Scripts\python tests\test_espera.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from controllers.esperaController import DocumentosEnEspera


def nuevo():
    return {"productos": [], "cliente": None}


def con_linea(doc, nombre):
    doc["productos"].append({"nombre": nombre})
    return doc


# Poner en espera una venta con 1 línea.
d = DocumentosEnEspera(nuevo)
con_linea(d.actual, "a")
d.poner_en_espera()
assert d.cuantos_en_espera() == 1
assert d.actual["productos"] == []

# Poner en espera una venta vacía: no se guarda.
d = DocumentosEnEspera(nuevo)
d.poner_en_espera()
assert d.cuantos_en_espera() == 0

# Retomar 0 con actual con líneas: se intercambian.
d = DocumentosEnEspera(nuevo)
con_linea(d.actual, "a")
d.poner_en_espera()
con_linea(d.actual, "b")
d.retomar(0)
assert d.actual["productos"] == [{"nombre": "a"}]
assert d.cuantos_en_espera() == 1
assert d.en_espera[0]["productos"] == [{"nombre": "b"}]

# Retomar con actual vacío: el vacío se descarta.
d = DocumentosEnEspera(nuevo)
con_linea(d.actual, "a")
d.poner_en_espera()
d.retomar(0)
assert d.actual["productos"] == [{"nombre": "a"}]
assert d.cuantos_en_espera() == 0

# terminar_actual no toca las que están en espera.
d = DocumentosEnEspera(nuevo)
con_linea(d.actual, "a")
d.poner_en_espera()
con_linea(d.actual, "b")
d.terminar_actual()
assert d.cuantos_en_espera() == 1
assert d.en_espera[0]["productos"] == [{"nombre": "a"}]
assert d.actual["productos"] == []

# Orden de inserción se mantiene.
d = DocumentosEnEspera(nuevo)
for n in ("x", "y", "z"):
    con_linea(d.actual, n)
    d.poner_en_espera()
assert [doc["productos"][0]["nombre"] for doc in d.en_espera] == ["x", "y", "z"]

# retomar fuera de rango lanza IndexError.
d = DocumentosEnEspera(nuevo)
con_linea(d.actual, "a")
d.poner_en_espera()
try:
    d.retomar(5)
    assert False, "debió lanzar IndexError"
except IndexError:
    pass

# quitar saca por identidad (la vendida), aunque haya otra igual; si no está, no hace nada.
d = DocumentosEnEspera(nuevo)
for n in ("a", "a"):
    con_linea(d.actual, n)
    d.poner_en_espera()
segunda = d.en_espera[1]
d.quitar(segunda)
assert d.cuantos_en_espera() == 1 and d.en_espera[0] is not segunda
d.quitar(segunda)
assert d.cuantos_en_espera() == 1

print('OK: 8 casos')
