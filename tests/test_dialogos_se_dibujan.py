# Cada diálogo, en cada estado, debe pasar la validación de Flet: un control inválido tumba toda la app.
# Ejecutar: .venv\Scripts\python tests\test_dialogos_se_dibujan.py
import asyncio
import dataclasses
import inspect
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from database import bd
bd.conectar = lambda *a, **k: None  # sin tocar la base real
import flet as ft
from flet.utils.validation import validate
from models import configModel
configModel._cache = dict(configModel.DEFECTOS)
from ui import soporte
from ui.componentes import confirmar
from utils import autorizar, buscarCliente, buscarProveedor, cajaDialogos, crearP_C, solicitarAdmin
from utils.confirmacion import confirmar_view
from utils.notificaciones import mostrar_notificacion


class PaginaFalsa:
    def __init__(self):
        self.overlay, self.services, self.controls, self.tareas = [], [], [], []
        self.window = SimpleNamespace(maximized=False)
        self.width, self.height = 1280, 700

    def update(self, *a):
        pass

    def run_task(self, *a):
        self.tareas.append(a)
        return SimpleNamespace(cancel=lambda: None)


def revisar(control, vistos=None):
    """Valida el control y todo lo que contiene, también lo oculto."""
    vistos = set() if vistos is None else vistos
    if id(control) in vistos or isinstance(control, PaginaFalsa):
        return
    vistos.add(id(control))
    if isinstance(control, (list, tuple)):
        for c in control:
            revisar(c, vistos)
    elif isinstance(control, ft.BaseControl):
        validate(control)
        for campo in dataclasses.fields(control):
            if campo.name not in ("parent", "page"):
                revisar(getattr(control, campo.name, None), vistos)


def campos(control):
    if isinstance(control, (list, tuple)):
        for c in control:
            yield from campos(c)
    elif isinstance(control, ft.BaseControl):
        if isinstance(control, ft.TextField):
            yield control
        for campo in dataclasses.fields(control):
            if campo.name not in ("parent", "page", "data"):
                yield from campos(getattr(control, campo.name, None))


pag = PaginaFalsa()
tecla = lambda d, k: asyncio.run(d.al_teclado(SimpleNamespace(key=k))) if inspect.iscoroutinefunction(d.al_teclado) \
    else d.al_teclado(SimpleNamespace(key=k))
estados = 0


def ver(d):
    global estados
    revisar(d)
    estados += 1


# ---- buscar cliente y proveedor: inicial, con resultados, sin resultados, error, edición ----
CLIENTES = [{"id_cliente": i, "nombre": f"Cliente {i}", "documento": f"10{i}", "telefono": "300", "rol": "Cliente",
             "direccion": "Calle 1"} for i in range(60)]
for modulo, nombre, fabrica, datos in (
        (buscarCliente, "buscar_cliente", buscarCliente.buscar_cliente_view, CLIENTES),
        (buscarProveedor, "buscar_proveedor", buscarProveedor.buscar_proveedor_view,
         [{"id_proveedor": 1, "nombre": "Abonos SA"}, {"id_proveedor": 2, "nombre": ""}])):
    elegidos = []
    d = fabrica(pag, elegidos.append)
    ver(d)  # estado inicial
    campo = next(campos(d))
    campo.value = "a"
    setattr(modulo, nombre, lambda t: datos)
    d = fabrica(pag, elegidos.append)
    campo = next(campos(d))
    campo.value = "a"
    campo.on_change(None)
    asyncio.run(pag.tareas[-1][0]())  # la búsqueda de 250 ms; con resultados (tope de 50 filas)
    ver(d)
    for k in ("Arrow Down", "Arrow Down", "Arrow Up"):
        tecla(d, k)
        ver(d)
    if nombre == "buscar_cliente":
        tecla(d, "F4")  # edición
        ver(d)
        assert any(c.label == "Nombre" for c in campos(d) if c.value)
        next(c for c in campos(d) if c.label == "Nombre").value = ""
        next(c for c in campos(d) if c.label == "Nombre").on_submit(None)  # error junto al campo
        assert next(c for c in campos(d) if c.label == "Nombre").error
        ver(d)
    d = fabrica(pag, elegidos.append)
    campo = next(campos(d))
    campo.value = "zzz"
    setattr(modulo, nombre, lambda t: [])
    campo.on_submit(None)  # sin resultados
    ver(d)
    setattr(modulo, nombre, lambda t: 1 / 0)
    d = fabrica(pag, elegidos.append)
    campo = next(campos(d))
    campo.value = "x"
    campo.on_submit(None)  # error de conexión
    ver(d)
    setattr(modulo, nombre, lambda t: datos)
    campo.on_submit(None)  # Enter reintenta y elige
    assert len(elegidos) == 1 and d.open is False, nombre

# ---- crear: elegir, cada formulario y sus errores ----
for tipo in ("cliente", "proveedor"):
    d = crearP_C.Crear(pag, lambda _: None, tipo_tercero=tipo, exigir=lambda p, al, **k: al(None, None))
    ver(d)
    tecla(d, "2")
    ver(d)
    tecla(d, "Enter")  # formulario del tercero
    ver(d)
    d.actions[1].on_click(None)  # nombre vacío: error junto al campo
    assert any(c.error for c in campos(d))
    ver(d)
    d.actions[0].on_click(None)  # Atrás
    ver(d)
    tecla(d, "1")
    tecla(d, "Enter")  # formulario de producto
    ver(d)
    d.actions[1].on_click(None)
    assert any(c.error for c in campos(d))
    ver(d)

# ---- diálogos pequeños ----
ver(confirmar_view(pag, "¿Anular la factura #42?", lambda si: None))
confirmar(pag, "¿Borrar?", lambda si: None)
ver(pag.overlay[-1])
d = solicitarAdmin.solicitar_password_admin(pag, lambda a: None, 1)
ver(d)
solicitarAdmin.autenticar_admin = lambda p: None
d.actions[1].on_click(None)  # contraseña incorrecta: error en el campo
assert any(c.error for c in campos(d))
ver(d)
ver(autorizar.pedir_motivo(pag, "Motivo de la anulación", lambda m: None))
ver(autorizar.pedir_motivo(pag, "Motivo", lambda m: None, extra=ft.Text("Factura #1"), nota="Queda en la bitácora."))
d = cajaDialogos.pedir_monto(pag, "Abrir caja", "Base en efectivo", lambda n: None, "Cuenta el efectivo.")
ver(d)
next(campos(d)).value = "abc"
d.actions[1].on_click(None)
assert next(campos(d)).error
ver(d)

RESUMEN = {"base": 50000, "por_metodo": {"Efectivo": {"cantidad": 3, "total": 90000},
                                        "Mixto": {"cantidad": 1, "total": 40000}},
           "mixto_efectivo": 10000, "mixto_transferencia": 30000, "web": {"cantidad": 1, "total": 20000, "efectivo": 5000},
           "anuladas": {"cantidad": 0, "total": 0}, "devoluciones": {"cantidad": 1, "efectivo": 3000},
           "esperado_efectivo": 152000, "contado": 150000, "diferencia": -2000}
for contado, dif in ((150000, -2000), (152000, 0), (155000, 3000), (None, None)):
    pag.overlay.clear()
    cajaDialogos.resumen_cierre(pag, dict(RESUMEN, contado=contado, diferencia=dif), {"id_turno": 7})
    ver(pag.overlay[-1])
    asyncio.run(pag.overlay[-1].al_teclado(SimpleNamespace(key="Enter")))
    assert pag.overlay[-1].open is False

pag.overlay.clear()
soporte.abrir_soporte(pag)
ver(pag.overlay[-1])
pag.overlay.clear()
mostrar_notificacion(pag, "Cliente creado.")
mostrar_notificacion(pag, "Falló.", error=True)
ver(pag.overlay)

assert estados > 40
print("OK")
