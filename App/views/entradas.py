"""
Vista para registrar entradas de inventario.

Permite agregar productos al inventario sin modificar precios ni costos.
Cada entrada tiene una fecha, una observación y una lista de productos con cantidades.
El usuario busca productos con el diálogo de búsqueda (buscar_producto_view) y
modifica las cantidades directamente en la tabla. Al guardar, se crea un registro
de entrada en la base de datos a través de entradasController.

Esta vista está restringida a usuarios con rol Admin o Administrador.

Esc cierra los diálogos abiertos desde la carcasa (ui/shell.py).

Atajos (sin modificadores): F3 agrega producto, F9 guarda la entrada.
"""

from datetime import date, datetime
import flet as ft

from controllers import entradasController
from utils.buscarProducto import buscar_producto_view
from ui.componentes import aviso, boton_icono, boton_principal, tabla as tabla_base, vacio
from ui.shell import Seccion, Contexto
from ui.tema import COLOR_COBRAR, TINTA, TINTA_SUAVE
from views import documento as doc_ui


def entradas_view(contexto: Contexto) -> Seccion:
    """Formulario sencillo para registrar aumentos de inventario sin precios."""
    pagina = contexto.pagina
    usuario = contexto.usuario

    # Lista en memoria de los productos que se van agregando a la entrada
    productos = []

    # Fecha en formato ISO (AAAA-MM-DD): se escribe o se elige en el calendario
    campo_fecha = ft.TextField(label="Fecha", hint_text="AAAA-MM-DD", value=date.today().isoformat(), width=180,
                               prefix_icon=ft.Icons.EVENT)

    def elegir_fecha(_=None):
        def fijar(e):
            campo_fecha.value = e.control.value.date().isoformat()
            pagina.update()
        try:
            actual = date.fromisoformat((campo_fecha.value or "").strip())
        except ValueError:
            actual = date.today()
        calendario = ft.DatePicker(value=datetime(actual.year, actual.month, actual.day),
                                   first_date=datetime(2000, 1, 1), last_date=datetime(2100, 12, 31), on_change=fijar)
        pagina.overlay.append(calendario)
        calendario.open = True
        pagina.update()

    # Observación: el motivo de la entrada
    campo_observacion = ft.TextField(label="Observación o motivo", multiline=True, min_lines=2, max_lines=3,
                                     expand=True)

    # Tabla que muestra los productos agregados a la entrada
    tabla = tabla_base("Producto", "Unidad", "Cantidad", "", numericas=("Cantidad",), data="tabla")
    sin_lineas = vacio(ft.Icons.INVENTORY_2_OUTLINED, "La entrada está vacía",
                       "Presiona F3 para buscar los productos que llegaron.")

    def mostrar_mensaje(texto, error=True):
        """Avisa con un SnackBar de error o de éxito."""
        aviso(pagina, texto, "error" if error else "exito")

    def redibujar_tabla():
        """
        Reconstruye las filas de la tabla de productos.
        Cada fila tiene: nombre del producto, unidad, campo de cantidad editable
        (con evento on_change para validar) y botón de eliminar.
        """
        tabla.rows.clear()
        sin_lineas.visible = not productos
        texto_cuenta.value = f"{len(productos)} productos"
        for indice, producto in enumerate(productos):
            campo_cantidad = ft.TextField(
                value=str(producto["cantidad"]), width=72, text_align=ft.TextAlign.CENTER, dense=True
            )

            def cambiar_cantidad(event, idx=indice, campo=campo_cantidad):
                """
                Se dispara cuando el usuario modifica la cantidad de un producto.
                Valida el valor a través del controller; si es inválido, revierte
                al valor anterior y muestra error.
                """
                try:
                    entradasController.actualizar_cantidad_producto_entrada(
                        productos[idx], campo.value
                    )
                except ValueError as error:
                    mostrar_mensaje(str(error))
                    # Revierto al valor anterior si la validación falla
                    campo.value = str(productos[idx]["cantidad"])
                    pagina.update()

            # Asigno el handler de cambio al campo de cantidad
            campo_cantidad.on_change = cambiar_cantidad

            def paso(delta, idx=indice):
                nueva = float(productos[idx]["cantidad"]) + delta
                if nueva > 0:
                    cambiar_cantidad(None, idx, ft.TextField(value=f"{nueva:g}"))
                    redibujar_tabla()

            tabla.rows.append(
                ft.DataRow(
                    cells=[
                        doc_ui.celda_producto(producto.get("nombre", "Sin nombre"),
                                              str(producto.get("codigo") or producto.get("id", "-"))),
                        ft.DataCell(ft.Text(producto.get("unidad", "UND"), size=14, color=TINTA_SUAVE)),
                        ft.DataCell(ft.Row([
                            boton_icono(ft.Icons.REMOVE, "Una menos", lambda p=paso: p(-1), TINTA),
                            campo_cantidad,
                            boton_icono(ft.Icons.ADD, "Una más", lambda p=paso: p(1), TINTA)],
                            spacing=0, tight=True)),
                        doc_ui.celda_quitar(lambda idx=indice: quitar_producto(idx)),
                    ]
                )
            )
        pagina.update()

    def agregar_producto(producto):
        """
        Callback que se ejecuta cuando el usuario selecciona un producto
        desde el diálogo de búsqueda. Agrega el producto a la lista
        y redibuja la tabla. No se manejan precios en esta vista.
        """
        # El buscador ya solicita una cantidad. No usamos ni guardamos precios.
        entradasController.agregar_producto_a_entrada(productos, producto)
        redibujar_tabla()

    def abrir_busqueda(_):
        """
        Abre el diálogo de búsqueda de productos como overlay modal.
        Cuando el usuario selecciona un producto, se llama a agregar_producto().
        mostrar_precio=False porque las entradas no manejan precios.
        """
        dialogo = buscar_producto_view(pagina, agregar_producto, mostrar_precio=False,
                                       usuario=usuario, exigir=contexto.exigir)
        # Esta versión de Flet abre diálogos desde overlay, igual que
        # Compras, Ventas y Remisiones del proyecto.
        pagina.overlay.append(dialogo)
        dialogo.open = True
        pagina.update()

    def quitar_producto(indice):
        """Elimina un producto de la lista por su índice y redibuja la tabla."""
        entradasController.quitar_producto_de_entrada(productos, indice)
        redibujar_tabla()

    def guardar_entrada(_):
        """
        Guarda la entrada en la base de datos a través del controller.
        Si es exitoso, limpia la lista de productos y el campo de observación.
        Si falla, muestra un mensaje de error.
        """
        try:
            id_entrada = entradasController.guardar_nueva_entrada(
                campo_fecha.value, campo_observacion.value, productos, usuario
            )
            if not id_entrada:
                mostrar_mensaje("No fue posible guardar la entrada.")
                return

            # Limpio el formulario después de guardar exitosamente
            productos.clear()
            campo_observacion.value = ""
            redibujar_tabla()
            mostrar_mensaje(f"Entrada #{id_entrada} guardada correctamente.", error=False)
        except ValueError as error:
            mostrar_mensaje(str(error))

    # ================== INTERFAZ ==================
    acciones = {"F3": lambda: abrir_busqueda(None), "F9": lambda: guardar_entrada(None)}

    def teclado(e: ft.KeyboardEvent) -> bool:
        # Alt+F4, Ctrl+F9... no son atajos de Entradas
        modificador = any(getattr(e, m, False) for m in ("ctrl", "alt", "shift", "meta"))
        accion = acciones.get(e.key)
        if not accion or modificador:
            return False
        accion()
        return True

    texto_cuenta = ft.Text("0 productos", size=14, color=TINTA_SUAVE)
    cabecera = ft.Row([
        ft.Column([ft.Text("Entradas de inventario", size=22, weight=ft.FontWeight.BOLD, color=TINTA),
                   ft.Text("Las entradas suman stock; no modifican precio ni costo.", size=13, color=TINTA_SUAVE)],
                  spacing=2, expand=True),
        boton_principal("Guardar entrada (F9)", ft.Icons.SAVE_OUTLINED, guardar_entrada, COLOR_COBRAR, height=48),
    ], vertical_alignment=ft.CrossAxisAlignment.START)
    datos = doc_ui.panel_datos(ft.Row([campo_fecha, boton_icono(ft.Icons.CALENDAR_MONTH, "Elegir en el calendario",
                                                                elegir_fecha, TINTA), campo_observacion],
                                      vertical_alignment=ft.CrossAxisAlignment.START, spacing=8))
    contenido = ft.Container(expand=True, content=ft.Column([
        cabecera,
        datos,
        ft.Row([doc_ui.boton_tecla("Agregar producto", ft.Icons.ADD, abrir_busqueda, "F3"), texto_cuenta],
               spacing=16, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        doc_ui.marco_lineas(tabla, sin_lineas),
    ], expand=True, spacing=12))

    return Seccion(contenido=contenido, al_teclado=teclado)
