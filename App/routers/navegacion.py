"""
Registro de las secciones del sistema POS en la carcasa (ui/shell.py).

Cada vista recibe un `Contexto` (página, usuario, ir_a, pedir_admin, admin) y
devuelve una `Seccion`; la carcasa decide cuándo construirla y mostrarla.
Ninguna vista importa a otra: navegan con `contexto.ir_a("<clave>")`.
"""

from views.vender import vender
from views.cotizaciones import cotizaciones
from views.caja import caja
from views.pedidosWeb import pedidos_web
from views.remision import remision
from views.comprar import compras_view
from views.inventario import inventario
from views.facturas import facturas
from views.entradas import entradas_view
from views.adminPanel import admin_panel_view


def registrar_secciones(shell):
    """Registra en la carcasa la fábrica de cada sección."""
    shell.registrar("vender", vender)
    shell.registrar("cotizaciones", cotizaciones)
    shell.registrar("caja", caja)
    shell.registrar("pedidos_web", pedidos_web)
    shell.registrar("facturas", facturas)
    shell.registrar("inventario", inventario)
    shell.registrar("compras", compras_view)
    shell.registrar("remisiones", remision)
    shell.registrar("entradas", entradas_view)
    shell.registrar("admin", admin_panel_view)
