# Prueba de la búsqueda de productos (texto, orden y tildes) sin base real.
# Ejecutar: .venv\Scripts\python tests\test_busqueda.py
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from utils.textoBusqueda import normalizar, ordenar

assert normalizar("  ABONO   Orgánico ") == "abono organico"


def prod(nombre, codigo="", categoria=""):
    return {"nombre": nombre, "codigo": codigo, "categoria": categoria}


# test_orden_y_tildes
abono = prod("Abono Orgánico", "A1", "Abonos")
assert ordenar([abono], "ABONO organico") == [abono]
exacto, empieza, contiene = prod("Zeta", "123"), prod("123 tornillos", "T9"), prod("Caja 123 grande", "C1")
assert ordenar([contiene, empieza, exacto], "123") == [exacto, empieza, contiene]

# test_todas_las_palabras (también por categoría y código)
a, b = prod("Abono Orgánico", "A1", "Sustratos"), prod("Abono Químico", "A2", "Sustratos")
assert ordenar([a, b], "abono organico") == [a]
assert ordenar([a, b], "sustratos quimico") == [b]
assert ordenar([a, b], "abono taladro") == []
assert ordenar([a, b], "   ") == []

# test_maximo_50
muchos = [prod(f"Tornillo {i:03d}", f"T{i}") for i in range(80)]
resultado = ordenar(muchos, "tornillo")
assert len(resultado) == 50 and resultado[0]["nombre"] == "Tornillo 000"
print("OK")
