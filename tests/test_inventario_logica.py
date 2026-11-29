# Prueba de Inventario y Entradas sin ventana real.
# Ejecutar: .venv\Scripts\python tests\test_inventario_logica.py
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from views import inventario as inv, entradas as ent
from ui.shell import Contexto


class PaginaFalsa:
    def __init__(self):
        self.overlay = []

    def update(self):
        pass

    def run_task(self, fn, *args):
        pass


def tecla(key, **mod):
    return SimpleNamespace(key=key, ctrl=mod.get("ctrl", False), alt=mod.get("alt", False),
                           shift=mod.get("shift", False), meta=False)


assert inv.formatear_cantidad(3.0) == "3" and inv.formatear_cantidad(2.5) == "2.50"
assert inv.formatear_cantidad(None) == "0"

inv.obtener_informe_inventario = lambda: [
    {"codigo": 1, "nombre": "A", "entradas": 5, "compras": 0, "ventas": 2, "remisiones": 0,
     "stock_final": -1, "unidad": "UND"}]
pag = PaginaFalsa()
ctx = Contexto(pagina=pag, usuario={"usuario": "u", "nombre": "N"}, ir_a=lambda *a: None,
               pedir_admin=lambda f: None)
sec = inv.inventario(ctx)
sec.al_mostrar()
assert not pag.overlay                                  # sin errores
assert sec.al_teclado(tecla("F5")) is True
assert sec.al_teclado(tecla("F5", ctrl=True)) is False  # con modificador no es atajo
assert sec.al_teclado(tecla("F1")) is False

generado = []
inv.crear_informe_inventario = lambda d: generado.append(d) or "x.xlsx"
assert sec.al_teclado(tecla("F2")) is True and generado
assert len(pag.overlay) == 1                            # aviso de éxito


def falla():
    raise RuntimeError("bd")


inv.obtener_informe_inventario = falla
sec.al_mostrar()
assert len(pag.overlay) == 2                            # aviso de error, sin excepción

sec2 = ent.entradas_view(ctx)
assert sec2.al_teclado(tecla("F9", alt=True)) is False
assert sec2.al_teclado(tecla("F2")) is False
print("OK")
