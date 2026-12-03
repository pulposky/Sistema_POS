import asyncio
import math

import flet as ft
from models import bitacoraModel
from models.ventasModel import buscar_candidatos, listar_categorias, actualizar_producto
from utils.notificaciones import mostrar_notificacion
from utils.textoBusqueda import ordenar
from controllers import ventasController as ventas_controller

# ============================================================================
# MÓDULO DE BÚSQUEDA Y SELECCIÓN DE PRODUCTOS (F3)
# ============================================================================
# Diálogo modal (~80 % de la ventana) que busca mientras se escribe (250 ms
# después de dejar de teclear), sin tildes ni mayúsculas, con todas las
# palabras en nombre, código o categoría (utils/textoBusqueda.py).
#
# Flujo (fase):
#   1. "buscar"   → campo arriba y filas de resultados; ↑/↓ mueven, Enter elige,
#                   F4 edita el producto marcado (pide editar_productos), Esc cierra.
#   2. "edicion"  → formulario con los campos del producto.
#   3. "cantidad" → se ingresa la cantidad del producto a vender.
#
# La carcasa (ui/shell.py) le pasa el teclado mientras está abierto
# (dialog.al_teclado).
# ============================================================================



# =========================================================
# VISTA PARA BUSCAR Y SELECCIONAR PRODUCTOS
# =========================================================
def buscar_producto_view(pagina: ft.Page, agregar_producto_a_tabla, mostrar_precio=True, texto_inicial="",
                         usuario=None, exigir=None):
    """
    Crea el diálogo de búsqueda de productos.

    Parámetros:
        pagina (ft.Page): Página de Flet donde se mostrará el diálogo.
        agregar_producto_a_tabla (callable): Función callback que recibe
            un diccionario con los datos del producto seleccionado y la
            cantidad, para agregarlo a la tabla de venta en vender.py.
        mostrar_precio (bool): Si True, muestra el precio en los resultados
            y en los detalles del producto. Si False, solo muestra unidad
            (usado en vistas donde no se necesitan precios).
        usuario (dict | None): quien busca; para la bitácora de cambios de precio o stock.
        exigir (callable | None): `ctx.exigir`. Sin él no aparece "Editar producto"; con él,
            editar pide el permiso editar_productos o la clave de un administrador.

    Retorna:
        ft.AlertDialog: Componente de diálogo listo para mostrarse en vender.py.
    """

    # ---------------- ESTADO ----------------

    # Productos encontrados (ya filtrados y ordenados) y el marcado con el teclado
    productos_encontrados = []
    index_seleccionado = 0

    # Fase actual: buscar, edicion o cantidad
    fase = "buscar"

    # Producto elegido antes de escribir la cantidad (y su copia editable)
    producto_seleccionado = None
    producto_datos_editables = {}

    # Evita que el dialogo se cierre mas de una vez
    dialogo_cerrado = False

    # Evita agregar el mismo producto dos veces
    producto_confirmado = False

    # Administrador que autorizó editar (None si el usuario tenía el permiso)
    autorizo = None

    # Búsqueda pendiente (se cancela si el usuario sigue escribiendo)
    busqueda_pendiente = None
    ultimo_buscado = None  # texto de la última búsqueda que ya pintó resultados

    # Tamaño del diálogo: ~80 % de la ventana
    ancho = int((getattr(pagina, "width", None) or 1100) * 0.8)
    alto = int((getattr(pagina, "height", None) or 800) * 0.8)

    # -------- CONTROLES --------

    # Campo donde el usuario escribe nombre, código o categoría
    campo_busqueda = ft.TextField(
        label="Buscar por nombre, código o categoría",
        expand=True,
        autofocus=True,
        on_change=lambda e: programar_busqueda(),
        # Enter elige el producto marcado
        on_submit=lambda e: elegir_al_enter(),
    )

    # Campo donde el usuario escribe la cantidad del producto seleccionado
    campo_cantidad = ft.TextField(
        label="Cantidad",
        width=100,
        value="1",
        visible=False,

        # Enter en cantidad confirma el producto
        on_submit=lambda e: confirmar_cantidad()
    )

    # Filas de resultados
    resultados_container = ft.Column(scroll=ft.ScrollMode.AUTO, spacing=2, expand=True)

    # Texto para mostrar mensajes de ayuda o errores
    mensaje = ft.Text("", size=12, color="red")

    # ---- Campos del formulario de edición de producto ----
    campo_nombre = ft.TextField(label="Nombre", width=340)
    campo_unidad = ft.TextField(label="Unidad", width=340)
    campo_precio = ft.TextField(label="Precio", width=340)
    campo_stock = ft.TextField(label="Stock", width=340)
    campo_descripcion = ft.TextField(label="Descripción", width=340, multiline=True, min_lines=2, max_lines=4)
    # Categorías en uso en el catálogo (se llenan al abrir el formulario)
    campo_categoria = ft.Dropdown(label="Categoría", width=340, options=[])

    # Formulario editable con los campos del producto para modificar antes de usar
    form_edicion = ft.Column(
        [
            ft.Text("Verificar y editar datos del producto", size=13, weight="bold"),
            campo_nombre, campo_unidad, campo_precio, campo_stock, campo_descripcion, campo_categoria,
        ],
        visible=False,
        spacing=10,
    )

    # Botones de edición: "Confirmar ✓" o "Cancelar ✗"
    botones_edicion = ft.Row(
        [
            ft.Button("Confirmar ✓", width=230, bgcolor=ft.Colors.GREEN,
                      color=ft.Colors.WHITE,
                      style=ft.ButtonStyle(
                          bgcolor={
                              ft.ControlState.DEFAULT: ft.Colors.GREEN,
                              ft.ControlState.HOVERED: ft.Colors.GREEN_800,
                              ft.ControlState.FOCUSED: ft.Colors.GREEN_800,
                          },
                          side={
                              ft.ControlState.HOVERED: ft.BorderSide(3, ft.Colors.BLACK),
                              ft.ControlState.FOCUSED: ft.BorderSide(3, ft.Colors.BLACK),
                          },
                          elevation={
                              ft.ControlState.DEFAULT: 2,
                              ft.ControlState.HOVERED: 8,
                              ft.ControlState.FOCUSED: 8,
                          },
                          animation_duration=150,
                      ),
                      on_click=lambda _: confirmar_producto_editado()),
            ft.Button("Cancelar ✗", width=180, bgcolor=ft.Colors.RED,
                      color=ft.Colors.WHITE,
                      style=ft.ButtonStyle(
                          bgcolor={
                              ft.ControlState.DEFAULT: ft.Colors.RED,
                              ft.ControlState.HOVERED: ft.Colors.RED_800,
                              ft.ControlState.FOCUSED: ft.Colors.RED_800,
                          },
                          side={
                              ft.ControlState.HOVERED: ft.BorderSide(3, ft.Colors.BLACK),
                              ft.ControlState.FOCUSED: ft.BorderSide(3, ft.Colors.BLACK),
                          },
                          elevation={
                              ft.ControlState.DEFAULT: 2,
                              ft.ControlState.HOVERED: 8,
                              ft.ControlState.FOCUSED: 8,
                          },
                          animation_duration=150,
                      ),
                      on_click=lambda _: volver_a_resultados()),
        ], visible=False, spacing=10, alignment=ft.MainAxisAlignment.CENTER,
    )

    # -------- FUNCIONES --------

    def programar_busqueda():
        """Busca 250 ms después de la última tecla, cancelando la búsqueda pendiente."""
        nonlocal busqueda_pendiente
        if busqueda_pendiente:
            busqueda_pendiente.cancel()
        busqueda_pendiente = pagina.run_task(buscar_tarde)

    def texto_suficiente(texto):
        """Desde 1 carácter si es un código numérico; desde 2 si es texto."""
        return len(texto) >= (1 if texto.isdigit() else 2)

    async def buscar_tarde():
        texto = campo_busqueda.value.strip()
        await asyncio.sleep(0.25)
        if not texto_suficiente(texto):
            mostrar_resultados([], "")
            return
        try:
            encontrados = ordenar(await asyncio.to_thread(buscar_candidatos, texto), texto)
        except Exception as err:
            mensaje.value = f"Error en busqueda: {err}"
            pagina.update()
            return
        if campo_busqueda.value.strip() == texto:  # el usuario no siguió escribiendo
            mostrar_resultados(encontrados, texto)

    def buscar_ahora(texto):
        """Búsqueda inmediata (texto inicial de Vender)."""
        try:
            mostrar_resultados(ordenar(buscar_candidatos(texto), texto) if texto_suficiente(texto) else [], texto)
        except Exception as err:
            mensaje.value = f"Error en busqueda: {err}"

    def elegir_al_enter():
        """Enter antes de que corra la búsqueda de 250 ms: busca primero el texto actual y luego elige."""
        nonlocal busqueda_pendiente
        texto = campo_busqueda.value.strip()
        if fase == "buscar" and texto != ultimo_buscado:
            if busqueda_pendiente:
                busqueda_pendiente.cancel()
                busqueda_pendiente = None
            buscar_ahora(texto)
        seleccionar_producto()

    def mostrar_resultados(encontrados, texto):
        nonlocal productos_encontrados, index_seleccionado, ultimo_buscado
        ultimo_buscado = texto
        productos_encontrados = encontrados
        index_seleccionado = 0
        mensaje.value = "No se encontraron productos" if texto and not encontrados else ""
        renderizar_resultados()

    def marcar(posicion):
        """Marca una fila (flechas o mouse) y la deja a la vista."""
        nonlocal index_seleccionado
        if not productos_encontrados:
            return
        index_seleccionado = max(0, min(posicion, len(productos_encontrados) - 1))
        renderizar_resultados()
        pagina.run_task(mostrar_fila, index_seleccionado)

    async def mostrar_fila(posicion):
        try:
            await resultados_container.scroll_to(scroll_key=str(posicion), duration=100)
        except Exception:
            pass  # el diálogo se cerró o no hay scroll: nada que mover

    def renderizar_resultados():
        """Una fila por producto: nombre, código, categoría, presentaciones, precio y stock."""
        resultados_container.controls.clear()
        for i, prod in enumerate(productos_encontrados):
            unidad = prod.get('unidad') or 'UND'
            precio = ventas_controller.calcular_precio_oferta(
                prod.get('precio', 0), prod.get('descuento', 0),
                prod.get('fecha_inicio_oferta'), prod.get('fecha_fin_oferta'))
            stock = float(prod.get('stock') or 0)
            columnas = [
                ft.Text(prod.get('nombre') or 'Sin nombre', expand=True, weight="bold"),
                ft.Text(str(prod.get('codigo') or ''), size=12, width=110),
                ft.Text(str(prod.get('categoria') or ''), size=12, width=150),
                ft.Text(prod.get('presentaciones_texto') or unidad, size=12, width=140),
            ]
            if mostrar_precio:
                columnas.append(ft.Text(f"${precio:,.2f}", size=12, width=90, text_align=ft.TextAlign.RIGHT))
            columnas.append(ft.Text(f"{stock:g}", size=12, width=60, text_align=ft.TextAlign.RIGHT,
                                    color=ft.Colors.RED if stock <= 0 else None))
            resultados_container.controls.append(ft.Container(
                ft.Row(columnas), key=str(i), padding=ft.Padding.symmetric(horizontal=8, vertical=6),
                border_radius=5, ink=True,
                bgcolor=ft.Colors.BLUE_100 if i == index_seleccionado else None,
                on_click=lambda _, pos=i: seleccionar_producto(pos)))
        pagina.update()

    def seleccionar_producto(posicion=None):
        """Elige el producto marcado y pasa a la cantidad."""
        nonlocal producto_seleccionado, producto_datos_editables, index_seleccionado
        if posicion is not None:
            index_seleccionado = posicion
        if fase != "buscar" or index_seleccionado >= len(productos_encontrados):
            return
        producto_seleccionado = productos_encontrados[index_seleccionado]
        producto_datos_editables = producto_seleccionado.copy()
        mostrar_cantidad()

    def editar_marcado():
        """F4: edita el producto marcado."""
        nonlocal producto_seleccionado, producto_datos_editables
        if exigir is None or fase != "buscar" or index_seleccionado >= len(productos_encontrados):
            return
        producto_seleccionado = productos_encontrados[index_seleccionado]
        producto_datos_editables = producto_seleccionado.copy()
        pedir_edicion()

    def pedir_edicion():
        def autorizado(admin, _):
            nonlocal autorizo
            autorizo = admin
            mostrar_formulario_edicion()
        exigir("editar_productos", autorizado)

    def mostrar_formulario_edicion():
        """
        Muestra el formulario editable con los datos del producto,
        permitiendo al usuario modificar cualquier campo antes de usarlo.
        """
        nonlocal fase

        fase = "edicion"
        # Cargo los datos actuales en los campos editables
        campo_nombre.value = producto_datos_editables.get('nombre', '')
        campo_unidad.value = producto_datos_editables.get('unidad', '')
        campo_precio.value = str(producto_datos_editables.get('precio', 0))
        campo_stock.value = str(producto_datos_editables.get('stock', 0))
        campo_descripcion.value = producto_datos_editables.get('descripcion', '')
        # Categorías en uso; si el producto trae una que ya no está, se conserva en la lista
        actual = producto_datos_editables.get('categoria') or ''
        categorias = list(dict.fromkeys(listar_categorias() + ([actual] if actual else [])))
        campo_categoria.options = [ft.dropdown.Option(c) for c in categorias]
        campo_categoria.value = actual or None

        # Oculto la búsqueda y muestro el formulario
        campo_busqueda.visible = False
        resultados_container.visible = False
        form_edicion.visible = True
        botones_edicion.visible = True
        pagina.update()
        # Enfoco el primer campo del formulario
        pagina.run_task(enfocar_campo, campo_nombre)

    async def enfocar_campo(campo):
        """Coloca el foco en un campo de texto de forma asíncrona."""
        await campo.focus()

    def _registrar_cambio(antes, despues):
        """Bitácora cambiar_precio si cambió el precio o el stock (nunca lanza)."""
        if not usuario or all(float(antes.get(k) or 0) == despues[k] for k in ("precio", "stock")):
            return
        detalle = (f"{despues['nombre']}: precio {antes.get('precio')} -> {despues['precio']}, "
                   f"stock {antes.get('stock')} -> {despues['stock']}")
        bitacoraModel.registrar(usuario.get("id_usuario"), "cambiar_precio", detalle,
                                id_autoriza=(autorizo or {}).get("id_usuario"))

    def confirmar_producto_editado():
        """
        Valida y guarda los cambios editados del producto en la base de datos.
        Si todo está correcto, muestra notificación y pasa a la fase de cantidad.
        """
        nonlocal producto_seleccionado
        try:
            # Leo los valores de los campos y los guardo en el diccionario
            producto_datos_editables['nombre'] = campo_nombre.value.strip()
            producto_datos_editables['unidad'] = campo_unidad.value.strip()
            producto_datos_editables['precio'] = float(campo_precio.value.replace(',', '.'))
            producto_datos_editables['stock'] = float(campo_stock.value.replace(',', '.'))
            if not all(math.isfinite(producto_datos_editables[k]) for k in ('precio', 'stock')):
                raise ValueError("Precio y stock deben ser números válidos")
            producto_datos_editables['descripcion'] = campo_descripcion.value.strip()
            producto_datos_editables['categoria'] = campo_categoria.value or producto_datos_editables.get('categoria') or 'Otros'

            # Valido campos obligatorios
            if not producto_datos_editables['nombre'] or not producto_datos_editables['unidad']:
                raise ValueError("Nombre y unidad son obligatorios")

            # Guardo los cambios en la base de datos
            actualizar_producto(producto_datos_editables)
            _registrar_cambio(producto_seleccionado, producto_datos_editables)
            producto_seleccionado = producto_datos_editables.copy()
            mostrar_notificacion(pagina, "Producto actualizado correctamente.")
            mostrar_cantidad()
        except ValueError as err:
            mensaje.value = str(err) or "Precio y stock deben ser números válidos"
            pagina.update()

    def volver_a_resultados():
        """Regresa a la búsqueda desde la edición."""
        nonlocal fase
        fase = "buscar"
        form_edicion.visible = False
        botones_edicion.visible = False
        campo_busqueda.visible = True
        resultados_container.visible = True
        pagina.update()
        pagina.run_task(enfocar_campo, campo_busqueda)

    def mostrar_cantidad():
        """
        Muestra el campo para ingresar la cantidad del producto.
        Oculta todos los demás paneles y enfoca el campo de cantidad.
        """
        nonlocal fase

        # Oculto busqueda y resultados
        campo_busqueda.visible = False
        resultados_container.visible = False
        form_edicion.visible = False
        botones_edicion.visible = False

        # Muestro el campo para cantidad, ajustando la etiqueta con la unidad
        unidad = producto_seleccionado.get('unidad', 'UND')
        campo_cantidad.label = f"Cantidad en {unidad}"
        campo_cantidad.visible = True
        mensaje.value = f"Seleccionaste: {producto_seleccionado.get('nombre')}. Ingresa cantidad en {unidad}:"
        fase = "cantidad"

        # Enfoco cantidad para escribir y confirmar con Enter
        pagina.run_task(enfocar_cantidad)
        pagina.update()

    async def enfocar_cantidad():
        """Coloca el foco en el campo de cantidad de forma asíncrona."""
        await campo_cantidad.focus()

    def confirmar_cantidad():
        """
        Procesa la cantidad ingresada, calcula el subtotal y envía
        el producto completo a la tabla de vender.py. Luego cierra el diálogo.
        """
        nonlocal producto_seleccionado, fase, producto_confirmado

        # Si ya se confirmo, no dejo agregar otra vez
        if producto_confirmado:
            return

        try:
            # Tomo la cantidad escrita o uso 1 por defecto
            cantidad = float(campo_cantidad.value.replace(",", ".")) if campo_cantidad.value else 1

            # Valido que la cantidad sea mayor a cero
            if not math.isfinite(cantidad) or cantidad <= 0:
                mensaje.value = "La cantidad debe ser mayor a 0"
                pagina.update()
                return

            # Guardo cantidad y subtotal dentro del producto
            producto_seleccionado['cantidad'] = int(cantidad) if cantidad.is_integer() else cantidad
            producto_seleccionado['subtotal'] = cantidad * float(producto_seleccionado.get('precio', 0))

            # Aseguro que tenga el campo 'id' para la tabla de vender.py
            if 'id' not in producto_seleccionado and 'id_producto' in producto_seleccionado:
                producto_seleccionado['id'] = producto_seleccionado['id_producto']

            # Marco confirmado y envio el producto a la tabla de vender.py
            producto_confirmado = True
            agregar_producto_a_tabla(producto_seleccionado)
            cerrar_dialogo()

        except ValueError:
            # Si la cantidad no es valida muestro error
            mensaje.value = "Ingresa un numero valido"
            pagina.update()

    def cerrar_dialogo():
        """
        Cierra el diálogo y restaura el handler de teclado de la vista anterior.
        Usa una bandera para evitar que se cierre más de una vez.
        """
        nonlocal dialogo_cerrado

        # Evito cerrar dos veces
        if dialogo_cerrado:
            return

        dialogo_cerrado = True
        dialog.open = False

        pagina.update()

    def cancelar(e=None):
        """Cierra el diálogo sin seleccionar ningún producto."""
        cerrar_dialogo()

    async def teclado(e: ft.KeyboardEvent):
        """Esc cierra; en la búsqueda, ↑/↓ mueven y F4 edita (Enter lo recibe el campo)."""
        if e.key == "Escape":
            cancelar()
        elif fase == "buscar":
            if e.key == "ArrowDown":
                marcar(index_seleccionado + 1)
            elif e.key == "ArrowUp":
                marcar(index_seleccionado - 1)
            elif e.key == "F4":
                editar_marcado()

    # -------- DIALOG --------

    dialog = ft.AlertDialog(
        title=ft.Text("Buscar Producto (F3)" + ("  ·  F4 edita" if exigir else "")),
        content=ft.Column([
            ft.Row([campo_busqueda]),
            resultados_container,
            form_edicion,
            botones_edicion,
            campo_cantidad,
            mensaje
        ], height=alto, width=ancho),
        on_dismiss=cancelar
    )

    # El teclado del diálogo lo enruta la carcasa (ui/shell.py)
    dialog.al_teclado = teclado

    # Vender abre el diálogo con lo escrito en su buscador: ya sale con los resultados
    if texto_inicial:
        campo_busqueda.value = texto_inicial
        buscar_ahora(texto_inicial.strip())

    # Retorno el dialogo para que vender.py lo abra
    return dialog
