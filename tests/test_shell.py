# Prueba de la carcasa sin ventana real.
# Ejecutar: .venv\Scripts\python tests\test_shell.py
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from models import configModel
configModel._cache = dict(configModel.DEFECTOS)  # sin tocar la base real
import flet as ft
from models import bitacoraModel, permisosModel
bitacoraModel.registrar = lambda *a, **k: None  # sin tocar la base real
permisosModel.cargar = lambda id_usuario: {}  # sin tocar la base real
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


def tecla(key, ctrl=False, alt=False, shift=False):
    return SimpleNamespace(key=key, ctrl=ctrl, shift=shift, alt=alt)


# items_visibles por rol
admin = items_visibles({"rol": "admin"})
assert not any(b for _, b in admin)
assert "entradas" in [c for c, _ in admin]
fact = dict(items_visibles({"rol": "facturador"}))
assert fact["entradas"] and fact["admin"]
assert not fact["vender"]
try:
    items_visibles({"rol": "otro"})
    raise AssertionError("debía lanzar PermissionError")
except PermissionError:
    pass

# Ventana maximizada y tema al crear
pagina = PaginaFalsa()
shell = Shell(pagina)
shell._contar = lambda: 4  # sin base real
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

# ir_a(clave, carga=...) entrega la carga a la sección que se abre, también la primera vez que se construye
recibidas = []
shell.registrar("cotizaciones", lambda ctx: Seccion(ft.Text("c"), al_recibir=lambda d: recibidas.append(d)))
shell.ir_a("cotizaciones", carga={"productos": []})
shell.ir_a("cotizaciones")
assert recibidas == [{"productos": []}]
shell.ir_a("vender")

# Esc con un diálogo abierto lo cierra y no llega a la sección
dialogo = ft.AlertDialog(title=ft.Text("x"))
pagina.overlay.append(dialogo)
dialogo.open = True
pagina.on_keyboard_event(tecla("Escape"))
assert dialogo.open is False
assert teclas == ["F2"]

# Ctrl+4 salta al cuarto ítem visible (Pedidos web)
otros = []
shell.registrar("pedidos_web", lambda ctx: Seccion(ft.Text("web"), al_mostrar=lambda: otros.append("web")))
pagina.on_keyboard_event(tecla("4", ctrl=True))
assert otros == ["web"]
# Ctrl+4 sobre la sección ya activa no hace nada (ni vuelve a llamar al_mostrar)
pagina.on_keyboard_event(tecla("4", ctrl=True))
assert otros == ["web"]
# El menú: Cotizaciones y Caja van justo después de Vender, y Ctrl+1..9 llega a los nueve primeros
from ui.shell import ITEMS_MENU
assert [c for c, *_ in ITEMS_MENU][:4] == ["vender", "cotizaciones", "caja", "pedidos_web"]
assert [c for c, _ in items_visibles({"rol": "admin"})][1:3] == ["cotizaciones", "caja"]
assert dict(items_visibles({"rol": "facturador"}))["caja"] is False
assert dict(items_visibles({"rol": "facturador"}))["cotizaciones"] is False
nueve = []
shell.registrar("soporte", lambda ctx: Seccion(ft.Text("s")))
shell.ir_a = lambda clave, **kw: nueve.append(clave)
pagina.on_keyboard_event(tecla("9", ctrl=True))
assert nueve == [shell._visibles[8][0]], nueve
del shell.ir_a
# AltGr (ctrl+alt) + 1 no cambia de sección: se está escribiendo "|"
n_vender = len(mostradas)
pagina.on_keyboard_event(tecla("1", ctrl=True, alt=True))
assert len(mostradas) == n_vender and shell._clave_activa == "pedidos_web"
# Ctrl+Shift+1 tampoco
pagina.on_keyboard_event(tecla("1", ctrl=True, shift=True))
assert shell._clave_activa == "pedidos_web"
# Un diálogo de show_dialog (DatePicker) bloquea las teclas de la sección y Esc usa pop_dialog
fecha = ft.DatePicker()
fecha.open = True
cerrados = []
pagina._dialogs = SimpleNamespace(controls=[fecha])


def pop_dialog():
    fecha.open = False
    cerrados.append(1)
    return fecha


pagina.pop_dialog = pop_dialog
pagina.on_keyboard_event(tecla("F2"))
assert teclas == ["F2"] and not cerrados
pagina.on_keyboard_event(tecla("Escape"))
assert cerrados == [1] and fecha.open is False
pagina._dialogs = SimpleNamespace(controls=[])

# salir con puede_salir que avisa: no vuelve al login hasta confirmar
logins = []
shell.mostrar_login = lambda: (logins.append(1), shell._secciones.clear())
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


# Un diálogo con su propio teclado lo recibe todo (incluido Esc); la sección no
propias = []
dialogo2 = ft.AlertDialog(title=ft.Text("y"))
dialogo2.al_teclado = lambda e: propias.append(e.key)
pagina.overlay.append(dialogo2)
dialogo2.open = True
n_teclas = len(teclas)
pagina.on_keyboard_event(tecla("Enter"))
pagina.on_keyboard_event(tecla("Escape"))
assert propias == ["Enter", "Escape"] and dialogo2.open is True and len(teclas) == n_teclas
dialogo2.open = False

# Un manejador asíncrono se lanza como tarea de la página
tareas = []
pagina.run_task = lambda fn, *a: tareas.append(fn)
dialogo3 = ft.AlertDialog(title=ft.Text("z"))


async def _asincrono(e):
    return True


dialogo3.al_teclado = _asincrono
pagina.overlay.append(dialogo3)
dialogo3.open = True
pagina.on_keyboard_event(tecla("Enter"))
assert len(tareas) == 1
dialogo3.open = False

# Un ítem con candado pasa el admin desbloqueado a la fábrica por el Contexto
ctxs = []
shell2 = Shell(PaginaFalsa())
shell2._contar = lambda: None
shell2.registrar("entradas", lambda ctx: ctxs.append(ctx) or Seccion(ft.Text("e")))
shell2.entrar({"nombre": "Fer", "rol": "facturador"}, "vender")
pedidos = []
shell2.pedir_admin = lambda cb: pedidos.append(cb)
shell2.ir_a("entradas")
assert len(pedidos) == 1 and not ctxs
pedidos[0]({"nombre": "Jefe", "rol": "admin"})
assert ctxs[0].admin == {"nombre": "Jefe", "rol": "admin"}

# Facturas es una sola sección sin candado (editar pide la clave dentro); ya no hay "Actualizar facturas"
assert "actualizar_facturas" not in [c for c, _ in items_visibles({"rol": "admin"})]
assert dict(items_visibles({"rol": "facturador"}))["facturas"] is False
# Una clave admin-only pide admin al facturador y no construye la sección
for clave in ("entradas",):
    ctxs.clear()
    pedidos.clear()
    shell2.registrar(clave, lambda ctx: ctxs.append(ctx) or Seccion(ft.Text("x")))
    shell2.ir_a(clave)
    assert len(pedidos) == 1 and not ctxs, clave

# Al volver al login se limpia el estado del usuario anterior
shell2.mostrar_login = Shell.mostrar_login.__get__(shell2)
shell2.poner_contador("pedidos_web", 3)
shell2.pagina.add = lambda *c: None
shell2.mostrar_login()
assert shell2._secciones == {} and shell2._contadores == {}

# Contador de pedidos web: se pone al entrar, None no rompe ni pone insignia, y el bucle de 60 s muere al salir
assert shell._contadores["pedidos_web"] == 4
shell._pintar()
# Flet 1.1.4 no dibuja el badge del destino: va en el icono (Icon.badge)
etiquetas = {d.label: d.icon.badge for d in shell._rail.destinations}
assert isinstance(etiquetas["Pedidos web"], ft.Badge) and etiquetas["Pedidos web"].label == "4"
assert etiquetas["Vender"] is None
shell.poner_contador("pedidos_web", None)  # la base falló: sin insignia y sin error
assert all(isinstance(d.icon, ft.Icon) and d.icon.badge is None for d in shell._rail.destinations)

# test_badge_en_icono: con 8 hay badge "8"; con 0 el icono es normal
shell.poner_contador("pedidos_web", 8)
dest = {d.label: d for d in shell._rail.destinations}["Pedidos web"]
assert isinstance(dest.icon.badge, ft.Badge) and dest.icon.badge.label == "8"
shell.poner_contador("pedidos_web", 0)
dest = {d.label: d for d in shell._rail.destinations}["Pedidos web"]
assert isinstance(dest.icon, ft.Icon) and dest.icon.badge is None

# test_reenfocar_restaura_teclado y foco de la ventana
shell.pagina.on_keyboard_event = None
shell.reenfocar()
assert shell.pagina.on_keyboard_event == shell._teclado
shell.pagina.on_keyboard_event = None
shell.pagina.window.on_event(SimpleNamespace(type=ft.WindowEventType.BLUR))
assert shell.pagina.on_keyboard_event is None
shell.pagina.window.on_event(SimpleNamespace(type=ft.WindowEventType.FOCUS))
assert shell.pagina.on_keyboard_event == shell._teclado
assert shell._ctx.reenfocar == shell.reenfocar

import asyncio
bucles = []
shell3 = Shell(PaginaFalsa())
shell3._contar = lambda: 7
shell3.pagina.run_task = lambda fn, *a: bucles.append(fn)
shell3.registrar("vender", lambda ctx: Seccion(ft.Text("v")))
shell3.entrar({"nombre": "Ana", "rol": "admin"})
assert len(bucles) == 1 and shell3._contadores["pedidos_web"] == 7
shell3.mostrar_login = Shell.mostrar_login.__get__(shell3)
shell3.pagina.add = lambda *c: None
shell3.mostrar_login()  # salir: el bucle pendiente debe terminar sin tocar el contador
_dormir = asyncio.sleep
asyncio.sleep = lambda s: _dormir(0)
asyncio.run(bucles[0]())
asyncio.sleep = _dormir
assert shell3._contadores == {}

# Permisos: items_visibles por permiso y exigir
conperm = dict(items_visibles({"rol": "facturador", "permisos": {"remisiones": None}}))
assert conperm["remisiones"] is False and conperm["compras"] is True


def shell_con(usuario, admin_falso):
    sh = Shell(PaginaFalsa())
    sh._contar = lambda: None
    sh.usuario = usuario
    sh.pedir_admin = admin_falso
    return sh


def no_pedir(cb):
    raise AssertionError("no debía pedir la clave")


recibido = []
shell_con({"rol": "facturador", "permisos": {"descuentos": 5.0}}, no_pedir).exigir(
    "descuentos", lambda a, m: recibido.append((a, m)))
assert recibido == [(None, None)]
jefe = {"id_usuario": 1, "rol": "admin"}
recibido.clear()
shell_con({"rol": "facturador"}, lambda cb: cb(jefe)).exigir("descuentos", lambda a, m: recibido.append((a, m)))
assert recibido == [(jefe, None)]
# Cancelar la clave no llama a nada
recibido.clear()
shell_con({"rol": "facturador"}, lambda cb: None).exigir("descuentos", lambda a, m: recibido.append((a, m)))
assert recibido == []

# test_pedir_admin_bloqueado_muestra_aviso
from datetime import datetime, timedelta
bloq = Shell(PaginaFalsa())
bloq.usuario = {"rol": "facturador"}
bloq._visibles = items_visibles(bloq.usuario)
bloq._clave_bloqueada_hasta = datetime.now() + timedelta(minutes=3)
bloq._pintar = lambda: None
bloq.pedir_admin(lambda a: (_ for _ in ()).throw(AssertionError("no debía autorizar")))
snacks = [c for c in bloq.pagina.overlay if isinstance(c, ft.SnackBar)]
assert len(snacks) == 1 and "Demasiados intentos" in snacks[0].content.value
assert not any(isinstance(c, ft.AlertDialog) for c in bloq.pagina.overlay)

# test_exigir_accion_registra_solo_con_admin
anotadas = []
bitacoraModel.registrar = lambda *a, **k: anotadas.append((a, k))
fact = {"id_usuario": 2, "rol": "facturador", "permisos": {"descuentos": 5.0}}
shell_con(fact, no_pedir).exigir("descuentos", lambda a, m: None, accion="descuento")
assert anotadas == []  # con permiso propio: sin bitácora
shell_con({"id_usuario": 2, "rol": "facturador"}, lambda cb: None).exigir(
    "descuentos", lambda a, m: None, accion="descuento")
assert anotadas == []  # cancelado: sin bitácora
shell_con({"id_usuario": 2, "rol": "facturador"}, lambda cb: cb(jefe)).exigir(
    "descuentos", lambda a, m: None, accion="descuento", detalle="10%")
assert anotadas == [((2, "descuento", "10%"), {"id_autoriza": 1, "motivo": None})], anotadas

# Diálogo de monto de la caja: Enter acepta (número >= 0), Esc cancela
import asyncio
from utils.cajaDialogos import pedir_monto
pag = PaginaFalsa()
montos = []
dlg = pedir_monto(pag, "Abrir caja", "Base", montos.append)
dlg.open = True
for malo in ("abc", "-5", "nan", "inf", ""):
    dlg.content.controls[-1].value = malo
    asyncio.run(dlg.al_teclado(tecla("Enter")))
assert montos == [] and dlg.open is not False
dlg.content.controls[-1].value = "50000"
asyncio.run(dlg.al_teclado(tecla("Enter")))
assert montos == [50000.0] and dlg.open is False
dlg2 = pedir_monto(pag, "Cerrar caja", "Efectivo contado", montos.append)
asyncio.run(dlg2.al_teclado(tecla("Escape")))
assert montos == [50000.0, False]
# M3: el punto o la coma separan miles en pesos
from utils.cajaDialogos import leer_monto
assert leer_monto("100.000") == leer_monto("100,000") == leer_monto("100000") == 100000.0
assert leer_monto("1.250.000") == 1250000.0 and leer_monto("1,5") == 1.5 and leer_monto("0") == 0.0
assert leer_monto("abc") is None and leer_monto("") is None and leer_monto("nan") is None
dlg3 = pedir_monto(pag, "Abrir caja", "Base", montos.append)
dlg3.content.controls[-1].value = "100.000"
asyncio.run(dlg3.al_teclado(tecla("Enter")))
assert montos[-1] == 100000.0, montos

# test_claves_falladas_sobreviven_a_cerrar_el_dialogo (I1)
from utils import solicitarAdmin
solicitarAdmin.autenticar_admin = lambda password: None
bitacoraModel.registrar = lambda *a, **k: None
cont = Shell(PaginaFalsa())
cont.usuario = {"id_usuario": 3, "rol": "facturador"}
cont._pintar = lambda: None
resp = []
for ronda in range(2):  # 4 fallos + Esc, y otra vez: el 5.o fallo debe bloquear
    cont.pedir_admin(resp.append)
    dlg = [c for c in cont.pagina.overlay if isinstance(c, ft.AlertDialog)][-1]
    for _ in range(4 if ronda == 0 else 1):
        dlg.actions[1].on_click(None)
    if ronda == 0:
        dlg.actions[0].on_click(None)
assert cont._clave_bloqueada_hasta is not None
solicitarAdmin.autenticar_admin = lambda password: {"id_usuario": 1}
cont._clave_bloqueada_hasta = datetime.now() - timedelta(seconds=1)  # bloqueo vencido: vuelve a cero
cont.pedir_admin(resp.append)
assert cont._claves_falladas == 0 and cont._clave_bloqueada_hasta is None

print("OK")
