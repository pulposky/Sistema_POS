# Panel de administración: cada sección carga solo al abrirse y pasa la validación de Flet con datos.
# Ejecutar: .venv\Scripts\python tests\test_admin_tablero.py
import dataclasses
import os
import sys
from datetime import date, datetime, timedelta
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'App'))
from database import bd
bd.conectar = lambda *a, **k: None  # antes de importar los modelos: sin tocar la base real
import flet as ft
from flet.utils.validation import validate
from controllers import adminController as ac
from models import bitacoraModel, configModel, permisosModel
configModel._cache = dict(configModel.DEFECTOS)
from ui.shell import Contexto
from utils.permisos import CATALOGO
from views import adminPanel


class PaginaFalsa:
    def __init__(self):
        self.overlay, self.services = [], []

    def update(self, *a):
        pass


def controles(c, vistos=None):
    """Todos los controles del árbol, cada uno validado con las reglas de Flet."""
    vistos = {} if vistos is None else vistos
    if isinstance(c, (list, tuple)):
        for h in c:
            controles(h, vistos)
    elif isinstance(c, ft.BaseControl) and id(c) not in vistos:
        vistos[id(c)] = c
        validate(c)
        for campo in dataclasses.fields(c):
            if campo.name not in ("parent", "page"):
                controles(getattr(c, campo.name, None), vistos)
    return list(vistos.values())


def textos(c):
    return [t.value for t in controles(c) if isinstance(t, ft.Text)]


def hay(c, texto):
    assert any(texto in t for t in textos(c)), f"falta «{texto}» en {textos(c)}"


llamadas = []


def anotar(nombre, valor):
    return lambda *a: (llamadas.append(nombre), valor)[1]


hoy = date.today()
CERO = dict.fromkeys(("ventas", "total", "hasta_esta_hora", "web_ventas", "web_total", "efectivo", "credito"), 0.0)
dias = [{"dia": hoy - timedelta(days=n), **CERO} for n in range(6, -1, -1)]
vacia = {"dias": dias, "mas_vendidos": [], "stock_bajo": [], "cajas": [], "ultimas_ventas": []}

ac.obtener_estadisticas = anotar("inicio", vacia)
ac.listar_usuarios = anotar("usuarios", [{"id_usuario": 1, "nombre": "Ana", "usuario": "ana", "rol": "Admin"},
                                         {"id_usuario": 2, "nombre": "Luis", "usuario": "luis", "rol": "Facturador", "bloqueado": 1}])
ac.listar_productos = anotar("productos", [
    {"id_producto": n, "codigo": str(n), "nombre": f"P{n}", "precio": 1500, "stock": n, "estado": "activo"} for n in range(120)])
filtros = []
bitacoraModel.listar = lambda *a: (filtros.append(a), [
    {"fecha": datetime.now(), "accion": "vender_sin_stock"}, {"fecha": datetime.now(), "accion": "algo_nuevo"}])[1]

pagina, admin = PaginaFalsa(), {"id_usuario": 1, "nombre": "Ana", "rol": "Admin"}
seccion = adminPanel.admin_panel_view(Contexto(pagina, admin, lambda *a: None, lambda f: None, admin=admin))
assert not llamadas, "construir el panel no consulta nada"
seccion.al_mostrar()
assert llamadas == ["inicio"], llamadas  # al entrar solo se carga lo que se ve


def abrir(nombre):
    next(b for b in controles(seccion.contenido) if isinstance(b, ft.TextButton) and b.content == nombre).on_click(None)


def tabla():
    return next(t for t in controles(seccion.contenido) if isinstance(t, ft.DataTable))


# Tienda sin ventas
hay(seccion.contenido, "Aún no hay ventas hoy")
hay(seccion.contenido, "Sin ventas en los últimos 7 días")
hay(seccion.contenido, "Ninguna caja abierta")

# Con ventas: compara contra ayer a la misma hora y separa los pedidos web
dias[-1].update(ventas=4.0, total=100000.0, hasta_esta_hora=100000.0, web_ventas=1.0, web_total=30000.0,
                efectivo=60000.0, credito=15000.0)
dias[-2].update(ventas=5.0, total=250000.0, hasta_esta_hora=80000.0)
vacia.update(
    stock_bajo=[{"nombre": "Taladro", "stock": 0, "cuantos": 9, "agotados": 3}],
    mas_vendidos=[{"nombre": "Pintura", "unidad": "UND", "cantidad": 3, "total": 90000}],
    cajas=[{"nombre": "Luis", "apertura": datetime.now() - timedelta(days=1)}],
    ultimas_ventas=[{"id_venta": 7, "fecha": datetime.now(), "total": 30000, "metodo_pago": "Efectivo", "web": 1,
                     "cliente": "Eva", "usuario": "Luis"}])
seccion.al_teclado(SimpleNamespace(key="F5"))
for esperado in ("$100,000", "$20,000 más que ayer a esta hora", "Ayer cerró en $250,000", "$25,000", "$30,000",
                 "1 pedido web", "$60,000", "$15,000", "9 productos por reponer, 3 agotados", "Pintura", "Sin cerrar desde", "#7 · Eva"):
    hay(seccion.contenido, esperado)

# El acceso desde stock bajo abre Productos ya filtrado (0 a 5)
abrir("Ver todos")
assert len(tabla().rows) == 6
next(c for c in controles(seccion.contenido) if isinstance(c, ft.Checkbox)).value = False

llamadas.clear()
abrir("Productos")
assert llamadas == ["productos"] and len(tabla().rows) == 50  # por páginas
abrir("Usuarios")
assert len(tabla().rows) == 2
hay(seccion.contenido, "Bloqueado")

# Los diálogos también pasan las reglas de Flet
for nombre in ("Usuarios", "Productos"):
    abrir(nombre)
    for boton in [b for b in controles(tabla()) if isinstance(b, ft.IconButton)][:4]:
        boton.on_click(None)
    next(b for b in controles(seccion.contenido) if isinstance(b, ft.Button) and str(b.content).startswith("Nuevo")).on_click(None)
assert len(pagina.overlay) >= 8
controles(pagina.overlay)

# Negocio: volver a la pestaña no borra lo que se estaba escribiendo
abrir("Negocio")
campo = next(c for c in controles(seccion.contenido) if isinstance(c, ft.TextField))
assert campo.value == "Mi Negocio"
campo.value = "Otro"
abrir("Respaldo")
controles(seccion.contenido)
abrir("Negocio")
assert campo.value == "Otro"

# Permisos: todos explicados; sin elegir facturador no se puede guardar
assert {p for g in adminPanel.GRUPOS_PERMISOS.values() for p in g} == set(CATALOGO)
permisosModel.cargar = lambda i: {"descuentos": 10.0}
guardados = []
ac.guardar_permisos = lambda *a: guardados.append(a[1:])
abrir("Permisos")
guardar = next(b for b in controles(seccion.contenido) if isinstance(b, ft.Button) and b.content == "Guardar")
assert guardar.disabled
lista = next(c for c in controles(seccion.contenido) if isinstance(c, ft.Dropdown))
lista.value = "2"
lista.on_select(None)
assert not guardar.disabled
guardar.on_click(None)
assert guardados == [(2, {"vender": None, "descuentos": 10.0})], guardados

# Bitácora: se lee en español y filtra por la clave real
abrir("Bitácora")
hay(seccion.contenido, "Vendió sin stock")
hay(seccion.contenido, "Algo nuevo")
accion = next(c for c in controles(seccion.contenido) if isinstance(c, ft.Dropdown) and c.label == "Acción")
assert "vender_sin_stock" in [o.key for o in accion.options]
accion.value = "vender_sin_stock"
accion.on_select(None)
assert filtros[-1] == (None, None, None, "vender_sin_stock")

# "12.500" son doce mil quinientos, no 12,5
ac.adminModel.guardar_producto = lambda p, i: p
assert ac.guardar_producto({"codigo": "1", "nombre": "A", "precio": "12.500", "stock": ""})["precio"] == 12500
try:
    ac.guardar_producto({"codigo": "1", "nombre": "A", "precio": "abc"})
    raise AssertionError("debía lanzar ValueError")
except ValueError:
    pass

# Sin base: mensaje, no una pantalla en blanco
ac.obtener_estadisticas = lambda: {}
abrir("Inicio")
hay(seccion.contenido, "No se pudo leer la base de datos")
print("OK")
