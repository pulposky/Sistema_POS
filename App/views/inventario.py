"""
Inventario: todos los productos con su stock actual y sus movimientos, por páginas.

Atajos (sin modificadores): F5 recarga, F2 exporta a Excel lo que se ve en la lista filtrada.
"""

import flet as ft

from models.inventarioModel import obtener_informe_inventario
from utils.InformeExcel import crear_informe_inventario
from utils.textoBusqueda import normalizar
from ui.componentes import Paginador, aviso, boton_accion, panel, vacio
from ui.shell import Seccion, Contexto
from ui.tema import BORDE, COLOR_BORRAR, TINTA_SUAVE


def formatear_cantidad(cantidad):
    """Evita mostrar .0 cuando el movimiento es un número entero."""
    cantidad = float(cantidad or 0)
    return str(int(cantidad)) if cantidad.is_integer() else f"{cantidad:.2f}"


def inventario(contexto: Contexto) -> Seccion:
    """Tabla de productos con búsqueda al escribir y filtro de agotados."""
    pagina = contexto.pagina
    productos = []  # todo el informe; los filtros no vuelven a consultar la base
    cantidad_productos = ft.Text("", size=13, color=TINTA_SUAVE)
    numericas = ("Stock", "Entradas", "Compras", "Ventas", "Remisiones")
    tabla_productos = ft.DataTable(
        columns=[ft.DataColumn(ft.Text(c), numeric=c in numericas) for c in (
            "Código", "Producto", "Categoría", "Stock", "Entradas", "Compras", "Ventas", "Remisiones")],
        rows=[], expand=True, column_spacing=24, horizontal_lines=ft.BorderSide(1, BORDE),
        heading_text_style=ft.TextStyle(size=13, weight=ft.FontWeight.W_600, color=TINTA_SUAVE),
    )
    sin_productos = vacio(ft.Icons.SEARCH_OFF, "No hay productos para mostrar", "Prueba con otra búsqueda.")
    campo_buscar = ft.TextField(label="Buscar por nombre, código o categoría", prefix_icon=ft.Icons.SEARCH,
                                width=380, dense=True, on_change=lambda e: filtrar())
    solo_agotados = ft.Checkbox(label="Solo agotados", on_change=lambda e: filtrar())

    def hacer_fila(producto):
        stock = float(producto.get("stock_final") or 0)
        texto_stock = f"{formatear_cantidad(stock)} {producto.get('unidad') or 'UND'}"
        return ft.DataRow(cells=[
            ft.DataCell(ft.Text(str(producto.get("codigo") or "-"))),
            ft.DataCell(ft.Text(producto.get("nombre") or "Sin nombre", weight=ft.FontWeight.W_600)),
            ft.DataCell(ft.Text(producto.get("categoria") or "-")),
            ft.DataCell(ft.Text(texto_stock if stock > 0 else f"Agotado ({texto_stock})", weight=ft.FontWeight.BOLD,
                                color=COLOR_BORRAR if stock <= 0 else None)),
            *[ft.DataCell(ft.Text(formatear_cantidad(producto.get(k, 0))))
              for k in ("entradas", "compras", "ventas", "remisiones")],
        ])

    paginas = Paginador(pagina, tabla_productos, hacer_fila)

    def filtrados():
        palabras = normalizar(campo_buscar.value or "").split()
        return [p for p in productos
                if (not solo_agotados.value or float(p.get("stock_final") or 0) <= 0)
                and (not palabras or all(w in p["_texto"] for w in palabras))]

    def filtrar():
        lista = filtrados()
        cantidad_productos.value = f"{len(lista):,} productos"
        sin_productos.visible = not lista
        paginas.mostrar(lista)
        pagina.update()

    def cargar_productos():
        """Vuelve a leer la base y aplica los filtros de ahora. False si no se pudo."""
        nonlocal productos
        try:
            productos = [dict(p, _texto=normalizar(f"{p.get('codigo') or ''} {p.get('nombre') or ''} "
                                                   f"{p.get('categoria') or ''}"))
                         for p in obtener_informe_inventario()]
            filtrar()
            return True
        except Exception as e:
            cantidad_productos.value = "No se pudo cargar el inventario"
            aviso(pagina, f"No se pudo cargar el inventario: {e}", "error")
            return False

    def exportar_excel():
        """Guarda como .xlsx la lista con los filtros de ahora, con datos recientes."""
        if not cargar_productos():
            return
        if not filtrados():
            aviso(pagina, "No hay productos para exportar.", "info")
            return
        try:
            ruta = crear_informe_inventario(filtrados())
            aviso(pagina, f"Excel generado en: {ruta}", "exito")
        except Exception as error:
            aviso(pagina, f"No se pudo generar el Excel: {error}", "error")

    acciones = {"F5": cargar_productos, "F2": exportar_excel}

    def teclado(e: ft.KeyboardEvent) -> bool:
        # Alt+F4, Ctrl+F5... no son atajos de Inventario
        modificador = any(getattr(e, m, False) for m in ("ctrl", "alt", "shift", "meta"))
        accion = acciones.get(e.key)
        if not accion or modificador:
            return False
        accion()
        return True

    contenido = ft.Column([
        ft.Row([campo_buscar, solo_agotados, ft.Container(expand=True),
                boton_accion("Recargar", ft.Icons.REFRESH, lambda e: cargar_productos(), "F5"),
                boton_accion("Exportar Excel", ft.Icons.DOWNLOAD, lambda e: exportar_excel(), "F2")], spacing=12),
        ft.Row([cantidad_productos, paginas.barra], alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        panel(ft.Column([ft.Row([tabla_productos]), sin_productos], scroll=ft.ScrollMode.AUTO), expand=True, padding=0),
    ], expand=True, spacing=12)

    # El stock se recarga cada vez que se entra a la sección (ya montada)
    return Seccion(contenido=contenido, al_teclado=teclado, al_mostrar=cargar_productos)
