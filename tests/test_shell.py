# Prueba de la carcasa sin ventana real.
# Ejecutar: .venv\Scripts\python tests\test_shell.py
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
import flet as ft
from ui.shell import Seccion, Shell, items_visibles


class PaginaFalsa:
    def __init__(self):
        self.overlay = []
        self.controls = []
        self.window = SimpleNamespace(maximized=False)
        self.theme = None
        self.on_keyboard_event = None

    def update(self):
        pass

    def run_task(self, fn, *args):
        pass

    def add(self, *controles):
        self.controls.extend(controles)

    def clean(self):
        self.controls.clear()


def tecla(key, ctrl=False):
    return SimpleNamespace(key=key, ctrl=ctrl, shift=False, alt=False)


# items_visibles por rol
admin = items_visibles("admin")
assert not any(b for _, b in admin)
assert "entradas" in [c for c, _ in admin]
fact = dict(items_visibles("facturador"))
assert fact["entradas"] and fact["admin"]
assert not fact["vender"]
try:
    items_visibles("otro")
    raise AssertionError("debía lanzar PermissionError")
except PermissionError:
    pass

# Ventana maximizada y tema al crear
pagina = PaginaFalsa()
shell = Shell(pagina)
assert pagina.window.maximized is True
assert pagina.theme is not None

# ir_a dos veces: la fábrica una vez, al_mostrar dos
fabricas, mostradas, teclas = [], [], []


def fabrica_vender(ctx):
    fabricas.append(ctx)
    return Seccion(ft.Text("vender"), al_teclado=lambda e: teclas.append(e.key) or True,
                   al_mostrar=lambda: mostradas.append(1), puede_salir=lambda: "Tienes 1 venta en espera.")


shell.registrar("vender", fabrica_vender)
shell.entrar({"nombre": "Ana", "rol": "admin"})
shell.ir_a("vender")
assert len(fabricas) == 1, fabricas
assert len(mostradas) == 2, mostradas

# Tecla normal va a la sección activa
pagina.on_keyboard_event(tecla("F2"))
assert teclas == ["F2"]

# Esc con un diálogo abierto lo cierra y no llega a la sección
dialogo = ft.AlertDialog(title=ft.Text("x"))
pagina.overlay.append(dialogo)
dialogo.open = True
pagina.on_keyboard_event(tecla("Escape"))
assert dialogo.open is False
assert teclas == ["F2"]

# Ctrl+1 salta al primer ítem visible
otros = []
shell.registrar("pedidos_web", lambda ctx: Seccion(ft.Text("web"), al_mostrar=lambda: otros.append("web")))
pagina.on_keyboard_event(tecla("2", ctrl=True))
assert otros == ["web"]

# salir con puede_salir que avisa: no vuelve al login hasta confirmar
logins = []
shell.mostrar_login = lambda: logins.append(1)
respuestas = []
import ui.shell as modulo_shell
modulo_shell.confirmar = lambda pag, msg, al_responder: respuestas.append((msg, al_responder))
shell.ir_a("salir")
assert logins == []
assert len(respuestas) == 1 and "espera" in respuestas[0][0]
respuestas[0][1](False)
assert logins == []
respuestas[0][1](True)
assert logins == [1]
# Al salir se borran las secciones: volver a entrar construye otra vez
shell.entrar({"nombre": "Ana", "rol": "admin"})
assert len(fabricas) == 2

print("OK")
