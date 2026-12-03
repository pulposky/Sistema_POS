# Prueba del diálogo F3 con página y base falsas.
# Ejecutar: .venv\Scripts\python tests\test_busqueda_dialogo.py
import asyncio
import os
import sys
from types import SimpleNamespace
from unittest.mock import MagicMock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
import flet as ft
from utils import buscarProducto as bp

PRODS = [
    {"id_producto": 1, "nombre": "Abono Orgánico", "codigo": "A1", "categoria": "Abonos", "precio": 10, "stock": 0,
     "unidad": "UND", "presentaciones_texto": "UND · Caja x10"},
    {"id_producto": 2, "nombre": "Abono Químico", "codigo": "A2", "categoria": "Abonos", "precio": 5, "stock": 4,
     "unidad": "UND"},
]
consultas = []
bp.buscar_candidatos = lambda t: consultas.append(t) or PRODS
bp.listar_categorias = lambda: ["Abonos"]
agregados = []
pagina = MagicMock(width=1000, height=700)
dlg = bp.buscar_producto_view(pagina, agregados.append, texto_inicial="abono organico", exigir=lambda *a: None)
filas = dlg.content.controls[1].controls
assert len(filas) == 1 and consultas == ["abono organico"]  # solo la que tiene todas las palabras
assert dlg.content.width == 800 and dlg.content.height == 560
textos = [c.value for c in filas[0].content.controls]
assert "UND · Caja x10" in textos and "$10.00" in textos and "0" in textos
assert filas[0].content.controls[-1].color == ft.Colors.RED  # stock 0 en rojo

# sin precio: no sale la columna de precio
dlg2 = bp.buscar_producto_view(pagina, agregados.append, mostrar_precio=False, texto_inicial="abono")
assert len(dlg2.content.controls[1].controls[0].content.controls) == 5

# Enter elige -> cantidad -> agrega
dlg2.content.controls[0].controls[0].on_submit(None)
cantidad = dlg2.content.controls[-2]
cantidad.value = "2"
cantidad.on_submit(None)
assert agregados and agregados[0]["cantidad"] == 2 and agregados[0]["nombre"] == "Abono Orgánico"

# Enter antes de que corra la búsqueda de 250 ms: busca el texto actual y elige ese producto (I7)
dlg3 = bp.buscar_producto_view(pagina, agregados.append, texto_inicial="abono organico")
campo3 = dlg3.content.controls[0].controls[0]
campo3.value = "abono quimico"
campo3.on_submit(None)
cant3 = dlg3.content.controls[-2]
cant3.on_submit(None)
assert agregados[-1]["nombre"] == "Abono Químico" and consultas[-1] == "abono quimico"

# flechas, Esc y mínimo de caracteres
evento = lambda k: SimpleNamespace(key=k)
asyncio.run(dlg.al_teclado(evento("ArrowDown")))
asyncio.run(dlg.al_teclado(evento("Escape")))
assert dlg.open is False
print("OK")
