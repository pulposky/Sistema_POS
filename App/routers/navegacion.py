"""
Registro de las secciones del sistema POS en la carcasa (ui/shell.py).

Cada vista recibe un `Contexto` (página, usuario, ir_a, pedir_admin, admin) y
devuelve una `Seccion`; la carcasa decide cuándo construirla y mostrarla.
Ninguna vista importa a otra: navegan con `contexto.ir_a("<clave>")`.
"""

from views.vender import vender
from views.remision import remision
from views.comprar import compras_view
from views.inventario import inventario
from views.consultarFacturas import consultarFacturas
from views.crearUsuario import nuevoUsuario
from views.entradas import entradas_view
from views.actualizarFacturas import actualizar_facturas_view
from views.adminPanel import admin_panel_view


def registrar_secciones(shell):
    """Registra en la carcasa la fábrica de cada sección."""
    shell.registrar("vender", vender)
    # Task 8 construye la sección de pedidos web; mientras tanto abre la de Vender (F9)
    shell.registrar("pedidos_web", lambda ctx: shell.obtener("vender"))
    shell.registrar("facturas", consultarFacturas)
    shell.registrar("inventario", inventario)
    shell.registrar("compras", compras_view)
    shell.registrar("remisiones", remision)
    shell.registrar("entradas", entradas_view)
    shell.registrar("admin", admin_panel_view)
    # Sin ítem en el menú: se abren con contexto.ir_a(clave)
    shell.registrar("actualizar_facturas", actualizar_facturas_view)
    shell.registrar("nuevo_usuario", nuevoUsuario)
