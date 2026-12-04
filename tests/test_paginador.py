# Paginador: solo dibuja una página de filas. Ejecutar: .venv\Scripts\python tests\test_paginador.py
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
import flet as ft
from ui.componentes import Paginador

tabla = ft.DataTable(columns=[ft.DataColumn(ft.Text("n"))])
hechas = []
p = Paginador(SimpleNamespace(update=lambda: None), tabla,
              lambda n: hechas.append(n) or ft.DataRow(cells=[ft.DataCell(ft.Text(str(n)))]))
valores = lambda: [f.cells[0].content.value for f in tabla.rows]

p.mostrar(range(2001))
assert len(tabla.rows) == len(hechas) == 50 and p.barra.visible and p._atras.disabled and p._texto.value == "1–50 de 2001"
p.ir(1)
assert valores()[0] == "50" and not p._atras.disabled
p.ir(999)  # más allá del final: última página
assert valores() == ["2000"] and p._adelante.disabled and p._texto.value == "2001–2001 de 2001"
p.ir(-3)
assert valores()[0] == "0"
assert len(p.todas_las_filas()) == 2001  # exportar incluye todo
p.mostrar([1, 2])
assert valores() == ["1", "2"] and not p.barra.visible
p.mostrar([])
assert tabla.rows == [] and not p.barra.visible
from utils.montos import leer_cantidad
assert leer_cantidad("2.5") == leer_cantidad("2,5") == 2.5 and leer_cantidad("1000") == 1000 and leer_cantidad("230.00") == 230
assert leer_cantidad("2.500") is leer_cantidad("1,000") is leer_cantidad("x") is leer_cantidad("nan") is None  # ambiguas o no válidas
print("OK")
