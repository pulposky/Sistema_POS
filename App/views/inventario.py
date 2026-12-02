"""
Vista de informe de inventario del sistema POS.

Muestra una tabla con el stock calculado de cada producto sumando entradas,
compras, ventas y remisiones. Permite recargar los datos y exportar a Excel.
La barra superior (usuario, hora, navegación) la pone la carcasa (ui/shell.py).

Atajos de teclado (sin modificadores):
    F5 -> Recarga la lista de productos.
    F2 -> Exporta el informe a Excel.
"""

import flet as ft

from models.inventarioModel import obtener_informe_inventario
from utils.InformeExcel import crear_informe_inventario
from ui.componentes import aviso, boton_accion
from ui.shell import Seccion, Contexto
from ui.tema import COLOR_BORRAR, COLOR_COBRAR


def formatear_cantidad(cantidad):
    """Evita mostrar .0 cuando el movimiento es un número entero."""
    cantidad = float(cantidad or 0)
    return str(int(cantidad)) if cantidad.is_integer() else f"{cantidad:.2f}"


def inventario(contexto: Contexto) -> Seccion:
    """Informe de inventario: tabla de productos con su stock calculado."""
    pagina = contexto.pagina
    cantidad_productos = ft.Text("Productos en informe: 0", size=15, weight="bold")
    tabla_productos = ft.DataTable(
        columns=[ft.DataColumn(ft.Text(c)) for c in (
            "Codigo", "Producto", "Entradas", "Compras", "Ventas", "Remisiones", "Stock", "Unidad")],
        rows=[],
        border_radius=10,
    )

    def cargar_productos():
        """Consulta movimientos y pinta el stock final de cada producto."""
        try:
            productos = obtener_informe_inventario()
            cantidad_productos.value = f"Productos en informe: {len(productos)}"
            tabla_productos.rows.clear()
            for producto in productos:
                stock = float(producto.get("stock_final", 0))
                tabla_productos.rows.append(ft.DataRow(cells=[
                    ft.DataCell(ft.Text(str(producto.get("codigo", "-")))),
                    ft.DataCell(ft.Text(producto.get("nombre", "Sin nombre"))),
                    *[ft.DataCell(ft.Text(formatear_cantidad(producto.get(k, 0))))
                      for k in ("entradas", "compras", "ventas", "remisiones")],
                    ft.DataCell(ft.Text(formatear_cantidad(stock), weight="bold",
                                        color=COLOR_BORRAR if stock <= 0 else COLOR_COBRAR)),
                    ft.DataCell(ft.Text(str(producto.get("unidad", "UND")))),
                ]))
            pagina.update()
        except Exception as e:
            cantidad_productos.value = "No se pudo cargar el inventario"
            aviso(pagina, f"No se pudo cargar el inventario: {e}", "error")

    def exportar_excel():
        """Consulta datos recientes y guarda el informe como .xlsx."""
        try:
            ruta = crear_informe_inventario(obtener_informe_inventario())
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

    contenido = ft.Container(expand=True, padding=20, content=ft.Column([
        ft.Row([ft.Text("Informe de Inventario", size=17, weight="bold"), cantidad_productos],
               alignment=ft.MainAxisAlignment.SPACE_BETWEEN),
        ft.Row([boton_accion("Recargar", ft.Icons.REFRESH, lambda e: cargar_productos(), "F5"),
                boton_accion("Exportar Excel", ft.Icons.DOWNLOAD, lambda e: exportar_excel(), "F2")],
               wrap=True, spacing=10),
        ft.Divider(),
        # Scroll vertical y horizontal para informes grandes
        ft.Column([ft.Row([tabla_productos], scroll=ft.ScrollMode.AUTO)],
                  expand=True, scroll=ft.ScrollMode.AUTO),
    ], expand=True, spacing=12))

    # El stock se recarga cada vez que se entra a la sección (ya montada)
    return Seccion(contenido=contenido, al_teclado=teclado, al_mostrar=cargar_productos)
